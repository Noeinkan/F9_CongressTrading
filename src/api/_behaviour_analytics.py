"""Facade for the behaviour-vs-history feature (PATTERNS_ROADMAP.md section 3).

One place that turns the full transaction table into the JSON-ready payloads
the Patterns page, the nightly export and the backtest share, so the three can
never disagree. Scoring every trade point-in-time takes a few seconds on the
full table, so the result is memoised against the (cached) transaction frame.
"""
from __future__ import annotations

from threading import Lock
from typing import Any

import pandas as pd

from ._behaviour_backtest import run_backtest
from ._behaviour_baseline import (
    BehaviourThresholds,
    activity_bursts,
    evaluation_window,
    score_trades,
)
from ._behaviour_timing import COMMON, EVIDENCE_NOTE, NO_HISTORY, UNUSUAL, shared_timing_clusters
from .serialize import records

HOLDINGS_NOTE = (
    "Politicians' full holdings are not tracked here: only their disclosed trades. Portfolio context "
    "therefore means their own trading record (first trade in a stock, share of a year's trading), "
    "never the share of their wealth."
)
METHOD_NOTE = (
    "Each trade is compared with the same politician's trades from the 12 months before it was made "
    "public, using only filings that were already public at the time. Amounts are disclosed as ranges, "
    "so sizes use the middle of each range."
)

TRADE_COLUMNS = [
    "member",
    "chamber",
    "party",
    "ticker",
    "issuer_name",
    "direction",
    "transaction_type_label",
    "transaction_date",
    "known_date",
    "amount_range_raw",
    "owner_type",
    "score",
    "level",
    "size_flag",
    "direction_flag",
    "burst_flag",
    "size_ratio",
    "baseline_trades",
    "baseline_typical_size",
    "baseline_buy_share",
    "explanation",
]
BURST_COLUMNS = [
    "member",
    "chamber",
    "party",
    "known_date",
    "recent_trades",
    "expected_trades",
    "pace_multiple",
    "trades_disclosed",
    "buys",
    "sells",
    "tickers",
    "explanation",
]
CLUSTER_COLUMNS = [
    "ticker",
    "direction",
    "members",
    "member_names",
    "trades",
    "date_from",
    "date_to",
    "detected_on",
    "expected_members",
    "surprise",
    "evidence",
    "parties",
    "unusually_large_trades",
    "explanation",
]

_lock = Lock()
_memo: dict[BehaviourThresholds, tuple[pd.DataFrame, pd.DataFrame]] = {}
_memo_source: pd.DataFrame | None = None


def analyse(frame: pd.DataFrame, thresholds: BehaviourThresholds) -> tuple[pd.DataFrame, pd.DataFrame]:
    """``(scored_trades, clusters)`` for the full table, memoised per frame + thresholds."""
    global _memo_source
    with _lock:
        if _memo_source is not frame:
            _memo.clear()
            _memo_source = frame
        hit = _memo.get(thresholds)
        if hit is not None:
            return hit
    scored = score_trades(frame, thresholds)
    clusters = shared_timing_clusters(scored, thresholds)
    with _lock:
        if _memo_source is frame:
            if len(_memo) > 16:
                _memo.clear()
            _memo[thresholds] = (scored, clusters)
    return scored, clusters


def _restrict_to(frame: pd.DataFrame, allowed_index: pd.Index | None) -> pd.DataFrame:
    if allowed_index is None or frame.empty:
        return frame
    return frame.loc[frame.index.isin(allowed_index)]


def behaviour_payload(
    frame: pd.DataFrame,
    thresholds: BehaviourThresholds,
    *,
    window_days: int,
    as_of: pd.Timestamp | None = None,
    allowed_index: pd.Index | None = None,
    limit: int = 100,
) -> dict[str, Any]:
    """Unusual trades, busy spells and shared-timing clusters disclosed in the window.

    ``allowed_index`` keeps the page's period filter: only trades in the slice are
    *reported*, while baselines always use every politician's full history.
    """
    scored, clusters = analyse(frame, thresholds)
    if as_of is not None and not clusters.empty:
        # A historical "as of" view must not show clusters completed later.
        clusters = shared_timing_clusters(scored[scored["known_date"] <= as_of], thresholds)
    window, end = evaluation_window(scored, window_days=window_days, as_of=as_of)
    window = _restrict_to(window, allowed_index)
    unusual = window[window["unusual"]].sort_values(["score", "known_date"], ascending=[False, False]) if not window.empty else window
    bursts = activity_bursts(window, thresholds) if not window.empty else pd.DataFrame()
    if not clusters.empty and end is not None:
        start = end - pd.Timedelta(days=window_days)
        clusters = clusters[(clusters["detected_on"] > start) & (clusters["detected_on"] <= end)]
    evaluated_members = int(window["member"].nunique()) if not window.empty else 0
    with_history = int(window.loc[window["has_history"], "member"].nunique()) if not window.empty else 0
    count = lambda label: int((clusters["evidence"] == label).sum()) if not clusters.empty else 0  # noqa: E731
    return {
        "as_of": end.strftime("%Y-%m-%d") if end is not None else None,
        "window_days": window_days,
        "thresholds": thresholds.as_dict(),
        "summary": {
            "trades_checked": int(len(window)),
            "trades_with_history": int(window["has_history"].sum()) if not window.empty else 0,
            "unusual_trades": int(len(unusual)),
            "busy_spells": int(len(bursts)),
            "clusters_unusual": count(UNUSUAL),
            "clusters_common": count(COMMON),
            "clusters_no_history": count(NO_HISTORY),
            "members_checked": evaluated_members,
            "members_with_history": with_history,
        },
        "notes": {"method": METHOD_NOTE, "holdings": HOLDINGS_NOTE, "coordination": EVIDENCE_NOTE},
        "unusual_trades": records(
            unusual.head(limit), TRADE_COLUMNS, date_columns=("transaction_date", "known_date")
        ),
        "busy_spells": records(bursts.head(limit), BURST_COLUMNS, date_columns=("known_date",)),
        "shared_timing": records(
            clusters.head(limit), CLUSTER_COLUMNS, date_columns=("date_from", "date_to", "detected_on")
        ),
    }


def backtest_payload(
    frame: pd.DataFrame,
    thresholds: BehaviourThresholds,
    *,
    start: pd.Timestamp,
    end: pd.Timestamp,
    horizon_days: int,
) -> dict[str, Any]:
    scored, clusters = analyse(frame, thresholds)
    result = run_backtest(scored, clusters, start=start, end=end, horizon_days=horizon_days)
    return {
        "start": start.strftime("%Y-%m-%d"),
        "end": end.strftime("%Y-%m-%d"),
        "horizon_days": horizon_days,
        "thresholds": thresholds.as_dict(),
        **result,
    }
