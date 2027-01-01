"""Whose prices a share gets (scripts/house_history_cases.py)."""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from house_history_cases import passed_on, same_company, worst_day  # noqa: E402


@pytest.mark.parametrize(("symbol", "asset", "filed", "whose"), [
    ("DD", "E.I. du Pont de Nemours and Company (DD) [ST]", "2015-01-07", "DD-201708"),
    ("DD", "DuPont de Nemours, Inc. (DD) [ST]", "2020-01-07", None),
    ("JCI", "Johnson Controls, Inc. (JCI)", "2015-01-07", "JCI-201609"),
    ("JCI", "Johnson Controls International plc Ordinary Share (JCI)", "2018-01-07", None),
    ("CB", "D/B/A Chubb Limited New (CB)", "2016-04-27", None),
    ("AGN", "Allergan plc Ordinary Shares (AGN)", "2016-04-27", None),
    ("WTW", "Weight Watchers International Inc (WTW)", "2018-11-08", ""),
    ("COHR", "Coherent Corp. (COHR)", "2023-11-08", None), ("COHR", "Coherent, Inc. (COHR)", "2018-11-08", ""),
    ("LB", "LandBridge Company LLC Class A Shares", "2025-10-08", "y:LB"), ("LB", "L Brands, Inc. (LB)", "2018-10-08", None),
    ("MTCH", "Match Group, Inc. (MTCH)", "2018-10-02", ""), ("MTCH", "Match Group, Inc. (MTCH)", "2021-10-02", None),
])
def test_a_symbol_that_changed_hands_gets_the_right_company(symbol, asset, filed, whose):
    assert passed_on(symbol, asset, filed) == whose


def test_names_and_one_wrong_day():
    assert same_company("JPMORGAN CHASE & CO (JPM)", "JP Morgan Chase") and not same_company("Meridian Bioscience Inc. (VIVO)", "VivoPower PLC")
    days = pd.bdate_range("2016-01-01", periods=200)
    a = pd.Series(range(100, 300), index=days, dtype=float)
    b = a.copy()
    b.iloc[120:] *= 1.5
    assert worst_day(a, a * 3, "2016-06-01") < 1e-9 and worst_day(a, b, "2016-06-01") > 0.4
    assert worst_day(a, b, "2015-02-01") == 0.0  # the wrong day is out of reach
