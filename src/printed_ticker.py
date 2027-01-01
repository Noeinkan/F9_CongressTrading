"""What a disclosure itself says about the ticker, before anyone guesses from the name.

A House PTR line ends with the ticker and a class code: ``Merck & Company, Inc. Common Stock (MRK)
[ST]``. The printed ticker is the answer. When the code says the asset is not listed at all (a
Treasury bill, a private fund, a coin) there is no ticker to look for: the name search still found
one, and Treasury bills were stored as CINT and Bitcoin as FICNX (Dec 2026).
"""
from __future__ import annotations

import re

# Same company, new symbol: prices exist only under the new one. Each pair was checked against the
# SEC company list (30 Dec 2026). Add one only after the same check: Pure Storage is not PURE.
RENAMED_TICKERS = {
    "ANTM": "ELV",  # Anthem -> Elevance Health
    "BRKB": "BRK.B",  # Berkshire Hathaway B, typed without the dot
    "BK": "BNY",  # Bank of New York Mellon
    "FB": "META",  # Facebook -> Meta Platforms
    "FI": "FISV",  # Fiserv
    "MMC": "MRSH",  # Marsh & McLennan
    "MPW": "MPT",  # Medical Properties Trust
    "SQ": "XYZ",  # Block
    "TPX": "SGI",  # Tempur Sealy -> Somnigroup
}

# "Direxion Daily Small Cap Bull 3X ETF - TNA [OT]": a ticker after a dash, not in brackets.
_DASH_TICKER_RE = re.compile(r"\s-\s([A-Z]{3,5})\s*\[(?:OT|ST|EF|ET)\]\s*$")

# House class codes of assets with no exchange ticker: government debt, hedge and private funds,
# coins, private stock, ownership interests, variable annuities.
_UNLISTED_CLASS_RE = re.compile(r"\[(?:GS|HN|CT|PS|OI|OL|VA)\]\s*$")


# "(EFC$D)", "(BAC.PL)": series D of Ellington's preferred shares, a security with its own price.
_PREFERRED_RE = re.compile(r"\(([A-Z]{1,5})(?:\$|\.PR?|-PR?|/PR?)([A-Z])\)")
_PREFERRED_WORD_RE = re.compile(r"\bpreferred\s+(?:stock|shares?|series)\b|\bpfd\b", re.I)
_FUND_WORD_RE = re.compile(r"\b(?:fund|etf|portfolio|ishares)\b", re.I)


def preferred_ticker(asset: str) -> str | None:
    """The preferred share's own symbol, as Yahoo writes it: EFC-PD. Never the company's ordinary share."""
    found = _PREFERRED_RE.search(asset or "")
    return f"{found.group(1)}-P{found.group(2)}" if found else None


def is_unnamed_preferred(asset: str) -> bool:
    """Preferred shares with no symbol printed: a search by name would answer with the ordinary share."""
    return bool(_PREFERRED_WORD_RE.search(asset or "")) and not _FUND_WORD_RE.search(asset or "")


def current_ticker(ticker: str) -> str:
    """The symbol the company trades under today."""
    return RENAMED_TICKERS.get(ticker, ticker)


def ticker_after_dash(asset: str) -> str | None:
    found = _DASH_TICKER_RE.search(asset or "")
    return found.group(1) if found else None


def is_government_debt(asset: str) -> bool:
    """Brackets there hold a state or a series, never a ticker: "MISSISSIPPI DEV BK (MS) [GS]"."""
    return (asset or "").rstrip().endswith("[GS]")


def is_unlisted_class(asset: str) -> bool:
    """True when the filer's own class code says this is not a listed share or fund."""
    return bool(_UNLISTED_CLASS_RE.search(asset or ""))
