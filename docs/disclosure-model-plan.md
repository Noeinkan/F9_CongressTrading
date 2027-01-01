# Can a model learn something from disclosures?

One experiment, approved on 30 Dec 2026 before any return was looked at. It replaces the score and the backtest gate of
[SIGNALS_AGENT_PLAN.md](../SIGNALS_AGENT_PLAN.md) (its phases 1 and 2). Roadmap: section 6.

**Expected answer: more likely no than yes.** Copying Congress has not paid in any test so far ([diary](diary.md)), and two
learned models on prices alone lost in all 8 tries (F2, menu 7). What has not been tried is a model that reads the disclosures.

## Result, 1 Jan 2027: no

None of the four tries passes. 24,499 cases have a result; 18,143 of them were judged, over 67 months of filing.

| Try | In 60 days | t | 2018-2020 | 2024-2026 | Same model, prices only | t of the lead |
|---|---|---|---|---|---|---|
| Straight line, purchases | +0.13% | 0.23 | +0.70% | -0.46% | -0.17% | 0.81 |
| Trees, purchases | +0.39% | 0.84 | +0.79% | -0.03% | +0.46% | -0.15 |
| Straight line, sales | -0.05% | -0.11 | -0.96% | +0.89% | -0.45% | 0.78 |
| Trees, sales | -0.67% | -0.97 | -1.69% | +0.39% | -0.01% | -1.07 |

Purchases are after 0.40%. For sales the sign is turned round: above zero, avoiding the share was right.

- **What the test can see.** With a gain hidden in made-up results it found 3% in 60 days 86% of the time, 2% only 28% and 1% 3%.
  With nothing hidden it was fooled 0 times in 500. So a large effect is ruled out and a small one is not.
- **Checked.** A second agent wrote its own code for the forecasts, the months and the t: all figures are identical. No single month,
  person or share decides the answer.
- **Sold shares, all of them and with no model, then did 0.76% better than their lookalikes (t 1.99).** Not a finding: it was not a
  judged try, most of it is 2020, and with extreme shares cut at 50% it falls to t 1.27.
- **Left out by mistake:** 7 W. P. Carey cases, compared with another company that once had its symbol. Found before the score.
- The locked years stay closed. Charts and tables: SearchForAlpha, `/lab/study/learning-from-congress`.

## Rules approved

1. **One row** is one share disclosed by one person on one filing day, purchases and sales apart.
2. **Inputs are only what was public that day**: amount, days of delay, first purchase or not, the person's own history up to then,
   other members on the same share, how far the price has already moved. No committees: `data/committees.json` covers 50 members as
   of May 2026, so it would carry today's knowledge into the past.
3. **What it predicts**: which shares do better than others of similar risk in the 60 days after disclosure, from the first close
   after the filing date.
4. **Only the past teaches.** It is judged on later periods, after costs, and must reach t 3.00.
5. **Jan 2021 to 11 Dec 2023 stays closed**, the same locked years as F2, for one final confirmation. They are neither taught nor scored.
6. **The control** is the same model without the Congress inputs. If the two do equally well, it has found price habits, not politicians.
7. **Fake data first**: once with nothing hidden and once with a known gain, to learn what the test can see.
8. Runs on the server. A second agent recomputes the result. A row goes in F2's research log, failures included.

Also approved on 30 Dec 2026, before any return:

9. **House only.** Senate data starts in 2023, so mixing them would change who is in the data halfway.
10. **Periods scored: 2018-2020 and 2024-2026**, as in F2's menu 7. Earlier years only teach.
11. **Shares with no price** are looked up in the dataset of past S&P 500 members (`sp500-data`, F2's `docs/engine/data-vendors.md`).
    Those still without one are counted and stated with the result, never dropped in silence.

## Inputs, models and tries, approved on 30 Dec 2026

Approved before anything was scored. Nothing below changes from here on. The formulas are on the study's page, SearchForAlpha
`/lab/study/learning-from-congress`.

- **Result to predict**: the share's 60-day return minus the average of the 20 S&P 500 members of that day closest in beta and
  volatility. The model learns the place of that figure among the month's cases.
- **14 inputs.** Nine from the disclosures: amount, amount against the person's own habit, delay, first time on this share, the
  person's cases in the last 12 months, the person's record so far (only cases already 60 days old), others on the same side and on
  the opposite side in 90 days, shares in the same filing. Five from prices: move already gone, 12-month rise without the last month,
  last month's rise, beta, volatility. The control model gets the last five.
- **Two models, never tuned**: a straight line (ridge, penalty 100) and small trees (200 rounds, rate 0.05, depth 3, at least 500 cases
  a leaf, penalty 1).
- **Four tries**: each model on purchases and on sales.
- **Score**: one vote per person per month. The cases above the best third of the previous 12 months' forecasts, 0.40% off for
  purchases, nothing off for sales (they only say what to avoid).
- **To pass**: t 3.00, or more if the best of four tries on shuffled results reaches more by chance 1 time in 20; above zero in both
  periods; and better than the control with t 2.

### Details of the calculation, written down before the first score

- **Entry and exit**: the first close after the filing day, and the first close 60 calendar days or more after that one. A share that
  stops trading in between is closed at its last price, and counted.
- **Locked years**: no result is worked out for a case filed from 1 Jan 2021 to 31 Dec 2023, nor for one whose 60 days run past
  31 Dec 2020. What was *disclosed* in those years, and the prices, only feed the inputs of later cases ("first time on this share",
  volatility), as they were public by then. A person's record skips those years, because it is made of results.
- **Taught again each calendar year**, purchases and sales apart, on cases closed at least 5 days before the year starts.
- **Inputs are put on one scale** with the average and spread of the cases taught on, cut at 3 spreads. A missing one counts as average.
- **The cutoff** for the best third comes from the forecasts of the 12 calendar months before, each made by the model of its own year.
- **A month** is the month of filing. A month with no chosen case is left out and counted.
- **t**: Newey-West over 2 months, never linking 2020 to 2024. The bar is the larger of 3 and what the best of the four tries reaches 1
  time in 20 when results are shuffled among the shares of the same month and the models taught again.
- **A share with under 126 sessions of history** has no beta to match, so it is neither taught nor chosen. It is counted.
- **The person's record** counts their cases on the same side only, since purchases and sales have a model each.
- **Fake data** uses the real cases and inputs with made-up results: no gain, then a planted one of known size.

A limit to state with any result: 2023 is not untouched. Earlier studies here already looked at results from May 2023.

## The archive, 30 Dec 2026

On the server in `/opt/congress-history` (227 MB), outside the site: loading it into the dashboard's database would change every
"All time" figure. Built by `scripts/house_history_archive.py`, which can be run again and keeps what it has. Not backed up: the
source is public.

| Year | Trade filings | Electronic, all downloaded |
|---|---|---|
| 2014 | 708 | 285 |
| 2015 | 728 | 390 |
| 2016 | 765 | 450 |
| 2017 | 801 | 506 |
| 2018 | 830 | 533 |
| 2019 | 683 | 520 |
| 2020 | 733 | 597 |
| **2014-2020** | **5,248** | **3,281** |

- **30,215 trades read, 30,214 printed.** The printed ones are counted from their "FILING STATUS" lines, apart from the reader. The one
  filing that differs prints a trade without that line.
- **The site's own reader is wrong for these years.** Their PDFs print the S of a sale as a small letter, which it skips. It lost 2,447
  trades: 13% of the sales but 3% of the purchases, which would have bent the experiment. `src/parse_ptr_history.py` reads them instead.
  The site only loads filings from 2023, where the two counts already agree.
- **Paper filings are left out**: 1,967 of 5,248 (37%). None of the 21 sampled has readable text, and the scan reader (1.7) was not
  tried on them. The model will know nothing about people who file on paper.

## The cases, 30 Dec 2026

`scripts/house_history_cases.py` cleans the trades (`src/disclosure_cases.py`) and finds their prices. It stores prices up to
31 Dec 2020 only, so the locked years cannot leak in, and it computes no return.

| Step | Removed | Left |
|---|---|---|
| Trades read | | 30,215 |
| No symbol printed (mostly bonds, private companies) | 5,482 | 24,733 |
| Options | 333 | 24,400 |
| Bonds, preferred shares and the like under a company's symbol | 172 | 24,228 |
| Funds | 1,303 | 22,925 |
| Exchanges | 265 | 22,660 |
| Corrections and cancellations | 152 | 22,508 |
| Dated after their own filing | 35 | 22,473 |
| Same person, filing day, share and side, joined | 4,140 | 18,333 |
| Funds recognised only by Yahoo | 34 | 18,299 |
| No price that can be trusted | 2,447 | **15,852** |

- **15,852 cases have a price, 87%**: 7,851 purchases and 8,001 sales, 154 people, 1,708 shares. The ten most active people make 49%.
- `sp500-data` gives back part of the companies that left the market. Still missing are mostly companies that were bought and energy
  partnerships.
- **A symbol can belong to another company today**, so Yahoo's company name is compared with the name in the filing. B, RBC and CCC,
  among others, count as no price for this reason.
- **Corrected before the first score, 1 Jan 2027.** A second agent recomputed every result and found the arithmetic right and no use of
  later knowledge, but 55 results with another company's price: Yahoo keeps one history under a symbol that changed hands (old DuPont
  showed Dow's, Johnson Controls showed Tyco's). They now use the right company's prices, or count as no price. 84 more cases count as
  no price because Yahoo and the past-members file differ by over 2 points on some day, usually a spin-off.
- **Known and left alone**: for about 1 result in 80, one of the 20 lookalikes is the same company's other share class (GOOG and
  GOOGL). It pulls the result slightly towards zero.
- Filings after about 30 Oct 2020 have no 60-day result before the locked years, so they teach nothing.

**The newer years**, same reader and cleaning, in `/opt/congress-history/later`: 2,766 electronic filings of 2021-2026, 31,172 trades.
Two other counts of the printed lines give 31,172 as well. They leave 19,936 cases, 18,973 with a price (95%).

Results exist for 15,091 cases of 2014-2020 and 9,408 of 2024-2026. Lookalikes' prices end on 30 Nov 2026, so filings after the end
of September 2026 are too recent. Steps and code: `scripts/disclosure_model_run.py`, `src/disclosure_model.py`.
