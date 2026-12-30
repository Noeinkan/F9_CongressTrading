# Can a model learn something from disclosures?

One experiment, approved on 30 Dec 2026 before any return was looked at. It replaces the score and the backtest gate of
[SIGNALS_AGENT_PLAN.md](../SIGNALS_AGENT_PLAN.md) (its phases 1 and 2). Roadmap: section 6.

**Expected answer: more likely no than yes.** Copying Congress has not paid in any test so far ([diary](diary.md)), and two
learned models on prices alone lost in all 8 tries (F2, menu 7). What has not been tried is a model that reads the disclosures.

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

## Still to fix, before the first score

It needs the owner's yes, because it changes what the result means: the exact inputs, the models and their settings, and so the
number of tries.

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
- **About 19,600 cases** (person, filing day, symbol, purchase or sale), against 15,811 for 2023-2026: 208 people, 2,731 symbols. Bonds
  and options that print a symbol are still among them. The ten most active people make 46%.
- **Paper filings are left out**: 1,967 of 5,248 (37%). None of the 21 sampled has readable text, and the scan reader (1.7) was not
  tried on them. The model will know nothing about people who file on paper.

Still to clean before use: 5,482 trades print no symbol (many are bonds and private companies); 218 are marked "Amended" and 20
"Deleted", so they repeat or cancel others; 48 are dated after their own filing; options must not count as shares.

**Prices.** In a sample of 987 disclosed shares, 201 had no price on Yahoo, often because the company was bought (Aetna, Celgene,
Activision). How many `sp500-data` covers is not checked yet. A symbol that has a price may also belong to another company today.
