# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The project has no
version numbers: each section is dated by its last change. Entries before
2026-11 were rebuilt from the git history on 2026-12-08 and are summarised.

## 2026-12-30

### Added
- **Members: "After disclosure".** What a politician bought and sold against the S&P 500, 7, 30, 60 and 90 days after each filing,
  when anyone could act, with trading costs on purchases. Each figure says whether it could be luck. It always uses all their filings.
  The card also says how many politicians stand out and how many would by luck alone, counted again every night
  (`export-after-disclosure`).

### Changed
- **One person, one name.** Nine politicians appeared under two or more spellings ("Hon. Marjorie Taylor Greene", "Mrs. ...") and were
  judged twice. `ingest-house` now joins them, and new filings go to the name already known. No trade is lost. Links to an old
  spelling stop working. Someone who moved from the House to the Senate still has one page per chamber.

### Fixed
- **"After disclosure" counted some bonds as shares,** because they are stored under the company's ticker, and "bought" the filings of
  early 2023 weeks late, because our S&P 500 prices start on 27 February 2023. Both are now left out.
- **Wrong tickers on House trades.** Every other trade kept only the first line of its name, so the ticker printed below it was lost
  and guessed: Merck & Co. was the German Merck. The whole name is now read, across page breaks too, and the printed ticker is used.
  Treasury bills, coins and private funds no longer get one. Renamed symbols go to the current one (`src/printed_ticker.py`).
  `scripts/complete_house_names.py` corrects the trades already stored; without `--write` it only counts.
- **Scanned trades without a ticker, and preferred shares.** Broker spellings are now recognised, and bonds, bank notes, options, cash and
  private funds no longer wait on the Review page. Preferred shares have their own symbol (EFC-PD), not the company's ordinary share.
  `scripts/settle_open_tickers.py` corrects the trades already stored; without `--write` it only counts.
- **The same bonds are out of the timing score** on Patterns. Its ranking changes, and so does who the Telegram alerts follow by result.

## 2026-12-29

### Fixed
- **House filings counted twice.** A database moved to another machine did not recognise its own PDFs, because their path had
  changed, and read them all again. A filing is now its document number (`src/house_ptr_copies.py`): a moved PDF is recognised
  and not read again, and `ingest-house` deletes a second copy of the same document. On the live site 21,150 of 70,212 trades
  were second copies; they were removed after a backup. On 30 Dec, 414 lines repeated inside 13 filings were removed too, each
  one checked against its PDF, and 20 more in 2 filings.
- **Equal trades in a House filing were saved as one.** The same share bought twice on one day, for two trusts, is two trades: the
  reader kept one. Every printed line is now kept and numbered, as in the Senate import. Filings already stored are not read again
  by themselves: on the live site the 232 lost trades were added on 30 Dec.
- The nightly repair of House dates changed the identity of a filing's rows, so a later read stored them all a second time.
- **House amounts cut at a line break of the PDF.** "$15,001 - $50,000" was stored as "$15,001", so sums were too low. The upper
  figure now comes from the official bands, for new filings and for those already stored (1,963 on the live site).

## 2026-12-28

### Added
- **Patterns: "People you follow".** Who the Telegram alerts cover and why, with their result against the
  S&P 500 after 90 days and after a year. Clicking a result shows every trade behind it, the prices used,
  the sum step by step, links to Yahoo and to the filing, and a CSV download.

### Changed
- Dwight Evans is no longer in the built-in list of followed names.
- **Telegram: nightly alerts only about people worth following.** A list of names, the ten best results
  against the S&P 500 and the people with clearly good timing; each entry says why. Everyone else is
  in the weekly digest, which now names who is followed. Bonds and funds are left out, and trades
  older than 90 days are counted, not listed. `CONGRESS_NOTIFY_FOLLOW_ONLY=0` brings the old alerts back.

### Fixed
- House options, marked only by the code `[OP]`, were read as shares: 81 trades in the local copy.
  They now count as options in alerts and on Patterns, and no longer enter the timing score.
- `notify-events --dry-run` marked rows as seen when there was nothing to send.
- **Patterns: coordinated, spike and bipartisan tables were empty on "All time".** One trade with a typing error in its
  date (February 2028) decided where "the last 90 days" ended. A date later than today or than its own filing no
  longer counts for that, here, in cluster alerts and in Home's "coverage to".
- **Patterns: most trades had sector "Unknown"**, Apple and Microsoft included, because the sector was guessed from words
  in the company's name. It now comes from the ticker (`data/ticker_sectors.json`, rebuilt by
  `scripts/build_ticker_sectors.py`): 71.5% unknown before, 10.4% after, on the live data. Committee
  relevance uses the same sectors, so its figures change too, and its coverage no longer counts "Unknown".
- Sector heatmap: trades without a sector are stated in the caption, not drawn; largest sector on top; colour legend
  clear of the dates. Heatmap and call/put charts no longer skip months without trades.
- Call ÷ put ratio: a month without puts is a gap. It used to show the number of calls as if it were a ratio.

## 2026-12-26

### Changed
- **Tickers: price and members in one chart** ("Price & member trades"). One line per member sits under
  the price on the same dates, with one slider and one pointer for both. Click a name or marker, or use
  the menu, to see that person alone. A click there no longer opens the profile: use "Open profile".
- **Price & trade overlay** (Tickers and Home) opens on the selected period, with a slider for the
  rest, and fits its price axis to the prices in view. Buys point up and sales down, sized by amount;
  same-day trades share one counted marker; a circle marks the day a trade was made public. Hovering
  any day shows the close and each trade's member, owner, amount, dates and return.

### Fixed
- An old yearly House zip left in `data/raw/` overwrote the catalogue Refresh had just downloaded, so new
  House filings were never found while the refresh reported success.
- On Windows, with the output sent to a file, one unreadable PDF stopped the whole House load.
- House filings of several hundred pages were cut off after 20 seconds and never loaded. The limit is now
  180 seconds.
- The chart placed a trade made on a closed-market day at the previous close; it now uses the next
  session, like the Trade history table. Trades older than the stored prices are no longer drawn at
  the first price: a note counts them.

### Added
- **"Who picks good moments"** on Patterns: a 0-100 score for buying low and selling high (50 = random
  days), ranked, with the move against the S&P 500 beside it. The score also shows on Tickers, in
  "Who traded this ticker" and next to an isolated member. `GET /api/patterns/timing`.
- **"Owner" column** in Raw Data and in the Trade history table on Tickers: Self, Spouse, Dependent
  or Joint, as written in the filing. "Not stated" means the filing left the owner box empty.

## 2026-12-25

### Changed
- **Easier to get around on a phone** (below 576 px; wider screens are unchanged). A bar fixed at the
  bottom opens Home, Tickers, Members and Patterns; "More" holds the other pages, the sibling apps,
  Feedback, Support and Log out. It opens pages at the top (`PhoneNav.tsx`).
- Page tops are shorter: a one-line title, compact headline numbers, and on Tickers one field that
  both picks from the list and accepts any typed symbol.
- Buttons, fields, sort buttons and the links in table cards are about 40-44 px to the touch, and
  field text is 16 px so iPhones do not zoom in.

## 2026-12-23

### Changed
- **Tables no longer scroll sideways on a phone.** Below 576 px each row becomes a card with every
  value labelled; the first 10 rows show, with a "Show all" button under them, and sortable columns
  become "Sort by" buttons above. Desktop tables are unchanged. The shared wrapper is
  `CardTable.tsx`.

## 2026-12-20

### Added
- **Read-only access for the Noein Agents bot** (NOI-115, finance data contract v1). With
  `APP_SERVICE_TOKEN` set, `GET /api/tickers/*` also accepts `Authorization: Bearer <token>`.
  The token opens nothing else: other pages, the admin routes and every write still need a
  signed-in session. Unset, nothing changes.
- **`GET /api/tickers/{ticker}` says what it found.** A new `status` is `ok`, `no_data` (no
  trades for this ticker in the period) or `not_loaded` (no dataset), so the two empty cases no
  longer look alike. `data_updated_at` is when the last nightly update finished, or `null`.

### Fixed
- **`BRK.B` and `BRK-B` find the same trades.** Tickers read from the filing text keep the dot,
  and tickers found through the SEC company list keep the dash, so a ticker page could miss
  part of a share class's trades. Every per-ticker lookup now treats the two as one.

## 2026-12-14

### Added
- **One file of finished trades for SearchForAlpha.** `export-recent-trades` writes the trades
  filed in the last 60 days to `data/db/recent_trades.json`, with the same corrections as the
  dashboard. SearchForAlpha's digest used to read the database with its own copy of the rules,
  so a bank's structured note could still show there as the bank's shares. The nightly job and
  the Refresh button both write it.

### Fixed
- **Share prices are refreshed every night.** Nothing scheduled it, so on the server they had
  stopped at 3 August 2026 and newer trades had no return. `warm-yahoo-price-cache` now runs at
  the end of the night and fails, with a note on the "Auto-update" line, when fewer than half
  of the tickers have a price from the last 7 days.

## 2026-12-13

### Added
- **Trades from scanned House filings.** Paper filings are images, so they showed no trades
  (most of Khanna's and McCaul's). `ingest-house-scans` now reads them on our own machines,
  with no outside service, and runs inside `ingest-all` for at most 20 minutes a night
  (`HOUSE_SCAN_MAX_MINUTES`). These trades carry a "Scanned" mark in every table.
- **"Scanned trades to confirm"** on the Review page: rows with an unclear name, date, type or
  amount wait there, with a link to the PDF page, and count nowhere until confirmed.

## 2026-12-12

### Added
- **"Auto-update" line** under the Refresh button (in the menu on phones): when the nightly job
  last updated the data, red with the reason when a night was missed, failed or left something
  out. The job records it in `data/cache/nightly_status.json` (`src/nightly_status.py`,
  `GET /api/admin/nightly-status`).
- The nightly job also runs `download-oge`, as the Refresh button does.

### Fixed
- **A House Clerk outage is no longer silent.** A failed index download deleted the copy on
  disk and the night still logged "done (rc=0)". The old copy is now kept, the rest of the
  night runs, a Telegram alert goes out and the dashboard says House trades may be missing.
- **Structured notes no longer count as the issuing bank's shares.** Notes, MTNs and
  index-linked products (e.g. Goldman Sachs notes on the S&P 500 or MSCI EAFE) lose the
  bank's ticker, so they leave ticker pages, buy/sell flow, alerts and P&L. Applied when
  rows are read (`repository._prepare_transactions`) and when they are resolved
  (`ticker_lookup.resolve_asset`); the disclosure text is kept as filed. House rows coded
  `[CS]` (corporate bonds) or `[GS]` (government securities) show no P&L either.
- A trade newer than the last cached price shows no return instead of a made-up 0%.
- On a sale, Return and P&L now share a sign: a fall after the sale is a loss avoided
  (positive). The ticker-level return is weighted by the money invested, not by the size
  of each trade's P&L.
- Identical rows in one Senate filing (two same-day purchases of the same amount) are
  kept as two trades; the House PDF dedupe now tells owners apart.

## 2026-12-06

### Added
- **Behaviour vs each politician's own history** on Patterns: trades unusual in size,
  direction or pace against the person's 12-month baseline, stocks traded by several
  members at the same time compared with that stock's usual overlap (never called
  coordination), and the post-disclosure price move of flagged vs ordinary trades.
  `src/api/_behaviour_*.py`; nightly `data/behaviour_*.csv` export (`src/patterns_export.py`).

### Changed
- Telegram messages always carry dashboard links: `CONGRESS_DASHBOARD_URL` defaults to
  `https://congress.noeinsolutions.com`, and a malformed value falls back to it.

## 2026-11-28

### Added
- **Senate trades from Financial Modeling Prep** (`src/senate_fmp.py`). Since 2026-10-26
  efdsearch.senate.gov refuses the VPS and Italian connections, so the nightly Senate
  download had failed every night. `poll-senate-fmp` runs every 30 minutes and merges the
  newest 25 rows into `data/raw/senate/fmp/`; a poll of 25 all-new rows sends one "Senate
  trades may be missing" notice. An eFD copy of the same filing still wins.
- **SearchForAlpha digest after the nightly ingest** (`scripts/run_alpha_flow.sh`), through
  one sudo rule because the nightly user is not in the docker group. Never fails the night.
- **Owner login** (`src/api/owner_login.py`): `SITE_LOGIN_EMAIL` + `SITE_LOGIN_PASSWORD_HASH`,
  the same hash as SearchForAlpha and 13F, replacing `APP_USERNAME`/`APP_PASSWORD` when set.
  Refuses to start without a 32+ character `APP_SESSION_SECRET`; five wrong tries lock an
  IP for 15 minutes.
- **Apps menu** linking SearchForAlpha and 13F on the current ticker, owner only
  ([docs/cross-app-links.md](docs/cross-app-links.md)).
- Top-bar refresh control (`RefreshControl.tsx`), member directory, per-chamber filing
  activity and timeliness.
- Commercial audit and the AI Signals Report plan ([SIGNALS_AGENT_PLAN.md](SIGNALS_AGENT_PLAN.md)).

### Changed
- **One time frame for every page**: rolling lookbacks from 3 months to 10 years, YTD or all,
  set in the top bar (`?lookback=`).
- **The Senate page is gone**: Home and Members take a chamber switch; old `/senate` links
  redirect to `/?chamber=senate` with their parameters.
- Responsive top bar; Home KPI tiles reworked.

## 2026-10-20

### Changed
- Deploy scripts refactored; chart number formatting; feedback messages no longer show
  email addresses; Senate PTR counting.

## 2026-09-17

### Added
- **Public demo** at congress.demos.noeinsolutions.com behind an email gate
  ([docs/DEMO.md](docs/DEMO.md)).
- **Telegram alerts**, one message per nightly run: options, large trades, member clusters,
  filings past the 45-day deadline, and a weekly digest with pipeline staleness. The
  high-water mark advances only after delivery; filings older than 30 days never alert.
- Nightly Senate download on the VPS; member state, party and name fixes; Senate analytics.

### Fixed
- The nightly job re-fetches the House Clerk index.

### Security
- The suite fails if a credential, a tracked `.env` or a `.pyc` reaches a commit.

## 2026-08-04

### Added
- Member navigation with previous / next; URL-driven filters; sector monthly data and volume
  spikes on Patterns; ticker timeline chart.

### Fixed
- Executive filings deduped by `doc_id`; Executive trades shown when the lookback year is
  ahead of the data; undated OCR rows handled; amount parsing and dedup.

## 2026-07-30

### Added
- **Executive branch**: OGE 278-T trades and 278e holdings, with OCR for scanned PDFs, and an
  Executive page.
- Senate eFD download and ingest; incremental House FD refresh.
- Refresh with cancellation; collapsible chart cards; amount range filter on Tickers; Ko-fi
  button.

### Changed
- Systemd `Restart=always` plus a watchdog timer against silent outages.

## 2026-06-26

### Changed
- **Dashboard moved from Streamlit to FastAPI + React** (Vite, Mantine, TanStack, ECharts);
  `DASHBOARD_*` env vars renamed `APP_*`; API port 8000 → 9001. Detail:
  [MIGRATION_ROADMAP.md](MIGRATION_ROADMAP.md).

### Added
- VPS deploy (Caddy + systemd), nightly ingest and CSV export, logrotate; Yahoo price cache.

## 2026-05-31

### Added
- Committee relevance of trades; dashboard filters and member display; transaction date handling.

## 2026-04-27

### Added
- House PTR automatic download, House coverage check, ticker re-resolution, `.env` support,
  CSV export improvements.

## 2026-03-24

### Added
- First release: House and Senate PTR ingest into SQLite, CSV export of every transaction
  since 2020, Streamlit dashboard, issuer enrichment.
