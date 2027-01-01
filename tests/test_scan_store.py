"""Saving scanned rows: what counts, what waits, and the Review page actions."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src import scan_names
from src.parse_ptr_scan import ScanResult
from src.scan_names import ScannedNameMatcher
from src.scan_store import approve_hold, dismiss_hold, list_holds, store_scan

SEC = {"APPLE INC": "AAPL", "MICROSOFT CORP": "MSFT", "Alphabet Inc.": "GOOGL", "DYNATRACE INC": "DT"}


@pytest.fixture
def conn(monkeypatch, tmp_path):
    from src import config
    from src import db as db_module
    from src.api import repository as repo
    from src.db import get_connection, init_db, insert_filing, upsert_member

    path = tmp_path / "scan.sqlite"
    for module in (config, db_module, repo):
        monkeypatch.setattr(module, "DB_PATH", path)
    monkeypatch.setattr(scan_names, "load_sec_company_tickers_index", lambda: dict(SEC))
    repo.invalidate_data_cache()
    connection = get_connection()
    init_db(connection)
    member = upsert_member(connection, full_name="Hon. Paper Filer", chamber="House", state="TX")
    insert_filing(
        connection, member_id=member, chamber="House", filing_type="PTR", filing_date="2025-09-01",
        doc_id="8220001", source_url="", raw_document_path=str(tmp_path / "8220001.pdf"),
        source_hash="h1",
    )
    yield connection
    connection.close()
    repo.invalidate_data_cache()


def _row(asset="APPLE INC", doubt=None, **changes) -> dict:
    return {
        "transaction_date": "2025-08-01", "asset": asset, "ticker": None, "transaction_type": "P",
        "amount_range": "$1,001 - $15,000", "owner_type": "spouse", "source_page": "2",
        "parse_warning": None, "scan_doubt": doubt, "notified_date": "2025-08-20", **changes,
    }


def _filing_id(conn) -> int:
    return conn.execute("SELECT id FROM filings").fetchone()[0]


def _store(conn, *rows, **result) -> dict:
    return store_scan(
        conn, ScannedNameMatcher(conn), _filing_id(conn), ScanResult(rows=list(rows), pages=3, **result)
    )


def _transactions(conn) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM transactions ORDER BY id")]


def test_clean_rows_are_trades_and_doubtful_rows_wait_outside(conn):
    assert _store(conn, _row(), _row("M1CR0S", doubt="asset name hard to read")) == {"saved": 1, "held": 1}
    [trade] = _transactions(conn)
    assert (trade["ticker"], trade["read_from"], trade["amount_low"]) == ("AAPL", "scan", 1001)
    rows, total = list_holds(conn, limit=10)
    assert total == 1
    assert (rows[0]["reason"], rows[0]["member"]) == ("asset name hard to read", "Hon. Paper Filer")


def test_a_recognised_company_lifts_the_doubt_about_its_name_only(conn):
    rows = (_row(doubt="asset name hard to read"), _row(doubt="amount box unclear"))
    assert _store(conn, *rows) == {"saved": 1, "held": 1}
    assert list_holds(conn, limit=1)[0][0]["reason"] == "amount box unclear"


def test_identical_trades_on_a_page_are_all_kept(conn):
    assert _store(conn, _row(), _row(), _row())["saved"] == 3
    assert len(_transactions(conn)) == 3


def test_storing_twice_does_not_duplicate(conn):
    rows = (_row(), _row(), _row("ODD", doubt="amount box unclear", amount_range=""))
    _store(conn, *rows)
    _store(conn, *rows)
    assert len(_transactions(conn)) == 2
    assert list_holds(conn, limit=10)[1] == 1


def test_filing_with_nothing_to_report_is_remembered(conn):
    _store(conn, nothing_to_report=True)
    assert conn.execute("SELECT status FROM scan_filings").fetchone()[0] == "nothing_to_report"


def test_read_filing_is_not_pending_again(conn, tmp_path):
    from src.ingest_house_scans import pending_filings

    (tmp_path / "8220001.pdf").write_bytes(b"%PDF-1.4")
    assert len(pending_filings(conn)) == 1
    _store(conn, nothing_to_report=True)
    assert pending_filings(conn) == []


def _approve(conn, hold_id, **changes):
    values = dict(
        asset="Microsoft Corp", transaction_date="2025-08-02", transaction_type="S",
        amount_range="$15,001 - $50,000", owner_type=None,
    )
    return approve_hold(conn, ScannedNameMatcher(conn), hold_id, **{**values, **changes})


def test_approved_row_becomes_a_trade_with_the_confirmed_values(conn):
    _store(conn, _row("M1CR0S", doubt="asset name hard to read"))
    hold = list_holds(conn, limit=1)[0][0]
    _approve(conn, hold["id"])
    [trade] = _transactions(conn)
    assert (trade["ticker"], trade["transaction_type"], trade["transaction_date"]) == ("MSFT", "S", "2025-08-02")
    assert list_holds(conn, limit=1)[1] == 0
    with pytest.raises(KeyError):
        _approve(conn, hold["id"])


@pytest.mark.parametrize(
    "bad",
    [{"asset": "  "}, {"transaction_date": "2025-13-01"}, {"transaction_date": "2999-01-01"},
     {"transaction_type": "X"}, {"amount_range": "a lot"}],
)
def test_bad_values_are_refused_and_the_row_keeps_waiting(conn, bad):
    _store(conn, _row("ODD", doubt="amount box unclear"))
    hold = list_holds(conn, limit=1)[0][0]
    with pytest.raises(ValueError):
        _approve(conn, hold["id"], **bad)
    assert list_holds(conn, limit=1)[1] == 1
    assert _transactions(conn) == []


def test_dismissed_row_stays_dismissed_when_the_filing_is_read_again(conn):
    row = _row("NOT A TRADE", doubt="amount box unclear")
    _store(conn, row)
    dismiss_hold(conn, list_holds(conn, limit=1)[0][0]["id"])
    _store(conn, row)
    assert list_holds(conn, limit=1)[1] == 0


@pytest.mark.parametrize(
    ("name", "ticker"),
    [
        ("APPLE INC", "AAPL"),
        ("DYNATRACE INC CMN", "DT"),
        ("MICROSOF CORP", "MSFT"),  # one letter lost
        ("APPLIED MATERIALS", None),  # not in the list: no guess
        ("APPLE INC 3.25% DUE 02/23/26", None),  # a bond is not the stock
        ("AP", None),
        ("MICROSOFT CORPORATI CN", "MSFT"),  # name cut short, worn-out "CMN"
        ("ALPHABET INC. CMN CLASS A", "GOOGL"),
        ("ALPHABET INC. CMN CLASS C", "GOOG"),
        ("ALPHABET INC. CMN", None),  # two symbols, class not stated
        ("CORPORATION CMN", None),
    ],
)
def test_company_matching_never_guesses(conn, name, ticker):
    found = ScannedNameMatcher(conn).ticker_for(name)
    assert (found[0] if found else None) == ticker


def test_symbol_that_contradicts_the_name_is_not_used(conn):
    matcher = ScannedNameMatcher(conn)
    assert scan_names.resolve_scanned_name(conn, matcher, "Apple Inc (AAPL)")["ticker"] == "AAPL"
    assert not scan_names.resolve_scanned_name(conn, matcher, "Apple Inc (DT)")["ticker"]


def test_symbol_after_a_dash_is_read_only_when_known(conn):
    matcher = ScannedNameMatcher(conn)
    read = lambda name: scan_names.resolve_scanned_name(conn, matcher, name)["ticker"]  # noqa: E731
    assert read("Some Trust Units - MSFT") == "MSFT"
    assert not read("Some Trust Units - MSFI")  # misread, or a fund we do not know
    assert not read("CITY REV 5% DUE 2031 - MSFT")  # debt


def test_two_companies_with_near_identical_names_give_no_ticker(conn, monkeypatch):
    monkeypatch.setattr(
        scan_names, "load_sec_company_tickers_index",
        lambda: {"FIRST FINANCIAL BANKS": "AAA", "FIRST FINANCIAL BANKX": "BBB"},
    )
    assert ScannedNameMatcher(conn).ticker_for("FIRST FINANCIAL BANK") is None


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
@pytest.fixture
def client(conn, monkeypatch):
    from src.api.app import create_app

    monkeypatch.setenv("APP_USERNAME", "analyst")
    monkeypatch.setenv("APP_PASSWORD", "secret123")
    monkeypatch.setenv("APP_SESSION_SECRET", "test-secret")
    _store(conn, _row(), _row("M1CR0S", doubt="asset name hard to read"))
    return TestClient(create_app())


def _login(client) -> None:
    assert client.post(
        "/api/login", json={"username": "analyst", "password": "secret123"}
    ).status_code == 200


def test_scans_need_a_login(client):
    assert client.get("/api/review/scans").status_code == 401
    assert client.post("/api/review/scans/1/dismiss").status_code == 401


def test_scan_list_links_to_the_page_of_the_original(client):
    _login(client)
    data = client.get("/api/review/scans").json()
    assert data["total"] == 1
    assert data["rows"][0]["pdf_url"].endswith("/ptr-pdfs/2025/8220001.pdf#page=2")
    assert "S (partial)" in data["trade_types"]


def test_approve_and_dismiss_over_the_api(client, conn):
    _login(client)
    hold = client.get("/api/review/scans").json()["rows"][0]["id"]
    body = {
        "asset_name": "Microsoft Corp", "transaction_date": "2025-08-02",
        "transaction_type": "P", "amount_range": "wrong",
    }
    assert client.post(f"/api/review/scans/{hold}/approve", json=body).status_code == 400
    body["amount_range"] = "$1,001 - $15,000"
    assert client.post(f"/api/review/scans/{hold}/approve", json=body).status_code == 200
    assert client.post(f"/api/review/scans/{hold}/dismiss").status_code == 404
    assert len(_transactions(conn)) == 2


def test_raw_table_says_which_rows_were_scanned(client):
    _login(client)
    [row] = client.get("/api/raw/transactions").json()["rows"]
    assert row["read_from"] == "scan"
