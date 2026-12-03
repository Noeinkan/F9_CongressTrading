"""Nightly export of the behaviour-vs-history patterns (PATTERNS_ROADMAP.md section 3).

Runs after the CSV exports, from ``scripts/nightly_ingest.sh`` (CLI
``export-behaviour-patterns``) and from the sidebar Refresh (``src/post_ingest.py``).
It writes the *whole history* of point-in-time evaluations, not only the latest
night, so the files double as a backtest log: every row was decided with the
filings public on its own ``known_date``, never with later ones.

Thresholds come from the ``CONGRESS_PATTERNS_*`` environment variables, the
same defaults the Patterns page uses when no override is passed.
"""
from __future__ import annotations

from pathlib import Path

from .api._behaviour_analytics import BURST_COLUMNS, CLUSTER_COLUMNS, TRADE_COLUMNS, analyse
from .api._behaviour_baseline import BehaviourThresholds, activity_bursts

FILES = {
    "trades": "behaviour_unusual_trades.csv",
    "bursts": "behaviour_busy_spells.csv",
    "clusters": "behaviour_shared_timing.csv",
}


def export_behaviour_patterns(out_dir: Path) -> str:
    """Write the three CSVs into ``out_dir``; return a one-line summary."""
    from .api import repository

    frame, _source = repository.load_transactions()
    thresholds = BehaviourThresholds.from_env()
    scored, clusters = analyse(frame, thresholds)
    out_dir.mkdir(parents=True, exist_ok=True)
    unusual = scored[scored["unusual"]] if not scored.empty else scored
    bursts = activity_bursts(scored, thresholds) if not scored.empty else scored
    for key, data, columns in (
        ("trades", unusual, TRADE_COLUMNS),
        ("bursts", bursts, BURST_COLUMNS),
        ("clusters", clusters, CLUSTER_COLUMNS),
    ):
        target = out_dir / FILES[key]
        present = [c for c in columns if c in data.columns]
        if present:
            data.loc[:, present].to_csv(target, index=False)
        else:  # nothing found tonight: still write the header, so readers see "empty", not "missing"
            target.write_text(",".join(columns) + "\n", encoding="utf-8")
    return (
        f"{len(unusual)} unusual trades, {len(bursts)} busy spells, "
        f"{len(clusters)} shared-timing clusters"
    )
