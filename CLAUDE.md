# CLAUDE.md

Read this first. It is a map so you don't re-explore the repo each session.
Detailed docs already exist — **don't duplicate, just open them when needed**:

- **AGENTS.md** — full module reference, CLI commands, data model, API architecture, conventions. **Authoritative for the Python data layer.**
- **README.md** — setup, env vars, legal notes, CSV schema.
- **PROJECT_INDEX.md** — file-by-file index of `src/` (read on demand instead of globbing/grepping).
- **PATTERNS_ROADMAP.md** — pattern-detection features, shipped and planned.
- **ROADMAP.md** — shipped vs open work across the whole app · **CHANGELOG.md** — what changed when.
- **docs/diary.md** — what we found out. When a task found something out (a result, a wrong assumption, a trap in the data), add a dated entry to [docs/diary.md](docs/diary.md) before reporting it done, failures included. Read it before investigating something that may already be answered. This repository is public: no personal data there.

> **Finance workspace.** For planning, prioritisation and decision analysis, read
> the shared [mission](../F0_FinancialFreedom/MISSION.md) and [working rules](../F0_FinancialFreedom/AGENTS.md) when available.
> Keep personal details out of Git.

## What this project is

Python tracker for U.S. House + Senate financial disclosures: PDFs → SQLite → CSV/dashboard.
CLI entrypoint: `python -m src.main <command>` (see AGENTS.md table).
Tests: `pytest` from repo root. Venv: `.venv\Scripts\python.exe`.

## Dashboard (FastAPI + React)

The Streamlit dashboard has been replaced by a **FastAPI JSON API (`src/api/`) + React frontend** (`frontend/` — Vite + Mantine + TanStack Query/Table + ECharts). Python data layer (db, ingest, parse, schema, Polygon cache, CLI) is untouched.

**Executive branch (OGE):** the pipeline also ingests OGE Form 278-T (periodic transactions) and 278e (annual report) PDFs for the U.S. President (`chamber='Executive'`). 278-T rows land in `transactions` like PTRs; 278e rows land in a dedicated `executive_holdings` table (snapshot of holdings, not trades). Source URLs are hard-coded in `src/oge_source.py`.

**Clean-boundary rule:** no Streamlit imports anywhere under `src/api/`. Analytics live in `src/api/repository.py`, `_constants.py`, `_format.py`, `_sparklines.py`, and `_*_analytics.py`.

- Run API: `python -m src.api` (env `API_SERVER_PORT`, default 9001).
- Run frontend: `cd frontend && npm run dev` (Vite on :5173; proxies `/api/*` to the API; all `fetch` uses `credentials: "include"`).
- Auth: signed httpOnly session cookie (Starlette SessionMiddleware). Production uses the **owner login** (`src/api/owner_login.py`): `SITE_LOGIN_EMAIL` + `SITE_LOGIN_PASSWORD_HASH`, the same hash as SearchForAlpha and 13F, replacing the legacy `APP_USERNAME`/`APP_PASSWORD` when set. With the hash set the API refuses to start without a 32+ character `APP_SESSION_SECRET`.
- One time frame for every page: `PeriodFilter` in the top bar → `?lookback=` (3m / 6m / YTD / 1–10 y rolling / all), read by `FilterContext` and `query.period_params`.
- Senate has no page of its own any more: Home and Members take a chamber switch, and `/senate` redirects to `/?chamber=senate`.
- Apps menu (`SiblingApps.tsx`) links SearchForAlpha and 13F on the current ticker — owner only, never towards a demo. Contract shared by the three repos: `docs/cross-app-links.md`.
- API tests: `tests/test_api_*.py`. Frontend tests: `cd frontend && npm test`.
- Production: `https://congress.noeinsolutions.com` — the shared nginx edge holds the certificate and forwards to Caddy on `172.17.0.1:8080`, which serves `frontend/dist/` and proxies `/api/*` — see `deploy/README.md`.

## Senate source

Since 2026-10-26 `efdsearch.senate.gov` refuses the VPS and Italian connections (Akamai "Access Denied"). Senate trades now come from Financial Modeling Prep (`src/senate_fmp.py`, `FMP_API_KEY`): its free plan returns only the newest 25 rows, so `poll-senate-fmp` runs every 30 minutes from cron and merges into `data/raw/senate/fmp/<eFD uuid>.json`. A poll whose 25 rows are all new may have missed some and sends one "Senate trades may be missing" notice. `ingest-senate` parses those files like eFD HTML; an eFD copy of the same filing still wins.

## Scanned House filings

Paper PTRs are images with no text; `src/ingest_house_scans.py` reads them locally (OpenCV for the table, RapidOCR + Tesseract for the text, no paid service).

- The amount is an X in a column, so `scan_layouts.py` must recognise the printed form. A new form means new widths there, never a looser tolerance: one lost line shifts every amount.
- Doubtful rows live in `scan_holds`, **never in `transactions`**: alerts, exports and SearchForAlpha read that table and would count them. The Review page confirms or discards them.
- Scanned trades carry `transactions.read_from = 'scan'`; any new trade table must show it (`DirectionBadge readFrom=`).
- Raise `READER_VERSION` in `scan_store.py` to read again the filings that gave no trades.

## SearchForAlpha digest hook

After notifications, `scripts/nightly_ingest.sh` runs `scripts/run_alpha_flow.sh`, which asks SearchForAlpha's lab container to write the alpha digest from `data/db/recent_trades.json` and F8's DuckDB. That file (`export-recent-trades`, `src/recent_trades_export.py`) is the whole contract: every rule about a trade (buy/sell, amounts, party, structured notes) stays here, SearchForAlpha only filters on the user's watchlist and sends. Never rename or drop a field without raising `VERSION` and changing `lib/alpha_flow/sources.py` there. After the digest the script refreshes the Yahoo price cache, which no message waits for. The nightly job runs as `deploy`, which is not in the docker group, so the script runs the one command `/etc/sudoers.d/f9-alpha-flow` allows, word for word. A missing container is logged and never fails the night.

## Notifications (Telegram)

`src/notify/` sends **one message per nightly run**, and nothing when nothing
qualifies — silence is the signal. By default (`CONGRESS_NOTIFY_FOLLOW_ONLY`) it
covers **only followed people** (`following.py`: a list of names, the top 10 by
result, clearly good timing; ranking saved once a month in `notification_state`).
With it off, four event kinds from anyone: options, large trades
(disclosed *floor* over the threshold), member clusters on one ticker, filings
past the 45-day STOCK Act deadline. Plus a self-gating weekly digest that also
reports pipeline staleness.

- CLI: `notify-events`, `notify-digest`, `notify-test`, `notify-failure` (all take `--dry-run`).
- Wired into `scripts/nightly_ingest.sh`; **no second cron entry needed** — the digest gates itself on `CONGRESS_NOTIFY_DIGEST_WEEKDAY`. Cron file: `deploy/f9-congress-trading.cron`.
- The nightly script records start/problem/fail/finish with `nightly-status` (`src/nightly_status.py`), which feeds the dashboard's "Auto-update" line. Code shared with the Refresh button reports through `record_problem_if_nightly`.
- The sidebar Refresh job ends with `src/post_ingest.py` (exports → behaviour patterns → trades file for SearchForAlpha → alerts → digest with `force=True` and a 12 h `cooldown_hours`, so a double click sends one digest; `POST /api/admin/send-digest` is the explicit resend, no cooldown). Keep its steps in step with the nightly script; tests patch `src.post_ingest.run_post_ingest` so a refresh test never writes CSVs or calls Telegram.
- **Invariant to preserve:** the `last_transaction_id` high-water mark advances *only* after Telegram confirms delivery, so an outage delays alerts instead of dropping them (`tests/test_notify_service.py` locks this down).
- Rows filed more than `CONGRESS_NOTIFY_MAX_FILING_AGE_DAYS` (30) ago are loaded but never alerted on, so a backfill (the first Senate download reaches back to 2023) stays silent (`recent_filings` in `events.py`).
- Detection rules are pure functions over a prepared frame — add a detector in `events.py`, never inline in `service.py`.
- Reuses `repository._prepare_transactions` and `_patterns_analytics.detect_coordinated_trades` so an alert can't disagree with the dashboard.

## Secrets

Every credential is read through `os.getenv()` in `src/config.py`, with the real
values in a gitignored `.env` (`.env.example` is the template and stays empty).
Keep it that way: never assign a credential as a literal in a module.

This is not a style preference. The sibling repo `F8_F13Screener` published a
live Telegram bot token for three and a half months, because a `config_secret.py`
holding it as a literal was committed and never gitignored, and because a
committed `.pyc` carried the same literal compiled in. Thirteen
`src/__pycache__/*.pyc` files were committed here too (removed in `2fe3307`), and
they were harmless only because the bytecode held variable *names* and not
values. `.gitignore` listing `__pycache__/` does nothing for a file already
tracked.

`tests/test_no_committed_secrets.py` holds the line: it fails if `.env` is
tracked or unignored, if any `.pyc` is tracked, or if a token-shaped or
credential-shaped literal appears in a tracked file. `ALLOWED_LITERALS` there is
the one escape hatch and is only ever allowed to shrink.

## Token-saving conventions

- Need a module's purpose or location? Check **PROJECT_INDEX.md** / AGENTS.md tables first — don't grep the tree (includes `frontend/` component/chart/route tables).
- Keep changes small and targeted; PTR/FD parsing is layout-sensitive — match existing patterns.
- API routers stay thin; logic lives in `repository.py`/`query.py`.
- **Frontend page recipe:** `PageState` + `SectionIntro` + `ChartCard`; KPIs via `KpiTile` only (optional detail/sparkline/delta).
- **Frontend table recipe:** wrap every wide table in `CardTable` with `phoneSpans`, never `Table.ScrollContainer` directly, or it scrolls sideways on a phone.
- **Frontend chart recipe:** pure option builder in `frontend/src/charts/` + thin wrapper that uses `EChartsChart` (do not import `echarts-for-react` elsewhere).
- **Entity navigation:** `MemberLink` / `TickerLink` / `entityLinks.ts` — reuse before inventing new link helpers.
