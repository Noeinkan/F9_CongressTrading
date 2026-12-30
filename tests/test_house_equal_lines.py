"""Equal lines printed in a House PTR are separate trades: read, stored, and not multiplied by a second read."""
from __future__ import annotations

import sqlite3
from concurrent.futures import Future

import pytest

from src import house_ptr_repair, ingest_house, parse_ptr
from src.db import init_db

HEAD = ["ID", "Owner", "Asset", "Transaction Type", "Date", "Notification Date", "Amount"]
GS = [None, "SP", "Goldman Sachs Group, Inc. (GS) [ST]", "P", "01/15/2025", "01/20/2025", "$1,001 - $15,000"]
GS_SELF = [None, "", *GS[2:]]


class _Page:
    def __init__(self, table, text=""):
        self._table, self._text = table, text

    def extract_text(self):
        return self._text

    def extract_table(self):
        return self._table


class _Pdf:
    def __init__(self, *pages):
        self.pages = pages

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


@pytest.fixture
def pdf(monkeypatch, tmp_path):
    pages = [
        _Page([HEAD, GS, GS, GS_SELF]),
        _Page(None, "\n".join(["Visa Inc. (V) [ST] P 04/10/2025 04/20/2025 $1,001 - $15,000"] * 2)),
    ]
    monkeypatch.setattr(parse_ptr.pdfplumber, "open", lambda _path: _Pdf(*pages))
    path = tmp_path / "20099999.pdf"
    path.write_bytes(b"a filing")
    return path


def test_every_printed_line_is_read(pdf):
    _, rows = parse_ptr.parse_ptr_pdf(pdf)
    assert [(r["asset"][:4], r["owner_type"]) for r in rows] == [
        ("Gold", "spouse"), ("Gold", "spouse"), ("Gold", None), ("Visa", None), ("Visa", None),
    ]


@pytest.fixture
def conn(monkeypatch):
    class _Here:
        """The process pool, without processes: the fake PDF exists only in this one."""

        def __init__(self, **_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def submit(self, _fn, path):
            done = Future()
            done.set_result(parse_ptr.parse_ptr_pdf(path))
            return done

    monkeypatch.setattr(ingest_house, "ProcessPoolExecutor", _Here)
    monkeypatch.setattr(
        ingest_house, "bulk_resolve_unique_assets_for_reconcile",
        lambda _conn, assets, commit: {a: {"asset_type": "equity", "review_status": "exact_match"} for a in assets},
    )
    monkeypatch.setattr(house_ptr_repair, "parse_ptr_pdf_safe", parse_ptr.parse_ptr_pdf)
    monkeypatch.setattr(
        house_ptr_repair, "resolve_asset", lambda _conn, _asset: {"asset_type": "equity", "review_status": "exact_match"}
    )
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    init_db(connection)
    yield connection
    connection.close()


def _read(conn, pdf):
    lookup = {"20099999": {"member": "Hon. Jane Doe", "filing_date": "2025-05-01"}}
    ingest_house._process_pdf_batch(conn, [pdf], lookup, 0, 1)


def test_the_nightly_repair_does_not_make_the_next_read_store_everything_again(conn, pdf, monkeypatch):
    # A name that ran onto the next page comes out as a row with no date and starts the repair.
    stray = _Page([[None, "", "Stock (GS) [ST]", "", "", "", "$50,000"]])
    whole = parse_ptr.pdfplumber.open(pdf).pages
    monkeypatch.setattr(parse_ptr.pdfplumber, "open", lambda _path: _Pdf(*whole, stray))
    for _ in range(3):
        _read(conn, pdf)
        house_ptr_repair.repair_house_ptr_dates(conn)
        house_ptr_repair.delete_invalid_house_ptr_transactions(conn)

    assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 5


def test_every_printed_line_is_stored_once_however_often_it_is_read(conn, pdf):
    for _ in range(2):
        _read(conn, pdf)

    rows = conn.execute("SELECT asset_name_raw, owner_type, source_hash FROM transactions ORDER BY id").fetchall()
    assert [(r["asset_name_raw"][:4], r["owner_type"]) for r in rows] == [
        ("Gold", "spouse"), ("Gold", "spouse"), ("Gold", ""), ("Visa", ""), ("Visa", ""),
    ]
    assert len({r["source_hash"] for r in rows}) == 5
