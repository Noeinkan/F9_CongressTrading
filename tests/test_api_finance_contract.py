"""The ticker route as the Noein Agents bot reads it (NOI-115 finance contract v1).

G7 service token, G5 explicit ``status``, G4 ``data_updated_at``, G6 share-class
spelling. The dataset is a two-row frame injected through ``get_slice``, so the
assertions do not depend on what is on disk.
"""
from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from src.api._share_class import ticker_key, ticker_mask
from src.api.app import create_app
from src.api.query import Slice, get_slice
from src.api.repository import _prepare_transactions
from src.api.security import service_caller

TOKEN = "t" * 40


@pytest.fixture
def auth_env(monkeypatch):
    monkeypatch.setenv("APP_USERNAME", "analyst")
    monkeypatch.setenv("APP_PASSWORD", "secret123")
    monkeypatch.setenv("APP_SESSION_SECRET", "test-secret")
    monkeypatch.setenv("APP_SERVICE_TOKEN", TOKEN)


@pytest.fixture
def status_file(monkeypatch, tmp_path):
    path = tmp_path / "nightly_status.json"
    monkeypatch.setattr("src.nightly_status.STATUS_FILE", path)
    return path


def _frame() -> pd.DataFrame:
    rows = [
        {"member": "A Member", "chamber": "House", "party": "D", "ticker": "BRK.B",
         "transaction_type": "P", "transaction_date": "2026-03-02", "filing_date": "2026-03-20",
         "amount_low": 1001, "amount_high": 15000, "amount_range_raw": "$1,001 - $15,000",
         "issuer_name": "Berkshire Hathaway Inc", "asset_name_raw": "Berkshire Hathaway (BRK.B) [ST]"},
        {"member": "B Member", "chamber": "Senate", "party": "R", "ticker": "BRK-B",
         "transaction_type": "S", "transaction_date": "2026-05-04", "filing_date": "2026-05-30",
         "amount_low": 15001, "amount_high": 50000, "amount_range_raw": "$15,001 - $50,000",
         "issuer_name": "Berkshire Hathaway Inc", "asset_name_raw": "Berkshire Hathaway Inc"},
    ]
    return _prepare_transactions(pd.DataFrame(rows))


def _client(frame: pd.DataFrame | None) -> TestClient:
    app = create_app()
    data = frame if frame is not None else pd.DataFrame()

    def fake_slice() -> Slice:
        return Slice(
            transactions=data, filtered=data, review=pd.DataFrame(),
            transaction_source="test", review_source="test", ready=not data.empty,
        )

    app.dependency_overrides[get_slice] = fake_slice
    return TestClient(app)


def _bearer(token: str = TOKEN) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# --- G7: service token -------------------------------------------------------

def test_token_reads_ticker_detail(auth_env, status_file):
    r = _client(_frame()).get("/api/tickers/BRK.B", headers=_bearer())
    assert r.status_code == 200


def test_wrong_or_missing_token_is_refused(auth_env, status_file):
    client = _client(_frame())
    assert client.get("/api/tickers/BRK.B").status_code == 401
    assert client.get("/api/tickers/BRK.B", headers=_bearer("x" * 40)).status_code == 401
    assert client.get("/api/tickers/BRK.B", headers={"Authorization": f"Basic {TOKEN}"}).status_code == 401


def test_token_opens_nothing_outside_ticker_reads(auth_env, status_file):
    client = _client(_frame())
    assert client.get("/api/tickers", headers=_bearer()).status_code == 401
    assert client.get("/api/admin/nightly-status", headers=_bearer()).status_code == 401
    assert client.get("/api/members/summary", headers=_bearer()).status_code == 401
    assert client.get("/api/home/summary", headers=_bearer()).status_code == 401


def _request(method: str, path: str, token: str = TOKEN) -> Request:
    return Request({
        "type": "http", "method": method, "path": path, "query_string": b"",
        "headers": [(b"authorization", f"Bearer {token}".encode())],
    })


def test_service_caller_rules(auth_env):
    assert service_caller(_request("GET", "/api/tickers/AAPL")) == "service"
    assert service_caller(_request("HEAD", "/api/tickers/AAPL")) == "service"
    assert service_caller(_request("POST", "/api/tickers/AAPL")) is None
    assert service_caller(_request("GET", "/api/review/queue")) is None


def test_token_is_off_when_unset(auth_env, monkeypatch):
    monkeypatch.delenv("APP_SERVICE_TOKEN")
    assert service_caller(_request("GET", "/api/tickers/AAPL", token="")) is None


def test_short_token_refuses_to_start(auth_env, monkeypatch):
    monkeypatch.setenv("APP_SERVICE_TOKEN", "short")
    with pytest.raises(ValueError, match="APP_SERVICE_TOKEN"):
        create_app()


# --- G5 status and G4 data_updated_at -----------------------------------------

def test_status_not_loaded(auth_env, status_file):
    data = _client(None).get("/api/tickers/AAPL", headers=_bearer()).json()
    assert data["status"] == "not_loaded"
    assert data["ready"] is False


def test_status_no_data(auth_env, status_file):
    data = _client(_frame()).get("/api/tickers/AAPL", headers=_bearer()).json()
    assert data["status"] == "no_data"
    assert data["ready"] is False


def test_status_ok(auth_env, status_file):
    data = _client(_frame()).get("/api/tickers/BRK.B", headers=_bearer()).json()
    assert data["status"] == "ok"
    assert data["ready"] is True


def test_data_updated_at_unknown_without_a_nightly_record(auth_env, status_file):
    data = _client(_frame()).get("/api/tickers/BRK.B", headers=_bearer()).json()
    assert data["data_updated_at"] is None


def test_data_updated_at_is_last_finished_night(auth_env, status_file):
    status_file.write_text(json.dumps({
        "status": "ok", "started_at": "2026-12-20T02:00:00+00:00",
        "finished_at": "2026-12-20T02:20:00+00:00", "last_update_at": "2026-12-20T02:20:00+00:00",
    }), encoding="utf-8")
    data = _client(_frame()).get("/api/tickers/BRK.B", headers=_bearer()).json()
    assert data["data_updated_at"] == "2026-12-20T02:20:00+00:00"


# --- G6 share-class spelling --------------------------------------------------

def test_ticker_key_and_mask():
    assert ticker_key(" brk-b ") == ticker_key("BRK.B") == "BRK.B"
    frame = pd.DataFrame({"ticker": ["BRK.B", "BRK-B", "brk-b", "BRK.A", "AAPL"]})
    assert ticker_mask(frame, "BRK.B").tolist() == [True, True, True, False, False]


@pytest.mark.parametrize("spelling", ["BRK.B", "BRK-B", "brk-b"])
def test_either_spelling_finds_both_trades(auth_env, status_file, spelling):
    data = _client(_frame()).get(f"/api/tickers/{spelling}", headers=_bearer()).json()
    assert data["status"] == "ok"
    assert data["transactions_total"] == 2
    assert data["kpis"]["members"] == 2
    assert data["ticker"] == spelling.upper()
