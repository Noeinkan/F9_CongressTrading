"""Markers of the price-and-trade overlay chart."""
from __future__ import annotations

import pandas as pd
import pytest

from src.api import _tickers_analytics as ta


def _overlay(monkeypatch, **over):
    bars = pd.DataFrame(
        {"date": ["2026-11-25", "2026-11-27", "2026-11-30"], "close": [80.0, 90.0, 100.0]}
    )
    monkeypatch.setattr(ta, "load_bars_live", lambda t: bars)
    row = {
        "ticker": "ANT", "member": "Jane Doe", "transaction_date": "2026-11-27",
        "filing_date": "2026-11-28", "transaction_type": "P", "owner_type": "spouse",
        "amount_low": 1001.0, "amount_high": 15000.0, "amount_range_raw": "$1,001 - $15,000",
        "asset_name_raw": "Anthropic", "asset_type": "stock", "read_from": "",
    } | over
    frame = pd.DataFrame([row])
    for col in ("transaction_date", "filing_date"):
        frame[col] = pd.to_datetime(frame[col])
    return ta.polygon_price_overlay(frame, "ANT")["trades"][0]


def test_marker_carries_the_trade_details(monkeypatch):
    t = _overlay(monkeypatch)
    assert (t["session"], t["y"]) == ("2026-11-27", 90.0)
    assert (t["filing_date"], t["filing_session"], t["filing_y"]) == ("2026-11-28", "2026-11-30", 100.0)
    assert t["owner_type"] == "spouse" and t["amount_high"] == 15000.0
    assert t["return_pct"] == pytest.approx(11.111, abs=0.01)


def test_day_without_trading_uses_the_next_session_like_the_table(monkeypatch):
    t = _overlay(monkeypatch, transaction_date="2026-11-26")
    assert (t["transaction_date"], t["session"], t["y"]) == ("2026-11-26", "2026-11-27", 90.0)


def test_trade_older_than_the_prices_is_not_placed(monkeypatch):
    t = _overlay(monkeypatch, transaction_date="2025-01-10")
    assert t["y"] is None and t["session"] is None and t["return_pct"] is None


def test_missing_filing_date_and_amount_stay_empty(monkeypatch):
    t = _overlay(monkeypatch, filing_date=None, amount_high=None, amount_low=None)
    assert t["filing_date"] is None and t["filing_y"] is None and t["amount_high"] is None


def test_nothing_is_claimed_past_the_last_price(monkeypatch):
    t = _overlay(monkeypatch, transaction_date="2026-12-01", filing_date="2026-12-02")
    assert t["y"] == 100.0 and t["return_pct"] is None and t["filing_y"] is None
