"""Shared request-parsing helpers reused by every page route.

Parses the period filter (``lookback`` years + ``quarters``) that the Streamlit
sidebar applied globally, loads the dataset, and returns the filtered slice plus
the review queue restricted to that slice.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Literal

import pandas as pd
from fastapi import Depends, HTTPException, Query

from . import repository


@dataclass(frozen=True)
class PeriodParams:
    lookback: int | None
    quarters: list[int] | None
    months: int | None = None


LOOKBACK_DESCRIPTION = (
    "Lookback window: a number of calendar years ('1', '2', …), a rolling number "
    "of months with an 'm' suffix ('3m', '6m'), or '0' / 'all' / omit for all time."
)


def parse_lookback(raw: str | None) -> tuple[int | None, int | None]:
    """Split a ``lookback`` token into ``(years, months)``; both None = all time."""
    token = (raw or "").strip().casefold()
    if token in ("", "0", "all"):
        return None, None
    if token.endswith("m") and token[:-1].isdigit() and 1 <= int(token[:-1]) <= 120:
        return None, int(token[:-1])
    if token.isdigit():
        return int(token), None
    raise HTTPException(status_code=422, detail=f"Invalid lookback '{raw}'. {LOOKBACK_DESCRIPTION}")


def parse_quarters(raw: str | None) -> list[int] | None:
    if not raw:
        return None
    parsed = [int(x) for x in raw.split(",") if x.strip().isdigit() and 1 <= int(x) <= 4]
    return parsed or None


def period_params(
    lookback: str | None = Query(None, description=LOOKBACK_DESCRIPTION),
    quarters: str | None = Query(
        None,
        description="Comma-separated quarters to include, e.g. '1,2'. Omit for all quarters.",
    ),
) -> PeriodParams:
    years, months = parse_lookback(lookback)
    return PeriodParams(lookback=years, quarters=parse_quarters(quarters), months=months)


@dataclass
class Slice:
    transactions: pd.DataFrame  # full (unfiltered) dataset
    filtered: pd.DataFrame  # period-filtered transactions
    review: pd.DataFrame  # review queue restricted to the filtered slice
    transaction_source: str
    review_source: str
    ready: bool
    lookback: int | None = None  # period filter as requested by the client
    quarters: list[int] | None = None
    chamber: str | None = None
    months: int | None = None  # rolling-months window; replaces ``lookback`` when set

    @property
    def period_token(self) -> str:
        """The period as one token, for caches keyed on it."""
        return f"{self.months}m" if self.months else str(self.lookback)


def get_slice(period: PeriodParams = Depends(period_params)) -> Slice:
    """Load the dataset and apply the period filter (the per-request entrypoint)."""
    ctx = repository.load_dataset()
    transactions: pd.DataFrame = ctx["transactions"]  # type: ignore[assignment]
    review: pd.DataFrame = ctx["review"]  # type: ignore[assignment]
    filtered = repository.filter_by_lookback(
        transactions, lookback=period.lookback, quarters=period.quarters, months=period.months
    )
    review_slice = repository.filter_review_to_slice(review, filtered)
    return Slice(
        transactions=transactions,
        filtered=filtered,
        review=review_slice,
        transaction_source=str(ctx["transaction_source"]),
        review_source=str(ctx["review_source"]),
        ready=bool(ctx["ready"]),
        lookback=period.lookback,
        quarters=list(period.quarters) if period.quarters else None,
        months=period.months,
    )


def get_chamber_slice(
    chamber: Literal["both", "house", "senate"] | None = Query(None),
    s: Slice = Depends(get_slice),
) -> Slice:
    """Scope congressional dashboard data while preserving unscoped callers."""
    if chamber is None:
        return s

    chambers = ("house", "senate") if chamber == "both" else (chamber,)

    def restrict(frame: pd.DataFrame) -> pd.DataFrame:
        if "chamber" not in frame:
            return frame.iloc[:0]
        return frame.loc[frame["chamber"].astype(str).str.strip().str.casefold().isin(chambers)]

    filtered = restrict(s.filtered)
    return replace(
        s,
        transactions=restrict(s.transactions),
        filtered=filtered,
        review=repository.filter_review_to_slice(s.review, filtered),
        chamber=chamber,
    )
