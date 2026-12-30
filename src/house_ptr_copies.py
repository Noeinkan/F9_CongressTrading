"""One House PTR, one filing: a filing is its document number, not the path of its PDF.

The live database was started from the PC's. Its filings carried ``C:\\Users\\...`` paths, so the
server did not recognise its own PDFs, read them again and stored 1,587 of them twice (Dec 2026).
"""
from __future__ import annotations

from pathlib import Path

from .db import mark_file_ingested
from .utils import sha256_file


def _stored_copies(conn, doc_id: str) -> list:
    return conn.execute(
        """
        SELECT f.id, f.raw_document_path, f.source_hash,
               (SELECT COUNT(*) FROM transactions t WHERE t.filing_id = f.id) AS trades
        FROM filings f
        WHERE f.chamber = 'House' AND f.filing_type = 'PTR' AND f.doc_id = ?
        ORDER BY trades DESC, f.id DESC
        """,
        (doc_id,),
    ).fetchall()


def adopt_moved_ptr(conn, pdf_path: Path) -> bool:
    """Point a filing stored from another path at this PDF. True: already read, nothing to parse."""
    copies = _stored_copies(conn, pdf_path.stem)
    if not copies or any(row["raw_document_path"] == str(pdf_path) for row in copies):
        return False
    stored = copies[0]
    conn.execute(
        "UPDATE filings SET raw_document_path = ?, updated_at = datetime('now') WHERE id = ?",
        (str(pdf_path), stored["id"]),
    )
    conn.commit()
    sha = sha256_file(pdf_path)
    if not stored["trades"] or stored["source_hash"] != sha:
        return False
    mark_file_ingested(conn, str(pdf_path), sha)
    return True


def drop_moved_ptr_copies(conn) -> dict[str, int]:
    """Delete the second copy of a PTR whose PDF is on this machine under another path.

    The copy whose file is here is kept as it is. Rows are not merged: the other copy may come from
    an older parser, and its misread lines ("SP ServiceNow") would enter as extra trades. A copy is
    left alone when it is not the same document, when only it has trades, or when someone has
    already decided on one of its rows in Review.
    """
    stats = {"filings": 0, "transactions": 0, "left": 0}
    doc_ids = [
        row["doc_id"]
        for row in conn.execute(
            """
            SELECT doc_id FROM filings
            WHERE chamber = 'House' AND filing_type = 'PTR' AND doc_id <> ''
            GROUP BY doc_id HAVING COUNT(DISTINCT raw_document_path) > 1
            """
        ).fetchall()
    ]
    try:
        for doc_id in doc_ids:
            copies = _stored_copies(conn, doc_id)
            here = [row for row in copies if Path(row["raw_document_path"]).is_file()]
            if not here:
                stats["left"] += len(copies) - 1
                continue
            kept = here[0]
            for other in copies:
                if other["id"] == kept["id"]:
                    continue
                decided = conn.execute(
                    """
                    SELECT 1 FROM review_queue r JOIN transactions t ON t.id = r.transaction_id
                    WHERE t.filing_id = ? AND r.status <> 'open' LIMIT 1
                    """,
                    (other["id"],),
                ).fetchone()
                same = kept["source_hash"] and kept["source_hash"] == other["source_hash"]
                if not same or decided or (other["trades"] and not kept["trades"]):
                    stats["left"] += 1
                    continue
                rows = "(SELECT id FROM transactions WHERE filing_id = ?)"
                conn.execute(f"DELETE FROM review_queue WHERE transaction_id IN {rows}", (other["id"],))
                conn.execute(f"DELETE FROM transaction_tags WHERE transaction_id IN {rows}", (other["id"],))
                for table in ("scan_holds", "scan_filings", "transactions"):
                    conn.execute(f"DELETE FROM {table} WHERE filing_id = ?", (other["id"],))
                conn.execute("DELETE FROM filings WHERE id = ?", (other["id"],))
                stats["filings"] += 1
                stats["transactions"] += other["trades"]
    except Exception:
        conn.rollback()
        raise
    conn.commit()
    return stats
