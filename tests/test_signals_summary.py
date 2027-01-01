"""The "In short" section: nothing reaches the reader that the facts do not say."""
from __future__ import annotations

import json

import pytest

from src.notify import service
from src.notify.links import DashboardLinks
from src.notify.telegram import SendResult
from src.polygon_prices import _with_benchmark
from src.signals import writer
from src.signals.summary import build_summary, facts
from tests.test_notify_service import _Recorder, _settings

FACTS = {
    "P1": "Rep. Jane Doe (D-CA) filed 1 sale worth $100K–$250K. unusual for them: sold $100K–$250K of AMZN, "
          "about 22 times their typical trade ($8K)",
    "S1": "NVDA (NVIDIA Corp): 3 people bought and 2 people sold, $9K–$135K; price fell 37.3% between the first trade (23 Sep) "
          "and its disclosure (18 Dec); price fell 4.7% since the disclosure, while the S&P 500 fell 1.1%",
    "S2": "XOM (Exxon Mobil): 2 people sold, $32K–$130K; price rose 2.9% since the disclosure",
}
GOOD = [
    {"text": "Jane Doe sold $100K–$250K of AMZN, about 22 times their typical trade.", "facts": ["P1"]},
    {"text": "Three people bought NVDA and two sold it; it has fallen 4.7% since the disclosure.", "facts": ["S1"]},
    {"text": "XOM rose 2.9% since the disclosure.", "facts": ["S2"]},
]


def _answer(*sentences) -> str:
    return json.dumps({"sentences": list(sentences)})


def _brief(**over) -> dict:
    share = {
        "ticker": "NVDA", "issuer": "NVIDIA Corp", "buyers": ["Rep. A"], "sellers": [], "amount": "$1K–$15K",
        "first_traded": "2026-12-07", "first_filed": "2026-12-18",
        "before_public_pct": -3.0, "since_public_pct": 2.0, "spy_since_public_pct": 0.0,
    }
    person = {
        "member": "Hon. Jane Doe", "label": "Rep. Jane Doe (D-CA)", "trades": 1, "buys": 0, "sells": 1, "amount": "$100K–$250K",
        "unusual": [{"kind": "size", "text": "sold $100K–$250K of NVDA, about 22 times their typical trade ($8K)"}],
        "also": [], "enough_history": True,
    }
    return {
        "used": 1, "window_days": 7, "people": [person], "shares": [share], "sectors": [], "together": [],
        "totals": {"trades": 1, "people": 1, "people_unusual": 1},
    } | over


def test_a_faithful_answer_passes():
    sentences, reason = writer.check(_answer(*GOOD), FACTS)
    assert reason == ""
    assert sentences == [s["text"] for s in GOOD]


@pytest.mark.parametrize(
    ("text", "ids", "why"),
    [
        ("Jane Doe sold TSLA worth $100K–$250K.", ["P1"], "TSLA"),  # invented share
        ("John Smith sold $100K–$250K of AMZN.", ["P1"], "John"),  # invented person
        ("Jane Doe sold $100K–$500K of AMZN.", ["P1"], "500K"),  # wrong amount
        ("Jane Doe sold AMZN at 23 times their typical trade.", ["P1"], "23"),  # wrong multiple
        ("Jane Doe bought $100K–$250K of AMZN.", ["P1"], "a purchase"),  # sale told as purchase
        ("XOM has fallen 2.9% since the disclosure.", ["S2"], "a fall"),  # wrong direction
        ("Five people sold XOM.", ["S2"], "five"),  # wrong count
        ("NVDA fell 1.1% since the disclosure, while the S&P 500 fell 4.7%.", ["S1"], "not its own"),  # swapped
        ("XOM rose 2.9% since the disclosure.", ["P1"], "2.9%"),  # right figure, wrong source
        ("Jane Doe sold AMZN and he should keep selling.", ["P1"], "he"),
        ("Jane Doe sold AMZN, a bearish sign.", ["P1"], "bearish"),
        ("Jane Doe sold AMZN because of weak results.", ["P1"], "because"),
        ("Jane Doe sold <b>AMZN</b>.", ["P1"], "formatting"),
        ("Jane Doe sold AMZN.", ["P9"], "cites no known fact"),
        ("Jane Doe sold AMZN.", [], "cites no known fact"),
    ],
)
def test_one_bad_sentence_rejects_the_whole_text(text, ids, why):
    sentences, reason = writer.check(_answer(*GOOD[:2], {"text": text, "facts": ids}), FACTS)
    assert sentences == []
    assert why in reason


@pytest.mark.parametrize("raw", ["", "not json", "[]", '{"sentences": "x"}', '{"sentences": [{"text": "a"}]}', _answer(GOOD[0])])
def test_a_broken_or_short_answer_is_rejected(raw):
    sentences, reason = writer.check(raw, FACTS)
    assert sentences == []
    assert reason


def test_second_try_is_told_what_was_wrong():
    asked = []

    def ask(prompt):
        asked.append(prompt)
        return "not json" if len(asked) == 1 else _answer(*GOOD)

    assert writer.write(FACTS, ask=ask) == ([s["text"] for s in GOOD], "")
    assert "was rejected: the answer is not the JSON" in asked[1]


def test_two_bad_answers_give_the_fixed_text():
    asked = []
    summary = build_summary(_brief(), ask=lambda p: asked.append(p) or "not json")
    assert len(asked) == 2
    assert summary.by_ai is False
    assert "rejected by the check" in summary.reason
    assert "Jane Doe: sold $100K–$250K of NVDA, about 22 times" in summary.html
    assert "NVDA: 1 person bought; price fell 3.0% between the first trade (7 Dec) and its disclosure (18 Dec)" in summary.html
    assert "S&amp;P 500 did not move" in summary.html


def test_without_a_key_nothing_is_asked(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(writer.requests, "post", lambda *a, **k: pytest.fail("called Gemini without a key"))
    summary = build_summary(_brief())
    assert (summary.by_ai, summary.reason) == (False, "GEMINI_API_KEY is not set")


def test_a_network_error_never_shows_the_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "very-secret")

    def post(url, **kwargs):
        assert "very-secret" not in url
        raise writer.requests.ConnectionError("very-secret")

    monkeypatch.setattr(writer.requests, "post", post)
    assert build_summary(_brief()).reason == "no answer from Gemini (ConnectionError)"


def test_ai_text_is_labelled_and_links_each_name_once():
    text = [{"text": "Jane Doe sold NVDA.", "facts": ["P1"]}, {"text": "NVDA rose 2.0% since the disclosure.", "facts": ["S1"]}]
    text.append({"text": "1 member of Congress disclosed 1 trade.", "facts": ["W1"]})
    summary = build_summary(_brief(), DashboardLinks("https://x.test"), ask=lambda _: _answer(*text))
    assert summary.by_ai is True
    assert '<a href="https://x.test/members?member=Hon.%20Jane%20Doe">Jane Doe</a>' in summary.html
    assert summary.html.count("/tickers?ticker=NVDA") == 1
    assert "Written by AI" in summary.html


def test_every_fact_survives_its_own_check():
    for key, line in facts(_brief()).items():
        assert writer.sentence_problem(line, [line]) in ("", f"longer than {writer.MAX_SENTENCE_CHARS} characters"), key


def test_one_person_behind_most_of_the_week_is_said_first():
    busy = _brief()["people"][0] | {"trades": 90}
    other = busy | {"member": "Bob Roe", "label": "Rep. Bob Roe", "trades": 5, "unusual": []}
    brief = _brief(people=[busy, other], totals={"trades": 95, "people": 2, "people_unusual": 1})
    assert facts(brief)["W2"] == "Jane Doe filed 90 of these 95 trades"
    assert build_summary(brief, use_ai=False).html.splitlines()[1] == "• Jane Doe filed 90 of these 95 trades"
    assert "W2" not in facts(_brief(people=[busy | {"trades": 40}, other], totals=brief["totals"]))


def test_an_empty_week_has_no_section():
    assert build_summary(_brief(used=0), ask=lambda _: pytest.fail("asked")).html == ""


# ---------------------------------------------------------------- the digest
def _digest(monkeypatch, **settings) -> tuple[str, str]:
    recorder = _Recorder(SendResult(ok=True, status_code=200, chunks_sent=1))
    monkeypatch.setattr(service, "send_message", recorder)
    outcome = service.run_weekly_digest(settings=_settings(**settings), force=True)
    assert outcome.ok
    return recorder.messages[0], outcome.message


def test_the_digest_has_no_summary_until_it_is_switched_on(monkeypatch):
    monkeypatch.setattr("src.signals.brief.brief_for", lambda *a, **k: pytest.fail("built while off"))
    text, _ = _digest(monkeypatch)
    assert "In short" not in text


def test_a_broken_summary_never_stops_the_digest(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no")

    monkeypatch.setattr("src.signals.brief.brief_for", boom)
    text, message = _digest(monkeypatch, digest_summary="ai")
    assert "Pipeline" in text
    assert "summary left out (RuntimeError)" in message


# ---------------------------------------------------------------- prices
def test_the_nightly_prices_always_include_the_market():
    row = {"ticker": "AAPL", "mn": "2024-01-02", "mx": "2026-12-01", "asset_name_raw": ""}
    assert [r["ticker"] for r in _with_benchmark([row])] == ["AAPL", "SPY"]
    spy = row | {"ticker": "SPY"}
    assert _with_benchmark([row, spy]) == [row, spy]
    assert _with_benchmark([]) == []
