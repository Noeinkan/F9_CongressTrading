"""Names for House PTR filers whose PDF header could not be read.

When the parser finds no filer name (scanned or hand-filled PDFs), ingest used
to fall back to the PDF's file name, i.e. the document number, and created a
member called "8220731". The FD metadata index already knows who filed that
document (``fd_filings.member`` for the same ``doc_id``), so that name is used
instead, and existing doc-number members are renamed by moving their filings.

The header itself varies too: "Marjorie Taylor Greene" and "Marjorie Taylor Mrs
Greene", "Thomas Suozzi" and "Thomas R. Suozzi" were two people each on every
page (Dec 2026). :func:`person_key` says who is the same person.
"""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from typing import Any

from .db import upsert_member
from .member_parties import _NAME_NOISE_TOKENS, disclosure_name_key, get_party_lookup, name_tokens
from .member_states import move_filings, ptr_member_state_and_party
from .utils import normalize_key, normalize_whitespace


def fd_member_for_doc(conn: sqlite3.Connection, chamber: str, doc_id: str | None) -> str:
    """Filer name from the FD metadata row sharing this ``doc_id`` ('' if none)."""
    doc = normalize_whitespace(doc_id or "")
    if not doc:
        return ""
    row = conn.execute(
        """
        SELECT member FROM fd_filings
        WHERE chamber = ? AND doc_id = ? AND COALESCE(member, '') <> ''
        ORDER BY id DESC
        LIMIT 1
        """,
        (chamber, doc),
    ).fetchone()
    return normalize_whitespace(row[0]) if row else ""


def person_key(name: str) -> tuple[str, str]:
    """First and last name, without titles, suffixes and initials ('', '' if none)."""
    tokens = name_tokens(name)
    words = [t for t in tokens if len(t) > 1] or tokens
    return (words[0], words[-1]) if words else ("", "")


def _tidiest(member: sqlite3.Row) -> tuple[int, int]:
    """Sort key: names without a title in the middle or a repeated word, then the oldest."""
    words = normalize_key(member["full_name"]).split()
    names = [i for i, w in enumerate(words) if w not in _NAME_NOISE_TOKENS]
    inside = words[names[0] : names[-1] + 1] if names else []
    faults = sum(w in _NAME_NOISE_TOKENS for w in inside) + len(inside) - len(set(inside))
    return faults, int(member["id"])


def _members_with_trades(conn: sqlite3.Connection, chamber: str = "", state: str = "") -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT id, full_name, chamber, state FROM members m
        WHERE chamber IN ('House', 'Senate') AND state <> '' AND (? = '' OR (chamber = ? AND state = ?))
          AND EXISTS (SELECT 1 FROM filings f JOIN transactions t ON t.filing_id = f.id WHERE f.member_id = m.id)
        ORDER BY id
        """,
        (chamber, chamber, state),
    ).fetchall()


def _is_shared_name(name: str, chamber: str, state: str, lookup: dict[str, Any]) -> bool:
    """Two legislators of one chamber and state with this first and last name."""
    key = person_key(name)
    known = {
        row["official_full"]
        for row in lookup.get("by_last", {}).get(key[1], [])
        if row["chamber"] == chamber and row["state"] == state and person_key(row["official_full"]) == key
    }
    return len(known) > 1


def merge_member_spellings(conn: sqlite3.Connection, *, lookup: dict[str, Any] | None = None) -> dict[str, int]:
    """Move the filings of a person's other spellings onto one member. Idempotent."""
    lookup = lookup if lookup is not None else get_party_lookup()
    people: dict[tuple[str, ...], list[sqlite3.Row]] = defaultdict(list)
    for member in _members_with_trades(conn):
        key = person_key(member["full_name"])
        if key[1] and not member["full_name"].isdigit():
            people[(member["chamber"], member["state"], *key)].append(member)
    stats = {"people": 0, "spellings": 0, "left": 0}
    for (chamber, state, *_), spellings in people.items():
        if len(spellings) < 2 or _is_shared_name(spellings[0]["full_name"], chamber, state, lookup):
            continue
        keep, *others = sorted(spellings, key=_tidiest)
        stats["people"] += 1
        for other in others:
            if move_filings(conn, int(other["id"]), int(keep["id"])):
                stats["left"] += 1
                continue
            conn.execute(
                "UPDATE OR IGNORE trades SET member = ? WHERE chamber = ? AND member = ?",
                (keep["full_name"], chamber, other["full_name"]),
            )
            conn.execute("DELETE FROM members WHERE id = ?", (other["id"],))
            stats["spellings"] += 1
    conn.commit()
    return stats


def existing_ptr_member_name(conn: sqlite3.Connection, name: str, *, chamber: str, state: str) -> str:
    """Spelling already used by this filer's other PTRs, so trades stay under one name.

    FD metadata writes "Kelly Louise Morrison" one year and "Hon. Kelly Louise
    Morrison" the next, and PDF headers vary as much. Someone with trades is
    matched by :func:`person_key`; otherwise the title-free name must be equal,
    since thousands of candidates never trade and some share a name.
    """
    traders = [m for m in _members_with_trades(conn, chamber, state) if person_key(m["full_name"]) == person_key(name)]
    if traders and not _is_shared_name(name, chamber, state, get_party_lookup()):
        return min(traders, key=_tidiest)["full_name"]
    key = disclosure_name_key(name)
    if not key:
        return name
    for row in conn.execute(
        "SELECT full_name FROM members WHERE chamber = ? AND state = ? AND district = '' ORDER BY id",
        (chamber, state),
    ):
        if not row[0].isdigit() and disclosure_name_key(row[0]) == key:
            return row[0]
    return name


def rename_doc_number_members(
    conn: sqlite3.Connection,
    *,
    lookup: dict[str, Any] | None = None,
) -> dict[str, int]:
    """Move filings off House members named after a document number.

    Idempotent: once a doc-number member has no filings left it is deleted, so
    the next run finds nothing.
    """
    lookup = lookup if lookup is not None else get_party_lookup()
    members = conn.execute(
        "SELECT id, full_name FROM members WHERE chamber = 'House' ORDER BY id"
    ).fetchall()
    stats = {"candidates": 0, "renamed": 0, "unresolved": 0}
    for member in members:
        old_name = member["full_name"]
        if not old_name.isdigit():
            continue
        stats["candidates"] += 1
        member_id = int(member["id"])
        fd_name = fd_member_for_doc(conn, "House", old_name)
        if not fd_name:
            stats["unresolved"] += 1
            continue
        state, party = ptr_member_state_and_party(
            conn, full_name=fd_name, chamber="House", doc_id=old_name, lookup=lookup
        )
        name = existing_ptr_member_name(conn, fd_name, chamber="House", state=state)
        target_id = upsert_member(conn, full_name=name, chamber="House", state=state, party=party)
        if move_filings(conn, member_id, target_id):
            stats["unresolved"] += 1
            continue
        conn.execute(
            "UPDATE trades SET member = ? WHERE chamber = 'House' AND member = ?",
            (name, old_name),
        )
        conn.execute("DELETE FROM members WHERE id = ?", (member_id,))
        stats["renamed"] += 1
    conn.commit()
    return stats
