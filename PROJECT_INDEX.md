# Project Index

On-demand file map. Read this instead of globbing/grepping to locate code.
For CLI commands, data model, and conventions see **AGENTS.md**.

## `src/` — core data layer

| File | Responsibility |
|------|---------------|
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
| `member_parties.py` | Legislators map: name → party/state matcher, party backfill + API overlay |
| `member_states.py` | State + party for PTR-created members (FD metadata by `doc_id`, else legislators map) |
| `member_names.py` | Filer name for unreadable House PTR headers (FD metadata by `doc_id`); renames doc-number members; joins two spellings of one person |
| `after_disclosure_export.py` | Nightly count of who stands out after disclosure, against luck, for the Members card |
| `nightly_status.py` | Record of the last nightly run, behind the dashboard's "Auto-update" line |
| `post_ingest.py` | Exports + behaviour patterns + trades file for SearchForAlpha + Telegram alerts + digest after an ingest; final phase of the Refresh job |
| `patterns_export.py` | Nightly `data/behaviour_*.csv` (unusual trades, busy spells, shared timing) |
| `recent_trades_export.py` | Nightly `data/db/recent_trades.json`: finished rows of the last 60 days for SearchForAlpha's digest |
| `pytest_leftovers.py` | One-shot cleanup of old test-run rows in the real DB; called from `ingest-all` |
| `re_resolve_tickers.py` | Re-resolve ticker/issuer on existing SQLite transactions |
| `ingest_senate.py` | Senate PTR ingest pipeline (eFD HTML, plus FMP JSON files parsed the same way; an eFD copy of a filing wins) |
| `senate_fmp.py` | Senate trades from Financial Modeling Prep since efdsearch refuses the VPS (2026-10-26): `poll-senate-fmp` every 30 min merges the newest 25 rows into `data/raw/senate/fmp/<eFD uuid>.json`; a poll of 25 all-new rows sends a "may be missing" notice |
| `download_senate_efd.py` | Direct eFD download (blocked from the VPS and from Italy since 2026-10-26) |
| `ingest_oge.py` | OGE Executive (278-T + 278e) ingest pipeline |
| `parse_ptr.py` | PTR PDF parsing (layout-sensitive) |
| `parse_ptr_history.py` | House electronic PTRs of 2014-2020, whose PDFs print sales as a small "s". Only for the research archive built by `scripts/house_history_archive.py` (`docs/disclosure-model-plan.md`); the site never loads them |
| `disclosure_cases.py` | Turns that archive's trades into the cases of the disclosure model, counting every row it drops. Prices: `scripts/house_history_cases.py` (`docs/disclosure-model-plan.md`) |
| `parse_fd.py` | Financial Disclosure PDF parsing |
| `parse_oge.py` | OGE 278-T (periodic) + 278e (annual) PDF parsing |
| `oge_source.py` | Hard-coded OGE filing registry (dataclass + `TRUMP_OGE_FILINGS`) |
| `download_house_fd.py` | Bulk download from House Clerk |
| `download_oge.py` | Conservative OGE PDF downloader (1 req/sec) |
| `house_coverage.py` | House coverage tracking |
| `house_ptr_names.py` | Gives stored House trades the whole printed name and its ticker (`scripts/complete_house_names.py`) |
| `printed_ticker.py` | What the filing itself says about the ticker: renamed symbols, preferred shares, classes that have none |
| `broker_names.py` | Undoes broker spellings and scanning slips in a company name |
| `known_securities.py` | Hand-checked list: renamed companies, funds, listed preferred shares |
| `scan_unlisted.py` | Scanned assets that never have a ticker: bonds, notes, options, cash, private funds |
| `ticker_lookup.py` | Ticker/CUSIP resolution (disclosure heuristics + SEC/Polygon/OpenFIGI) |
| `sec_company_tickers.py` | Cached SEC `company_tickers.json` name→ticker local lookup |
| `issuer_enrichment.py` | Issuer metadata enrichment (stores a sector guessed from the name) |
| `ticker_sectors.py` | Sector by ticker from `data/ticker_sectors.json`, applied on read and stronger than the stored guess. Rebuild: `scripts/build_ticker_sectors.py` |
| `polygon_prices.py` | Polygon.io daily bar fetching + cache |
| `export_csv.py` | CSV export logic |

## `src/notify/` — Telegram alerting

Driven by the nightly cron. Reuses the API layer's pure helpers so alerts and
the dashboard describe a trade identically.

| File | Responsibility |
|------|----------------|
| `settings.py` | Env contract: credentials + thresholds (`NotifySettings`) |
| `telegram.py` | Delivery: retries, 4096-char split, HTML escape; failures returned, never swallowed |
| `state.py` | `notification_state` high-water mark + `notification_cluster_log` (lazily created) |
| `query.py` | "Which rows are new" — the one query the dashboard lacks (needs `transactions.id`) |
| `events.py` | Detection policy (pure): option / large (listed stocks+ETFs) / cluster / late-filing; `is_urgent` |
| `following.py` | Default mode: alerts only about followed people. Who is followed (names, monthly ranking from `_timing_skill`), their trades, the message |
| `format.py` | Telegram HTML rendering: grouped per member+filing, repeats folded, per-kind caps |
| `links.py` | Dashboard deep links from `CONGRESS_DASHBOARD_URL`, default `https://congress.noeinsolutions.com` when unset or malformed (mirrors `entityLinks.ts`) |
| `money.py` | Compact chat amounts (`$100K–$250K`, `$500K+`) |
| `digest.py` | Weekly stats + pipeline staleness (pure) |
| `service.py` | Orchestration; advances the mark only after delivery succeeds |

## `src/signals/` — the week's facts

For the weekly digest ([ROADMAP.md](ROADMAP.md) section 6). Facts only: no score, no direction, no forecast.

| File | Responsibility |
|------|----------------|
| `features.py` | Pure facts from prepared rows: doubtful rows left out with a reason, people and their broken habits, shares and price moves, sectors |
| `brief.py` | `signals-brief`: takes the digest's own week, builds the short list (`build_brief`), prints it as text or JSON |
| `summary.py` | `signals-report` and the digest's "In short" section: numbered facts, fixed text, links |
| `writer.py` | Gemini client, prompt and the check of every sentence against the facts it cites |

## `src/api/` — FastAPI service

| File | Responsibility |
|------|---------------|
| `__main__.py` | `python -m src.api` runner (uvicorn; `API_SERVER_PORT` default 9001) |
| `app.py` | `create_app()`, middleware (CORS, session), router registration, `/api/login` |
| `settings.py` | Session cookie + CORS settings (secret, name, https-only, max-age, origins) |
| `security.py` | `verify_credentials`, `login_session`, `logout_session`, `current_user`, `require_auth`, `service_caller` (bot token, `GET /api/tickers/*` only) |
| `owner_login.py` | Production owner login: `SITE_LOGIN_EMAIL` + `SITE_LOGIN_PASSWORD_HASH` (same hash as SearchForAlpha and 13F), replaces `APP_USERNAME`/`APP_PASSWORD` when set; refuses to start without a 32+ char `APP_SESSION_SECRET`; 5 failures lock an IP for 15 min |
| `jobs.py` | Background Refresh job state |
| `query.py` | `PeriodParams`, `period_params` dep, `Slice`, `get_slice` dep (request-scoped data slice) |
| `repository.py` | Data loading/caching + prep (load_transactions, load_review_queue, load_dataset, period/lookback filters) |
| `filtering.py` | Server-side sort/filter for Raw |
| `serialize.py` | DataFrame/value → JSON-safe records (`iso_date`, `clean`, `records`) |
| `_constants.py` | Column names, SQL queries, paths, sector map |
| `_format.py` | Percent/currency/range formatting, amount sums |
| `_sparklines.py` | Monthly series, KPI sparklines, MoM delta |
| `_home_analytics.py` | Home page analytics |
| `_patterns_analytics.py` | Pattern detection, breakdowns, committee relevance |
| `_behaviour_baseline.py` | Per-politician 12-month baseline, size/direction/pace flags, plain-English wording, `BehaviourThresholds` |
| `_behaviour_timing.py` | Shared-timing clusters vs the stock's usual overlap (never called coordination) |
| `_behaviour_backtest.py` | Post-disclosure price moves, flagged vs ordinary |
| `_behaviour_analytics.py` | Facade + memo shared by page, nightly export and backtest |
| `_followed_people.py` | "People you follow" on Patterns: the alert list with reasons, results after 90 days and a year, and the trades behind each |
| `_after_disclosure.py` | "After disclosure" on Members: purchases and sales against SPY from the first close after the filing, with a luck label |
| `_timing_skill.py` | Timing score per politician: price rank ±45 days around each trade, verdict against chance, move vs SPY |
| `_signed_amounts.py` | Column-wise signed notional / floor / ceiling (fast path of the per-row rules) |
| `_share_class.py` | `ticker_key`, `ticker_mask`: `BRK.B` and `BRK-B` are the same ticker |
| `_tickers_analytics.py` | Ticker leaderboard, profile, price overlay |
| `_executive_analytics.py` | Executive (OGE) summary, monthly timeline, by-owner breakdown |
| `_senate_analytics.py` | Senate slice, filing timeliness (45-day deadline), filings list, coverage |
| `routers/` | One router per dashboard area (home, senate, raw, review, patterns, members, tickers, executive, admin); `senate` serves Senate data for the chamber views on Home and Members (there is no Senate page any more) |

## `frontend/` — React dashboard

| Path | Responsibility |
|------|---------------|
| `package.json` | npm scripts (`dev`, `build`, `test`, `typecheck`, `lint`) |
| `vite.config.ts` | Vite dev server, `/api` proxy → `127.0.0.1:9001` (reads `API_SERVER_PORT`), Vitest |
| `src/main.tsx` | MantineProvider + QueryClientProvider + RouterProvider |
| `src/App.tsx` | React Router config (login + dashboard pages) |
| `src/copy.ts` | Page copy strings |
| `src/styles/` | Global CSS |
| `__tests__/` | Vitest unit tests |

### `frontend/src/api/`

| File | Responsibility |
|------|---------------|
| `client.ts` | `fetch` wrapper (`credentials: "include"`) |
| `types.ts` | Shared API response types |
| `params.ts` | URL query builders for period/lookback filters |
| `queryClient.ts` | TanStack Query client |
| `auth.ts` | Login / session / logout hooks |
| `health.ts` | Health probe |
| `home.ts` | Home page query hooks |
| `raw.ts` | Raw transactions table hooks |
| `review.ts` | Review queue hooks |
| `scans.ts` | Scanned rows waiting for confirmation: list, confirm, discard |
| `patterns.ts` | Patterns page hooks |
| `members.ts` | Members page hooks |
| `tickers.ts` | Tickers leaderboard / list hooks |
| `tickerDrilldown.ts` | Ticker profile / price / exposure hooks |
| `executive.ts` | Executive (OGE) page hooks |
| `senate.ts` | Senate page hook (`/api/senate/summary`) |
| `refresh.ts` | Data refresh status / trigger hooks |

### `frontend/src/utils/`

| File | Responsibility |
|------|---------------|
| `format.ts` | Date / currency / number formatters |
| `owner.ts` | Label for a trade's owner (Self / Spouse / Dependent / Joint / Not stated) |
| `transactions.ts` | Sorting + display helpers for transaction tables |
| `entityLinks.ts` | Member/ticker hrefs + chart-click → navigate helpers |
| `feedback.ts` | Feedback categories, compose/validate, relay + mailto delivery |

### `frontend/src/charts/` — pure ECharts option builders

| File | Paired component |
|------|------------------|
| `barChart.ts` | `BarChart` |
| `rankBars.ts` | `RankBars` |
| `monthlyActivity.ts` | `MonthlyActivityChart` |
| `netTrade.ts` | `NetTradeChart` |
| `miniSparkline.ts` | `MiniSparkline` |
| `priceOverlay.ts` | `PriceOverlayChart` |
| `tickerTimeline.ts` | `TickerTimeline` |
| `callPutArea.ts` | `CallPutAreaChart` |
| `callPutRatio.ts` | `CallPutRatioChart` |
| `sectorHeatmap.ts` | `SectorHeatmapChart` |
| `cumulativeExposurePerMember.ts` | `CumulativeExposurePerMember` |

### `frontend/src/components/`

| File | Responsibility |
|------|---------------|
| `EChartsChart.tsx` | Shared SVG ECharts shell (`option`, `height`, `testId`, `onEvents`) — use for all charts |
| `ChartCard.tsx` | Titled card wrapper (optional collapse / caption) |
| `CardTable.tsx` | Wrapper for every wide table: scrolls on desktop, one labelled card per row on a phone (`phoneSpans` = column widths in twelfths) |
| `PageState.tsx` | Loading / error / empty / ready gate for pages |
| `SectionIntro.tsx` | Page kicker + title + copy |
| `KpiTile.tsx` | KPI tile (optional detail, sparkline, delta) |
| `MiniSparkline.tsx` | Tiny sparkline via `EChartsChart` |
| `BarChart.tsx` | Horizontal bar chart |
| `RankBars.tsx` | Ranked bars with optional entity click links |
| `MonthlyActivityChart.tsx` | Buy/sell/other monthly stacked bars |
| `NetTradeChart.tsx` | Net trade bars (ticker links) |
| `PriceOverlayChart.tsx` | Price series + trade markers |
| `TickerTimeline.tsx` | Scatter timeline (member or ticker axis) |
| `CallPutAreaChart.tsx` | Call/put stacked area |
| `CallPutRatioChart.tsx` | Call/put ratio line |
| `SectorHeatmapChart.tsx` | Sector × month heatmap |
| `CumulativeExposurePerMember.tsx` | Per-member cumulative exposure + legend |
| `MembersLeaderboardTable.tsx` | Members leaderboard table |
| `MemberLink.tsx` / `TickerLink.tsx` | In-app entity links |
| `MemberNamesLinks.tsx` | Comma-separated member links |
| `DirectionBadge.tsx` | Buy/sell/other badge |
| `ScannedMark.tsx` | "Scanned" mark on trades read from a paper filing (shown by `DirectionBadge`) |
| `ScanHolds.tsx` | Review card: confirm or discard doubtful scanned rows |
| `BehaviourPatterns.tsx` | Patterns cards: unusual for the politician, same stock same time, backtest |
| `PriceMembersPanel.tsx` | Tickers: price and member lanes on one time axis, member isolation (`charts/priceMembers.ts`) |
| `AfterDisclosure.tsx` | Members card: would copying this person have paid, 7 to 90 days after disclosure |
| `FollowedPeople.tsx`, `FollowedWorking.tsx` | People the alerts follow; window with every trade and price behind a result (`utils/followedCheck.ts`: CSV, Yahoo links) |
| `TimingRanking.tsx`, `TimingScore.tsx` | Timing ranking on Patterns; score badge on Tickers |
| `PillStrip.tsx` | Horizontal filter/selection pills |
| `AmountRangeFilter.tsx` | Amount low/high filter control |
| `FilterContext.tsx` | Shared period/lookback slice for pages |
| `PhoneNav.tsx` | Phone page switcher: bar fixed at the bottom, with a More menu (`MenuExtras.tsx`, shared with the ☰ menu) |
| `SidebarLayout.tsx` | Authenticated shell (TopBar, no sidebar; holds `FilterProvider`) |
| `RefreshControl.tsx` | Top-bar admin refresh: button + status, details popover |
| `PeriodFilter.tsx` | Top-bar time frame (3m / 6m / YTD / 1–10 y rolling / all) → `?lookback=`, shared by every page via `FilterContext` |
| `TopBar.tsx` | Nav, time frame, refresh, Apps menu, user menu (collapses on small screens) |
| `SiblingApps.tsx` | Apps menu: SearchForAlpha and 13F Screener on the current ticker, owner only, never a demo ([docs/cross-app-links.md](docs/cross-app-links.md)) |
| `MemberDirectory.tsx` | Searchable member picker on Members, with a chamber switch |
| `CongressFilings.tsx` | Per-chamber filing activity and timeliness table |
| `DemoBanner.tsx` / `DemoWall.tsx` | Public demo banner and email gate |
| `UserMenu.tsx` | Account / logout |
| `DonateButton.tsx` | Ko-fi "Support" link |
| `FeedbackButton.tsx` | Feedback modal trigger (top bar) |
| `RequireAuth.tsx` | Session gate |
| `ErrorBoundary.tsx` | React error boundary |
| `RefreshProgressPanel.tsx` / `RefreshLogPanel.tsx` | Refresh UI |
| `TelegramRefreshSummary.tsx` | After a refresh: what went to Telegram, and "Send digest again" when the digest was held back |
| `PageStub.tsx` | Placeholder page |

### `frontend/src/routes/`

| File | Responsibility |
|------|---------------|
| `Login.tsx` | Auth form |
| `Home.tsx` | Overview KPIs, activity, leaderboards |
| `Raw.tsx` | Filterable raw transactions table |
| `Review.tsx` | Review queue |
| `Members.tsx` | Member drilldown |
| `Tickers.tsx` | Ticker leaderboard + drilldown |
| `Patterns.tsx` | Pattern detection views |
| `Executive.tsx` | OGE Executive (278-T / 278e) |
| `SenateRedirect.tsx` | Old `/senate` links → Home with the Senate chamber selected, keeping URL parameters |
| `Access.tsx` / `AccessVerify.tsx` / `AccessEnded.tsx` / `DemoEntry.tsx` | Public demo access flow |
| `NotFound.tsx` | 404 |

## Tests (`tests/`)

`pytest` from repo root. `conftest.py` = fixtures (in-memory DB, sample DataFrames).
Coverage: `test_api_*.py`, `test_re_resolve_tickers.py`, `test_notify_*.py`.

## Other

`deploy/` — VPS systemd services (congress-api, congress-web), Caddy config, deploy script, logrotate, env-merge helper.
`scripts/` — `nightly_ingest.sh` (House index refresh + ingest + exports + notify, with an ERR trap that alerts on failure, then `export-recent-trades`, `run_alpha_flow.sh`, the Yahoo price refresh and `export-after-disclosure`), `run_alpha_flow.sh` (asks SearchForAlpha's lab container for the alpha digest through one sudo rule; never fails the night), `smoke_apis.py`, `count_empty_tickers.py`.
`docs/` — [DEMO.md](docs/DEMO.md) (public demo), [cross-app-links.md](docs/cross-app-links.md) (links between the three apps, same file in each repo).
[ROADMAP.md](ROADMAP.md) — shipped vs open work · [CHANGELOG.md](CHANGELOG.md) — what changed when.
`bootstrap.ps1` / `deploy_local.ps1` — Windows entrypoints.
