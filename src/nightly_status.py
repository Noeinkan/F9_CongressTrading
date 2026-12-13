"""What the last nightly ingest did, for the dashboard's "Last automatic update" line.

``scripts/nightly_ingest.sh`` records its start, its problems and its end here
through the ``nightly-status`` command; the API reads it back. A small JSON file
rather than the database, so a run that cannot open the database can still say so.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from .config import CACHE_DIR

STATUS_FILE = CACHE_DIR / "nightly_status.json"

# Set by nightly_ingest.sh, so a manual or Refresh-button ingest running the same
# code never writes its problems into the night's record.
NIGHTLY_ENV = "CONGRESS_NIGHTLY_RUN"

# The job starts every 24 hours; one hour of slack before calling it missed.
MISSED_AFTER = timedelta(hours=25)
# A run takes minutes. One still "running" after this was killed half way.
STUCK_AFTER = timedelta(hours=3)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _load() -> dict[str, Any]:
    try:
        data = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict[str, Any]) -> None:
    STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATUS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, STATUS_FILE)  # a reader never sees half a file


def record_start(now: datetime | None = None) -> None:
    data = _load()
    data.update(
        status="running", started_at=(now or _now()).isoformat(), finished_at=None, problems=[]
    )
    _save(data)


def record_problem(message: str) -> None:
    """Something went wrong but the run carries on with the rest."""
    data = _load()
    data["problems"] = [*(data.get("problems") or []), message]
    _save(data)


def record_problem_if_nightly(message: str) -> None:
    """For code shared with the Refresh button. Never raises: the ingest comes first."""
    if not os.environ.get(NIGHTLY_ENV):
        return
    try:
        record_problem(message)
    except OSError as exc:
        print(f"nightly-status: could not record the problem: {exc}", flush=True)


def record_finish(now: datetime | None = None) -> None:
    data = _load()
    finished = (now or _now()).isoformat()
    data.update(
        status="problem" if data.get("problems") else "ok",
        finished_at=finished,
        last_update_at=finished,
    )
    _save(data)


def record_failure(message: str, now: datetime | None = None) -> None:
    """The run stopped. ``last_update_at`` keeps the last night that reached the end."""
    data = _load()
    data["problems"] = [*(data.get("problems") or []), message]
    data.update(status="failed", finished_at=(now or _now()).isoformat())
    _save(data)


def read_status(now: datetime | None = None) -> dict[str, Any]:
    """``state``: ok, running, problem, failed, missed or unknown."""
    data = _load()
    now = now or _now()
    try:
        started = datetime.fromisoformat(str(data.get("started_at")))
        age = now - started
    except (TypeError, ValueError):
        return {
            "state": "unknown",
            "detail": "No nightly update has been recorded yet. The first one will show here.",
            "last_update_at": None,
        }

    problems = " ".join(str(p) for p in data.get("problems") or [])
    state = str(data.get("status") or "unknown")
    if age > MISSED_AFTER:
        state, detail = "missed", "The nightly update did not run."
    elif state == "running" and age > STUCK_AFTER:
        state, detail = "failed", "The last nightly update started but never finished."
    elif state == "running":
        detail = "The nightly update is running now."
    elif state == "ok":
        detail = "House, Senate and Executive filings were checked."
    else:
        detail = problems or "The last nightly update stopped with an error."
    return {"state": state, "detail": detail, "last_update_at": data.get("last_update_at")}
