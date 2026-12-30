"""Timing score: buy low, sell high, measured on synthetic prices."""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from src.api import _timing_skill as ts
from tests.test_api_patterns_behaviour import _login, client  # noqa: F401 (fixture)
from tests.test_behaviour_patterns import _frame, _row

START = date(2024, 1, 1)
DAYS = [START + timedelta(days=i) for i in range(900)]


def _wave(day: date) -> float:
    """Low at day 0, 60, 120… and high half-way between: a V every 60 days."""
    step = (day - START).days % 60
    return 100.0 + min(step, 60 - step)


BARS = {"WAVE": (DAYS, [_wave(d) for d in DAYS]), "SPY": (DAYS, [100.0] * len(DAYS))}


def _trade(member, kind, offset, ticker="WAVE", **over):
    day = START + timedelta(days=offset)
    return {**_row(member, ticker, kind, day, day + timedelta(days=20)), "asset_type": "equity", **over}


def _score(rows):
    return ts.score_decisions(_frame(rows), closes_loader=lambda tickers: BARS)


@pytest.mark.parametrize(
    ("kind", "offset", "good"), [("P", 120, True), ("P", 150, False), ("S", 150, True), ("S", 120, False)]
)
def test_low_buys_and_high_sales_score_high(kind, offset, good):
    score = _score([_trade("Ann", kind, offset)])["score"].iloc[0]
    assert score > 95 if good else score < 5


def test_a_random_day_scores_fifty_even_in_a_rising_stock():
    rising = {"UP": (DAYS, [100.0 + i for i in range(len(DAYS))])}
    assert ts.price_rank(rising, "UP", DAYS[200]) == pytest.approx(0.5)


def test_trades_without_both_sides_of_the_window_wait():
    out = _score([_trade("Ann", "P", 10), _trade("Ann", "P", 880)])
    assert out["score"].isna().all()


def test_options_are_left_out_and_same_day_trades_are_one_decision():
    out = _score(
        [
            _trade("Ann", "P", 120),
            _trade("Ann", "P", 120),
            _trade("Ann", "S", 120, asset_type="option", asset_name_raw="WAVE Put Option"),
        ]
    )
    assert len(out) == 1


def test_a_bond_under_the_company_ticker_is_left_out_and_a_bond_fund_is_not():
    out = _score(
        [
            _trade("Ann", "P", 120, asset_name_raw="WAVE INTL LLC Rate/Coupon: 5.6% Matures: 2033-09-15"),
            _trade("Bob", "P", 120, asset_name_raw="WAVE CO NOTE CALL MAKE"),
            _trade("Bea", "P", 120, asset_type="bond", asset_name_raw="Wave Inc"),
            _trade("Cat", "P", 120, asset_type="etf", asset_name_raw="Wave 20+ Year Treasury ETF"),
        ]
    )
    assert out["member"].tolist() == ["Cat"]


def test_a_ticker_that_reads_like_a_bond_word_is_still_a_share():
    row = {"ticker": "GO", "asset_type": "equity", "asset_name_raw": "Grocery Outlet Holding Corp. (GO)"}
    assert ts.is_share_or_fund(row)
    assert not ts.is_share_or_fund({**row, "asset_name_raw": "OSHKOSH WIS AREA SCH DIST GO"})


def test_edge_is_measured_against_the_market_and_signed():
    # 90 days after a low the wave is at its high: +30% for a buyer, -30% for a seller.
    out = _score([_trade("Ann", "P", 120), _trade("Bob", "S", 120)]).set_index("member")
    assert out["edge"].round(1).to_dict() == {"Ann": 30.0, "Bob": -30.0}


def _payload(monkeypatch, rows, **kwargs):
    monkeypatch.setattr(ts, "load_closes_bulk", lambda tickers: BARS)
    return ts.timing_payload(_frame(rows), **kwargs)


def test_ranking_needs_enough_trades_and_names_the_verdict(monkeypatch):
    rows = []
    for cycle in range(1, 13):
        for near in (0, 1):
            rows.append(_trade("Good", "P", cycle * 60 + near))
            rows.append(_trade("Bad", "S", cycle * 60 + near))
    rows.append(_trade("Once", "P", 120))
    data = _payload(monkeypatch, rows)
    assert [(r["member"], r["verdict"]) for r in data["rows"]] == [("Good", ts.BETTER), ("Bad", ts.WORSE)]
    assert data["members_checked"] == 3


def test_ticker_view_keeps_people_with_few_trades(monkeypatch):
    rows = [_trade("Once", "P", 120), _trade("Other", "P", 120, ticker="ELSE")]
    data = _payload(monkeypatch, rows, ticker="wave")
    assert [r["member"] for r in data["rows"]] == ["Once"]
    row = data["rows"][0]
    assert row["verdict"] == ts.TOO_FEW and row["ticker_trades"] == 1 and row["ticker_score"] > 95


def test_period_filter(monkeypatch):
    rows = [_trade("Ann", "P", 120), _trade("Ann", "P", 150)]
    data = _payload(monkeypatch, rows, ticker="WAVE", allowed_index=pd.Index([0]))
    assert data["rows"][0]["trades"] == 1


def test_endpoint(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ts, "load_closes_bulk", lambda tickers: {})
    assert client.get("/api/patterns/timing").status_code == 401
    _login(client)
    data = client.get("/api/patterns/timing?ticker=RARE&lookback=0").json()
    assert data["ready"] is True
    assert {r["member"] for r in data["rows"]} == {"Ann", "Ben", "Cal"}
    assert all(r["score"] is None and r["verdict"] == "too_few" for r in data["rows"])
