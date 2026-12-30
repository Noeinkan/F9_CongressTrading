"""The nightly count of who stands out, against luck."""
from __future__ import annotations

import json
from collections import Counter
from datetime import date

import pytest

from src import after_disclosure_export as ex
from src.api import _after_disclosure as ad
from src.api import repository
from tests.test_after_disclosure import FILED, FLAT, SESSIONS, _bars, _share
from tests.test_behaviour_patterns import _frame


def _rows(member, ticker, filed):
    return [{**_share(ticker, "P", d), "member": member} for d in filed]


def test_the_count_agrees_with_each_persons_card(monkeypatch):
    # One ticker per read: splitting the prices into chunks changes nothing.
    monkeypatch.setattr(ad, "_PRICE_CHUNK", 1)
    up = [100.0 * 1.002**i * (1 + 0.001 * (i % 3)) for i in range(len(SESSIONS))]
    bars = _bars(UP=up, A=FLAT)
    frame = _frame(_rows("Ann", "UP", FILED) + _rows("Bob", "A", FILED) + _rows("Cat", "UP", FILED[:3]))
    data = ex.count_everyone(frame, closes_loader=lambda t: {k: bars[k] for k in t}, today=date(2026, 12, 31))
    cards = [
        row[side]["verdict"]
        for member in ("Ann", "Bob", "Cat")
        for row in ad.after_disclosure_payload(frame, member, closes_loader=lambda t: bars)["rows"]
        for side in ("purchases", "sales")
    ]
    assert data["results"] == len(cards) - cards.count(ad.TOO_FEW) == 8 and data["people"] == 2
    assert data["stand_out"] == cards.count(ad.CLEAR) == 4
    assert data["as_of"] == "2026-12-31"


def test_luck_passes_a_few_and_more_often_with_few_filings():
    low, high = ex.luck_range(Counter({(8, 1): 200, (25, 3): 200}))
    assert 0 <= low < high < 40
    assert ex.luck_range(Counter({(6, 1): 400}))[1] > ex.luck_range(Counter({(40, 1): 400}))[1]
    assert ex.luck_range(Counter()) == (0, 0)


def test_no_prices_keeps_the_last_count(monkeypatch, tmp_path):
    path = tmp_path / "everyone.json"
    path.write_text(json.dumps({"stand_out": 7}), encoding="utf-8")
    monkeypatch.setattr(repository, "load_transactions", lambda: (_frame(_rows("Ann", "A", FILED)), "test"))
    monkeypatch.setattr(ad, "load_closes_bulk", lambda tickers: {})
    with pytest.raises(RuntimeError):
        ex.export_after_disclosure(path)
    assert ad.everyone(path) == {"stand_out": 7}
    monkeypatch.setattr(ad, "load_closes_bulk", lambda tickers: _bars(A=FLAT))
    assert "of 4 results" in ex.export_after_disclosure(path)
    assert ad.everyone(path)["results"] == 4 and list(tmp_path.glob("everyone*")) == [path]
    assert ad.everyone(tmp_path / "missing.json") is None
