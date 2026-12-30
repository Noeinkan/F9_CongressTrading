"""Patterns route: committee relevance, coordinated trades, call/put,
volume anomalies, bipartisan activity, and behaviour vs each politician's own
12-month history (``/behaviour``, ``/behaviour_backtest``).

Reproduces the analytics surface of ``src/dashboard_pages/patterns.py`` as
plain JSON. The pure pandas helpers live in :mod:`src.api._patterns_analytics`
(Streamlit-free copies of ``dashboard_shared.analytics``); this router is a
thin shell that calls them and serializes the result.
"""
from __future__ import annotations

from typing import Any, Literal

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query

from .._behaviour_analytics import backtest_payload, behaviour_payload
from .._behaviour_baseline import BehaviourThresholds
from .._constants import COMMITTEE_SECTOR_MAP
from .._followed_people import followed_payload, followed_trades_payload
from .._patterns_analytics import (
    bipartisan_tickers,
    call_put_monthly,
    committee_relevance_coverage,
    committee_relevant_trades,
    coordinated_pattern_transactions,
    detect_coordinated_trades,
    load_committee_assignments_live,
    score_committee_relevance,
    sector_monthly,
    summarize_committee_relevance,
    volume_anomalies,
)
from .._timing_skill import timing_payload
from ..query import Slice, get_slice
from ..security import require_auth
from ..serialize import iso_date, records

router = APIRouter(prefix="/api/patterns", tags=["patterns"])


_COMMITTEE_DRILL_COLUMNS = [
    "ticker",
    "sector",
    "matching_committees",
    "transaction_type_label",
    "transaction_date",
    "amount_range_raw",
]


def _committee_relevance(
    filtered: pd.DataFrame,
    assignments: dict[str, list[str]],
) -> dict[str, Any]:
    if not assignments:
        return {
            "summary": [],
            "members_with_overlap": [],
            "coverage": {
                "member_coverage_pct": 0.0,
                "sector_coverage_pct": 0.0,
                "members_mapped": 0,
            },
        }
    coverage = committee_relevance_coverage(filtered, assignments)
    scored = score_committee_relevance(filtered, assignments, COMMITTEE_SECTOR_MAP)
    if scored.empty:
        return {"summary": [], "members_with_overlap": [], "coverage": coverage}
    summary = summarize_committee_relevance(scored)
    relevant = committee_relevant_trades(scored)
    members_with_overlap = (
        sorted(relevant["member"].astype(str).unique().tolist()) if not relevant.empty else []
    )
    return {
        "summary": records(
            summary,
            [
                "member",
                "chamber",
                "party",
                "total_trades",
                "relevant_trades",
                "relevance_pct",
                "top_committee",
                "top_sector",
            ],
        ),
        "members_with_overlap": members_with_overlap,
        "coverage": coverage,
    }


def _coordinated(
    filtered: pd.DataFrame,
    *,
    window_days: int,
    min_members: int,
    limit: int,
) -> list[dict[str, Any]]:
    if filtered.empty:
        return []
    out = detect_coordinated_trades(
        filtered, window_days=window_days, min_members=min_members
    )
    if out.empty:
        return []
    out = out.head(limit)
    return records(
        out,
        ["ticker", "pattern", "members", "member_names", "trades", "date_from", "date_to"],
        date_columns=("date_from", "date_to"),
    )


def _call_put(filtered: pd.DataFrame) -> dict[str, Any]:
    cp = call_put_monthly(filtered)
    if cp.empty:
        return {"monthly": [], "ratio": []}
    monthly = records(cp, ["month", "option_side", "transactions"], date_columns=("month",))
    pivot = (
        cp.pivot(index="month", columns="option_side", values="transactions")
        .fillna(0)
        .reset_index()
    )
    ratio_records: list[dict[str, Any]] = []
    if "Call" in pivot.columns and "Put" in pivot.columns:
        for _, row in pivot.iterrows():
            call_n = float(row["Call"])
            put_n = float(row["Put"])
            ratio = (call_n / put_n) if put_n > 0 else float(call_n)
            ratio_records.append(
                {
                    "month": iso_date(row["month"]),
                    "call": int(call_n),
                    "put": int(put_n),
                    "call_put_ratio": float(ratio),
                }
            )
    return {"monthly": monthly, "ratio": ratio_records}


def _sector_monthly(filtered: pd.DataFrame) -> list[dict[str, Any]]:
    return records(
        sector_monthly(filtered),
        ["month", "sector", "transactions"],
        date_columns=("month",),
    )


def _volume_anomalies(filtered: pd.DataFrame, *, window_days: int) -> list[dict[str, Any]]:
    out = volume_anomalies(filtered, recent_days=window_days)
    if out.empty:
        return []
    rows: list[dict[str, Any]] = []
    for _, row in out.iterrows():
        spark_raw = row.get("sparkline") or []
        sparkline = [
            {"month": iso_date(point.get("month")), "value": float(point.get("value") or 0)}
            for point in spark_raw
            if isinstance(point, dict)
        ]
        rows.append(
            {
                "ticker": str(row["ticker"]),
                "recent_disclosures": int(row["recent_disclosures"]),
                "recent_per_month": float(row["recent_per_month"]),
                "prior_per_month": float(row["prior_per_month"]),
                "spike_ratio": float(row["spike_ratio"]),
                "sparkline": sparkline,
            }
        )
    return rows


def _summary(
    s: Slice,
    *,
    window_days: int,
    min_members: int,
    coordinated_limit: int,
) -> dict[str, Any]:
    assignments = load_committee_assignments_live()
    committee = _committee_relevance(s.filtered, assignments)
    return {
        "ready": s.ready,
        "window_days": window_days,
        "min_members": min_members,
        "coordinated_limit": coordinated_limit,
        "committee": committee,
        "coordinated": _coordinated(
            s.filtered,
            window_days=window_days,
            min_members=min_members,
            limit=coordinated_limit,
        ),
        "call_put": _call_put(s.filtered),
        "sector_monthly": _sector_monthly(s.filtered),
        "volume_anomalies": _volume_anomalies(s.filtered, window_days=window_days),
        "bipartisan": records(
            bipartisan_tickers(s.filtered, window_days=window_days),
            [
                "ticker",
                "members",
                "democrat_trades",
                "republican_trades",
                "member_names",
                "date_from",
                "date_to",
            ],
            date_columns=("date_from", "date_to"),
        ),
    }


@router.get("/summary")
def patterns_summary(
    s: Slice = Depends(get_slice),
    window_days: int = Query(90, ge=30, le=365),
    min_members: int = Query(2, ge=2, le=8),
    coordinated_limit: int = Query(50, ge=1, le=500),
    _user: str = Depends(require_auth),
) -> dict[str, Any]:
    """All data needed to render the Patterns page for the current period slice."""
    if not s.ready:
        return {
            "ready": False,
            "window_days": window_days,
            "min_members": min_members,
            "coordinated_limit": coordinated_limit,
            "committee": _committee_relevance(s.filtered, {}),
            "coordinated": [],
            "call_put": {"monthly": [], "ratio": []},
            "sector_monthly": [],
            "volume_anomalies": [],
            "bipartisan": [],
        }
    return _summary(
        s,
        window_days=window_days,
        min_members=min_members,
        coordinated_limit=coordinated_limit,
    )


def _thresholds(
    size_multiple: float | None,
    min_baseline_trades: int | None,
    cluster_window_days: int | None,
    cluster_min_members: int | None,
    cluster_surprise: float | None,
) -> BehaviourThresholds:
    """Env defaults (``CONGRESS_PATTERNS_*``), then any query-string override."""
    return BehaviourThresholds.from_env().with_overrides(
        size_multiple=size_multiple,
        min_baseline_trades=min_baseline_trades,
        cluster_window_days=cluster_window_days,
        cluster_min_members=cluster_min_members,
        cluster_surprise=cluster_surprise,
    )


def _parse_day(raw: str | None, name: str) -> pd.Timestamp | None:
    if not raw:
        return None
    ts = pd.to_datetime(raw, errors="coerce")
    if pd.isna(ts):
        raise HTTPException(status_code=422, detail=f"Invalid {name} '{raw}' (use YYYY-MM-DD).")
    return pd.Timestamp(ts).normalize()


_SIZE_Q = Query(None, ge=1.5, le=50, description="Flag trades this many times the typical size.")
_MIN_BASE_Q = Query(None, ge=2, le=100, description="Trades needed before a baseline counts.")
_CL_WINDOW_Q = Query(None, ge=1, le=90, description="Shared-timing window in days.")
_CL_MEMBERS_Q = Query(None, ge=2, le=10, description="Politicians needed for a cluster.")
_CL_SURPRISE_Q = Query(None, ge=1, le=100, description="Observed / expected politicians for 'unusual'.")


@router.get("/behaviour")
def behaviour(
    s: Slice = Depends(get_slice),
    window_days: int = Query(90, ge=7, le=730, description="Trades made public in this many days."),
    as_of: str | None = Query(None, description="YYYY-MM-DD: view the page as it was on this day."),
    limit: int = Query(100, ge=1, le=500),
    size_multiple: float | None = _SIZE_Q,
    min_baseline_trades: int | None = _MIN_BASE_Q,
    cluster_window_days: int | None = _CL_WINDOW_Q,
    cluster_min_members: int | None = _CL_MEMBERS_Q,
    cluster_surprise: float | None = _CL_SURPRISE_Q,
    _user: str = Depends(require_auth),
) -> dict[str, Any]:
    """Trades unusual for the politician making them, and shared timing across politicians."""
    thresholds = _thresholds(
        size_multiple, min_baseline_trades, cluster_window_days, cluster_min_members, cluster_surprise
    )
    if not s.ready:
        return {"ready": False, **behaviour_payload(s.transactions.iloc[:0], thresholds, window_days=window_days)}
    payload = behaviour_payload(
        s.transactions,
        thresholds,
        window_days=window_days,
        as_of=_parse_day(as_of, "as_of"),
        allowed_index=s.filtered.index,
        limit=limit,
    )
    return {"ready": True, **payload}


@router.get("/behaviour_backtest")
def behaviour_backtest(
    s: Slice = Depends(get_slice),
    start: str | None = Query(None, description="First disclosure date (YYYY-MM-DD). Default: 2 years before end."),
    end: str | None = Query(None, description="Last disclosure date (YYYY-MM-DD). Default: latest disclosure."),
    horizon_days: int = Query(30, ge=5, le=365, description="Days after disclosure to measure the price move."),
    size_multiple: float | None = _SIZE_Q,
    min_baseline_trades: int | None = _MIN_BASE_Q,
    cluster_window_days: int | None = _CL_WINDOW_Q,
    cluster_min_members: int | None = _CL_MEMBERS_Q,
    cluster_surprise: float | None = _CL_SURPRISE_Q,
    _user: str = Depends(require_auth),
) -> dict[str, Any]:
    """Post-disclosure price moves of flagged vs ordinary trades (no look-ahead)."""
    thresholds = _thresholds(
        size_multiple, min_baseline_trades, cluster_window_days, cluster_min_members, cluster_surprise
    )
    frame = s.transactions
    end_ts = _parse_day(end, "end")
    if end_ts is None:
        latest = pd.to_datetime(frame["filing_date"], errors="coerce").max() if not frame.empty else pd.NaT
        end_ts = pd.Timestamp(latest).normalize() if pd.notna(latest) else pd.Timestamp.today().normalize()
    start_ts = _parse_day(start, "start")
    if start_ts is None:
        start_ts = end_ts - pd.DateOffset(years=2)
    if start_ts > end_ts:
        raise HTTPException(status_code=422, detail="start must be on or before end.")
    return {
        "ready": s.ready,
        **backtest_payload(frame, thresholds, start=start_ts, end=end_ts, horizon_days=horizon_days),
    }


@router.get("/timing")
def timing(
    s: Slice = Depends(get_slice),
    ticker: str | None = Query(None, max_length=20, description="Only people who traded this ticker."),
    _user: str = Depends(require_auth),
) -> dict[str, Any]:
    """How well each politician's trades hit local lows (buys) and highs (sales)."""
    frame = s.transactions if s.ready else s.transactions.iloc[:0]
    symbol = (ticker or "").strip().upper() or None
    return {"ready": s.ready, **timing_payload(frame, allowed_index=s.filtered.index, ticker=symbol)}


@router.get("/followed")
def followed(
    s: Slice = Depends(get_slice),
    _user: str = Depends(require_auth),
) -> dict[str, Any]:
    """Who the Telegram alerts follow, why, and how their trades did. Whole history."""
    return {"ready": s.ready, **followed_payload(s.transactions if s.ready else s.transactions.iloc[:0])}


@router.get("/followed/trades")
def followed_trades(
    member: str = Query(..., min_length=1, max_length=200, description="Member full name."),
    horizon: Literal["90", "365"] = Query("90", description="Days after the trade."),
    s: Slice = Depends(get_slice),
    _user: str = Depends(require_auth),
) -> dict[str, Any]:
    """The trades and prices behind one person's result against the S&P 500."""
    frame = s.transactions if s.ready else s.transactions.iloc[:0]
    return {"ready": s.ready, **followed_trades_payload(frame, member, int(horizon))}


@router.get("/committee_relevant")
def committee_relevant(
    member: str = Query(..., min_length=1, description="Member full name."),
    s: Slice = Depends(get_slice),
    _user: str = Depends(require_auth),
) -> dict[str, Any]:
    """Disclosures for one member where their committees overlap the traded sector."""
    assignments = load_committee_assignments_live()
    if not assignments:
        return {"member": member, "assignments_loaded": False, "rows": []}
    scored = score_committee_relevance(s.filtered, assignments, COMMITTEE_SECTOR_MAP)
    relevant = committee_relevant_trades(scored)
    member_rel = relevant.loc[relevant["member"].astype(str) == member] if not relevant.empty else relevant
    return {
        "member": member,
        "assignments_loaded": True,
        "rows": records(
            member_rel,
            _COMMITTEE_DRILL_COLUMNS,
            date_columns=("transaction_date",),
        ),
    }


@router.get("/coordinated_transactions")
def coordinated_transactions(
    ticker: str = Query(..., min_length=1),
    pattern: str = Query(..., min_length=1, description='"Coordinated buy" or "Coordinated sell"'),
    window_days: int = Query(90, ge=30, le=365),
    limit: int = Query(200, ge=1, le=1000),
    s: Slice = Depends(get_slice),
    _user: str = Depends(require_auth),
) -> dict[str, Any]:
    """Return the disclosure rows backing a single coordinated-pattern row."""
    out = coordinated_pattern_transactions(
        s.filtered, ticker=ticker, pattern=pattern, window_days=window_days
    )
    if not out.empty and limit < len(out):
        out = out.head(limit)
    return {
        "ticker": ticker,
        "pattern": pattern,
        "window_days": window_days,
        "limit": limit,
        "rows": records(
            out,
            [
                "member",
                "ticker",
                "transaction_type_label",
                "transaction_date",
                "filing_date",
                "amount_range_raw",
                "chamber",
                "party",
            ],
            date_columns=("transaction_date", "filing_date"),
        ),
    }
