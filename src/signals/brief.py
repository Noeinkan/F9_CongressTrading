"""The week's facts in one short list: ``python -m src.main signals-brief``.

The week is the weekly digest's own week (rows loaded in the last seven days from
filings that are not old), so the two can stand in one message and agree.

The list is ordered by rules anyone can check, written in ``order``. There is no
score, no direction to take and no forecast.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import date
from typing import Any

import pandas as pd

from ..api._after_disclosure import BENCHMARK
from ..api._behaviour_backtest import Bars, load_closes_bulk
from ..api._behaviour_baseline import BehaviourThresholds, prepare_trades, score_trades
from ..api._behaviour_timing import UNUSUAL, shared_timing_clusters
from ..notify.events import display_name, recent_filings
from ..notify.format import plural
from ..notify.settings import NotifySettings, load_settings
from . import features

VERSION = 1
WINDOW_DAYS = 7
TOP_PEOPLE = 8
TOP_SHARES = 8
TOP_SECTORS = 5
TOP_TOGETHER = 3

ORDER = {
    "people": "something unusual for that person first, then the largest disclosed minimum",
    "shares": "most people trading it, then the largest disclosed minimum",
    "sectors": "most people trading it, then the number of trades",
}
_HABITS = [
    "direction", "size_flag", "size_ratio", "direction_flag", "burst_flag", "has_history", "recent_trades",
    "recent_expected", "baseline_typical_size", "baseline_buy_share", "prior_ticker_trades",
]


def _keys(frame: pd.DataFrame) -> pd.Series:
    return frame["doc_id"].astype(str) + "|" + frame["source_hash"].astype(str)


def _together(clusters: pd.DataFrame, recent: pd.DataFrame, max_trade_age_days: int) -> list[dict[str, Any]]:
    """Several people in one share within two weeks, far more than its usual traffic.

    Completed by this week's filings and about recent trades: a filing years late
    completes groups of years ago too.
    """
    if clusters.empty or recent.empty:
        return []
    seen = set(zip(recent["ticker"], recent["direction"], strict=True))
    first = pd.to_datetime(recent["filing_date"]).min().normalize()
    hits = clusters[
        (clusters["evidence"] == UNUSUAL)
        & (clusters["detected_on"] >= first)
        & (clusters["date_from"] >= first - pd.Timedelta(days=max_trade_age_days))
    ]
    out = []
    for c in hits.to_dict("records"):
        if (c["ticker"], c["direction"]) not in seen:
            continue
        verb, usual = "bought" if c["direction"] == "buy" else "sold", float(c["expected_members"])
        out.append({
            "ticker": str(c["ticker"]),
            "direction": str(c["direction"]),
            "people": int(c["members"]),
            "names": [display_name(n) for n in str(c["member_names"]).split(", ")],
            "text": f"{c['members']} people {verb} it between {c['date_from']:%d %b} and {c['date_to']:%d %b}, "
                    + ("when normally fewer than one does" if usual < 1 else f"when normally about {usual:.0f} would"),
        })
    return out[:TOP_TOGETHER]


def build_brief(
    frame: pd.DataFrame,
    week: pd.DataFrame,
    *,
    closes_loader: Callable[[list[str]], Bars] = load_closes_bulk,
    thresholds: BehaviourThresholds | None = None,
    late_after_days: int = 45,
    max_trade_age_days: int = 90,
    window_days: int = WINDOW_DAYS,
    today: date | None = None,
) -> dict[str, Any]:
    """``frame`` is the whole history (a habit needs it), ``week`` the rows to report."""
    t = thresholds or BehaviourThresholds()
    today = today or date.today()
    brief: dict[str, Any] = {
        "version": VERSION, "as_of": today.isoformat(), "window_days": window_days, "rows": len(week), "used": 0,
        "order": ORDER, "left_out": {}, "totals": {}, "people": [], "shares": [], "sectors": [], "together": [],
    }
    if week.empty or frame.empty:
        return brief
    # A habit needs one person's whole history, never anybody else's.
    scored = score_trades(frame[frame["member"].isin(set(week["member"]))], t)
    ours = frame[_keys(frame).isin(set(_keys(week)))]
    if scored.empty or ours.empty:
        return brief
    rows, brief["left_out"] = features.split_rows(ours.join(scored[_HABITS]).fillna({"direction": ""}))
    brief["used"] = len(rows)
    if rows.empty:
        return brief
    people = features.people(rows, t, late_after_days=late_after_days, max_trade_age_days=max_trade_age_days)
    recent = rows[~features.is_old(rows, max_trade_age_days)]
    stock = recent.loc[recent["option_side"].eq("Stock"), "ticker"]
    # Prices only for the shares that can appear: one filing may list a thousand.
    shown = {s["ticker"] for s in features.shares(recent, {}, today)[:TOP_SHARES]}
    bars = closes_loader([*sorted(shown), BENCHMARK]) if shown else {}
    sectors = features.sectors(recent)
    brief |= {
        "totals": {
            "trades": len(rows), "old_trades": len(rows) - len(recent), "people": len(people), "shares": int(stock.nunique()), "sectors": len(sectors),
            "people_unusual": sum(bool(p["unusual"]) for p in people),
        },
        "people": people[:TOP_PEOPLE],
        "shares": features.shares(recent[recent["ticker"].isin(shown)], bars, today),
        "sectors": sectors[:TOP_SECTORS],
        "together": _together(shared_timing_clusters(prepare_trades(frame), t), recent, max_trade_age_days),
    }
    return brief


def brief_for(week: pd.DataFrame, settings: NotifySettings, *, window_days: int = WINDOW_DAYS) -> dict[str, Any]:
    """The brief of these rows, with the alerts' own limits and the whole history behind it."""
    from ..api.repository import load_transactions

    return build_brief(
        load_transactions()[0],
        week,
        thresholds=BehaviourThresholds.from_env(),
        late_after_days=settings.late_filing_days,
        # The alerts' own limit for a trade too old to be news.
        max_trade_age_days=settings.follow_max_trade_age_days,
        window_days=window_days,
    )


def load_brief(*, window_days: int = WINDOW_DAYS) -> dict[str, Any]:
    """The brief of the last ``window_days`` from the live database. Writes nothing."""
    from ..db import get_connection, init_db
    from ..notify.query import transactions_ingested_since

    settings = load_settings()
    conn = get_connection()
    try:
        init_db(conn)
        week = recent_filings(transactions_ingested_since(conn, window_days), max_age_days=settings.max_filing_age_days)
    finally:
        conn.close()
    return brief_for(week, settings, window_days=window_days)


def _move(share: dict[str, Any]) -> str:
    parts = []
    if share["before_public_pct"] is not None:
        parts.append(f"{share['before_public_pct']:+.1f}% between the first trade and its disclosure")
    if share["since_public_pct"] is not None:
        spy = share["spy_since_public_pct"]
        parts.append(f"{share['since_public_pct']:+.1f}% since" + (f" (S&P 500 {spy:+.1f}%)" if spy is not None else ""))
    return "; price " + ", ".join(parts) if parts else ""


def render_text(brief: dict[str, Any]) -> str:
    """The same facts as plain lines, for reading in a terminal."""
    lines = [f"Congress trades, {brief['window_days']} days to {brief['as_of']}"]
    if not brief["used"]:
        lines.append("No trade to report.")
    else:
        n = brief["totals"]
        lines.append(f"{plural(n['trades'], 'trade')} by {plural(n['people'], 'person', 'people')} in {plural(n['shares'], 'share')}; "
                     f"something unusual for {n['people_unusual']}")
        lines.append("\nWho filed")
        for p in brief["people"]:
            lines.append(f"- {p['label']}: {plural(p['buys'], 'purchase')}, {plural(p['sells'], 'sale')}, {p['amount']}")
            lines += [f"    unusual: {f['text']}" for f in p["unusual"]]
            lines += [f"    also: {f['text']}" for f in p["also"]]
            if not p["enough_history"]:
                lines.append("    too few earlier trades to say what is unusual")
            if p["read_from_scan"]:
                lines.append(f"    {plural(p['read_from_scan'], 'trade')} read from a scanned page")
        if n["people"] > len(brief["people"]):
            lines.append(f"- and {n['people'] - len(brief['people'])} more")
        if brief["shares"]:
            lines.append("\nShares")
        for s in brief["shares"]:
            who = ", ".join(f"{plural(len(s[k]), one, many)}" for k, one, many in
                            (("buyers", "buyer", "buyers"), ("sellers", "seller", "sellers")) if s[k])
            lines.append(f"- {s['ticker']}: {who}, {s['amount']}{_move(s)}")
        if brief["sectors"]:
            lines.append("\nSectors")
            lines += [f"- {s['sector']}: {plural(s['people'], 'person', 'people')}, {plural(s['buys'], 'purchase')}, "
                      f"{plural(s['sells'], 'sale')}" for s in brief["sectors"]]
        if brief["together"]:
            lines.append("\nSeveral people at once")
            lines += [f"- {c['ticker']}: {c['text']}" for c in brief["together"]]
    if brief["left_out"]:
        lines.append("\nLeft out")
        lines += [f"- {count}: {why}" for why, count in brief["left_out"].items()]
    return "\n".join(lines)
