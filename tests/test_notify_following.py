"""Alerts limited to followed people: who is on the list, and what is sent."""
from __future__ import annotations

import pandas as pd
import pytest

from src.api import _timing_skill
from src.db import get_connection
from src.notify import following, service
from src.notify import state as notify_state
from src.notify.settings import load_settings
from src.notify.telegram import SendResult
from tests.test_notify_service import _days_ago, _Recorder, _seed_trade, _settings


@pytest.fixture(autouse=True)
def _no_history(monkeypatch):
    monkeypatch.setattr(service, "_load_context_frame", lambda: None)


def _payload(*rows: dict) -> dict:
    base = {"score": 50.0, "edge_pct": 0.0, "verdict": "unclear"}
    return {"horizon_days": 90, "rows": [{**base, **r} for r in rows]}


def _history(**last_filed: int) -> pd.DataFrame:
    return pd.DataFrame(
        {"member": list(last_filed), "filing_date": [_days_ago(d) for d in last_filed.values()]}
    )


def _run(monkeypatch, *, ok: bool = True, dry_run: bool = False, **over):
    recorder = _Recorder(SendResult(ok=ok, chunks_sent=1, previewed=dry_run))
    monkeypatch.setattr(service, "send_message", recorder)
    settings = _settings(follow_only=True, follow_names=("Nancy Pelosi",), **over)
    return service.run_event_notifications(settings=settings, dry_run=dry_run), recorder


def _arm() -> None:
    conn = get_connection()
    notify_state.init_notify_state(conn)
    notify_state.mark_bootstrapped(conn, notify_state.max_transaction_id(conn))
    conn.close()


def _mark() -> int:
    conn = get_connection()
    try:
        return notify_state.last_transaction_id(conn)
    finally:
        conn.close()


def _seed(**kwargs) -> None:
    conn = get_connection()
    _seed_trade(conn, **kwargs)
    conn.commit()
    conn.close()


def test_names_match_every_stored_spelling_and_nobody_else():
    assert following.matches_name("Hon. Michael Patrick Guest", "Michael Guest")
    assert following.matches_name("Rick Scott", "Rick Scott")
    assert not following.matches_name("Hon. Austin Scott", "Rick Scott")
    assert not following.matches_name("Hon. Nancy Mace", "Nancy Pelosi")
    assert not following.matches_name("Hon. Nancy Mace", " ")


def test_ranking_keeps_the_best_active_people_who_beat_the_market(monkeypatch):
    rows = _payload(
        {"member": "Good", "edge_pct": 5.0},
        {"member": "Gone", "edge_pct": 9.0},
        {"member": "Behind", "edge_pct": -1.0},
        {"member": "Third", "edge_pct": 1.0},
        {"member": "Timer", "edge_pct": -2.0, "score": 62.1, "verdict": "better"},
    )
    monkeypatch.setattr(_timing_skill, "timing_payload", lambda frame: rows)
    frame = _history(Good=5, Gone=800, Behind=5, Third=5, Timer=5)
    ranking = following.rank_members(frame, top_n=1)
    assert set(ranking) == {"Good", "Timer"}
    assert ranking["Good"] == ["#1 by result: +5.0% vs S&P 500 after 90 days"]
    assert ranking["Timer"] == ["good timing: 62/100"]


def test_ranking_is_worked_out_once_a_month_and_survives_a_failure(monkeypatch):
    calls: list[int] = []

    def rank(frame, *, top_n, today=None):
        calls.append(1)
        if len(calls) > 1:
            raise RuntimeError("no prices")
        return {"Good": ["#1"]}

    monkeypatch.setattr(following, "rank_members", rank)
    conn = get_connection()
    notify_state.init_notify_state(conn)
    ask = lambda day: following.current_ranking(  # noqa: E731
        conn, top_n=10, frame_loader=lambda: _history(Good=1), today=day
    )
    assert ask("2026-12-01") == ask("2026-12-31") == {"Good": ["#1"]}
    assert len(calls) == 1
    assert ask("2027-01-01") == {"Good": ["#1"]}, "a failed update keeps the old list"
    assert ask("2027-01-02") == {"Good": ["#1"]} and len(calls) == 3, "and is tried again"
    conn.close()


def test_small_trade_by_a_followed_person_is_sent_and_others_are_not(monkeypatch):
    _arm()
    _seed(member="Hon. Nancy Pelosi", ticker="NVDA")
    _seed(member="Somebody Else", ticker="TSLA", amount_low=5_000_001.0, amount_high=25_000_000.0)
    outcome, recorder = _run(monkeypatch)
    assert outcome.status == service.STATUS_SENT
    text = recorder.messages[0]
    assert "1 new trade by 1 person you follow" in text
    assert "NVDA" in text and "on your list" in text
    assert "TSLA" not in text and "Somebody" not in text
    assert recorder.silent == [False]


def test_nobody_followed_means_no_message_but_the_mark_advances(monkeypatch):
    _arm()
    before = _mark()
    _seed(member="Somebody Else", transaction_date=_days_ago(400))
    outcome, recorder = _run(monkeypatch)
    assert outcome.status == service.STATUS_QUIET and recorder.messages == []
    assert _mark() > before


def test_dry_run_with_nothing_to_send_leaves_the_mark(monkeypatch):
    _arm()
    before = _mark()
    _seed(member="Somebody Else")
    _run(monkeypatch, dry_run=True)
    assert _mark() == before


def test_failed_delivery_leaves_the_mark(monkeypatch):
    _arm()
    before = _mark()
    _seed(member="Hon. Nancy Pelosi")
    outcome, _ = _run(monkeypatch, ok=False)
    assert outcome.status == service.STATUS_FAILED and _mark() == before


def test_old_trades_are_counted_not_listed(monkeypatch):
    """A filing declaring years of trades must not lead with the oldest."""
    _arm()
    _seed(member="Hon. Nancy Pelosi", ticker="OLD", transaction_date=_days_ago(2500))
    outcome, recorder = _run(monkeypatch)
    text = recorder.messages[0]
    assert "+ 1 older trade not listed" in text
    assert "OLD" not in text
    assert recorder.silent == [True], "old trades are not worth a sound"


def test_bonds_are_left_out_but_a_share_without_ticker_is_not():
    rows = pd.DataFrame(
        {
            "member": "Rick Scott",
            "asset_name_raw": ["King County Sewer Revenue Bond 5%", "ORCL - Oracle Corporation Common Stock"],
            "ticker": "",
            "asset_type": ["bond", "equity"],
            "transaction_type": "P",
            "transaction_date": _days_ago(20),
            "filing_date": _days_ago(2),
            "party": "R",
        }
    )
    found = following.collect_followed(
        rows, reasons={"Rick Scott": "x"}, late_filing_days=45, max_trade_age_days=90
    )
    assert [e.asset for e in found.events] == ["ORCL - Oracle Corporation Common Stock"]


def test_follow_mode_is_the_default_and_names_come_from_the_environment(monkeypatch):
    monkeypatch.delenv("CONGRESS_NOTIFY_FOLLOW_ONLY", raising=False)
    monkeypatch.setenv("CONGRESS_NOTIFY_FOLLOW", "Nancy Pelosi, Ro Khanna ,")
    settings = load_settings()
    assert settings.follow_only
    assert settings.follow_names == ("Nancy Pelosi", "Ro Khanna")


def test_digest_line_names_everyone_followed():
    conn = get_connection()
    notify_state.init_notify_state(conn)
    notify_state.set_state(
        conn,
        following.STATE_KEY,
        '{"month": "2026-12", "members": {"Hon. Jane Doe": ["#1"], "Hon. Nancy Pelosi": ["#2"]}}',
    )
    note = following.following_note(conn, _settings(follow_names=("Nancy Pelosi",)))
    conn.close()
    assert "Nancy Pelosi, Jane Doe." in note
