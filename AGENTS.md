# Agent instructions — Congress Trading

> **Finance workspace.** For planning, prioritisation and decision analysis, read
> the shared [mission](../F0_FinancialFreedom/MISSION.md) and [working rules](../F0_FinancialFreedom/AGENTS.md) when available.
> Weigh financial, geographic, professional and time freedom alongside quality of life today.
> Challenge assumptions and flag poor uses of time or capital. Keep personal details out of Git.



> **Migration complete:** the Streamlit dashboard has been replaced by a FastAPI JSON API (`src/api/`) + React frontend (`frontend/`). See **CLAUDE.md** for architecture and **PROJECT_INDEX.md** for the file map. This file remains authoritative for the Python data layer.



## Project



Python tracker for U.S. House and Senate public financial disclosures: raw PDFs under `data/raw/`, normalized data in SQLite under `data/db/`, optional CSV exports, and a React dashboard backed by the FastAPI API. Full setup, legal notes, and CSV schema: **README.md**.



## Environment



- **Python**: 3.10+

- **Interpreter**: prefer project venv `.venv\Scripts\python.exe` (Windows) — see README troubleshooting if imports fail.

- **Secrets**: `POLYGON_API_KEY`; optional `OPENFIGI_API_KEY`. `re-resolve-tickers` requires at least one of these; set `CONGRESS_RE_RESOLVE_NO_KEY_OK=1` to bypass the check (e.g. CI runs with no network).

- **App auth (optional, VPS)**: `SITE_LOGIN_EMAIL` + `SITE_LOGIN_PASSWORD_HASH` (owner login, `src/api/owner_login.py`; when set it replaces the legacy pair and requires a 32+ char `APP_SESSION_SECRET`), or legacy `APP_USERNAME`, `APP_PASSWORD` (non-empty enables login gate), `APP_SESSION_SECRET`, `APP_SESSION_COOKIE`, `APP_SESSION_HTTPS_ONLY`, `APP_SESSION_MAX_AGE`, `APP_CORS_ORIGINS`.

- **API server**: `API_SERVER_ADDRESS` (default `127.0.0.1`), `API_SERVER_PORT` (default `9001`), `API_RELOAD=1` for dev autoreload.

- **House PTR autodownload** (defaults in `src/config.py`): `HOUSE_PTR_AUTO_DOWNLOAD`, `HOUSE_PTR_AUTO_DOWNLOAD_MIN_YEAR`, `HOUSE_PTR_AUTO_DOWNLOAD_MAX_YEAR`, `HOUSE_PTR_DOWNLOAD_MIN_INTERVAL_SECONDS`. Be conservative with Clerk traffic; do not bulk-hammer `disclosures-clerk.house.gov`. Senate eFD has its own terms — README.



## Entrypoint



All CLI: **`python -m src.main <command>`** from repo root.



| Command | Purpose |

|--------|---------|

| `download-house-fd` | Bulk House FD zips → `data/raw/house/` (`--years`, `--overwrite`, `--zip-only`, `--refresh`). `--refresh` always re-fetches the current year (plus the previous one in Jan–Feb), like the sidebar Refresh; the nightly script runs it before `ingest-all`, which never re-downloads the index on its own. |

| `download-oge` | OGE Executive PDFs (278-T + 278e) → `data/raw/oge/<doc_id>.pdf` from the hard-coded registry in `src/oge_source.py` (`--filer NAME`, `--overwrite`). Conservative 1 req/sec; fails loud on 404. |

| `ingest-house` | House PTR + FD pipeline |
| `ingest-house-scans` | Reads House PTRs that are scanned images (`--minutes N`; no limit by default). `ingest-all` runs it with `HOUSE_SCAN_MAX_MINUTES` (20; 0 = off). Needs Tesseract |

| `ingest-senate` | Senate PTR: eFD PDF/HTML in `data/raw/senate/` plus FMP JSON in `data/raw/senate/fmp/` (an eFD file of the same filing wins). With `FMP_API_KEY` set it polls FMP once first |

| `poll-senate-fmp` | Newest 25 Senate trades from Financial Modeling Prep → `data/raw/senate/fmp/<eFD uuid>.json` (`src/senate_fmp.py`). efdsearch refuses non-US addresses since Oct 2026; the free plan has no older pages, so the server polls every 30 min and sends "Senate trades may be missing" when a whole page is new |

| `ingest-oge` | OGE Executive (278-T + 278e) PDFs from `data/raw/oge/`. 278-T rows go to `transactions`; 278e rows go to the dedicated `executive_holdings` table. |

| `ingest-all` | House + Senate + OGE |

| `export-csv` | Normalized trades → `--out` (default `data/congress_trades.csv`). Optional Polygon columns: `--polygon-pnl` [`--as-of YYYY-MM-DD`] [`--polygon-pnl-cache-only`] [`--polygon-pnl-refresh`] |

| `warm-polygon-price-cache` | Prefetch Polygon daily bars into `polygon_daily_bar_cache` for tickers in `transactions` (`--as-of`, `--refresh`, `--cache-only`, `--progress-every N`) |

| `export-fd-csv` | FD report CSV |

| `export-review-csv` | Review queue CSV |
| `export-behaviour-patterns` | Unusual trades, busy spells and shared-timing clusters vs each politician's 12-month history → `data/behaviour_*.csv` (PATTERNS_ROADMAP.md §3) |
| `export-recent-trades` | Trades filed in the last 60 days → `data/db/recent_trades.json`, the file SearchForAlpha's digest reads (`recent_trades_export.py`) |
| `signals-brief` | The week's facts for the weekly digest: who filed, what is unusual for them, shares and price moves, sectors. Prints only; `--days N`, `--json` (`signals/`) |
| `signals-report` | The digest's "In short" section as it would be sent. Prints only; `--days N`, `--no-ai` (fixed text), `--facts` (the lines given to Gemini) |
| `export-after-disclosure` | How many politicians stand out after disclosure, and how many would by luck → `data/db/after_disclosure_everyone.json`, read by the Members card (`after_disclosure_export.py`); keeps the old file if nothing can be judged |

| `re-resolve-tickers` | Re-resolve ticker/issuer on all SQLite transactions without re-parsing PDFs; uses disclosure text + cache/API (`--clear-asset-cache`) |

| `notify-events` | Telegram alert for notable rows ingested since the last run (followed people only; with `CONGRESS_NOTIFY_FOLLOW_ONLY=0`, anyone's options, large trades, coordinated clusters, late filings). Silent when nothing qualifies. `--dry-run` previews without sending or writing state. |

| `notify-digest` | Weekly roundup + pipeline-staleness line. Self-gates to `CONGRESS_NOTIFY_DIGEST_WEEKDAY`, so calling it nightly is correct (`--force`, `--dry-run`). |

| `notify-test` | Sends one test message — the fastest check that the bot token and chat id still work. |

| `nightly-status` | `start`, `problem`, `fail`, `finish` (`--message`): records the night for the dashboard's "Auto-update" line; called by `scripts/nightly_ingest.sh`. |
| `notify-failure` | One-line "nightly job failed" alert; called from the `ERR` trap in `scripts/nightly_ingest.sh` (`--message`). |



**Run the dashboard:** `python -m src.api` (API) + `cd frontend && npm run dev` (Vite dev server). See `frontend/README.md` and `deploy/README.md` for production (Caddy + static build).



Windows bootstrap: `powershell -ExecutionPolicy Bypass -File .\bootstrap.ps1 <same-subcommand>`.



## Layout



- **`src/`** — application code (core modules below).

- **`src/api/`** — FastAPI JSON API (routers, repository, analytics). No Streamlit imports.

- **`frontend/`** — React dashboard (Vite + Mantine + TanStack Query/Table + ECharts). Dev: `npm run dev` proxies `/api/*` to the FastAPI service. See `frontend/README.md`.

- **`data/raw/house/`**, **`data/raw/senate/`** — PDFs (and zips; pipeline may extract).

- **`data/db/`** — SQLite.

- **`data/cache/`** — ticker resolution cache.

- **`tests/`** — pytest test suite; run with `pytest` from repo root.



### Core modules in `src/`



| Module | Responsibility |

|--------|---------------|

| `config.py` | Paths, env vars, constants |

| `db.py` | SQLite connection, schema init, shared queries |

| `utils.py` | Shared utilities (`normalize_key`, text helpers) |

| `main.py` | CLI entrypoint (argparse) |

| `ingest_house.py` | House PTR + FD ingest orchestrator (batch parse/persist) |
| `ingest_house_scans.py` | Scanned (image-only) House PTRs, newest first, within a time limit; runs after `ingest_house` in `ingest-all` |
| `scan_grid.py` | Upright page + ruled table of a scanned PTR: columns, rows, ink in a cell |
| `scan_layouts.py` | Column proportions of the 16 known paper forms; a page that matches none is unread, never guessed |
| `scan_text.py` | Dates, owners and asset names from table cells (RapidOCR + Tesseract, both local) |
| `parse_ptr_scan.py` | Rows of a scanned PTR plus `scan_doubt`, the failed check that sends a row to the Review page |
| `scan_names.py` | Cautious company match for misread names: near-identical to one known name, or no ticker |
| `scan_store.py` | Saves clean rows in `transactions` (`read_from='scan'`), doubtful ones in `scan_holds`; confirm / discard |
| `house_ptr_download.py` | House PTR PDF autodownload + local zip extract |
| `house_ptr_repair.py` | House PTR filing/date repair, cut amounts, duplicate merge, backfill |
| `house_ptr_copies.py` | One House PTR = one document number: recognises a PDF moved to another path, deletes second copies |
| `member_parties.py` | congress-legislators map (`data/legislators_parties.json`): name → party/state matcher, `enrich-member-parties` backfill, API party overlay |
| `member_states.py` | State + party for PTR-created members (PTRs carry no state): from `fd_filings` by `doc_id`, else the legislators map; runs at PTR ingest and as a backfill at the start of `ingest_house` |
| `member_names.py` | House PTRs whose PDF header has no filer name: name from `fd_filings` by `doc_id` (never the document number); renames legacy doc-number members at the start of `ingest_house`. Also one name per person: `merge_member_spellings` joins two spellings in the same chamber (first + last name, titles ignored) |
| `nightly_status.py` | Record of the last nightly run (`data/cache/nightly_status.json`), written by the `nightly-status` command, read by `GET /api/admin/nightly-status` |
| `post_ingest.py` | After an ingest: CSV exports, behaviour patterns (`patterns_export.py`), the trades file for SearchForAlpha (`recent_trades_export.py`), Telegram alerts, digest. Last phase of the sidebar Refresh job (digest on any weekday, skipped if one went out in the last 12 h; `POST /api/admin/send-digest` resends on request); no step can fail the job |
| `pytest_leftovers.py` | Deletes rows an old test run wrote into the real DB (paths under `pytest-of-*`); run by `ingest-all` only, never inside `ingest_house`, so tests can't delete their own rows |
| `re_resolve_tickers.py` | Re-resolve ticker/issuer on existing SQLite transactions |

| `ingest_senate.py` | Senate PTR ingest pipeline |

| `ingest_oge.py` | OGE Executive (278-T + 278e) ingest pipeline (`chamber='Executive'`) |

| `oge_source.py` | Hard-coded OGE filing registry (dataclass + `TRUMP_OGE_FILINGS`) |

| `download_oge.py` | Conservative OGE PDF downloader (1 req/sec) |

| `parse_ptr.py` | PTR PDF parsing |
| `parse_ptr_history.py` | House electronic PTRs of 2014-2020, whose PDFs print sales as a small "s". Only for the research archive built by `scripts/house_history_archive.py` (`docs/disclosure-model-plan.md`); the site never loads them |
| `disclosure_cases.py` | Turns that archive's trades into the cases of the disclosure model, counting every row it drops. Prices: `scripts/house_history_cases.py` (`docs/disclosure-model-plan.md`) |

| `parse_fd.py` | Financial Disclosure PDF parsing |

| `parse_oge.py` | OGE 278-T (periodic) + 278e (annual) PDF parsing |

| `download_house_fd.py` | Bulk download from House Clerk |

| `house_ptr_names.py` | Gives stored House trades the whole printed name and its ticker (`scripts/complete_house_names.py`) |
| `printed_ticker.py` | What the filing itself says about the ticker: renamed symbols, preferred shares, classes that have none |
| `broker_names.py` | Undoes broker spellings and scanning slips in a company name |
| `known_securities.py` | Hand-checked list: renamed companies, funds, listed preferred shares |
| `scan_unlisted.py` | Scanned assets that never have a ticker: bonds, notes, options, cash, private funds |
| `ticker_lookup.py` | Ticker/CUSIP resolution |

| `issuer_enrichment.py` | Issuer metadata enrichment (stores a sector guessed from the name) |

| `ticker_sectors.py` | Sector by ticker from the committed `data/ticker_sectors.json`; wins over the stored guess when rows are read |

| `polygon_prices.py` | Polygon.io daily bar fetching + cache |

| `export_csv.py` | CSV export logic |

| `house_coverage.py` | House coverage tracking |

| `notify/` | Telegram alerting (see its own table below) |
| `signals/` | The week's facts, no score and no direction: `features.py` (pure; doubtful rows left out and counted), `brief.py` (`build_brief`, `load_brief`, `render_text`). Habits come from `_behaviour_baseline.py`, never a second rule `summary.py` turns them into numbered lines and the fixed text, `writer.py` asks Gemini and rejects any sentence its cited facts do not support. In the digest only with `CONGRESS_NOTIFY_DIGEST_SUMMARY=ai` or `plain`; a failure never stops the digest |



### `src/api/` modules



| Module | Purpose |

|--------|---------|

| `app.py` | FastAPI factory, session middleware, auth routes |

| `repository.py` | Data loading, caching, period filters |

| `query.py` | Request parsing, slice dependency |

| `filtering.py` | Server-side sort/filter for Raw |

| `_constants.py` | Column names, SQL queries, paths |

| `_format.py` | Number/currency/date formatting |

| `_sparklines.py` | KPI sparkline aggregation |

| `_home_analytics.py`, `_patterns_analytics.py`, `_tickers_analytics.py` | Page analytics |
| `_behaviour_baseline.py`, `_behaviour_timing.py`, `_behaviour_backtest.py`, `_behaviour_analytics.py` | Behaviour vs own 12-month history, shared timing, point-in-time backtest (`/api/patterns/behaviour*`) |
| `_followed_people.py` | Followed people and the trades behind their results (`/api/patterns/followed`, `/api/patterns/followed/trades`) |
| `_after_disclosure.py` | One politician against SPY, 7 to 90 days after each filing (`/api/members/{member}/after_disclosure`). Rules fixed by SearchForAlpha's study: never tune them here. Shares and funds only: `is_share_or_fund` in `_patterns_analytics.py`, shared with the timing score |
| `_timing_skill.py` | Timing score: buy low / sell high per politician (`/api/patterns/timing`) |

| `_executive_analytics.py` | Executive (OGE) page analytics |
| `_senate_analytics.py` | Senate page analytics (timeliness, filings list, coverage); overview figures reuse `home_summary` |

| `routers/` | One router per dashboard page (home, senate, raw, review, patterns, members, tickers, executive) |



### `src/notify/` modules



Telegram alerting for the nightly cron. Reuses the API layer's pure helpers
(`_prepare_transactions`, `detect_coordinated_trades`, `_format`) so an alert
and the dashboard can never describe the same trade differently.



| Module | Purpose |

|--------|---------|

| `settings.py` | Env contract: credentials + thresholds (`NotifySettings`, `load_settings`) |

| `telegram.py` | Delivery: retries, 4096-char splitting, HTML escaping. Failures are returned, never swallowed; no permanent self-disable |

| `state.py` | `notification_state` (high-water `last_transaction_id`) + `notification_cluster_log`, both created lazily — not in `db.py` |

| `query.py` | The one query the dashboard lacks: which rows are new (needs `transactions.id`) |

| `events.py` | Detection policy, pure: `option_trade`, `large_trade` (listed stocks/ETFs only — bonds, Treasuries, funds excluded), `cluster`, `late_filing` (days *past* the 45-day deadline). `is_urgent`: a run with only late filings is sent silently |

| `following.py` | Default mode (`CONGRESS_NOTIFY_FOLLOW_ONLY`): alerts only about followed people: names, monthly top 10 by result, clearly good timing |

| `format.py` | Telegram HTML rendering: rows grouped under one heading per member + filing, repeats of one trade folded into a total, per-kind caps, "+N more" |

| `links.py` | Dashboard deep links (`/members?member=`, `/tickers?ticker=`) from `CONGRESS_DASHBOARD_URL`; plain text when unset. Mirrors `frontend/src/utils/entityLinks.ts` |

| `money.py` | Compact chat amounts (`$100K–$250K`, `$500K+` for a floor-only bucket) — separate from `api/_format` on purpose |

| `digest.py` | Weekly stats + pipeline staleness (pure) |

| `service.py` | Orchestration. **Advances the high-water mark only after delivery succeeds**, so an outage delays alerts instead of dropping them |



## Data model (high level)



SQLite holds normalized tracker tables: `members`, `filings`, `transactions`, `issuers`, `transaction_tags`, `review_queue`, `asset_resolution_cache`, `polygon_daily_bar_cache` (Polygon daily closes for optional return/PnL-style export and dashboard), `executive_holdings` (OGE 278e annual-report snapshots). Asset resolution: `exact_match` / `fuzzy_match` / `manual_review` — parser and mapping are heuristic. Members carry a `chamber` discriminator (`'House'`, `'Senate'`, or `'Executive'`); OGE rows use `filing_type='OGE278T'` (periodic transactions, lands in `transactions`) or `'OGE278e'` (annual report, lands in `executive_holdings`).



## Testing



- Tests live in `tests/`; run `pytest` from repo root.

- API tests: `tests/test_api_*.py`.

- Frontend tests: `cd frontend && npm test`.

- `conftest.py` provides fixtures (in-memory DB, sample DataFrames).



## When editing code



- When a task found something out (a result, a wrong assumption, a trap in the data), add a dated entry to [docs/diary.md](docs/diary.md) before reporting it done, failures included. Read it before investigating something that may already be answered. This repository is public: no personal data there.

- Prefer **small, targeted changes**; avoid unrelated refactors.

- PTR parsing depends on PDF layout — regressions are easy; align with existing patterns in `src/`.

- Match existing style and naming; do not add heavy docstrings for obvious code.

- Do not commit unnecessary large binaries; raw data policy is the user's choice — README describes paths and downloads.

- API routers stay thin; logic lives in `repository.py`/`query.py` and `_*_analytics.py` modules.

- See `PATTERNS_ROADMAP.md` for planned pattern-detection features.

