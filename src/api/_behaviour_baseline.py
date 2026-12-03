"""Each politician's own 12-month trading baseline, and the trades that break it.

PATTERNS_ROADMAP.md section 3. Three questions per disclosed trade:

* **Size** — is it far larger than this person's typical trade?
* **Direction** — does someone who nearly always buys suddenly sell (or the reverse)?
* **Pace** — was it part of a burst of trades far above their usual rate?

Point-in-time by construction, so the same numbers serve the live page and a
historical backtest: a trade is judged only against trades that were already
public on the day it was disclosed (``known_date``). A trade made in March but
disclosed in May cannot shape the baseline of a trade disclosed in April.

Every flag here is a *statistical* observation about one person's habits. None
of it is evidence of wrongdoing, and the explanations say so in plain words.
"""
from __future__ import annotations

import math
import os
from dataclasses import asdict, dataclass, replace
from typing import Any

import numpy as np
import pandas as pd

# Imported for its side effect: src/config.py calls load_dotenv() at import time,
# so the CONGRESS_PATTERNS_* thresholds below are read from .env.
from .. import config as _config  # noqa: F401
from ..notify.money import compact_usd, disclosed_range
from .repository import is_buy_transaction_type, is_sell_transaction_type

_DAY = np.timedelta64(1, "D")


# --------------------------------------------------------------------------- #
# Thresholds
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class BehaviourThresholds:
    """Every knob of the anomaly rules. Defaults are deliberately conservative.

    Each can be overridden by an environment variable (``CONGRESS_PATTERNS_`` +
    the upper-cased field name, e.g. ``CONGRESS_PATTERNS_SIZE_MULTIPLE=5``) and
    most by a query parameter on ``/api/patterns/behaviour``.
    """

    baseline_days: int = 365  # rolling window of the personal baseline
    min_baseline_trades: int = 6  # fewer trades than this = "not enough history"
    size_multiple: float = 4.0  # trade >= this many times the typical trade
    min_flag_amount: float = 15_001.0  # never flag trades below this midpoint
    direction_share: float = 0.85  # "nearly always buys" = >= 85% buys
    min_direction_trades: int = 10  # direction habit needs at least this many trades
    burst_days: int = 30  # length of the "busy spell" window
    burst_multiple: float = 3.0  # burst = this many times the usual pace
    burst_min_trades: int = 5  # and at least this many trades in the spell
    cluster_window_days: int = 14  # shared-timing window across politicians
    cluster_min_members: int = 3  # distinct politicians needed for a cluster
    # observed / expected politicians to call it unusual. 5, not 3: with hundreds of
    # stocks and a window every two weeks, 3x happens by chance often (188 of 244
    # clusters on the July 2026 data at 3x, against 24 judged normal).
    cluster_surprise: float = 5.0

    @classmethod
    def from_env(cls) -> "BehaviourThresholds":
        base = cls()
        overrides: dict[str, Any] = {}
        for name, default in asdict(base).items():
            raw = (os.getenv(f"CONGRESS_PATTERNS_{name.upper()}") or "").strip().replace(",", "")
            if not raw:
                continue
            try:
                value = type(default)(float(raw))
            except (TypeError, ValueError, OverflowError):
                continue
            if value > 0:
                overrides[name] = value
        return replace(base, **overrides)

    def with_overrides(self, **values: Any) -> "BehaviourThresholds":
        clean = {k: v for k, v in values.items() if v is not None}
        return replace(self, **clean) if clean else self

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# --------------------------------------------------------------------------- #
# Preparation
# --------------------------------------------------------------------------- #
def prepare_trades(frame: pd.DataFrame) -> pd.DataFrame:
    """Buys and sells with a disclosure date, a direction and a dollar size.

    ``known_date`` is the day the trade became public: the filing date, or the
    trade date in the rare rows (about 1 in 5,000) whose filing date precedes it.
    Exchanges and unknown types are dropped — they carry no direction.
    """
    if frame.empty:
        return pd.DataFrame()
    sub = frame.dropna(subset=["transaction_date", "filing_date"]).copy()
    sub = sub[sub["member"].astype(str).str.strip().ne("")]
    if sub.empty:
        return pd.DataFrame()
    is_buy = sub["transaction_type"].map(is_buy_transaction_type).astype(bool)
    is_sell = sub["transaction_type"].map(is_sell_transaction_type).astype(bool)
    sub = sub[is_buy | is_sell].copy()
    if sub.empty:
        return pd.DataFrame()
    sub["direction"] = np.where(is_buy.loc[sub.index], "buy", "sell")
    # Same rule as _patterns_analytics._amount_low_high, vectorised: a missing
    # side collapses onto the other, a reversed pair is swapped.
    lo = pd.to_numeric(sub["amount_low"], errors="coerce")
    hi = pd.to_numeric(sub["amount_high"], errors="coerce")
    lo, hi = lo.where(lo > 0), hi.where(hi > 0)
    lo, hi = lo.fillna(hi), hi.fillna(lo)
    sub["size_low"] = np.fmin(lo, hi).fillna(0.0)
    sub["size_high"] = np.fmax(lo, hi).fillna(0.0)
    sub["size"] = (sub["size_low"] + sub["size_high"]) / 2.0
    tx = pd.to_datetime(sub["transaction_date"]).dt.normalize()
    filed = pd.to_datetime(sub["filing_date"]).dt.normalize()
    sub["transaction_date"] = tx
    sub["known_date"] = filed.where(filed >= tx, tx)
    sub["ticker"] = sub["ticker"].fillna("").astype(str).str.strip().str.upper()
    return sub


# --------------------------------------------------------------------------- #
# Per-trade baseline (point in time)
# --------------------------------------------------------------------------- #
_BASELINE_COLUMNS = (
    "baseline_trades",
    "baseline_typical_size",
    "baseline_buy_share",
    "baseline_trades_per_month",
    "baseline_volume",
    "recent_trades",
    "recent_expected",
    "prior_ticker_trades",
    "prior_ticker_buys",
    "records_start",
)


def _member_baselines(g: pd.DataFrame, t: BehaviourThresholds) -> dict[str, np.ndarray]:
    tx = g["transaction_date"].to_numpy(dtype="datetime64[D]")
    kn = g["known_date"].to_numpy(dtype="datetime64[D]")
    size = g["size"].to_numpy(dtype=float)
    buy = (g["direction"] == "buy").to_numpy()
    tickers = g["ticker"].to_numpy(dtype=object)
    first_known = kn.min()
    n = len(g)
    out = {c: np.full(n, np.nan) for c in _BASELINE_COLUMNS if c != "records_start"}
    for i in range(n):
        k = kn[i]
        hist = (kn < k) & (tx >= k - t.baseline_days * _DAY)
        count = int(hist.sum())
        span = min(float(t.baseline_days), float((k - first_known) / _DAY))
        span = max(span, 30.0)
        out["baseline_trades"][i] = count
        if count:
            sizes = size[hist]
            out["baseline_typical_size"][i] = float(np.median(sizes))
            out["baseline_buy_share"][i] = float(buy[hist].mean())
            out["baseline_volume"][i] = float(sizes.sum())
        rate_per_day = count / span
        out["baseline_trades_per_month"][i] = rate_per_day * 30.44
        recent = (kn <= k) & (tx >= k - t.burst_days * _DAY) & (tx <= k)
        out["recent_trades"][i] = int(recent.sum())
        out["recent_expected"][i] = rate_per_day * t.burst_days
        ticker = tickers[i]
        if ticker:
            same = (kn < k) & (tickers == ticker)
            out["prior_ticker_trades"][i] = int(same.sum())
            out["prior_ticker_buys"][i] = int((same & buy).sum())
    return out


def _records_start(trades: pd.DataFrame) -> pd.Timestamp | None:
    if trades.empty:
        return None
    return pd.Timestamp(trades["known_date"].min())


def score_trades(frame: pd.DataFrame, thresholds: BehaviourThresholds) -> pd.DataFrame:
    """Every buy/sell with its point-in-time baseline, flags, score and explanation.

    ``frame`` is the full prepared transaction table (``repository.load_transactions``);
    the baseline must see every member's history, so do not pass a period slice.
    """
    trades = prepare_trades(frame)
    if trades.empty:
        return pd.DataFrame()
    trades = trades.sort_values(["member", "known_date", "transaction_date"])
    parts: list[pd.DataFrame] = []
    for _, g in trades.groupby("member", sort=False):
        stats = _member_baselines(g, thresholds)
        block = g.copy()
        for col, values in stats.items():
            block[col] = values
        parts.append(block)
    out = pd.concat(parts)
    out["records_start"] = _records_start(trades)
    return _apply_flags(out, thresholds)


def _apply_flags(df: pd.DataFrame, t: BehaviourThresholds) -> pd.DataFrame:
    enough = df["baseline_trades"] >= t.min_baseline_trades
    typical = df["baseline_typical_size"]
    ratio = df["size"] / typical.where(typical > 0)
    df["size_ratio"] = ratio
    df["size_flag"] = enough & (df["size"] >= t.min_flag_amount) & (ratio >= t.size_multiple)
    buy_share = df["baseline_buy_share"]
    habit = df["baseline_trades"] >= t.min_direction_trades
    df["direction_flag"] = habit & (
        ((df["direction"] == "sell") & (buy_share >= t.direction_share))
        | ((df["direction"] == "buy") & (buy_share <= 1.0 - t.direction_share))
    )
    df["burst_flag"] = (
        enough
        & (df["recent_trades"] >= t.burst_min_trades)
        & (df["recent_trades"] >= t.burst_multiple * df["recent_expected"].clip(lower=1.0))
    )
    df["has_history"] = enough
    df["unusual"] = df["size_flag"] | df["direction_flag"]
    df["score"] = [_score(row, t) for row in df[["size_flag", "size_ratio", "direction_flag", "burst_flag"]].itertuples(index=False)]
    df["level"] = df["score"].map(_level)
    # Explanations only for the rows a reader will see: the full table is ~20k rows.
    df["explanation"] = ""
    flagged = df["unusual"]
    if flagged.any():
        df.loc[flagged, "explanation"] = [_explain_trade(row, t) for _, row in df.loc[flagged].iterrows()]
    return df


def _score(row: Any, t: BehaviourThresholds) -> int:
    """0–100. Size carries most weight; a burst only adds to a trade already flagged."""
    size_flag, ratio, direction_flag, burst_flag = row
    points = 0.0
    if size_flag:
        points += 40 + min(30.0, 15.0 * math.log2(max(float(ratio) / t.size_multiple, 1.0)))
    if direction_flag:
        points += 25
    if points and burst_flag:
        points += 15
    return int(round(min(points, 100.0)))


def _level(score: int) -> str:
    if score >= 70:
        return "Very unusual"
    if score >= 40:
        return "Unusual"
    if score > 0:
        return "Worth a look"
    return ""


# --------------------------------------------------------------------------- #
# Plain-English explanations
# --------------------------------------------------------------------------- #
def _amount_text(row: pd.Series) -> str:
    raw = str(row.get("amount_range_raw") or "").strip()
    return raw or disclosed_range(row.get("size_low"), row.get("size_high")) or "an undisclosed amount"


def _asset_label(row: pd.Series) -> str:
    for col in ("ticker", "issuer_name", "asset_name_normalized", "asset_name_raw"):
        value = str(row.get(col) or "").strip()
        if value:
            return value
    return "this asset"


def _times(ratio: float) -> str:
    return f"{ratio:.0f}" if ratio >= 10 else f"{ratio:.1f}".rstrip("0").rstrip(".")


def _explain_trade(row: pd.Series, t: BehaviourThresholds) -> str:
    verb = "bought" if row["direction"] == "buy" else "sold"
    ticker = _asset_label(row)
    n = int(row["baseline_trades"])
    if n < t.min_baseline_trades:
        return (
            f"Not enough history to judge: only {n} earlier trade{'s' if n != 1 else ''} "
            "were public in the 12 months before this one."
        )
    sentences: list[str] = []
    if row["size_flag"]:
        sentences.append(
            f"They {verb} {_amount_text(row)} of {ticker}, about {_times(float(row['size_ratio']))} times "
            f"their typical trade of around {compact_usd(row['baseline_typical_size'])} "
            f"(based on {n:,} trades in the 12 months before this was made public)."
        )
    if row["direction_flag"]:
        buys = int(round(float(row["baseline_buy_share"]) * n))
        if row["direction"] == "sell":
            sentences.append(f"They usually buy: {buys} of their last {n} trades were purchases. This one is a sale.")
        else:
            sentences.append(f"They usually sell: {n - buys} of their last {n} trades were sales. This one is a purchase.")
    if row["unusual"] and row["burst_flag"]:
        sentences.append(
            f"It came during a busy spell: {int(row['recent_trades'])} trades in {t.burst_days} days, "
            f"against about {max(float(row['recent_expected']), 0.0):.1f} in a normal {t.burst_days} days."
        )
    if row["unusual"]:
        sentences.extend(_portfolio_context(row))
    if not sentences:
        return "In line with their usual trading."
    return " ".join(sentences)


def _portfolio_context(row: pd.Series) -> list[str]:
    """What the trade means for their disclosed trading, never for holdings we can't see."""
    notes: list[str] = []
    ticker = row.get("ticker") or ""
    prior = row.get("prior_ticker_trades")
    if ticker and pd.notna(prior):
        if row["direction"] == "buy" and int(prior) == 0:
            notes.append(f"It is their first {ticker} trade on record.")
        elif row["direction"] == "sell" and int(row.get("prior_ticker_buys") or 0) == 0:
            start = row.get("records_start")
            since = f" (our records start in {pd.Timestamp(start).year})" if pd.notna(start) else ""
            notes.append(
                f"No earlier purchase of {ticker} is on file{since}, so it was probably bought before that."
            )
    volume = row.get("baseline_volume")
    if pd.notna(volume) and float(volume) > 0:
        share = float(row["size"]) / (float(volume) + float(row["size"]))
        if share >= 0.25:
            notes.append(f"On its own it is about {share:.0%} of all the money they traded over that year, including this trade.")
    return notes


# --------------------------------------------------------------------------- #
# Busy spells (member level)
# --------------------------------------------------------------------------- #
def activity_bursts(scored: pd.DataFrame, t: BehaviourThresholds) -> pd.DataFrame:
    """One row per (politician, disclosure day) on which their pace broke the baseline."""
    if scored.empty:
        return pd.DataFrame()
    hits = scored[scored["burst_flag"]]
    if hits.empty:
        return pd.DataFrame()
    rows: list[dict[str, Any]] = []
    for (member, known), g in hits.groupby(["member", "known_date"], sort=False):
        recent = int(g["recent_trades"].max())
        expected = float(g["recent_expected"].iloc[0])
        per_month = float(g["baseline_trades_per_month"].iloc[0])
        tickers = sorted({x for x in g["ticker"].astype(str) if x})
        buys = int((g["direction"] == "buy").sum())
        sells = len(g) - buys
        rows.append(
            {
                "member": member,
                "chamber": g["chamber"].iloc[0],
                "party": g["party"].iloc[0],
                "known_date": known,
                "recent_trades": recent,
                "expected_trades": round(expected, 2),
                "pace_multiple": round(recent / max(expected, 1.0), 1),
                "trades_disclosed": len(g),
                "buys": buys,
                "sells": sells,
                "tickers": ", ".join(tickers[:8]) + (" …" if len(tickers) > 8 else ""),
                "explanation": (
                    f"{recent} trades in {t.burst_days} days, against about {expected:.1f} in a normal "
                    f"{t.burst_days} days (they averaged {per_month:.1f} a month over the previous year). "
                    f"This filing added {len(g)}: {buys} purchase{'s' if buys != 1 else ''} and "
                    f"{sells} sale{'s' if sells != 1 else ''}."
                ),
            }
        )
    return pd.DataFrame(rows).sort_values(["known_date", "pace_multiple"], ascending=[False, False])


def evaluation_window(
    scored: pd.DataFrame,
    *,
    window_days: int,
    as_of: pd.Timestamp | None = None,
) -> tuple[pd.DataFrame, pd.Timestamp | None]:
    """Trades made public in the ``window_days`` ending ``as_of`` (default: latest disclosure)."""
    if scored.empty:
        return scored, None
    end = pd.Timestamp(as_of).normalize() if as_of is not None else pd.Timestamp(scored["known_date"].max())
    start = end - pd.Timedelta(days=window_days)
    mask = (scored["known_date"] > start) & (scored["known_date"] <= end)
    return scored.loc[mask], end
