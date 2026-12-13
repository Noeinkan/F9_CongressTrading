"""Printed layouts of the House paper PTR and how to recognise them.

Filers use a handful of forms. Knowing the exact column proportions of each one
is what makes the amount trustworthy: if the scan loses a single ruled line,
counting columns would shift every amount by one bucket without any sign of it.
Matching against a known form puts the lost line back, and a page that matches
no form is reported as unread instead of guessed.

To support a new form, add its column widths (any unit, left to right).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import cached_property

PURCHASE, SALE, SALE_PARTIAL, EXCHANGE = "P", "S", "S (partial)", "E"
# Columns printed among the trade types that only qualify the sale.
CAPITAL_GAIN, PARTIAL_FLAG = "gain>200", "partial"

OFFICIAL_3 = (PURCHASE, SALE, EXCHANGE)
OFFICIAL_4 = (PURCHASE, SALE, SALE_PARTIAL, EXCHANGE)
BROKER_5 = (PURCHASE, SALE, EXCHANGE, CAPITAL_GAIN, PARTIAL_FLAG)

# Column K ("spouse or dependent asset over $1,000,000") has no upper bound.
AMOUNTS = (
    "$1,001 - $15,000",
    "$15,001 - $50,000",
    "$50,001 - $100,000",
    "$100,001 - $250,000",
    "$250,001 - $500,000",
    "$500,001 - $1,000,000",
    "$1,000,001 - $5,000,000",
    "$5,000,001 - $25,000,000",
    "$25,000,001 - $50,000,000",
    "Over $50,000,000",
    "Over $1,000,000",
)


@dataclass(frozen=True)
class Layout:
    name: str
    types: tuple[str, ...]
    widths: tuple[float, ...]
    owner: int = 0  # index of the SP/DC/JT column; the asset is the next one

    @property
    def has_checkboxes(self) -> bool:
        """The official form prints (or leaves room for) a box in every mark cell."""
        return self.name.startswith("official")

    @property
    def asset(self) -> int:
        return self.owner + 1

    @property
    def first_type(self) -> int:
        return self.asset + 1

    @property
    def date(self) -> int:
        return self.first_type + len(self.types)

    @property
    def notified(self) -> int:
        return self.date + 1

    @property
    def first_amount(self) -> int:
        return self.notified + 1

    @property
    def amount_count(self) -> int:
        return len(self.widths) - self.first_amount

    @cached_property
    def edges(self) -> tuple[float, ...]:
        """Column edges as fractions of the table width, 0 to 1."""
        total = sum(self.widths)
        edges, position = [0.0], 0.0
        for width in self.widths:
            position += width
            edges.append(position / total)
        return tuple(edges)


@dataclass(frozen=True)
class LayoutMatch:
    layout: Layout
    columns: list[int]
    restored: int  # ruled lines the scan lost and the form put back
    penalty: int = 0  # lost and surplus lines together; 0 is a perfect match


# Widths per thousand of the table, median over the 2023-2026 filings.
LAYOUTS: tuple[Layout, ...] = (
    Layout("official-2023", OFFICIAL_4, (
        29.4, 221.7, 39.1, 39.2, 39, 42.7, 103.7, 96.9, 34.2, 35.7,
        35.6, 35.6, 35.5, 35.2, 35.3, 35.3, 35.3, 35.3, 35.3,
    )),
    Layout("official-2020", OFFICIAL_4, (
        32.8, 221.8, 35.5, 34.4, 34.4, 34.1, 67.8, 78.6, 41.9, 41.9,
        42.4, 41.7, 41.9, 41.8, 41.7, 41.8, 42, 42, 41.5,
    )),
    Layout("official-2015", OFFICIAL_3, (
        33, 257.5, 34.6, 34.5, 34.1, 67.8, 78.3, 42.3, 41.9, 42,
        42, 41.9, 42, 41.8, 41.3, 41.7, 41.7, 41.7,
    )),
    Layout("official-2012", OFFICIAL_3, (
        56.4, 310, 28.6, 28.5, 28.5, 74.3, 74.4, 40, 40.1, 39.8,
        39.8, 39.9, 39.9, 39.9, 40, 40.1, 39.9,
    )),
    Layout("schedule-a", OFFICIAL_3, (
        63.1, 452.2, 24.1, 22.5, 26.8, 89.3, 76.2, 22.3, 22.3, 22.2,
        22.3, 22.3, 22.3, 22.4, 22.3, 22.3, 22.5, 22.4,
    )),
    Layout("schedule-b", OFFICIAL_3, (
        56, 516.7, 21.4, 19.7, 23.8, 78.3, 67.1, 19.7, 19.7, 19.7,
        19.7, 19.5, 19.6, 20, 19.8, 19.8, 19.7, 19.8,
    )),
    Layout("schedule-c", OFFICIAL_3, (
        61.2, 472.9, 23.2, 21.6, 26.1, 85.5, 72.9, 21.4, 21.4, 21.5,
        21.6, 21.4, 21.4, 21.7, 21.5, 21.5, 21.8, 21.5,
    )),
    Layout("broker-a", BROKER_5, (
        43.2, 200.4, 36.1, 21.6, 37.5, 37.4, 46.3, 63.6, 63.6, 41.2,
        41.1, 35.5, 34.6, 34.7, 40.6, 39.8, 45.5, 46.2, 44.8, 46.2,
    )),
    Layout("broker-b", BROKER_5, (
        39.4, 182.9, 33, 19.4, 34.2, 34.3, 42.6, 59.7, 58.9, 37.3,
        37.8, 32.4, 31.7, 32, 37.5, 36.6, 41.8, 77.4, 40.9, 90.1,
    )),
    Layout("broker-c", BROKER_5, (
        34.9, 271.3, 37, 31.4, 40.1, 40.8, 41, 45.6, 54.9, 29.2,
        28.4, 33.3, 32.9, 32.8, 38.1, 38, 43.1, 43, 41.3, 42.9,
    )),
    Layout("broker-d", BROKER_5, (
        20.8, 293, 33.8, 33.7, 33.5, 33.4, 33.6, 54.3, 54.7, 37.9,
        37.6, 37.7, 37.4, 37.4, 37.6, 36.6, 36.2, 36.9, 37, 36.9,
    )),
    Layout("broker-e", BROKER_5, (
        41.6, 200.6, 44.1, 28.4, 35.9, 35.8, 40.6, 76.4, 84.1, 30.1,
        28.6, 34.1, 33.4, 33, 39.2, 38, 44.1, 44.4, 43.1, 44.3,
    )),
    Layout("broker-f", BROKER_5, (
        32.7, 255.8, 35, 29.3, 38.2, 38.4, 38.4, 48.5, 51.8, 28,
        27, 31.4, 30.4, 30.7, 36.1, 35.2, 40.7, 40.4, 39, 93,
    )),
    Layout("broker-g", BROKER_5, (
        29.8, 354.8, 31.8, 27, 35.2, 35.1, 34.9, 50.8, 50.7, 25.8,
        24.3, 28.9, 28.1, 28.3, 33.4, 32.9, 37.5, 37.2, 36, 37.6,
    )),
    Layout("broker-h", BROKER_5, (
        37.8, 207.5, 37, 21.8, 38.6, 38.9, 47.8, 52.7, 54.5, 42,
        42.7, 36.5, 35.5, 35.5, 42.7, 41, 46.8, 47.1, 46.1, 47.4,
    )),
    Layout("trust-accounts", OFFICIAL_4, (
        294.6, 30.6, 264, 21, 20.8, 21.1, 21, 47.1, 43.6, 21.1,
        20.7, 21, 20.8, 20.8, 20.8, 20.9, 20.8, 20.9, 20.8, 27.8,
    ), owner=1),
)

_TOLERANCE = 0.006  # of the table width, about half the narrowest column's gap
_MAX_RESTORED = 3


def match_layout(found: list[int]) -> LayoutMatch | None:
    """Best known form for the vertical rules found on a page, or None."""
    best: tuple[int, float, LayoutMatch] | None = None
    if len(found) < 12:
        return None
    for layout in LAYOUTS:
        edges = layout.edges
        # The outer rules are the ones most often cropped or doubled by a scan
        # shadow, so try the neighbours as anchors too.
        for first in (0, 1):
            for last in (len(edges) - 1, len(edges) - 2):
                for left in found[:2]:
                    for right in found[-3:]:
                        scale = (right - left) / (edges[last] - edges[first])
                        origin = left - edges[first] * scale
                        expected = [origin + e * scale for e in edges]
                        misses = 0
                        error = 0.0
                        columns: list[int] = []
                        for x in expected:
                            nearest = min(found, key=lambda f: abs(f - x))
                            gap = abs(nearest - x)
                            if gap <= _TOLERANCE * scale:
                                columns.append(nearest)
                                error += gap / scale
                            else:
                                columns.append(round(x))
                                misses += 1
                        extra = len(set(found) - set(columns))
                        if misses > _MAX_RESTORED or min(columns) < -5:
                            continue
                        key = (2 * misses + extra, error)
                        if best is None or key < best[:2]:
                            best = (*key, LayoutMatch(layout, columns, misses, key[0]))
    if best is None or best[0] > 9:
        return None
    return best[2]
