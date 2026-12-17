"""The trades SearchForAlpha reads: ``data/db/recent_trades.json``.

SearchForAlpha's nightly digest used to query this repo's SQLite with its own copy
of the buy/sell rule, and without the repairs ``repository._prepare_transactions``
applies (amounts, party, structured notes). This file hands it the finished rows, so
every rule about a congressional trade lives here and the digest only filters and
displays. The dashboard, the Telegram alerts and the digest describe a trade alike.

It sits beside the database because that is the one directory of this repo the lab
container mounts (read-only, as another user: hence the 0644 below).

The readers are ``lib/alpha_flow/sources.py`` in ``F2_SearchForAlpha_lab``. Adding a
field is safe; renaming or removing one, or changing what it means, needs a new
``VERSION`` and a change there first.
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

import pandas as pd

from .api import repository
from .config import DB_DIR

VERSION = 1
FEED_PATH = DB_DIR / "recent_trades.json"
# By filing date. The digest looks back 14 days; the rest is room to widen it.
WINDOW_DAYS = 60

_TEXT_FIELDS = {
    "member": "member",
    "chamber": "chamber",
    "party": "party",
    "state": "state",
    "filing_type": "filing_type",
    "ticker": "ticker",
    "issuer_name": "issuer_name",
    "asset_name": "asset_name_raw",
    "read_from": "read_from",  # "scan" = read from an image, to be shown as such
    "disclosure_url": "disclosure_url",
    "source_hash": "source_hash",  # stable id of the trade
}


def trade_side(raw: object) -> str:
    """``buy``, ``sell``, ``exchange`` or ``""`` when the filing does not say."""
    if repository.is_buy_transaction_type(raw):
        return "buy"
    if repository.is_sell_transaction_type(raw):
        return "sell"
    return "exchange" if repository.is_exchange_transaction_type(raw) else ""


def _day(value: object) -> str:
    return "" if pd.isna(value) else pd.Timestamp(value).date().isoformat()


def _dollars(value: object) -> float | None:
    return None if pd.isna(value) else float(value)


def _record(row: dict[str, object]) -> dict[str, object]:
    out: dict[str, object] = {
        name: "" if pd.isna(row[column]) else str(row[column]).strip()
        for name, column in _TEXT_FIELDS.items()
    }
    out["side"] = trade_side(row["transaction_type"])
    out["filing_date"] = _day(row["filing_date"])
    out["transaction_date"] = _day(row["transaction_date"])
    out["amount_low"] = _dollars(row["amount_low"])
    out["amount_high"] = _dollars(row["amount_high"])
    return out


def export_recent_trades(path: Path | None = None, *, today: date | None = None) -> str:
    """Write the trades filed in the last ``WINDOW_DAYS``; return a one-line summary."""
    target = path or FEED_PATH
    # Uncached: after a Refresh the API's memo can still hold the rows from before
    # it, because SQLite's WAL does not always touch the main file's mtime.
    frame, source = repository._load_transactions_uncached()
    if not source.startswith("sqlite"):
        # An empty database, where the loader falls back to an old CSV export. Keep
        # yesterday's file: its date tells the reader that something is wrong.
        raise RuntimeError("no transactions in the database")
    since = (today or date.today()) - timedelta(days=WINDOW_DAYS)
    recent = frame.loc[frame["filing_date"] >= pd.Timestamp(since)]
    payload = {
        "version": VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "since": since.isoformat(),
        "trades": [_record(row) for row in recent.to_dict("records")],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_file = NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=target.parent,
        prefix=f".{target.name}.",
        suffix=".tmp",
        delete=False,
    )
    tmp = Path(temp_file.name)
    try:
        with temp_file:
            json.dump(payload, temp_file, ensure_ascii=False, indent=1)
        os.chmod(tmp, 0o644)  # the nightly job's umask would make it unreadable to the lab
        os.replace(tmp, target)  # a reader never sees half a file
    finally:
        tmp.unlink(missing_ok=True)
    return f"{len(recent)} trades filed since {since.isoformat()} ({source}) -> {target.name}"
