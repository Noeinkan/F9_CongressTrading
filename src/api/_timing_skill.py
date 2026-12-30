"""Who picks good moments: "buy low, sell high" as a 0-100 score per politician.

For each trade, the closing price that day is ranked among all closes from
``WINDOW_DAYS`` before to ``WINDOW_DAYS`` after it. A purchase at the lowest
price of that window scores 100, at the highest 0; a sale is the other way
round. A day picked at random scores 50 on average whether the stock is rising
or falling, because the window is centred on the trade.

Two choices keep one busy day from deciding a score: the same person's trades
in one stock, on one day, in one direction are one decision, and a person's
score is the average of their *days*, not of their trades.

The move against the S&P 500 is reported next to the score but never ranks
anyone: on the real table (2026-12-26) the score repeated between the first and
second half of a person's trades (rank correlation about 0.7), the move against
the market did not (about 0).
"""
from __future__ import annotations

import bisect
import math
from collections.abc import Callable
from datetime import date, timedelta
from threading import Lock
from typing import Any

import numpy as np
import pandas as pd

from ..utils import is_non_equity_asset
from ._behaviour_backtest import _GLITCH_DOWN, _GLITCH_UP, Bars, load_closes_bulk
from ._behaviour_baseline import prepare_trades
from ._patterns_analytics import classify_option_side
from ._share_class import ticker_mask

WINDOW_DAYS = 45
HORIZON_DAYS = 90
#: Shown next to the 90 days, never used to rank: some people hold for years.
LONG_HORIZON_DAYS = 365
BENCHMARK = "SPY"
MIN_TRADES = 20
MIN_DAYS = 10
#: Trades weeks apart share most of their price window, so certainty is judged
#: on months, not trades, and with a stricter bar than the usual 2.
MIN_MONTHS = 6
CLEAR_T = 2.6
_MAX_CLOSED_DAYS = 5

BETTER, WORSE, UNCLEAR, TOO_FEW = "better", "worse", "unclear", "too_few"

NOTE = (
    f"Each trade's price is ranked against the closing prices of the {WINDOW_DAYS} days before and "
    f"after it: 100 is the lowest price for a purchase or the highest for a sale, 50 is what a random "
    f"day gives. Trades from the last {WINDOW_DAYS} days wait for their prices; options and bonds are "
    f"left out. The score looks back at prices nobody knew at the time, and it says nothing about why "
    f"someone traded. It is not a signal to follow."
)


def _session(bars: Bars, ticker: str, day: date) -> int | None:
    """Index of the first session on or after ``day``, within a long weekend of it."""
    series = bars.get(ticker)
    if not series:
        return None
    i = bisect.bisect_left(series[0], day)
    if i >= len(series[0]) or (series[0][i] - day).days > _MAX_CLOSED_DAYS:
        return None
    return i


def price_rank(bars: Bars, ticker: str, day: date) -> float | None:
    """Where the day's close sits in its window: 0 = lowest, 1 = highest."""
    i = _session(bars, ticker, day)
    if i is None:
        return None
    dates, closes = bars[ticker]
    lo, hi = day - timedelta(days=WINDOW_DAYS), day + timedelta(days=WINDOW_DAYS)
    if dates[-1] < hi or dates[0] > lo + timedelta(days=_MAX_CLOSED_DAYS):
        return None
    window = np.asarray(closes[bisect.bisect_left(dates, lo) : bisect.bisect_right(dates, hi)])
    # About 62 sessions fit; far fewer means a hole in the prices. A fivefold range
    # is an unadjusted split far more often than a real move.
    if len(window) < WINDOW_DAYS or window.max() / window.min() > 1 + _GLITCH_UP:
        return None
    below = float((window < closes[i]).sum())
    ties = float((window == closes[i]).sum()) - 1
    return (below + ties / 2) / (len(window) - 1)


def _move(bars: Bars, ticker: str, day: date, horizon: int) -> tuple[date, float, date, float] | None:
    """Start date and close, end date and close; None without both or on a broken price."""
    start = _session(bars, ticker, day)
    end = _session(bars, ticker, day + timedelta(days=horizon))
    if start is None or end is None:
        return None
    dates, closes = bars[ticker]
    move = closes[end] / closes[start] - 1.0
    if not _GLITCH_DOWN <= move <= _GLITCH_UP:
        return None
    return dates[start], closes[start], dates[end], closes[end]


#: What one edge is made of, kept beside it so the page can show the working.
WORKING = ("from_date", "from_close", "to_date", "to_close", "spy_from", "spy_to")


def _edge(bars: Bars, ticker: str, day: date, *, buy: bool, horizon: int) -> tuple[Any, ...]:
    """The edge in percent, then the ``WORKING`` values it was computed from."""
    own, market = _move(bars, ticker, day, horizon), _move(bars, BENCHMARK, day, horizon)
    if own is None or market is None:
        return (math.nan, *(None for _ in WORKING))
    edge = 100 * (own[3] / own[1] - market[3] / market[1])
    return (edge if buy else -edge, *own, market[1], market[3])


def score_decisions(
    frame: pd.DataFrame, *, closes_loader: Callable[[list[str]], Bars] | None = None
) -> pd.DataFrame:
    """One row per decision: ``score`` (0-100), ``edge`` and ``edge_1y`` (% against the S&P 500).

    The prices behind each edge follow it, as ``<name>_90`` and ``<name>_365``.
    """
    trades = prepare_trades(frame)
    if trades.empty:
        return pd.DataFrame()
    trades = trades[trades["ticker"] != ""]
    # Selling a put is not selling the stock: only plain shares and funds count.
    shares = [
        not is_non_equity_asset(str(r.get("ticker")), str(r.get("asset_name_raw") or ""))
        and classify_option_side(r) == "Stock"  # type: ignore[arg-type]
        for r in trades.to_dict("records")
    ]
    trades = trades[shares].drop_duplicates(["member", "ticker", "transaction_date", "direction"])
    if trades.empty:
        return pd.DataFrame()
    bars = (closes_loader or load_closes_bulk)([*trades["ticker"].unique(), BENCHMARK])
    scores: list[float] = []
    edges: dict[int, list[tuple[Any, ...]]] = {HORIZON_DAYS: [], LONG_HORIZON_DAYS: []}
    for ticker, when, direction in trades[["ticker", "transaction_date", "direction"]].itertuples(index=False):
        day, buy = when.date(), direction == "buy"
        rank = price_rank(bars, ticker, day)
        scores.append(math.nan if rank is None else 100 * (1 - rank if buy else rank))
        for horizon, found in edges.items():
            found.append(_edge(bars, ticker, day, buy=buy, horizon=horizon))
    keep = [c for c in ("member", "chamber", "party", "ticker", "transaction_date", "direction") if c in trades]
    parts = [trades[keep].assign(score=scores)]
    for horizon, column in ((HORIZON_DAYS, "edge"), (LONG_HORIZON_DAYS, "edge_1y")):
        names = [column, *(f"{name}_{horizon}" for name in WORKING)]
        parts.append(pd.DataFrame(edges[horizon], columns=names, index=trades.index))
    return pd.concat(parts, axis=1)


_lock = Lock()
_memo: tuple[pd.DataFrame, pd.DataFrame] | None = None


def scored(frame: pd.DataFrame) -> pd.DataFrame:
    """:func:`score_decisions` for the full table, kept until the table is reloaded."""
    global _memo
    with _lock:
        if _memo is None or _memo[0] is not frame:
            _memo = (frame, score_decisions(frame))
        return _memo[1]


def _verdict(days: pd.Series, trades: int) -> str:
    """``days`` is the average score per trading day, indexed by date."""
    if trades < MIN_TRADES or len(days) < MIN_DAYS:
        return TOO_FEW
    mean = float(days.mean())
    by_month = (days - mean).groupby(days.index.to_period("M")).sum()  # type: ignore[attr-defined]
    months = len(by_month)
    if months < MIN_MONTHS:
        return UNCLEAR
    error = math.sqrt(float((by_month**2).sum()) * months / (months - 1)) / len(days)
    if abs(mean - 50) <= CLEAR_T * error:
        return UNCLEAR
    return BETTER if mean > 50 else WORSE


def _day_mean(g: pd.DataFrame, column: str) -> float | None:
    values = g.dropna(subset=[column])
    if values.empty:
        return None
    return round(float(values.groupby("transaction_date")[column].mean().mean()), 1)


def member_row(member: str, g: pd.DataFrame) -> dict[str, Any]:
    done = g.dropna(subset=["score"])
    days = done.groupby("transaction_date")["score"].mean()
    last = g.sort_values("transaction_date").iloc[-1]
    return {
        "member": member,
        "chamber": str(last.get("chamber") or ""),
        "party": str(last.get("party") or ""),
        "trades": len(done),
        "days": len(days),
        "score": _day_mean(g, "score"),
        "buy_score": _day_mean(g[g["direction"] == "buy"], "score"),
        "sell_score": _day_mean(g[g["direction"] == "sell"], "score"),
        "edge_pct": _day_mean(g, "edge"),
        "verdict": _verdict(days, len(done)),
    }


def timing_payload(
    frame: pd.DataFrame, *, allowed_index: pd.Index | None = None, ticker: str | None = None
) -> dict[str, Any]:
    """Ranking of everyone with enough trades or, with ``ticker``, everyone who traded it.

    ``allowed_index`` applies the page's period filter. With ``ticker`` the score
    still covers all of a person's stocks; ``ticker_score`` is that stock alone.
    """
    data = scored(frame)
    if allowed_index is not None and not data.empty:
        data = data[data.index.isin(allowed_index)]
    rows: list[dict[str, Any]] = []
    checked = 0
    if not data.empty:
        on_ticker = data[ticker_mask(data, ticker)] if ticker else None
        if on_ticker is not None:
            data = data[data["member"].isin(on_ticker["member"].unique())]
        for member, g in data.groupby("member", observed=True):
            checked += 1
            row = member_row(str(member), g)
            if on_ticker is not None:
                own = on_ticker[on_ticker["member"] == member]
                row["ticker_trades"] = int(own["score"].notna().sum())
                row["ticker_score"] = _day_mean(own, "score")
            elif row["verdict"] == TOO_FEW:
                continue
            rows.append(row)
    rows.sort(key=lambda r: (r["verdict"] == TOO_FEW, -(r["score"] or 0), r["member"]))
    return {
        "window_days": WINDOW_DAYS,
        "horizon_days": HORIZON_DAYS,
        "min_trades": MIN_TRADES,
        "min_days": MIN_DAYS,
        "members_checked": checked,
        "rows": rows,
        "note": NOTE,
    }
