"""Reader for the House's electronic trade filings of 2014-2020, used by the research archive only.

Their PDFs lose the case of some letters ("sP ... (HIl) s 12/26/2013"). The site's reader,
:mod:`.parse_ptr`, wants a capital letter for the kind of trade, so on these filings it skips many
sales, and it stops at the first line of a name, where the ticker is often on the second. It is right
for the filings the site loads (2023 on), so it is left alone.

One trade is printed as

    [owner] name ... P|S|E [(partial)] trade-date notification-date amount
    rest of the name, and the upper amount when it did not fit
    FILING STATUS: New
    DESCRIPTION: ...            (and other labelled lines)
"""
from __future__ import annotations

import re
from typing import Any

from .utils import parse_date

_DATE = r"\d{1,2}/\d{1,2}/\d{4}"
_TRADE = re.compile(
    rf"^(?:\d{{6,}}\s+)?(?:(?P<owner>SP|JT|DC)\s+)?(?P<asset>.*?)\s*(?<![\w(&.\-])(?P<kind>[PSE])\s*(?P<partial>\(partial\))?"
    rf"\s+(?P<traded>{_DATE})\s+(?P<notified>{_DATE})\s*(?P<amount>.*)$",
    re.IGNORECASE,
)
_AMOUNT = re.compile(r"(?:Spouse/DC\s+)?(?:Over\s+)?\$[\d,]+(?:\.\d+)?(?:\s*-\s*(?:\$[\d,]+)?)?", re.IGNORECASE)
_CHECKBOX = re.compile(r"\s*gfedcb?\s*$", re.IGNORECASE)  # the "gains over $200" tick box, printed as letters
_UNFINISHED = re.compile(r"(?:-|over)$", re.IGNORECASE)
_UPPER = re.compile(r"\$[\d,]{4,}\s*(?:gfedcb?)?\s*$")
_STATUS = re.compile(r"^F\w*\s+S\w*\s*:\s*(?P<status>\w+)", re.IGNORECASE)
_LABEL = re.compile(r"^(?:subholding of|description|location|comments?|S O|D|L|C)\s*:", re.IGNORECASE)
_PAGE_HEAD = re.compile(r"^(?:id owner asset\b.*|type date\b.*|\$200\?|gains >.*|cap\.|transactions|filing id #.*)$", re.IGNORECASE)
_END = re.compile(r"^(?:\* ?for the complete list|asset class details|initial public offerings|certification and signature|comments$)",
                  re.IGNORECASE)
_TICKER = re.compile(r"\(([A-Za-z]{1,5}(?:[.\-/][A-Za-z]{1,2})?)\)")
_NOT_A_TICKER = {"THE", "DE", "NEW", "LP", "LLC", "INC", "USA", "PLC", "ADR", "REIT", "ETF", "IRA"}


def printed_ticker(asset: str) -> str:
    """The last symbol in brackets, in capitals; "" when none. A guess to be checked, not a resolved ticker."""
    found = [t.upper() for t in _TICKER.findall(asset) if t.upper() not in _NOT_A_TICKER]
    return found[-1] if found else ""


def count_printed(text: str) -> int:
    """How many trades the filing prints, counted from their "FILING STATUS" lines and not from the trades."""
    return sum(bool(_STATUS.match(line.replace("\x00", " ").strip())) for line in text.splitlines())


def trades_in_pages(pages: list[str]) -> list[dict[str, Any]]:
    """Every printed trade, in order. ``pages`` is the text of each page."""
    out: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    in_name = False
    for number, page in enumerate(pages, 1):
        for line in (raw.replace("\x00", " ").strip() for raw in page.splitlines()):
            if not line or _PAGE_HEAD.match(line):
                continue
            match = _TRADE.match(line)
            if match:
                amount = _AMOUNT.search(match["amount"])
                current = {
                    "transaction_date": parse_date(match["traded"]),
                    "notification_date": parse_date(match["notified"]),
                    "transaction_type": match["kind"].upper() + (" (partial)" if match["partial"] else ""),
                    "asset": match["asset"].strip(),
                    "amount_range": amount.group(0).strip() if amount else _CHECKBOX.sub("", match["amount"]).strip(),
                    "owner_code": (match["owner"] or "").upper(),
                    "filing_status": "",
                    "details": "",
                    "source_page": number,
                }
                out.append(current)
                in_name = True
                continue
            if current is None:
                continue
            if _END.match(line):
                current = None
                continue
            status = _STATUS.match(line)
            if status:
                current["filing_status"] = current["filing_status"] or status["status"].capitalize()
                in_name = False
            elif _LABEL.match(line) or not in_name:
                in_name = False
                current["details"] = f"{current['details']} {line}".strip()
            else:
                upper = _UPPER.search(line) if _UNFINISHED.search(current["amount_range"]) else None
                if upper:
                    current["amount_range"] += " " + upper.group(0).split()[0]
                    line = line[: upper.start()].strip()
                current["asset"] = f"{current['asset']} {line}".strip()
    for trade in out:
        trade["printed_ticker"] = printed_ticker(trade["asset"])
    return out
