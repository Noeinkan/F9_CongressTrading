"""The people the Telegram alerts follow, with the working behind each figure.

Who is on the list comes from :mod:`src.notify.following`, and every figure from
the decisions :mod:`._timing_skill` already scored, so this card, the alerts and
the timing ranking cannot disagree. Always the whole history: the page's period
filter does not apply, because the alerts do not use one.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from ..db import get_connection
from ..notify import state as notify_state
from ..notify.following import DEFAULT_NAMES, current_ranking, follow_reasons, matches_name
from ..notify.settings import load_settings
from ._timing_skill import HORIZON_DAYS, LONG_HORIZON_DAYS, TOO_FEW, member_row, scored
from .serialize import iso_date

EDGE_COLUMN = {HORIZON_DAYS: "edge", LONG_HORIZON_DAYS: "edge_1y"}


def day_averages(decisions: pd.DataFrame, horizon: int) -> pd.Series:
    """Average edge of each trading day; a person's result is the average of these."""
    column = EDGE_COLUMN[horizon]
    if decisions.empty:
        return pd.Series(dtype=float)
    return decisions.dropna(subset=[column]).groupby("transaction_date")[column].mean()


def _result(decisions: pd.DataFrame, horizon: int) -> dict[str, Any]:
    days = day_averages(decisions, horizon)
    counted = 0 if decisions.empty else int(decisions[EDGE_COLUMN[horizon]].notna().sum())
    return {
        "edge_pct": round(float(days.mean()), 1) if len(days) else None,
        "trades": counted,
        "days": len(days),
    }


def _of(decisions: pd.DataFrame, member: str) -> pd.DataFrame:
    return decisions if decisions.empty else decisions[decisions["member"].astype(str) == member]


def _too_few(row: dict[str, Any]) -> bool:
    return row["timing"] is None or row["timing"]["verdict"] == TOO_FEW


def followed_payload(frame: pd.DataFrame) -> dict[str, Any]:
    """One row per followed person: why, both results, timing and latest filing."""
    settings = load_settings()
    names = settings.follow_names or DEFAULT_NAMES
    members = sorted(frame["member"].astype(str).unique()) if not frame.empty else []
    conn = get_connection()
    try:
        notify_state.init_notify_state(conn)
        # Read only: saving the month's list is the nightly run's job.
        ranking = current_ranking(
            conn, top_n=settings.follow_top_n, frame_loader=lambda: frame, save=False
        )
    finally:
        conn.close()
    reasons = follow_reasons(members, names=names, ranking=ranking)
    filed = frame.groupby(frame["member"].astype(str))["filing_date"].max() if reasons else {}
    decisions = scored(frame) if reasons else pd.DataFrame()

    rows: list[dict[str, Any]] = []
    for member in reasons:
        # "#1 by result: +17.0% vs …" keeps only its label: the saved figure is a
        # month old at worst, the one in the next column is today's.
        why = ["on your list"] if any(matches_name(member, n) for n in names) else []
        why += [reason.split(":")[0] for reason in ranking.get(member, [])]
        own = _of(decisions, member)
        timing = member_row(member, own) if len(own) else None
        rows.append(
            {
                "member": member,
                "reasons": why,
                "short": _result(own, HORIZON_DAYS),
                "long": _result(own, LONG_HORIZON_DAYS),
                "timing": timing,
                "last_filed": iso_date(filed[member]),
            }
        )
    # A handful of trades can show any figure: those people go last, whatever it is.
    rows.sort(key=lambda r: (_too_few(r), -(r["short"]["edge_pct"] or 0), r["member"]))
    return {
        "short_days": HORIZON_DAYS,
        "long_days": LONG_HORIZON_DAYS,
        "follow_only": settings.follow_only,
        "rows": rows,
        "missing": [n for n in names if not any(matches_name(m, n) for m in members)],
    }


def followed_trades_payload(frame: pd.DataFrame, member: str, horizon: int) -> dict[str, Any]:
    """Every decision behind one person's result, newest first, with its prices."""
    own = _of(scored(frame), member) if not frame.empty else pd.DataFrame()
    column = EDGE_COLUMN[horizon]
    days = day_averages(own, horizon)
    rows: list[dict[str, Any]] = []
    if len(own):
        counted = own.dropna(subset=[column]).sort_values(["transaction_date", "ticker"], ascending=[False, True])
        source = frame.loc[counted.index]
        for (index, r), (_, raw) in zip(counted.iterrows(), source.iterrows(), strict=True):
            start, end = r[f"from_close_{horizon}"], r[f"to_close_{horizon}"]
            spy_start, spy_end = r[f"spy_from_{horizon}"], r[f"spy_to_{horizon}"]
            rows.append(
                {
                    "id": int(index),
                    "ticker": r["ticker"],
                    "direction": r["direction"],
                    "transaction_date": iso_date(r["transaction_date"]),
                    "filing_date": iso_date(raw.get("filing_date")),
                    "amount_range_raw": str(raw.get("amount_range_raw") or ""),
                    "disclosure_url": str(raw.get("disclosure_url") or ""),
                    "from_date": iso_date(r[f"from_date_{horizon}"]),
                    "from_close": round(float(start), 4),
                    "to_date": iso_date(r[f"to_date_{horizon}"]),
                    "to_close": round(float(end), 4),
                    "stock_pct": round(100 * (end / start - 1), 2),
                    "spy_from": round(float(spy_start), 4),
                    "spy_to": round(float(spy_end), 4),
                    "spy_pct": round(100 * (spy_end / spy_start - 1), 2),
                    "edge_pct": round(float(r[column]), 2),
                    "day_avg_pct": round(float(days[r["transaction_date"]]), 2),
                }
            )
    return {
        "member": member,
        "horizon_days": horizon,
        "result": _result(own, horizon),
        # A sale loses here when the stock goes on rising, which can hide good purchases.
        "purchases": _result(own[own["direction"] == "buy"] if len(own) else own, horizon),
        "sales": _result(own[own["direction"] == "sell"] if len(own) else own, horizon),
        "days_sum_pct": round(float(days.sum()), 2) if len(days) else None,
        "not_counted": len(own) - len(rows),
        "rows": rows,
    }
