"""How many politicians "stand out" after disclosure, against what luck alone gives.

Written every night to ``data/db/after_disclosure_everyone.json`` for the card on
the Members page. Counting everybody takes too long for a page, and a count typed
into the page would be out of date with the next filing.

Luck is imitated with random numbers in place of the results, for as many filing
days as each real result has. Real results move together, so the true range is a
little wider: on 30 Dec 2026 flipped signs, other shares on the same dates and other
dates for the same shares gave from 2 to 15 (docs/diary.md).
"""
from __future__ import annotations

import json
import os
from collections import Counter
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .api import _after_disclosure as ad
from .api._behaviour_backtest import Bars

_DRAWS = 2000


def _chance_to_stand_out(days: int, lag: int, rng: np.random.Generator) -> float:
    """How often random results of this many filing days pass :mod:`ad`'s test."""
    x = rng.normal(size=(_DRAWS, days))
    e = x - x.mean(axis=1, keepdims=True)
    var = (e * e).sum(axis=1) / days
    for k in range(1, lag + 1):
        var += 2 * (1 - k / (lag + 1)) * (e[:, k:] * e[:, :-k]).sum(axis=1) / days
    t = x.mean(axis=1) / np.sqrt(np.maximum(var, 1e-12) / (days - 1))
    half = days // 2
    return float(((t >= ad.CLEAR_T) & (x[:, :half].mean(axis=1) > 0) & (x[:, half:].mean(axis=1) > 0)).mean())


def luck_range(tries: Counter[tuple[int, int]], *, seed: int = 1) -> tuple[int, int]:
    """Fewest and most lucky passes in 9 cases out of 10, for ``{(filing days, lag): results}``."""
    rng = np.random.default_rng(seed)
    passes = np.zeros(_DRAWS, dtype=int)
    for (days, lag), count in sorted(tries.items()):
        passes += rng.binomial(count, _chance_to_stand_out(days, lag, rng), size=_DRAWS)
    low, high = np.percentile(passes, [5, 95])
    return int(low), int(high)


def count_everyone(
    frame: pd.DataFrame, *, closes_loader: Callable[[list[str]], Bars] | None = None, today: date | None = None
) -> dict[str, Any]:
    shares, _ = ad.with_moves(ad.disclosed_shares(frame), closes_loader)
    tries: Counter[tuple[int, int]] = Counter()
    people, stand_out = set(), 0
    for member, own in shares.groupby("member", observed=True) if not shares.empty else ():
        for row in ad.results(own):
            for side in ("purchases", "sales"):
                if row[side]["verdict"] == ad.TOO_FEW:
                    continue
                people.add(member)
                tries[(row[side]["filing_days"], ad.lag_for(row["days"]))] += 1
                stand_out += row[side]["verdict"] == ad.CLEAR
    low, high = luck_range(tries)
    return {
        "as_of": (today or date.today()).isoformat(),
        "people": len(people),
        "results": sum(tries.values()),
        "stand_out": stand_out,
        "luck_low": low,
        "luck_high": high,
    }


def export_after_disclosure(path: Path | None = None) -> str:
    """Write the count; nothing is written when no result can be judged (no prices)."""
    from .api import repository

    target = path or ad.EVERYONE_PATH
    frame, _source = repository.load_transactions()
    data = count_everyone(frame)
    if not data["results"]:
        raise RuntimeError("no result to judge: are the share prices there?")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(tmp, 0o644)
    os.replace(tmp, target)
    return (
        f"{data['stand_out']} of {data['results']} results stand out, "
        f"luck gives {data['luck_low']} to {data['luck_high']} -> {target.name}"
    )
