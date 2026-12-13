"""The nightly record behind "Last automatic update", and the House outage it must show."""
from __future__ import annotations

import io
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests

from src import download_house_fd, nightly_status
from src.download_house_fd import failed_refresh_years

NIGHT = datetime(2026, 12, 12, 3, 30, tzinfo=timezone.utc)
NIGHTLY_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "nightly_ingest.sh"


@pytest.fixture(autouse=True)
def status_file(tmp_path, monkeypatch):
    path = tmp_path / "nightly_status.json"
    monkeypatch.setattr(nightly_status, "STATUS_FILE", path)
    return path


def _state(hours: float) -> dict:
    return nightly_status.read_status(NIGHT + timedelta(hours=hours))


def test_nothing_recorded_yet_is_not_an_alarm():
    assert _state(0)["state"] == "unknown"


def test_a_good_night():
    nightly_status.record_start(NIGHT)
    assert _state(0.1)["state"] == "running"
    nightly_status.record_finish(NIGHT + timedelta(minutes=1))
    status = _state(10)
    assert status["state"] == "ok"
    assert status["last_update_at"] == (NIGHT + timedelta(minutes=1)).isoformat()


def test_a_night_that_never_started_is_missed():
    nightly_status.record_start(NIGHT)
    nightly_status.record_finish(NIGHT)
    assert _state(24.5)["state"] == "ok"
    assert _state(26)["state"] == "missed"


def test_a_killed_run_is_not_running_forever():
    nightly_status.record_start(NIGHT)
    assert _state(4)["state"] == "failed"


def test_a_partial_night_names_what_is_missing():
    nightly_status.record_start(NIGHT)
    nightly_status.record_problem("House list not downloaded.")
    nightly_status.record_finish(NIGHT)
    status = _state(1)
    assert (status["state"], status["detail"]) == ("problem", "House list not downloaded.")


def test_a_failed_night_keeps_the_last_good_time():
    nightly_status.record_start(NIGHT)
    nightly_status.record_finish(NIGHT)
    nightly_status.record_start(NIGHT + timedelta(hours=24))
    nightly_status.record_failure("Stopped.", NIGHT + timedelta(hours=24))
    status = _state(25)
    assert status["state"] == "failed"
    assert status["last_update_at"] == NIGHT.isoformat()


def test_only_the_nightly_run_writes_shared_problems(monkeypatch, status_file):
    monkeypatch.delenv(nightly_status.NIGHTLY_ENV, raising=False)
    nightly_status.record_problem_if_nightly("Senate refused.")
    assert not status_file.exists()
    monkeypatch.setenv(nightly_status.NIGHTLY_ENV, "1")
    nightly_status.record_problem_if_nightly("Senate refused.")
    assert "Senate refused." in status_file.read_text(encoding="utf-8")


def test_script_records_start_failure_and_finish():
    text = NIGHTLY_SCRIPT.read_text(encoding="utf-8")
    for event in ("start", "problem", "fail", "finish"):
        assert f"record_status {event}" in text


# --- House Clerk outage ------------------------------------------------------


def _zip_bytes(year: int, text: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(f"{year}FD.txt", text)
    return buffer.getvalue()


class _Response:
    def __init__(self, body: bytes, status: int = 200):
        self.body, self.status = body, status
        self.headers = {"Content-Type": "application/x-zip-compressed"}

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def raise_for_status(self):
        if self.status >= 400:
            raise requests.HTTPError(str(self.status))

    def iter_content(self, chunk_size):
        yield self.body


@pytest.mark.parametrize("broken", [_Response(b"", 503), _Response(b"<html>down</html>")])
def test_a_failed_download_keeps_the_index_already_on_disk(tmp_path, monkeypatch, broken):
    monkeypatch.setattr(download_house_fd, "HOUSE_RAW_DIR", tmp_path)
    good = _zip_bytes(2026, "last night")
    (tmp_path / "2026FD.zip").write_bytes(good)
    monkeypatch.setattr(download_house_fd.requests, "get", lambda *a, **k: broken)

    completed = download_house_fd.download_house_fd_bulk([2026], force_years={2026})

    assert completed == []
    assert (tmp_path / "2026FD.zip").read_bytes() == good
    assert list(tmp_path.glob("*.part")) == []


def test_a_good_download_replaces_the_index(tmp_path, monkeypatch):
    monkeypatch.setattr(download_house_fd, "HOUSE_RAW_DIR", tmp_path)
    (tmp_path / "2026FD.zip").write_bytes(_zip_bytes(2026, "last night"))
    body = _zip_bytes(2026, "tonight, longer")
    monkeypatch.setattr(download_house_fd.requests, "get", lambda *a, **k: _Response(body))

    assert download_house_fd.download_house_fd_bulk([2026], force_years={2026}) == [2026]
    assert (tmp_path / "2026FD" / "2026FD.txt").read_text() == "tonight, longer"


def test_january_without_the_new_years_file_is_normal():
    january = datetime(2027, 1, 3)
    assert failed_refresh_years({2026, 2027}, [2026], january) == []
    assert failed_refresh_years({2026, 2027}, [], january) == [2026]
    assert failed_refresh_years({2026}, [], datetime(2026, 12, 12)) == [2026]


def test_cli_refresh_exits_with_an_error_when_the_house_is_down(monkeypatch):
    monkeypatch.setattr(download_house_fd, "download_house_fd_bulk", lambda *a, **k: [])
    monkeypatch.setattr(download_house_fd, "failed_refresh_years", lambda *a, **k: [2026])
    monkeypatch.setattr(sys, "argv", ["src.main", "download-house-fd", "--refresh"])
    from src.main import main

    with pytest.raises(SystemExit) as stop:
        main()
    assert "2026" in str(stop.value)
