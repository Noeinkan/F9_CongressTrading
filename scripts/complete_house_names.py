"""Read every stored House PDF again and give its trades the whole name and the printed ticker.

    python scripts/complete_house_names.py                 # says what would change
    python scripts/complete_house_names.py --write         # backs the database up, then writes

One transaction: it all lands or none of it does. About a minute with four workers.
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["CONGRESS_SKIP_POLYGON_TICKER_DETAILS"] = "1"  # nothing here goes online

from src.house_ptr_names import complete_house_names, forget_cut_names  # noqa: E402
from src.parse_ptr import parse_ptr_pdf  # noqa: E402

DEFAULT_DB = ROOT / "data" / "db" / "congress_trades.sqlite"


def _read(job: tuple[int, str, str]) -> tuple[int, str, list[dict] | None]:
    filing_id, sha, path = job
    try:
        return filing_id, sha, parse_ptr_pdf(Path(path))[1]
    except Exception as exc:  # one unreadable PDF must not stop the others
        print(f"not read: {path}: {exc}", file=sys.stderr)
        return filing_id, sha, None


def main() -> int:
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--db", type=Path, default=DEFAULT_DB)
    args.add_argument("--write", action="store_true")
    args.add_argument("--workers", type=int, default=4)
    opts = args.parse_args()

    conn = sqlite3.connect(opts.db, timeout=60)
    conn.row_factory = sqlite3.Row
    jobs = [
        (row["id"], row["source_hash"], row["raw_document_path"])
        for row in conn.execute(
            """
            SELECT id, source_hash, raw_document_path FROM filings f
            WHERE chamber = 'House' AND filing_type = 'PTR' AND lower(raw_document_path) LIKE '%.pdf'
              AND EXISTS (SELECT 1 FROM transactions t WHERE t.filing_id = f.id AND t.read_from = '')
            """
        )
        if Path(row["raw_document_path"]).is_file()
    ]
    with ProcessPoolExecutor(max_workers=opts.workers) as pool:
        read = list(pool.map(_read, jobs, chunksize=8))

    if opts.write:
        backup = opts.db.with_name(f"{opts.db.stem}.before-whole-names-{date.today():%Y%m%d}.sqlite")
        if backup.exists():
            print(f"backup already there, kept: {backup}")
        else:
            with sqlite3.connect(backup) as copy:
                conn.backup(copy)
            print(f"backup: {backup}")

    def names() -> set[str]:
        return {row[0] for row in conn.execute("SELECT DISTINCT asset_name_raw FROM transactions")}

    total: Counter = Counter()
    conn.execute("BEGIN IMMEDIATE")
    try:
        trades = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
        before = names()
        for filing_id, sha, rows in read:
            total["filings"] += 1
            if rows is None:
                total["filings not read"] += 1
            else:
                total += complete_house_names(conn, filing_id, sha, rows)
        total["old guesses forgotten"] = forget_cut_names(conn, before - names())
        if conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] != trades:
            raise RuntimeError("the number of trades changed")
        conn.commit() if opts.write else conn.rollback()
    except BaseException:
        conn.rollback()
        raise
    print("written" if opts.write else "nothing written (use --write)", dict(total))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
