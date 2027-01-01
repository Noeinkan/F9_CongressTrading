"""Trades that were waiting for a ticker: preferred shares, broker spellings, and what never has one."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from src import scan_names
from src.broker_names import loose_key
from src.scan_names import ScannedNameMatcher, resolve_scanned_name
from src.scan_unlisted import unlisted_kind
from src.ticker_lookup import bulk_resolve_unique_assets_for_reconcile, resolve_asset

SEC = {
    "AUTODESK INC": "ADSK", "NVR INC": "NVR", "MERCK & CO INC": "MRK", "LINDE PLC": "LIN", "NETFLIX INC": "NFLX",
    "METLIFE INC": "MET", "ALPHABET INC": "GOOGL", "DUKE ENERGY CORP": "DUK", "ELLINGTON FINANCIAL INC": "EFC",
    "TRITON INTERNATIONAL LTD": "TRTN-PA", "HERMES INTERNATIONAL SA": "HESAF", "RIO TINTO PLC": "RTNTF", "ACME ONE": "AAA", "ACME  ONE INC": "BBB",
}


@pytest.fixture
def conn(monkeypatch, tmp_path):
    from src import config
    from src import db as db_module
    from src import sec_company_tickers, ticker_lookup
    from src.db import get_connection, init_db

    for module in (config, db_module):
        monkeypatch.setattr(module, "DB_PATH", tmp_path / "open.sqlite")
    monkeypatch.setattr(scan_names, "load_sec_company_tickers_index", lambda: dict(SEC))
    monkeypatch.setattr(sec_company_tickers, "load_sec_company_tickers_index", lambda **_: {})
    monkeypatch.setattr(ticker_lookup, "house_ingest_skip_external_asset_lookup", lambda: True)
    connection = get_connection()
    init_db(connection)
    yield connection
    connection.close()


@pytest.mark.parametrize(
    ("name", "ticker"),
    [
        ("Ellington Financial Inc. 7.00% Series D Cumulative Preferred Stock (EFC$D) [ST]", "EFC-PD"),
        ("Bank of America 7.25% Conv Pfd Series L (BAC.PL) [AB]", "BAC-PL"),
        ("Berkshire Hathaway Inc. New Common Stock (BRK.B) [ST]", "BRK.B"),
        ("Strategy Inc - Variable Rate Series A Perpetual Stretch Preferred Stock (STRC) [ST]", "STRC"),
        ("US Bancorp Preferred Series K [OT]", "USB-PP"),
        ("Duke Energy Corp 9.9% Preferred Stock Series Z [OT]", None),  # not the ordinary share
    ],
)
def test_preferred_shares_never_get_the_ordinary_share(conn, name, ticker):
    assert resolve_asset(conn, name)["ticker"] == ticker
    assert bulk_resolve_unique_assets_for_reconcile(conn, [name])[name]["ticker"] == ticker


@pytest.mark.parametrize(
    ("name", "ticker"),
    [
        ("AUTODESK INC DEL PV$O.01", "ADSK"),
        ("NVRINCCMN", "NVR"),
        ("MERCK AND CO INC SHS", "MRK"),
        ("UNDE PLC CMN", "LIN"),  # LI read as U
        ("METUIFE, INC. CMN", "MET"),
        ("NETFLIX INC EXCHANGED FOR EAGLE CAP SELECT EQUITY ETF", "NFLX"),
        ("CROWN CASTLE INTL CORP CMN", "CCI"),  # renamed since
        ("ALPHABETINCSHS CLA", "GOOGL"),
        ("ALPHABET INC CAP STK CL C", "GOOG"),
        ("SPDR Ser Tr S&P 400 Mid Cap Gwth-MDYG", "MDYG"),
        ("VANGUARD INDEX FUNDS S&P SOO ETF", "VOO"),
        ("MORGAN STANLEY PFD USD1.7813 (7.13%) SERIES E", "MS-PE"),
        # Not certain enough, so nobody guesses
        ("ALPHABETINC", None),
        ("VANGUARD LONG TERM TAX", None),
        ("Ishares Tr 3-7 yr Treas Bd ETF - IE I", None),
        ("TRITON INTERNATIONAL LTD CMN CLASS A", "TRTN"),
        ("HERMES INTERNATIONAL SA SPON ADR", None),  # HESAF is the Paris line
        ("RIO TINTO PLC SPONSORED ADR", "RIO"),
        ("ACMEONEINC", None),  # two companies
    ],
)
def test_broker_spellings(conn, name, ticker):
    assert resolve_scanned_name(conn, ScannedNameMatcher(conn), name)["ticker"] == ticker


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("U.S. TREASURY BILL", "bond"),
        ("FORT BEND TEX INDPT SCH", "bond"),
        ("KING CO WA SCH DT#411", "bond"),
        ("CITIGROUP INC. HYBRID PERPETUAL USD", "bond"),
        ("AMGEN INC. 2.0% 01/15/2032 USD", "bond"),
        ("BNP PARIBAS UINKED TO S&P 500 INDEX", "structured_note"),
        ("PUT/XSP @ 645 EXP 04/10/2026", "option"),
        ("JPM 100% US TREAS INSTL SWEEP FD #199", "cash"),
        ("Mays-Allocate 2025 LP", "private_fund"),
        ("AMERICAN WTR WKS CO INC", None),
        ("PORTLAND GEN ELEC CO COM", None),
        ("SCHWAB SHORT TERM U S TREASURY ETF", None),
        ("THE MERGER FUND CL I", None),
        ("ENERGY TRANSFER LP COM UNIT", None),
    ],
)
def test_what_never_has_a_ticker(name, kind):
    assert unlisted_kind(name) == kind


def test_settled_assets_leave_the_review_page(conn):
    found = resolve_scanned_name(conn, ScannedNameMatcher(conn), "MASSACHUSETTS ST GO")
    assert (found["ticker"], found["review_status"], found["asset_type"]) == (None, "exact_match", "bond")


def test_a_loose_match_does_not_overrule_a_doubtful_reading(conn):
    matcher = ScannedNameMatcher(conn)
    assert matcher.ticker_for("UNDE PLC CMN")[0] == "LIN"
    assert not matcher.is_certain("UNDE PLC CMN")
    assert matcher.is_certain("LINDE PLC CMN")


def test_an_empty_key_never_matches():
    assert loose_key("CORPORATION CMN") == ""


def test_the_script_changes_only_open_trades(conn):
    from src.db import insert_filing, insert_transaction, queue_transaction_review, upsert_member

    member = upsert_member(conn, full_name="Hon. Filer", chamber="House", state="TX")
    filing = insert_filing(
        conn, member_id=member, chamber="House", filing_type="PTR", filing_date="2025-09-01", doc_id="1",
        source_url="", raw_document_path="", source_hash="f",
    )
    filing = conn.execute("SELECT id FROM filings").fetchone()[0]

    def add(name, ticker, read_from, status="manual_review"):
        row = insert_transaction(
            conn, filing_id=filing, issuer_id=None, transaction_date="2025-08-01", owner_type="", asset_name_raw=name,
            asset_name_normalized=name, asset_type="unknown", ticker=ticker, cusip_or_figi="", transaction_type="P",
            amount_low=1001, amount_high=15000, amount_range_raw="$1,001 - $15,000", confidence_score=0,
            review_status=status, source_page=1, source_row=name, source_hash=name, read_from=read_from,
        )
        queue_transaction_review(conn, transaction_id=row, reason="asset_resolution", notes="", commit=False)
        return row

    stock = add("NVRINCCMN", "", "scan")
    bond = add("MASSACHUSETTS ST GO", "", "scan")
    unclear = add("ALPHABETINC", "", "scan")
    kept = add("NVR INC", "OLD", "scan", "exact_match")
    abroad = add("RIO TINTO PLC SPONSORED ADR", "RTNTF", "scan", "exact_match")
    preferred = add("Ellington Preferred Stock (EFC$D) [ST]", "EFC", "", "fuzzy_match")
    typed = add("Something Unknown [ST]", "", "")
    path = Path(__file__).resolve().parent.parent / "scripts" / "settle_open_tickers.py"
    spec = importlib.util.spec_from_file_location("settle_open_tickers", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    script.settle(conn)
    stored = {r["id"]: (r["ticker"], r["review_status"]) for r in conn.execute("SELECT * FROM transactions")}
    assert stored[stock] == ("NVR", "exact_match")
    assert stored[bond] == ("", "exact_match")
    assert stored[preferred] == ("EFC-PD", "exact_match")
    assert stored[abroad] == ("RIO", "exact_match")
    assert stored[unclear] == ("", "manual_review")
    assert stored[kept] == ("OLD", "exact_match")
    assert stored[typed] == ("", "manual_review")
    waiting = {r[0] for r in conn.execute("SELECT transaction_id FROM review_queue WHERE status = 'open'")}
    assert waiting == {unclear, kept, typed}
