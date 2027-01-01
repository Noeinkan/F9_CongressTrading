"""Can a model learn from what Congress discloses? The experiment of docs/disclosure-model-plan.md.

Everything here was fixed before the first score. One row is a case: one share, disclosed by one person on one filing day,
purchases and sales apart (src/disclosure_cases.py). The steps, in the order of the equations on the study's page:

  market()      closes on one calendar, and for each day the members of the S&P 500 with their beta and volatility
  results()     y: the share's 60-day return minus that of its 20 lookalikes. None for the locked years
  Table         the inputs known on the filing day
  forecasts()   each year's forecasts, taught only on cases already closed
  months()      S: what each month earned
  t_of()        t, allowing for 60-day results that overlap
Only numpy, pandas and scikit-learn: it runs in the lab's container, not in the site.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

HOLD_DAYS, NEAR_DAYS, LOOKALIKES = 60, 7, 20
WINDOW, MIN_WINDOW, MONTH = 252, 126, 21
LOCKED = (pd.Timestamp("2021-01-01"), pd.Timestamp("2023-12-31"))
SCORED_YEARS = ((2018, 2019, 2020), (2024, 2025, 2026))
#: 2017 and 2023 are forecast only to give the first scored year its cutoff. 2023's results are never worked out.
FORECAST_YEARS = (2017, 2018, 2019, 2020, 2023, 2024, 2025, 2026)
EMBARGO = pd.Timedelta(days=5)
RIDGE = 100.0
TREES: dict[str, Any] = {"max_iter": 200, "learning_rate": 0.05, "max_depth": 3, "min_samples_leaf": 500, "l2_regularization": 1.0,
                         "early_stopping": False, "random_state": 20261230}
COST = {"buy": 0.004, "sell": 0.0}
SIGN = {"buy": 1.0, "sell": -1.0}
CONGRESS = ("amount", "habit", "delay", "first", "busy", "record", "same_side", "other_side", "in_filing")
PRICES = ("gone", "rise12", "rise1", "beta", "vol")
INPUTS = CONGRESS + PRICES
TRIES = (("line", "buy"), ("trees", "buy"), ("line", "sell"), ("trees", "sell"))
NAMES = {("line", "buy"): "Straight line, purchases", ("trees", "buy"): "Trees, purchases",
         ("line", "sell"): "Straight line, sales", ("trees", "sell"): "Trees, sales"}
T_NEEDED, T_CONTROL, NW_MONTHS = 3.0, 2.0, 2


# ------------------------------------------------------------ the market --
@dataclass
class Market:
    """One stretch of days. ``filled`` repeats the last price of a share that stopped trading."""

    closes: pd.DataFrame   # sessions x series, NaN where there was no trade
    members: pd.DataFrame  # sessions x series, True while in the S&P 500
    beta: pd.DataFrame
    vol: pd.DataFrame

    def __post_init__(self) -> None:
        self.days = self.closes.index
        self.filled = self.closes.ffill()
        self.column = {name: i for i, name in enumerate(self.closes.columns)}


def beta_and_vol(closes: pd.DataFrame, spy: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Against SPY over the last ``WINDOW`` sessions, that day included; NaN under ``MIN_WINDOW`` returns."""
    r = closes.pct_change(fill_method=None)
    m = pd.DataFrame({c: spy.pct_change(fill_method=None) for c in r.columns}).where(r.notna())
    roll = {"window": WINDOW, "min_periods": MIN_WINDOW}
    mean_r, mean_m = r.rolling(**roll).mean(), m.rolling(**roll).mean()
    cov = (r * m).rolling(**roll).mean() - mean_r * mean_m
    var = (m * m).rolling(**roll).mean() - mean_m**2
    return cov / var, r.rolling(**roll).std()


def market(closes: pd.DataFrame, members: pd.DataFrame, spy: pd.Series) -> Market:
    beta, vol = beta_and_vol(closes, spy)
    return Market(closes, members.reindex(index=closes.index, columns=closes.columns, fill_value=False), beta, vol)


# ------------------------------------------------------------ the result --
def company(name: str) -> str:
    """"BRK-B" and "BRK.B", "CELG-201911" and "CELG" are one share. "y:" marks a series from Yahoo."""
    name = name.removeprefix("y:")
    head, _, tail = name.rpartition("-")
    return (head if head and tail.isdigit() and len(tail) == 6 else name).replace("-", ".")


def results(cases: pd.DataFrame, m: Market) -> pd.DataFrame:
    """For each case of this stretch: entry, exit, the share's return, its lookalikes' and y. NaN when the 60 days are not over
    inside the stretch, when the share has no price, or in the locked years."""
    days, filled, closes = m.days, m.filled.to_numpy(), m.closes.to_numpy()
    beta, vol, member = m.beta.to_numpy(), m.vol.to_numpy(), m.members.to_numpy()
    owner = np.array([company(c) for c in m.closes.columns])
    out = pd.DataFrame(index=cases.index, columns=["ret", "peers", "y"], dtype=float)
    out["entry"], out["exit"], out["stopped"], out["why"] = pd.NaT, pd.NaT, False, ""
    near: dict[tuple[int, int, int], np.ndarray] = {}
    for i, series, symbol, filed in cases[["series", "symbol", "filing_date"]].itertuples():
        if LOCKED[0] <= filed <= LOCKED[1]:
            out.at[i, "why"] = "locked years"
            continue
        col = m.column.get(series)
        known = int(days.searchsorted(filed, side="right")) - 1  # the last session the filing day could see
        if col is None or known < 0:
            out.at[i, "why"] = "no price"
            continue
        if known + 1 >= len(days):
            out.at[i, "why"] = "60 days not over"
            continue
        enter = next((t for t in range(known + 1, min(known + 1 + NEAR_DAYS, len(days)))
                      if np.isfinite(closes[t, col]) and (days[t] - filed).days <= NEAR_DAYS), None)
        if enter is None:
            out.at[i, "why"] = "no price"
            continue
        leave = int(days.searchsorted(days[enter] + pd.Timedelta(days=HOLD_DAYS)))
        if leave >= len(days):
            out.at[i, "why"] = "60 days not over"
            continue
        if not (np.isfinite(beta[known, col]) and np.isfinite(vol[known, col])):
            out.at[i, "why"] = "too new for a beta"
            continue
        key = (known, enter, col)
        if key not in near:
            ok = member[known] & np.isfinite(beta[known]) & np.isfinite(vol[known]) & np.isfinite(filled[enter])
            sb, sv = beta[known, ok].std(), vol[known, ok].std()
            ok &= (owner != company(series)) & (owner != symbol)
            who = np.flatnonzero(ok)
            d = ((beta[known, who] - beta[known, col]) / sb) ** 2 + ((vol[known, who] - vol[known, col]) / sv) ** 2
            near[key] = who[np.argsort(d, kind="stable")[:LOOKALIKES]]
        peers = near[key]
        ret, other = filled[leave, col] / filled[enter, col] - 1, float(np.mean(filled[leave, peers] / filled[enter, peers] - 1))
        out.loc[i, ["ret", "peers", "y"]] = [ret, other, ret - other]
        out.at[i, "entry"], out.at[i, "exit"] = days[enter], days[leave]
        out.at[i, "stopped"] = not np.isfinite(closes[leave:leave + 5, col]).any()
    return out


# ------------------------------------------------------------ the inputs --
def price_inputs(cases: pd.DataFrame, m: Market) -> pd.DataFrame:
    """The five price inputs, from closes up to the filing day."""
    out = pd.DataFrame(np.nan, index=cases.index, columns=list(PRICES))
    filled, days = m.filled.to_numpy(), m.days
    for i, series, filed, first in cases[["series", "filing_date", "first_trade"]].itertuples():
        col, t = m.column.get(series), int(days.searchsorted(filed, side="right")) - 1
        if col is None or t < 0 or not np.isfinite(filled[t, col]):
            continue
        then = int(days.searchsorted(first, side="right")) - 1
        row = [filled[t, col] / filled[then, col] - 1 if then >= 0 else np.nan,
               filled[t - MONTH, col] / filled[t - WINDOW, col] - 1 if t >= WINDOW else np.nan,
               filled[t, col] / filled[t - MONTH, col] - 1 if t >= MONTH else np.nan, m.beta.iat[t, col], m.vol.iat[t, col]]
        out.loc[i] = row
    return out


def congress_inputs(cases: pd.DataFrame) -> pd.DataFrame:
    """The disclosure inputs except the record, which needs results. Only filings of earlier days count as history."""
    amount = np.log((cases["amount_low"] + cases["amount_high"]) / 2 + 1)
    out = pd.DataFrame({"amount": amount, "habit": np.nan, "delay": (cases["filing_date"] - cases["first_trade"]).dt.days.astype(float),
                        "first": 1.0, "busy": 0.0, "same_side": 0.0, "other_side": 0.0}, index=cases.index)
    out["in_filing"] = cases.groupby(["person", "filing_date"])["share"].transform("nunique").astype(float)
    for _, mine in cases.groupby("person"):
        filed, money = mine["filing_date"].to_numpy(), amount[mine.index].to_numpy()
        shares = mine["share"].to_numpy()
        for k, i in enumerate(mine.index):
            before = filed < filed[k]
            if before.any():
                out.at[i, "habit"] = money[k] - np.median(money[before])
                out.at[i, "first"] = float(shares[k] not in set(shares[before]))
                out.at[i, "busy"] = float((filed[before] >= filed[k] - np.timedelta64(365, "D")).sum())
    for _, held in cases.groupby("share"):
        filed, who, side = held["filing_date"].to_numpy(), held["person"].to_numpy(), held["side"].to_numpy()
        for k, i in enumerate(held.index):
            recent = (filed < filed[k]) & (filed >= filed[k] - np.timedelta64(90, "D")) & (who != who[k])
            out.at[i, "same_side"] = float(len(set(who[recent & (side == side[k])])))
            out.at[i, "other_side"] = float(len(set(who[recent & (side != side[k])])))
    return out


class Table:
    """The cases as arrays, so results can be shuffled or planted and the whole test run again on them."""

    def __init__(self, cases: pd.DataFrame, inputs: pd.DataFrame) -> None:
        order = cases.sort_values(["filing_date", "person", "symbol", "side"]).index
        self.cases = cases.loc[order].reset_index(drop=True)
        self.inputs = inputs.loc[order, [c for c in INPUTS if c != "record"]].reset_index(drop=True)
        c = self.cases
        self.y = c["y"].to_numpy(dtype=float)
        self.filed, self.exit = c["filing_date"].to_numpy(), pd.to_datetime(c["exit"]).to_numpy()
        self.month = (c["filing_date"].dt.year * 12 + c["filing_date"].dt.month - 1).to_numpy()
        self.year, self.side = c["filing_date"].dt.year.to_numpy(), c["side"].to_numpy()
        self.usable = c["priced"].to_numpy(dtype=bool)
        self.has = np.isfinite(self.y)
        alone = c.assign(m=self.month)[self.usable].groupby(["person", "side", "m"])["share"].transform("size")
        self.vote = np.zeros(len(c))
        self.vote[alone.index] = 1.0 / alone.to_numpy()
        past = self._earlier()
        self._count = np.array([len(p) for p in past])
        self._owner, self._past = np.repeat(np.arange(len(past)), self._count), np.concatenate(past).astype(int)

    def _earlier(self) -> list[np.ndarray]:
        """For each case, the same person's cases on the same side whose 60 days were over by the filing day."""
        out: list[np.ndarray] = [np.empty(0, dtype=int)] * len(self.cases)
        everyone = self.cases.groupby(["person", "side"]).indices
        for (who, side), rows in self.cases[self.has].groupby(["person", "side"]).groups.items():
            closed = np.asarray(rows)
            ends = self.exit[closed]
            for i in everyone.get((who, side), ()):
                out[i] = closed[ends < self.filed[i]]
        return out

    def record(self, y: np.ndarray) -> np.ndarray:
        return np.bincount(self._owner, weights=y[self._past], minlength=len(self._count)) / (self._count + 20.0)

    def matrix(self, y: np.ndarray, names: tuple[str, ...]) -> np.ndarray:
        return np.column_stack([self.record(y) if n == "record" else self.inputs[n].to_numpy(dtype=float) for n in names])

    def shuffled(self, rng: np.random.Generator) -> np.ndarray:
        """The same results given to other shares of the same month, all the cases of a share together."""
        y = np.full(len(self.y), np.nan)
        share = self.cases["share"].to_numpy()
        for month in np.unique(self.month[self.has]):
            rows = np.flatnonzero(self.has & (self.month == month))
            names, code = np.unique(share[rows], return_inverse=True)
            to = rng.permutation(len(names))
            for k in range(len(names)):
                give = rows[code == to[k]]
                take = rows[code == k]
                y[take] = self.y[give][rng.integers(len(give), size=len(take))] if len(give) != 1 else self.y[give[0]]
        return y


# ------------------------------------------------------------ the models --
def places(y: np.ndarray, month: np.ndarray) -> np.ndarray:
    """Each result as its place among the month's cases, -0.5 to 0.5."""
    g = pd.Series(y).groupby(month)
    return ((g.rank() - 0.5) / g.transform("size") - 0.5).to_numpy()


def _line(x: np.ndarray, q: np.ndarray, a: np.ndarray, new: np.ndarray) -> np.ndarray:
    return new @ np.linalg.solve(x.T @ (x * a[:, None]) + RIDGE * np.eye(x.shape[1]), x.T @ (a * q))


def _trees(x: np.ndarray, q: np.ndarray, a: np.ndarray, new: np.ndarray) -> np.ndarray:
    from sklearn.ensemble import HistGradientBoostingRegressor  # only the lab's container has it

    return HistGradientBoostingRegressor(**TREES).fit(x, q, sample_weight=a).predict(new)


FIT = {"line": _line, "trees": _trees}


def forecasts(table: Table, y: np.ndarray, model: str, side: str, names: tuple[str, ...] = INPUTS) -> tuple[np.ndarray, dict[int, int]]:
    """Each usable case's forecast by the model of its own year, and how many cases each year's model was taught on."""
    x, out, taught = table.matrix(y, names), np.full(len(y), np.nan), {}
    here = table.usable & (table.side == side)
    for year in FORECAST_YEARS:
        learn = here & np.isfinite(y) & (table.exit < np.datetime64(pd.Timestamp(year, 1, 1) - EMBARGO))
        new = here & (table.year == year)
        if not learn.any() or not new.any():
            continue
        mean, spread = np.nanmean(x[learn], axis=0), np.nanstd(x[learn], axis=0)
        scaled = np.nan_to_num(np.clip((x - mean) / np.where(spread > 0, spread, 1.0), -3, 3))
        out[new] = FIT[model](scaled[learn], places(y[learn], table.month[learn]), table.vote[learn], scaled[new])
        taught[year] = int(learn.sum())
    return out, taught


# ------------------------------------------------------------- the score --
def months(table: Table, y: np.ndarray, forecast: np.ndarray, side: str) -> pd.DataFrame:
    """What each scored month earned: the chosen third, one vote per person, costs off. Indexed by month number."""
    sign, rows = SIGN[side], []
    f = sign * forecast
    known, here = np.isfinite(f), table.side == side
    for year in (y_ for span in SCORED_YEARS for y_ in span):
        for month in range(year * 12, year * 12 + 12):
            before = f[here & known & (table.month >= month - 12) & (table.month < month)]
            cases = here & known & np.isfinite(y) & (table.month == month)
            if not cases.any() or not len(before):
                continue
            chosen = cases & (f >= np.quantile(before, 2 / 3))
            a = table.vote[chosen]
            rows.append((month, float(sign * (a @ y[chosen]) / a.sum() - COST[side]) if chosen.any() else np.nan, int(chosen.sum()), int(cases.sum()),
                         float(sign * (table.vote[cases] @ y[cases]) / table.vote[cases].sum())))
    return pd.DataFrame(rows, columns=["month", "gain", "chosen", "cases", "all"]).set_index("month")


def t_of(gain: pd.Series) -> float:
    """Average over its Newey-West margin of error. Two months count as neighbours only if they are on the calendar."""
    g = gain.dropna()
    if len(g) < 12:
        return float("nan")
    gap = dict(zip(g.index, g - g.mean(), strict=True))
    var = sum(v * v for v in gap.values())
    for lag in range(1, NW_MONTHS + 1):
        var += 2 * (1 - lag / (NW_MONTHS + 1)) * sum(v * gap[m - lag] for m, v in gap.items() if m - lag in gap)
    return float(g.mean() / (np.sqrt(var) / len(g))) if var > 0 else float("nan")


def halves(gain: pd.Series) -> list[float]:
    return [float(gain[(gain.index >= s[0] * 12) & (gain.index < s[-1] * 12 + 12)].mean()) for s in SCORED_YEARS]


def score(table: Table, y: np.ndarray, model: str, side: str, names: tuple[str, ...] = INPUTS) -> dict[str, Any]:
    forecast, taught = forecasts(table, y, model, side, names)
    by_month = months(table, y, forecast, side)
    return {"t": t_of(by_month["gain"]), "gain": float(by_month["gain"].mean()), "halves": halves(by_month["gain"]), "months": by_month,
            "taught": taught, "forecast": forecast}


def beats_control(table: Table, y: np.ndarray, got: dict[str, Any], model: str, side: str) -> tuple[float, dict[str, Any]]:
    """t of the lead over the same model taught without the Congress inputs."""
    control = score(table, y, model, side, PRICES)
    return t_of(got["months"]["gain"] - control["months"]["gain"]), control


def passes(got: dict[str, Any], t_control: float, bar: float) -> bool:
    return bool(got["t"] >= max(bar, T_NEEDED) and min(got["halves"]) > 0 and t_control >= T_CONTROL)
