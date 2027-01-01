# Diary

What we have found out with this project: results, wrong assumptions, traps in the data. What was built is in the
[CHANGELOG](../CHANGELOG.md). The index of all the projects' diaries is `docs/diary.md` in SearchForAlpha Lab (F2).

**Adding an entry:** at the end of any task that found something out, failures included. Newest at the bottom: date,
what was found with its figures, and a **So:** line. If it asks "does this pay?", it also gets a row in F2's
`docs/research/research-log.md`. This repository is public: no personal data, no credentials.

## What we know today (27 Dec 2026)

- **Copying politicians has not paid**, not even the ones with the best record.
- **Much of the gain is over before anyone outside can act**: half of the trades are disclosed 28 days or more after they are made.
- **Buying near the lows is not the same as earning more.** Some members time their trades well and still trail the market.
- **Silence is the main risk in the data.** Sources stopped, or files were skipped, while the run reported success.

## Entries

### 26 Oct 2026: the Senate site refuses our connections
`efdsearch.senate.gov` answers "Access Denied" to the server and to Italian connections. The replacement, Financial
Modeling Prep, gives only the newest 25 rows for free. **So:** it is read every 30 minutes, and a read with 25 new rows
raises a warning. A copy that has been off for weeks cannot recover the gap from there: take the files from the server.

### 3 Dec 2026: unusual trades are not a signal
963 trades that were odd for that person, over 2 years, measured for 30 days from the first session after disclosure.
Median move: ordinary trades −0.1%, flagged trades −1.7%, trades against the person's usual direction −2.8%, stocks
traded by several members together −0.2% to −0.3%. **So:** useful as context, not to copy
([PATTERNS_ROADMAP.md](../PATTERNS_ROADMAP.md)).

### 12 Dec 2026: a bank's note is not the bank's share
Structured notes carried the issuing bank's ticker and counted as purchases of its shares. **So:** notes, bonds and
government securities lose the ticker and leave the statistics.

### 13 Dec 2026: about one House filing in eight showed no trades
471 of 3,525 on the live site. Of the 206 such filings on the PC, 204 were scanned paper with no readable text.
**So:** they are now read on our own machines, marked "Scanned", and doubtful rows wait on the Review page.

### 14 Dec 2026: the best politicians of the past are not the best of the future
Each month from May 2023 to July 2026, members were ranked on what was public that day and their next month's
disclosures were copied for 21 sessions. Against SPY, before costs: everyone +0.1%, top 5 −0.9%, top 10 −0.7%, bottom
10 +0.3%. The link between past and next results was 0.02, which is none. Holding 63 sessions made the top 10 worse
(−2.8%). The top 10 had only 97 disclosures, so a small edge could hide. **So:** the ranking was removed from the
daily digest.

### 14 Dec 2026: prices had stopped in August and nothing said so
No job refreshed them after 3 August, so newer trades had no return. **So:** they refresh every night, and the night
fails if fewer than half of the tickers have a recent price.

### 26 Dec 2026: good timing is a habit, but it does not beat the market
Score from 0 to 100 for buying low and selling high within 45 days either side; 50 is a random day. Over 3 years, on
prices up to August, 35 members could be ranked and only 4 were clearly better than chance. The score tends to repeat
for the same person (correlation about 0.7). Their result against the S&P 500 does not (about 0): the second best on
timing, at 65, trailed it by 2.1% after 90 days. **So:** the score looks back and is not a signal.

### 26 Dec 2026: "refresh succeeded" with eight months missing
An old zip in `data/raw/` overwrote the new House catalogue: 31 trade filings instead of 536. A 20-second limit also
skipped very long PDFs, one of them with 2,881 trades. After the repair the local copy went from 21,414 to 30,847
trades. The server did not have the zip fault, but it was still missing the long PDF. **So:** compare the newest filing
date with today before trusting a refresh.

### 26 Dec 2026: errors that are in the filings or still open
- More than half of the House trades in the local copy leave the owner box empty. The page says "Not stated", never "Self".
- One trade is dated February 2028, probably a typing error in the filing. It was left as filed (and broke Patterns: see 28 Dec).
- One member appears under two spellings, so has two separate scores. Not fixed.

### 27 Dec 2026: six more ways of copying Congress
Fixed before seeing any return: every purchase, large ones, stocks bought by 3 or more members, purchases disclosed
quickly, repeated purchases, and stocks that several members sold. The clock starts at disclosure, and costs are included.
The five ways of buying made 0.28% to 0.39% a month less than the S&P 500, and were behind even before costs. Avoiding
what members sold made no difference (-0.04% a month). Random shares from the same disclosures did about the same.
**So:** No, in line with the test of 17 Dec. An edge smaller than about 1% a month could still go unseen. Rules in F2's
`scripts/lab/copy_trades.py`, full figures in F2's research log.
**Corrected on 28 Dec 2026:** costs are included in the five ways of buying only. Avoiding a stock buys nothing, so that
one has no costs, and its sign is turned round: −0.04% means the stocks members sold did 0.04% a month *better* than the
S&P 500. The answer does not change.

### 28 Dec 2026: a Telegram alert full of trades from 2019
One House filing (20035402, signed 22 Dec 2026, 334 pages) declares trades from August 2019 to November 2026 in one go.
All are marked "New", not corrections. The local copy holds 2,881 of them, 2,826 past the 45-day deadline and nearly all
$1,001 to $15,000. The dates match the PDF, including the one in 2028: the notification date beside it is February 2023.
The alert behaved as written: its 30-day limit looks at the filing date, not the trade date, and the most
overdue are listed first, so the oldest lead. The PDF has about 3,000 trades, so roughly 120 (4%) are missing from the local copy;
cause not found. **So:** a late-filing alert is about compliance, not a trade to act on, and long PDFs need a row count
against the source.

### 28 Dec 2026: Nancy Pelosi is a real exception, on very few trades
Asked whether some members are plainly better, starting from her. Her 17 purchases that are a year old, bought at the
first close after disclosure and held 365 days, beat SPY by about 28 points on average; 71% beat it, median about +9.
One of them, NVIDIA disclosed on 21 Dec 2023, gives about 18 of those points: without it, about +10. Against the
Nasdaq-100 fund QQQ, without NVIDIA, +6. Only 8 disclosure dates (t about 1.5), and at least 5 of the 17 are options
counted as shares. Across everyone the average purchase was about 2 to 3 points *behind* SPY after a year, after
removing broken prices, and only 7 or 8 of 33 members were ahead. Checked by a second, independent calculation.
Published work disagrees: one paper finds leaders far ahead after taking the post, another finds members no better than
the market since 2012. No charge for insider trading against her is known, and prices cannot show it either way. Her term
ends in January 2027. **So:** Telegram now follows a list of people, as something to look at. Not proven as a rule to copy.
Our 90-day measure missed her because she holds for longer, and options marked `[OP]` were read as shares (fixed).

### 28 Dec 2026: a first place that is one Bitcoin bet
Seen while building the page that shows the trades behind each followed person (local copy of the data). David McCormick
is first on results after 90 days (+6.9%), but 22 of his 28 counted purchases are the same Bitcoin fund, BITB. After a
year the same trades are at −32.2%. The ranking counts trading days, not different ideas, so one repeated purchase looks
like a record. Nancy Pelosi comes out at +0.2% after a year because purchases (+12.4%) and sales (−14.3%) cancel out. That
is not the +28 points of the entry above, which counts from disclosure, on purchases only, some of them options.
Her figure was redone from the page's CSV and again with freshly downloaded Yahoo prices: +0.24% both times.
**So:** open the trades before trusting a place in the ranking. The rule for the list was not changed.

### 28 Dec 2026: one wrong date emptied three tables, and seven trades in ten had no sector
The trade dated February 2028, left as filed two days earlier, was the newest date in the data, so "the last 90 days"
began in November 2027. On "All time", Patterns showed no spikes, no bipartisan and no coordinated trades. Without it the live
data gives 61, 110 and 176. Separately, 71.5% of the 70,212 live trades had sector "Unknown", because the sector was guessed
from words in the name, and some guesses were wrong: Alphabet was a bank for its "Capital Stock". Read from the ticker, 10.4%
are unknown: unlisted companies, crypto, foreign and delisted shares. **So:** never take the newest date in the filings as
"today", and an empty table must say why it is empty.
**Still open:** on "All time" the usual pace of a stock is averaged from 2015, but almost all the data starts in 2023. The
earlier pace comes out too low, and spikes too many (61, against 17 on one year). 165 of the 697 option trades do not say call or
put, and are in neither chart.

### 28 Dec 2026: three rows in ten on the live site are the same filing stored twice
Asked whether Gilbert Cisneros's AppLovin trades were missing. None of the five in question is: the fault is the opposite. The live
database holds 1,381 House filings twice, once under a PC path (`C:\Users\...`) and once under the server path, because a filing
is recognised by its path as well as its number. That is 21,150 of 70,212 rows; 47% of the rows filed in 2025, none among trades
of the last 90 days. A further 1,166 lines are identical inside one filing; some may be real separate lots. For Cisneros,
AppLovin has 29 rows for 17 trades; filing 20030634 shows one purchase in the PDF and three in the database. The PC copy has no
filing stored twice, but it repeats some lines. In the code only the cumulative chart of a ticker's page and the timing score
remove repeats: other counts and sums include them. Separately, 3,656 amounts that wrap onto a second line in the PDF lost their
upper figure ("$15,001 - $50,000" is stored as "$15,001"), so sums are too low there. **So:** count a filing by its number, never
by its path. Some tickers guessed from a name are also wrong: Merck & Co. became MKKGY, the German Merck, and a few bonds became
shares.
**Repaired on 29 Dec 2026:** 1,587 second copies deleted from the live database (206 of them had no trades): 70,212 rows became
49,062, and no filing number was lost. The two copies were not merged. In 155 filings the PC copy had 1,056 lines the server's
did not, and none is in the PDFs: they were older misreadings ("SP ServiceNow", with the code for spouse left in the name). The
server's copy matches 3,833 of 3,836 lines. 1,963 cut amounts were completed. Totals from before this date are too high, above all
for 2025.
**30 Dec 2026:** 439 more rows repeated a line on the same page of the same filing. Counted in the PDFs, 414 were not printed that
often and were deleted: 13 filings had been read a second time in early July. Cause: a line with no date starts a nightly repair,
which rewrote the rows' fingerprints without the document's, so the next read took them for new. Fixed.
Then 296 rows looked like one trade under two names ("Alphabet Inc. - Class A Common" beside the full name). **That guess was wrong:**
all 1,694 text filings were read again and nearly all of those trades are printed twice, with the name wrapped differently. Only 20
rows, in 2 filings, were surplus and were deleted. The live database now has 48,631 trades.
The same reading showed the opposite fault: the reader removed equal lines on a page, and all 177 it removed are really printed, one
per trust or account. It no longer does. **So:** rows that look alike are a repeat only if the PDF prints fewer of them.
After the deploy, the 232 printed trades that were missing, in 103 filings, were added to the live database (48,863 trades), without
sending alerts. Its 21,287 House trades read from text are now as many as the PDFs print. **Still open:** the wrong tickers, and
the scanned filings, which this check does not cover.

### 28 Dec 2026: Gilbert Cisneros's trades show no edge after disclosure
23 filings from February 2025, each share counted once per filing, from the first close after disclosure, against SPY. Purchases
after costs: −0.61% at 7 days, +0.08% at 30, +1.15% at 60, −0.23% at 90; none is distinguishable from luck, and about half of
the shares beat SPY. What he sold did slightly worse than SPY afterwards, also within luck. He has said that a financial adviser
makes all the decisions. AppLovin alone, 90 days after disclosure, went from +71 to −44 points against SPY. A second, independent
calculation agrees. **So:** a buy-low, sell-high look on one chart is not a signal. A true gain under about 3% could still go
unseen. Rules in F2's `scripts/lab/member_after_disclosure.py`, figures in F2's research log.

### 30 Dec 2026: the politicians who "stand out" are as many as luck gives
The Cisneros test is now a card on every member's page. Run on everyone, it judges 65 people: 406 results, of which 7 pass (t of
3 or more, both halves positive). Four ways of imitating luck pass 6 to 8 on average, usually between 3 and 13: random numbers, results
with their sign flipped by chance, the same dates with other shares, the same shares on other dates. **So:** the card says "stands out",
never "good", and states this count next to what luck gives (3 to 11 by its own simulation), redone every night.
**Two faults found by a second reviewer, in the version published on the evening of 30 Dec:** about 90 bonds are stored as the company's share (one politician stood out
on US Treasury notes alone), and SPY prices start on 27 February 2023, so earlier filings were "bought" weeks late. Both are now left
out; before that the count was 8 of 437.

### 30 Dec 2026: nine politicians had two names, and bonds were in the timing score
Titles change between filings ("Hon.", "Mrs."), and each version was stored as another person: 9 people had 10 extra names, so their
trades were split and judged twice. Joined on first and last name within a chamber, on a copy of the live data: no trade lost.
The timing score also counted bonds stored under a company's ticker, even some already labelled as bonds. Without them 12 of 56 ranked
people change, and two (Fetterman, McCormick) leave the ranking: too few real share trades. McCormick was being followed on Telegram
because of it. **So:** one rule, `is_share_or_fund`, now decides for both. **Not joined:** James Banks and John Curtis, who
moved from the House to the Senate.

### 30 Dec 2026: seven more years of House trades can be read, but not all of them
Asked whether a model has enough data to learn from. The House's indexes list 5,248 trade filings for 2014-2020, which we have never
loaded. The 3,281 electronic ones are now in a separate archive: 30,215 trades, as many as the PDFs print. The other 1,967 (37%) are
paper, and none of the 21 sampled has readable text. One disclosed share in five (201 of 987) has no price on Yahoo, often because the
company was bought.
**A trap found on the way:** those PDFs print the S of a sale as a small letter, and the site's reader skipped it without a word: 13% of
the sales lost, 3% of the purchases. "206 of 210 filings gave trades" had looked like a pass. The site is not touched by this, since it
only loads filings from 2023. **So:** check a reader by counting the trades printed, not the filings that gave something. The history is
more than doubled, but without the paper filers. Rules and figures in [disclosure-model-plan.md](disclosure-model-plan.md).

### 30 Dec 2026: of 30,215 old House trades, 15,927 cases are fit for a model
Cleaning removes trades without a symbol, options, bonds, funds and corrections, and joins the lots of one filing. 87% of what is left
has a price. **A trap found on the way:** some symbols belong to another company today (B, RBC, CCC), so a price alone proves nothing;
the company's name must match too. **Still missing:** 2,372 cases without a price, mostly companies that were bought. No return has been
looked at. Every step in [disclosure-model-plan.md](disclosure-model-plan.md).

### 30 Dec 2026: the ticker was printed in the filing, and the reader threw it away
Merck stored as the German Merck was not one bad guess. House PDFs alternate two table layouts, and in one of them the reader kept
only the first line of a name: "Merck & Company, Inc. Common", without "Stock (MRK) [ST]" below it. The ticker was then guessed from
half a name. It also took first words such as SBA, RTX or KLA for an owner code and dropped them. Measured on all 1,694 text filings:
8,778 of 21,287 names were cut, 869 trades had a ticker other than the printed one (RTX and KLA were BKV, Corning was OC), 207 had none
although one is printed. Another 628 are assets with no exchange ticker that had been given one: Treasury bills were CINT, Bitcoin FICNX.
Each of the 1,076 new tickers was found again in the plain text of its page.
**Trap:** the printed ticker can be an old one, and prices exist only under the new (SQ is XYZ, MMC is MRSH). But a name search does
not prove a change of symbol: it gave PURE, another company, for Pure Storage.
**Scanned filings:** 102 trades on 9 random pages were compared by eye with the page. Owner, name, type, date and amount are all right.
With none wrong in 102, the true share of errors is probably under 3%. A missing ticker is common there, a wrong one rare (15 found).
**So:** before improving a guess, check whether the source already prints the answer. The Cisneros study on the corrected tickers has
the same verdict: purchases −0.56%, +0.06%, +0.94%, −0.39% at 7, 30, 60 and 90 days. This rerun was not checked independently.
**Done on the live database on 1 Jan 2027,** after a backup: 8,778 names and, with 86 scanned and Senate trades, 900 tickers corrected,
257 added and 633 removed. No trade was added or lost. Filings read before the new reader is deployed still need
`scripts/complete_house_names.py --write` once more; it is safe to repeat.

### 1 Jan 2027: most scanned trades without a ticker never had one to find
6,624 scanned trades had no ticker and filled the Review page. 3,723 of them are bonds, bank notes, options, cash and private funds: nothing
to find, so they are now settled as such. 1,959 are shares and funds in a broker's spelling ("NVRINCCMN", "AUTODESK INC DEL PV$O.01",
"UNDE" for Linde) and now have their ticker. 895 stay open because the page does not say enough: "VANGUARD LONG TERM TAX" has two share
classes, "ALPHABET INC" two symbols. Every recovered name was read by eye, and the symbols listed by hand were checked against Yahoo.
**Preferred shares** (70 trades) carried the company's ordinary share, which has another price. They now have their own symbol, EFC-PD.
**Trap:** the SEC list keeps a company's preferred share after the ordinary one is gone (Triton was TRTN-PA), and gives an ADR the symbol
of its home market (Rio Tinto was RTNTF; the ADR is RIO). **Not done:** options keep no ticker, because a put bought would count as a purchase.
**So:** an open item can be a question without an answer. Done on the live database after a backup; open reviews went from 8,551 to 2,809.

### 1 Jan 2027: a model taught on disclosures learns nothing that pays
Two simple models were taught on the House's disclosures since 2014 and judged on 2018-2020 and 2024-2026. None of four tries passes:
the best makes +0.39% in 60 days (t 0.84, 3 needed), and the same model without the Congress data makes +0.46%. The test would have
found a gain of 3% in 60 days 86% of the time, but one of 2% only 28%. A second agent's own code gives identical figures.
**A trap found before the score:** Yahoo keeps one price history under a symbol that changed hands. Old DuPont showed Dow's prices and
Johnson Controls showed Tyco's: 55 results had the wrong company. Comparing names is not enough, because the merged company often keeps
the name. **So:** have the data checked by someone else before looking at a result, and compare two price sources.
Rules and tables in [disclosure-model-plan.md](disclosure-model-plan.md).

### 1 Jan 2027: one filing can list seven years of trades
On 22 Dec 2026 Lucy McBath filed 2,881 trades at once, 2,728 of them over 90 days old and the oldest from 2019. We had none of hers before.
In the first draft of the weekly facts that filing filled the list of shares, with Nvidia "up 3,256% since the trade", and made
groups of 2025 look like news. **So:** a trade over 90 days old when filed is told about the person, never about the share or its
sector. It is the limit the nightly alerts already had. Made-up test rows did not show it, a copy of the live database did.
