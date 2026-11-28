"""Rolling-months lookback (``lookback=3m`` / ``6m``) — the top-bar period filter."""
from __future__ import annotations

from datetime import date as real_date

import pandas as pd
import pytest
from fastapi import HTTPException

from src.api.query import parse_lookback
from src.api.repository import filter_by_lookback, filter_last_months


class _FixedDate:
    @staticmethod
    def today():
        return real_date(2026, 11, 28)


def _frame(*dates: str) -> pd.DataFrame:
    return pd.DataFrame({"transaction_date": list(dates), "ticker": ["X"] * len(dates)})


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, (None, None)),
        ("", (None, None)),
        ("0", (None, None)),
        ("all", (None, None)),
        ("1", (1, None)),
        ("5", (5, None)),
        ("3m", (None, 3)),
        ("6M", (None, 6)),
    ],
)
def test_parse_lookback(raw, expected):
    assert parse_lookback(raw) == expected


@pytest.mark.parametrize("raw", ["abc", "3w", "0m", "-1", "999m"])
def test_parse_lookback_rejects_garbage(raw):
    with pytest.raises(HTTPException) as exc:
        parse_lookback(raw)
    assert exc.value.status_code == 422


def test_last_months_is_a_rolling_window_ending_today(monkeypatch):
    monkeypatch.setattr("src.api.repository.date", _FixedDate)
    frame = _frame("2026-11-20", "2026-09-01", "2026-08-27", "2026-05-01")
    kept = filter_last_months(frame, 3)
    assert kept["transaction_date"].tolist() == ["2026-11-20", "2026-09-01"]
    kept = filter_last_months(frame, 6)
    assert kept["transaction_date"].tolist() == [
        "2026-11-20",
        "2026-09-01",
        "2026-08-27",
    ]


def test_last_months_falls_back_to_newest_trade_when_window_is_empty(monkeypatch):
    """A stale copy whose newest trade is in June still shows its last 3 months."""
    monkeypatch.setattr("src.api.repository.date", _FixedDate)
    frame = _frame("2026-06-29", "2026-04-10", "2026-03-01")
    kept = filter_last_months(frame, 3)
    assert kept["transaction_date"].tolist() == ["2026-06-29", "2026-04-10"]


def test_months_replace_years_and_keep_quarters(monkeypatch):
    monkeypatch.setattr("src.api.repository.date", _FixedDate)
    frame = _frame("2026-11-20", "2026-09-01", "2025-11-01")
    kept = filter_by_lookback(frame, lookback=5, quarters=[4], months=3)
    assert kept["transaction_date"].tolist() == ["2026-11-20"]


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient

    from src.api.app import create_app

    monkeypatch.setenv("APP_USERNAME", "analyst")
    monkeypatch.setenv("APP_PASSWORD", "secret123")
    monkeypatch.setenv("APP_SESSION_SECRET", "test-secret")
    c = TestClient(create_app())
    assert c.post("/api/login", json={"username": "analyst", "password": "secret123"}).status_code == 200
    return c


@pytest.mark.parametrize("path", ["/api/tickers", "/api/executive/transactions"])
def test_routes_accept_month_tokens_and_reject_garbage(client, path):
    assert client.get(f"{path}?lookback=3m").status_code == 200
    assert client.get(f"{path}?lookback=1").status_code == 200
    assert client.get(f"{path}?lookback=nope").status_code == 422
