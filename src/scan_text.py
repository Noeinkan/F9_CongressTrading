"""Read the typed text in the cells of a scanned PTR table, on this machine.

Two free readers with opposite strengths: RapidOCR reads small blurry print and
digits far better (25 of 27 dates on a McCaul page where Tesseract got 12), while
Tesseract keeps the spaces between words. Dates and owners come from RapidOCR;
names are read by both, and agreement is what makes a name trustworthy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

import numpy as np

from .ocr_pdf import OcrUnavailableError
from .scan_grid import Band, Grid
from .utils import normalize_whitespace

_PADDING = 22
_SURE = 0.93  # RapidOCR score that stands without a second opinion
_READABLE = 0.75
_AGREE = 80.0  # similarity, 0-100, ignoring spaces and punctuation
_MIN_DATE_SCORE = 0.80

_DATE_RE = re.compile(r"^(\d{1,2})[/\-.|]+(\d{1,2})[/\-.|]+(\d{4}|\d{2})$")
# Handwritten slashes come back as the digit 1: "12119125" is 12/19/25.
_SLASH_AS_ONE_RE = re.compile(r"^([01]\d)[1/|]([0-3]\d)[1/|](\d{2})$")
_LOOKALIKES = str.maketrans({"B": "8", "S": "5", "O": "0", "o": "0", "I": "1", "l": "1", "Z": "2"})


@dataclass(frozen=True)
class CellText:
    text: str
    trusted: bool


@lru_cache(maxsize=1)
def _recognizer():
    try:
        import logging

        from rapidocr import RapidOCR

        engine = RapidOCR(
            params={
                "Global.log_level": "warning",
                "EngineConfig.onnxruntime.intra_op_num_threads": 1,
            }
        )
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
        return engine
    except Exception as exc:
        raise OcrUnavailableError(f"RapidOCR is not usable: {exc}") from exc


def _recognise(image: np.ndarray) -> tuple[str, float]:
    padded = np.pad(image, 6, constant_values=255)
    result = _recognizer()(
        np.dstack([padded] * 3), use_det=False, use_cls=False, use_rec=True
    )
    if not result.txts:
        return "", 0.0
    return str(result.txts[0]).strip(), float(result.scores[0])


def _cell(grid: Grid, band: Band, column: int) -> np.ndarray:
    """Cell image without the leftovers of the ruled lines around it."""
    left, right = max(0, grid.columns[column] + 3), grid.columns[column + 1] - 2
    image = grid.gray[band.top + 1 : band.bottom, left:right].copy()
    dark = image < 128
    full_height = np.flatnonzero(dark.mean(axis=0) > 0.75)
    for x in full_height:
        if x < 16 or x >= image.shape[1] - 16:
            # Everything between the cell edge and the rule is rule, too.
            if x < 16:
                image[:, : x + 2] = 255
            else:
                image[:, x - 1 :] = 255
    return image


def _is_blank(image: np.ndarray) -> bool:
    return image.size == 0 or int((image < 128).sum()) < 25


def _text_lines(image: np.ndarray) -> list[np.ndarray]:
    """Split a cell holding a wrapped name into its printed lines."""
    rows = (image < 128).sum(axis=1) > 0
    lines, start = [], None
    for y, inked in enumerate([*rows, False]):
        if inked and start is None:
            start = y
        elif not inked and start is not None:
            if y - start >= 10:
                lines.append(image[max(0, start - 3) : y + 3])
            start = None
    return lines


# --------------------------------------------------------------------------- #
# Dates and owners
# --------------------------------------------------------------------------- #
def to_date(text: str) -> date | None:
    compact = text.replace(" ", "").translate(_LOOKALIKES)
    match = _DATE_RE.match(compact) or _SLASH_AS_ONE_RE.match(compact)
    if not match:
        return None
    month, day, year = (int(part) for part in match.groups())
    if year < 100:
        year += 2000
    if not 2008 <= year <= date.today().year:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _text_box(image: np.ndarray) -> np.ndarray:
    """Crop to the typed text: the reader scales by height, so white space costs detail."""
    lines = _text_lines(image)
    if len(lines) == 1:
        image = lines[0]
    columns = np.flatnonzero((image < 128).sum(axis=0) > 1)
    if columns.size == 0:
        return image
    return image[:, max(0, columns[0] - 4) : columns[-1] + 5]


def _read_date(image: np.ndarray) -> date | None:
    """A date that at least two different renderings of the cell agree on.

    One misread digit still makes a valid date, so a single reading proves little.
    """
    import cv2

    tight = _text_box(image)
    seen: list[date] = []
    for variant in (
        lambda: tight,
        lambda: cv2.GaussianBlur(cv2.resize(tight, None, fx=1.6, fy=1.6), (0, 0), 1.2),
        lambda: image,
        lambda: cv2.GaussianBlur(tight, (0, 0), 1.0),
    ):
        text, score = _recognise(variant())
        found = to_date(text) if score >= _MIN_DATE_SCORE else None
        if found is not None:
            if found in seen:
                return found
            seen.append(found)
    return None


def read_dates(grid: Grid, column: int) -> list[date | None]:
    images = (_cell(grid, band, column) for band in grid.bands)
    return [None if _is_blank(image) else _read_date(image) for image in images]


def to_owner(text: str) -> str | None:
    """SP / DC / JT with the usual confusions (5P, 0C, IT); None when unsure."""
    letters = re.sub(r"[^A-Z0-9]", "", text.upper())
    if letters.endswith("P") or letters.startswith(("SP", "5P")):
        return "spouse"
    if letters.endswith("C"):
        return "dependent"
    if letters.endswith("T"):
        return "joint"
    return None


def read_owners(grid: Grid, column: int) -> list[str | None]:
    owners = []
    for band in grid.bands:
        image = _cell(grid, band, column)
        owners.append(None if _is_blank(image) else to_owner(_recognise(_text_box(image))[0]))
    return owners


# --------------------------------------------------------------------------- #
# Names
# --------------------------------------------------------------------------- #
def read_names(grid: Grid, column: int) -> list[CellText]:
    cells = [_cell(grid, band, column) for band in grid.bands]
    spaced = _tesseract_rows(cells)
    names = []
    for cell, with_spaces in zip(cells, spaced):
        pieces = [_recognise(line) for line in _text_lines(cell)]
        pieces = [(text, score) for text, score in pieces if text]
        if not pieces:
            names.append(CellText("", False))
            continue
        names.append(
            combine_readings(
                " ".join(text for text, _ in pieces),
                min(score for _, score in pieces),
                with_spaces,
            )
        )
    return names


def combine_readings(sharp: str, score: float, spaced: str) -> CellText:
    """Merge the RapidOCR text (right letters) with Tesseract's (right spaces)."""
    from rapidfuzz import fuzz

    sharp, spaced = _clean(sharp), _clean(spaced)
    agreement = fuzz.ratio(_letters(sharp), _letters(spaced)) if spaced else 0.0
    text = _respace(sharp, spaced) if agreement >= _AGREE else sharp
    trusted = score >= _SURE or (score >= _READABLE and agreement >= _AGREE)
    return CellText(text, trusted)


def _letters(text: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _respace(sharp: str, spaced: str) -> str:
    """Put the word breaks of ``spaced`` into ``sharp``, letters unchanged."""
    from rapidfuzz.distance import Levenshtein

    bare = sharp.replace(" ", "")
    other = spaced.replace(" ", "")
    breaks, count = set(), 0
    for word in spaced.split():
        count += len(word)
        breaks.add(count)
    cut = {i for i, _ in _breaks_of(sharp)}
    for op in Levenshtein.opcodes(other, bare):
        for position in breaks:
            if op.tag == "equal" and op.src_start < position <= op.src_end:
                cut.add(op.dest_start + position - op.src_start)
    return normalize_whitespace(
        "".join(char + (" " if i + 1 in cut else "") for i, char in enumerate(bare))
    )


def _breaks_of(text: str) -> list[tuple[int, str]]:
    count, result = 0, []
    for word in text.split():
        count += len(word)
        result.append((count, word))
    return result


def _clean(text: str) -> str:
    text = re.sub(r"[|_\[\]{}�]", " ", text)
    # Leftovers of the column rules read as lone "1", "11", "I" or "l" around the name.
    text = normalize_whitespace(text)
    text = re.sub(r"^(?:(?:[1!i\-]{1,20}|[Il])\s+)+(?=\S{2})", "", text)
    text = re.sub(r"(?<=\S{2})(?:\s+1{1,2})+$", "", text)
    return text.strip(" .,:;-~'\"")


def _tesseract_rows(cells: list[np.ndarray]) -> list[str]:
    """OCR all cells in one pass, stacked with white space between them."""
    import pytesseract

    width = max(cell.shape[1] for cell in cells)
    gap = np.full((_PADDING, width), 255, np.uint8)
    pieces, spans, y = [gap], [], _PADDING
    for cell in cells:
        pieces += [np.pad(cell, ((0, 0), (0, width - cell.shape[1])), constant_values=255), gap]
        spans.append((y - _PADDING // 2, y + cell.shape[0] + _PADDING // 2))
        y += cell.shape[0] + _PADDING
    strip = np.pad(np.vstack(pieces), ((0, 0), (20, 20)), constant_values=255)
    data = pytesseract.image_to_data(
        strip, config="--dpi 300 --psm 6", output_type=pytesseract.Output.DICT
    )
    words: list[list[str]] = [[] for _ in cells]
    for i, word in enumerate(data["text"]):
        if not word.strip() or float(data["conf"][i]) < 0:
            continue
        middle = data["top"][i] + data["height"][i] / 2
        for index, (top, bottom) in enumerate(spans):
            if top <= middle < bottom:
                words[index].append(word.strip())
                break
    return [" ".join(row) for row in words]
