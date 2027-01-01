"""A House trade keeps its whole printed name and the ticker printed with it, and stays the same trade."""
from __future__ import annotations

import sqlite3

import pytest

from src import parse_ptr, ticker_lookup
from src.db import init_db, insert_filing, insert_transaction, queue_transaction_review, upsert_member
from src.house_ptr_names import complete_house_names, forget_cut_names
from src.utils import make_transaction_source_hash

HEAD = ["ID", "Owner", "Asset", "Transaction\nType", "Date", "Notification\nDate", "Amount", "Cap."]
FIELDS = "F\x00\x00\x00\x00\x00 S\x00\x00\x00\x00\x00: New\nS\x00\x00\x00 O\x00: Family Trust > IRA"


def _one_cell(text: str) -> list:
    return [f"{text}\n{FIELDS}", *[None] * 7]


class _Page:
    def __init__(self, *rows):
        self.rows = [HEAD, ["", "", "", "", "", "", "", "$200?"], *rows]

    def extract_text(self):
        return ""

    def extract_table(self):
        return self.rows


class _Pdf(list):
    pages = property(list)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


def _read(monkeypatch, *pages):
    monkeypatch.setattr(parse_ptr.pdfplumber, "open", lambda _path: _Pdf(pages))
    return parse_ptr.parse_ptr_pdf("any.pdf")[1]


@pytest.mark.parametrize("cell, name, first_line", [
    ("Merck & Company, Inc. Common P 01/31/2023 02/09/2023 $1,001 - $15,000\nStock (MRK) [ST]",
     "Merck & Company, Inc. Common Stock (MRK) [ST]", "Merck & Company, Inc. Common"),
    # The amount wraps too: its second half is not part of the name.
    ("Mondelez International, Inc. - Class A P 01/31/2023 02/09/2023 $15,001 -\n(MDLZ) [ST] $50,000",
     "Mondelez International, Inc. - Class A (MDLZ) [ST]", "Mondelez International, Inc. - Class A"),
    ("JT Taiwan Semiconductor S (partial) 03/12/2024 04/04/2024 $1,001 - $15,000\nManufacturing Company Ltd. (TSM)\n[ST]",
     "Taiwan Semiconductor Manufacturing Company Ltd. (TSM) [ST]", "Taiwan Semiconductor"),
    # "SBA" is the company, not an owner code. The identity keeps the old reading.
    ("SBA Communications Corporation - S 03/06/2023 04/03/2023 $15,001 -\nClass A (SBAC) [ST] $50,000",
     "SBA Communications Corporation - Class A (SBAC) [ST]", "Communications Corporation -"),
    ("Visa Inc. (V) [ST] P 04/10/2025 04/20/2025 $15,001 -\n$50,000", "Visa Inc. (V) [ST]", "Visa Inc. (V) [ST]"),
])
def test_a_wrapped_name_is_read_whole(monkeypatch, cell, name, first_line):
    row, = _read(monkeypatch, _Page(_one_cell(cell)))
    assert (row["asset"], row["asset_first_line"]) == (name, first_line)


def test_a_name_cut_by_the_page_break_is_finished(monkeypatch):
    xom = ["", "", "Exxon Mobil Corporation Common", "S", "09/04/2024", "09/05/2024", "$15,001 -", ""]
    rest = ["", "", "Stock (XOM) [ST]", "", "", "", "$50,000", ""]
    visa = ["", "", "Visa Inc. (V) [ST]", "P", "09/04/2024", "09/05/2024", "$1,001 - $15,000", ""]
    rows = _read(monkeypatch, _Page(xom), _Page(rest, visa), _Page(visa))
    assert [r["asset"] for r in rows] == ["Exxon Mobil Corporation Common Stock (XOM) [ST]"] + ["Visa Inc. (V) [ST]"] * 2
    assert rows[0]["asset_first_line"] == "Exxon Mobil Corporation Common"


@pytest.fixture
def conn(monkeypatch):
    def _online(*_a, **_k):
        raise AssertionError("looked up online")

    monkeypatch.setattr(ticker_lookup.requests, "get", _online)
    monkeypatch.setenv("CONGRESS_SKIP_POLYGON_TICKER_DETAILS", "1")
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    init_db(connection)
    yield connection
    connection.close()


@pytest.mark.parametrize("name, ticker", [
    ("Merck & Company, Inc. Common Stock (MRK) [ST]", "MRK"),
    ("Block, Inc. Class A Common Stock (SQ) [ST]", "XYZ"),
    ("Direxion Daily Small Cap Bull 3X ETF - TNA [OT]", "TNA"),
    ("Vail Resorts, Inc. Common Stock (MTN) [ST]", "MTN"),
    ("U.S. Treasury Bills [GS]", None),
    ("MISSISSIPPI DEV BK SPL OBLIG (MS) DUE 04/01/2039 [GS]", None),
    ("BANK AMERICA CORP SER N MTN 6.20400% 11/10/2028 [CS]", None),
    ("Bitcoin [CT]", None),
    ("Alpine Investors IX, LP (GLAS Funds, LP) [HN]", None),
    ("Morgan Stanley Structured Note (MS) [CS]", None),
])
def test_what_the_filing_says_beats_the_name_search(conn, name, ticker):
    one = ticker_lookup.resolve_asset(conn, name)
    many = ticker_lookup.bulk_resolve_unique_assets_for_reconcile(conn, [name])[name]
    assert (one["ticker"], one["review_status"]) == (ticker, "exact_match")
    assert (many["ticker"], many["review_status"]) == (ticker, "exact_match")


def _store(conn, row, ticker, asset="Merck & Company, Inc. Common", **changes):
    member = upsert_member(conn, full_name="Jane Doe", chamber="House")
    filing = insert_filing(conn, member_id=member, chamber="House", filing_type="PTR", filing_date="2023-02-10",
                           doc_id="1", source_url="", raw_document_path="1.pdf", source_hash="sha")
    values = dict(
        filing_id=filing, issuer_id=None, transaction_date=row["transaction_date"], owner_type="",
        asset_name_raw=asset, asset_name_normalized=asset, asset_type="equity", ticker=ticker, cusip_or_figi="",
        transaction_type="P", amount_low=1001, amount_high=15000, amount_range_raw=row["amount_range"],
        confidence_score=0.8, review_status="fuzzy_match", source_page=1, source_row="0",
        source_hash=make_transaction_source_hash("sha", 1, row["transaction_date"], asset, "P", row["amount_range"], None),
    )
    values.update(changes)
    return filing, insert_transaction(conn, **values)


@pytest.mark.parametrize("identity", [None, "from an old repair"])
def test_a_stored_trade_gets_its_printed_ticker_and_stays_one_trade(conn, monkeypatch, identity):
    rows = _read(monkeypatch, _Page(_one_cell(
        "Merck & Company, Inc. Common P 01/31/2023 02/09/2023 $1,001 - $15,000\nStock (MRK) [ST]")))
    filing, trade = _store(conn, rows[0], "MKKGY", **({"source_hash": identity} if identity else {}))
    queue_transaction_review(conn, transaction_id=trade, reason="asset_resolution", notes="fuzzy")
    conn.execute("INSERT INTO asset_resolution_cache (asset_name_key, asset_name_raw, ticker) "
                 "VALUES ('merck company inc common', 'Merck & Company, Inc. Common', 'MKKGY')")

    first = complete_house_names(conn, filing, "sha", rows)
    again = complete_house_names(conn, filing, "sha", rows)

    row, = conn.execute("SELECT * FROM transactions").fetchall()
    assert (row["id"], row["ticker"], row["review_status"]) == (trade, "MRK", "exact_match")
    assert row["asset_name_raw"] == "Merck & Company, Inc. Common Stock (MRK) [ST]"
    assert (first["ticker corrected"], first["names"], first["unpaired"]) == (1, 1, 0)
    assert not again["ticker corrected"] and not again["names"]
    assert conn.execute("SELECT COUNT(*) FROM review_queue").fetchone()[0] == 0
    assert forget_cut_names(conn, {"Merck & Company, Inc. Common"}) == 1


def test_a_ticker_the_filing_does_not_print_is_left_alone(conn, monkeypatch):
    rows = _read(monkeypatch, _Page(_one_cell(
        "Duke Energy Corporation Depositary P 01/31/2023 02/09/2023 $1,001 - $15,000\nShares [ST]")))
    filing, _ = _store(conn, rows[0], "DUK", asset="Duke Energy Corporation Depositary")
    complete_house_names(conn, filing, "sha", rows)
    row, = conn.execute("SELECT asset_name_raw, ticker, review_status FROM transactions").fetchall()
    assert tuple(row) == ("Duke Energy Corporation Depositary Shares [ST]", "DUK", "fuzzy_match")
