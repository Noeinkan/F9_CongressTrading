"""Give a ticker to the trades that were waiting for one, or settle them as having none.

    python scripts/settle_open_tickers.py                 # says what would change
    python scripts/settle_open_tickers.py --write         # backs the database up, then writes

Two groups: scanned trades without a ticker, and typed trades in preferred shares, which used to get
the company's ordinary share. Names, dates and amounts are not touched, a scanned trade that has a
ticker keeps it (except an ADR stored under its home-market symbol), and nothing is looked up online. Safe to run again.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from collections import Counter
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["CONGRESS_SKIP_POLYGON_TICKER_DETAILS"] = "1"  # nothing here goes online
os.environ["HOUSE_INGEST_SKIP_EXTERNAL_ASSET_LOOKUP"] = "1"

from src.db import upsert_issuer  # noqa: E402
from src.known_securities import listed_preferred  # noqa: E402
from src.printed_ticker import is_unlisted_class, is_unnamed_preferred, preferred_ticker  # noqa: E402
from src.scan_names import ScannedNameMatcher, is_foreign_line, resolve_scanned_name  # noqa: E402
from src.ticker_lookup import _extract_ticker_from_parentheses, resolve_asset  # noqa: E402

DEFAULT_DB = ROOT / "data" / "db" / "congress_trades.sqlite"


def _is_preferred(name: str) -> bool:
    if preferred_ticker(name) or listed_preferred(name):
        return True
    return (
        is_unnamed_preferred(name) and not _extract_ticker_from_parentheses(name) and not is_unlisted_class(name)
    )


def settle(conn) -> Counter:
    """Both groups. The caller commits."""
    matcher = ScannedNameMatcher(conn)
    rows = conn.execute(
        """
        SELECT id, asset_name_raw, ticker, review_status, read_from FROM transactions
        """
    ).fetchall()
    stats: Counter = Counter()
    found: dict[tuple[str, str], dict] = {}
    for row in rows:
        name, scanned = row["asset_name_raw"], row["read_from"] == "scan"
        wanted = not row["ticker"] or is_foreign_line(name, row["ticker"]) if scanned else _is_preferred(name)
        if not wanted:
            continue
        key = (row["read_from"], name)
        if key not in found:
            found[key] = resolve_scanned_name(conn, matcher, name) if scanned else resolve_asset(conn, name, commit=False)
        new, status = found[key]["ticker"] or "", found[key]["review_status"]
        group = "scanned" if scanned else "preferred"
        if new == row["ticker"] and status == row["review_status"]:
            stats[f"{group}: unchanged"] += 1
            continue
        issuer_id = upsert_issuer(
            conn, issuer_name=found[key]["issuer_name"] or name, ticker=new, sector=found[key]["sector"],
            industry=found[key]["industry"], asset_type=found[key]["asset_type"], commit=False,
        )
        conn.execute(
            """
            UPDATE transactions
            SET asset_name_normalized = ?, issuer_id = ?, asset_type = ?, ticker = ?, cusip_or_figi = ?,
                confidence_score = ?, review_status = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (found[key]["asset_name_normalized"], issuer_id, found[key]["asset_type"], new,
             found[key]["cusip_or_figi"] or "", found[key]["confidence_score"], status, row["id"]),
        )
        if status == "exact_match":
            stats["review items settled"] += conn.execute(
                "DELETE FROM review_queue WHERE transaction_id = ? AND reason = 'asset_resolution' AND status = 'open'",
                (row["id"],),
            ).rowcount
        stats[f"{group}: " + ("ticker" if new else "ticker removed" if row["ticker"] else "no ticker, settled")] += 1
    return stats


def main() -> int:
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--db", type=Path, default=DEFAULT_DB)
    args.add_argument("--write", action="store_true")
    opts = args.parse_args()
    conn = sqlite3.connect(opts.db, timeout=60)
    conn.row_factory = sqlite3.Row
    if opts.write:
        backup = opts.db.with_name(f"{opts.db.stem}.before-open-tickers-{date.today():%Y%m%d}.sqlite")
        if backup.exists():
            print(f"backup already there, kept: {backup}")
        else:
            with sqlite3.connect(backup) as copy:
                conn.backup(copy)
            print(f"backup: {backup}")
    conn.execute("BEGIN IMMEDIATE")
    try:
        trades = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        stats = settle(conn)
        if conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] != trades:
            raise RuntimeError("the number of trades changed")
        conn.commit() if opts.write else conn.rollback()
    except BaseException:
        conn.rollback()
        raise
    print("written" if opts.write else "nothing written (use --write)", dict(sorted(stats.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
