"""Reading of scanned House PTRs: table, marks, text rules. No OCR engine needed."""
from __future__ import annotations

from datetime import date

import numpy as np
import pytest

from src import parse_ptr_scan as reader
from src.scan_grid import Band, find_grid
from src.scan_layouts import AMOUNTS, LAYOUTS, match_layout
from src.scan_text import CellText, _clean, combine_readings, to_date, to_owner

OFFICIAL = next(layout for layout in LAYOUTS if layout.name == "official-2023")
LEFT, WIDTH, ROW = 120, 3000, 70


def _edges(layout, left=LEFT, width=WIDTH) -> list[int]:
    return [round(left + edge * width) for edge in layout.edges]


def _draw(rows: list[tuple[int, ...]], *, lost_rule: int | None = None) -> np.ndarray:
    """A landscape page with the official table; each row lists its ticked columns."""
    page = np.full((2550, 3300), 255, np.uint8)
    xs = _edges(OFFICIAL)
    top, label = 300, 300
    bottom = top + label + ROW * len(rows)
    for y in [top, *(top + label + ROW * i for i in range(len(rows) + 1))]:
        page[y : y + 4, xs[0] : xs[-1] + 4] = 0
    for index, x in enumerate(xs):
        if index != lost_rule:
            page[top : bottom + 4, x : x + 4] = 0
    for number, ticked in enumerate(rows):
        cy = top + label + ROW * number + ROW // 2 + 2
        for column in ticked:
            cx = (xs[column] + xs[column + 1]) // 2 + 2
            for step in range(-16, 17):
                for side in (step, -step):
                    page[cy + step - 2 : cy + step + 3, cx + side - 2 : cx + side + 3] = 0
    return page


@pytest.mark.parametrize("layout", LAYOUTS, ids=lambda layout: layout.name)
def test_every_known_form_recognises_itself(layout):
    match = match_layout(_edges(layout))
    assert match is not None
    assert (match.layout.name, match.penalty) == (layout.name, 0)
    assert len(match.columns) == len(layout.widths) + 1


def test_unknown_form_is_refused():
    assert match_layout([round(100 + i * 2900 / 19) for i in range(20)]) is None


ROWS = [
    (OFFICIAL.first_type, OFFICIAL.first_amount),  # purchase, first amount
    (OFFICIAL.first_type + 1, OFFICIAL.first_amount + 4),  # sale, fifth amount
    (OFFICIAL.first_type + 2, OFFICIAL.first_amount + 9),  # partial sale, tenth amount
    (OFFICIAL.first_type, OFFICIAL.first_type + 1, OFFICIAL.first_amount),  # two types
    (OFFICIAL.first_type,),  # no amount
]
EXPECTED = [
    ("P", AMOUNTS[0]),
    ("S", AMOUNTS[4]),
    ("S (partial)", AMOUNTS[9]),
    (None, AMOUNTS[0]),
    ("P", None),
]


def _marks(page: np.ndarray) -> list[tuple[str | None, str | None]]:
    grid = find_grid(page)
    assert grid is not None
    assert grid.match.layout.name == "official-2023"
    result = []
    for band in grid.bands:
        if band.height > 100:  # the label row
            continue
        types, amounts = reader._row_marks(grid, band)
        result.append((reader._trade_type(grid.match.layout.types, types), reader._amount(amounts)))
    return result


def test_marks_are_read_from_the_drawn_table():
    assert _marks(_draw(ROWS)) == EXPECTED


def test_lost_rule_does_not_shift_the_amounts():
    assert _marks(_draw(ROWS, lost_rule=OFFICIAL.first_amount + 2)) == EXPECTED


@pytest.mark.parametrize("turns", [1, 2, 3])
def test_page_scanned_sideways_or_upside_down(turns):
    page = np.ascontiguousarray(np.rot90(_draw(ROWS), turns))
    grid = find_grid(page)
    # Sideways, either landscape turn may come first; the known form settles it.
    assert grid is not None
    assert _marks(page) == EXPECTED


def test_page_without_a_table():
    assert find_grid(np.full((2550, 3300), 255, np.uint8)) is None


def test_second_amount_mark_is_ambiguous_except_column_k():
    assert reader._amount([2, 3]) is None
    assert reader._amount([2, 10]) == AMOUNTS[2]
    assert reader._amount([10]) == AMOUNTS[10]


def test_partial_flag_column_of_the_broker_form():
    types = ("P", "S", "E", "gain>200", "partial")
    assert reader._trade_type(types, [1, 3]) == "S"
    assert reader._trade_type(types, [1, 3, 4]) == "S (partial)"
    assert reader._trade_type(types, [3]) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("08/26/2025", date(2025, 8, 26)),
        ("8/6/25", date(2025, 8, 6)),
        ("12119125", date(2025, 12, 19)),
        ("O8/2B/25", date(2025, 8, 28)),
        ("13/01/2025", None),
        ("02/30/2025", None),
        ("various", None),
        ("", None),
    ],
)
def test_to_date(text, expected):
    assert to_date(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"), [("SP", "spouse"), ("5P", "spouse"), ("DC", "dependent"), ("JT", "joint")]
)
def test_to_owner(text, expected):
    assert to_owner(text) == expected


def test_two_readings_that_agree_are_trusted_and_respaced():
    result = combine_readings("BANKOFAMERICACORP", 0.80, "BANK OF AMERICA C0RP")
    assert result == CellText("BANK OF AMERICA CORP", True)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("11 1 BROADCOM INC", "BROADCOM INC"),
        ("i------------1 1 T-MOBILE US", "T-MOBILE US"),
        ("Johnson City TN 5% 1", "Johnson City TN 5%"),
        ("IL ST GO 5%", "IL ST GO 5%"),
        ("3M COMPANY", "3M COMPANY"),
    ],
)
def test_leftovers_of_the_ruled_lines_are_removed(text, expected):
    assert _clean(text) == expected


def test_two_readings_that_disagree_need_a_high_score():
    assert combine_readings("XQZTR LLAP", 0.60, "APPLE INC").trusted is False


GOOD = dict(
    name=CellText("APPLE INC", True),
    trade_type="P",
    amount=AMOUNTS[0],
    traded=date(2025, 8, 1),
    notified=date(2025, 8, 20),
    filed=date(2025, 9, 1),
)


def test_clean_row_has_no_doubt():
    assert reader._doubt(**GOOD) is None


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"name": CellText("APPLE INC", False)}, "asset name"),
        ({"trade_type": None}, "buy/sell"),
        ({"amount": None}, "amount"),
        ({"traded": None}, "date unreadable"),
        ({"traded": date(2025, 8, 25)}, "later than"),
        ({"traded": date(2025, 9, 5), "notified": None}, "later than"),
    ],
)
def test_each_failed_check_gives_its_reason(change, reason):
    assert reason in (reader._doubt(**{**GOOD, **change}) or "")


def _dated(traded: str, notified: str) -> dict:
    return {"transaction_date": traded, "notified_date": notified, "scan_doubt": None}


def test_one_old_date_among_recent_ones_is_doubted():
    rows = [_dated("2025-08-01", "2025-08-20") for _ in range(9)] + [_dated("2024-08-01", "2025-08-20")]
    reader._flag_lonely_old_dates(rows)
    assert [bool(row["scan_doubt"]) for row in rows] == [False] * 9 + [True]


def test_a_filing_late_on_every_row_is_believed():
    rows = [_dated("2021-08-01", "2024-08-20") for _ in range(5)]
    reader._flag_lonely_old_dates(rows)
    assert not any(row["scan_doubt"] for row in rows)


def test_band_height():
    assert Band(10, 80).height == 70
