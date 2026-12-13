"""Read the House PTRs that arrived as scanned images, after the normal ingest.

A page takes seconds instead of milliseconds, so this runs on its own, newest
filings first, and stops at a time limit: a backlog is worked off over several
nights instead of holding up the nightly job.
"""
from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

from .db import get_connection, init_db
from .ocr_pdf import OcrUnavailableError, configure_tesseract
from .parse_ptr_scan import ScanResult, is_scanned_pdf, parse_scanned_ptr
from .scan_names import ScannedNameMatcher
from .scan_store import READER_VERSION, store_scan

DEFAULT_MAX_MINUTES = 20.0


def scan_workers() -> int:
    return max(1, int(os.getenv("HOUSE_SCAN_WORKERS") or min(4, (os.cpu_count() or 2) // 2 or 1)))


def scan_max_minutes() -> float:
    """Time limit of the automatic run; 0 turns the reading of scans off."""
    return float(os.getenv("HOUSE_SCAN_MAX_MINUTES") or DEFAULT_MAX_MINUTES)


def pending_filings(conn) -> list[dict]:
    """House PTRs with a PDF and no trades that this reader has not seen yet."""
    rows = conn.execute(
        """
        SELECT f.id, f.doc_id, f.filing_date, f.raw_document_path, m.full_name
        FROM filings f
        JOIN members m ON m.id = f.member_id
        LEFT JOIN scan_filings s ON s.filing_id = f.id
        WHERE f.chamber = 'House' AND f.filing_type = 'PTR'
          AND f.raw_document_path LIKE '%.pdf'
          AND COALESCE(s.reader_version, 0) < ?
          AND NOT EXISTS (SELECT 1 FROM transactions t WHERE t.filing_id = f.id)
        ORDER BY f.filing_date DESC, f.id DESC
        """,
        (READER_VERSION,),
    ).fetchall()
    return [dict(row) for row in rows if Path(row["raw_document_path"]).is_file()]


def _read(path: str, filing_date: str | None) -> ScanResult | None:
    """Worker: None for a PDF with real text, which the normal parser owns."""
    import cv2

    cv2.setNumThreads(1)
    pdf_path = Path(path)
    if not is_scanned_pdf(pdf_path):
        return None
    return parse_scanned_ptr(pdf_path, filing_date=filing_date or None)


def ingest_house_scans(
    *,
    max_minutes: float | None = None,
    cancel_event: threading.Event | None = None,
    progress_hook: Callable[..., None] | None = None,
) -> dict[str, int]:
    """Read pending scans until done or out of time. ``max_minutes=None`` means no limit."""
    totals = {"filings": 0, "saved": 0, "held": 0, "left": 0, "errors": 0}
    conn = get_connection()
    try:
        init_db(conn)
        pending = pending_filings(conn)
        if not pending:
            return totals
        try:
            configure_tesseract()
        except OcrUnavailableError as exc:
            print(f"Scanned House filings not read ({len(pending)} waiting): {exc}", flush=True)
            totals["left"] = len(pending)
            return totals

        print(f"Scanned House filings to read: {len(pending)}", flush=True)
        matcher = ScannedNameMatcher(conn)
        deadline = None if max_minutes is None else time.monotonic() + max_minutes * 60
        queue, total = iter(pending), len(pending)
        done = 0

        def stop() -> bool:
            return (deadline is not None and time.monotonic() >= deadline) or (
                cancel_event is not None and cancel_event.is_set()
            )

        workers = scan_workers()
        with ProcessPoolExecutor(max_workers=workers) as executor:
            running: dict = {}
            while True:
                while len(running) < workers and not stop():
                    filing = next(queue, None)
                    if filing is None:
                        break
                    running[
                        executor.submit(_read, filing["raw_document_path"], filing["filing_date"])
                    ] = filing
                if not running:
                    break
                finished, _ = wait(running, return_when=FIRST_COMPLETED)
                for future in finished:
                    filing = running.pop(future)
                    done += 1
                    _store(conn, matcher, filing, future, totals)
                    if progress_hook is not None:
                        progress_hook("Reading scanned House filings", done, total, unit="filings")
        totals["left"] = total - done
    finally:
        conn.close()
    print(
        f"Scanned House filings: {totals['filings']} read, {totals['saved']} trades saved, "
        f"{totals['held']} waiting for confirmation, {totals['errors']} errors, "
        f"{totals['left']} left for the next run.",
        flush=True,
    )
    return totals


def _store(conn, matcher, filing: dict, future, totals: dict[str, int]) -> None:
    label = f"{filing['doc_id']} | {filing['full_name']} | filed {filing['filing_date'] or '?'}"
    try:
        result = future.result()
        if result is None:
            conn.execute(
                "INSERT OR REPLACE INTO scan_filings (filing_id, reader_version, status) VALUES (?, ?, 'not_a_scan')",
                (filing["id"], READER_VERSION),
            )
            conn.commit()
            return
        counts = store_scan(conn, matcher, filing["id"], result)
    except Exception as exc:  # one broken PDF must not stop the others
        conn.rollback()
        totals["errors"] += 1
        print(f"  scan {label} | error: {exc}", flush=True)
        return
    totals["filings"] += 1
    totals["saved"] += counts["saved"]
    totals["held"] += counts["held"]
    unread = f", unread pages {result.unread_pages}" if result.unread_pages else ""
    print(
        f"  scan {label} | {counts['saved']} saved, {counts['held']} to confirm{unread}", flush=True
    )
