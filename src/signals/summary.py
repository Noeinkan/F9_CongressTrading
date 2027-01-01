"""The "In short" section of the weekly digest, from the facts in :mod:`.brief`.

Python chooses the facts and writes each as one numbered line. Gemini may retell
them (:mod:`.writer`); when it does not answer, or says something the facts do not,
the fixed text here goes out instead. The digest never waits on it or fails for it.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from ..notify.events import display_name
from ..notify.format import plural
from ..notify.links import DashboardLinks, anchor
from ..notify.telegram import escape
from . import writer

HEADING = "🧭 <b>In short</b>"
#: What the fixed text shows: a phone screen, not the whole list.
PLAIN_PEOPLE, PLAIN_SHARES, PLAIN_TOGETHER = 4, 3, 2
#: What the writer may choose from.
FACT_SHARES, FACT_SECTORS = 6, 3


@dataclass(frozen=True)
class Summary:
    html: str = ""
    by_ai: bool = False
    #: Why the fixed text was used; empty when Gemini wrote it.
    reason: str = ""


def _day(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d %b}".lstrip("0")


def _moved(pct: float) -> str:
    """In words, so that a sign cannot be lost on the way."""
    return "did not move" if pct == 0 else f"{'rose' if pct > 0 else 'fell'} {abs(pct):.1f}%"


def _price_text(share: dict[str, Any]) -> str:
    parts = []
    if share["before_public_pct"] is not None:
        parts.append(f"price {_moved(share['before_public_pct'])} between the first trade ({_day(share['first_traded'])}) "
                     f"and its disclosure ({_day(share['first_filed'])})")
    if share["since_public_pct"] is not None:
        since = f"price {_moved(share['since_public_pct'])} since the disclosure"
        spy = share["spy_since_public_pct"]
        parts.append(since + (f", while the S&P 500 {_moved(spy)}" if spy is not None else ""))
    return "; ".join(parts)


def _sides(share: dict[str, Any]) -> str:
    bought, sold = len(share["buyers"]), len(share["sellers"])
    return " and ".join(
        text for count, text in ((bought, f"{plural(bought, 'person', 'people')} bought"), (sold, f"{plural(sold, 'person', 'people')} sold"))
        if count
    )


def _person_text(person: dict[str, Any], *, unusual_first: bool = False) -> str:
    counts = " and ".join(
        plural(person[key], noun) for key, noun in (("buys", "purchase"), ("sells", "sale")) if person[key]
    )
    filed = f"filed {counts} worth {person['amount']}"
    unusual = "; ".join(f["text"] for f in person["unusual"])
    also = "; ".join(f["text"] for f in person["also"])
    parts = [f"unusual for them: {unusual}" if unusual else "", f"also: {also}" if also else ""]
    if not person["enough_history"]:
        parts.append("too few earlier trades to say what is unusual")
    return ". ".join([filed, *(p for p in parts if p)]) if not unusual_first else (unusual or also or filed)


def facts(brief: dict[str, Any]) -> dict[str, str]:
    """``{"P1": "Rep. ... filed ..."}``: everything the writer may say, and nothing else."""
    if not brief["used"]:
        return {}
    n = brief["totals"]
    out = {
        # "share trades": the digest's own count above also has bonds and funds.
        "W1": f"{plural(n['people'], 'member')} of Congress disclosed {plural(n['trades'], 'share trade')} "
              f"in the last {brief['window_days']} days; something was unusual for {n['people_unusual']} of them"
    }
    most = max(brief["people"], key=lambda p: p["trades"])
    if n["people"] > 1 and most["trades"] > n["trades"] / 2:
        # Without this line the week looks busy when one person was.
        out["W2"] = f"{display_name(most['member'])} filed {most['trades']:,} of these {n['trades']:,} trades"
    for i, p in enumerate(brief["people"], 1):
        out[f"P{i}"] = f"{p['label']} {_person_text(p)}"
    for i, c in enumerate(brief["together"], 1):
        out[f"T{i}"] = f"{c['ticker']}: {c['text']}"
    for i, s in enumerate(brief["shares"][:FACT_SHARES], 1):
        name = f"{s['ticker']} ({s['issuer']})" if s["issuer"] else s["ticker"]
        price = _price_text(s)
        out[f"S{i}"] = f"{name}: {_sides(s)}, {s['amount']}" + (f"; {price}" if price else "")
    for i, s in enumerate(brief["sectors"][:FACT_SECTORS], 1):
        out[f"C{i}"] = (f"{s['sector']}: {plural(s['people'], 'person', 'people')}, "
                        f"{plural(s['buys'], 'purchase')} and {plural(s['sells'], 'sale')}")
    return out


def linked(text: str, brief: dict[str, Any], links: DashboardLinks) -> str:
    """Escaped text in which people and tickers of the brief link to the dashboard."""
    targets = {display_name(p["member"]): links.member(p["member"]) for p in brief["people"]}
    targets |= {t["ticker"]: links.ticker(t["ticker"]) for t in [*brief["shares"], *brief["together"]]}
    targets = {escape(name): url for name, url in targets.items() if name and url}
    safe = escape(text)
    if not targets:
        return safe
    names = "|".join(re.escape(n) for n in sorted(targets, key=len, reverse=True))
    seen: set[str] = set()

    def link(match: re.Match[str]) -> str:
        name = match.group(0)
        if name in seen:
            return name
        seen.add(name)
        return anchor(targets[name].replace("&amp;", "&"), name.replace("&amp;", "&"))

    return re.sub(rf"(?<![\w&$.])(?:{names})(?![\w;])", link, safe)


def plain_lines(brief: dict[str, Any]) -> list[str]:
    """The fixed text: the same facts, in the same order, as short lines."""
    lines = [line for key, line in facts(brief).items() if key == "W2"]
    people = [p for p in brief["people"] if p["unusual"]][:PLAIN_PEOPLE]
    for p in people or [p for p in brief["people"] if p["also"]][:2]:
        lines.append(f"{display_name(p['member'])}: {_person_text(p, unusual_first=True)}")
    lines += [f"{c['ticker']}: {c['text']}" for c in brief["together"][:PLAIN_TOGETHER]]
    lines += [f"{s['ticker']}: {_sides(s)}; {_price_text(s)}" for s in brief["shares"] if _price_text(s)][:PLAIN_SHARES]
    return lines or ["Nothing unusual in this week's filings."]


def build_summary(
    brief: dict[str, Any],
    links: DashboardLinks | None = None,
    *,
    use_ai: bool = True,
    ask: Callable[[str], str] | None = None,
) -> Summary:
    """The section as Telegram HTML; empty when the week has nothing to report."""
    links = links or DashboardLinks()
    lines = facts(brief)
    if not lines:
        return Summary(reason="no trade to report")
    reason = "AI writer switched off"
    if use_ai:
        sentences, reason = writer.write(lines, ask=ask)
        if sentences:
            body = linked("\n".join(sentences), brief, links)
            return Summary(f"{HEADING}\n{body}\n<i>Written by AI from this week's filings. Not advice.</i>", True)
    body = linked("\n".join(f"• {line}" for line in plain_lines(brief)), brief, links)
    return Summary(f"{HEADING}\n{body}", False, reason)
