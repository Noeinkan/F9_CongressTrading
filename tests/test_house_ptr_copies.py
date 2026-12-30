"""One House PTR stored once, whatever path its PDF was read from; cut amounts completed."""
from __future__ import annotations

import sqlite3

import pytest

from src.db import init_db, insert_filing, insert_transaction, is_file_ingested, queue_transaction_review, upsert_member
from src.house_ptr_copies import adopt_moved_ptr, drop_moved_ptr_copies
from src.house_ptr_repair import complete_cut_amounts
from src.utils import sha256_file

PC = "C:\\Users\\someone\\data\\raw\\house\\2025\\20030634.pdf"


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    init_db(connection)
    yield connection
    connection.close()


@pytest.fixture
def pdf(tmp_path):
    path = tmp_path / "20030634.pdf"
    path.write_bytes(b"the filing")
    return path


def _filing(conn, path, sha, assets=(), amount="$1,001 - $15,000", bounds=(1001, 15000)):
    member = upsert_member(conn, full_name="Hon. Gilbert Cisneros", chamber="House", state="CA")
    filing = insert_filing(
        conn, member_id=member, chamber="House", filing_type="PTR", filing_date="2025-07-10",
        doc_id="20030634", source_url="", raw_document_path=str(path), source_hash=sha,
    )
    rows = [
        insert_transaction(
            conn, filing_id=filing, issuer_id=None, transaction_date="2025-07-01", owner_type="",
            asset_name_raw=asset, asset_name_normalized=asset, asset_type="equity", ticker="APP",
            cusip_or_figi="", transaction_type="P", amount_low=bounds[0], amount_high=bounds[1],
            amount_range_raw=amount, confidence_score=1.0, review_status="exact_match",
            source_page=1, source_row=str(n),
        )
        for n, asset in enumerate(assets)
    ]
    return filing, rows


def _assets(conn):
    return [r["asset_name_raw"] for r in conn.execute("SELECT asset_name_raw FROM transactions ORDER BY id")]


def test_the_copy_read_here_stays_and_misread_lines_do_not_join_it(conn, pdf):
    sha = sha256_file(pdf)
    _, old = _filing(conn, PC, sha, ["Applovin", "SP ServiceNow"])
    queue_transaction_review(conn, transaction_id=old[1], reason="asset_resolution")
    kept, _ = _filing(conn, pdf, sha, ["Applovin", "ServiceNow"])

    assert drop_moved_ptr_copies(conn) == {"filings": 1, "transactions": 2, "left": 0}
    assert _assets(conn) == ["Applovin", "ServiceNow"]
    assert [r["id"] for r in conn.execute("SELECT id FROM filings")] == [kept]
    assert conn.execute("SELECT COUNT(*) FROM review_queue").fetchone()[0] == 0
    assert drop_moved_ptr_copies(conn) == {"filings": 0, "transactions": 0, "left": 0}


@pytest.mark.parametrize("case", ["other document", "only the old copy has trades", "decided in review", "file not here"])
def test_a_copy_that_may_hold_something_is_left(conn, pdf, case):
    sha = sha256_file(pdf)
    _, old = _filing(conn, PC, "another" if case == "other document" else sha, ["Applovin"])
    if case == "decided in review":
        queue_transaction_review(conn, transaction_id=old[0], reason="asset_resolution", status="resolved")
    _filing(conn, "/elsewhere/20030634.pdf" if case == "file not here" else pdf, sha,
            [] if case == "only the old copy has trades" else ["Applovin"])

    assert drop_moved_ptr_copies(conn) == {"filings": 0, "transactions": 0, "left": 1}
    assert conn.execute("SELECT COUNT(*) FROM filings").fetchone()[0] == 2


def test_a_moved_pdf_is_recognised_and_not_read_again(conn, pdf):
    filing, _ = _filing(conn, PC, sha256_file(pdf), ["Applovin"])

    assert adopt_moved_ptr(conn, pdf) is True
    row = conn.execute("SELECT id, raw_document_path FROM filings").fetchall()
    assert [(r["id"], r["raw_document_path"]) for r in row] == [(filing, str(pdf))]
    assert is_file_ingested(conn, str(pdf), sha256_file(pdf))
    assert adopt_moved_ptr(conn, pdf) is False  # same path: the ordinary route


@pytest.mark.parametrize("assets,sha", [([], None), (["Applovin"], "another")])
def test_a_moved_pdf_without_trades_or_changed_is_read_again_in_the_same_filing(conn, pdf, assets, sha):
    filing, _ = _filing(conn, PC, sha or sha256_file(pdf), assets)

    assert adopt_moved_ptr(conn, pdf) is False
    assert not is_file_ingested(conn, str(pdf), None)
    again, _ = _filing(conn, pdf, sha256_file(pdf))
    assert again == filing


def test_a_new_pdf_is_not_adopted(conn, pdf):
    assert adopt_moved_ptr(conn, pdf) is False


def test_cut_amounts_are_completed_once(conn, pdf):
    _filing(conn, pdf, "sha", ["Applovin"], amount="$15,001", bounds=(15001, 15001))

    assert complete_cut_amounts(conn) == 1
    row = conn.execute("SELECT amount_low, amount_high, amount_range_raw FROM transactions").fetchone()
    assert tuple(row) == (15001, 50000, "$15,001 - $50,000")
    assert complete_cut_amounts(conn) == 0
