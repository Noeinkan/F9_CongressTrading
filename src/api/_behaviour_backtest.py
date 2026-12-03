"""Did flagged trades behave differently *after the public could see them*?

Backtest for PATTERNS_ROADMAP.md section 3. Look-ahead bias is avoided twice:

1. The flags themselves are point-in-time (:mod:`._behaviour_baseline` judges a
   trade only against trades public before its own disclosure date, and
   :mod:`._behaviour_timing` dates a cluster on the day its last needed member
   was disclosed).
2. The price move is measured from the first trading session *after* the
   disclosure date — the earliest moment an outsider could have acted — not
   from the trade date the politician enjoyed.

The move is signed by direction: a buy "went their way" if the price rose, a
sale if it fell. Prices come from the local daily-bar cache only (no network).
"""
from __future__ import annotations

import bisect
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

import pandas as pd

from ..config import price_cache_source
from ..db import get_connection, init_db
from ..polygon_prices import CACHE_TABLE_BY_SOURCE
from ._behaviour_timing import COMMON, UNUSUAL

Bars = dict[str, tuple[list[date], list[float]]]

BACKTEST_NOTE = (
    "Moves are measured from the first trading day after each trade was made public, so they show "
    "what someone reading the disclosure could have seen, not what the politician earned. "
    "Small groups give noisy averages; past patterns do not predict future prices. Not investment advice."
)


def load_closes_bulk(tickers: list[str]) -> Bars:
    """Cached daily closes for many tickers in one query (configured cache source)."""
    cleaned = sorted({str(t).strip().upper() for t in tickers if str(t).strip()})
    out: Bars = {}
    if not cleaned:
        return out
    source = price_cache_source().strip().lower()
    table = CACHE_TABLE_BY_SOURCE.get(source, CACHE_TABLE_BY_SOURCE["yahoo"])  # type: ignore[call-overload]
    conn = get_connection()
    try:
        init_db(conn)
        for i in range(0, len(cleaned), 500):  # SQLite caps bound parameters
            chunk = cleaned[i : i + 500]
            marks = ",".join("?" for _ in chunk)
            rows = conn.execute(
                f"SELECT UPPER(ticker), bar_date, close FROM {table} "
                f"WHERE UPPER(ticker) IN ({marks}) ORDER BY ticker, bar_date",
                chunk,
            ).fetchall()
            for ticker, bar_date, close in rows:
                try:
                    d, c = pd.Timestamp(bar_date).date(), float(close)
                except (TypeError, ValueError):
                    continue
                if c > 0:
                    dates, closes = out.setdefault(str(ticker), ([], []))
                    dates.append(d)
                    closes.append(c)
    finally:
        conn.close()
    return out


def _forward_move(bars: Bars, ticker: str, public_on: date, horizon_days: int) -> float | None:
    series = bars.get(ticker)
    if not series:
        return None
    dates, closes = series
    entry = bisect.bisect_right(dates, public_on)  # first session strictly after disclosure
    if entry >= len(dates):
        return None
    target = dates[entry] + timedelta(days=horizon_days)
    exit_ = bisect.bisect_left(dates, target, lo=entry)
    if exit_ >= len(dates):
        return None  # not matured yet
    return closes[exit_] / closes[entry] - 1.0


# A price that quintuples or loses 80% inside the horizon is far more often a bad
# bar or an unadjusted split in the cache than a real move; one such row once
# turned an average of ~0% into +842%. Excluded and counted, never silently kept.
_GLITCH_UP, _GLITCH_DOWN = 4.0, -0.8


def _group_stats(label: str, description: str, moves: list[tuple[float, float]], total: int) -> dict[str, Any]:
    """``moves`` holds ``(raw_price_move, move_signed_by_direction)`` pairs."""
    raw = pd.Series([m[0] for m in moves], dtype=float)
    signed = pd.Series([m[1] for m in moves], dtype=float)
    series = signed[(raw <= _GLITCH_UP) & (raw >= _GLITCH_DOWN)]
    return {
        "group": label,
        "description": description,
        "trades": total,
        "with_prices": len(series),
        "excluded_price_glitches": int(len(signed) - len(series)),
        "avg_move_pct": round(float(series.mean()) * 100, 2) if len(series) else None,
        "median_move_pct": round(float(series.median()) * 100, 2) if len(series) else None,
        "went_their_way_pct": round(float((series > 0).mean()) * 100, 1) if len(series) else None,
    }


def run_backtest(
    scored: pd.DataFrame,
    clusters: pd.DataFrame,
    *,
    start: pd.Timestamp,
    end: pd.Timestamp,
    horizon_days: int,
    closes_loader: Callable[[list[str]], Bars] = load_closes_bulk,
) -> dict[str, Any]:
    """Compare signed post-disclosure moves of flagged vs unflagged trades and clusters."""
    if scored.empty:
        return {"groups": [], "note": BACKTEST_NOTE}
    in_range = scored[
        (scored["known_date"] >= start) & (scored["known_date"] <= end) & (scored["ticker"] != "")
    ]
    cl = clusters
    if not cl.empty:
        cl = cl[(cl["detected_on"] >= start) & (cl["detected_on"] <= end)]
    tickers = list(in_range["ticker"].unique()) + (list(cl["ticker"].unique()) if not cl.empty else [])
    bars = closes_loader(tickers)

    def moves(frame: pd.DataFrame, date_col: str) -> list[tuple[float, float]]:
        out: list[tuple[float, float]] = []
        for ticker, when, direction in frame[["ticker", date_col, "direction"]].itertuples(index=False):
            m = _forward_move(bars, str(ticker), pd.Timestamp(when).date(), horizon_days)
            if m is not None:
                out.append((m, m if direction == "buy" else -m))
        return out

    with_history = in_range[in_range["has_history"]]
    groups = [
        ("Unusual trades", "Larger than usual or against the person's usual direction", with_history[with_history["unusual"]]),
        ("Much larger than usual", "Size flag only", with_history[with_history["size_flag"]]),
        ("Against usual direction", "Direction flag only", with_history[with_history["direction_flag"]]),
        ("Ordinary trades", "Same people, nothing flagged — the comparison group", with_history[~with_history["unusual"]]),
    ]
    out = [_group_stats(label, desc, moves(frame, "known_date"), len(frame)) for label, desc, frame in groups]
    if not cl.empty:
        for evidence, desc in ((UNUSUAL, "Shared timing well above the stock's normal level"), (COMMON, "Shared timing at the stock's normal level")):
            frame = cl[cl["evidence"] == evidence]
            out.append(_group_stats(f"Clusters: {evidence.lower()}", desc, moves(frame, "detected_on"), len(frame)))
    return {"groups": out, "note": BACKTEST_NOTE}
