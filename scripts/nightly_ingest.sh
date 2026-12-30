#!/usr/bin/env bash
# Nightly data ingest + CSV export + Telegram notifications for the Congress
# Trading dashboard. Triggered by /etc/cron.d/f9-congress-trading, installed
# from deploy/f9-congress-trading.cron. The sidebar Refresh button runs the same
# steps from the API (src/post_ingest.py), sending the digest on any weekday
# unless one went out in the last 12 hours.
#
# This script updates the data + CSVs that the API reads and then reports what
# arrived; the congress-api systemd unit keeps managing the process
# independently.
#
# Why flock?
#   Cheap insurance against overlap if a run stalls past the next night's fire.
#   Lock is held for the duration of the script; second run exits 0 immediately.
#
# Why set -euo pipefail?
#   Any failed step aborts the rest, so a broken ingest does not silently leave
#   half-updated CSVs. Final "done" line in the log proves it ran to completion.
#
# Why an ERR trap?
#   A crashed ingest used to be visible only to whoever opened the log. The trap
#   sends one Telegram message naming the failing line, which is the difference
#   between noticing tonight and noticing in three weeks.
#
# Why both notify commands every night?
#   notify-events is silent unless something notable landed, and notify-digest
#   self-gates to CONGRESS_NOTIFY_DIGEST_WEEKDAY (Monday by default). One cron
#   entry therefore covers both the instant alerts and the weekly roundup.

set -euo pipefail
umask 077

REPO="/opt/F9_CongressTrading"
PYTHON="${REPO}/.venv/bin/python"
LOG_DIR="/var/log/f9-congress-trading"
LOG="${LOG_DIR}/ingest.log"
LOCK="/var/lock/f9-congress-trading-ingest.lock"
RUN_AS="deploy"

# Why drop to the deploy user?
#   The API (congress-api.service) runs as 'deploy' and its Refresh button
#   rewrites the same files. When cron ran this script as root, every file it
#   created under data/ was root-owned with mode 0600, and the next Refresh died
#   with "[Errno 13] Permission denied" on data/raw/senate/*.html (Oct 2026).
#   As root we only repair ownership, then re-exec as deploy, so an old cron
#   entry that still says "root" is harmless.
if [ "$(id -u)" -eq 0 ]; then
  mkdir -p "$LOG_DIR"
  touch "$LOG" "$LOCK"
  chown "$RUN_AS:$RUN_AS" "$LOG_DIR" "$LOG" "$LOCK"
  chown -R "$RUN_AS:$RUN_AS" "$REPO/data"
  exec runuser -u "$RUN_AS" -- bash "$0" "$@"
fi

mkdir -p "$LOG_DIR"

# The dashboard's "Last automatic update" line reads what this records
# (src/nightly_status.py). Best-effort: it must never fail the night.
export CONGRESS_NIGHTLY_RUN=1
record_status() {
  (cd "$REPO" && "$PYTHON" -m src.main nightly-status "$@") || true
}

on_error() {
  local rc=$?
  local line="${1:-unknown}"
  {
    echo "[$(date -Iseconds)] FAILED at line ${line} (rc=${rc})"
    record_status fail --message "The nightly update stopped with an error, so some data may be missing."
    # Best-effort alert. It must never turn a data failure into a shell error,
    # hence the `|| true`: if Telegram is also down, the log line above stands.
    cd "$REPO" 2>/dev/null && "$PYTHON" -m src.main notify-failure \
      --message "Nightly ingest failed at line ${line} (rc=${rc}). Log: ${LOG}" || true
  } >> "$LOG" 2>&1
  exit "$rc"
}
trap 'on_error $LINENO' ERR

# Open the lock FD once and keep it for the whole script. flock -n fails (rc=1)
# if another process already holds the lock, so we exit 0 in that case.
exec 9>>"$LOCK"
if ! flock -n 9; then
  echo "[$(date -Iseconds)] another ingest is already running; exiting" >> "$LOG"
  exit 0
fi

notify_rc=0

{
  echo "================================================================"
  echo "[$(date -Iseconds)] nightly ingest starting (pid=$$)"
  echo "HEAD: $(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo unknown)"
  cd "$REPO"
  record_status start

  # ingest-all reads the House Clerk's yearly index but never re-downloads it,
  # so without this step the House side froze at whatever index was on disk
  # (12-16 Sep 2026: four nights, six filings missed). --refresh re-fetches the
  # current year, exactly as the sidebar Refresh button does.
  echo "--- download-house-fd ---"
  # If the Clerk's site is down the rest of the night still runs on the copy
  # already on disk, but it says so: this used to end as "done (rc=0)".
  if ! "$PYTHON" -m src.main download-house-fd --refresh; then
    record_status problem --message "The House filing list could not be downloaded, so new House trades may be missing."
    "$PYTHON" -m src.main notify-failure \
      --message "House filing list not downloaded: new House trades may be missing tonight. The rest of the ingest carries on. Log: ${LOG}" || true
  fi

  # New Executive filings added to the registry, as the Refresh button does.
  # Files already on disk are skipped, so most nights this asks for nothing.
  echo "--- download-oge ---"
  if ! "$PYTHON" -m src.main download-oge; then
    record_status problem --message "An Executive (OGE) filing could not be downloaded."
  fi

  echo "--- ingest-all ---"
  "$PYTHON" -m src.main ingest-all

  echo "--- export-csv ---"
  "$PYTHON" -m src.main export-csv
  echo "--- export-fd-csv ---"
  "$PYTHON" -m src.main export-fd-csv
  echo "--- export-review-csv ---"
  "$PYTHON" -m src.main export-review-csv

  # Behaviour vs each politician's own 12-month history (PATTERNS_ROADMAP.md §3).
  # Best-effort: the data is already on disk and the Patterns page computes the
  # same thing live, so a failure here must not cost tonight's alerts.
  echo "--- export-behaviour-patterns ---"
  "$PYTHON" -m src.main export-behaviour-patterns || echo "behaviour patterns: export failed; ingest still succeeded"

  # Notifications run after the data is on disk, and their failures are
  # collected rather than fatal: the ingest already succeeded, and a Telegram
  # outage must not make the night look like a data failure. The non-zero exit
  # at the end is what surfaces it to cron.
  echo "--- notify-events ---"
  "$PYTHON" -m src.main notify-events || notify_rc=$?
  echo "--- notify-digest ---"
  "$PYTHON" -m src.main notify-digest || notify_rc=$?

  # The trades that digest reads (src/recent_trades_export.py). If this fails the
  # digest still goes out and says its Congress data is old.
  echo "--- export-recent-trades ---"
  if ! "$PYTHON" -m src.main export-recent-trades; then
    record_status problem --message "The trades file for SearchForAlpha was not written, so its digest shows old Congress trades."
  fi

  # SearchForAlpha lab digest. Best-effort: this night's data is already on
  # disk, and the lab container may be absent on a host that has not deployed
  # F2. scripts/run_alpha_flow.sh exits 0 in that case.
  echo "--- alpha-flow digest ---"
  bash "$REPO/scripts/run_alpha_flow.sh" || echo "alpha-flow: digest command failed; congress ingest still succeeded"

  # Daily closes for the return and P&L columns. Nothing refreshed them before, so
  # they stood still from 3 August to December 2026. Last on purpose: it takes
  # 10-20 minutes and no message waits for it. The command fails when Yahoo
  # answered for too few tickers; the old prices stay in place either way.
  echo "--- warm-yahoo-price-cache ---"
  if ! timeout 45m "$PYTHON" -m src.main warm-yahoo-price-cache --progress-every 500; then
    record_status problem --message "Share prices could not be refreshed, so returns may be out of date."
  fi

  # The count on the "After disclosure" card of a member's page, from tonight's prices.
  echo "--- export-after-disclosure ---"
  timeout 15m "$PYTHON" -m src.main export-after-disclosure || echo "after disclosure: count failed; the page keeps the last one"

  if [ "$notify_rc" -ne 0 ]; then
    record_status problem --message "The data is up to date, but the Telegram message was not delivered."
  fi
  record_status finish

  if [ "$notify_rc" -ne 0 ]; then
    echo "[$(date -Iseconds)] nightly ingest done, NOTIFICATIONS FAILED (rc=${notify_rc})"
  else
    echo "[$(date -Iseconds)] nightly ingest done (rc=0)"
  fi
} >> "$LOG" 2>&1

exit "$notify_rc"
