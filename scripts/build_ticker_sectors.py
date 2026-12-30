"""Rebuild ``data/ticker_sectors.json``, the ticker -> sector list the app reads.

The file is committed: the app never downloads it. Run this by hand every few
months, or when a well-known ticker shows up as "Unknown" on Patterns::

    python scripts/build_ticker_sectors.py

Sources, the first one that knows a ticker wins:

1. ``MANUAL`` below: renamed, delisted or foreign shares no list carries.
2. S&P 500, 400 and 600 members with their GICS sector (Wikipedia).
3. SearchForAlpha's ``config/tickers_universe.csv``: every US-listed share with
   NASDAQ's own sectors, renamed to ours, and every ETF as "Funds". NASDAQ's
   sectors are close to GICS, not identical. Read from the sibling folder
   because api.nasdaq.com often does not answer; rebuild it there first
   (``scripts/build_universe.py``) if it is old.

If a source is missing or comes back short, nothing is written.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pandas as pd
import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.ticker_sectors import FUNDS, TICKER_SECTORS_PATH, sector_key  # noqa: E402

UNIVERSE_PATH = REPO_ROOT.parent / "F2_SearchForAlpha_lab" / "config" / "tickers_universe.csv"

# Page -> the fewest companies a complete table can hold.
_SP_PAGES = {
    "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies": 480,
    "https://en.wikipedia.org/wiki/List_of_S%26P_400_companies": 380,
    "https://en.wikipedia.org/wiki/List_of_S%26P_600_companies": 560,
}

# Source label -> the names used by issuer_enrichment.SECTOR_RULES and COMMITTEE_SECTOR_MAP.
# The two sources differ in wording only. NASDAQ's "Miscellaneous" is left out on
# purpose: it says nothing about the sector.
_SECTOR_NAMES = {
    "Information Technology": "Technology",
    "Technology": "Technology",
    "Health Care": "Healthcare",
    "Financials": "Financials",
    "Finance": "Financials",
    "Energy": "Energy",
    "Industrials": "Industrials",
    "Communication Services": "Communication Services",
    "Telecommunications": "Communication Services",
    "Consumer Discretionary": "Consumer Discretionary",
    "Consumer Staples": "Consumer Staples",
    "Utilities": "Utilities",
    "Real Estate": "Real Estate",
    "Materials": "Materials",
    "Basic Materials": "Materials",
}

MANUAL: dict[str, str] = {
    # Renamed, merged or delisted since the trades were made.
    "ATVI": "Communication Services",
    "AVB": "Real Estate",
    "BK": "Financials",
    "CTRA": "Energy",
    "DAY": "Industrials",
    "EA": "Communication Services",
    "FB": "Communication Services",
    "FI": "Financials",
    "K": "Consumer Staples",
    "KVUE": "Consumer Staples",
    "LBRDK": "Communication Services",
    "MMC": "Financials",
    "PXD": "Energy",
    "SQ": "Financials",
    "WBA": "Consumer Staples",
    "WBD": "Communication Services",
    "X": "Materials",
    # Missing from NASDAQ's list although it trades.
    "ET": "Energy",
    # Foreign shares traded over the counter.
    "ADYEY": "Financials",
    "ALIZY": "Financials",
    "ASMLF": "Technology",
    "BUDFF": "Consumer Staples",
    "DASTY": "Technology",
    "DSCSY": "Technology",
    "HESAF": "Consumer Discretionary",
    "IFNNY": "Technology",
    "MKKGY": "Healthcare",
    "NSRGY": "Consumer Staples",
    "NTDOY": "Communication Services",
    "RHHBY": "Healthcare",
    "RYCEY": "Industrials",
    "SIEGY": "Industrials",
    "TCEHY": "Communication Services",
    "TSMWF": "Technology",
}


def _fetch_index(url: str, at_least: int) -> dict[str, str]:
    response = requests.get(url, headers={"User-Agent": "CongressTrading/1.0 (sector list)"}, timeout=20)
    response.raise_for_status()
    tables = pd.read_html(io.StringIO(response.text))
    table = next(t for t in tables if {"Symbol", "GICS Sector"} <= {str(c) for c in t.columns})
    found = {
        sector_key(symbol): _SECTOR_NAMES[str(sector).strip()]
        for symbol, sector in zip(table["Symbol"], table["GICS Sector"], strict=True)
    }
    if len(found) < at_least:
        raise RuntimeError(f"{url}: only {len(found)} companies")
    return found


def fetch_gics() -> dict[str, str]:
    with ThreadPoolExecutor(len(_SP_PAGES)) as pool:
        parts = list(pool.map(_fetch_index, _SP_PAGES, _SP_PAGES.values()))
    out: dict[str, str] = {}
    for part in reversed(parts):  # the S&P 500 page wins if a share is on two
        out.update(part)
    return out


def read_universe(path: Path) -> dict[str, str]:
    # keep_default_na: the ticker "NA" is a company, not a missing value.
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    if len(frame) < 10_000:
        raise RuntimeError(f"{path}: only {len(frame)} rows")
    out: dict[str, str] = {}
    for symbol, kind, sector in zip(frame["Symbol"], frame["AssetClass"], frame["Sector"], strict=True):
        name = FUNDS if kind == "ETF" else _SECTOR_NAMES.get(sector) if kind == "Stock" else None
        if name:
            out[sector_key(symbol)] = name
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--universe", type=Path, default=UNIVERSE_PATH)
    args = parser.parse_args()

    listed, gics = read_universe(args.universe), fetch_gics()
    sectors = {**listed, **gics, **{sector_key(t): s for t, s in MANUAL.items()}}
    sectors.pop("", None)
    payload = {"built": date.today().isoformat(), "sectors": dict(sorted(sectors.items()))}
    TICKER_SECTORS_PATH.write_text(json.dumps(payload, indent=0) + "\n", encoding="utf-8", newline="\n")
    print(f"{TICKER_SECTORS_PATH}: {len(sectors)} tickers, {len(gics)} with an official GICS sector")


if __name__ == "__main__":
    main()
