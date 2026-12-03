"""Several politicians trading the same stock in the same direction at the same time.

PATTERNS_ROADMAP.md section 3, the cross-politician half. The existing
"Coordinated buying / selling" table (``detect_coordinated_trades``) counts every
member who touched a ticker in a 30–365 day window, so popular stocks always
top it. This module asks the narrower question a reader actually has: *is this
more overlap than this stock normally gets?*

For each cluster it compares the number of politicians who traded inside a
short window with how many would be expected from the stock's own previous
12 months, using only disclosures public by the day the cluster became visible.

What it can and cannot say is fixed in :data:`EVIDENCE_NOTE`: overlapping
timing is a statistical fact about public filings; coordination is a claim
about people talking to each other, which public filings cannot show.
"""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ._behaviour_baseline import BehaviourThresholds
from ._patterns_analytics import normalize_party

UNUSUAL = "Unusual timing"
COMMON = "Common overlap"
NO_HISTORY = "Not enough history"

EVIDENCE_NOTE = (
    "This shows only that the trades happened close together. Public disclosures cannot show "
    "whether these politicians talked to each other or acted on shared information. Popular "
    "stocks, index changes, earnings and big news often lead many people to trade at once."
)

# Below this, a stock with almost no congressional trading in the previous year
# would produce an absurd "1,000 times more than usual".
_MIN_EXPECTED = 0.25


def _clusters_for_group(g: pd.DataFrame, t: BehaviourThresholds) -> list[pd.DataFrame]:
    """Greedy windows: start at a trade, take everything within the window, keep
    the block when enough distinct politicians are in it, then move past it."""
    g = g.sort_values("transaction_date")
    dates = g["transaction_date"].to_numpy(dtype="datetime64[D]")
    members = g["member"].to_numpy(dtype=object)
    window = np.timedelta64(t.cluster_window_days, "D")
    out: list[pd.DataFrame] = []
    i, n = 0, len(g)
    while i < n:
        j = int(np.searchsorted(dates, dates[i] + window, side="right"))
        if len(set(members[i:j])) >= t.cluster_min_members:
            out.append(g.iloc[i:j])
            i = j
        else:
            i += 1
    return out


def _expected_members(
    history: pd.DataFrame, *, start: pd.Timestamp, detected: pd.Timestamp, t: BehaviourThresholds
) -> float:
    """Politician-days in the stock over the prior year, scaled to one window."""
    lookback = start - pd.Timedelta(days=t.baseline_days)
    prior = history[
        (history["known_date"] <= detected)
        & (history["transaction_date"] < start)
        & (history["transaction_date"] >= lookback)
    ]
    events = prior[["member", "transaction_date"]].drop_duplicates().shape[0]
    return events * t.cluster_window_days / t.baseline_days


def shared_timing_clusters(
    trades: pd.DataFrame,
    t: BehaviourThresholds,
    *,
    as_of: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Clusters of same-direction trades in one ticker by several politicians.

    ``trades`` is :func:`score_trades` output (needs ``size_flag``). With
    ``as_of`` only trades public by that day are used, as a backtest requires.
    """
    if trades.empty:
        return pd.DataFrame()
    sub = trades[trades["ticker"].astype(str) != ""]
    if as_of is not None:
        sub = sub[sub["known_date"] <= pd.Timestamp(as_of)]
    if sub.empty:
        return pd.DataFrame()
    records_start = pd.Timestamp(trades["known_date"].min())
    rows: list[dict[str, Any]] = []
    for (ticker, direction), g in sub.groupby(["ticker", "direction"], sort=False):
        if g["member"].nunique() < t.cluster_min_members:
            continue
        for block in _clusters_for_group(g, t):
            rows.append(_describe_cluster(ticker, direction, block, g, records_start, t))
    if not rows:
        return pd.DataFrame()
    out = pd.DataFrame(rows)
    order = {UNUSUAL: 0, COMMON: 1, NO_HISTORY: 2}
    out["_order"] = out["evidence"].map(order)
    out = out.sort_values(["_order", "detected_on", "surprise"], ascending=[True, False, False])
    return out.drop(columns="_order").reset_index(drop=True)


def _describe_cluster(
    ticker: str,
    direction: str,
    block: pd.DataFrame,
    history: pd.DataFrame,
    records_start: pd.Timestamp,
    t: BehaviourThresholds,
) -> dict[str, Any]:
    first_known = block.groupby("member")["known_date"].min().sort_values()
    detected = pd.Timestamp(first_known.iloc[t.cluster_min_members - 1])
    start = pd.Timestamp(block["transaction_date"].min())
    end = pd.Timestamp(block["transaction_date"].max())
    members = sorted(block["member"].astype(str).unique())
    observed = len(members)
    expected = _expected_members(history, start=start, detected=detected, t=t)
    has_history = start - pd.Timedelta(days=t.baseline_days) >= records_start
    surprise = observed / max(expected, _MIN_EXPECTED)
    if not has_history:
        evidence = NO_HISTORY
    elif surprise >= t.cluster_surprise:
        evidence = UNUSUAL
    else:
        evidence = COMMON
    parties = sorted({normalize_party(p) for p in block["party"]} - {"Unknown"})
    large = int(block.get("size_flag", pd.Series(False, index=block.index)).fillna(False).astype(bool).sum())
    same_day = int(block.groupby("transaction_date")["member"].nunique().max())
    family = int(block["owner_type"].astype(str).str.lower().isin({"spouse", "joint", "dependent"}).sum()) if "owner_type" in block else 0
    return {
        "ticker": ticker,
        "direction": direction,
        "members": observed,
        "member_names": ", ".join(members),
        "trades": len(block),
        "date_from": start,
        "date_to": end,
        "detected_on": detected,
        "expected_members": round(expected, 2),
        "surprise": round(surprise, 1),
        "evidence": evidence,
        "parties": ", ".join(parties),
        "unusually_large_trades": large,
        "explanation": _explain_cluster(
            ticker=ticker,
            direction=direction,
            observed=observed,
            start=start,
            end=end,
            expected=expected,
            surprise=surprise,
            evidence=evidence,
            parties=parties,
            large=large,
            same_day=same_day,
            family=family,
            trades=len(block),
            t=t,
        ),
    }


def _explain_cluster(
    *,
    ticker: str,
    direction: str,
    observed: int,
    start: pd.Timestamp,
    end: pd.Timestamp,
    expected: float,
    surprise: float,
    evidence: str,
    parties: list[str],
    large: int,
    same_day: int,
    family: int,
    trades: int,
    t: BehaviourThresholds,
) -> str:
    verb = "bought" if direction == "buy" else "sold"
    span = (
        f"on {start:%d %b %Y}"
        if start == end
        else f"between {start:%d %b} and {end:%d %b %Y}"
    )
    parts = [f"{observed} politicians {verb} {ticker} {span}."]
    if evidence == NO_HISTORY:
        parts.append("Our records do not reach back a full year before this, so we cannot say whether that is normal for this stock.")
    else:
        usual = f"about {expected:.1f}" if expected >= 0.05 else "almost none"
        parts.append(
            f"In the previous 12 months, {usual} would usually do that within {t.cluster_window_days} days"
            + (f", so this is roughly {surprise:.0f} times the usual level." if evidence == UNUSUAL else ", so this level of overlap is normal for this stock.")
        )
    if len(parties) >= 2:
        parts.append(f"They come from more than one party ({' and '.join(parties)}).")
    if same_day >= 2:
        parts.append(f"Up to {same_day} of them traded on the same day.")
    if large:
        parts.append(f"{large} of the {trades} trades were unusually large for the person making them.")
    if family:
        parts.append(f"{family} of the trades were reported for a spouse, joint account or dependant.")
    parts.append(EVIDENCE_NOTE)
    return " ".join(parts)
