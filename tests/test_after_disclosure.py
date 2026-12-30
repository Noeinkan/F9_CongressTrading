"""Results counted from the disclosure, on prices whose answer is known."""
from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from src.api import _after_disclosure as ad
from tests.test_api_patterns_behaviour import _login, client  # noqa: F401 (fixture)
from tests.test_behaviour_patterns import _frame, _row

SESSIONS = [d.date() for d in pd.bdate_range("2024-01-01", "2026-06-30")]
FLAT = [100.0] * len(SESSIONS)
FILED = [date(2024, 2, 6) + timedelta(days=28 * k) for k in range(12)]


def _share(ticker, kind, filed, *, doc=None, lag=20, **over):
    row = _row("Ann", ticker, kind, filed - timedelta(days=lag), filed)
    return {**row, "asset_type": "equity", "review_status": "exact_match", "doc_id": doc or str(filed), **over}


def _payload(rows, bars, member="Ann"):
    return ad.after_disclosure_payload(_frame(rows), member, closes_loader=lambda tickers: bars)


def _bars(**own):
    return {"SPY": (SESSIONS, FLAT), **{t: (SESSIONS, closes) for t, closes in own.items()}}


def test_the_clock_starts_at_the_first_close_after_the_filing():
    # Filed on Friday 9 Feb: bought on Monday the 12th, sold on Monday the 19th.
    closes = [float(i) for i in range(1000, 1000 + len(SESSIONS))]
    shares = ad.disclosed_shares(_frame([_share("A", "P", date(2024, 2, 9))]), "Ann")
    by_day = {t: dict(zip(*s, strict=True)) for t, s in _bars(A=closes).items()}
    got = ad._moves(SESSIONS, by_day, "A", shares["known_date"].iloc[0].date())[0]
    start, end = (closes[SESSIONS.index(d)] for d in (date(2024, 2, 12), date(2024, 2, 19)))
    assert got == pytest.approx(100 * (end / start - 1))


def test_costs_fall_on_purchases_only_and_a_sale_is_good_when_the_share_falls():
    falling = [100.0 * 0.999**i for i in range(len(SESSIONS))]
    rows = [_share("A", kind, d) for d in FILED for kind in ("P", "S")]
    week = _payload(rows, _bars(A=falling))["rows"][0]
    fall = 100 * (1 - 0.999**5)
    assert week["purchases"]["edge_pct"] == pytest.approx(-fall - 0.40, abs=0.01)
    assert week["sales"]["edge_pct"] == pytest.approx(fall, abs=0.01)
    assert week["sales"]["ahead_pct"] == 100 and week["purchases"]["ahead_pct"] == 0


def test_repeated_lines_count_once_and_other_assets_do_not_count():
    day = FILED[0]
    rows = [
        _share("A", "P", day),
        _share("A", "P", day, lag=12),
        _share("B", "P", day, asset_type="bond"),
        _share("C", "P", day, review_status="manual_review"),
        _share("D", "P", day, asset_name_raw="D Call Option"),
        _share("E", "P", day, lag=-400),
        _share("F", "E", day),
        {**_share("G", "P", day), "member": "Bob"},
    ]
    assert ad.disclosed_shares(_frame(rows), "Ann")["ticker"].tolist() == ["A"]


@pytest.mark.parametrize(
    "name",
    [
        "United States Treasury Notes; 4.25%",
        "DELL INTL LLC/EMC CORP Rate/Coupon: 5.6% Matures: 2033-09-15",
        "COCA COLA CO NOTE CALL MAKE",
        "Walt Disney Co. [CS]",
        "US Treasury [GS]",
    ],
)
def test_a_bond_stored_under_the_company_ticker_is_not_its_share(name):
    rows = [_share("A", "P", FILED[0], asset_name_raw=name), _share("B", "P", FILED[0], asset_name_raw="Dell Inc [ST]")]
    assert ad.disclosed_shares(_frame(rows), "Ann")["ticker"].tolist() == ["B"]


def test_a_filing_from_before_the_stored_prices_is_not_bought_weeks_later():
    late = {t: (d[30:], c[30:]) for t, (d, c) in _bars(A=FLAT).items()}
    week = _payload([_share("A", "P", SESSIONS[2]), _share("A", "P", SESSIONS[40])], late)["rows"][0]["purchases"]
    assert week["shares"] == 1


def test_one_busy_filing_weighs_as_much_as_a_small_one():
    up = [100.0 * 1.001**i for i in range(len(SESSIONS))]
    rows = [_share("FLAT", "P", d) for d in FILED[:6]]
    rows += [_share(t, "P", FILED[6]) for t in ("U1", "U2", "U3", "U4")]
    week = _payload(rows, _bars(FLAT=FLAT, U1=up, U2=up, U3=up, U4=up))["rows"][0]["purchases"]
    assert (week["filing_days"], week["shares"]) == (7, 10)
    assert week["edge_pct"] == pytest.approx(100 * (1.001**5 - 1) / 7 - 0.40, abs=0.01)


def test_a_planted_gain_is_clear_and_noise_is_not():
    rng = np.random.default_rng(1)
    names = [f"S{k}" for k in range(20)]
    noise = rng.normal(0, 0.02, (len(SESSIONS), 20))
    rows = [_share(n, "P", d) for d in FILED for n in names]
    verdicts = {}
    for label, drift in (("luck", 0.0), ("planted", 0.004)):
        closes = 100 * np.cumprod(1 + noise + drift, axis=0)
        bars = _bars(**{n: list(closes[:, k]) for k, n in enumerate(names)})
        verdicts[label] = _payload(rows, bars)["rows"][1]["purchases"]["verdict"]
    assert verdicts == {"luck": ad.LUCK, "planted": ad.CLEAR}


def test_too_few_filings_show_no_figure():
    out = _payload([_share("A", "P", d) for d in FILED[:5]], _bars(A=FLAT))["rows"][0]["purchases"]
    assert out["verdict"] == ad.TOO_FEW and out["edge_pct"] is None and out["filing_days"] == 5


def test_missing_prices_and_unknown_people_are_not_errors():
    gone = _payload([_share("GONE", "P", d) for d in FILED], {})
    assert gone["tickers_without_prices"] == 1
    for data in (gone, _payload([_share("A", "P", FILED[0])], _bars(A=FLAT), member="Nobody")):
        assert [r["days"] for r in data["rows"]] == [7, 30, 60, 90]
        assert all(r[s]["edge_pct"] is None for r in data["rows"] for s in ("purchases", "sales"))


def test_a_result_is_kept_until_the_table_is_reloaded(monkeypatch):
    reads = []
    monkeypatch.setattr(ad, "load_closes_bulk", lambda tickers: reads.append(tickers) or _bars(A=FLAT))
    frame = _frame([_share("A", "P", d) for d in FILED])
    assert ad.cached_payload(frame, "Ann") == ad.cached_payload(frame, "Ann") and len(reads) == 1
    ad.cached_payload(frame.copy(), "Ann")
    assert len(reads) == 2


def test_endpoint(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ad, "load_closes_bulk", lambda tickers: {})
    url = "/api/members/{}/after_disclosure"
    assert client.get(url.format("Ann")).status_code == 401
    _login(client)
    board = client.get("/api/members/summary").json()["leaderboard"]
    if not board:
        pytest.skip("No data on disk.")
    assert client.get(url.format("NoSuchMember")).status_code == 404
    # The whole history whatever period the page shows, even one without trades by this person.
    data = client.get(url.format(board[-1]["member"]) + "?lookback=3m").json()
    assert data["ready"] is True and len(data["rows"]) == 4
