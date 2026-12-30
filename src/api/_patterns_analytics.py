"""Pattern-detection and breakdown analytics for the API layer."""
from __future__ import annotations

import json
import re

import pandas as pd

from ..ticker_sectors import UNKNOWN
from ..utils import is_non_equity_asset, normalize_key
from ._constants import COMMITTEES_JSON_PATH
from ._share_class import ticker_mask
from .repository import (
    is_buy_transaction_type,
    is_exchange_transaction_type,
    is_sell_transaction_type,
    transaction_type_display_label,
)


def newest_trade_date(frame: pd.DataFrame) -> pd.Timestamp:
    """Latest trade date that can be true; ``NaT`` when there is none.

    A filing can carry a typing error: one trade filed in December 2026 says
    February 2028. Taking the plain maximum started every "last 90 days" window
    there, and coordinated, spike and bipartisan tables all came out empty. A
    trade cannot be later than today or than the filing that reports it.
    """
    traded = pd.to_datetime(frame["transaction_date"], errors="coerce")
    possible = traded <= pd.Timestamp.today().normalize()
    if "filing_date" in frame.columns:
        filed = pd.to_datetime(frame["filing_date"], errors="coerce")
        possible &= filed.isna() | (traded <= filed)
    return traded[possible].max()


def dated_trades(frame: pd.DataFrame) -> pd.DataFrame:
    """Copy of the rows with a trade date, up to :func:`newest_trade_date`.

    A date only a day or two past its filing stays in: it moves no window.
    """
    return frame[frame["transaction_date"] <= newest_trade_date(frame)].copy()


def _positive_amount(value: object) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v > 0 else None


def _signed_amount_median(row: pd.Series) -> float:
    vals = [v for v in (_positive_amount(row.get("amount_low")), _positive_amount(row.get("amount_high"))) if v is not None]
    if not vals:
        return 0.0
    return float(pd.Series(vals).median())


def _amount_low_high(row: pd.Series) -> tuple[float, float]:
    """Return positive disclosure bounds, collapsing to one value when a side is missing."""
    lo = _positive_amount(row.get("amount_low"))
    hi = _positive_amount(row.get("amount_high"))
    if lo is None and hi is None:
        return 0.0, 0.0
    if lo is None:
        lo = hi
    if hi is None:
        hi = lo
    # After the collapses above, both sides are set whenever either was present.
    if lo is None or hi is None:
        return 0.0, 0.0
    if hi < lo:
        lo, hi = hi, lo
    return float(lo), float(hi)


def _signed_trade_bound(row: pd.Series, *, use_floor: bool) -> float:
    """Signed disclosure bound: floor = most bearish, ceiling = most bullish."""
    lo, hi = _amount_low_high(row)
    if lo == 0.0 and hi == 0.0:
        return 0.0
    tt = row.get("transaction_type", "")
    if is_buy_transaction_type(tt):
        return lo if use_floor else hi
    if is_sell_transaction_type(tt):
        return -hi if use_floor else -lo
    return 0.0


def signed_trade_floor(row: pd.Series) -> float:
    """Signed lower bound of a trade's disclosed range (most bearish / least bullish).

    Buys contribute ``+amount_low``; sells contribute ``-amount_high`` so a larger
    sell widens the band downward. Unknown types contribute 0.
    """
    return _signed_trade_bound(row, use_floor=True)


def signed_trade_ceiling(row: pd.Series) -> float:
    """Signed upper bound of a trade's disclosed range (most bullish / least bearish).

    Buys contribute ``+amount_high``; sells contribute ``-amount_low``. Unknown
    types contribute 0.
    """
    return _signed_trade_bound(row, use_floor=False)


def signed_trade_notional(row: pd.Series) -> float:
    med = _signed_amount_median(row)
    if med == 0:
        return 0.0
    tt = row.get("transaction_type", "")
    if is_buy_transaction_type(tt):
        return med
    if is_sell_transaction_type(tt):
        return -med
    return 0.0


def normalize_party(value: object) -> str:
    p = "" if value is None or (isinstance(value, float) and pd.isna(value)) else str(value).strip()
    if not p:
        return "Unknown"
    low = p.lower()
    if low.startswith("d") or "democrat" in low:
        return "Democrat"
    if low.startswith("r") or "republican" in low:
        return "Republican"
    if low.startswith("i") or "independent" in low:
        return "Independent"
    return p


# Hallmarks of a bond or note. "Call" on a debt instrument is the issuer's right
# to redeem it early ("CALLABLE", "CALL MAKE WHOLE", "PAR CALL"), not an option.
_DEBT_HALLMARKS = re.compile(
    r"\d+(?:\.\d+)?\s*%"
    r"|\bmake[\s-]+whole\b|\bcallable\b|\bpar\s+call\b"
    r"|\bnotes?\b|\bmtn\b|\bbonds?\b|\bbds\b|\bgo\b|\brev(?:enue)?s?\b"
    r"|\bdue\s+\d|\bmaturing\b|\btreasury\b",
    re.IGNORECASE,
)

# Names that contain an option word without being an option.
_OPTION_WORD_FALSE_FRIENDS = re.compile(
    r"\bcommon\s+stock\b|\betf\b|\bcovered\s+call\b|\boption\s+(?:income|care)\b",
    re.IGNORECASE,
)

_OPTION_FORM_CODE = re.compile(r"\[OP\]")
_NON_OPTION_ASSET_TYPES = frozenset({"etf", "bond", "mutual_fund", "annuity", "structured_note"})
_PUT_WORD = re.compile(r"\bputs?\b", re.IGNORECASE)
_CALL_WORD = re.compile(r"\bcalls?\b", re.IGNORECASE)
_OPTION_WORD = re.compile(r"\boptions?\b", re.IGNORECASE)


def looks_like_debt_security(text: str) -> bool:
    """True when an asset name reads like a bond, note or Treasury."""
    return bool(text) and (
        bool(_DEBT_HALLMARKS.search(text)) or is_non_equity_asset("", text)
    )


def classify_option_side(row: pd.Series) -> str:
    """``Call`` / ``Put`` / ``Option`` for options contracts, ``Stock`` otherwise.

    Matches whole words only: a substring test reads *Super Micro Comput·er*
    as a put and every callable municipal bond as a call, which once made
    roughly four in ten "options" something else.
    """
    asset_type = str(row.get("asset_type", "") or "").strip().lower()
    if asset_type in _NON_OPTION_ASSET_TYPES:
        return "Stock"
    names = " ".join(
        str(row.get(col, "") or "")
        for col in ("asset_name_raw", "asset_name_normalized", "issuer_name")
    )
    # The House form marks an option with the code [OP] after the share's own name
    # ("NVIDIA Corporation - Common Stock (NVDA) [OP]"), so the code is read first.
    if _OPTION_FORM_CODE.search(names):
        return "Put" if _PUT_WORD.search(names) else "Call" if _CALL_WORD.search(names) else "Option"
    if _OPTION_WORD_FALSE_FRIENDS.search(names) or looks_like_debt_security(names):
        return "Stock"
    text = f"{asset_type} {names}"
    if _PUT_WORD.search(text):
        return "Put"
    if _CALL_WORD.search(text):
        return "Call"
    if "option" in asset_type or _OPTION_WORD.search(names):
        return "Option"
    return "Stock"


#: Wordings :func:`looks_like_debt_security` does not know, all found in real filings.
_MORE_DEBT = re.compile(r"\btreas\b|\bmatur|\bdue\b|\bmat$", re.IGNORECASE)


def is_share_or_fund(row: pd.Series) -> bool:
    """False for options and for bonds stored under the issuing company's ticker.

    "DELL INTL LLC Rate/Coupon: 5.6% Matures: 2033" is stored as equity in DELL.
    A name with a fixed rate is not the common share, preferred shares included.
    A fund may hold bonds and say so in its name, but it has a price of its own.
    """
    ticker = str(row.get("ticker") or "").strip()
    asset_type = str(row.get("asset_type") or "").strip().lower()
    name = str(row.get("asset_name_raw") or "")
    if asset_type in ("bond", "structured_note", "annuity"):
        return False
    if is_non_equity_asset(ticker, name) or classify_option_side(row) != "Stock":
        return False
    if asset_type in ("etf", "mutual_fund"):
        return True
    name = name.replace(f"({ticker})", "")  # Grocery Outlet's "(GO)" is not a general obligation bond
    return not (looks_like_debt_security(name) or _MORE_DEBT.search(name))


def add_trade_categories(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["option_side"] = out.apply(classify_option_side, axis=1)
    tt = out["transaction_type"]
    out["is_buy"] = tt.map(is_buy_transaction_type)
    out["is_sell"] = tt.map(is_sell_transaction_type)
    out["party_label"] = out["party"].map(normalize_party) if "party" in out.columns else "Unknown"
    return out


def member_leaderboard(frame: pd.DataFrame) -> pd.DataFrame:
    """Per-member leaderboard rows for the active slice.

    One row per distinct filer with: trade count, distinct resolved ticker
    count, summed amount range, chamber/party/state. Sorted by trade count
    then amount_high (desc). Empty when ``frame`` is empty.
    """
    if frame.empty:
        return pd.DataFrame()
    leaderboard = (
        frame.groupby("member", as_index=False)
        .agg(
            trades=("member", "size"),
            tickers=(
                "ticker",
                lambda s: s.astype(str).str.strip().replace("", pd.NA).nunique(),
            ),
            amount_low=("amount_low", lambda s: float(pd.to_numeric(s, errors="coerce").sum(skipna=True))),
            amount_high=("amount_high", lambda s: float(pd.to_numeric(s, errors="coerce").sum(skipna=True))),
            chamber=("chamber", "first"),
            party=("party", "first"),
            state=("state", "first"),
        )
        .sort_values(["trades", "amount_high"], ascending=[False, False])
    )
    if "party" in leaderboard.columns:
        leaderboard["party"] = leaderboard["party"].map(normalize_party)
    return leaderboard


def member_ticker_breakdown(frame: pd.DataFrame, member: str) -> pd.DataFrame:
    sub = frame.loc[frame["member"].astype(str) == str(member)].copy()
    if sub.empty:
        return pd.DataFrame()
    sub = add_trade_categories(sub)
    issuer_col = "issuer_name" if "issuer_name" in sub.columns else None
    # Lazy import to avoid a circular import at module load.
    from ._tickers_analytics import trade_return_metrics, weighted_aggregate_return

    rows: list[dict[str, object]] = []
    for ticker, g in sub.groupby("ticker", observed=True):
        t = str(ticker).strip()
        if not t:
            continue
        issuer = ""
        if issuer_col:
            non_empty = g[issuer_col].dropna().astype(str).str.strip()
            non_empty = non_empty[non_empty != ""]
            if not non_empty.empty:
                issuer = non_empty.iloc[0]
        metrics = trade_return_metrics(g)
        agg_metric = weighted_aggregate_return(metrics)
        rows.append(
            {
                "ticker": t,
                "issuer_name": issuer,
                "buy": int(g["is_buy"].sum()),
                "sell": int(g["is_sell"].sum()),
                "call": int((g["option_side"] == "Call").sum()),
                "put": int((g["option_side"] == "Put").sum()),
                "exchange": int(g["transaction_type"].map(is_exchange_transaction_type).sum()),
                "trades": len(g),
                "amount_low_sum": float(g["amount_low"].sum(skipna=True)),
                "amount_high_sum": float(g["amount_high"].sum(skipna=True)),
                "first_trade": g["transaction_date"].min(),
                "last_trade": g["transaction_date"].max(),
                "return_pct": agg_metric["return_pct"] if agg_metric else None,
                "return_trade_count": agg_metric["trade_count"] if agg_metric else 0,
            }
        )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values(["trades", "amount_high_sum"], ascending=[False, False])


# Columns the members/transaction-list payload surfaces to the frontend.
_MEMBER_TRANSACTION_COLUMNS: tuple[str, ...] = (
    "ticker",
    "issuer_name",
    "transaction_type",
    "transaction_type_label",
    "transaction_date",
    "filing_date",
    "amount_low",
    "amount_high",
    "amount_range_raw",
    "disclosure_url",
    "read_from",
    "price_trade",
    "price_session",
    "price_asof",
    "price_asof_session",
    "return_pct",
    "est_pnl_usd",
    "is_non_equity",
)


def member_transactions(frame: pd.DataFrame, member: str) -> pd.DataFrame:
    """One row per transaction for ``member`` in ``frame`` (newest first).

    Mirrors the per-trade column set exposed by ``ticker_profile``'s
    ``transactions`` list (date, type, ticker, amount range, return) so the
    Members drill-down can show a true trade-by-trade history instead of a
    per-ticker rollup.

    Per-trade return metrics come from the local Polygon cache only — same
    offline-friendly contract as the Tickers page.
    """
    sub = frame.loc[frame["member"].astype(str) == str(member)].copy()
    if sub.empty:
        return pd.DataFrame(columns=list(_MEMBER_TRANSACTION_COLUMNS))
    sub = add_trade_categories(sub)
    if "transaction_type_label" not in sub.columns:
        sub["transaction_type_label"] = sub["transaction_type"].map(transaction_type_display_label)

    keep = [c for c in _MEMBER_TRANSACTION_COLUMNS if c in sub.columns]
    out = sub[keep].copy()
    out = out.sort_values(["transaction_date", "ticker"], ascending=[False, True]).reset_index(drop=True)

    # Group per ticker so the single-ticker Polygon helper can be reused.
    from ._tickers_analytics import trade_return_metrics

    if not out.empty and "ticker" in out.columns:
        metric_keys = (
            "price_trade",
            "price_session",
            "price_asof",
            "price_asof_session",
            "return_pct",
            "est_pnl_usd",
            "is_non_equity",
        )
        for idx_block in out.groupby("ticker", observed=True).groups.values():
            block = out.loc[idx_block]
            metrics = trade_return_metrics(block)
            if len(metrics) != len(block):
                continue
            for row_label, m in zip(idx_block, metrics, strict=True):
                for key in metric_keys:
                    if key in _MEMBER_TRANSACTION_COLUMNS and key in m:
                        out.at[row_label, key] = m.get(key)
    return out


def ticker_member_breakdown(frame: pd.DataFrame, ticker: str) -> pd.DataFrame:
    sub = frame.loc[ticker_mask(frame, ticker)].copy()
    if sub.empty:
        return pd.DataFrame()
    sub = add_trade_categories(sub)
    rows: list[dict[str, object]] = []
    for member, g in sub.groupby("member", observed=True):
        rows.append(
            {
                "member": member,
                "chamber": g["chamber"].iloc[0] if "chamber" in g.columns else "",
                "party": g["party_label"].iloc[0] if "party_label" in g.columns else "",
                "buy": int(g["is_buy"].sum()),
                "sell": int(g["is_sell"].sum()),
                "call": int((g["option_side"] == "Call").sum()),
                "put": int((g["option_side"] == "Put").sum()),
                "exchange": int(g["transaction_type"].map(is_exchange_transaction_type).sum()),
                "trades": len(g),
                "amount_low_sum": float(g["amount_low"].sum(skipna=True)),
                "amount_high_sum": float(g["amount_high"].sum(skipna=True)),
                "first_trade": g["transaction_date"].min(),
                "last_trade": g["transaction_date"].max(),
            }
        )
    return pd.DataFrame(rows).sort_values(["trades", "amount_high_sum"], ascending=[False, False])


def detect_coordinated_trades(
    frame: pd.DataFrame,
    *,
    window_days: int = 90,
    min_members: int = 2,
) -> pd.DataFrame:
    sub = dated_trades(frame)
    sub = add_trade_categories(sub)
    sub = sub[sub["ticker"].astype(str).str.strip() != ""]
    if sub.empty:
        return pd.DataFrame()
    max_date = sub["transaction_date"].max()
    cutoff = max_date - pd.Timedelta(days=window_days)
    recent = sub[sub["transaction_date"] >= cutoff]
    results: list[dict[str, object]] = []
    for ticker, g in recent.groupby("ticker", observed=True):
        buys = g[g["is_buy"]]
        sells = g[g["is_sell"]]
        buy_members = buys["member"].nunique()
        sell_members = sells["member"].nunique()
        if buy_members >= min_members:
            results.append(
                {
                    "ticker": ticker,
                    "pattern": "Coordinated buy",
                    "members": buy_members,
                    "member_names": ", ".join(sorted(buys["member"].astype(str).unique())),
                    "trades": len(buys),
                    "date_from": buys["transaction_date"].min(),
                    "date_to": buys["transaction_date"].max(),
                }
            )
        if sell_members >= min_members:
            results.append(
                {
                    "ticker": ticker,
                    "pattern": "Coordinated sell",
                    "members": sell_members,
                    "member_names": ", ".join(sorted(sells["member"].astype(str).unique())),
                    "trades": len(sells),
                    "date_from": sells["transaction_date"].min(),
                    "date_to": sells["transaction_date"].max(),
                }
            )
    if not results:
        return pd.DataFrame()
    return pd.DataFrame(results).sort_values(["members", "trades"], ascending=[False, False])


def coordinated_pattern_transactions(
    frame: pd.DataFrame,
    *,
    ticker: str,
    pattern: str,
    window_days: int = 90,
) -> pd.DataFrame:
    """Return disclosure rows that match one coordinated buy/sell pattern row."""
    sub = dated_trades(frame)
    sub = add_trade_categories(sub)
    sub = sub[sub["ticker"].astype(str).str.strip() != ""]
    if sub.empty:
        return pd.DataFrame()
    max_date = sub["transaction_date"].max()
    cutoff = max_date - pd.Timedelta(days=window_days)
    recent = sub[(sub["transaction_date"] >= cutoff) & (sub["ticker"].astype(str) == str(ticker))]
    if pattern == "Coordinated buy":
        out = recent[recent["is_buy"]]
    elif pattern == "Coordinated sell":
        out = recent[recent["is_sell"]]
    else:
        return pd.DataFrame()
    return out.sort_values(["transaction_date", "member"], ascending=[True, True])


def call_put_monthly(frame: pd.DataFrame) -> pd.DataFrame:
    sub = dated_trades(frame)
    sub = add_trade_categories(sub)
    sub = sub[sub["option_side"].isin(["Call", "Put"])]
    if sub.empty:
        return pd.DataFrame()
    sub["month"] = sub["transaction_date"].dt.to_period("M").dt.to_timestamp()
    agg = (
        sub.groupby(["month", "option_side"], observed=True)
        .size()
        .reset_index(name="transactions")
        .sort_values("month")
    )
    return agg


def sector_monthly(frame: pd.DataFrame) -> pd.DataFrame:
    """Month × sector transaction counts (empty sector labels dropped)."""
    sub = dated_trades(frame)
    if sub.empty or "sector" not in sub.columns:
        return pd.DataFrame()
    sub["sector"] = sub["sector"].fillna("").astype(str).str.strip()
    sub = sub[sub["sector"] != ""]
    if sub.empty:
        return pd.DataFrame()
    sub["month"] = pd.to_datetime(sub["transaction_date"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    sub = sub.dropna(subset=["month"])
    if sub.empty:
        return pd.DataFrame()
    return (
        sub.groupby(["month", "sector"], observed=True)
        .size()
        .reset_index(name="transactions")
        .sort_values(["month", "sector"])
    )


def _ticker_monthly_sparkline(sub: pd.DataFrame, ticker: str) -> list[dict[str, object]]:
    """Continuous monthly disclosure counts for one ticker (oldest → newest)."""
    t = sub[sub["ticker"].astype(str) == str(ticker)].copy()
    if t.empty:
        return []
    t["month"] = pd.to_datetime(t["transaction_date"], errors="coerce").dt.to_period("M").dt.to_timestamp()
    t = t.dropna(subset=["month"])
    if t.empty:
        return []
    counts = t.groupby("month").size()
    start = counts.index.min()
    end = counts.index.max()
    full_idx = pd.period_range(start.to_period("M"), end.to_period("M"), freq="M").to_timestamp()
    filled = counts.reindex(full_idx, fill_value=0)
    return [{"month": month, "value": int(value)} for month, value in filled.items()]


def volume_anomalies(frame: pd.DataFrame, *, recent_days: int = 90) -> pd.DataFrame:
    sub = dated_trades(frame)
    sub = sub[sub["ticker"].astype(str).str.strip() != ""]
    if sub.empty:
        return pd.DataFrame()
    max_date = sub["transaction_date"].max()
    recent_cut = max_date - pd.Timedelta(days=recent_days)
    hist = sub[sub["transaction_date"] < recent_cut]
    recent = sub[sub["transaction_date"] >= recent_cut]
    if recent.empty:
        return pd.DataFrame()
    hist_counts = hist.groupby("ticker", observed=True).size()
    recent_counts = recent.groupby("ticker", observed=True).size()
    hist_months = max(1, (recent_cut - sub["transaction_date"].min()).days / 30.0)
    recent_months = recent_days / 30.0
    rows: list[dict[str, object]] = []
    for ticker, recent_n in recent_counts.items():
        hist_n = int(hist_counts.get(ticker, 0))
        prior_per_month = hist_n / hist_months if hist_n else 0.0
        recent_per_month = recent_n / recent_months
        spike_ratio = recent_per_month / prior_per_month if prior_per_month > 0 else float(recent_n)
        if recent_n >= 3 and (prior_per_month == 0 or spike_ratio >= 2.0):
            rows.append(
                {
                    "ticker": ticker,
                    "recent_disclosures": int(recent_n),
                    "recent_per_month": round(recent_per_month, 2),
                    "prior_per_month": round(prior_per_month, 2),
                    "spike_ratio": round(spike_ratio, 2),
                    "sparkline": _ticker_monthly_sparkline(sub, str(ticker)),
                }
            )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("spike_ratio", ascending=False)


def bipartisan_tickers(frame: pd.DataFrame, *, window_days: int = 90) -> pd.DataFrame:
    sub = dated_trades(frame)
    sub = add_trade_categories(sub)
    sub = sub[sub["ticker"].astype(str).str.strip() != ""]
    if sub.empty or "party_label" not in sub.columns:
        return pd.DataFrame()
    max_date = sub["transaction_date"].max()
    cutoff = max_date - pd.Timedelta(days=window_days)
    recent = sub[sub["transaction_date"] >= cutoff]
    rows: list[dict[str, object]] = []
    for ticker, g in recent.groupby("ticker", observed=True):
        parties = {p for p in g["party_label"].unique() if p in ("Democrat", "Republican")}
        if len(parties) < 2:
            continue
        rows.append(
            {
                "ticker": ticker,
                "members": g["member"].nunique(),
                "democrat_trades": int((g["party_label"] == "Democrat").sum()),
                "republican_trades": int((g["party_label"] == "Republican").sum()),
                "member_names": ", ".join(sorted(g["member"].astype(str).unique())),
                "date_from": g["transaction_date"].min(),
                "date_to": g["transaction_date"].max(),
            }
        )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("members", ascending=False)


def _committee_jurisdiction_sectors(
    committee: str,
    committee_sector_map: dict[str, list[str]],
) -> set[str]:
    sectors = committee_sector_map.get(committee.strip())
    if sectors:
        return set(sectors)
    key = normalize_key(committee)
    for name, values in committee_sector_map.items():
        if normalize_key(name) == key:
            return set(values)
    return set()


def _matching_committees_for_trade(
    sector: str,
    committees: list[str],
    committee_sector_map: dict[str, list[str]],
) -> list[str]:
    sector_value = str(sector or "").strip()
    if not sector_value or not committees:
        return []
    matches: list[str] = []
    for committee in committees:
        if sector_value in _committee_jurisdiction_sectors(committee, committee_sector_map):
            matches.append(committee)
    return matches


def score_committee_relevance(
    frame: pd.DataFrame,
    committee_assignments: dict[str, list[str]],
    committee_sector_map: dict[str, list[str]],
) -> pd.DataFrame:
    """Score each trade for committee-sector overlap (enterprising-trade signal)."""
    if frame.empty or not committee_assignments:
        return pd.DataFrame()
    sub = frame.copy()
    if "sector" not in sub.columns:
        sub["sector"] = ""
    rows: list[dict[str, object]] = []
    for _, row in sub.iterrows():
        member = str(row.get("member") or "").strip()
        member_key = normalize_key(member)
        committees = committee_assignments.get(member_key, [])
        sector = str(row.get("sector") or "").strip()
        matching = _matching_committees_for_trade(sector, committees, committee_sector_map)
        rows.append(
            {
                "member": member,
                "chamber": row.get("chamber", ""),
                "party": row.get("party", ""),
                "ticker": row.get("ticker", ""),
                "sector": sector,
                "industry": row.get("industry", ""),
                "committees": ", ".join(committees),
                "matching_committees": ", ".join(matching),
                "overlap_score": 1 if matching else 0,
                "transaction_date": row.get("transaction_date"),
                "transaction_type": row.get("transaction_type", ""),
                "transaction_type_label": row.get("transaction_type_label", ""),
                "amount_range_raw": row.get("amount_range_raw", ""),
                "issuer_name": row.get("issuer_name", ""),
                "asset_name_raw": row.get("asset_name_raw", ""),
                "filing_date": row.get("filing_date"),
            }
        )
    if not rows:
        return pd.DataFrame()
    out = pd.DataFrame(rows)
    if "transaction_date" in out.columns:
        out = out.sort_values(["overlap_score", "transaction_date"], ascending=[False, False])
    else:
        out = out.sort_values("overlap_score", ascending=False)
    return out


def summarize_committee_relevance(scored: pd.DataFrame) -> pd.DataFrame:
    """Aggregate committee overlap stats per member."""
    if scored.empty:
        return pd.DataFrame()
    rows: list[dict[str, object]] = []
    for member, g in scored.groupby("member", observed=True):
        total = len(g)
        relevant = int((g["overlap_score"] > 0).sum())
        rel_pct = round(100.0 * relevant / total, 1) if total else 0.0
        rel_rows = g[g["overlap_score"] > 0]
        top_committee = ""
        top_sector = ""
        if not rel_rows.empty and "matching_committees" in rel_rows.columns:
            committee_counts: dict[str, int] = {}
            sector_counts: dict[str, int] = {}
            for _, r in rel_rows.iterrows():
                for c in str(r.get("matching_committees") or "").split(","):
                    c = c.strip()
                    if c:
                        committee_counts[c] = committee_counts.get(c, 0) + 1
                s = str(r.get("sector") or "").strip()
                if s:
                    sector_counts[s] = sector_counts.get(s, 0) + 1
            if committee_counts:
                top_committee = max(committee_counts, key=committee_counts.get)
            if sector_counts:
                top_sector = max(sector_counts, key=sector_counts.get)
        rows.append(
            {
                "member": member,
                "chamber": g["chamber"].iloc[0] if "chamber" in g.columns else "",
                "party": g["party"].iloc[0] if "party" in g.columns else "",
                "total_trades": total,
                "relevant_trades": relevant,
                "relevance_pct": rel_pct,
                "top_committee": top_committee,
                "top_sector": top_sector,
            }
        )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values(
        ["relevant_trades", "relevance_pct", "total_trades"],
        ascending=[False, False, False],
    )


def committee_relevant_trades(scored: pd.DataFrame) -> pd.DataFrame:
    """Return only trades with committee-sector overlap."""
    if scored.empty:
        return pd.DataFrame()
    return scored.loc[scored["overlap_score"] > 0].copy()


def member_committee_relevant_transactions(
    frame: pd.DataFrame,
    member: str,
    committee_assignments: dict[str, list[str]],
    committee_sector_map: dict[str, list[str]],
) -> pd.DataFrame:
    """Full transaction rows for one member's committee-relevant trades in the slice."""
    member_name = str(member).strip()
    if frame.empty or not member_name or not committee_assignments:
        return pd.DataFrame()
    member_frame = frame.loc[frame["member"].astype(str) == member_name]
    if member_frame.empty:
        return pd.DataFrame()
    scored = score_committee_relevance(member_frame, committee_assignments, committee_sector_map)
    relevant = committee_relevant_trades(scored)
    if relevant.empty:
        return pd.DataFrame()
    merge_keys = [
        c
        for c in (
            "member",
            "ticker",
            "transaction_date",
            "transaction_type",
            "amount_low",
            "amount_high",
            "asset_name_raw",
            "doc_id",
        )
        if c in member_frame.columns and c in relevant.columns
    ]
    if not merge_keys:
        merge_keys = ["member", "ticker", "transaction_date"]
    overlap_cols = [c for c in ("matching_committees",) if c in relevant.columns]
    return member_frame.merge(
        relevant[merge_keys + overlap_cols].drop_duplicates(subset=merge_keys),
        on=merge_keys,
        how="inner",
        suffixes=("", "_overlap"),
    )


def committee_relevance_coverage(
    frame: pd.DataFrame, committee_assignments: dict[str, list[str]]
) -> dict[str, float]:
    """Coverage stats for the committee relevance card."""
    if frame.empty:
        return {"member_coverage_pct": 0.0, "sector_coverage_pct": 0.0, "members_mapped": 0}
    members = frame["member"].astype(str).unique()
    mapped = sum(1 for m in members if normalize_key(m) in committee_assignments)
    member_cov = round(100.0 * mapped / len(members), 1) if len(members) else 0.0
    if "sector" in frame.columns:
        with_sector = (~frame["sector"].fillna("").astype(str).str.strip().isin(["", UNKNOWN])).sum()
        sector_cov = round(100.0 * with_sector / len(frame), 1) if len(frame) else 0.0
    else:
        sector_cov = 0.0
    return {
        "member_coverage_pct": member_cov,
        "sector_coverage_pct": sector_cov,
        "members_mapped": mapped,
    }


# --------------------------------------------------------------------------- #
# Committee assignments loader (ported from dashboard_shared.data)
# --------------------------------------------------------------------------- #
_committees_cache_key: str | None = None
_committees_cache_data: dict[str, list[str]] | None = None


def _committees_mtime_key() -> str:
    if COMMITTEES_JSON_PATH.exists():
        return str(COMMITTEES_JSON_PATH.stat().st_mtime_ns)
    return "missing"


def load_committee_assignments_live() -> dict[str, list[str]]:
    """Return normalized member name -> committee list from data/committees.json."""
    global _committees_cache_key, _committees_cache_data
    key = _committees_mtime_key()
    if key != _committees_cache_key:
        _committees_cache_key = key
        _committees_cache_data = None
    if _committees_cache_data is not None:
        return _committees_cache_data

    if not COMMITTEES_JSON_PATH.exists():
        _committees_cache_data = {}
        return _committees_cache_data

    payload = json.loads(COMMITTEES_JSON_PATH.read_text(encoding="utf-8"))
    assignments = payload.get("assignments") or []
    out: dict[str, list[str]] = {}
    for row in assignments:
        if not isinstance(row, dict):
            continue
        name = str(row.get("member_name") or "").strip()
        committees = row.get("committees") or []
        if not name or not isinstance(committees, list):
            continue
        norm = normalize_key(name)
        cleaned = [str(c).strip() for c in committees if str(c).strip()]
        if norm:
            out[norm] = cleaned
    _committees_cache_data = out
    return out


def member_activity_timeline(
    frame: pd.DataFrame,
    member: str,
    *,
    top_n: int = 25,
) -> dict[str, object]:
    """Scatter rows for one member's activity-over-time chart (y = ticker).

    Mirrors ``dashboard_shared.charts._build_member_activity_timeline``.
    """
    sub = frame.loc[frame["member"].astype(str) == str(member)].copy()
    sub = sub.dropna(subset=["transaction_date"])
    sub = sub[sub["ticker"].astype(str).str.strip() != ""]
    if sub.empty:
        return {
            "member": member,
            "truncated": False,
            "truncate_note": "",
            "tickers": [],
            "rows": [],
        }

    truncate_note = ""
    truncated = False
    ticker_counts = sub.groupby("ticker", observed=True).size().sort_values(ascending=False)
    total_tickers = len(ticker_counts)
    if total_tickers > top_n:
        keep = ticker_counts.head(top_n).index.tolist()
        sub = sub.loc[sub["ticker"].isin(keep)]
        truncated = True
        truncate_note = (
            f"Showing the {top_n} most-traded tickers ({total_tickers} total in this slice). "
            "See By ticker above for the full breakdown."
        )

    ticker_order = (
        sub.groupby("ticker", observed=True)["transaction_date"]
        .max()
        .sort_values(ascending=False)
        .index.tolist()
    )

    sub = sub.copy()
    sub["transaction_type_label"] = sub["transaction_type"].map(transaction_type_display_label)
    cols = [
        "ticker",
        "transaction_date",
        "transaction_type",
        "transaction_type_label",
        "amount_range_raw",
        "issuer_name",
    ]
    present = [c for c in cols if c in sub.columns]
    out = sub[present].sort_values(["transaction_date", "ticker"], ascending=[True, True])

    rows: list[dict[str, object]] = []
    for _, row in out.iterrows():
        rec: dict[str, object] = {}
        for col in present:
            val = row[col]
            if col == "transaction_date" and pd.notna(val):
                rec[col] = pd.Timestamp(val).strftime("%Y-%m-%d")
            else:
                rec[col] = val if not (isinstance(val, float) and pd.isna(val)) else None
        rows.append(rec)

    return {
        "member": member,
        "truncated": truncated,
        "truncate_note": truncate_note,
        "tickers": [str(t) for t in ticker_order],
        "rows": rows,
    }
