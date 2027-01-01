"""The disclosure experiment's arithmetic, on small made-up markets (src/disclosure_model.py)."""
import numpy as np
import pandas as pd
import pytest

from src import disclosure_model as dm


def _market(first="2018-01-02", sessions=600, names=30, seed=1):
    days = pd.bdate_range(first, periods=sessions)
    rng = np.random.default_rng(seed)
    spy = rng.normal(0.0003, 0.01, sessions)
    closes = pd.DataFrame({f"S{k}": 100 * np.cumprod(1 + (0.5 + k / 30) * spy + rng.normal(0, 0.01, sessions)) for k in range(names)}, index=days)
    members = pd.DataFrame(True, index=days, columns=closes.columns)
    return dm.market(closes, members, pd.Series(100 * np.cumprod(1 + spy), index=days))


def _case(series, filed, **more):
    return {"series": series, "symbol": series, "filing_date": pd.Timestamp(filed), "first_trade": pd.Timestamp(filed) - pd.Timedelta(days=20)} | more


def test_entry_is_after_the_filing_day_and_the_share_is_not_its_own_lookalike():
    m = _market()
    out = dm.results(pd.DataFrame([_case("S3", "2019-06-07")]), m).iloc[0]  # a Friday
    assert out["entry"] == pd.Timestamp("2019-06-10") and out["exit"] == pd.Timestamp("2019-08-09")
    assert out["ret"] == pytest.approx(m.closes.at[out["exit"], "S3"] / m.closes.at[out["entry"], "S3"] - 1)
    b, v = m.beta.loc["2019-06-07"], m.vol.loc["2019-06-07"]
    far = ((b - b["S3"]) / b.std(ddof=0)) ** 2 + ((v - v["S3"]) / v.std(ddof=0)) ** 2
    peers = far.drop("S3").nsmallest(20).index
    assert out["peers"] == pytest.approx((m.closes.loc[out["exit"], peers] / m.closes.loc[out["entry"], peers] - 1).mean())


def test_no_result_in_the_locked_years_nor_past_the_last_price():
    m = _market("2020-01-02", 1100)
    out = dm.results(pd.DataFrame([_case("S3", "2022-06-07"), _case("S3", "2024-03-05")]), m)
    assert out["y"].isna().all() and list(out["why"]) == ["locked years", "60 days not over"]


def test_a_share_that_stops_trading_is_closed_at_its_last_price():
    m = _market()
    closes = m.closes.copy()
    closes.loc["2019-07-01":, "S3"] = np.nan
    gone = dm.Market(closes, m.members, m.beta, m.vol)
    out = dm.results(pd.DataFrame([_case("S3", "2019-06-07")]), gone).iloc[0]
    assert out["stopped"] and out["ret"] == pytest.approx(closes["S3"].dropna().iloc[-1] / closes.at[pd.Timestamp("2019-06-10"), "S3"] - 1)


def test_inputs_do_not_change_when_the_future_does():
    m = _market()
    cases = pd.DataFrame([_case("S3", "2019-06-07")])
    closes = m.closes.copy()
    closes.loc["2019-06-08":] *= 3
    spy = pd.Series(np.linspace(1, 2, len(closes)) + np.sin(np.arange(len(closes))) / 50, index=closes.index)
    a, b = dm.market(m.closes, m.members, spy), dm.market(closes, m.members, spy)
    pd.testing.assert_frame_equal(dm.price_inputs(cases, a), dm.price_inputs(cases, b))


def test_history_counts_only_earlier_days():
    base = {"amount_low": 1001, "amount_high": 15000}
    c = pd.DataFrame([
        _case("A", "2019-01-10", person="x", side="buy", share="A", **base), _case("A", "2019-01-10", person="y", side="buy", share="A", **base),
        _case("A", "2019-02-10", person="x", side="sell", share="A", **base), _case("B", "2019-02-10", person="x", side="buy", share="B", **base)])
    out = dm.congress_inputs(c)
    assert list(out["first"]) == [1, 1, 0, 1] and list(out["busy"]) == [0, 0, 1, 1]
    assert list(out["same_side"]) == [0, 0, 0, 0] and list(out["other_side"]) == [0, 0, 1, 0] and list(out["in_filing"]) == [1, 1, 2, 2]


def _table(seed=0, gain=0.0):
    """Five busy people, ten cases a month each, 2014-2020 and 2023-2026. With a gain, a short delay pays it."""
    rng, rows = np.random.default_rng(seed), []
    for year in (*range(2014, 2021), *range(2023, 2027)):
        for month in range(1, 13):
            for person in range(5):
                for k in range(10):
                    filed = pd.Timestamp(year, month, 1 + int(rng.integers(28)))
                    rows.append({"person": f"p{person}", "member": f"p{person}", "symbol": f"S{k}{person}", "share": f"S{k}{person}", "filing_date": filed,
                                 "first_trade": filed - pd.Timedelta(days=int(rng.integers(1, 60))), "side": "buy" if k % 2 else "sell", "priced": True,
                                 "amount_low": 1001, "amount_high": 15000, "exit": filed + pd.Timedelta(days=61), "y": rng.normal(0, 0.1)})
    c = pd.DataFrame(rows)
    inputs = dm.congress_inputs(c).join(pd.DataFrame(rng.normal(size=(len(c), 5)), columns=list(dm.PRICES)))
    c["y"] += gain * (inputs["delay"] < 20) * np.where(c["side"] == "buy", 1, -1)
    c.loc[c["filing_date"].between(*dm.LOCKED) | (c["exit"] > "2026-12-31") | c["exit"].between("2021-01-01", "2023-12-31"), "y"] = np.nan
    return dm.Table(c, inputs)


def test_only_closed_cases_teach_and_the_locked_year_is_never_scored():
    t = _table()
    got = dm.score(t, t.y, "line", "buy")
    ends = pd.Series(t.exit[(t.side == "buy") & t.has])
    for year, n in got["taught"].items():
        assert n == (ends < pd.Timestamp(year, 1, 1) - dm.EMBARGO).sum()
    assert got["taught"][2023] == got["taught"][2024]
    assert set(got["months"].index // 12) == {2018, 2019, 2020, 2024, 2025, 2026}


def test_a_planted_gain_is_found_and_the_control_earns_less():
    t = _table(gain=0.06)
    for side in ("buy", "sell"):
        got = dm.score(t, t.y, "line", side)
        lead, control = dm.beats_control(t, t.y, got, "line", side)
        # The gain lifts the average case too, so the control earns something: what it must not do is tell the cases apart.
        assert dm.passes(got, lead, 3.0) and got["gain"] > control["gain"] + 0.02
    none = _table(seed=5)
    assert abs(dm.score(none, none.y, "line", "sell")["t"]) < 3


def test_months_give_each_person_one_vote_and_take_the_costs():
    t = _table()
    f = np.where(t.side == "buy", t.inputs["delay"].to_numpy(), np.nan)
    got = dm.months(t, t.y, f, "buy")
    month = 2019 * 12 + 4
    before = f[(t.side == "buy") & (t.month >= month - 12) & (t.month < month)]
    chosen = np.flatnonzero((t.side == "buy") & (t.month == month) & (f >= np.quantile(before, 2 / 3)))
    each = t.cases.loc[t.side == "buy"][t.month[t.side == "buy"] == month].groupby("person").size()
    a = np.array([1 / each[t.cases.at[i, "person"]] for i in chosen])
    assert got.at[month, "gain"] == pytest.approx((a * t.y[chosen]).sum() / a.sum() - 0.004)


def test_t_matches_newey_west_and_never_joins_2020_to_2024():
    g = pd.Series(np.random.default_rng(3).normal(0.01, 0.05, 36), index=range(24216, 24252))
    e = (g - g.mean()).to_numpy()
    var = e @ e + 2 * (2 / 3) * (e[1:] @ e[:-1]) + 2 * (1 / 3) * (e[2:] @ e[:-2])
    assert dm.t_of(g) == pytest.approx(g.mean() / (np.sqrt(var) / 36))
    split = pd.concat([g.iloc[:18], g.iloc[18:].rename(lambda m: m + 36)])
    assert dm.t_of(split) != pytest.approx(dm.t_of(g))


def test_shuffling_keeps_each_month_and_moves_the_shares_together():
    t = _table()
    y = t.shuffled(np.random.default_rng(1))
    assert np.array_equal(np.isfinite(y), t.has) and not np.allclose(y[t.has], t.y[t.has])
    for month in np.unique(t.month[t.has])[:5]:
        rows = t.has & (t.month == month)
        assert set(np.round(y[rows], 12)) <= set(np.round(t.y[rows], 12))


def test_the_record_uses_only_the_same_person_and_side_and_cases_already_over():
    t = _table()
    record = t.record(t.y)
    for i in (50, 900, len(t.y) - 3):
        mine = (t.cases["person"] == t.cases.at[i, "person"]).to_numpy() & (t.side == t.side[i]) & t.has & (t.exit < t.filed[i])
        assert record[i] == pytest.approx(t.y[mine].sum() / (mine.sum() + 20))
