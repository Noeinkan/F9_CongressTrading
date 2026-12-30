"""From the printed trades of the research archive to the cases a model could learn from.

One case is one share, disclosed by one person on one filing day, purchases and sales apart
(docs/disclosure-model-plan.md, rule 1). Every step that removes rows is counted, so the page of the
study can show where they went. Nothing here looks at a price or a return.
"""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

from .api._patterns_analytics import is_share_or_fund
from .member_names import person_key
from .utils import parse_amount_range

_CODE = re.compile(r"\[\s*([A-Za-z]{2})\s*\]")
#: House codes that are neither a share nor a fund with a price: bonds, options, private holdings.
_OTHER_CODES = {"GS", "CS", "OP", "PS", "VA", "HN", "AB", "OI", "OL", "SA", "PE", "RE"}
#: An option described only in the comment: "Call Option, $320, Exp. 10/12/18", "PUT 4/25/14 $75".
_OPTION_NOTE = re.compile(r"\b(?:call|put)s?\b(?=.*(?:option|strike|exp|\$\s?\d))|\b(?:call|put)\s+options?\b", re.IGNORECASE)
_NOT_AN_OPTION = re.compile(r"\bcovered\s+call\b|\bcalled\b|\bcallable\b", re.IGNORECASE)
_FUND = re.compile(r"\b(?:etfs?|etns?|funds?|ishares|spdrs?|proshares|powershares|wisdomtree|vanguard|vaneck|direxion|index)\b", re.IGNORECASE)


def _is_option(asset: str, details: str) -> bool:
    text = _NOT_AN_OPTION.sub(" ", f"{asset} {details}")
    return "OP" in {c.upper() for c in _CODE.findall(asset)} or bool(_OPTION_NOTE.search(text))


def _is_other(asset: str, ticker: str) -> bool:
    if {c.upper() for c in _CODE.findall(asset)} & _OTHER_CODES:
        return True
    # The old PDFs lose the case of some letters, and the filter below looks for "(TICKER)" as written.
    name = re.sub(rf"\({re.escape(ticker)}\)", "", asset, flags=re.IGNORECASE)
    return not is_share_or_fund(pd.Series({"ticker": ticker, "asset_type": "", "asset_name_raw": name}))


def clean(trades: pd.DataFrame) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """The cases, and one line per step: what it removes, how many rows, how many are left."""
    rows = trades.fillna("").copy()
    funnel: list[dict[str, Any]] = [{"step": "Trades printed in the filings", "removed": 0, "left": len(rows)}]

    def drop(step: str, bad: pd.Series) -> None:
        nonlocal rows
        rows = rows[~bad]
        funnel.append({"step": step, "removed": int(bad.sum()), "left": len(rows)})

    symbol = rows["printed_ticker"].astype(str)
    asset, details = rows["asset"].astype(str), rows["details"].astype(str)
    rows["option"] = [_is_option(a, d) for a, d in zip(asset, details, strict=True)]
    rows["other"] = [_is_other(a, t) for a, t in zip(asset, symbol, strict=True)]
    drop("No stock symbol printed (mostly bonds, private companies, funds without one)", rows["printed_ticker"] == "")
    drop("Options, which are not shares", rows["option"])
    drop("Bonds, preferred shares and the like under a company's symbol", rows["other"])
    drop("Funds, which are not a choice of company", rows["asset"].str.contains(_FUND))
    drop("Exchanges, neither purchase nor sale", rows["transaction_type"].str.startswith("E"))
    drop("Corrections and cancellations of an earlier filing", rows["filing_status"].isin(["Amended", "Deleted"]))
    drop("Dated after their own filing, so mistyped", rows["transaction_date"] > rows["filing_date"])

    bounds = [parse_amount_range(a) for a in rows["amount_range"]]
    rows["amount_low"] = [b[0] or 0 for b in bounds]
    rows["amount_high"] = [b[1] or b[0] or 0 for b in bounds]
    keys = [person_key(m) for m in rows["member"]]
    rows["person"] = [f"{first} {last} {seat[:2]}".strip() for (first, last), seat in zip(keys, rows["state_district"], strict=True)]
    rows["side"] = rows["transaction_type"].str[0].map({"P": "buy", "S": "sell"})
    cases = (
        rows.groupby(["person", "filing_date", "printed_ticker", "side"], as_index=False)
        .agg(member=("member", "first"), asset=("asset", "first"), trades=("asset", "size"), first_trade=("transaction_date", "min"),
             last_trade=("transaction_date", "max"), amount_low=("amount_low", "sum"), amount_high=("amount_high", "sum"),
             doc_id=("doc_id", "first"))
        .rename(columns={"printed_ticker": "symbol"})
    )
    funnel.append({"step": "Lines about the same person, filing day, share and side, joined", "removed": len(rows) - len(cases), "left": len(cases)})
    return cases, funnel
