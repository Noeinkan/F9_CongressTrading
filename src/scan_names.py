"""Match an asset name read from a scan to a company, without guessing.

The normal resolver accepts partial matches, which is fine for typed text and
wrong here: one misread word is enough to land on another company. A scanned name
gets a ticker only when the whole name, ignoring spaces and punctuation, is nearly
identical to exactly one name already known. No ticker is a gap someone can fill;
a wrong ticker is an error nobody sees.
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from rapidfuzz import fuzz, process

from .broker_names import loose_key, share_class
from .known_securities import BROKER_ALIASES, known_fund, listed_preferred
from .scan_unlisted import ASSET_TYPES, unlisted_kind
from .sec_company_tickers import load_sec_company_tickers_index
from .ticker_lookup import (
    _extract_ticker_from_parentheses,
    _finalize_resolution_from_match,
    _manual_review_match,
    _settled_without_ticker,
    AssetMatch,
    resolve_asset,
)
from .utils import is_structured_product, normalize_whitespace

_MIN_SIMILARITY = 90.0
_CERTAIN = 97.0  # good enough to overrule a doubt about the reading
_LOOSE = 98.0  # a name recognised only after undoing the broker's spelling
_MIN_LEAD = 3.0  # over the best name that belongs to a different ticker

# Words a broker statement adds or shortens; they say nothing about the company.
# Long names are cut at a fixed length, so "INCORPORATED" also comes as "INCORPO".
_NOISE_RE = re.compile(
    r"\b(?:CMN|COMMON|STOCK|ST|SHS|SHARES|REG|NEW|INC|INCCOM|INCORP[A-Z]*|CORP|CORPOR[A-Z]*|COMPANY|CO|"
    r"LIMITED|LTD|PLC|PUBLIC\s+LIMI[A-Z]*(?:\s+COMP[A-Z]*)?|LLC|SA|NV|N\s+V|AG|SPONSORED|SPONS|ADR|ADS|"
    r"REIT|THE|(?:CLASS|CL|SERIES)\s*[A-Z](?:VOTING)?|COM)\b"
)
_CLASS_RE = re.compile(r"\b(?:CLASS|CL)[\s\-]*([A-Z])(?:VOTING)?\b")
# A worn-out "CMN" at the end, and the state of incorporation the SEC list adds.
_TAIL_RE = re.compile(r"\s(?:C\s?M\s?A?N?|CN|MN|CMI|CAAN|DE|DEL|DELAWARE|MD|MA|NJ|NY|PA|OH|VA|GEORGIA)\s*$")
_SHORT_FORMS = {
    "INTL": "INTERNATIONAL", "HLDG": "HOLDINGS", "HLDGS": "HOLDINGS", "HOLDING": "HOLDINGS",
    "COS": "COMPANIES", "GRP": "GROUP", "FINL": "FINANCIAL", "SVCS": "SERVICES", "SRVCS": "SERVICES",
    "CMNTYS": "COMMUNITIES", "COMMNTYS": "COMMUNITIES", "APT": "APARTMENT", "PMTS": "PAYMENTS",
    "AMER": "AMERICA",
}
# Companies whose share classes trade under unrelated symbols. Without a stated
# class there is no telling them apart, so they get no ticker then.
_CLASS_TICKERS = {
    "ALPHABET": {"A": "GOOGL", "C": "GOOG"},
    "BERKSHIREHATHAWAY": {"A": "BRK.A", "B": "BRK.B"},
    "BROWNFORMAN": {"A": "BF.A", "B": "BF.B"},
    "FOX": {"A": "FOXA", "B": "FOX"},
    "LENNAR": {"A": "LEN", "B": "LEN.B"},
    "NEWS": {"A": "NWSA", "B": "NWS"},
    "UNDERARMOUR": {"A": "UAA", "C": "UA"},
    "ZILLOWGROUP": {"A": "ZG", "C": "Z"},
}
# Debt of a company is not its stock.
_DEBT_RE = re.compile(
    r"\d{1,2}\.\d+\s*%|\b(?:DUE|BOND|BONDS|NOTE|NOTES|BILL|BILLS|TREAS|TREASURY|MUNI|GO|REV|PFD|"
    r"PREFERRED|PERPETUAL|HYBRID|CALL|PUT|LINKED|WARRANT|WARRANTS)\b|\d{2}/\d{2}/\d{2,4}"
)


_ADR_RE = re.compile(r"\b(?:ADR|ADS|SPON\w*)\b", re.I)
_DASH_SYMBOL_RE = re.compile(r"\s-\s([A-Z]{3,5})$")


def is_foreign_line(name: str, ticker: str) -> bool:
    """An ADR under the home-market symbol: Rio Tinto's ADR is RIO, RTNTF is the London share."""
    return bool(_ADR_RE.search(name)) and len(ticker) == 5 and ticker.endswith("F")


def company_key(name: str) -> str:
    """The letters that identify a company; empty when only generic words are left."""
    upper = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", name.upper())
    upper = re.sub(r"[^A-Z0-9& ]", " ", upper.replace("'", ""))
    words = " ".join(_SHORT_FORMS.get(word, word) for word in upper.split())
    return re.sub(r"[^A-Z0-9]", "", _NOISE_RE.sub(" ", _TAIL_RE.sub(" ", words)))


class ScannedNameMatcher:
    """Known names from this database and the SEC list, loaded once per run."""

    def __init__(self, conn) -> None:
        tickers: dict[str, set[str]] = defaultdict(set)
        names: dict[str, set[str]] = defaultdict(set)  # the same names under their loose key
        # Names filers typed themselves, already resolved with certainty.
        for row in conn.execute(
            """
            SELECT asset_name_raw AS name, ticker FROM asset_resolution_cache
            WHERE ticker <> '' AND resolution_status = 'exact_match' AND match_source NOT LIKE 'scan%'
              AND (asset_type IN ('equity', 'etf', 'mutual_fund') OR match_source = 'manual_review')
            UNION
            SELECT asset_name_raw, ticker FROM transactions
            WHERE ticker <> '' AND review_status = 'exact_match' AND read_from = ''
              AND asset_type IN ('equity', 'etf', 'mutual_fund')
            """
        ):
            key = company_key(row["name"] or "")
            if len(key) >= 2 and not _DEBT_RE.search(row["name"].upper()):
                tickers[key].add(row["ticker"])
                names[loose_key(row["name"])].add(row["ticker"])
        self._sec: dict[str, str] = {}
        for title, ticker in load_sec_company_tickers_index().items():
            key = company_key(title)
            # Where only a preferred share is still listed it is not "the" ticker of the company.
            if len(key) >= 2 and "-P" not in ticker:
                self._sec.setdefault(key, ticker)
                tickers[key].add(ticker)
                names[loose_key(title)].add(ticker)
        self._tickers = tickers
        self._keys = list(tickers)
        self._found: dict[str, tuple[str, float] | None] = {}
        self._loose: dict[str, set[str]] = defaultdict(set)
        for key, symbols in names.items():
            self._loose[key] |= symbols
        self._symbols = set().union(*tickers.values()) if tickers else set()
        self._aliases = {loose_key(alias): ticker for alias, ticker in BROKER_ALIASES.items()}

    def ticker_for(self, name: str) -> tuple[str, float] | None:
        """``(ticker, similarity 0-100)`` or None when not certain enough."""
        if name not in self._found:
            strict = self._search(name)
            if strict and is_foreign_line(name, strict[0]):
                strict = None
            self._found[name] = strict or self._search_loose(name)
        return self._found[name]

    def is_certain(self, name: str) -> bool:
        found = self._search(name)  # strict only: a loose match says nothing about the reading
        return found is not None and found[1] >= _CERTAIN

    def _search(self, name: str) -> tuple[str, float] | None:
        if _DEBT_RE.search(name.upper()):
            return None
        key = company_key(name)
        if key in self._tickers:  # also the only way in for very short names (HP, 3M)
            ticker = self._pick(name, key)
            return (ticker, 100.0) if ticker else None
        if len(key) < 4:
            return None
        hits = process.extract(
            key, self._keys, scorer=fuzz.ratio, score_cutoff=_MIN_SIMILARITY - _MIN_LEAD, limit=12
        )
        if not hits or hits[0][1] < _MIN_SIMILARITY:
            return None
        best_key, best_score, _ = hits[0]
        ticker = self._pick(name, best_key)
        if ticker is None:
            return None
        for other_key, score, _ in hits[1:]:
            if best_score - score < _MIN_LEAD and not (self._tickers[other_key] & self._tickers[best_key]):
                return None
        return ticker, best_score

    def _search_loose(self, name: str) -> tuple[str, float] | None:
        """The whole name again, past abbreviations, run-together words and common misreadings."""
        name = re.sub(r"\s+(?:EXCHANGED FOR|SPIN OFF FROM)\b.*$", "", " ".join(name.split()))
        if ticker := listed_preferred(name) or known_fund(name):
            return ticker, _LOOSE
        if _DEBT_RE.search(name.upper()):
            return None
        key = loose_key(name)
        if len(key) < 2:
            return None
        if ticker := self._aliases.get(key):
            return ticker, _LOOSE
        choices = {t for t in self._loose.get(key, set()) if "-P" not in t and not is_foreign_line(name, t)}
        stated = share_class(name)
        for issuer, by_class in _CLASS_TICKERS.items():
            if choices & set(by_class.values()):
                return (by_class[stated], _LOOSE) if stated in by_class else None
        return (next(iter(choices)), _LOOSE) if len(choices) == 1 else None

    def _pick(self, name: str, key: str) -> str | None:
        """One ticker for a known name: by share class, else the current SEC listing."""
        if key in _CLASS_TICKERS:
            share_class = _CLASS_RE.search(name.upper())
            return _CLASS_TICKERS[key].get(share_class.group(1)) if share_class else None
        choices = self._tickers[key]
        return next(iter(choices)) if len(choices) == 1 else self._sec.get(key)

    def knows_symbol(self, symbol: str) -> bool:
        return symbol.upper() in self._symbols


def resolve_scanned_name(conn, matcher: ScannedNameMatcher, name: str) -> dict[str, Any]:
    """Same result shape as :func:`src.ticker_lookup.resolve_asset`; never goes online."""
    asset = normalize_whitespace(name)
    if is_structured_product(asset):
        return resolve_asset(conn, asset, commit=False)
    symbol = _extract_ticker_from_parentheses(asset)
    found = matcher.ticker_for(asset)
    if symbol is None and (fund := known_fund(asset)):
        found = fund, _LOOSE  # its own name or symbol beats a near match
    if symbol and matcher.knows_symbol(symbol):
        if found is None or found[0] == symbol.upper():
            return resolve_asset(conn, asset, commit=False)
        found = None  # one misread letter in the symbol is another company's symbol
    dashed = _DASH_SYMBOL_RE.search(asset)
    if found is None and not symbol and dashed and matcher.knows_symbol(dashed.group(1)) and not _DEBT_RE.search(asset.upper()):
        found = dashed.group(1), 100.0  # "SPDR Ser Tr State Str Spdr - SPYG"
    kind = unlisted_kind(asset) if found is None else None
    if symbol and kind != "option":
        kind = None
    if kind:
        match = _settled_without_ticker(asset)
    elif found is None:
        match = _manual_review_match(asset, "scan_no_match")
    else:
        ticker, score = found
        match = AssetMatch(
            asset_name_normalized=asset,
            issuer_name=asset,
            ticker=ticker,
            cusip_or_figi=None,
            confidence_score=round(score / 100, 3),
            match_source="scan_known_name",
            resolution_status="exact_match" if score >= _CERTAIN else "fuzzy_match",
        )
    return _finalize_resolution_from_match(
        conn, asset, match, issuer_enrich_hint=asset, asset_type=ASSET_TYPES.get(kind), commit=False
    )
