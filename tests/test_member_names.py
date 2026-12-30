"""Doc-number member names replaced by the FD metadata filer name (src/member_names.py)."""
from __future__ import annotations

import sqlite3

import pytest

from src.db import init_db, insert_fd_filings, insert_filing, insert_transaction, upsert_member
from src.member_names import (
    existing_ptr_member_name,
    fd_member_for_doc,
    merge_member_spellings,
    person_key,
    rename_doc_number_members,
)
from src.member_parties import _build_lookup_indexes

_LOOKUP = _build_lookup_indexes(
    [
        {"official_full": "Keith Self", "first": "Keith", "last": "Self",
         "party": "Republican", "chamber": "House", "state": "TX"},
    ]
)


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    init_db(connection)
    yield connection
    connection.close()


def _fd(conn, doc_id: str, member: str, state_district: str = "TX03") -> None:
    insert_fd_filings(
        conn,
        [{
            "member": member, "chamber": "House", "filing_type": "P",
            "state_district": state_district, "year": 2026,
            "filing_date": "2026-08-01", "doc_id": doc_id, "source_file": "2026FD.xml",
        }],
    )


def _ptr(conn, member_id: int, doc_id: str) -> int:
    return insert_filing(
        conn, member_id=member_id, chamber="House", filing_type="PTR",
        filing_date="2026-08-01", doc_id=doc_id, source_url="",
        raw_document_path=f"{doc_id}.pdf", source_hash=doc_id,
    )


def test_fd_member_for_doc(conn):
    _fd(conn, "8220731", "Hon. Keith Alan Self")
    assert fd_member_for_doc(conn, "House", "8220731") == "Hon. Keith Alan Self"
    assert fd_member_for_doc(conn, "House", "missing") == ""


def test_existing_ptr_member_name_reuses_spelling_without_title(conn):
    upsert_member(conn, full_name="Hon. Keith Alan Self", chamber="House", state="TX")
    assert existing_ptr_member_name(conn, "Keith Alan Self", chamber="House", state="TX") == "Hon. Keith Alan Self"
    # Other state: a different person, keep the name as given.
    assert existing_ptr_member_name(conn, "Keith Alan Self", chamber="House", state="OH") == "Keith Alan Self"


def test_rename_moves_filing_to_named_member_and_drops_doc_number_row(conn):
    _fd(conn, "8220731", "Hon. Keith Alan Self")
    doc_member = upsert_member(conn, full_name="8220731", chamber="House", state="TX")
    filing_id = _ptr(conn, doc_member, "8220731")

    stats = rename_doc_number_members(conn, lookup=_LOOKUP)

    assert stats == {"candidates": 1, "renamed": 1, "unresolved": 0}
    assert conn.execute("SELECT 1 FROM members WHERE id = ?", (doc_member,)).fetchone() is None
    owner = conn.execute(
        "SELECT m.full_name, m.state, m.party FROM filings f JOIN members m ON m.id = f.member_id WHERE f.id = ?",
        (filing_id,),
    ).fetchone()
    assert tuple(owner) == ("Hon. Keith Alan Self", "TX", "Republican")
    assert rename_doc_number_members(conn, lookup=_LOOKUP)["candidates"] == 0


def test_rename_joins_the_filers_existing_ptr_member(conn):
    _fd(conn, "8220731", "Keith Alan Self")
    named = upsert_member(conn, full_name="Hon. Keith Alan Self", chamber="House", state="TX")
    _ptr(conn, named, "20020001")
    doc_member = upsert_member(conn, full_name="8220731", chamber="House")
    filing_id = _ptr(conn, doc_member, "8220731")

    rename_doc_number_members(conn, lookup=_LOOKUP)

    assert conn.execute("SELECT member_id FROM filings WHERE id = ?", (filing_id,)).fetchone()[0] == named


def test_rename_leaves_member_when_fd_metadata_has_no_name(conn):
    doc_member = upsert_member(conn, full_name="8220999", chamber="House")
    _ptr(conn, doc_member, "8220999")

    stats = rename_doc_number_members(conn, lookup=_LOOKUP)

    assert stats["unresolved"] == 1
    assert conn.execute("SELECT 1 FROM members WHERE id = ?", (doc_member,)).fetchone() is not None


def _trader(conn, name: str, doc_id: str, state: str = "GA") -> int:
    member_id = upsert_member(conn, full_name=name, chamber="House", state=state)
    insert_transaction(
        conn, filing_id=_ptr(conn, member_id, doc_id), issuer_id=None, transaction_date="2026-07-01",
        owner_type="", asset_name_raw="Apple Inc", asset_name_normalized="apple", asset_type="equity",
        ticker="AAPL", cusip_or_figi=None, transaction_type="P", amount_low=1001, amount_high=15000,
        amount_range_raw="$1,001 - $15,000", confidence_score=1.0, review_status="exact_match",
        source_page=1, source_row="0", source_hash=doc_id,
    )
    return member_id


def _names(conn) -> list[str]:
    return [r[0] for r in conn.execute("SELECT full_name FROM members ORDER BY id")]


@pytest.mark.parametrize(
    ("one", "other"),
    [
        ("Hon. Marjorie Taylor Greene", "Hon. Marjorie Taylor Mrs Greene"),
        ("Hon. C. Scott Franklin", "Hon. Scott Scott Franklin"),
        ("Hon. Neal Patrick Dunn, MD, FACS", "Hon. Neal Patrick MD, Facs Dunn"),
        ("Hon. John McGuire", "Hon. John J Mr McGuire III"),
    ],
)
def test_the_tidier_spelling_of_one_person_wins_whichever_came_first(conn, one, other):
    assert person_key(one) == person_key(other)
    _trader(conn, other, "1")
    _trader(conn, one, "2")

    assert merge_member_spellings(conn, lookup=_LOOKUP) == {"people": 1, "spellings": 1, "left": 0}
    assert _names(conn) == [one]
    assert conn.execute("SELECT COUNT(DISTINCT member_id), COUNT(*) FROM filings").fetchone()[:] == (1, 2)
    assert merge_member_spellings(conn, lookup=_LOOKUP)["people"] == 0
    # The next PDF with the odd spelling goes to the same person.
    assert existing_ptr_member_name(conn, other, chamber="House", state="GA") == one


def test_other_people_stay_apart(conn):
    _trader(conn, "Hon. Jonathan Jackson", "1")
    _trader(conn, "Hon. Jeff Jackson", "2")
    _trader(conn, "Hon. Jonathan Jackson Jr", "3", state="IL")
    upsert_member(conn, full_name="Jonathan B. Jackson", chamber="House", state="GA")  # candidate, no trades
    before = _names(conn)
    assert merge_member_spellings(conn, lookup=_LOOKUP)["people"] == 0
    assert _names(conn) == before


def test_two_real_legislators_with_one_name_are_not_merged(conn):
    twins = _build_lookup_indexes(
        [
            {"official_full": full, "first": "Mike", "last": "Rogers", "party": "Republican", "chamber": "House", "state": "GA"}
            for full in ("Mike A. Rogers", "Mike D. Rogers")
        ]
    )
    _trader(conn, "Hon. Mike A. Rogers", "1")
    _trader(conn, "Hon. Mike D. Rogers", "2")
    assert merge_member_spellings(conn, lookup=twins)["people"] == 0
