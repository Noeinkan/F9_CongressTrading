"""The card that shows who is followed, and the working behind each result."""
from __future__ import annotations

import pytest

from src.api import _followed_people as fp
from src.api import _timing_skill as ts
from src.notify import following
from tests.test_api_patterns_behaviour import _login, client  # noqa: F401 (fixture)
from tests.test_behaviour_patterns import _frame
from tests.test_timing_skill import BARS, _trade


@pytest.fixture()
def frame(monkeypatch):
    """Pelosi buys at the low and sells beside it on one day, then buys at the high."""
    monkeypatch.setattr(ts, "load_closes_bulk", lambda tickers: BARS)
    monkeypatch.setattr(following, "rank_members", lambda f, **kw: {"Ann": ["#1 by result: +9.0% vs S&P 500"]})
    rows = [
        _trade("Hon. Nancy Pelosi", "P", 120),
        _trade("Hon. Nancy Pelosi", "S", 120),
        _trade("Hon. Nancy Pelosi", "P", 150),
        _trade("Hon. Nancy Pelosi", "P", 890),
        _trade("Ann", "P", 120),
        _trade("Nobody", "P", 120),
    ]
    return _frame(rows)


@pytest.mark.parametrize("horizon", [90, 365])
def test_the_listed_trades_add_up_to_the_result(frame, horizon):
    data = fp.followed_trades_payload(frame, "Hon. Nancy Pelosi", horizon)
    assert len(data["rows"]) == 3 and data["not_counted"] == 1
    for r in data["rows"]:
        gap = 100 * (r["to_close"] / r["from_close"] - r["spy_to"] / r["spy_from"])
        assert r["edge_pct"] == pytest.approx(gap if r["direction"] == "buy" else -gap, abs=0.01)
    # Two opposite trades on one day cancel out and count as a single day.
    days = {r["transaction_date"]: r["day_avg_pct"] for r in data["rows"]}
    assert len(days) == data["result"]["days"] == 2
    assert sum(days.values()) == pytest.approx(data["days_sum_pct"], abs=0.02)
    assert sum(days.values()) / 2 == pytest.approx(data["result"]["edge_pct"], abs=0.06)
    assert data["purchases"]["trades"] == 2 and data["sales"]["trades"] == 1


def test_the_result_is_the_one_the_ranking_uses(frame):
    ranked = {r["member"]: r["edge_pct"] for r in ts.timing_payload(frame, ticker="WAVE")["rows"]}
    shown = {r["member"]: r["short"]["edge_pct"] for r in fp.followed_payload(frame)["rows"]}
    assert shown == {m: ranked[m] for m in shown}


def test_the_list_says_why_and_leaves_everyone_else_out(frame):
    data = fp.followed_payload(frame)
    assert {r["member"]: r["reasons"] for r in data["rows"]} == {
        "Hon. Nancy Pelosi": ["on your list"],
        "Ann": ["#1 by result"],
    }
    assert "Steil" in data["missing"] and "Nancy Pelosi" not in data["missing"]


def test_nobody_and_no_trades_are_not_errors(frame):
    assert fp.followed_payload(frame.iloc[:0])["rows"] == []
    empty = fp.followed_trades_payload(frame, "Unknown", 90)
    assert empty["rows"] == [] and empty["result"]["edge_pct"] is None


def test_endpoints(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ts, "load_closes_bulk", lambda tickers: {})
    assert client.get("/api/patterns/followed").status_code == 401
    assert client.get("/api/patterns/followed/trades?member=Ann").status_code == 401
    _login(client)
    assert client.get("/api/patterns/followed").json()["ready"] is True
    data = client.get("/api/patterns/followed/trades?member=Ann&horizon=365").json()
    assert data["horizon_days"] == 365 and data["rows"] == []
    assert client.get("/api/patterns/followed/trades?member=Ann&horizon=30").status_code == 422
