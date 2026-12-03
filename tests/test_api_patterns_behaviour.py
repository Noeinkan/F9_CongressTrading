"""/api/patterns/behaviour and /behaviour_backtest on a synthetic dataset."""
from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api import repository
from src.api.app import create_app
from tests.test_behaviour_patterns import BIG, _frame, _monthly, _row


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("APP_USERNAME", "analyst")
    monkeypatch.setenv("APP_PASSWORD", "secret123")
    monkeypatch.setenv("APP_SESSION_SECRET", "test-secret")
    rows = [_row("Zed", "OLD", "P", "2023-01-02", "2023-01-10")]
    rows += _monthly("Alice", "AAA", "P", "2024-01-05", 12)
    rows.append(_row("Alice", "NVDA", "P", "2025-01-10", "2025-01-25", amount=BIG))
    rows += [
        _row("Ann", "RARE", "P", "2025-01-03", "2025-01-20"),
        _row("Ben", "RARE", "P", "2025-01-05", "2025-01-22"),
        _row("Cal", "RARE", "P", "2025-01-07", "2025-01-24"),
    ]
    frame = repository._prepare_transactions(_frame(rows))
    empty = frame.iloc[:0]
    monkeypatch.setattr(
        repository,
        "load_dataset",
        lambda: {
            "transactions": frame,
            "review": empty,
            "transaction_source": "test",
            "review_source": "test",
            "ready": True,
        },
    )
    c = TestClient(create_app())
    return c


def _login(client: TestClient) -> None:
    assert client.post("/api/login", json={"username": "analyst", "password": "secret123"}).status_code == 200


def test_behaviour_requires_auth(client):
    assert client.get("/api/patterns/behaviour").status_code == 401
    assert client.get("/api/patterns/behaviour_backtest").status_code == 401


def test_behaviour_payload(client):
    _login(client)
    data = client.get("/api/patterns/behaviour?window_days=30&lookback=0").json()
    assert data["ready"] is True and data["as_of"] == "2025-01-25"
    assert [r["ticker"] for r in data["unusual_trades"]] == ["NVDA"]
    trade = data["unusual_trades"][0]
    assert trade["level"] == "Very unusual" and trade["size_flag"] is True
    assert "times their typical trade" in trade["explanation"]
    assert data["shared_timing"][0]["evidence"] == "Unusual timing"
    assert set(data["notes"]) == {"method", "holdings", "coordination"}
    assert data["thresholds"]["size_multiple"] == 4.0


def test_behaviour_threshold_override_and_as_of(client):
    _login(client)
    strict = client.get("/api/patterns/behaviour?window_days=30&lookback=0&size_multiple=50").json()
    assert strict["unusual_trades"] == [] and strict["thresholds"]["size_multiple"] == 50
    early = client.get("/api/patterns/behaviour?window_days=30&lookback=0&as_of=2025-01-23").json()
    assert early["unusual_trades"] == [] and early["shared_timing"] == []


def test_behaviour_validation(client):
    _login(client)
    assert client.get("/api/patterns/behaviour?as_of=yesterday").status_code == 422
    assert client.get("/api/patterns/behaviour?size_multiple=1").status_code == 422
    assert client.get("/api/patterns/behaviour?window_days=1000").status_code == 422
    assert client.get("/api/patterns/behaviour_backtest?start=2025-02-01&end=2025-01-01").status_code == 422


def test_behaviour_backtest_shape(client, monkeypatch):
    monkeypatch.setattr("src.api._behaviour_backtest.load_closes_bulk", lambda tickers: {})
    # run_backtest binds the loader as a default argument; patch the call site too.
    from src.api import _behaviour_analytics

    real = _behaviour_analytics.run_backtest
    monkeypatch.setattr(
        _behaviour_analytics,
        "run_backtest",
        lambda *a, **k: real(*a, closes_loader=lambda tickers: {}, **k),
    )
    _login(client)
    data = client.get("/api/patterns/behaviour_backtest?horizon_days=30").json()
    assert data["end"] == "2025-01-25" and data["start"] == "2023-01-25"
    labels = [g["group"] for g in data["groups"]]
    assert labels[:4] == ["Unusual trades", "Much larger than usual", "Against usual direction", "Ordinary trades"]
    assert data["groups"][0]["trades"] == 1 and data["groups"][0]["with_prices"] == 0
    assert "Not investment advice" in data["note"]
    assert pd.Timestamp(data["start"]) < pd.Timestamp(data["end"])
