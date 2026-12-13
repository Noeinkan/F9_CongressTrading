"""Read trades from scanned House PTRs (paper filings with no text layer).

The ruled table gives the trade type and the amount, which are X marks
(:mod:`src.scan_grid`, :mod:`src.scan_layouts`); :mod:`src.scan_text` gives the
asset name and the dates. Nothing leaves the machine.

Rows follow the same contract as :func:`src.parse_ptr.parse_ptr_pdf`, plus
``scan_doubt``: None when every check passed, otherwise the reason the row must
be confirmed by a person before it counts anywhere.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np

from .ocr_pdf import configure_tesseract
from .scan_grid import Band, Grid, cell_blob, cell_ink, find_grid, render_page
from .scan_layouts import AMOUNTS, PARTIAL_FLAG, SALE, SALE_PARTIAL
from .scan_text import CellText, read_dates, read_names, read_owners

_BOX_INK = 0.12  # share of dark pixels in the middle of a ticked checkbox
_BLOB_PIXELS = 9  # shorter side of a typed "x" in a table without checkboxes
_MAX_DAYS_BEFORE_NOTICE = 120

# The only doubt that can be lifted later, by recognising the company.
NAME_DOUBT = "asset name hard to read"

_EXAMPLE_RE = re.compile(r"mega\s*corp|example[:.;]|provide full name", re.IGNORECASE)
_NOTHING_RE = re.compile(r"nothing\s+to\s+report|no\s+transactions", re.IGNORECASE)

@dataclass
class ScanResult:
    rows: list[dict[str, str | None]] = field(default_factory=list)
    pages: int = 0
    unread_pages: list[int] = field(default_factory=list)  # 1-based, no known form
    nothing_to_report: bool = False


def is_scanned_pdf(pdf_path: Path) -> bool:
    """True when the PDF is images only, with no readable text on any page."""
    import pdfplumber

    with pdfplumber.open(pdf_path) as pdf:
        return all(len(page.chars) < 20 for page in pdf.pages)


# --------------------------------------------------------------------------- #
# Marks
# --------------------------------------------------------------------------- #
def _row_marks(grid: Grid, band: Band) -> tuple[list[int], list[int]]:
    """Positions of the ticked trade types and of the ticked amounts in one row."""
    layout = grid.match.layout
    types = range(layout.first_type, layout.date)
    amounts = range(layout.first_amount, len(layout.widths))
    if layout.has_checkboxes:
        ink = {c: cell_ink(grid, band, c) for c in (*types, *amounts)}
        # Some forms print boxes with a thick shadow that darkens every cell of
        # the row alike, so a tick has to stand out from its neighbours.
        needed = max(_BOX_INK, float(np.median(list(ink.values()))) + 0.1)
        ticked = {c for c, value in ink.items() if value > needed}
    else:
        ticked = {c for c in (*types, *amounts) if cell_blob(grid, band, c) >= _BLOB_PIXELS}
    return (
        [i for i, c in enumerate(types) if c in ticked],
        [i for i, c in enumerate(amounts) if c in ticked],
    )


def _trade_type(types: tuple[str, ...], marks: list[int]) -> str | None:
    labels = [types[i] for i in marks]
    trades = [label for label in labels if label in ("P", "S", SALE_PARTIAL, "E")]
    if len(trades) != 1:
        return None
    if trades[0] == SALE and PARTIAL_FLAG in labels:
        return SALE_PARTIAL
    return trades[0]


def _amount(marks: list[int]) -> str | None:
    # Column K only adds "the asset belongs to the spouse or a child".
    buckets = [i for i in marks if i < 10] or marks
    return AMOUNTS[buckets[0]] if len(buckets) == 1 else None


# --------------------------------------------------------------------------- #
# Rows
# --------------------------------------------------------------------------- #
def _doubt(
    *,
    name: CellText,
    trade_type: str | None,
    amount: str | None,
    traded: date | None,
    notified: date | None,
    filed: date | None,
) -> str | None:
    """First failed check, in plain words for the Review page, or None.

    The name comes last: :data:`NAME_DOUBT` then means everything else is fine.
    """
    if trade_type is None:
        return "buy/sell box unclear"
    if amount is None:
        return "amount box unclear"
    if traded is None:
        return "transaction date unreadable"
    latest = filed or date.today()
    if traded > latest or (notified is not None and traded > notified):
        return "transaction date is later than the notice or the filing"
    if sum(c.isalpha() for c in name.text) < 3 or not name.trusted:
        return NAME_DOUBT
    return None


def parse_page(grid: Grid, page_number: int, filed: date | None) -> list[dict[str, str | None]]:
    layout = grid.match.layout
    marks = [_row_marks(grid, band) for band in grid.bands]
    if not any(t or a for t, a in marks):
        return []

    names = read_names(grid, layout.asset)
    owners = read_owners(grid, layout.owner)
    traded = read_dates(grid, layout.date)
    notified = read_dates(grid, layout.notified)

    rows: list[dict[str, str | None]] = []
    for index, (type_marks, amount_marks) in enumerate(marks):
        if _EXAMPLE_RE.search(names[index].text):
            continue
        # Trust names and blank rows have neither marks nor a date; the printed
        # heading has ink in every column.
        if len(amount_marks) >= 5 or not (type_marks or amount_marks):
            if traded[index] is None or not names[index].text:
                continue
        trade_type = _trade_type(layout.types, type_marks)
        amount = _amount(amount_marks)
        if sum(c.isalpha() for c in names[index].text) < 2 and traded[index] is None:
            if trade_type is None or amount is None:
                continue
        day = traded[index]
        rows.append(
            {
                "transaction_date": day.isoformat() if day else None,
                "asset": names[index].text or "(unreadable)",
                "ticker": None,
                "transaction_type": trade_type or "",
                "amount_range": amount or "",
                "owner_type": owners[index],
                "source_page": str(page_number),
                "parse_warning": None,
                "scan_doubt": _doubt(
                    name=names[index],
                    trade_type=trade_type,
                    amount=amount,
                    traded=day,
                    notified=notified[index],
                    filed=filed,
                ),
                "notified_date": notified[index].isoformat() if notified[index] else None,
            }
        )
    return rows


def _flag_lonely_old_dates(rows: list[dict[str, str | None]]) -> None:
    """Doubt a trade dated long before its notice, unless the filing is full of them.

    One misread digit in the year or month lands months away. A genuinely late
    filing is late on most of its rows, so there the gap is believable.
    """

    def is_old(row: dict[str, str | None]) -> bool:
        traded, notified = row["transaction_date"], row["notified_date"]
        if not traded or not notified:
            return False
        gap = date.fromisoformat(notified) - date.fromisoformat(traded)
        return gap > timedelta(days=_MAX_DAYS_BEFORE_NOTICE)

    old = [row for row in rows if is_old(row)]
    if len(old) * 3 >= len(rows):
        return
    for row in old:
        if row["scan_doubt"] in (None, NAME_DOUBT):
            row["scan_doubt"] = "transaction date is far from the notice date"


def parse_scanned_ptr(pdf_path: Path, *, filing_date: str | None = None) -> ScanResult:
    """Read every page of a scanned PTR. Raises OcrUnavailableError without Tesseract."""
    import pypdfium2

    configure_tesseract()
    filed = date.fromisoformat(filing_date) if filing_date else None
    pdf = pypdfium2.PdfDocument(str(pdf_path))
    try:
        page_count = len(pdf)
    finally:
        pdf.close()

    result = ScanResult(pages=page_count)
    for index in range(page_count):
        grid = find_grid(render_page(pdf_path, index))
        if grid is None:
            result.unread_pages.append(index + 1)
            continue
        result.rows.extend(parse_page(grid, index + 1, filed))
        if not result.rows and not result.nothing_to_report:
            names = read_names(grid, grid.match.layout.asset)
            result.nothing_to_report = any(_NOTHING_RE.search(n.text) for n in names)
    _flag_lonely_old_dates(result.rows)
    return result
