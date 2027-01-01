# Congress Trading — Roadmap

Where the project stands, in one page. `[x]` is shipped and in the repo today; `[ ]` is open work.
Rebuilt on 2026-12-08 from the git history, [PATTERNS_ROADMAP.md](PATTERNS_ROADMAP.md),
[MIGRATION_ROADMAP.md](MIGRATION_ROADMAP.md) and [SIGNALS_AGENT_PLAN.md](SIGNALS_AGENT_PLAN.md),
which keep the detail. What changed when: [CHANGELOG.md](CHANGELOG.md).

## 1. Data pipeline <!-- due: 2026-09-30 -->

- [x] 1.1 House PTR and FD PDFs → SQLite → CSV, with automatic download from the House Clerk <!-- size: L; done: 2026-04-27 -->
- [x] 1.2 Ticker and issuer resolution (disclosure heuristics, SEC, Polygon, OpenFIGI) and re-resolution of existing rows <!-- size: L; done: 2026-04-27 -->
- [x] 1.3 Senate PTR download from eFD and ingest <!-- size: M; done: 2026-07-11 -->
- [x] 1.4 Executive branch: OGE 278-T trades and 278e holdings, with OCR for scanned PDFs <!-- size: L; done: 2026-07-30 -->
- [x] 1.5 Nightly ingest on the VPS with an alert on failure <!-- size: M; done: 2026-09-16 -->
- [x] 1.6 Senate trades from Financial Modeling Prep every 30 minutes, since efdsearch refuses the VPS <!-- size: M; done: 2026-11-26 -->
- [x] 1.7 Trades from scanned House filings, read on our own machines; doubtful rows wait on the Review page <!-- size: L; done: 2026-12-13 -->

## 2. Dashboard <!-- due: 2026-11-30 -->

- [x] 2.1 Streamlit dashboard replaced by FastAPI + React (Home, Raw, Review, Patterns, Members, Tickers) <!-- size: XL; done: 2026-06-08 -->
- [x] 2.2 Refresh from the dashboard, with progress, log and cancellation <!-- size: M; done: 2026-07-04 -->
- [x] 2.3 Executive page <!-- size: M; done: 2026-07-02 -->
- [x] 2.4 Member navigation with previous / next and URL-driven filters <!-- size: S; done: 2026-08-04 -->
- [x] 2.5 Top-bar refresh control and one time frame for every page (3m to 10 y rolling) <!-- size: M; done: 2026-11-28 -->
- [x] 2.6 Senate folded into Home and Members as a chamber switch; member directory; responsive top bar <!-- size: M; done: 2026-11-28 -->

## 3. Patterns

- [x] 3.1 Late filing: days to disclosure, 45-day STOCK Act deadline, late filers <!-- size: S; done: 2026-09-12 -->
- [x] 3.2 Sector concentration heat map <!-- size: M; done: 2026-08-04 -->
- [x] 3.3 Committee relevance of trades <!-- size: M; done: 2026-05-31 -->
- [x] 3.4 Behaviour vs each politician's own history: unusual size, direction and pace, shared timing, post-disclosure backtest, nightly CSV export <!-- size: L; done: 2026-12-03 -->
- [ ] 3.5 Late filings correlated with trade performance <!-- size: M -->
- [ ] 3.6 Copycat returns: hypothetical return of each member's trades vs the S&P 500 <!-- size: M -->
- [ ] 3.7 Pre-event timing: trades before earnings, FDA decisions, contract awards, markups <!-- size: XL -->
- [ ] 3.8 Network view of members who trade the same stocks together <!-- size: M -->
- [x] 3.9 Result after disclosure on each member's page, with a luck label <!-- size: S; done: 2026-12-30 -->
- [ ] 3.9 Cross-source corroboration: contract awards, lobbying, SEC Form 4 insiders <!-- size: XL -->
- [ ] 3.10 Behaviour: flag a first trade in a sector the person never traded <!-- size: S; blocked: needs better sector coverage -->
- [ ] 3.11 Behaviour: very unusual trades as a fifth Telegram event kind <!-- size: S; blocked: a few weeks of nightly files first -->
- [ ] 3.12 Behaviour: real portfolio context from annual-report asset schedules <!-- size: L -->
- [ ] 3.13 Behaviour: false-discovery-rate adjustment on shared-timing clusters <!-- size: S -->
- [x] 3.14 Timing score: who buys low and sells high, ranked on Patterns and shown on Tickers <!-- size: M; done: 2026-12-26 -->

## 4. Alerts and integrations <!-- due: 2026-12-06 -->

- [x] 4.1 One Telegram message per nightly run: options, large trades, member clusters, late filings, weekly digest <!-- size: L; done: 2026-09-12 -->
- [x] 4.2 Run the SearchForAlpha alpha digest after the nightly ingest <!-- size: S; done: 2026-11-25 -->
- [x] 4.3 Dashboard links in Telegram default to congress.noeinsolutions.com <!-- size: S; done: 2026-12-06 -->
- [x] 4.4 Finished trades in one file for the SearchForAlpha digest, so no rule is copied there <!-- size: S; done: 2026-12-14 -->
- [x] 4.5 Share prices refreshed every night <!-- size: S; done: 2026-12-14 -->
- [x] 4.6 Nightly alerts only about followed people: names, best results, good timing <!-- size: M; done: 2026-12-28 -->
- [x] 4.7 "People you follow" on Patterns, with every trade behind each result <!-- size: M; done: 2026-12-28 -->

## 5. Hosting and access <!-- due: 2026-11-30 -->

- [x] 5.1 VPS deploy with Caddy, systemd and a watchdog <!-- size: M; done: 2026-07-02 -->
- [x] 5.2 Public demo at congress.demos.noeinsolutions.com behind an email gate <!-- size: L; done: 2026-09-17 -->
- [x] 5.3 Suite fails if a credential reaches a commit <!-- size: S; done: 2026-09-16 -->
- [x] 5.4 Owner login shared with SearchForAlpha and 13F, and the Apps menu linking the three <!-- size: M; done: 2026-11-26 -->

## 6. AI Signals Report

Reduced on 2026-12-30: the December studies found no edge in copying Congress, so there is no long / short score. What is left is a
short AI-written summary inside the weekly Telegram digest, and one experiment on whether a model can learn from disclosures.
The first plan, for the parts still valid: [SIGNALS_AGENT_PLAN.md](SIGNALS_AGENT_PLAN.md).

- [x] 6.1 Facts for the summary (`src/signals/features.py`) with tests: who filed, sectors, what is unusual for that person, price move since; doubtful rows left out <!-- size: M -->
- [x] 6.2 The week's facts as one short list (`signals-brief` CLI), with no score and no direction <!-- size: S -->
- [x] 6.3 SPY always in the nightly price refresh; today it is there only because some members traded it <!-- size: S -->
- [x] 6.4 Experiment: can a model learn from disclosures? No, 0 of 4 tries on 1 Jan 2027: [docs/disclosure-model-plan.md](docs/disclosure-model-plan.md) <!-- size: L -->
- [x] 6.5 AI writer: settings, client, prompt, validator (`src/signals/writer.py`) <!-- size: M -->
- [x] 6.6 `signals-report` CLI and tests, with a fixed text when the AI does not answer <!-- size: M -->
- [ ] 6.7 Put the summary in the weekly digest, not in a new message. Built, switched off: needs `GEMINI_API_KEY` and `CONGRESS_NOTIFY_DIGEST_SUMMARY=ai` on the server <!-- size: S -->
- [ ] 6.8 Groups and changes of habit found by a model (who buys the same things, sectors warming up), as content for the summary; describes, does not predict <!-- size: M -->
