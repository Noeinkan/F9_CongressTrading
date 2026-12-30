"""Which printed trades of the research archive become a case, and that every removed row is counted."""
import pandas as pd

from src.disclosure_cases import clean

BASE = {"year": 2019, "doc_id": "20010001", "member": "Hon. Ann B. Smith", "state_district": "CA12", "filing_date": "2019-05-10",
        "transaction_date": "2019-05-01", "transaction_type": "P", "asset": "Apple Inc. (aaPL) [sT]", "printed_ticker": "AAPL",
        "amount_range": "$1,001 - $15,000", "owner_code": "", "filing_status": "New", "details": ""}


def _run(*changes):
    return clean(pd.DataFrame([BASE | c for c in changes]))


def test_only_plain_shares_are_left():
    cases, funnel = _run(
        {},
        {"asset": "Municipal bond 5% due 2030", "printed_ticker": ""},
        {"asset": "Tesla, Inc. (TsLa) [sT]", "printed_ticker": "TSLA", "details": "DEsCRIPTION: Call Option, $320, Exp. 10/12/18"},
        {"asset": "Microsoft Corporation (MSFT) [oP]", "printed_ticker": "MSFT"},
        {"asset": "Citigroup 6.3% notes due 2024 (C)", "printed_ticker": "C"},
        {"asset": "SPDR gold Trust (gLD) [ST]", "printed_ticker": "GLD"},
        {"transaction_type": "E"},
        {"filing_status": "Amended"},
        {"transaction_date": "2020-05-01"},
    )
    assert list(cases["symbol"]) == ["AAPL"]
    assert [f["removed"] for f in funnel] == [0, 1, 2, 1, 1, 1, 1, 1, 0]
    assert funnel[0]["left"] - sum(f["removed"] for f in funnel) == funnel[-1]["left"] == 1


def test_a_property_trust_and_a_called_away_share_stay():
    cases, _ = _run({"asset": "Medical Properties Trust, Inc. common stock (MPW)", "printed_ticker": "MPW"},
                    {"asset": "Grocery Outlet Holding (Go)", "printed_ticker": "GO", "details": "DESCRIPTION: shares called away"})
    assert set(cases["symbol"]) == {"MPW", "GO"}


def test_two_spellings_and_two_lots_are_one_case():
    cases, _ = _run({}, {"member": "Ann Smith", "transaction_date": "2019-05-03", "amount_range": "$15,001 - $50,000"},
                    {"transaction_type": "S (partial)"})
    buy = cases[cases["side"] == "buy"].iloc[0]
    assert (len(cases), buy["trades"], buy["amount_low"], buy["amount_high"]) == (2, 2, 16002, 65000)
    assert (buy["first_trade"], buy["last_trade"]) == ("2019-05-01", "2019-05-03")
