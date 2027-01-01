"""Run the experiment of docs/disclosure-model-plan.md, in three steps that must come in this order.

    python scripts/disclosure_model_run.py prepare ARCHIVE OUT
    python scripts/disclosure_model_run.py fake OUT [--runs 500] [--planted 100] [--workers 4]
    python scripts/disclosure_model_run.py score OUT

ARCHIVE is /opt/congress-history: cases.csv and prices/ of 2014-2020, the same under later/ for 2021-2026, and sp500-data/.
  prepare  works out every case's inputs and result: cases.parquet, inputs.parquet, prepare.json. No forecast, no average
  fake     made-up results only: how often luck passes, the bar, and how large a gain the test can see: fake.json
  score    the four tries on the real results, once: result.json, months.csv, forecasts.csv. Refuses to run before "fake"
Needs scikit-learn, so it runs in the lab's container.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(name, "1")  # one thread a worker: the workers are the parallel part
REPO = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(REPO), str(REPO / "scripts")]

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from src import disclosure_model as dm  # noqa: E402

PRICED = {"Yahoo", "Yahoo, later symbol", "past S&P 500 members"}
#: Cases, prices and days of each stretch. They never meet: no result can run from one into the other.
STRETCHES = (("", "2012-12-01", "2020-12-31"), ("later", "2020-12-01", "2026-11-30"))
PLANTED = (0.01, 0.02, 0.03, 0.04, 0.06)


def read_cases(folder: Path) -> pd.DataFrame:
    cases = pd.read_csv(folder / "cases.csv", dtype={"doc_id": str, "price_series": str}, keep_default_na=False, na_values=[""],
                        parse_dates=["filing_date", "first_trade", "last_trade"])
    cases["priced"] = cases["price_source"].isin(PRICED)
    past = cases["price_source"] == "past S&P 500 members"
    cases["series"] = cases["price_series"].where(past, "y:" + cases["price_series"].fillna(""))
    return cases


def read_market(archive: Path, folder: Path, cases: pd.DataFrame, first: str, last: str) -> dm.Market:
    past = pd.read_parquet(archive / "sp500-data" / "prices.parquet", columns=["date", "ticker", "adj_close"],
                           filters=[("date", ">=", pd.Timestamp(first)), ("date", "<=", pd.Timestamp(last))])
    spans = pd.read_parquet(archive / "sp500-data" / "membership_intervals.parquet")
    spans = spans[(spans["start"] <= last) & (spans["end"].isna() | (spans["end"] >= first))]
    past = past[past["ticker"].isin(set(spans["ticker"]) | set(cases["series"]) | {"SPY"})]
    closes = past.pivot_table(index="date", columns="ticker", values="adj_close", aggfunc="last")
    spy = closes["SPY"].dropna()
    closes = closes.reindex(spy.index)
    own = {}
    for series in sorted(set(cases.loc[cases["priced"], "series"])):
        if series.startswith("y:"):
            got = json.loads((folder / "prices" / f"{series[2:].replace('/', '-')}.json").read_text())
            own[series] = pd.Series(got["closes"], index=pd.to_datetime(got["days"]), dtype=float)
    closes = pd.concat([closes, pd.DataFrame(own).reindex(spy.index)], axis=1).where(lambda c: c > 0)
    members = pd.DataFrame(False, index=closes.index, columns=closes.columns)
    for ticker, start, end in spans[["ticker", "start", "end"]].itertuples(index=False):
        if ticker in members.columns:
            members.loc[start:(end if pd.notna(end) else closes.index[-1]), ticker] = True
    return dm.market(closes, members, spy)


def prepare(archive: Path, out: Path) -> None:
    kept, prices, facts = [], [], {}
    for name, first, last in STRETCHES:
        cases = read_cases(archive / name)
        market = read_market(archive, archive / name, cases, first, last)
        priced = cases[cases["priced"]]
        cases = cases.join(dm.results(priced, market))
        prices.append(dm.price_inputs(priced, market).reindex(cases.index))
        kept.append(cases)
        per_day = market.members.sum(axis=1)
        facts[name or "2014-2020"] = {"sessions": len(market.days), "series": market.closes.shape[1],
                                      "members a day": [int(per_day.iloc[260:].min()), int(per_day.iloc[260:].max())]}
    cases = pd.concat(kept, ignore_index=True)
    inputs = pd.concat([dm.congress_inputs(cases), pd.concat(prices, ignore_index=True)], axis=1)
    # A share too new for a beta has no lookalikes: it is neither taught nor chosen.
    cases["priced"] &= ~cases["why"].fillna("").isin(["no price", "too new for a beta"])
    cases.to_parquet(out / "cases.parquet")
    inputs.to_parquet(out / "inputs.parquet")
    year, why = cases["filing_date"].dt.year, cases["why"].fillna("no price").replace("", "result")
    facts["cases"] = {str(y): r for y, r in pd.crosstab(year, why).to_dict("index").items()}
    facts["stopped trading inside the 60 days"] = int(cases["stopped"].eq(True).sum())
    facts["missing inputs"] = inputs[cases["priced"]].isna().sum().to_dict()
    # For a look at the data, not at the answer: which single shares moved most, whoever filed them.
    wild = cases[(cases["ret"] > 1.5) | (cases["ret"] < -0.8)].drop_duplicates(["series", "entry"])
    facts["largest moves"] = [[r.symbol, r.asset[:40], r.series, str(r.entry)[:10], round(r.ret, 3)] for r in wild.sort_values("ret").itertuples()]
    (out / "prepare.json").write_text(json.dumps(facts, indent=1))
    print(json.dumps(facts, indent=1))


def digest(out: Path) -> str:
    """Which cases, inputs and code a bar belongs to."""
    files = (out / "cases.parquet", out / "inputs.parquet", REPO / "src" / "disclosure_model.py")
    return hashlib.sha256(b"".join(hashlib.sha256(f.read_bytes()).digest() for f in files)).hexdigest()


def load(out: Path) -> dm.Table:
    return dm.Table(pd.read_parquet(out / "cases.parquet"), pd.read_parquet(out / "inputs.parquet"))


_table: dm.Table | None = None


def _start(out: str) -> None:
    global _table
    _table = load(Path(out))


def _tries(y: np.ndarray) -> list[dict]:
    rows = []
    for model, side in dm.TRIES:
        got = dm.score(_table, y, model, side)
        near = got["t"] >= dm.T_NEEDED and min(got["halves"]) > 0
        rows.append({"t": got["t"], "gain": got["gain"], "halves": got["halves"],
                     "control": dm.beats_control(_table, y, got, model, side)[0] if near else None})
    return rows


def hidden(table: dm.Table) -> np.ndarray:
    """The cases a planted gain goes to: a third of each side, by a mix of Congress inputs a model could find."""
    x = table.inputs
    z = lambda c: ((x[c] - x[c].mean()) / x[c].std()).fillna(0).clip(-3, 3)  # noqa: E731
    mix = z("habit") - z("delay") + z("first")
    return mix.groupby(table.side).transform(lambda m: m >= m.quantile(2 / 3)).to_numpy()


def _fake(job: tuple[int, float]) -> dict:
    seed, gain = job
    y = _table.shuffled(np.random.default_rng([20261230, seed]))
    if gain:
        y = y + gain * hidden(_table) * np.where(_table.side == "buy", 1.0, -1.0)
    return {"seed": seed, "planted": gain, "tries": _tries(y)}


def fake(out: Path, runs: int, planted: int, workers: int) -> None:
    began = time.time()
    jobs = [(s, 0.0) for s in range(runs)] + [(100_000 + s, g) for g in PLANTED for s in range(planted)]
    with ProcessPoolExecutor(workers, initializer=_start, initargs=(str(out),)) as pool:
        rows = []
        for n, row in enumerate(pool.map(_fake, jobs, chunksize=4), 1):
            rows.append(row)
            if n % 100 == 0:
                print(f"{n} of {len(jobs)}, {time.time() - began:.0f} s", flush=True)
    luck = [r for r in rows if not r["planted"]]
    best = np.array([np.nanmax([t["t"] for t in r["tries"]]) for r in luck])
    bar = max(dm.T_NEEDED, float(np.quantile(best, 0.95)))

    def passed(t: dict) -> bool:
        return bool(t["t"] >= bar and min(t["halves"]) > 0 and t["control"] is not None and t["control"] >= dm.T_CONTROL)

    summary = {"cases": digest(out), "runs": runs, "best of four, 95%": float(np.quantile(best, 0.95)), "bar": bar,
               "luck passes": float(np.mean([any(passed(t) for t in r["tries"]) for r in luck])),
               "luck reaches the bar": float(np.mean(best >= bar)),
               "planted": [{"gain": g, "found": float(np.mean([any(passed(t) for t in r["tries"]) for r in rows if r["planted"] == g])),
                            "each try": [float(np.mean([passed(r["tries"][k]) for r in rows if r["planted"] == g])) for k in range(4)],
                            "average t": [float(np.nanmean([r["tries"][k]["t"] for r in rows if r["planted"] == g])) for k in range(4)]} for g in PLANTED]}
    (out / "fake.json").write_text(json.dumps(summary | {"all": rows}, indent=1))
    print(json.dumps(summary, indent=1), f"{time.time() - began:.0f} s")


def score(out: Path) -> None:
    if not (out / "fake.json").exists():
        raise SystemExit("run the fake data first: the bar comes from it")
    if (out / "result.json").exists():
        raise SystemExit("already scored: the real results are looked at once")
    made_up = json.loads((out / "fake.json").read_text())
    if made_up["cases"] != digest(out) or made_up["runs"] < 500:
        raise SystemExit("the fake data was run on other cases, or too few times: run it again")
    bar, table = made_up["bar"], load(out)
    rows, by_month, forecast = [], [], table.cases[["member", "symbol", "side", "filing_date", "ret", "peers", "y"]].copy()
    for model, side in dm.TRIES:
        got = dm.score(table, table.y, model, side)
        t_control, control = dm.beats_control(table, table.y, got, model, side)
        m = got["months"]
        rows.append({"name": dm.NAMES[model, side], "t": got["t"], "gain": got["gain"], "halves": got["halves"], "months": int(m["gain"].notna().sum()),
                     "empty months": int(m["gain"].isna().sum()), "chosen": int(m["chosen"].sum()), "cases": int(m["cases"].sum()),
                     "every case": float(m["all"].mean()), "t of every case": dm.t_of(m["all"]), "control t": control["t"], "control gain": control["gain"],
                     "lead t": t_control, "passes": dm.passes(got, t_control, bar), "taught": got["taught"]})
        by_month.append(m.assign(name=dm.NAMES[model, side], control=control["months"]["gain"], when=[f"{k // 12}-{k % 12 + 1:02d}" for k in m.index]))
        forecast[dm.NAMES[model, side]] = got["forecast"]
    pd.concat(by_month).to_csv(out / "months.csv", index=False)
    forecast.to_csv(out / "forecasts.csv", index=False)
    (out / "result.json").write_text(json.dumps({"bar": bar, "tries": rows}, indent=1))
    print(json.dumps({"bar": bar, "tries": rows}, indent=1))


def fingerprints(folder: Path) -> None:
    for path in [*sorted(folder.glob("*.parquet")), *sorted(folder.glob("fake.json")), Path(__file__), REPO / "src" / "disclosure_model.py"]:
        print(hashlib.sha256(path.read_bytes()).hexdigest()[:16], path.name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    step = parser.add_subparsers(dest="step", required=True)
    one = step.add_parser("prepare")
    one.add_argument("archive", type=Path)
    one.add_argument("out", type=Path)
    two = step.add_parser("fake")
    two.add_argument("out", type=Path)
    two.add_argument("--runs", type=int, default=500)
    two.add_argument("--planted", type=int, default=100)
    two.add_argument("--workers", type=int, default=4)
    step.add_parser("score").add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True)
    if args.step == "prepare":
        prepare(args.archive, args.out)
    elif args.step == "fake":
        fake(args.out, args.runs, args.planted, args.workers)
    else:
        score(args.out)
    fingerprints(args.out)


if __name__ == "__main__":
    main()
