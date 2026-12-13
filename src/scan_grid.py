"""Find the ruled transaction table on a scanned House PTR page.

Paper PTRs print the amount nowhere: the filer puts an X in one of ten or
eleven columns. Plain OCR throws the column away, so the table has to be found
from its ruled lines first. This module knows about lines, cells and ink only;
what a column *means* is decided in :mod:`src.parse_ptr_scan`.

All sizes are in pixels at :data:`RENDER_DPI`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .scan_layouts import LayoutMatch, match_layout

RENDER_DPI = 300

# A transaction row has at least owner + asset + 3 types + 2 dates + 10 amounts.
MIN_COLUMNS = 17

_MIN_ROW_HEIGHT = 26
_MIN_COLUMN_WIDTH = 30
_LABEL_ROW_HEIGHT = 230
# Share of the row height a vertical rule must cover. The looser values are for
# faint scans; a page still has to match a known form, so they cannot invent one.
_RULE_COVERAGE = (0.85, 0.7, 0.5)


@dataclass(frozen=True)
class Band:
    """One table row: the space between two ruled horizontal lines."""

    top: int
    bottom: int

    @property
    def height(self) -> int:
        return self.bottom - self.top


@dataclass
class Grid:
    """Upright page image plus the column edges and row bands of its table."""

    gray: np.ndarray
    ink: np.ndarray  # bool, True where the scan is dark
    match: LayoutMatch
    bands: list[Band] = field(default_factory=list)

    @property
    def columns(self) -> list[int]:
        return self.match.columns


def render_page(pdf_path: Path, page_index: int, *, dpi: int = RENDER_DPI) -> np.ndarray:
    """Render one 0-based page to an 8-bit grayscale array."""
    import pypdfium2

    pdf = pypdfium2.PdfDocument(str(pdf_path))
    try:
        page = pdf[page_index]
        image = page.render(scale=dpi / 72).to_pil().convert("L")
        return np.asarray(image).copy()
    finally:
        pdf.close()


def _line_masks(ink: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Keep only long horizontal / vertical strokes (text and X marks vanish)."""
    import cv2

    source = ink.astype(np.uint8)
    # Close pinholes first: 1-bit scans break thin rules every few pixels.
    closed_h = cv2.morphologyEx(source, cv2.MORPH_CLOSE, np.ones((1, 9), np.uint8))
    closed_v = cv2.morphologyEx(source, cv2.MORPH_CLOSE, np.ones((9, 1), np.uint8))
    horizontal = cv2.morphologyEx(closed_h, cv2.MORPH_OPEN, np.ones((1, 120), np.uint8))
    vertical = cv2.morphologyEx(closed_v, cv2.MORPH_OPEN, np.ones((60, 1), np.uint8))
    return horizontal, vertical


def _skew_degrees(ink: np.ndarray) -> float:
    """Median tilt of the long horizontal rules, in degrees.

    Measured end to end on each rule. A Hough transform gives the same answer
    but takes over ten seconds a page.
    """
    import cv2

    horizontal, _ = _line_masks(ink)
    # A tilted rule is a staircase of short flat pieces: join the steps.
    joined = cv2.dilate(horizontal, np.ones((3, 25), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    angles = []
    for index in range(1, count):
        x, y, width, height, _ = stats[index]
        # Tall components are rules bridged by verticals; their ends mean nothing.
        if width < ink.shape[1] * 0.25 or height > width * 0.09:
            continue
        piece = labels[y : y + height, x : x + width] == index
        left = np.flatnonzero(piece[:, :40].any(axis=1)).mean()
        right = np.flatnonzero(piece[:, -40:].any(axis=1)).mean()
        angles.append(float(np.degrees(np.arctan2(right - left, width - 40))))
    return float(np.median(angles)) if angles else 0.0


def _deskew(gray: np.ndarray) -> np.ndarray:
    import cv2

    angle = _skew_degrees(gray < 128)
    if abs(angle) < 0.05:
        return gray
    height, width = gray.shape
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(gray, matrix, (width, height), flags=cv2.INTER_LINEAR, borderValue=255)


def _runs(flags: np.ndarray) -> list[tuple[int, int]]:
    """``(start, end)`` of each run of True values, end exclusive."""
    padded = np.concatenate(([False], flags, [False])).astype(np.int8)
    edges = np.flatnonzero(np.diff(padded))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist()))


def _horizontal_rules(horizontal: np.ndarray) -> list[tuple[int, int]]:
    """Rows of the page covered by a rule across most of the table width."""
    covered = np.flatnonzero(horizontal.any(axis=0))
    if covered.size == 0:
        return []
    # A slightly wavy rule spreads over neighbouring rows: pool 5 of them.
    import cv2

    pooled = cv2.dilate(horizontal, np.ones((5, 1), np.uint8))
    length = pooled.sum(axis=1)
    return _runs(length > horizontal.shape[1] * 0.5)


def _column_edges(
    vertical: np.ndarray, bands: list[Band], *, coverage_needed: float = _RULE_COVERAGE[0]
) -> list[int]:
    """x positions where a vertical rule runs the full height of the rows."""
    import cv2

    pooled = cv2.dilate(vertical, np.ones((1, 5), np.uint8))
    coverage = np.median(
        np.stack([pooled[b.top : b.bottom].mean(axis=0) for b in bands]), axis=0
    )
    edges: list[tuple[int, float]] = []
    # Checkbox outlines reach roughly 70% of the row height, real rules all of it.
    for start, end in _runs(coverage > coverage_needed):
        centre = (start + end) // 2
        strength = float(coverage[start:end].max())
        if edges and centre - edges[-1][0] < _MIN_COLUMN_WIDTH:
            if strength > edges[-1][1]:
                edges[-1] = (centre, strength)
            continue
        edges.append((centre, strength))
    return [x for x, _ in edges]


def _find_table(gray: np.ndarray) -> Grid | None:
    ink = gray < 128
    horizontal, vertical = _line_masks(ink)
    rules = _horizontal_rules(horizontal)
    bands = [
        Band(a_end, b_start)
        for (_, a_end), (b_start, _) in zip(rules, rules[1:])
        if b_start - a_end >= _MIN_ROW_HEIGHT
    ]
    if not bands:
        return None

    # Form headers, the title block and the footnote box have far fewer columns
    # than a transaction row, so group the bands by the columns they show alone.
    # There is no upper limit: checkbox sides and stacked letters add false
    # columns to a row, and matching a known form discards them.
    edges = [_column_edges(vertical, [band]) for band in bands]
    table = [(b, found) for b, found in zip(bands, edges) if len(found) - 1 >= MIN_COLUMNS - 3]
    rows = [band for band, _ in table if band.height < _LABEL_ROW_HEIGHT]
    if not rows:
        return None

    # The printed label row ("Purchase", "MM/DD/YY", "$1,001-$15,000"...) is tall
    # and clean, so it often shows the columns better than the rows do. A tall band
    # below the rows is not a label row but rows merged by a broken rule.
    labels = [
        (band, found)
        for band, found in table
        if band.height >= _LABEL_ROW_HEIGHT and band.bottom <= rows[-1].top
    ][:1]
    if labels:
        rows = [band for band in rows if band.top >= labels[0][0].bottom]

    match = None
    for needed in _RULE_COVERAGE:
        sources = [rows] + [[band] for band, _ in labels]
        found = [_column_edges(vertical, source, coverage_needed=needed) for source in sources]
        matches = [m for m in map(match_layout, found) if m is not None]
        if matches:
            match = min(matches, key=lambda m: m.penalty)
            break
    if match is None:
        return None

    # Keep every band inside the table, including rows whose own rules are faint.
    top, bottom = rows[0].top, table[-1][0].bottom
    inside = [b for b in bands if top <= b.top and b.bottom <= bottom]
    return Grid(
        gray=gray, ink=ink, match=match, bands=_split_merged_rows(inside, horizontal, match.columns)
    )


def _split_merged_rows(
    bands: list[Band], horizontal: np.ndarray, columns: list[int]
) -> list[Band]:
    """Cut a band that swallowed several rows because a rule between them broke."""
    import cv2

    if len(bands) < 3:
        return bands
    typical = float(np.median([b.height for b in bands]))
    left, right = max(0, columns[0]), columns[-1]
    result: list[Band] = []
    for band in bands:
        if band.height < typical * 1.6:
            result.append(band)
            continue
        inner = cv2.dilate(horizontal[band.top : band.bottom, left:right], np.ones((7, 1), np.uint8))
        cuts = _runs(inner.mean(axis=1) > 0.2)
        start = band.top
        for cut_start, cut_end in cuts:
            if band.top + cut_start - start >= _MIN_ROW_HEIGHT:
                result.append(Band(start, band.top + cut_start))
            start = band.top + cut_end
        if band.bottom - start >= _MIN_ROW_HEIGHT:
            result.append(Band(start, band.bottom))
    return result


def find_grid(gray: np.ndarray) -> Grid | None:
    """Turn the page upright and return its transaction table, or None.

    Every PTR table is printed on a landscape page. That has to settle the
    quarter turn, because a full page of 20 trades read sideways also looks like
    a table with 20 columns. Upside down, the columns match no known form.
    """
    if gray.shape[0] > gray.shape[1]:
        gray = np.rot90(gray)
    upright = _deskew(np.ascontiguousarray(gray))
    return _find_table(upright) or _find_table(np.ascontiguousarray(np.rot90(upright, 2)))


def cell_ink(grid: Grid, band: Band, column: int) -> float:
    """Share of dark pixels in the middle of a cell.

    Only the central part counts, so ruled lines and empty checkbox outlines
    score near zero while an X or a tick crosses it.
    """
    left, right = grid.columns[column], grid.columns[column + 1]
    width, height = right - left, band.height
    # Checkboxes and typed X marks are about as tall as wide, in wide cells too.
    half_w = min(width, height) * 0.22
    half_h = min(width, height) * 0.22
    cx, cy = (left + right) / 2, (band.top + band.bottom) / 2
    patch = grid.ink[
        int(cy - half_h) : int(cy + half_h) + 1, int(cx - half_w) : int(cx + half_w) + 1
    ]
    return float(patch.mean()) if patch.size else 0.0


def cell_blob(grid: Grid, band: Band, column: int) -> int:
    """Size in pixels of the biggest mark anywhere in a cell, 0 when empty.

    For tables without checkboxes, where a small typed "x" sits on the bottom
    line of the cell instead of its centre. Specks and leftovers of the ruled
    lines are thin in at least one direction, so the shorter side is returned.
    """
    import cv2

    inset = 7
    patch = grid.ink[
        band.top + 3 : band.bottom - 2,
        grid.columns[column] + inset : grid.columns[column + 1] - inset,
    ]
    if patch.size == 0:
        return 0
    joined = cv2.morphologyEx(patch.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    count, _, stats, _ = cv2.connectedComponentsWithStats(joined, connectivity=8)
    return max((int(min(stats[i][2], stats[i][3])) for i in range(1, count)), default=0)
