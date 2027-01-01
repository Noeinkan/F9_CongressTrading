"""Gemini retells the week's facts; every sentence is checked against the facts it cites.

The model gets numbered facts and must say which ones each sentence uses. A sentence
with a figure, a name, a ticker or a direction that its facts do not contain rejects
the whole text: one more try with the reason, then the caller uses its fixed text.

Settings (``.env``): ``GEMINI_API_KEY``, and ``GEMINI_MODEL`` (default
``gemini-flash-latest``, Google's name for its newest Flash model).
"""
from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Callable
from typing import Any

import requests

logger = logging.getLogger(__name__)

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-flash-latest"
TIMEOUT_SECONDS = 60.0
TRIES = 2

MIN_SENTENCES, MAX_SENTENCES = 3, 5
MAX_SENTENCE_CHARS = 280

PROMPT = """\
You write the opening lines of a weekly message about share trades disclosed by members of the US Congress.
The reader is smart but not a trader, and reads it on a phone.

Write {low} to {high} sentences in plain English that read as one short news paragraph, each about something different:
1. First the shape of the week: how many members and share trades (keep the words "share trades"). When there is a W2 fact, say at once who filed most of them,
   and if that filing was late.
2. Then the one or two people whose trades were most unusual for them, if any.
3. Then several people trading the same share, or how the price of a share has moved since the disclosure.
Choose: two facts told clearly are better than five listed. Skip what is ordinary.

Rules:
- Use only the facts below. Each sentence lists the ids of the facts it uses, and says nothing they do not say.
- Copy figures, amounts, dates and tickers exactly as written. Do not add up, round or convert anything.
- Call people by first name and surname, without "Rep." or "Sen.". Never "he" or "she": repeat the surname, or "they".
- Never guess why someone traded. No forecasts, no advice, no praise or blame, no hint of wrongdoing.
- A price move is not a result of the trade, and not the person's gain or loss.
- Write full sentences a person would say. Call a company by its name, with the ticker once in brackets.
- No lists, no semicolons, no markdown, no emoji.

Reply with JSON only: {{"sentences": [{{"text": "...", "facts": ["P1", "S2"]}}]}}

Facts:
{facts}
"""


class WriterError(Exception):
    """Gemini gave no text. The message is safe to log: never a key or a URL."""


def is_configured() -> bool:
    return bool((os.getenv("GEMINI_API_KEY") or "").strip())


def ask_gemini(prompt: str) -> str:
    key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not key:
        raise WriterError("GEMINI_API_KEY is not set")
    model = (os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_MODEL
    body = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.3,
            # Retelling a few lines needs little thought: left to itself it took 28 to 57 seconds.
            "thinkingConfig": {"thinkingLevel": "low"},
        },
    }

    def post() -> requests.Response:
        return requests.post(
            API_URL.format(model=model), json=body, headers={"x-goog-api-key": key}, timeout=TIMEOUT_SECONDS
        )

    try:
        response = post()
        if response.status_code == 400:  # a model without that setting
            del body["generationConfig"]["thinkingConfig"]  # type: ignore[attr-defined]
            response = post()
    except requests.RequestException as exc:
        raise WriterError(f"no answer from Gemini ({type(exc).__name__})") from None
    if response.status_code != 200:
        raise WriterError(f"Gemini answered HTTP {response.status_code}")
    try:
        parts = response.json()["candidates"][0]["content"]["parts"]
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        text = ""
    if not text.strip():
        raise WriterError("Gemini returned no text")
    return text


# --------------------------------------------------------------------------- #
# The check
# --------------------------------------------------------------------------- #
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?\s?(?:%|[KMB]\b)?")
_WORD = re.compile(r"[^\W\d_][\w'’.-]*")
_COUNTS = {w: str(i) for i, w in enumerate("two three four five six seven eight nine ten eleven twelve".split(), 2)}

_BOUGHT = re.compile(r"\b(?:bought|buys?|buying|buyers?|purchas\w+|acquir\w+)\b", re.IGNORECASE)
_SOLD = re.compile(r"\b(?:sold|sells?|selling|sellers?|sales?|divest\w*)\b", re.IGNORECASE)
_ROSE = re.compile(r"\b(?:rose|risen|rising|gain\w*|climb\w*|jump\w*|increas\w+|higher)\b", re.IGNORECASE)
_FELL = re.compile(r"\b(?:fell|fallen|falling|declin\w+|dropp?\w*|los[ts]\w*|slid\w*|decreas\w+|lower)\b", re.IGNORECASE)
#: The market's own move, so that it cannot be swapped with the share's.
_MARKET = re.compile(r"S&P 500 (?:\w+ ){0,3}([\d.]+)%")
_PAIRED = (("a purchase", _BOUGHT), ("a sale", _SOLD), ("a rise", _ROSE), ("a fall", _FELL))

_NOT_ALLOWED = re.compile(
    r"\b(?:he|she|his|hers?|him|should|recommend\w*|advis\w+|opportunit\w+|bullish|bearish|undervalued|overvalued|"
    r"expect\w*|predict\w*|forecast\w*|will|suspicious\w*|insiders?|illegal\w*|unethical|corrupt\w*|scandal\w*|"
    r"because|signal\w*|profit\w*|smart|savvy)\b",
    re.IGNORECASE,
)
#: Capitalised words that name nobody: they may start a sentence or be used anywhere.
_COMMON = set(
    "a about across additionally after all also although among an and another around as at before between both but by compared during each "
    "elsewhere even every few for four five from however in it its just like many meanwhile members more most nearly no not of "
    "on one only other others over prices roughly separately several shares similarly since six some still that the their them "
    "there these they this those three though trading two under unlike unusually unusual usually was were what when where while "
    "with within seven eight nine ten congress congressional house senate us u.s i".split()
)


def _numbers(text: str) -> set[str]:
    return {m.replace(",", "").replace(" ", "").rstrip(".") for m in _NUMBER.findall(text)}


def _words(text: str) -> set[str]:
    return {w.strip("'’.-").removesuffix("'s").removesuffix("’s").lower() for w in _WORD.findall(text)}


def _names(text: str) -> list[str]:
    """Words written like a name or a ticker: people, companies, symbols, months."""
    return [w.strip("'’.-").removesuffix("'s").removesuffix("’s") for w in _WORD.findall(text) if w[0].isupper()]


def sentence_problem(text: str, cited: list[str]) -> str:
    """What the sentence says that its facts do not; empty when nothing."""
    source = " ".join(cited)
    if len(text) > MAX_SENTENCE_CHARS:
        return f"longer than {MAX_SENTENCE_CHARS} characters"
    if re.search(r"[<>*_`#\n]|https?:", text):
        return "contains formatting"
    banned = _NOT_ALLOWED.search(text)
    if banned:
        return f'uses "{banned.group(0)}"'
    known = _numbers(source)
    for number in _numbers(text):
        if number not in known:
            return f'the figure "{number}" is not in the cited facts'
    for word in _words(text):
        if word in _COUNTS and _COUNTS[word] not in known and int(_COUNTS[word]) != len(cited):
            return f'the count "{word}" is not in the cited facts'
    vocabulary = _words(source)
    for name in _names(text):
        if name.lower() not in vocabulary and name.lower() not in _COMMON:
            return f'"{name}" is not in the cited facts'
    if not set(_MARKET.findall(text)) <= set(_MARKET.findall(source)):
        return "gives the S&P 500 a move that is not its own"
    for what, pattern in _PAIRED:
        if pattern.search(text) and not pattern.search(source):
            return f"speaks of {what} that the cited facts do not contain"
    return ""


def check(raw: str, facts: dict[str, str]) -> tuple[list[str], str]:
    """``(sentences, "")`` when the answer can be sent, ``([], reason)`` when not."""
    try:
        rows: Any = json.loads(raw)["sentences"]
        sentences = [(" ".join(str(r["text"]).split()), [str(i) for i in r["facts"]]) for r in rows]
    except (ValueError, KeyError, TypeError):
        return [], "the answer is not the JSON that was asked for"
    if not MIN_SENTENCES <= len(sentences) <= MAX_SENTENCES:
        return [], f"{len(sentences)} sentences instead of {MIN_SENTENCES} to {MAX_SENTENCES}"
    for n, (text, ids) in enumerate(sentences, 1):
        unknown = [i for i in ids if i not in facts]
        if not text or not ids or unknown:
            return [], f"sentence {n} cites no known fact"
        problem = sentence_problem(text, [facts[i] for i in ids])
        if problem:
            return [], f"sentence {n}: {problem}"
    return [text for text, _ in sentences], ""


def write(facts: dict[str, str], *, ask: Callable[[str], str] | None = None) -> tuple[list[str], str]:
    """Checked sentences, or none and the reason. Never raises for a bad answer."""
    prompt = PROMPT.format(low=MIN_SENTENCES, high=MAX_SENTENCES, facts="\n".join(f"{k}: {v}" for k, v in facts.items()))
    reason, asked = "", prompt
    for _ in range(TRIES):
        try:
            raw = (ask or ask_gemini)(asked)
        except WriterError as exc:
            return [], str(exc)
        sentences, reason = check(raw, facts)
        if sentences:
            return sentences, ""
        logger.warning("Weekly summary rejected: %s", reason)
        asked = f"{prompt}\nYour last answer was rejected: {reason}. Write it again and keep every rule."
    return [], f"rejected by the check ({reason})"
