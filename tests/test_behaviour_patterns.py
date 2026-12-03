"""Behaviour vs each politician's own 12-month history (PATTERNS_ROADMAP.md §3).

Synthetic frames only, so every number is known: the point of these tests is
the rules (size, direction, pace, shared timing), the point-in-time guarantee
that keeps a backtest honest, and the plain-English wording.
"""
from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import pytest

from src.api._behaviour_analytics import analyse, behaviour_payload
from src.api._behaviour_backtest import run_backtest
from src.api._behaviour_baseline import BehaviourThresholds, activity_bursts, score_trades
from src.api._behaviour_timing import COMMON, NO_HISTORY, UNUSUAL, shared_timing_clusters

SMALL = (1_001, 15_000, "$1,001 - $15,000")
BIG = (250_001, 500_000, "$250,001 - $500,000")


def _row(member, ticker, kind, traded, filed, amount=SMALL, party="D", owner=""):
    lo, hi, raw = amount
    return {
        "member": member,
        "chamber": "House",
        "party": party,
        "state": "CA",
        "ticker": ticker,
        "issuer_name": f"{ticker} Inc",
        "asset_name_raw": f"{ticker} Inc",
        "asset_name_normalized": f"{ticker} Inc",
        "transaction_type": kind,
        "transaction_type_label": "Purchase" if kind == "P" else "Sale",
        "transaction_date": pd.Timestamp(traded),
        "filing_date": pd.Timestamp(filed),
        "amount_low": lo,
        "amount_high": hi,
        "amount_range_raw": raw,
        "owner_type": owner,
    }


def _monthly(member, ticker, kind, start, months, *, lag=20, party="D"):
    first = pd.Timestamp(start)
    rows = []
    for i in range(months):
        traded = first + pd.DateOffset(months=i)
        rows.append(_row(member, ticker, kind, traded, traded + pd.Timedelta(days=lag), party=party))
    return rows


def _frame(rows):
    return pd.DataFrame(rows).reset_index(drop=True)


T = BehaviourThresholds()


def _only(scored, member, ticker, traded):
    hit = scored[
        (scored["member"] == member)
        & (scored["ticker"] == ticker)
        & (scored["transaction_date"] == pd.Timestamp(traded))
    ]
    assert len(hit) == 1
    return hit.iloc[0]


# --------------------------------------------------------------------------- #
# Per-politician baseline
# --------------------------------------------------------------------------- #
def test_large_trade_is_flagged_and_explained_in_plain_english():
    rows = _monthly("Alice", "AAA", "P", "2024-01-05", 12)
    rows.append(_row("Alice", "NVDA", "P", "2025-01-10", "2025-01-25", amount=BIG))
    scored = score_trades(_frame(rows), T)
    big = _only(scored, "Alice", "NVDA", "2025-01-10")

    assert big["size_flag"] and big["unusual"]
    # 2024-01-05 falls just outside the 12 months before the 2025-01-25 disclosure.
    assert big["baseline_trades"] == 11
    assert big["baseline_typical_size"] == pytest.approx(8_000.5)
    assert big["size_ratio"] == pytest.approx(375_000.5 / 8_000.5)
    assert big["score"] >= 70 and big["level"] == "Very unusual"
    text = big["explanation"]
    assert "times their typical trade of around $8K" in text
    assert "first NVDA trade on record" in text
    for jargon in ("z-score", "sigma", "standard deviation", "percentile"):
        assert jargon not in text.lower()


def test_baseline_only_uses_trades_public_before_the_disclosure():
    """No look-ahead: trades made earlier but disclosed later never shape the baseline."""
    rows = []
    # Ten small trades made in 2024 but all disclosed in one late filing in March 2025.
    for i in range(10):
        traded = pd.Timestamp("2024-03-01") + pd.DateOffset(months=i)
        rows.append(_row("Bob", "AAA", "P", traded, "2025-03-01"))
    rows.append(_row("Bob", "MSFT", "P", "2025-01-10", "2025-02-01", amount=BIG))
    scored = score_trades(_frame(rows), T)
    big = _only(scored, "Bob", "MSFT", "2025-01-10")
    assert big["baseline_trades"] == 0
    assert not big["unusual"]


def test_trades_in_the_same_filing_do_not_judge_each_other():
    rows = _monthly("Cara", "AAA", "P", "2024-03-05", 8)
    rows.append(_row("Cara", "AAA", "P", "2025-01-02", "2025-01-30"))
    rows.append(_row("Cara", "ZZZ", "P", "2025-01-03", "2025-01-30", amount=BIG))
    scored = score_trades(_frame(rows), T)
    assert _only(scored, "Cara", "ZZZ", "2025-01-03")["baseline_trades"] == 8


def test_baseline_is_rolling_twelve_months():
    rows = _monthly("Dan", "AAA", "P", "2022-01-05", 6)  # older than 12 months: ignored
    rows += _monthly("Dan", "AAA", "P", "2024-06-05", 7)
    rows.append(_row("Dan", "NVDA", "P", "2025-02-01", "2025-02-20", amount=BIG))
    scored = score_trades(_frame(rows), T)
    assert _only(scored, "Dan", "NVDA", "2025-02-01")["baseline_trades"] == 7


def test_not_enough_history_is_never_flagged():
    rows = _monthly("Eve", "AAA", "P", "2024-06-05", 3)
    rows.append(_row("Eve", "NVDA", "P", "2024-12-01", "2024-12-20", amount=BIG))
    scored = score_trades(_frame(rows), T)
    big = _only(scored, "Eve", "NVDA", "2024-12-01")
    assert not big["has_history"] and not big["unusual"] and big["score"] == 0


def test_sale_by_someone_who_always_buys():
    rows = _monthly("Fay", "AAA", "P", "2024-01-05", 12)
    rows.append(_row("Fay", "AAA", "S", "2025-01-10", "2025-01-25"))
    scored = score_trades(_frame(rows), T)
    sale = _only(scored, "Fay", "AAA", "2025-01-10")
    assert sale["direction_flag"] and not sale["size_flag"]
    assert "They usually buy: 11 of their last 11 trades were purchases. This one is a sale." in sale["explanation"]


def test_sale_with_no_purchase_on_file_gets_portfolio_context():
    rows = _monthly("Gus", "AAA", "P", "2024-01-05", 12)
    rows.append(_row("Gus", "XOM", "S", "2025-01-10", "2025-01-25", amount=BIG))
    scored = score_trades(_frame(rows), T)
    text = _only(scored, "Gus", "XOM", "2025-01-10")["explanation"]
    assert "No earlier purchase of XOM is on file (our records start in 2024)" in text
    assert "of all the money they traded over that year" in text


def test_busy_spell_against_usual_pace():
    rows = _monthly("Hal", "AAA", "P", "2024-01-05", 12, lag=10)
    for d in range(8):
        traded = pd.Timestamp("2025-01-05") + pd.Timedelta(days=d)
        rows.append(_row("Hal", f"T{d}", "P", traded, "2025-01-20"))
    scored = score_trades(_frame(rows), T)
    spell = scored[scored["known_date"] == pd.Timestamp("2025-01-20")]
    assert spell["burst_flag"].all()
    bursts = activity_bursts(scored, T)
    assert len(bursts) == 1
    row = bursts.iloc[0]
    assert row["member"] == "Hal" and row["trades_disclosed"] == 8
    assert row["explanation"].startswith("8 trades in 30 days, against about 0.9 in a normal 30 days")


def test_thresholds_from_env_and_overrides(monkeypatch):
    monkeypatch.setenv("CONGRESS_PATTERNS_SIZE_MULTIPLE", "6")
    monkeypatch.setenv("CONGRESS_PATTERNS_CLUSTER_MIN_MEMBERS", "4")
    monkeypatch.setenv("CONGRESS_PATTERNS_BURST_DAYS", "not-a-number")
    t = BehaviourThresholds.from_env()
    assert t.size_multiple == 6.0 and t.cluster_min_members == 4 and t.burst_days == 30
    assert t.with_overrides(size_multiple=None, cluster_surprise=2.0).cluster_surprise == 2.0
    assert t.with_overrides(size_multiple=None).size_multiple == 6.0


def test_higher_size_threshold_removes_the_flag():
    rows = _monthly("Ian", "AAA", "P", "2024-01-05", 12)
    rows.append(_row("Ian", "NVDA", "P", "2025-01-10", "2025-01-25", amount=(50_001, 100_000, "$50,001 - $100,000")))
    frame = _frame(rows)
    assert _only(score_trades(frame, T), "Ian", "NVDA", "2025-01-10")["size_flag"]
    strict = T.with_overrides(size_multiple=20.0)
    assert not _only(score_trades(frame, strict), "Ian", "NVDA", "2025-01-10")["size_flag"]


# --------------------------------------------------------------------------- #
# Shared timing across politicians
# --------------------------------------------------------------------------- #
def _history_anchor():
    """One old trade so records reach back more than a year before 2025."""
    return [_row("Zed", "OLD", "P", "2023-01-02", "2023-01-10")]


def test_rare_overlap_is_unusual_timing_but_never_called_coordination():
    rows = _history_anchor()
    rows += [
        _row("Ann", "RARE", "P", "2025-03-03", "2025-03-20", party="D"),
        _row("Ben", "RARE", "P", "2025-03-05", "2025-03-25", party="R"),
        _row("Cal", "RARE", "P", "2025-03-07", "2025-04-02", party="R"),
    ]
    scored = score_trades(_frame(rows), T)
    clusters = shared_timing_clusters(scored, T)
    assert len(clusters) == 1
    c = clusters.iloc[0]
    assert c["evidence"] == UNUSUAL and c["members"] == 3
    assert c["detected_on"] == pd.Timestamp("2025-04-02")  # when the third became public
    text = c["explanation"]
    assert text.startswith("3 politicians bought RARE between 03 Mar and 07 Mar 2025.")
    assert "Democrat and Republican" in text
    assert "cannot show whether these politicians talked to each other" in text
    assert "coordinated" not in text.lower()


def test_popular_stock_overlap_is_common():
    rows = _history_anchor()
    # Six politicians buy POP every few days for the whole previous year.
    for k, member in enumerate(["P1", "P2", "P3", "P4", "P5", "P6"]):
        day = pd.Timestamp("2024-02-01") + pd.Timedelta(days=k)
        while day < pd.Timestamp("2025-02-01"):
            rows.append(_row(member, "POP", "P", day, day + pd.Timedelta(days=5)))
            day += pd.Timedelta(days=7)
    rows += [
        _row("Q1", "POP", "P", "2025-03-03", "2025-03-10"),
        _row("Q2", "POP", "P", "2025-03-04", "2025-03-10"),
        _row("Q3", "POP", "P", "2025-03-05", "2025-03-10"),
    ]
    scored = score_trades(_frame(rows), T)
    clusters = shared_timing_clusters(scored, T)
    late = clusters[clusters["date_from"] >= pd.Timestamp("2025-03-01")]
    assert len(late) == 1 and late.iloc[0]["evidence"] == COMMON
    assert "normal for this stock" in late.iloc[0]["explanation"]


def test_cluster_without_a_year_of_records_says_so():
    rows = [
        _row("Ann", "NEW", "P", "2023-03-03", "2023-03-20"),
        _row("Ben", "NEW", "P", "2023-03-05", "2023-03-25"),
        _row("Cal", "NEW", "P", "2023-03-07", "2023-04-02"),
    ]
    clusters = shared_timing_clusters(score_trades(_frame(rows), T), T)
    assert clusters.iloc[0]["evidence"] == NO_HISTORY


def test_cluster_is_invisible_before_its_third_member_is_public():
    rows = _history_anchor() + [
        _row("Ann", "RARE", "P", "2025-03-03", "2025-03-20"),
        _row("Ben", "RARE", "P", "2025-03-05", "2025-03-25"),
        _row("Cal", "RARE", "P", "2025-03-07", "2025-04-02"),
    ]
    scored = score_trades(_frame(rows), T)
    assert shared_timing_clusters(scored, T, as_of=pd.Timestamp("2025-04-01")).empty
    assert len(shared_timing_clusters(scored, T, as_of=pd.Timestamp("2025-04-02"))) == 1


def test_buys_and_sells_never_mix_in_one_cluster():
    rows = _history_anchor() + [
        _row("Ann", "MIX", "P", "2025-03-03", "2025-03-20"),
        _row("Ben", "MIX", "S", "2025-03-05", "2025-03-25"),
        _row("Cal", "MIX", "P", "2025-03-07", "2025-04-02"),
    ]
    assert shared_timing_clusters(score_trades(_frame(rows), T), T).empty


# --------------------------------------------------------------------------- #
# Payload + backtest
# --------------------------------------------------------------------------- #
def _payload_rows():
    rows = _history_anchor() + _monthly("Alice", "AAA", "P", "2024-01-05", 12)
    rows.append(_row("Alice", "NVDA", "P", "2025-01-10", "2025-01-25", amount=BIG))
    rows += [
        _row("Ann", "RARE", "P", "2025-01-03", "2025-01-20"),
        _row("Ben", "RARE", "P", "2025-01-05", "2025-01-22"),
        _row("Cal", "RARE", "P", "2025-01-07", "2025-01-24"),
    ]
    return rows


def test_payload_window_period_slice_and_as_of():
    frame = _frame(_payload_rows())
    p = behaviour_payload(frame, T, window_days=30)
    assert p["as_of"] == "2025-01-25"
    assert [r["ticker"] for r in p["unusual_trades"]] == ["NVDA"]
    assert p["summary"]["clusters_unusual"] == 1
    assert p["shared_timing"][0]["detected_on"] == "2025-01-24"
    assert "holdings are not tracked" in p["notes"]["holdings"]

    # Period slice without the NVDA row: baselines still work, the row is not reported.
    allowed = frame.index[frame["ticker"] != "NVDA"]
    assert behaviour_payload(frame, T, window_days=30, allowed_index=allowed)["unusual_trades"] == []

    # As of 2025-01-23 the NVDA trade and the third RARE buyer were not public yet.
    early = behaviour_payload(frame, T, window_days=30, as_of=pd.Timestamp("2025-01-23"))
    assert early["unusual_trades"] == [] and early["shared_timing"] == []


def test_analyse_is_memoised_per_frame_and_thresholds():
    frame = _frame(_payload_rows())
    first = analyse(frame, T)
    assert analyse(frame, T)[0] is first[0]
    assert analyse(frame, T.with_overrides(size_multiple=9.0))[0] is not first[0]


def _bars(start: str, closes: list[float]):
    d0 = date.fromisoformat(start)
    return ([d0 + timedelta(days=i) for i in range(len(closes))], closes)


def test_backtest_enters_after_disclosure_and_signs_by_direction():
    frame = _frame(_payload_rows())
    scored, clusters = analyse(frame, T)
    # NVDA: flat until disclosure (2025-01-25), jumps the next day, then flat.
    nvda = [100.0] * 16 + [150.0] * 60  # index 16 = 2025-01-26
    aaa = [10.0] * 500
    bars = {"NVDA": _bars("2025-01-10", nvda), "AAA": _bars("2024-01-01", aaa), "RARE": _bars("2025-01-01", [10.0] * 100)}
    result = run_backtest(
        scored,
        clusters,
        start=pd.Timestamp("2025-01-01"),
        end=pd.Timestamp("2025-01-31"),
        horizon_days=10,
        closes_loader=lambda tickers: bars,
    )
    groups = {g["group"]: g for g in result["groups"]}
    # Entry is the first session *after* disclosure (150), so the jump is not counted.
    assert groups["Unusual trades"]["with_prices"] == 1
    assert groups["Unusual trades"]["avg_move_pct"] == 0.0
    assert "not what the politician earned" in result["note"]


def test_backtest_drops_price_glitches_and_signs_sales():
    frame = _frame(
        _monthly("Fay", "AAA", "P", "2024-01-05", 12)
        + [_row("Fay", "AAA", "S", "2025-01-10", "2025-01-25")]
        + [_row("Fay", "BAD", "S", "2025-01-11", "2025-01-25")]
    )
    scored, clusters = analyse(frame, T)
    bars = {
        "AAA": _bars("2025-01-20", [100.0] * 7 + [90.0] * 40),  # falls after the sale: went their way
        "BAD": _bars("2025-01-20", [1.0] * 7 + [50.0] * 40),  # 50x in days: a bad bar, excluded
    }
    result = run_backtest(
        scored, clusters, start=pd.Timestamp("2025-01-01"), end=pd.Timestamp("2025-01-31"),
        horizon_days=5, closes_loader=lambda tickers: bars,
    )
    group = {g["group"]: g for g in result["groups"]}["Against usual direction"]
    assert group["trades"] == 2 and group["excluded_price_glitches"] == 1
    # AAA fell 10% after the sale was public: a sale "went their way" when the price drops.
    assert group["avg_move_pct"] == pytest.approx(10.0) and group["with_prices"] == 1
    assert group["went_their_way_pct"] == 100.0
