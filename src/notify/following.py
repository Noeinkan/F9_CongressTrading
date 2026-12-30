"""Alerts limited to the people worth following.

With ``follow_only`` on, the nightly message carries every new trade of a short
list of people and nothing about anyone else, who stay in the weekly digest.
Three ways onto the list, and one is enough:

* **By name**: ``DEFAULT_NAMES`` or ``CONGRESS_NOTIFY_FOLLOW``.
* **By result**: the best average move against the S&P 500 in the 90 days after
  their trades.
* **By timing**: a timing score clearly better than chance.

The last two come from the dashboard's own ``timing_payload``, so the message
and the Patterns page cannot disagree. They are worked out once a month: the
ranking needs the whole history, and a list that changed every night would be
hard to read. Neither predicted later results when tested (docs/diary.md): the
list says who is interesting to watch, not what to buy.
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd

from . import state as notify_state
from .events import KIND_FOLLOWED, Event, display_name, followed_event, is_bond_or_fund, prepare_frame
from .format import group_by_filing, joined, plural, render_filing, today_label
from .links import DashboardLinks, anchor
from .settings import NotifySettings
from .telegram import escape

logger = logging.getLogger(__name__)

STATE_KEY = "followed_ranking"

#: Nancy Pelosi, then the best 2025 portfolios as estimated by Unusual Whales.
#: Some rarely file a trade: they cost nothing until they do. A surname alone is
#: used where the first name varies between sources. Dwight Evans, tenth there,
#: was taken off on 28 Dec 2026: his own trades trail the S&P 500 by 19%.
DEFAULT_NAMES: tuple[str, ...] = (
    "Nancy Pelosi",
    "Warren Davidson",
    "Norcross",
    "Terri Sewell",
    "Steil",
    "Padilla",
    "LaLota",
    "Rick Scott",
    "Michael Guest",
    "McClintock",
)

#: Someone who has filed nothing for a year has probably left Congress and
#: would only take a place from a person who still trades.
_ACTIVE_DAYS = 365
_LINES_PER_FILING = 8


def _words(text: object) -> set[str]:
    return set(re.findall(r"[^\W\d_]+", str(text or "").lower()))


def matches_name(member: str, name: str) -> bool:
    """Every word of ``name`` appears in the stored name.

    One person is stored under several spellings ("Hon. Michael Patrick
    Guest"), so an exact comparison would silently miss filings.
    """
    wanted = _words(name)
    return bool(wanted) and wanted <= _words(member)


# --------------------------------------------------------------------------- #
# The monthly ranking
# --------------------------------------------------------------------------- #
def rank_members(
    frame: pd.DataFrame, *, top_n: int, today: object = None
) -> dict[str, list[str]]:
    """``{stored name: reasons}`` for the people the numbers put on the list."""
    from ..api._timing_skill import BETTER, timing_payload

    payload = timing_payload(frame)
    now = pd.Timestamp(today) if today is not None else pd.Timestamp.now()
    filed = pd.to_datetime(frame["filing_date"], errors="coerce")
    active = set(frame.loc[filed >= now - pd.Timedelta(days=_ACTIVE_DAYS), "member"].astype(str))
    rows = [r for r in payload["rows"] if r["member"] in active]

    out: dict[str, list[str]] = {}
    ahead = [r for r in rows if (r["edge_pct"] or 0) > 0]
    ahead.sort(key=lambda r: -r["edge_pct"])
    for place, row in enumerate(ahead[: max(0, top_n)], start=1):
        out.setdefault(row["member"], []).append(
            f"#{place} by result: {row['edge_pct']:+.1f}% vs S&P 500 after {payload['horizon_days']} days"
        )
    for row in rows:
        if row["verdict"] == BETTER:
            out.setdefault(row["member"], []).append(f"good timing: {row['score']:.0f}/100")
    return out


def _load_ranking(conn: sqlite3.Connection) -> tuple[str, dict[str, list[str]]]:
    try:
        saved = json.loads(notify_state.get_state(conn, STATE_KEY, "") or "{}")
        return str(saved.get("month") or ""), dict(saved.get("members") or {})
    except (ValueError, TypeError, AttributeError):
        return "", {}


def current_ranking(
    conn: sqlite3.Connection,
    *,
    top_n: int,
    frame_loader: Callable[[], pd.DataFrame | None],
    save: bool = True,
    today: object = None,
) -> dict[str, list[str]]:
    """This month's ranking, worked out on the first run that needs it.

    An empty result (no prices, no history) is never saved: the previous list
    stays in use and the next run tries again.
    """
    now = pd.Timestamp(today) if today is not None else pd.Timestamp.now()
    month = f"{now:%Y-%m}"
    saved_month, saved = _load_ranking(conn)
    if saved_month == month and saved:
        return saved
    frame = frame_loader()
    ranking: dict[str, list[str]] = {}
    if frame is not None and not frame.empty:
        try:
            ranking = rank_members(frame, top_n=top_n, today=now)
        except Exception as exc:  # noqa: BLE001 - people followed by name still go out
            logger.warning("Ranking of members unavailable (%s); using the last one", exc)
    if not ranking:
        return saved
    if save:
        notify_state.set_state(
            conn, STATE_KEY, json.dumps({"month": month, "members": ranking})
        )
    return ranking


def follow_reasons(
    members: list[str], *, names: tuple[str, ...], ranking: dict[str, list[str]]
) -> dict[str, str]:
    """Why each of ``members`` is followed; people who are not are left out."""
    out: dict[str, str] = {}
    for member in members:
        reasons = ["on your list"] if any(matches_name(member, n) for n in names) else []
        reasons += ranking.get(member, [])
        if reasons:
            out[member] = " · ".join(reasons)
    return out


# --------------------------------------------------------------------------- #
# The nightly message
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class FollowedTrades:
    events: list[Event] = field(default_factory=list)
    #: filing key -> trade dates too old to list one by one
    older: dict[str, list[pd.Timestamp]] = field(default_factory=dict)
    #: filing key -> any event of that filing, for its heading
    heads: dict[str, Event] = field(default_factory=dict)
    reasons: dict[str, str] = field(default_factory=dict)


def collect_followed(
    rows: pd.DataFrame,
    *,
    reasons: dict[str, str],
    late_filing_days: int,
    max_trade_age_days: int,
    tagger: Callable[[pd.Series], list[str]] | None = None,
    today: object = None,
) -> FollowedTrades:
    """Every trade by a followed person, whatever the amount, except bonds and funds.

    Trades older than ``max_trade_age_days`` are counted, not listed: one late
    filing can declare seven years of them (diary, 28 Dec 2026).
    """
    prepared = prepare_frame(rows)
    found = FollowedTrades(reasons=reasons)
    if prepared.empty:
        return found
    now = pd.Timestamp(today) if today is not None else pd.Timestamp.now()
    cutoff = now.normalize() - pd.Timedelta(days=max_trade_age_days)
    for _, row in prepared[prepared["member"].isin(list(reasons))].iterrows():
        if is_bond_or_fund(row):
            continue
        event = followed_event(row, late_after_days=late_filing_days, tagger=tagger)
        found.heads.setdefault(event.group_key, event)
        if max_trade_age_days > 0 and event.traded_on is not None and event.traded_on < cutoff:
            found.older.setdefault(event.group_key, []).append(event.traded_on)
        else:
            found.events.append(event)
    return found


def _older_line(dates: list[pd.Timestamp]) -> str:
    first, last = f"{min(dates):%b %Y}", f"{max(dates):%b %Y}"
    span = first if first == last else f"{first}–{last}"
    return escape(f"  + {plural(len(dates), 'older trade')} not listed ({span})")


def render_followed_message(
    found: FollowedTrades,
    *,
    when: object = None,
    max_filings: int = 12,
    links: DashboardLinks | None = None,
) -> str:
    """One message for the run. Empty string when nobody followed has filed."""
    if not found.heads:
        return ""
    links = links or DashboardLinks()
    total = len(found.events) + sum(len(d) for d in found.older.values())
    people = len({e.member for e in found.heads.values()})
    summary = escape(
        f"{plural(total, 'new trade')} by {plural(people, 'person', 'people')} you follow"
    )
    out = [
        f"🏛 <b>Congress trades — {escape(today_label(when))}</b>",
        joined([summary, anchor(links.home(), "dashboard") if links.home() else ""]),
    ]
    groups = {g[0].group_key: g for g in group_by_filing(found.events)}
    # Filings with something recent first, then those that only declare old trades.
    keys = [*groups, *(k for k in found.heads if k not in groups)]
    for key in keys[:max_filings]:
        head = found.heads[key]
        out.append("")
        heading, *trades = render_filing(
            groups.get(key, []), links, head=head, max_lines=_LINES_PER_FILING
        )
        out += [heading, escape(f"  ⭐ {found.reasons.get(head.member, '')}"), *trades]
        if key in found.older:
            out.append(_older_line(found.older[key]))
    hidden = len(keys) - max_filings
    if hidden > 0:
        out += ["", joined([
            escape(f"{plural(hidden, 'more filing')} not listed."),
            anchor(links.raw(), "Full list") if links.raw() else "",
        ])]
    return "\n".join(out)


def followed_message(
    conn: sqlite3.Connection,
    rows: pd.DataFrame,
    *,
    settings: NotifySettings,
    frame_loader: Callable[[], pd.DataFrame | None],
    tagger: Callable[[pd.Series], list[str]] | None = None,
    save: bool = True,
) -> tuple[list[Event], str]:
    """The followed people's events in ``rows`` and the message to send."""
    if rows.empty:
        return [], ""
    ranking = current_ranking(
        conn, top_n=settings.follow_top_n, frame_loader=frame_loader, save=save
    )
    reasons = follow_reasons(
        sorted(rows["member"].astype(str).unique()),
        names=settings.follow_names or DEFAULT_NAMES,
        ranking=ranking,
    )
    found = collect_followed(
        rows,
        reasons=reasons,
        late_filing_days=settings.late_filing_days,
        max_trade_age_days=settings.follow_max_trade_age_days,
        tagger=tagger,
    )
    text = render_followed_message(
        found,
        max_filings=settings.max_events_per_message,
        links=DashboardLinks(settings.dashboard_url),
    )
    return found.events, text


def following_note(conn: sqlite3.Connection, settings: NotifySettings) -> str:
    """One digest line naming who is followed, so the list is never a mystery."""
    _, ranking = _load_ranking(conn)
    names = settings.follow_names or DEFAULT_NAMES
    ranked = [m for m in ranking if not any(matches_name(m, n) for n in names)]
    people = [*names, *(display_name(m) for m in ranked)]
    return (
        f"⭐ Nightly alerts only cover: {', '.join(people)}. "
        "Past results did not predict later ones in our tests."
    )


__all__ = [
    "KIND_FOLLOWED",
    "collect_followed",
    "current_ranking",
    "follow_reasons",
    "followed_message",
    "following_note",
    "matches_name",
    "rank_members",
    "render_followed_message",
]
