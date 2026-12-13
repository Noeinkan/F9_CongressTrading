"""Save what was read from scanned filings, and confirm or discard doubtful rows.

Rows that passed every check become normal transactions marked ``read_from='scan'``.
The others wait in ``scan_holds``, outside ``transactions``, until someone confirms
them on the Review page, so nothing doubtful reaches a total, an alert or an export.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any

from .db import (
    insert_transaction,
    insert_transaction_tag,
    queue_transaction_review,
    upsert_issuer,
)
from .parse_ptr_scan import NAME_DOUBT, ScanResult
from .scan_layouts import AMOUNTS
from .scan_names import ScannedNameMatcher, resolve_scanned_name
from .utils import make_transaction_source_hash, normalize_whitespace, parse_amount_range

# Raise it when the reader improves enough to be worth reading old scans again.
READER_VERSION = 1

TRADE_TYPES = ("P", "S", "S (partial)", "E")


def store_scan(conn, matcher: ScannedNameMatcher, filing_id: int, result: ScanResult) -> dict[str, int]:
    """Replace what this filing had from an earlier read. Returns row counts."""
    decided = {
        (row["source_page"], row["source_row"])
        for row in conn.execute(
            "SELECT source_page, source_row FROM scan_holds WHERE filing_id = ? AND status <> 'open'",
            (filing_id,),
        )
    }
    conn.execute("DELETE FROM scan_holds WHERE filing_id = ? AND status = 'open'", (filing_id,))
    saved = held = 0
    seen: Counter[tuple] = Counter()
    for index, row in enumerate(result.rows):
        page, position = int(row["source_page"] or 0), str(index)
        if (page, position) in decided:
            continue
        doubt = row["scan_doubt"]
        if doubt == NAME_DOUBT and matcher.is_certain(row["asset"] or ""):
            doubt = None
        if doubt:
            conn.execute(
                """
                INSERT INTO scan_holds (
                    filing_id, source_page, source_row, reason, transaction_date, owner_type,
                    asset_name_raw, transaction_type, amount_range_raw
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    filing_id, page, position, doubt, row["transaction_date"] or "",
                    row["owner_type"] or "", row["asset"] or "", row["transaction_type"] or "",
                    row["amount_range"] or "",
                ),
            )
            held += 1
            continue
        key = (page, row["transaction_date"], row["asset"], row["transaction_type"],
               row["amount_range"], row["owner_type"])
        _save_transaction(
            conn, matcher, filing_id=filing_id, page=page, position=position,
            occurrence=seen[key], transaction_date=row["transaction_date"],
            asset=row["asset"] or "", transaction_type=row["transaction_type"] or "",
            amount_range=row["amount_range"] or "", owner_type=row["owner_type"],
        )
        seen[key] += 1
        saved += 1

    conn.execute(
        """
        INSERT OR REPLACE INTO scan_filings (filing_id, reader_version, status, pages, unread_pages)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            filing_id, READER_VERSION, scan_status(result), result.pages,
            ",".join(str(page) for page in result.unread_pages),
        ),
    )
    conn.commit()
    return {"saved": saved, "held": held}


def scan_status(result: ScanResult) -> str:
    if result.rows:
        return "read"
    return "nothing_to_report" if result.nothing_to_report else "no_trades_found"


def _save_transaction(
    conn,
    matcher: ScannedNameMatcher,
    *,
    filing_id: int,
    page: int,
    position: str,
    occurrence: int,
    transaction_date: str | None,
    asset: str,
    transaction_type: str,
    amount_range: str,
    owner_type: str | None,
) -> int:
    resolution = resolve_scanned_name(conn, matcher, asset)
    low, high = parse_amount_range(amount_range)
    issuer_id = upsert_issuer(
        conn,
        issuer_name=resolution.get("issuer_name") or asset,
        ticker=resolution.get("ticker"),
        sector=resolution.get("sector"),
        industry=resolution.get("industry"),
        asset_type=resolution.get("asset_type"),
        commit=False,
    )
    transaction_id = insert_transaction(
        conn,
        filing_id=filing_id,
        issuer_id=issuer_id,
        transaction_date=transaction_date,
        owner_type=owner_type,
        asset_name_raw=asset,
        asset_name_normalized=resolution.get("asset_name_normalized"),
        asset_type=resolution.get("asset_type"),
        ticker=resolution.get("ticker"),
        cusip_or_figi=resolution.get("cusip_or_figi"),
        transaction_type=transaction_type,
        amount_low=low,
        amount_high=high,
        amount_range_raw=amount_range,
        confidence_score=float(resolution.get("confidence_score") or 0.0),
        review_status=resolution.get("review_status"),
        source_page=page,
        source_row=position,
        source_hash=make_transaction_source_hash(
            f"scan:{filing_id}", page, transaction_date, asset, transaction_type,
            amount_range, owner_type, occurrence,
        ),
        read_from="scan",
    )
    if resolution.get("review_status") != "exact_match":
        queue_transaction_review(
            conn,
            transaction_id=transaction_id,
            reason="asset_resolution",
            notes=f"Read from a scanned page, no certain company match: {asset}",
            commit=False,
        )
    for tag in ("sector", "industry"):
        if resolution.get(tag):
            insert_transaction_tag(
                conn, transaction_id=transaction_id, tag=tag, value=str(resolution[tag])
            )
    return transaction_id


# --------------------------------------------------------------------------- #
# Review page
# --------------------------------------------------------------------------- #
def list_holds(conn, *, limit: int, offset: int = 0) -> tuple[list[dict[str, Any]], int]:
    total = conn.execute("SELECT COUNT(*) FROM scan_holds WHERE status = 'open'").fetchone()[0]
    rows = conn.execute(
        """
        SELECT h.id, h.reason, h.source_page, h.transaction_date, h.owner_type,
               h.asset_name_raw, h.transaction_type, h.amount_range_raw,
               m.full_name AS member, f.filing_date, f.doc_id
        FROM scan_holds h
        JOIN filings f ON f.id = h.filing_id
        JOIN members m ON m.id = f.member_id
        WHERE h.status = 'open'
        ORDER BY f.filing_date DESC, h.filing_id, h.source_page, CAST(h.source_row AS INTEGER)
        LIMIT ? OFFSET ?
        """,
        (limit, offset),
    ).fetchall()
    return [dict(row) for row in rows], int(total)


def approve_hold(
    conn,
    matcher: ScannedNameMatcher,
    hold_id: int,
    *,
    asset: str,
    transaction_date: str,
    transaction_type: str,
    amount_range: str,
    owner_type: str | None,
) -> int:
    """Turn a held row into a transaction, with the values a person confirmed."""
    hold = _open_hold(conn, hold_id)
    asset = normalize_whitespace(asset)
    if not asset:
        raise ValueError("asset name is required")
    if transaction_type not in TRADE_TYPES:
        raise ValueError(f"trade type must be one of {', '.join(TRADE_TYPES)}")
    if amount_range not in AMOUNTS:
        raise ValueError("amount must be one of the ranges printed on the form")
    try:
        traded = date.fromisoformat(transaction_date)
    except ValueError as exc:
        raise ValueError("transaction date must be YYYY-MM-DD") from exc
    if traded > date.today():
        raise ValueError("transaction date is in the future")

    page, owner = int(hold["source_page"]), owner_type or None
    occurrence = conn.execute(
        """
        SELECT COUNT(*) FROM transactions
        WHERE filing_id = ? AND source_page = ? AND transaction_date = ? AND asset_name_raw = ?
          AND transaction_type = ? AND amount_range_raw = ? AND owner_type = ?
        """,
        (hold["filing_id"], page, traded.isoformat(), asset, transaction_type, amount_range, owner or ""),
    ).fetchone()[0]
    transaction_id = _save_transaction(
        conn, matcher, filing_id=int(hold["filing_id"]), page=page, position=hold["source_row"],
        occurrence=int(occurrence), transaction_date=traded.isoformat(), asset=asset,
        transaction_type=transaction_type, amount_range=amount_range, owner_type=owner,
    )
    _close_hold(conn, hold_id, "approved")
    return transaction_id


def dismiss_hold(conn, hold_id: int) -> None:
    _open_hold(conn, hold_id)
    _close_hold(conn, hold_id, "dismissed")


def _open_hold(conn, hold_id: int):
    hold = conn.execute(
        "SELECT * FROM scan_holds WHERE id = ? AND status = 'open'", (hold_id,)
    ).fetchone()
    if hold is None:
        raise KeyError(f"scanned row {hold_id} is not waiting for confirmation")
    return hold


def _close_hold(conn, hold_id: int, status: str) -> None:
    conn.execute(
        "UPDATE scan_holds SET status = ?, updated_at = datetime('now') WHERE id = ?",
        (status, hold_id),
    )
    conn.commit()
