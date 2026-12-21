"""One share class, two spellings: ``BRK.B`` and ``BRK-B`` are the same ticker.

F9 stores both. Tickers read from the filing text keep the dot (``(BRK.B) [ST]``);
tickers found through the SEC company list keep the SEC's dash. Every per-ticker
lookup compares through :func:`ticker_key`, so either spelling finds every trade
(NOI-115, gap G6). The ticker echoed back to the caller stays as requested.
"""
from __future__ import annotations

import pandas as pd


def ticker_key(ticker: object) -> str:
    """Upper case, trimmed, with the share-class dash written as a dot."""
    return str(ticker or "").strip().upper().replace("-", ".")


def ticker_mask(frame: pd.DataFrame, ticker: object) -> pd.Series:
    """Rows of ``frame`` whose ``ticker`` is ``ticker`` in either spelling."""
    keys = frame["ticker"].astype(str).str.strip().str.upper().str.replace("-", ".", regex=False)
    return keys == ticker_key(ticker)
