"""data/db/recent_trades.json, the file SearchForAlpha's digest reads, and the price check."""
from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Barrier, Lock

import pytest

from src import recent_trades_export
from src.db import get_connection
from src.polygon_prices import yahoo_cache_problem
from src.recent_trades_export import export_recent_trades, trade_side

TODAY = date(2026, 12, 14)
NIGHTLY_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "nightly_ingest.sh"


def _seed(rows: list[tuple]) -> None:
    """rows: (filed, traded, ticker, asset, type, low, high, range_raw, hash)"""
    conn = get_connection()
    conn.execute(
        "INSERT INTO members (id, full_name, normalized_name, chamber, state) VALUES (1, 'Hon. Jane Doe', 'jane doe', 'House', 'VT')"
    )
    for n, (filed, traded, ticker, asset, kind, low, high, raw, key) in enumerate(rows, start=1):
        conn.execute(
            "INSERT INTO filings (id, member_id, chamber, filing_type, filing_date, source_url, doc_id, raw_document_path)"
            " VALUES (?, 1, 'House', 'PTR', ?, '', ?, '')",
            (n, filed, str(n)),
        )
        conn.execute(
            "INSERT INTO transactions (filing_id, transaction_date, asset_name_raw, asset_name_normalized, ticker,"
            " transaction_type, amount_low, amount_high, amount_range_raw, source_hash)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (n, traded, asset, asset.lower(), ticker, kind, low, high, raw, key),
        )
    conn.commit()
    conn.close()


@pytest.mark.parametrize(
    ("raw", "side"),
    [("P", "buy"), ("S (partial)", "sell"), ("S (Sell)", "sell"), ("E", "exchange"), ("", ""), ("unknown", "")],
)
def test_side(raw, side):
    assert trade_side(raw) == side


def test_feed_holds_recent_trades_with_the_dashboards_repairs(tmp_path):
    _seed(
        [
            ("2026-12-10", "2026-11-20", "aapl", "Apple Inc", "P", 1001, 15000, "$1,001 - $15,000", "h1"),
            # A truncated range and a bank's structured note: both repaired by _prepare_transactions.
            ("2026-12-11", "2026-11-21", "MSFT", "Microsoft", "S (partial)", 15001, 5, "$15,001 - 5", "h2"),
            ("2026-12-11", "2026-11-21", "GS", "Goldman Sachs structured notes linked to S&P 500", "P", 1001, 15000, "", "h3"),
            ("2026-05-01", "2026-04-20", "AAPL", "Apple Inc", "P", 1001, 15000, "", "old"),
        ]
    )
    target = tmp_path / "recent_trades.json"
    assert export_recent_trades(target, today=TODAY).startswith("3 trades filed since 2026-10-15")

    feed = json.loads(target.read_text(encoding="utf-8"))
    assert feed["version"] == recent_trades_export.VERSION and feed["since"] == "2026-10-15"
    trades = {trade["source_hash"]: trade for trade in feed["trades"]}
    assert set(trades) == {"h1", "h2", "h3"}
    apple = trades["h1"]
    assert (apple["member"], apple["ticker"], apple["side"]) == ("Hon. Jane Doe", "AAPL", "buy")
    assert (apple["filing_date"], apple["transaction_date"]) == ("2026-12-10", "2026-11-20")
    assert (apple["amount_low"], apple["amount_high"]) == (1001, 15000)
    assert apple["disclosure_url"].endswith("/2026/1.pdf")
    assert trades["h2"]["side"] == "sell" and trades["h2"]["amount_high"] != 5
    assert trades["h3"]["ticker"] == ""
    assert not list(tmp_path.glob("*.tmp"))


def test_overlapping_exports_each_publish_a_complete_feed(tmp_path, monkeypatch):
    _seed([("2026-12-10", "2026-11-20", "AAPL", "Apple Inc", "P", 1001, 15000, "", "h1")])
    target = tmp_path / "recent_trades.json"
    frame, source = recent_trades_export.repository._load_transactions_uncached()
    monkeypatch.setattr(
        recent_trades_export.repository, "_load_transactions_uncached", lambda: (frame, source)
    )
    ready = Barrier(2, timeout=10)
    publish_lock = Lock()
    replace = os.replace

    def replace_when_both_exports_are_ready(tmp, destination):
        ready.wait()
        with publish_lock:
            replace(tmp, destination)
            feed = json.loads(target.read_text(encoding="utf-8"))
            assert [trade["source_hash"] for trade in feed["trades"]] == ["h1"]

    monkeypatch.setattr(recent_trades_export.os, "replace", replace_when_both_exports_are_ready)
    with ThreadPoolExecutor(max_workers=2) as workers:
        exports = [workers.submit(export_recent_trades, target, today=TODAY) for _ in range(2)]
        for export in exports:
            assert export.result().startswith("1 trades filed")
    assert not list(tmp_path.glob("*.tmp"))


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")
def test_feed_is_readable_by_the_lab_container(tmp_path):
    _seed([("2026-12-10", "2026-11-20", "AAPL", "Apple Inc", "P", 1001, 15000, "", "h1")])
    before = os.umask(0o077)  # what nightly_ingest.sh sets
    try:
        export_recent_trades(tmp_path / "recent_trades.json", today=TODAY)
    finally:
        os.umask(before)
    assert (tmp_path / "recent_trades.json").stat().st_mode & 0o777 == 0o644


def test_an_empty_database_leaves_the_old_file(tmp_path):
    target = tmp_path / "recent_trades.json"
    target.write_text("yesterday", encoding="utf-8")
    with pytest.raises(RuntimeError):
        export_recent_trades(target, today=TODAY)
    assert target.read_text(encoding="utf-8") == "yesterday"


def test_price_check_fails_when_most_tickers_stand_still():
    conn = get_connection()
    add = "INSERT INTO yahoo_daily_bar_cache (ticker, bar_date, close) VALUES (?, ?, 1)"
    assert "0 of 0" in yahoo_cache_problem(conn, as_of=TODAY)
    conn.executemany(add, [("AAPL", "2026-12-11"), ("OLD1", "2026-08-03"), ("OLD2", "2026-08-03")])
    assert "only 1 of 3" in yahoo_cache_problem(conn, as_of=TODAY)
    conn.execute(add, ("OLD1", "2026-12-11"))
    assert yahoo_cache_problem(conn, as_of=TODAY) == ""
    conn.close()


def test_nightly_script_writes_the_feed_before_the_digest_and_prices_last():
    text = NIGHTLY_SCRIPT.read_text(encoding="utf-8")
    steps = ["src.main ingest-all", "src.main export-recent-trades", "scripts/run_alpha_flow.sh\"", "src.main warm-yahoo-price-cache"]
    positions = [text.index(step) for step in steps]
    assert positions == sorted(positions)
