"""Facts about one week of disclosed trades. Pure functions, no database, no network.

Nothing here invents a second rule about a trade. "Unusual for this person" is
:mod:`src.api._behaviour_baseline` (the Patterns page), "a share" is
``is_share_or_fund`` plus ``is_listed_security`` (the Members page and the
alerts), and the price clock starts at the first close *after* the filing date
(:mod:`src.api._after_disclosure`), when an outsider could first act.

Doubtful rows are left out and counted, never repaired by guessing: whoever
writes the summary would retell them as true.
"""
from __future__ import annotations

import bisect
import re
from collections import Counter
from datetime import date
from itertools import pairwise
from typing import Any

import pandas as pd

from ..api._after_disclosure import BENCHMARK
from ..api._behaviour_backtest import Bars
from ..api._behaviour_baseline import BehaviourThresholds
from ..api._format import sum_amount_high, sum_amount_low
from ..api._patterns_analytics import classify_option_side, is_share_or_fund
from ..notify.events import (
    days_past_deadline,
    is_bond_or_fund,
    is_listed_security,
    member_label,
)
from ..notify.format import plural
from ..notify.money import compact_usd, disclosed_range

#: A ticker matched by similarity below this is as likely a neighbour's as its own.
MIN_CONFIDENCE = 0.9
#: The last close must be this recent, or the share has stopped trading.
MAX_PRICE_AGE_DAYS = 7
#: First close after a filing: a long weekend is four days, more is a gap in our prices.
MAX_CLOSED_DAYS = 5
#: One day's move beyond this is nearly always a split our stored prices missed.
MAX_DAY_MOVE = 0.4
NAMES_SHOWN = 4

LEFT_DATES = "a date is missing, or the trade is dated after its own filing"
LEFT_DIRECTION = "neither a purchase nor a sale"
LEFT_TICKER = "the security was not recognised with certainty"
LEFT_AMOUNT = "the amount could not be read"
NOT_SHARES = "bonds, funds and other things that are not shares"


def _left_out(row: dict[str, Any]) -> str:
    """Why a row is not used; empty when it is."""
    if is_bond_or_fund(row):  # type: ignore[arg-type]
        return NOT_SHARES
    traded, filed = row.get("transaction_date"), row.get("filing_date")
    if pd.isna(traded) or pd.isna(filed) or pd.Timestamp(traded).normalize() > pd.Timestamp(filed).normalize():
        return LEFT_DATES
    if row.get("direction") not in ("buy", "sell"):
        return LEFT_DIRECTION
    if row.get("review_status") == "manual_review" or float(row.get("confidence_score") or 0) < MIN_CONFIDENCE:
        return LEFT_TICKER
    if not sum(float(v) for v in (row.get("amount_low"), row.get("amount_high")) if pd.notna(v)) > 0:
        return LEFT_AMOUNT
    if row["option_side"] == "Stock" and not (is_share_or_fund(row) and is_listed_security(row)):  # type: ignore[arg-type]
        return NOT_SHARES
    return ""


def split_rows(week: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """The rows that can be told as facts, and how many were left out for each reason.

    ``week`` needs a ``direction`` column: ``buy``, ``sell`` or empty.
    """
    if week.empty:
        return week.assign(option_side=""), {}
    rows = week.copy()
    rows["option_side"] = rows.apply(classify_option_side, axis=1)
    why = pd.Series([_left_out(r) for r in rows.to_dict("records")], index=rows.index)
    return rows[why == ""], dict(Counter(why[why != ""]).most_common())


def _names(values: list[str]) -> str:
    shown = ", ".join(values[:NAMES_SHOWN])
    return shown + (f" and {len(values) - NAMES_SHOWN} more" if len(values) > NAMES_SHOWN else "")


def _range(rows: pd.DataFrame) -> str:
    return disclosed_range(sum_amount_low(rows), sum_amount_high(rows))


def _unique(values: pd.Series) -> list[str]:
    return list(dict.fromkeys(str(v) for v in values if str(v)))


def unusual_facts(rows: pd.DataFrame, t: BehaviourThresholds) -> list[dict[str, str]]:
    """What breaks one person's own habits. ``rows`` carry the columns of ``score_trades``."""
    facts: list[dict[str, str]] = []
    large = rows[rows["size_flag"]].sort_values("size_ratio", ascending=False, kind="stable")
    for _, row in large.drop_duplicates(["ticker", "direction"]).head(2).iterrows():
        verb = "bought" if row["direction"] == "buy" else "sold"
        option = "" if row["option_side"] == "Stock" else f" {row['option_side'].lower()} options"
        if row["option_side"] == "Option":
            option = " options"
        facts.append({
            "kind": "size",
            "text": f"{verb} {disclosed_range(row['amount_low'], row['amount_high'])} of {row['ticker'] or 'a share'}{option}, "
                    f"about {row['size_ratio']:.0f} times their typical trade ({compact_usd(row['baseline_typical_size'])})",
        })
    turned = rows[rows["direction_flag"]]
    for direction, part in turned.groupby("direction", sort=True):
        habit = part["baseline_buy_share"].iloc[0]
        usual = f"{habit:.0%} of their trades in the year before were purchases" if direction == "sell" else (
            f"{1 - habit:.0%} of their trades in the year before were sales")
        noun = plural(len(part), "sale" if direction == "sell" else "purchase")
        facts.append({"kind": "direction", "text": f"{noun} ({_names(_unique(part['ticker']))}), while {usual}"})
    busy = rows[rows["burst_flag"]]
    if not busy.empty:
        top = busy.loc[busy["recent_trades"].idxmax()]
        facts.append({
            "kind": "pace",
            "text": f"{int(top['recent_trades'])} trades in {t.burst_days} days, against about "
                    f"{max(float(top['recent_expected']), 1):.0f} normally",
        })
    new = rows[
        rows["has_history"] & rows["direction"].eq("buy") & rows["option_side"].eq("Stock") & rows["prior_ticker_trades"].eq(0)
    ]
    if not new.empty:
        facts.append({"kind": "first_time", "text": f"first trade on our record in {_names(_unique(new['ticker']))}"})
    return facts


def is_old(rows: pd.DataFrame, max_trade_age_days: int) -> pd.Series:
    """Trades already this old when filed: news about the person, not about the share.

    One filing of December 2026 listed 2,879 trades, some seven years old. It filled
    the list of shares, with "moves since" counted from 2019.
    """
    age = pd.to_datetime(rows["filing_date"]).dt.normalize() - pd.to_datetime(rows["transaction_date"]).dt.normalize()
    return age > pd.Timedelta(days=max_trade_age_days)


def other_facts(rows: pd.DataFrame, late_after_days: int, max_trade_age_days: int) -> list[dict[str, str]]:
    """Options, late filings and old trades: worth saying whatever the person's habits."""
    facts: list[dict[str, str]] = []
    options = rows[rows["option_side"] != "Stock"]
    if not options.empty:
        facts.append({
            "kind": "options",
            "text": f"{plural(len(options), 'option trade')} ({_names(_unique(options['ticker'])) or 'share not named'})",
        })
    late = [d for d in (days_past_deadline(r, late_after_days) for r in rows.to_dict("records")) if d]  # type: ignore[arg-type]
    if late:
        facts.append({
            "kind": "late",
            "text": f"{len(late):,} of {plural(len(rows), 'trade')} filed after the {late_after_days}-day limit, "
                    f"the latest by {plural(max(late), 'day')}",
        })
    old = int(is_old(rows, max_trade_age_days).sum())
    if old:
        facts.append({
            "kind": "old",
            "text": f"{plural(old, 'trade')} already over {max_trade_age_days} days old when filed, "
                    "so not counted under shares and sectors",
        })
    return facts


def people(
    rows: pd.DataFrame, t: BehaviourThresholds, *, late_after_days: int, max_trade_age_days: int
) -> list[dict[str, Any]]:
    """One entry per person: those with something unusual first, then by disclosed floor."""
    out = []
    for member, own in rows.groupby("member", observed=True):
        unusual = unusual_facts(own[~is_old(own, max_trade_age_days)], t)
        out.append({
            "member": str(member),
            "label": member_label(own.iloc[0]),
            "trades": len(own),
            "buys": int(own["direction"].eq("buy").sum()),
            "sells": int(own["direction"].eq("sell").sum()),
            "amount": _range(own),
            "floor_usd": float(sum_amount_low(own)),
            "filed": sorted({d.date().isoformat() for d in own["filing_date"]}),
            "sectors": [s for s, _ in Counter(_known(own["sector"])).most_common(3)],
            "unusual": unusual,
            "also": other_facts(own, late_after_days, max_trade_age_days),
            # Without it, "nothing unusual" and "cannot tell" would look the same.
            "enough_history": bool(own["has_history"].any()),
            "read_from_scan": int(own["read_from"].eq("scan").sum()),
        })
    return sorted(out, key=lambda p: (not p["unusual"], -p["floor_usd"], p["member"]))


def company_name(raw: str) -> str:
    """"NVIDIA Corporation - Common Stock (NVDA) [ST]" as a person would write it."""
    name = re.sub(r"\s*\[[A-Z]{2}\]\s*$", "", raw.strip())
    name = re.sub(r"\s*\([A-Z][A-Z.\-]{0,6}\)\s*$", "", name)
    name = re.sub(r"\s+-?\s*(?:Class [A-Z] )?(?:Common (?:Stock|Shares?)|Ordinary Shares?|CMN)\b.*$", "", name, flags=re.IGNORECASE)
    return name.strip(" -,")


def _known(sectors: pd.Series) -> list[str]:
    return [s for s in sectors.astype(str).str.strip() if s and s.lower() not in {"unknown", "n/a", "none"}]


def sectors(rows: pd.DataFrame) -> list[dict[str, Any]]:
    """Counted in people first: one member's fund can list a thousand trades in a day."""
    known = rows[rows["sector"].isin(_known(rows["sector"]))]
    out = []
    for sector, part in known.groupby("sector", observed=True):
        buys, sells = part[part["direction"].eq("buy")], part[part["direction"].eq("sell")]
        out.append({
            "sector": str(sector),
            "people": int(part["member"].nunique()),
            "buyers": int(buys["member"].nunique()),
            "sellers": int(sells["member"].nunique()),
            "buys": len(buys),
            "sells": len(sells),
            "bought": _range(buys),
            "sold": _range(sells),
        })
    return sorted(out, key=lambda s: (-s["people"], -(s["buys"] + s["sells"]), s["sector"]))


def price_moves(bars: Bars, ticker: str, traded: date, filed: date, as_of: date) -> dict[str, Any]:
    """How far the price went before the public knew, and since. Percent; None when unknown."""
    out: dict[str, Any] = {"before_public_pct": None, "since_public_pct": None, "spy_since_public_pct": None, "last_close": None}
    days, closes = bars.get(ticker, ([], []))
    if not days or (as_of - days[-1]).days > MAX_PRICE_AGE_DAYS:
        return out
    bought = bisect.bisect_left(days, traded)
    public = bisect.bisect_right(days, filed)  # first close after the filing
    used = closes[bought:]
    if any(abs(b / a - 1) > MAX_DAY_MOVE for a, b in pairwise(used)):
        return out
    out["last_close"] = days[-1].isoformat()
    if bought < public and (days[bought] - traded).days <= MAX_CLOSED_DAYS:
        out["before_public_pct"] = round(100 * (closes[public - 1] / closes[bought] - 1), 1)
    if public >= len(days) - 1 or (days[public] - filed).days > MAX_CLOSED_DAYS:
        return out  # public for less than two closes: nothing has moved yet
    out["since_public_pct"] = round(100 * (closes[-1] / closes[public] - 1), 1)
    market = dict(zip(*bars.get(BENCHMARK, ([], [])), strict=True))
    if days[public] in market and days[-1] in market:
        out["spy_since_public_pct"] = round(100 * (market[days[-1]] / market[days[public]] - 1), 1)
    return out


def shares(rows: pd.DataFrame, bars: Bars, as_of: date) -> list[dict[str, Any]]:
    """One entry per share, options left aside: most people first, then by disclosed floor."""
    stock = rows[rows["option_side"].eq("Stock")]
    out = []
    for ticker, part in stock.groupby("ticker", observed=True):
        buys, sells = part[part["direction"].eq("buy")], part[part["direction"].eq("sell")]
        traded, filed = part["transaction_date"].min().date(), part["filing_date"].min().date()
        out.append({
            "ticker": str(ticker),
            "issuer": company_name(next(iter(_unique(part["issuer_name"])), "")),
            "sector": next(iter(_known(part["sector"])), ""),
            "people": int(part["member"].nunique()),
            "buyers": [member_label(r) for _, r in buys.drop_duplicates("member").iterrows()],
            "sellers": [member_label(r) for _, r in sells.drop_duplicates("member").iterrows()],
            "trades": len(part),
            "amount": _range(part),
            "floor_usd": float(sum_amount_low(part)),
            "first_traded": traded.isoformat(),
            "first_filed": filed.isoformat(),
            **price_moves(bars, str(ticker), traded, filed, as_of),
        })
    return sorted(out, key=lambda s: (-s["people"], -s["floor_usd"], s["ticker"]))
