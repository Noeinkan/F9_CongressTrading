"""Unit tests for the streamlit-free pattern analytics helpers in src.api."""
from __future__ import annotations

import pandas as pd

from src.api._constants import COMMITTEE_SECTOR_MAP
from src.api._patterns_analytics import (
    add_trade_categories,
    bipartisan_tickers,
    call_put_monthly,
    classify_option_side,
    committee_relevant_trades,
    committee_relevance_coverage,
    coordinated_pattern_transactions,
    dated_trades,
    detect_coordinated_trades,
    member_ticker_breakdown,
    member_transactions,
    newest_trade_date,
    score_committee_relevance,
    sector_monthly,
    summarize_committee_relevance,
    ticker_member_breakdown,
    volume_anomalies,
)


def _sample_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "member": "Alice",
                "chamber": "House",
                "party": "D",
                "state": "CA",
                "ticker": "AAPL",
                "transaction_type": "P",
                "transaction_date": pd.Timestamp("2024-06-01"),
                "asset_type": "Stock",
                "asset_name_raw": "Apple Inc",
                "asset_name_normalized": "Apple Inc",
                "issuer_name": "Apple",
                "amount_low": 10000,
                "amount_high": 20000,
                "amount_range_raw": "10k-20k",
            },
            {
                "member": "Bob",
                "chamber": "Senate",
                "party": "R",
                "state": "TX",
                "ticker": "AAPL",
                "transaction_type": "P",
                "transaction_date": pd.Timestamp("2024-06-15"),
                "asset_type": "Stock",
                "asset_name_raw": "Apple Inc",
                "asset_name_normalized": "Apple Inc",
                "issuer_name": "Apple",
                "amount_low": 20000,
                "amount_high": 30000,
                "amount_range_raw": "20k-30k",
            },
            {
                "member": "Alice",
                "chamber": "House",
                "party": "D",
                "state": "CA",
                "ticker": "MSFT",
                "transaction_type": "P",
                "transaction_date": pd.Timestamp("2024-07-01"),
                "asset_type": "Stock Option (Call)",
                "asset_name_raw": "Microsoft Call",
                "asset_name_normalized": "Microsoft Call",
                "issuer_name": "Microsoft",
                "amount_low": 1000,
                "amount_high": 9000,
                "amount_range_raw": "1k-9k",
            },
        ]
    )


def test_add_trade_categories():
    frame = add_trade_categories(_sample_frame())
    assert "is_buy" in frame.columns
    assert "is_sell" in frame.columns
    assert "option_side" in frame.columns
    assert "party_label" in frame.columns
    assert frame.loc[frame["ticker"] == "AAPL", "is_buy"].all()
    assert (frame.loc[frame["ticker"] == "MSFT", "option_side"] == "Call").all()
    assert frame["party_label"].isin(["Democrat", "Republican"]).all()


def test_classify_option_side():
    row = pd.Series(
        {
            "asset_type": "Stock Option",
            "asset_name_raw": "NVDA Put",
            "asset_name_normalized": "",
            "issuer_name": "",
        }
    )
    assert classify_option_side(row) == "Put"


def _side(asset_name_raw: str, asset_type: str = "unknown", issuer_name: str = "") -> str:
    return classify_option_side(
        pd.Series(
            {
                "asset_type": asset_type,
                "asset_name_raw": asset_name_raw,
                "asset_name_normalized": "",
                "issuer_name": issuer_name,
            }
        )
    )


def test_classify_option_side_matches_whole_words_only():
    """"Computer" contains "put"; that made Super Micro a put option."""
    assert _side("Super Micro Computer, Inc. - Common Stock (SMCI) [ST]", "equity") == "Stock"
    assert _side("CALL INVESCO QQQ SER 1 [OT]", "option") == "Call"
    assert _side("SPY Option [OT]", "option") == "Option"


def test_classify_option_side_reads_the_house_form_code():
    """The form names the share and marks the option only with "[OP]"."""
    assert _side("NVIDIA Corporation - Common Stock (NVDA) [OP]", "equity") == "Option"
    assert _side("NVIDIA Corporation - Common Stock (NVDA) [ST]", "equity") == "Stock"


def test_classify_option_side_ignores_redemption_calls_on_debt():
    """A callable bond's "call" is the issuer's redemption right, not an option."""
    for name in (
        "TROY MICH CITY SCH D GO 5% 05/01/2036 CALLABLE [GS]",
        "PEPSICO INC NOTE CALL MAKE WHOLE 3.90000% 07/18/2032 [CS]",
        "Minneapolis-Saint Paul MN Met Sub- Ser A Rev Call 7/1/29 5% Due 1/1/34 [GS]",
        "MCDONALDS CORP MTN CALL",
    ):
        assert _side(name, "option") == "Stock", name


def test_classify_option_side_ignores_funds_named_after_options():
    assert _side("Global X Nasdaq 100 Covered Call ETF [OT]", "option") == "Stock"
    assert _side(
        "Yieldmax MSCI Optn Inc Strg ETF", "etf", "YieldMax HIMS Option Income Strategy ETF"
    ) == "Stock"
    assert _side("Option Care Health, Inc. - Common", "option") == "Stock"


def test_detect_coordinated_trades():
    frame = _sample_frame()
    out = detect_coordinated_trades(frame, window_days=365, min_members=2)
    assert not out.empty
    assert (out["ticker"] == "AAPL").any()


def test_coordinated_pattern_transactions():
    frame = _sample_frame()
    tx = coordinated_pattern_transactions(
        frame,
        ticker="AAPL",
        pattern="Coordinated buy",
        window_days=365,
    )
    assert len(tx) == 2
    assert set(tx["member"]) == {"Alice", "Bob"}


def test_member_ticker_breakdown():
    frame = _sample_frame()
    out = member_ticker_breakdown(frame, "Alice")
    assert len(out) == 2
    aapl = out.loc[out["ticker"] == "AAPL"].iloc[0]
    assert int(aapl["buy"]) == 1
    assert "issuer_name" in out.columns
    aapl_name = aapl["issuer_name"]
    assert aapl_name == "" or isinstance(aapl_name, str)


def test_member_transactions_one_row_per_trade():
    frame = _sample_frame()
    out = member_transactions(frame, "Alice")
    # Alice has 2 trades in the sample frame (AAPL + MSFT) → 1 row per trade.
    assert len(out) == 2
    for key in (
        "ticker",
        "issuer_name",
        "transaction_type",
        "transaction_type_label",
        "transaction_date",
        "amount_range_raw",
    ):
        assert key in out.columns, f"missing member_transactions column: {key}"
    # Newest trade first.
    assert out["transaction_date"].iloc[0] >= out["transaction_date"].iloc[1]
    # Raw "P" maps to the standard "Buy" label (options side is separate).
    msft = out.loc[out["ticker"] == "MSFT"].iloc[0]
    assert msft["transaction_type"] == "P"
    assert msft["transaction_type_label"] == "Buy"


def test_member_transactions_unknown_member():
    frame = _sample_frame()
    out = member_transactions(frame, "Nobody")
    assert out.empty


def test_ticker_member_breakdown():
    frame = _sample_frame()
    out = ticker_member_breakdown(frame, "AAPL")
    assert len(out) == 2
    assert set(out["member"]) == {"Alice", "Bob"}


def test_call_put_monthly():
    frame = _sample_frame()
    out = call_put_monthly(frame)
    assert not out.empty
    assert set(out["option_side"]) <= {"Call", "Put"}


def test_bipartisan_tickers():
    frame = _sample_frame()
    out = bipartisan_tickers(frame, window_days=365)
    assert not out.empty
    assert (out["ticker"] == "AAPL").any()


def test_volume_anomalies_spike_ratio():
    frame = pd.DataFrame(
        [
            {"ticker": "SPIKE", "transaction_date": pd.Timestamp("2020-01-01")},
            {"ticker": "SPIKE", "transaction_date": pd.Timestamp("2024-06-01")},
            {"ticker": "SPIKE", "transaction_date": pd.Timestamp("2024-06-15")},
            {"ticker": "SPIKE", "transaction_date": pd.Timestamp("2024-07-01")},
        ]
    )
    out = volume_anomalies(frame, recent_days=90)
    row = out.loc[out["ticker"] == "SPIKE"].iloc[0]
    assert int(row["recent_disclosures"]) == 3
    assert row["prior_per_month"] < row["recent_per_month"]
    assert row["spike_ratio"] >= 2.0
    spark = row["sparkline"]
    assert isinstance(spark, list)
    assert len(spark) >= 2
    assert all("month" in point and "value" in point for point in spark)
    assert sum(int(point["value"]) for point in spark) == 4


def _frame_with_a_2028_typo() -> pd.DataFrame:
    """Two parties buying one stock three times, plus one trade dated after its own filing."""
    base = _sample_frame().iloc[0].to_dict()
    rows = [
        {**base, "member": "Alice", "party": "D", "transaction_date": pd.Timestamp("2024-05-01")},
        {**base, "member": "Bob", "party": "R", "transaction_date": pd.Timestamp("2024-06-01")},
        {**base, "member": "Bob", "party": "R", "transaction_date": pd.Timestamp("2024-06-10")},
        {**base, "ticker": "SBAC", "transaction_date": pd.Timestamp("2100-02-23")},
    ]
    frame = pd.DataFrame(rows)
    frame["filing_date"] = pd.Timestamp("2024-06-20")
    return frame


def test_one_impossible_date_does_not_empty_the_recent_windows():
    """A 2028 typo moved every "last 90 days" window past the real trades."""
    frame = _frame_with_a_2028_typo()
    assert newest_trade_date(frame) == pd.Timestamp("2024-06-10")
    assert set(detect_coordinated_trades(frame, window_days=90)["ticker"]) == {"AAPL"}
    assert set(bipartisan_tickers(frame, window_days=90)["ticker"]) == {"AAPL"}
    assert set(volume_anomalies(frame, recent_days=90)["ticker"]) == {"AAPL"}
    drill = coordinated_pattern_transactions(frame, ticker="AAPL", pattern="Coordinated buy")
    assert len(drill) == 3


def test_impossible_dates_are_left_out_of_the_monthly_charts():
    frame = _frame_with_a_2028_typo().assign(sector="Technology")
    assert sector_monthly(frame)["month"].max() == pd.Timestamp("2024-06-01")


def test_a_past_date_after_its_filing_does_not_move_the_window():
    frame = _frame_with_a_2028_typo()
    frame.loc[3, "transaction_date"] = pd.Timestamp("2025-02-23")
    assert newest_trade_date(frame) == pd.Timestamp("2024-06-10")


def test_newest_trade_date_without_any_possible_date():
    frame = _frame_with_a_2028_typo().iloc[[3]]
    assert pd.isna(newest_trade_date(frame))
    assert dated_trades(frame).empty
    assert volume_anomalies(frame).empty


def test_unknown_sector_does_not_count_as_covered():
    frame = pd.DataFrame({"member": ["Alice", "Alice"], "sector": ["Energy", "Unknown"]})
    assert committee_relevance_coverage(frame, {"alice": ["Budget"]})["sector_coverage_pct"] == 50.0


def test_sector_monthly_counts():
    frame = pd.DataFrame(
        [
            {
                "ticker": "AAPL",
                "sector": "Information Technology",
                "transaction_date": pd.Timestamp("2024-06-01"),
            },
            {
                "ticker": "MSFT",
                "sector": "Information Technology",
                "transaction_date": pd.Timestamp("2024-06-15"),
            },
            {
                "ticker": "XOM",
                "sector": "Energy",
                "transaction_date": pd.Timestamp("2024-07-01"),
            },
            {
                "ticker": "BLANK",
                "sector": "",
                "transaction_date": pd.Timestamp("2024-07-01"),
            },
        ]
    )
    out = sector_monthly(frame)
    assert not out.empty
    assert set(out.columns) >= {"month", "sector", "transactions"}
    assert "" not in set(out["sector"].astype(str))
    it_june = out.loc[
        (out["sector"] == "Information Technology")
        & (out["month"] == pd.Timestamp("2024-06-01"))
    ]
    assert int(it_june["transactions"].iloc[0]) == 2
    energy_july = out.loc[
        (out["sector"] == "Energy") & (out["month"] == pd.Timestamp("2024-07-01"))
    ]
    assert int(energy_july["transactions"].iloc[0]) == 1


def test_sector_monthly_empty_without_sector_column():
    frame = pd.DataFrame(
        [{"ticker": "AAPL", "transaction_date": pd.Timestamp("2024-06-01")}]
    )
    assert sector_monthly(frame).empty


def test_score_committee_relevance_overlap():
    frame = pd.DataFrame(
        [
            {
                "member": "Alice",
                "chamber": "House",
                "party": "D",
                "ticker": "LMT",
                "sector": "Industrials",
                "industry": "Aerospace",
                "transaction_type": "P",
                "transaction_type_label": "Buy",
                "transaction_date": pd.Timestamp("2024-06-01"),
                "amount_range_raw": "15k-50k",
                "issuer_name": "Lockheed",
                "asset_name_raw": "Lockheed Martin",
            },
            {
                "member": "Alice",
                "chamber": "House",
                "party": "D",
                "ticker": "XYZ",
                "sector": "Real Estate",
                "industry": "REIT",
                "transaction_type": "P",
                "transaction_type_label": "Buy",
                "transaction_date": pd.Timestamp("2024-07-01"),
                "amount_range_raw": "1k-15k",
                "issuer_name": "Example REIT",
                "asset_name_raw": "Example REIT",
            },
        ]
    )
    assignments = {"alice": ["Armed Services", "Agriculture"]}
    scored = score_committee_relevance(frame, assignments, COMMITTEE_SECTOR_MAP)
    assert len(scored) == 2
    relevant = committee_relevant_trades(scored)
    assert len(relevant) == 1
    assert relevant.iloc[0]["ticker"] == "LMT"
    assert "Armed Services" in relevant.iloc[0]["matching_committees"]

    summary = summarize_committee_relevance(scored)
    row = summary.loc[summary["member"] == "Alice"].iloc[0]
    assert int(row["relevant_trades"]) == 1
    assert row["relevance_pct"] == 50.0

    cov = committee_relevance_coverage(frame, assignments)
    assert cov["members_mapped"] == 1
    assert cov["sector_coverage_pct"] == 100.0


def test_member_committee_relevant_no_same_day_cartesian_dupes():
    from src.api._patterns_analytics import member_committee_relevant_transactions

    frame = pd.DataFrame(
        [
            {
                "member": "Alice",
                "chamber": "House",
                "party": "D",
                "ticker": "LMT",
                "sector": "Industrials",
                "industry": "Aerospace",
                "transaction_type": "P",
                "transaction_type_label": "Buy",
                "transaction_date": pd.Timestamp("2024-06-01"),
                "amount_low": 1000,
                "amount_high": 15000,
                "amount_range_raw": "1k-15k",
                "issuer_name": "Lockheed",
                "asset_name_raw": "Lockheed Martin A",
                "doc_id": "doc-a",
            },
            {
                "member": "Alice",
                "chamber": "House",
                "party": "D",
                "ticker": "LMT",
                "sector": "Industrials",
                "industry": "Aerospace",
                "transaction_type": "S",
                "transaction_type_label": "Sell",
                "transaction_date": pd.Timestamp("2024-06-01"),
                "amount_low": 15001,
                "amount_high": 50000,
                "amount_range_raw": "15k-50k",
                "issuer_name": "Lockheed",
                "asset_name_raw": "Lockheed Martin B",
                "doc_id": "doc-b",
            },
        ]
    )
    assignments = {"alice": ["Armed Services"]}
    out = member_committee_relevant_transactions(frame, "Alice", assignments, COMMITTEE_SECTOR_MAP)
    assert len(out) == 2
