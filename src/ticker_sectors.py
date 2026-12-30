"""Sector of a trade, from a committed ticker list instead of the company's name.

``issuer_enrichment`` guesses the sector from words in the disclosed name when a
trade is stored. "Apple Inc." holds no such word, so it became "Unknown", and
"Alphabet Class C Capital Stock" became a bank. ``data/ticker_sectors.json``
(built by ``scripts/build_ticker_sectors.py``) knows the ticker, so it wins; the
guess is kept only for tickers the list does not have.

Applied when rows are read, so no stored trade has to be rewritten.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from .config import DATA_DIR

TICKER_SECTORS_PATH = DATA_DIR / "ticker_sectors.json"

UNKNOWN = "Unknown"
FUNDS = "Funds"
FIXED_INCOME = "Fixed Income"

_DEBT_ASSET_TYPES = frozenset({"bond", "structured_note"})
# US mutual and money-market funds have five letters ending in X (IUSXX, TBFMX).
_MUTUAL_FUND_TICKER = re.compile(r"^[A-Z]{4}X$")


def sector_key(ticker: object) -> str:
    """One spelling for share classes: BRK-B, BRK/B and BRK.B are the same."""
    return str(ticker or "").strip().upper().replace("-", ".").replace("/", ".")


@lru_cache(maxsize=1)
def load_ticker_sectors() -> dict[str, str]:
    """``{ticker: sector}``; empty when the file is missing or unreadable."""
    try:
        payload = json.loads(TICKER_SECTORS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    sectors = payload.get("sectors") if isinstance(payload, dict) else None
    return sectors if isinstance(sectors, dict) else {}


def resolve_sector(ticker: object, asset_type: object = "", stored: object = "") -> str:
    """Best sector for a trade; ``stored`` is the guess saved with it."""
    guess = str(stored or "").strip()
    # A company's bond carries the company's ticker but is not its share.
    if str(asset_type or "").strip().lower() in _DEBT_ASSET_TYPES:
        return FIXED_INCOME
    key = sector_key(ticker)
    listed = load_ticker_sectors().get(key)
    if listed:
        return listed
    if guess in ("", UNKNOWN) and _MUTUAL_FUND_TICKER.match(key):
        return FUNDS
    return guess
