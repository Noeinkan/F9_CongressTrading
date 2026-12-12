"""Structured notes are not the issuer's stock; per-trade returns read honestly.

Regression for the McCormick case: Goldman Sachs structured notes linked to the
S&P 500 and MSCI EAFE showed up as GS share purchases, with a GS P&L, and
recent rows read 0% because no price existed yet after the trade.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from src.api._tickers_analytics import _metrics_from_bars, _signed_return, weighted_aggregate_return
from src.api.repository import _prepare_transactions
from src.parse_ptr import _dedupe_rows
from src.ticker_lookup import infer_asset_type
from src.utils import is_non_equity_asset, is_structured_product, make_transaction_source_hash


@pytest.mark.parametrize(
    "asset",
    [
        "GOLDMAN SACHS GROUP INC [GS Managed Structured Note Strategy S&P 500 Linked Note] (GS)",
        "GS Managed Structured Note Strategy MSCI EAFE Linked Note",
        "Goldman Sachs MTN 4/29/2030",
        "Citigroup MTN 9/1/2026 [CS]",
        "MCDONALDS CORP MTN CALL",
        "Prudential Finl Inc Medium Term",
        "JPMorgan Chase Financial Co Autocallable Contingent Coupon Notes",
        "Morgan Stanley Market-Linked Notes due 2029",
        "Barclays Buffered Notes on the S&P 500",
        "BofA Finance Principal Protected Notes",
    ],
)
def test_structured_products_are_recognised(asset: str) -> None:
    assert is_structured_product(asset)
    assert is_non_equity_asset("GS", asset)


@pytest.mark.parametrize(
    "asset",
    [
        "Goldman Sachs Group, Inc. (GS) [ST]",
        "Morgan Stanley (MS) [ST]",
        "iShares International Inflation-Linked",
        "LinkedIn Corp (LNKD) [ST]",
        "Apple Inc. - Common Stock (AAPL) [ST]",
        "",
    ],
)
def test_shares_and_funds_are_not_structured_products(asset: str) -> None:
    assert not is_structured_product(asset)


def test_house_bond_codes_are_non_equity_but_stock_code_is_not() -> None:
    assert is_non_equity_asset("V", "Visa Inc. [CS]")
    assert is_non_equity_asset("UTEN", "Treasury Note 10/31/2026 [GS]")
    assert not is_non_equity_asset("GS", "Goldman Sachs Group, Inc. (GS) [ST]")


def test_callable_note_is_not_an_option() -> None:
    assert infer_asset_type("MCDONALDS CORP MTN CALL", "MCD") == "structured_note"


def test_resolver_gives_a_structured_note_no_ticker() -> None:
    from src.db import get_connection, init_db
    from src.ticker_lookup import resolve_asset

    conn = get_connection()
    try:
        init_db(conn)
        out = resolve_asset(conn, "GOLDMAN SACHS GROUP INC [GS Managed Structured Note Strategy S&P 500 Linked Note] (GS)")
    finally:
        conn.close()
    assert out["ticker"] is None
    assert out["asset_type"] == "structured_note"
    assert out["review_status"] == "exact_match"
    assert out["sector"] == "Fixed Income"


def test_stored_rows_lose_the_issuer_ticker_at_read_time() -> None:
    frame = pd.DataFrame(
        {
            "ticker": ["GS", "GS"],
            "asset_name_raw": [
                "GOLDMAN SACHS GROUP INC [GS Managed Structured Note Strategy S&P 500 Linked Note] (GS)",
                "Goldman Sachs Group, Inc. (GS) [ST]",
            ],
            "asset_type": ["equity", "equity"],
            "sector": ["Financials", "Financials"],
            "transaction_type": ["P", "P"],
            "chamber": ["Senate", "Senate"],
            "doc_id": ["a", "b"],
        }
    )
    out = _prepare_transactions(frame)
    assert out["ticker"].tolist() == ["", "GS"]
    assert out["asset_type"].tolist() == ["structured_note", "equity"]
    assert out["asset_name_raw"].iloc[0].startswith("GOLDMAN SACHS GROUP INC [GS Managed")


def test_sell_return_shares_the_sign_of_its_pnl() -> None:
    # Price up 10% after the sale: a gain given up, negative in both columns.
    ret, pnl = _signed_return("S", 100.0, 110.0, 1_000.0)
    assert ret == pytest.approx(-10.0) and pnl == pytest.approx(-100.0)
    ret, pnl = _signed_return("S (partial)", 100.0, 90.0, 1_000.0)
    assert ret == pytest.approx(10.0) and pnl == pytest.approx(100.0)
    ret, pnl = _signed_return("P", 100.0, 110.0, 1_000.0)
    assert ret == pytest.approx(10.0) and pnl == pytest.approx(100.0)
    ret, pnl = _signed_return("E", 100.0, 110.0, 1_000.0)
    assert ret == pytest.approx(10.0) and pnl is None


def _txn(day: str, typ: str = "P") -> dict:
    return {
        "ticker": "GS",
        "asset_name_raw": "Goldman Sachs Group, Inc. (GS) [ST]",
        "transaction_date": pd.Timestamp(day),
        "transaction_type": typ,
        "amount_low": 100_001,
        "amount_high": 250_000,
    }


def test_trade_after_the_last_cached_price_has_no_return() -> None:
    bars = [(date(2026, 11, 2), 880.0), (date(2026, 11, 3), 890.0)]
    metrics = _metrics_from_bars(
        pd.DataFrame([_txn("2026-11-02"), _txn("2026-11-10")]), bars, as_of=date(2026, 12, 11)
    )
    assert metrics[0]["return_pct"] == pytest.approx((890 / 880 - 1) * 100, rel=1e-3)
    assert "return_pct" not in metrics[1]


def test_aggregate_return_is_weighted_by_capital_not_by_pnl() -> None:
    metrics = [
        {"return_pct": 20.0, "est_pnl_usd": 20_000.0, "notional_usd": 100_000.0},
        {"return_pct": -5.0, "est_pnl_usd": -5_000.0, "notional_usd": 100_000.0},
    ]
    assert weighted_aggregate_return(metrics)["return_pct"] == pytest.approx(7.5)


def test_aggregate_falls_back_to_the_mean_without_amounts() -> None:
    metrics = [{"return_pct": 20.0, "notional_usd": None}, {"return_pct": -4.0, "notional_usd": 50_000.0}]
    assert weighted_aggregate_return(metrics)["return_pct"] == pytest.approx(8.0)


def test_pdf_dedupe_keeps_rows_that_differ_only_by_owner() -> None:
    base = {
        "transaction_date": "2026-08-10",
        "asset": "Goldman Sachs Group, Inc. (GS) [ST]",
        "transaction_type": "P",
        "amount_range": "$100,001 - $250,000",
        "source_page": "1",
    }
    rows = [{**base, "owner_type": "spouse"}, {**base, "owner_type": "self"}, {**base, "owner_type": "self"}]
    assert [r["owner_type"] for r in _dedupe_rows(rows)] == ["spouse", "self"]


def test_first_occurrence_hash_is_unchanged() -> None:
    fields = ("sha", None, "2026-08-10", "X", "P", "$1,001 - $15,000", "self")
    legacy = make_transaction_source_hash(*fields)
    assert make_transaction_source_hash(*fields, occurrence=0) == legacy
    assert make_transaction_source_hash(*fields, occurrence=1) != legacy
