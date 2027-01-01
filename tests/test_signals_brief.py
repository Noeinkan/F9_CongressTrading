"""The week's facts: what is told, what is left out, and that no price is invented."""
from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd
import pytest

from src.api._constants import TRANSACTION_COLUMNS
from src.signals import features
from src.signals.brief import build_brief, render_text

TODAY = date(2026, 12, 28)
FILED = pd.Timestamp("2026-12-18")


def _row(n: int, **over) -> dict:
    row = dict.fromkeys(TRANSACTION_COLUMNS, "")
    row |= {
        "member": "Hon. Jane Doe", "chamber": "House", "party": "D", "state": "CA",
        "filing_date": FILED, "transaction_date": pd.Timestamp("2026-12-07"),
        "asset_name_raw": "Example Corp Common Stock", "asset_type": "equity", "issuer_name": "Example Corp",
        "ticker": "EXC", "sector": "Technology", "transaction_type": "P",
        "amount_low": 1_001.0, "amount_high": 15_000.0, "confidence_score": 1.0, "review_status": "exact_match",
        "doc_id": f"doc{n}", "source_hash": f"hash{n}",
    }
    return row | over


def _history(count: int = 12, **over) -> list[dict]:
    """Small monthly purchases, all public before the week."""
    return [
        _row(1000 + i, filing_date=pd.Timestamp("2026-01-20") + pd.Timedelta(days=27 * i),
             transaction_date=pd.Timestamp("2026-01-05") + pd.Timedelta(days=27 * i), ticker="OLD", **over)
        for i in range(count)
    ]


def _bars(closes: dict[str, list[float]], start: date = date(2026, 12, 7)):
    days: list[date] = []
    day = start
    while day <= date(2026, 12, 24):
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return lambda tickers: {t: (days[: len(closes[t])], closes[t]) for t in tickers if t in closes}


def _brief(week: list[dict], history: list[dict] = (), closes: dict[str, list[float]] | None = None, **kw) -> dict:
    frame = pd.DataFrame([*history, *week])
    return build_brief(frame, frame.tail(len(week)), closes_loader=_bars(closes or {}), today=TODAY, **kw)


def _kinds(person: dict) -> set[str]:
    return {f["kind"] for f in person["unusual"]}


def test_an_ordinary_trade_is_not_called_unusual():
    person = _brief([_row(1, ticker="OLD")], _history())["people"][0]
    assert person["unusual"] == []
    assert person["enough_history"] is True
    assert person["label"] == "Rep. Jane Doe (D-CA)"


def test_a_large_sale_by_a_buyer_breaks_two_habits():
    week = [_row(1, ticker="OLD", transaction_type="S", amount_low=100_001.0, amount_high=250_000.0)]
    person = _brief(week, _history())["people"][0]
    assert _kinds(person) == {"size", "direction"}
    text = " ".join(f["text"] for f in person["unusual"])
    assert "sold $100K–$250K of OLD, about 22 times their typical trade" in text
    assert "1 sale (OLD), while 100% of their trades in the year before were purchases" in text


def test_first_purchase_needs_a_history_to_be_first_in():
    assert _kinds(_brief([_row(1)], _history())["people"][0]) == {"first_time"}
    newcomer = _brief([_row(1)])["people"][0]
    assert newcomer["unusual"] == []
    assert newcomer["enough_history"] is False


def test_people_with_something_unusual_come_before_richer_ones():
    week = [_row(1), _row(2, member="Rich Roe", amount_low=1_000_001.0, amount_high=5_000_000.0)]
    assert [p["member"] for p in _brief(week, _history())["people"]] == ["Hon. Jane Doe", "Rich Roe"]


def test_late_filings_and_options_are_told_apart_from_habits():
    week = [
        _row(1, transaction_date=pd.Timestamp("2026-09-01")),
        _row(2, asset_name_raw="Example Corp [OP] call options", asset_type="option"),
    ]
    also = {f["kind"]: f["text"] for f in _brief(week)["people"][0]["also"]}
    assert also["late"] == "1 of 2 trades filed after the 45-day limit, the latest by 63 days"
    assert also["options"].startswith("1 option trade")


@pytest.mark.parametrize(
    ("over", "why"),
    [
        ({"review_status": "manual_review"}, features.LEFT_TICKER),
        ({"confidence_score": 0.8}, features.LEFT_TICKER),
        ({"transaction_date": pd.Timestamp("2026-12-19")}, features.LEFT_DATES),
        ({"transaction_date": pd.NaT}, features.LEFT_DATES),
        ({"transaction_type": "E"}, features.LEFT_DIRECTION),
        ({"amount_low": float("nan"), "amount_high": float("nan")}, features.LEFT_AMOUNT),
        ({"asset_type": "bond"}, features.NOT_SHARES),
        ({"asset_name_raw": "EXAMPLE CORP Rate/Coupon: 5.6% Matures: 2033"}, features.NOT_SHARES),
    ],
)
def test_doubtful_rows_are_left_out_and_counted(over, why):
    brief = _brief([_row(1, ticker="GOOD"), _row(2, **over)])
    assert brief["left_out"] == {why: 1}
    assert brief["used"] == 1
    assert [s["ticker"] for s in brief["shares"]] == ["GOOD"]


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("NVIDIA Corporation - Common Stock (NVDA) [ST]", "NVIDIA Corporation"),
        ("Anthropic, PBC - Class A Common Stock (ANT) [ST]", "Anthropic, PBC"),
        ("Eaton Corporation, PLC Ordinary Shares (ETN) [ST]", "Eaton Corporation, PLC"),
        ("Applied Materials Inc", "Applied Materials Inc"),
        ("", ""),
    ],
)
def test_company_names_lose_the_form_codes(raw, name):
    assert features.company_name(raw) == name


def test_only_the_rows_of_the_week_are_reported():
    brief = _brief([_row(1)], _history())
    assert (brief["rows"], brief["used"], brief["totals"]["trades"]) == (1, 1, 1)


def test_price_moves_start_at_the_first_close_after_the_filing():
    # 7 Dec trade at 100; 18 Dec (filing) at 110; 21 Dec, the first close after, at 120; 24 Dec at 132.
    closes = [100.0] * 9 + [110.0, 120.0, 120.0, 120.0, 132.0]
    spy = [500.0] * 10 + [500.0, 500.0, 500.0, 505.0]
    share = _brief([_row(1)], closes={"EXC": closes, "SPY": spy})["shares"][0]
    assert share["before_public_pct"] == 10.0
    assert share["since_public_pct"] == 10.0
    assert share["spy_since_public_pct"] == 1.0
    assert share["last_close"] == "2026-12-24"


def test_no_price_is_invented():
    def moves(closes):
        s = _brief([_row(1)], closes=closes)["shares"][0]
        return s["before_public_pct"], s["since_public_pct"], s["spy_since_public_pct"]

    assert moves({}) == (None, None, None)
    assert moves({"EXC": [100.0] * 5}) == (None, None, None)  # stopped trading: last close over a week old
    assert moves({"EXC": [100.0] * 10 + [50.0] * 4}) == (None, None, None)  # a split our prices missed
    assert moves({"EXC": [100.0] * 11}) == (0.0, None, None)  # one close since the filing: no move yet
    assert moves({"EXC": [100.0] * 14}) == (0.0, 0.0, None)  # no S&P 500 price


def test_trades_old_when_filed_speak_of_the_person_not_of_the_share():
    week = [_row(i, ticker=f"E{i}", transaction_date=pd.Timestamp("2019-03-01"), amount_high=250_000.0) for i in range(3)]
    brief = _brief([*week, _row(9, sector="Health")], _history())
    person = brief["people"][0]
    assert person["trades"] == 4
    assert {f["kind"]: f["text"] for f in person["also"]}["old"].startswith("3 trades already over 90 days old")
    assert _kinds(person) == {"first_time"}
    assert [s["ticker"] for s in brief["shares"]] == ["EXC"]
    assert [s["sector"] for s in brief["sectors"]] == ["Health"]
    assert brief["totals"]["old_trades"] == 3


def test_several_people_at_once_only_when_the_trades_are_recent():
    def week(traded):
        return [_row(i, member=m, transaction_date=pd.Timestamp(traded)) for i, m in enumerate(("Ann Ax", "Bob Bo", "Cy Co"))]

    quiet = [_row(99, member="Dee Di", filing_date=pd.Timestamp("2023-01-20"), transaction_date=pd.Timestamp("2023-01-05"))]
    got = _brief(week("2026-12-07"), quiet)["together"]
    assert [(c["people"], c["names"]) for c in got] == [(3, ["Ann Ax", "Bob Bo", "Cy Co"])]
    assert _brief([*week("2025-06-02"), _row(7, member="Ann Ax")], quiet)["together"] == []


def test_sectors_count_people_before_trades():
    week = [_row(i, sector="Energy", ticker=f"E{i}") for i in range(5)]
    week += [_row(10, sector="Health"), _row(11, sector="Health", member="Bob Roe", transaction_type="S")]
    week += [_row(12, sector="Unknown")]
    got = [(s["sector"], s["people"], s["buyers"], s["sellers"]) for s in _brief(week)["sectors"]]
    assert got == [("Health", 2, 1, 1), ("Energy", 1, 1, 0)]


def test_the_brief_is_json_and_gives_no_advice():
    week = [_row(1, transaction_type="S", amount_low=100_001.0, amount_high=250_000.0), _row(2, transaction_type="E")]
    brief = _brief(week, _history(), closes={"EXC": [100.0] * 14, "SPY": [500.0] * 14})
    text = json.dumps(brief, allow_nan=False) + render_text(brief)
    assert not {"score", "long", "short", "confidence", "signal"} & set(text.lower().replace('"', " ").split())


def test_an_empty_week_says_so():
    empty = pd.DataFrame(columns=TRANSACTION_COLUMNS)
    brief = build_brief(empty, empty, today=TODAY)
    assert brief["people"] == []
    assert "No trade to report." in render_text(brief)
