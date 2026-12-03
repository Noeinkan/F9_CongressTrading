# Patterns Page — Feature Roadmap

Potential additions to the Patterns dashboard page, prioritised by effort vs. impact.

---

## 1. Late Filing / Disclosure Delay Analysis

**Effort:** Low | **Impact:** High

- Calculate days between trade date and disclosure date for each transaction.
- Flag late filers (>45 days, per STOCK Act requirement).
- Rank members by average delay; highlight repeat offenders.
- Correlate late filings with trade performance — did the stock move significantly before the filing went public?
- Late disclosures on winning trades are particularly suspicious.

**Data needed:** `transaction_date` and `disclosure_date` (likely already in the DB).

---

## 2. Post-Trade Return Performance ("Copycat Returns")

**Effort:** Medium | **Impact:** High

- Simulated portfolio performance if you had mimicked each member's disclosed trades.
- Leaderboard of members by hypothetical return (30/60/90/365-day post-trade).
- Highlight the "best performing" members whose buys consistently outperform the market.
- Compare against S&P 500 benchmark for the same period.

**Data needed:** Polygon daily bar cache (already available).

---

## 3. Behaviour vs. Each Politician's Own History

**Effort:** Medium | **Impact:** High | **Status:** Shipped (Dec 2026) — first version

Compares every disclosed trade with the same politician's trading over the
12 months before it, and flags trades by several politicians that land close
together. Shown on the Patterns page in three cards: *Unusual for the
politician*, *Same stock, same time*, and *Backtest: what happened after
disclosure*.

### What it checks

| Check | Rule (default) | Plain-English output |
| --- | --- | --- |
| Size | Trade ≥ 4× the person's typical trade (median of the middle of each disclosed range), and ≥ $15,001 | "about 22 times their typical trade of around $8K" |
| Direction | Someone with ≥ 85% buys (over ≥ 10 trades) sells, or the reverse | "They usually buy: 46 of their last 50 trades were purchases. This one is a sale." |
| Pace | ≥ 5 trades in 30 days and ≥ 3× their usual 30-day pace | "18 trades in 30 days, against about 4.3 in a normal 30 days" |
| Shared timing | ≥ 3 politicians, same stock, same direction, within 14 days, and ≥ 5× as many as the stock's own previous 12 months would predict | "roughly 6 times the usual level" |

Each unusual trade gets a 0–100 score (size up to 70, direction 25, +15 if it
also fell in a busy spell) and a label: *Very unusual* (70+), *Unusual* (40+),
*Worth a look*. Fewer than 6 earlier trades in the year means "not enough
history" — such trades are never flagged.

### Statistical anomaly ≠ coordination

The shared-timing card never says "coordinated". Each cluster carries one of
three labels, and every explanation ends with the same caveat:

- **Unusual timing** — more overlap than the stock normally gets. A statistical
  fact about public filings, nothing more.
- **Common overlap** — popular stocks (index names, big tech) are traded by
  many politicians at once all the time; this label says so.
- **Not enough history** — our records do not reach a full year before it.

Public disclosures cannot show whether politicians talked to each other.
Real evidence of coordination would need sources outside this dataset
(communications, shared advisers, committee briefings — see section 8).
The existing *Coordinated buying / selling* table (counts every member in a
30–365 day window) is kept unchanged for continuity.

### Portfolio context — what is and is not available

- **Available and used:** the person's own disclosed trading — first trade in a
  stock on record, a sale with no purchase on file, and the trade's share of
  the money they traded over the year.
- **Not available:** holdings for members of Congress. Annual reports are
  indexed (`fd_filings`) but their asset schedules are not parsed, and
  `executive_holdings` covers only the President (and is empty locally). So the
  page never states a share of anyone's wealth; it says so on the card.

### No look-ahead

- A trade's baseline uses only trades **already public on its disclosure date**
  (`known_date` = filing date). Trades made earlier but disclosed later do not
  count; trades in the same filing do not judge each other.
- A cluster is dated on the day its last needed member was disclosed
  (`detected_on`), and the "usual level" uses only filings public by then.
- The backtest measures the price move from the **first trading session after
  disclosure** — what a reader could have acted on — signed by direction, from
  the local price cache. Moves above +400% or below −80% are treated as bad
  price data, left out and counted.
- *View as it was on* (`as_of`) shows the page exactly as it would have looked
  on a past day.

First run on the local data (disclosures to 2 Jul 2026, 2-year backtest,
30-day horizon): 963 flagged trades, 244 clusters (149 unusual timing, 63
common overlap, 32 without history). Median move after disclosure: ordinary
trades −0.1%, flagged trades −1.7%, trades against the usual direction −2.8%,
both cluster groups −0.2% to −0.3%. No edge for a copycat reader — useful as a
sanity check, not a signal. The 149-of-244 share also says the shared-timing
rule is still generous (see *Multiple comparisons* below).

### Thresholds

All rules read `CONGRESS_PATTERNS_<FIELD>` environment variables (e.g.
`CONGRESS_PATTERNS_SIZE_MULTIPLE=5`; field list in `BehaviourThresholds`,
`src/api/_behaviour_baseline.py`). The page offers *Strict / Standard / Broad*
presets; the API also takes `size_multiple`, `min_baseline_trades`,
`cluster_window_days`, `cluster_min_members`, `cluster_surprise`.

### Where it lives

- Analytics: `src/api/_behaviour_baseline.py` (baseline, flags, wording),
  `_behaviour_timing.py` (shared timing), `_behaviour_backtest.py`,
  `_behaviour_analytics.py` (facade + memo shared by page, export, backtest).
- API: `GET /api/patterns/behaviour`, `GET /api/patterns/behaviour_backtest`.
- Nightly: `export-behaviour-patterns` in `scripts/nightly_ingest.sh` and the
  `patterns` step of `src/post_ingest.py` (sidebar Refresh) write
  `data/behaviour_unusual_trades.csv`, `behaviour_busy_spells.csv`,
  `behaviour_shared_timing.csv` — the full point-in-time history, so the files
  double as a backtest log. Best-effort: a failure never blocks alerts.
- Tests: `tests/test_behaviour_patterns.py`, `tests/test_api_patterns_behaviour.py`.

### Next steps

- **Typical sectors** (in the original plan): flag a first trade in a sector
  the person has never traded. Needs better sector coverage first.
- **Telegram:** add *Very unusual* trades as a fifth event kind in
  `src/notify/events.py` once a few weeks of nightly files show the volume.
- **Holdings:** parse annual-report asset schedules to give real portfolio
  context.
- **Multiple comparisons:** with hundreds of stocks, some "unusual timing"
  clusters are chance; consider a false-discovery-rate adjustment.

---

## 4. Sector Concentration Heat Map

**Effort:** Low–Medium | **Impact:** Medium

- Aggregate trades by GICS sector over time — show where congressional money is flowing.
- Sector rotation chart: when Congress collectively pivots from one sector to another.
- Visualise as a heat map or stacked area chart.
- Surfaces "the whole chamber is suddenly buying defence stocks" patterns that per-ticker views miss.

**Data needed:** Ticker-to-sector mapping (could use Polygon or a static lookup).

---

## 5. Committee Relevance Scoring

**Effort:** Medium–High | **Impact:** High

- Map each member to their committee assignments (Armed Services, Energy & Commerce, Finance, etc.).
- Tag tickers by sector/industry.
- Flag trades where the member sits on a committee with jurisdiction over the company's sector.
- Show a "committee overlap" score or badge on trades.
- Academic research calls these "enterprising trades" — the strongest statistical signal for abnormal returns.

**Data needed:** Committee membership data (static or from an API like ProPublica Congress API); ticker-to-sector mapping.

---

## 6. Pre-Event Timing Patterns

**Effort:** High | **Impact:** Very High

- Cluster trades relative to known catalysts: earnings dates, FDA decisions, major contract awards, legislative markups.
- "Trades before news" detector: trades that precede a large price move (>5-10% within 30 days).
- Chart of post-trade return distribution — are certain members' trades systematically followed by positive price movement?
- Approximate with Polygon price cache: compare 30/60/90-day returns after each trade to the S&P 500 benchmark.

**Data needed:** External event calendar (earnings, FDA, legislative markups); Polygon prices.

---

## 7. Network / Cluster Visualisation

**Effort:** Medium | **Impact:** Medium

- Network graph showing which members trade together frequently (nodes = members, edges = shared tickers within time windows).
- Highlight trading cliques — small groups that consistently trade the same stocks.
- Filter by party, committee, state to see if clustering is political, informational, or coincidental.
- Goes beyond the existing "coordinated trades" table with a visual representation.

**Data needed:** Existing transaction data; a graph library (e.g. `networkx` + Streamlit component or Altair force layout).

---

## 8. Cross-Source Corroboration

**Effort:** Very High | **Impact:** Very High

- Enrich congressional trades with government contract awards (USASpending.gov).
- Lobbying disclosures — company lobbies a member's committee, then the member trades it.
- SEC Form 4 insider filings — corporate insiders buying/selling at the same time as Congress members.
- Simpler first version: "tickers where both Congress members AND corporate insiders are buying simultaneously."

**Data needed:** New external data sources (USASpending API, SEC EDGAR, lobbying disclosures).

---

## References

- [Signal Congress](https://www.signalcongress.com/) — anomaly scoring, ARIA briefs, 8 corroboration sources
- [TraderCongress](https://tradercongress.com/) — 6 integrated data sources in one dashboard
- [CongressFlow](https://congressflow.com/analysis/late-filers) — late filer analysis and delay tracking
- [Kapitol.ai](https://kapitol.ai/stock-act) — STOCK Act explainer and enforcement gaps
- [Kadoa Congress Trading Monitor](https://github.com/kadoa-org/congress-trading-monitor) — open-source dashboard with return overlays
- Springer (2025) — "Inside the Beltway: Senator Trading and Legislative Gains" (enterprising trades methodology)
- StockActTrades.com (2026) — forensic analysis of Q1 2026 legislative arbitrage patterns
