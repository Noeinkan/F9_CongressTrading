"""Clean the research archive and find the prices of its shares (docs/disclosure-model-plan.md).

    python scripts/house_history_cases.py /opt/congress-history
    python scripts/house_history_cases.py /opt/congress-history/later --prices 2020-12-01 2026-12-30 --past /opt/congress-history/sp500-data

Reads trades.csv (scripts/house_history_archive.py) and sp500-data/prices.parquet, writes
  cases.csv        one row per case, with where its price comes from
  funnel.json      how many rows each cleaning step removed, and the price coverage per year
  prices/<S>.json  Yahoo's daily closes, adjusted, up to the last day before the locked years
No result is worked out here. The first archive's prices stop at 31 Dec 2020. The later one holds 2021 to 2023 too, because
what was disclosed then, and how calm a share was, was known by 2024; src/disclosure_model.py works out no result for cases of
those years. Can be stopped and started again.
"""
from __future__ import annotations

import argparse
import bisect
import json
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import pandas as pd  # noqa: E402
import requests  # noqa: E402

from src.disclosure_cases import clean  # noqa: E402

FIRST, LAST = "2012-12-01", "2020-12-31"
#: A price is there when the share trades within this many days of the filing.
NEAR_DAYS = 7
#: The same company under a later symbol, which is how both sources file it. Checked by hand. Companies bought by another
#: are not here: the buyer's price is not the price of the share that was held.
RENAMED = {
    "FB": "META", "UTX": "RTX", "ANTM": "ELV", "WLP": "ELV", "PCLN": "BKNG", "BBT": "TFC", "ABC": "COR", "COH": "TPR", "KORS": "CPRI",
    "CTL": "LUMN", "HCP": "DOC", "PEAK": "DOC", "HRS": "LHX", "SYMC": "GEN", "TMK": "GL", "WYN": "TNL", "DISCA": "WBD",
    "FISV": "FI", "BLL": "BALL", "CREE": "WOLF", "GPS": "GAP", "JEC": "J", "LB": "BBWI", "PKI": "RVTY", "RDS.A": "SHEL", "RDS.B": "SHEL",
    "MYL": "VTRS", "CCE": "CCEP", "TOT": "TTE", "ADS": "BFH", "IIVI": "COHR", "HFC": "DINO", "WLTW": "WTW", "CDAY": "DAY",
    "SQ": "XYZ", "FLT": "CPAY", "SNE": "SONY", "HHC": "HHH", "ETE": "ET", "WGP": "WES", "CLNC": "BRSP", "MMC": "MRSH", "BK": "BNY",
    "HCN": "WELL", "CBG": "CBRE", "TYC": "JCI", "ACT": "AGN", "SNH": "DHC", "RBS": "NWG", "POL": "AVNT", "ROLL": "RBC",
}
#: The same symbol and company under a new name, checked by hand. Not here, because the symbol did pass to someone else:
#: B (Barnes, now Barrick), RBC (Regal Beloit, now RBC Bearings), AMTD, DCM, SUNE, CCC, SURG, RPT.
RENAMED_IN_PLACE = {
    "GSK", "RBA", "MD", "FTAI", "JGCCY", "TRP", "DNOW", "NNN", "MSTR", "WAFD", "UHAL", "CXW", "MDRX", "AGNC", "ICL", "DIN", "ASX",
    "NTTYY", "MURGY", "RDEIY", "BLX", "YAHOY", "FINMY", "CTTAY",
}
#: A symbol that changed hands while both sources kept one company's history under it. (symbol, name as printed, whose prices to
#: use: a series of the past members' file, a symbol on Yahoo after "y:", or none). Found by a second reviewer before the first score.
PASSED_ON = [
    ("DD", r"DU ?PONT DE NEMOURS AND", "DD-201708"), ("JCI", r"JOHNSON CONTROLS,? INC", "JCI-201609"), ("CB", r"CHUBB CORP", "CB-201601"),
    ("AGN", r"ALLERGAN,? INC", "AGN-201503"), ("IR", r"INGERSOLL-RAND P", "y:TT"), ("LB", r"LANDBRIDGE", "y:LB"), ("BBT", r"BEACON", "y:BBT"),
    ("FI", r"FISERV", "y:FISV"), ("WES", r"WESTERN GAS PARTNERS", ""), ("WTW", r"WEIGHT WATCHERS", ""), ("COHR", r"COHERENT,? INC", ""),
    ("COR", r"CORESITE", ""), ("P", r"PANDORA", ""), ("EXE", r"CREXENDO", ""), ("GOLD", r"BARRICK", ""), ("DOC", r"PHYSICIANS REALTY", ""),
]
#: Match Group was spun off under its parent's old symbol: the same name on both sides of this day.
MTCH_FROM = "2020-07-01"
#: The two sources may differ by this much on a day. More, and one of them has a wrong adjustment: the price cannot be trusted.
DAY_GAP = 0.02
_FILLER = {"INC", "CORP", "CORPORATION", "COMPANY", "CO", "LTD", "PLC", "THE", "CLASS", "COMMON", "STOCK", "GROUP", "HOLDINGS", "HOLDING",
           "SHARES", "ORDINARY", "AND", "OF", "TRUST", "NEW", "SA", "NV", "AG", "LP", "LLC", "ADR", "INTERNATIONAL", "AMERICAN", "UNITED"}


def plain(name: str) -> str:
    """Capitals without accents: "L'Oréal" is "L'OREAL" in the filings."""
    return unicodedata.normalize("NFKD", name.replace("æ", "ae").replace("ø", "o")).encode("ascii", "ignore").decode().upper()


def words(name: str) -> set[str]:
    return {w for w in re.findall(r"[A-Z0-9]{2,}", re.sub(r"[\[(].*?[\])]", " ", plain(name))) if w not in _FILLER}


def same_company(printed: str, known: str) -> bool:
    """A word in common, or a shared beginning ("JPMORGAN" and "JP MORGAN"). Yahoo gives a dead symbol to another company."""
    a, b = words(printed), words(known)
    joined_a, joined_b = ("".join(re.findall(r"[A-Z0-9]", plain(n)))[:5] for n in (printed, known))
    return bool(a & b) or (len(joined_a) == 5 and joined_a == joined_b)


def yahoo(folder: Path, symbol: str, first: str, last: str) -> dict:
    """{name, kind, days, closes}; empty days when Yahoo does not know it. A refusal is not saved."""
    path = folder / f"{symbol.replace('/', '-')}.json"
    if path.exists():
        return json.loads(path.read_text())
    stamp = lambda d: int(datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp())  # noqa: E731
    for wait in (0, 5, 20):
        time.sleep(wait)
        try:
            r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol.replace('.', '-').replace('/', '-')}",
                             params={"period1": stamp(first), "period2": stamp(last) + 86399, "interval": "1d"},
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        except requests.RequestException:
            continue
        if r.status_code in (200, 400, 404):
            break
    else:
        return {"refused": True, "days": [], "closes": [], "name": "", "kind": ""}
    got = ((r.json().get("chart") or {}).get("result") or [{}])[0] if r.status_code == 200 else {}
    meta, stamps = got.get("meta") or {}, got.get("timestamp") or []
    closes = (((got.get("indicators") or {}).get("adjclose") or [{}])[0] or {}).get("adjclose") or [None] * len(stamps)
    kept = [(datetime.fromtimestamp(s, timezone.utc).date().isoformat(), c) for s, c in zip(stamps, closes) if c]
    out = {"name": meta.get("longName") or meta.get("shortName") or "", "kind": meta.get("instrumentType") or "",
           "days": [d for d, _ in kept], "closes": [round(c, 6) for _, c in kept]}
    path.write_text(json.dumps(out))
    time.sleep(0.1)
    return out


def passed_on(symbol: str, asset: str, filed: str) -> str | None:
    """Whose prices a changed symbol needs; None when it never changed hands."""
    if symbol == "MTCH" and filed < MTCH_FROM:
        return ""
    return next((series for s, name, series in PASSED_ON if s == symbol and re.search(name, plain(asset))), None)


def worst_day(a: pd.Series, b: pd.Series, filed: str) -> float:
    """The largest difference between two sources in one day's move, over the days the inputs and the result read."""
    day = pd.Timestamp(filed)
    both = pd.concat([a, b], axis=1, join="inner").loc[day - pd.Timedelta(days=375): day + pd.Timedelta(days=75)].pct_change(fill_method=None)
    return float((both.iloc[:, 0] - both.iloc[:, 1]).abs().max()) if len(both) > 1 else 0.0


def trades_near(days: list[str], filed: str) -> bool:
    """A close after the filing day, within a week."""
    i = bisect.bisect_right(days, filed)
    return i < len(days) and (pd.Timestamp(days[i]) - pd.Timestamp(filed)).days <= NEAR_DAYS


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", type=Path)
    parser.add_argument("--prices", nargs=2, default=(FIRST, LAST), metavar=("FIRST", "LAST"))
    parser.add_argument("--past", type=Path, help="folder of the past S&P 500 members' file, ROOT/sp500-data unless told")
    args = parser.parse_args()
    root, (first, last), began = args.root, args.prices, time.time()
    cases, funnel = clean(pd.read_csv(root / "trades.csv", dtype=str))
    (root / "prices").mkdir(exist_ok=True)
    symbols = sorted(set(cases["symbol"]) | {RENAMED[s] for s in set(cases["symbol"]) & set(RENAMED)} | {"SPY", "TT", "FISV"})
    print(f"{len(cases)} cases, {len(symbols)} symbols", flush=True)
    with ThreadPoolExecutor(6) as pool:
        got = dict(zip(symbols, pool.map(lambda s: yahoo(root / "prices", s, first, last), symbols), strict=True))
    refused = [s for s in symbols if got[s].get("refused")]
    print(f"Yahoo answered, {len(refused)} refused, {time.time() - began:.0f} s", flush=True)

    past = pd.read_parquet((args.past or root / "sp500-data") / "prices.parquet", columns=["date", "ticker", "adj_close"],
                           filters=[("date", ">=", pd.Timestamp(first)), ("date", "<=", pd.Timestamp(last))])
    past_days = {t: sorted(d.dt.strftime("%Y-%m-%d")) for t, d in past.groupby("ticker")["date"]}
    past_close = {t: pd.Series(d["adj_close"].to_numpy(), index=pd.DatetimeIndex(d["date"])).sort_index() for t, d in past.groupby("ticker")}
    close = {s: pd.Series(g["closes"], index=pd.to_datetime(g["days"]), dtype=float) for s, g in got.items() if g["days"]}
    by_symbol: dict[str, list[str]] = {}
    for name in past_days:
        by_symbol.setdefault(re.sub(r"-\d{6}$", "", name).replace("-", "."), []).append(name)

    source, series, kind, share = [], [], [], []
    for symbol, filed, asset in cases[["symbol", "filing_date", "asset"]].itertuples(index=False):
        later, own = RENAMED.get(symbol), got[symbol]
        whose = passed_on(symbol, asset, filed)
        if whose is not None:
            name, near = whose.removeprefix("y:"), False
            if whose:
                near = trades_near(got.get(name, own)["days"] if whose.startswith("y:") else past_days.get(name, []), filed)
            source.append(("Yahoo" if whose.startswith("y:") else "past S&P 500 members") if near else "no price")
            series.append(name if near else ""); kind.append("EQUITY" if near else "")
            share.append("FI" if symbol == "FI" else name if whose.startswith("y:T") else f"{symbol}, {words(asset) and sorted(words(asset))[0]}")
            continue
        share.append(later or symbol)
        dead = next((n for s in (symbol, later) for n in by_symbol.get(s, []) if trades_near(past_days[n], filed)), None)
        if later and trades_near(got[later]["days"], filed):
            source.append("Yahoo, later symbol"); series.append(later); kind.append(got[later]["kind"])
        elif trades_near(own["days"], filed) and (symbol in RENAMED_IN_PLACE or same_company(asset, own["name"])):
            source.append("Yahoo"); series.append(symbol); kind.append(own["kind"])
        elif dead:
            source.append("past S&P 500 members"); series.append(dead); kind.append("EQUITY")
        elif trades_near(own["days"], filed):
            source.append("another company's symbol?"); series.append(symbol); kind.append(own["kind"])
        else:
            source.append("no price"); series.append(""); kind.append("")
    cases["price_source"], cases["price_series"], cases["kind"], cases["share"] = source, series, kind, share
    gaps = []
    for i, where, name, filed in cases[["price_source", "price_series", "filing_date"]].itertuples():
        twin = next((n for n in by_symbol.get(name, []) if trades_near(past_days[n], filed)), None) if where.startswith("Yahoo") else None
        gap = worst_day(close[name], past_close[twin], filed) if twin else 0.0
        if gap > DAY_GAP:
            gaps.append((name, filed, round(gap, 3)))
            cases.at[i, "price_source"] = "two sources disagree"
    fund = cases["kind"].isin(["ETF", "MUTUALFUND", "INDEX", "MONEYMARKET"])
    funnel.append({"step": "Funds recognised only by Yahoo", "removed": int(fund.sum()), "left": int((~fund).sum())})
    cases = cases[~fund]
    usable = cases["price_source"].isin(["Yahoo", "Yahoo, later symbol", "past S&P 500 members"])
    funnel.append({"step": "No price, or a symbol that may now be another company's", "removed": int((~usable).sum()), "left": int(usable.sum())})
    cases.to_csv(root / "cases.csv", index=False)
    per_year = pd.crosstab(cases["filing_date"].str[:4], cases["price_source"])
    (root / "funnel.json").write_text(json.dumps({"funnel": funnel, "coverage": per_year.to_dict("index"), "refused": refused}, indent=1))
    for f in funnel:
        print(f"{f['left']:6d}  -{f['removed']:<6d} {f['step']}")
    print(per_year.to_string())
    print("two sources disagree", len(gaps), sorted({(n, g) for n, _, g in gaps}))
    for label in ("no price", "another company's symbol?"):
        part = cases[cases["price_source"] == label]
        print(label, len(part), [(s, n, part.loc[part["symbol"] == s, "asset"].iloc[0][:28], got[s]["name"][:24]) for s, n in part["symbol"].value_counts().head(45).items()])
    print(f"{time.time() - began:.0f} s")
    return 1 if refused else 0


if __name__ == "__main__":
    raise SystemExit(main())
