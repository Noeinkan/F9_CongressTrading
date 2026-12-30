"""The committed ticker list decides the sector; the name-based guess is the fallback."""
from __future__ import annotations

import pandas as pd
import pytest

from src.api._constants import COMMITTEE_SECTOR_MAP
from src.api.repository import _prepare_transactions
from src.issuer_enrichment import SECTOR_RULES
from src.ticker_sectors import FUNDS, load_ticker_sectors, resolve_sector


@pytest.mark.parametrize(
    ("ticker", "stored", "expected"),
    [
        ("AAPL", "Unknown", "Technology"),
        ("NVDA", "", "Technology"),
        # Guessed from "CAPital stock" and from "CHIPotle".
        ("GOOG", "Financials", "Communication Services"),
        ("CMG", "Technology", "Consumer Discretionary"),
        ("BRK-B", "Unknown", "Financials"),
        ("BRK.B", "Unknown", "Financials"),
        ("SPY", "Unknown", "Funds"),
        ("IUSXX", "Unknown", "Funds"),
    ],
)
def test_listed_ticker_beats_the_guess(ticker, stored, expected):
    assert resolve_sector(ticker, "equity", stored) == expected


def test_unlisted_ticker_keeps_the_guess():
    assert resolve_sector("NOTREAL1", "equity", "Energy") == "Energy"
    assert resolve_sector("NOTREAL1", "equity", "Unknown") == "Unknown"


def test_a_company_bond_is_not_its_share():
    assert resolve_sector("JPM", "bond", "Financials") == "Fixed Income"


def test_list_only_uses_names_the_app_knows():
    """A new label would silently drop out of the committee overlap."""
    known = {name for name, _ in SECTOR_RULES} | {FUNDS}
    listed = set(load_ticker_sectors().values())
    assert listed == known
    assert {s for sectors in COMMITTEE_SECTOR_MAP.values() for s in sectors} <= listed


def test_prepare_transactions_resolves_sectors():
    out = _prepare_transactions(
        pd.DataFrame(
            {
                "member": ["Alice"] * 3,
                "chamber": ["House"] * 3,
                "ticker": ["MSFT", "", ""],
                "asset_type": ["equity", "unknown", "equity"],
                "asset_name_raw": [
                    "Microsoft Corporation (MSFT) [ST]",
                    "NORTHAMPTON CNTY PA HOSPITAL REV Rate/Coupon: 5% Matures: 2034-11-15",
                    "CarterBaldwin [PS]",
                ],
                "sector": ["Unknown", "Healthcare", "Unknown"],
                "source_url": [""] * 3,
                "raw_document_path": [""] * 3,
                "doc_id": [""] * 3,
            }
        )
    )
    assert out["sector"].tolist() == ["Technology", "Fixed Income", "Unknown"]
