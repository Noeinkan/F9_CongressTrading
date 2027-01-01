"""Give House trades already stored the whole name printed in their PDF, and the ticker printed with it.

Until Dec 2026 the reader kept only the first line of a name in every other trade, and the ticker,
usually on the second line, was guessed from what was left. Rows are found by the identity they were
stored with, so nothing is added or removed, and nothing is looked up online. Safe to run again.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from .db import upsert_issuer
from .ticker_lookup import _no_ticker_match, _try_disclosure_parenthetical_match, resolve_asset
from .utils import make_transaction_source_hash, normalize_key, normalize_whitespace


def _printed_rows(sha: str, rows: list[dict]) -> list[dict]:
    """Each printed trade with the identity ``ingest_house`` gives it."""
    out, seen = [], Counter()
    for row in rows:
        name = normalize_whitespace(row.get("asset") or "")
        if not name or not row.get("transaction_date"):
            continue
        first_line = normalize_whitespace(row.get("asset_first_line") or "") or name
        page = int(row["source_page"]) if row.get("source_page") else None
        fields = (
            sha, page, row.get("transaction_date"), first_line, row.get("transaction_type"),
            normalize_whitespace(row.get("amount_range") or ""), row.get("owner_type"),
        )
        base = make_transaction_source_hash(*fields)
        out.append({
            "name": name, "first_line": first_line, "page": page,
            "type": normalize_whitespace(row.get("transaction_type") or ""),
            "hash": make_transaction_source_hash(*fields, occurrence=seen[base]),
        })
        seen[base] += 1
    return out


def _pair(stored: list, printed: list[dict]) -> tuple[list[tuple], int]:
    """Stored rows with their printed line: by identity, else by page, name and type when unambiguous."""
    by_hash = {row["source_hash"]: row for row in stored}
    pairs, rest = [], []
    for line in printed:
        row = by_hash.pop(line["hash"], None)
        if row is None:
            rest.append(line)
        else:
            pairs.append((row, line))
    # Rows an old repair stored under another identity. Paired only when as many are left on both
    # sides and they all say the same, so the order between them does not matter.
    lines, rows = defaultdict(list), defaultdict(list)
    for line in rest:
        lines[(line["page"], line["first_line"], line["type"])].append(line)
    for row in by_hash.values():
        rows[(row["source_page"], row["asset_name_raw"], row["transaction_type"])].append(row)
    unpaired = 0
    for key, group in rows.items():
        wanted = lines.get(key, [])
        if len(wanted) == len(group) and len({line["name"] for line in wanted}) == 1:
            pairs.extend((row, {**line, "hash": row["source_hash"]}) for row, line in zip(group, wanted))
        else:
            unpaired += len(group)
    return pairs, unpaired


def complete_house_names(conn, filing_id: int, sha: str, rows: list[dict]) -> Counter:
    """Correct one filing. The caller commits. Returns what changed."""
    stored = conn.execute(
        """
        SELECT id, asset_name_raw, ticker, review_status, transaction_type, source_page, source_hash
        FROM transactions WHERE filing_id = ? AND read_from = '' ORDER BY id
        """,
        (filing_id,),
    ).fetchall()
    stats: Counter = Counter(rows=len(stored))
    pairs, stats["unpaired"] = _pair(stored, _printed_rows(sha, rows))
    for row, line in pairs:
        name, old = line["name"], row["ticker"] or ""
        renamed = name != row["asset_name_raw"]
        # Only what the filing itself settles. Otherwise the stored ticker stays as it is.
        match = _no_ticker_match(name) or _try_disclosure_parenthetical_match(name)
        if match is None:
            if renamed:
                conn.execute(
                    "UPDATE transactions SET asset_name_raw = ?, updated_at = datetime('now') WHERE id = ?",
                    (name, row["id"]),
                )
                stats["names"] += 1
            continue
        new = match.ticker or ""
        if not renamed and new == old and row["review_status"] == "exact_match":
            continue
        found = resolve_asset(conn, name, commit=False)
        issuer_id = upsert_issuer(
            conn, issuer_name=found["issuer_name"] or name, ticker=new, sector=found["sector"],
            industry=found["industry"], asset_type=found["asset_type"], commit=False,
        )
        conn.execute(
            """
            UPDATE transactions
            SET asset_name_raw = ?, asset_name_normalized = ?, issuer_id = ?, asset_type = ?, ticker = ?,
                cusip_or_figi = ?, confidence_score = ?, review_status = 'exact_match', updated_at = datetime('now')
            WHERE id = ?
            """,
            (name, found["asset_name_normalized"], issuer_id, found["asset_type"], new,
             found["cusip_or_figi"] or "", found["confidence_score"], row["id"]),
        )
        stats["reviews settled"] += conn.execute(
            "DELETE FROM review_queue WHERE transaction_id = ? AND reason = 'asset_resolution' AND status = 'open'",
            (row["id"],),
        ).rowcount
        stats["names"] += renamed
        if new != old:
            stats["ticker corrected" if new and old else "ticker added" if new else "ticker removed"] += 1
    return stats


def forget_cut_names(conn, cut_names: set[str]) -> int:
    """Drop what was remembered for names no trade carries any more.

    ``scan_names`` learns company names from that memory: "Corporation Common Stock" was BKV there.
    """
    in_use = {normalize_key(row[0]) for row in conn.execute("SELECT DISTINCT asset_name_raw FROM transactions")}
    gone = {normalize_key(name) for name in cut_names} - in_use
    return sum(
        conn.execute("DELETE FROM asset_resolution_cache WHERE asset_name_key = ?", (key,)).rowcount
        for key in gone
    )
