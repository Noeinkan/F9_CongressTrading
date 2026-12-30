"""How one politician's shares did after the public could see the trade.

The rules are those of the study in SearchForAlpha's
``scripts/lab/member_after_disclosure.py``, fixed there before any result was
seen. Do not tune them here: a rule changed after looking at results makes the
"could be luck" label meaningless.

* One share counts once per filing and direction, however many lines list it.
* The clock starts at the first close *after* the filing date, not at the trade.
* The result is the share's return minus SPY's between the same two closes.
  Purchases pay ``ROUND_TRIP_PCT``. Avoiding a share costs nothing, and its sign
  is turned round: positive means the sold share then did worse than SPY.
* Shares disclosed on one day are averaged first: they are one bet on the market
  of those weeks, not fifty.

:mod:`._timing_skill` answers another question: it starts at the *trade* date,
which nobody outside could act on, so the two results differ on purpose.
"""
from __future__ import annotations

import bisect
import json
import math
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from threading import Lock
from typing import Any

import numpy as np
import pandas as pd

from ..config import DB_DIR
from ._behaviour_backtest import _GLITCH_DOWN, _GLITCH_UP, Bars, load_closes_bulk
from ._behaviour_baseline import prepare_trades
from ._patterns_analytics import is_share_or_fund
from .serialize import iso_date

LENGTHS = (7, 30, 60, 90)
ROUND_TRIP_PCT = 0.40
BENCHMARK = "SPY"
#: Below this many filing dates no average is shown.
MIN_FILINGS = 6
#: The study's bar: t of 3 or more, and a positive average in both halves.
CLEAR_T = 3.0

#: Prices that begin weeks after a filing (the stored ones start in February 2023)
#: must not count as the first close after it. A long weekend is four days.
_MAX_CLOSED_DAYS = 5
#: Tickers read at once, so that everybody's prices never sit in memory together.
_PRICE_CHUNK = 400
#: Written every night by ``src/after_disclosure_export.py``.
EVERYONE_PATH = DB_DIR / "after_disclosure_everyone.json"

CLEAR, LUCK, TOO_FEW = "clear", "could_be_luck", "too_few"


def disclosed_shares(frame: pd.DataFrame, member: str | None = None) -> pd.DataFrame:
    """One row per filing, listed share and direction; everybody's without ``member``."""
    own = frame[frame["member"].astype(str) == member] if member is not None and not frame.empty else frame
    trades = prepare_trades(own)
    if trades.empty:
        return pd.DataFrame()
    trades = trades[
        (trades["ticker"] != "")
        & trades["asset_type"].eq("equity")
        & trades["review_status"].ne("manual_review")
        # A trade dated after its own filing is a typing error in one of the two.
        & (trades["known_date"] == pd.to_datetime(trades["filing_date"]).dt.normalize())
    ]
    # Options coded "[OP]" and some bonds are stored as equity under the company's ticker.
    shares = [is_share_or_fund(r) for r in trades.to_dict("records")]  # type: ignore[arg-type]
    return trades[shares].drop_duplicates(["member", "doc_id", "known_date", "ticker", "direction"])


def _moves(sessions: list[date], closes: dict[str, dict[date, float]], ticker: str, filed: date) -> list[float]:
    """Return minus SPY's in percent for each length; NaN when not over or without a price."""
    out = [math.nan] * len(LENGTHS)
    own, market = closes.get(ticker, {}), closes[BENCHMARK]
    entry = bisect.bisect_right(sessions, filed)
    if entry >= len(sessions) or sessions[entry] not in own:
        return out
    start = sessions[entry]
    if (start - filed).days > _MAX_CLOSED_DAYS:
        return out
    for k, days in enumerate(LENGTHS):
        exit_ = bisect.bisect_left(sessions, start + timedelta(days=days))
        if exit_ >= len(sessions) or sessions[exit_] not in own:
            continue
        end = sessions[exit_]
        move = own[end] / own[start] - 1
        if _GLITCH_DOWN < move < _GLITCH_UP:
            out[k] = 100 * (move - (market[end] / market[start] - 1))
    return out


def lag_for(days: int) -> int:
    """Windows longer than the month between filings overlap."""
    return max(1, round(days / 30))


def newey_west_t(values: pd.Series, lag: int) -> float:
    """t of a mean, allowing for windows that overlap."""
    x = np.asarray(values, float)
    n = len(x)
    e = x - x.mean()
    var = e @ e / n + 2 * sum((1 - k / (lag + 1)) * (e[k:] @ e[:-k]) / n for k in range(1, lag + 1))
    return float(x.mean() / math.sqrt(max(var, 1e-12) / (n - 1)))


def _result(part: pd.DataFrame, days: int, *, buy: bool) -> dict[str, Any]:
    done = part.dropna(subset=[days])
    signed = done[days] if buy else -done[days]
    # Sorted by filing date, so the two halves are the earlier and the later one.
    each = signed.groupby(done["known_date"]).mean() - (ROUND_TRIP_PCT if buy else 0.0)
    out: dict[str, Any] = {
        "edge_pct": None,
        "ahead_pct": None,
        "filing_days": len(each),
        "shares": len(done),
        "verdict": TOO_FEW,
    }
    if len(each) < MIN_FILINGS:
        return out
    half = len(each) // 2
    clear = (
        newey_west_t(each, lag_for(days)) >= CLEAR_T
        and each.iloc[:half].mean() > 0
        and each.iloc[half:].mean() > 0
    )
    return out | {
        "edge_pct": round(float(each.mean()), 2),
        "ahead_pct": round(100 * float((signed > 0).mean())),
        "verdict": CLEAR if clear else LUCK,
    }


def with_moves(
    shares: pd.DataFrame, closes_loader: Callable[[list[str]], Bars] | None = None
) -> tuple[pd.DataFrame, int]:
    """``shares`` with one column per length, and how many tickers have no price at all."""
    if shares.empty:
        return shares, 0
    done, no_price = [], 0
    tickers = list(shares["ticker"].unique())
    for i in range(0, len(tickers), _PRICE_CHUNK):
        chunk = tickers[i : i + _PRICE_CHUNK]
        bars = (closes_loader or load_closes_bulk)([*chunk, BENCHMARK])
        closes = {ticker: dict(zip(*series, strict=True)) for ticker, series in bars.items()}
        closes.setdefault(BENCHMARK, {})
        sessions = sorted(closes[BENCHMARK])
        part = shares[shares["ticker"].isin(chunk)]
        moves = [
            _moves(sessions, closes, ticker, filed.date())
            for ticker, filed in part[["ticker", "known_date"]].itertuples(index=False)
        ]
        done.append(pd.DataFrame(moves, columns=list(LENGTHS), index=part.index))
        no_price += len(set(chunk) - set(closes))
    return shares.join(pd.concat(done)), no_price


def results(shares: pd.DataFrame) -> list[dict[str, Any]]:
    """One row per length for one person's shares, purchases and sales apart."""
    rows = []
    for days in LENGTHS:
        row: dict[str, Any] = {"days": days}
        for side, direction in (("purchases", "buy"), ("sales", "sell")):
            part = shares[shares["direction"] == direction] if not shares.empty else pd.DataFrame(columns=["known_date", days])
            row[side] = _result(part, days, buy=direction == "buy")
        rows.append(row)
    return rows


def everyone(path: Path | None = None) -> dict[str, Any] | None:
    """How many results of all politicians stood out, as counted last night."""
    try:
        return json.loads((path or EVERYONE_PATH).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def after_disclosure_payload(
    frame: pd.DataFrame, member: str, *, closes_loader: Callable[[list[str]], Bars] | None = None
) -> dict[str, Any]:
    """Purchases and sales of one person, 7 to 90 days after disclosure. Whole history."""
    shares, no_price = with_moves(disclosed_shares(frame, member), closes_loader)
    return {
        "member": member,
        "cost_pct": ROUND_TRIP_PCT,
        "min_filing_days": MIN_FILINGS,
        "first_filed": iso_date(shares["known_date"].min()) if len(shares) else None,
        "last_filed": iso_date(shares["known_date"].max()) if len(shares) else None,
        "tickers_without_prices": no_price,
        "rows": results(shares),
    }


_lock = Lock()
_memo: tuple[pd.DataFrame, dict[str, dict[str, Any]]] | None = None


def cached_payload(frame: pd.DataFrame, member: str) -> dict[str, Any]:
    """:func:`after_disclosure_payload`, kept per person until the table is reloaded.

    Reading years of prices takes seconds for the busiest people.
    """
    global _memo
    with _lock:
        if _memo is None or _memo[0] is not frame:
            _memo = (frame, {})
        kept = _memo[1]
    if member not in kept:
        kept[member] = after_disclosure_payload(frame, member)
    return kept[member]
