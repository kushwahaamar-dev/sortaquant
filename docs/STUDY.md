# The study

This is the rule for the confirmatory study, written before any confirmatory data exists. The code that runs it is tagged `study-1` and the schedule runs that tag. The copy of this file in the tagged commit is the rule, and nothing in it can be changed after the tag. If something turns out to be wrong, the repository gets a new, labelled note and the old rule and result stay as they were.

What keeps that true is partly outside the repository, in its settings. The schedule's own file is read from the default branch, not from the tag, and a tag or a branch can be moved by anyone who may write to it. So before the tag is made the owner has to set these, and no file in the repository can set them:

- a tag rule on `study-1` that forbids moving or deleting it;
- a rule on the branch `results` that forbids force pushes and deletion, so that its history only grows;
- a rule on `main` that asks for a review of changes under `.github/` and `scripts/`;
- the tag in place before the first session of 3 January 2027 at the latest (from that day 13 calendar days of sessions fit before the fees change, which leaves about 3 days of margin over the minimum of 10);
- a rule on `results` that also forbids commits which change or delete anything under `sessions/` (a ruleset that only forbids force pushes still lets an ordinary commit edit a run file);
- the repository setting that asks for approval before a workflow runs for any outside contributor, because `ci.yml` runs on pull requests;
- nobody uses "Re-run" on the schedule's job in the Actions page: it would start a session nobody scheduled;
- one dry run of the schedule's steps from a throwaway workflow on a runner, because the workflow has not run on GitHub yet and the first scheduled session is otherwise its first test. The dry run has to show a live frame count for both streams from the runner's own address: Binance.US may refuse some cloud addresses, and nothing here can check it. The Rust toolchain on the runner is whatever its image has; it is not pinned.

Numbers in this file come from files in the repository (`docs/coverage.json`, `docs/power.json`, `docs/exploratory.json`) and a test fails if they disagree.

## What we already know, and why that matters

A recorder has run on one machine since 10:22 UTC on 25 December 2026. Everything measured on it is exploratory, including the numbers below, and the rule was written with them in view. The confirmatory sessions are a different sample.

On the 123 stretches of 10 minutes recorded so far, each replayed as its own session, the plain maker with the strict queue rule made -2.44 basis points of the money it traded (one basis point, bp, is a hundredth of a percent). That was 49,362 fills and about 742,665 dollars of paper trading. The stretches ranged from -2.00, -1.09, -2.37, -2.52, -2.39, -1.60, -3.94, -1.87, -1.60, -2.35, -1.32, -1.56, -2.63, -1.53, -2.55, -10.18, -3.58, -5.87, -1.14, -2.49, -2.38, -2.50, -1.69, -3.87, -1.63, -2.54, -2.10, -3.98, -4.18, -2.70, -2.31, -2.53, -1.15, -2.04, -2.43, -2.39, -1.65, -3.06, -1.91, -2.38, -2.76, -1.68, -2.82, -1.76, -1.39, -2.46, -1.64, -1.66, -2.19, -2.41, -2.41, -1.86, -2.07, -1.96, -1.86, -1.66, -1.68, -2.07, -2.33, -2.22, -1.36, -2.48, -2.79, -3.26, -1.67, -2.28, -1.95, -2.63, -2.38, -2.10, -1.11, -2.07, -3.27, -1.99, -3.20, -2.63, -2.49, -1.12, -2.23, -2.83, -2.64, -1.73, -3.11, -1.82, -2.16, -2.33, -1.25, -4.28, -2.42, -2.90, -1.57, -1.71, -2.58, -2.27, -2.60, -2.55, -1.76, -2.96, -3.34, -3.07, -3.74, -2.08, -1.66, -1.81, -4.59, -7.10, -3.45, -3.93, -2.07, -2.23, -2.34, -2.57, -2.41, -1.86, -2.92, -2.04, -1.74, -1.94, -1.07, -1.93, -2.11, -1.85, -2.59 bp. So the likely answer to the first question is no, and the study is built so that a no is worth something and a surprise is not wasted.

## The questions

1. **Primary.** While making is free on Binance.US, does this robot earn money once being picked off and the taker fee for getting rid of inventory are counted? The robot is a maker with orders of 50 dollars that holds at most 100 dollars of a coin, that moves its quote whenever the best price moves, that acts 100 ms after it decides, and that is held to the exchange's limit on new orders. It is a slow, naive maker and not every small maker. The prices it sees are already about 85 ms old when they reach it (on the recorded tape), its orders take another 100 ms to arrive, and it moves its quotes at every change of the best price, so it loses its place in the queue each time. A fast maker, one that leaves its quotes still, or one that holds more could do differently, and this study cannot represent them. A no here is about this robot. First all 36 pairs together, then pair by pair, corrected for looking at many.
2. **Second.** Does reading the leading price on Binance.com protect the maker (`leader`)? Does the regime signal (`brain`) add anything over a plain maker, over one volatility rule (`calm`), and over quoting at random for the same share of the time (`coin`)? These are paired comparisons on the same days.
3. **Third.** The same fills under the fees from 15 January 2027: what is left.

Only `plain` with the strict queue rule and free making has to run for question 1. The study runs whatever the tagged code can build and every run file lists what it skipped and why. A comparison whose either side did not run is reported as "not run" and counts as can't tell.

The leader's lead is shorter than the robot's own delay on the recorded tape. The median pair is level with the leader (the slowest median over the pairs checked is 3 ms), and in one case in ten it is 16 to 99 ms behind (`docs/what-the-tape-says.md`), against a robot that needs 100 ms to cancel an order. So a result of "not distinguishable" for `leader` says that a robot with a 100 ms delay cannot use that lead. It does not say the leader is useless.

## What is run

- **Venue and data.** Binance.US, read from its public stream: the twenty best levels of each book every 100 ms, the best bid and offer, and every trade. The leading price is the best bid and offer of the matching Binance.com symbol. Pairs with no such symbol (HYPEUSD and the three stablecoin pairs) have no leader.
- **Pairs.** All 36 pairs the exchange lists as active on 25 December 2026, from `engine/data/instruments-2026-12-25.json`. Amounts quoted in USDT or USDC are counted as dollars.
- **Strategies.** `plain` joins the best price on both sides. `leader` is the same, but a quote is moved away when the leader's fair value has gone past it (a bid with fair value below it, an ask with fair value above it). The tolerance is 0.0 bp, and it is fixed here before the tag. Larger values were tried on the exploratory tape as a sensitivity check and are in `docs/EXPLORATORY.md`; none was chosen from them. `brain` is plain gated by regime signals. `calm` is plain, quiet when one volatility measure is high. `coin` is plain, quiet at random for the same share of time as `brain`.
- **Size.** Each order is 50 dollars. The robot stops adding to a side when holding would pass 100 dollars. When its position comes within half an order of that cap it sells (or buys back) the whole position as a taker, one delay after the trigger, walking the visible book level by level. This unwind rule is ours, not the exchange's. Two same-side fills reach it, so the robot is a maker that holds very little, and the result is a statement about that maker. `docs/EXPLORATORY.md` has a sensitivity row for larger caps.
- **Delay.** 100 milliseconds between a decision and the exchange acting on it. An order moved to a new price goes to the back of the queue. The delay is not tested at 0 ms: with no delay the cancel of a stale order lands before the trade message that the exchange matched first, so the robot never gets picked off, which no account can achieve (the tape arrives about 80 ms late as it is).
- **Order limits.** Binance.US allows an account 100 new orders per 10 seconds and 200,000 per day. The robot is held to both, over all its pairs together. A new quote that would pass the limit is not sent, the old order is cancelled anyway, and the next event tries again. Cancels are not limited. Without this the robot would send about 53 new orders a second on the exploratory tape, far over the limit; with it, it sends about 10. The pairs the limit starves get fewer fills, and that is part of what the study measures. Which pair gets the orders depends on which of them asks first, so a pair's own result partly reflects that order, and the study does not try to remove it.
- **Queue rules.** `strict`: the size ahead of the order falls only through trades at its price, and it can never be more than the book shows at that price, so a book that flickers to a smaller size pulls the order forward for good. A shrink of the book that is followed by a trade at the same price within 100 ms is not counted twice; if that shrink was really cancels, the credit is still spent by the trade, which can only remove a fill. `touch`: any trade at or through the price fills it. `pro_rata`: the size ahead shrinks in proportion when the book shrinks. The queue position cannot be known, so these are bounds on fills, not on profit. Every claim of a yes needs `strict`. A no also needs `touch` to be below zero when `touch` ran, because a loss that vanishes under a generous guess is not a loss we know about.
- **Fills.** At the order's own price, partial fills allowed. A trade through the price fills at most the trade's size, which may understate fills. A fill is one matched trade message, so one order can fill in many small pieces: on the exploratory tape the 49,362 fills were 28,554 bursts (fills of one pair and side less than a millisecond apart), and the average fill was 15.0 dollars on an order of 50. Bursts are a better count of independent events than fills, and still not independent. On the exploratory tape 91% of the plain maker's fills were by a trade that printed through the order's price, after the best price had already moved away and while the 100 ms cancel was still on its way. The robot is mostly measured on the picking-off of quotes it was slow to move, and where the order sat in the queue matters little for those fills.
- **Paper fills do not move the market.** The real book never reacts to the robot.

### Fees

Until 15 January 2027, 7:00 New York time (12:00 UTC), Binance.US charges makers 0 and takers 2 bp on every pair (https://www.binance.us/fees). After that:

| fee group | maker / taker from 15 January (bp) | pairs |
| --- | --- | --- |
| bitcoin | 1.5 / 2.5 | BTCUSDT, BTCUSD, BTCUSDC |
| major | 25 / 40 | ETHUSDT, ETHUSD, XRPUSDT, XRPUSD, SOLUSDT, SOLUSD, BNBUSD, BNBUSDT |
| other | 50 / 90 | ZECUSDT, ZECUSD, PUMPUSDT, ADAUSDT, ADAUSD, DOGEUSDT, DOGEUSD, LTCUSDT, HBARUSDT, HBARUSD, XLMUSDT, XLMUSD, ALGOUSDT, SUIUSDT, SUIUSD, LINKUSDT, LINKUSD, AVAXUSDT, AVAXUSD, HYPEUSD, VETUSDT, DASHUSDT |
| stablecoin | 0 / 0 | USDTUSD, USDCUSD, USDCUSDT |

(https://support.binance.us/en/articles/19013181-updates-to-advanced-spot-trading-fees-effective-january-15-2027). The third question is answered by running the same sessions with those rates, in the configuration `plain-strict-jan`. These are the lowest volume tier with no discount for paying in BNB. The notice has lower fees at higher volumes, which this study does not model, so the January numbers are for the highest fees a new account would face.

## The primary measure

For each configuration, over some set of days:

    net bp = 10,000 x (money earned) / (value of the maker fills)

- *Money earned* is cash received minus cash paid minus fees, over every fill including the unwind fills, plus the value of any position left at the end of a session, valued as if sold into the last visible book after the taker fee. This comes from a cash ledger kept apart from the fill rows.
- *Value of the maker fills* is price times quantity of the fills where a resting order was hit. Unwind fills are a cost of those fills and do not count in the denominator.

The measure has no horizon of its own. Every fill is followed until the position is flat or the session ends, so adverse moves that arrive after 100 milliseconds, 1 second or 5 minutes all land in the number. A horizon-based measure would need an arbitrary cut-off. The markouts at 100 ms, 1 s, 5 s, 30 s and 5 minutes are kept to show where the loss comes from. They are not a result. A markout defined against a fitted residual would prove nothing, and these are defined against the plain mid price and the leader's move.

A session ends with a forced sale of what is held. That costs the same for every strategy and is inside the measure.

## Units and how sessions combine

The unit is a **UTC day**, the date on which a session starts. Sessions on the same day are not independent of each other, and a quiet day looks like the day before it, so the days are the sample.

For each day, money earned and traded value are added over its sessions, and for the pooled result over all pairs. The estimate over many days is the sum of money earned divided by the sum of traded value, so busy days count more. Days with fewer sessions than the others (missed schedule, dropped sessions) stay in, with their smaller weight.

The result for one pair uses that pair's money and traded value only. The pooled result is not an average of pair results: big pairs dominate it, and we say so.

Comparisons between strategies are on the same days. The difference of the two ratios gets its interval from the difference of each day's pull on the two ratios, so a bad day for both cancels.

## Intervals

Each day pulls on the ratio by (money that day minus the ratio times traded value that day) divided by the average traded value per day. The standard error is the standard deviation of those pulls over the days, divided by the square root of the number of days, and the interval is Student's t with days minus 1 degrees of freedom. Because days resemble their neighbours, the standard error is multiplied by 1.36, which is what an AR(1) day-to-day carry-over of 0.3 would cost. The carry-over is an assumption, not an estimate: three weeks cannot estimate it.

We tested this on made-up days (`scripts/coverage.py`, 4,000 runs per row, so each figure is good to about half a point). The made-up days have volume in streaks, an edge that wanders, busy days worse than quiet ones, and in the heavy-tailed rows shocks as fat as a t distribution with 3 degrees of freedom. The share of 95% intervals that held the true value:

| interval | tails | carry-over | 5 days | 10 days | 21 days |
| --- | --- | --- | --- | --- | --- |
| plain t interval | normal | 0.0 | 93.2% | 93.0% | 94.0% |
| plain t interval | normal | 0.4 | 88.6% | 86.6% | 87.1% |
| plain t interval | normal | 0.7 | 81.2% | 75.1% | 73.2% |
| plain t interval | heavy | 0.0 | 93.0% | 94.2% | 94.1% |
| plain t interval | heavy | 0.4 | 87.4% | 86.0% | 86.4% |
| plain t interval | heavy | 0.7 | 79.4% | 73.2% | 72.0% |
| the rule's interval | normal | 0.0 | 97.2% | 97.7% | 98.5% |
| the rule's interval | normal | 0.4 | 94.5% | 94.5% | 95.4% |
| the rule's interval | normal | 0.7 | 90.4% | 86.2% | 85.4% |
| the rule's interval | heavy | 0.0 | 97.6% | 98.4% | 98.7% |
| the rule's interval | heavy | 0.4 | 94.3% | 95.0% | 95.2% |
| the rule's interval | heavy | 0.7 | 89.0% | 85.2% | 85.2% |
| resampling days | normal | 0.0 | 78.8% | 86.7% | 91.3% |
| resampling days | normal | 0.4 | 71.5% | 78.0% | 82.9% |
| resampling days | normal | 0.7 | 61.5% | 65.6% | 69.1% |
| resampling days | heavy | 0.0 | 78.0% | 85.9% | 90.5% |
| resampling days | heavy | 0.4 | 69.0% | 76.0% | 81.5% |
| resampling days | heavy | 0.7 | 59.6% | 62.0% | 66.6% |

The rule's interval keeps its promise at carry-over 0 and 0.4, at 5, 10 and 21 days. It holds about 85% to 90% when the carry-over is 0.7, so if days really are that alike the intervals are too narrow and a yes or no could be wrong more often than 5%.

Those days wander from one day to the next about as much as a day's own noise does. When the wander is larger than the noise (2 bp against 0.5 bp, normal tails, same method, 4,000 runs per row), coverage is lower and the misses are not even (`scripts/coverage_wander.py`):

| interval | carry-over | 10 days | 21 days |
| --- | --- | --- | --- |
| plain t interval | 0.3 | 84.7% held, 6.0% too low, 9.3% too high | 85.0% held, 5.8% too low, 9.2% too high |
| plain t interval | 0.5 | 75.3% held, 10.1% too low, 14.6% too high | 74.7% held, 10.4% too low, 14.8% too high |
| plain t interval | 0.7 | 59.1% held, 16.9% too low, 24.0% too high | 59.3% held, 17.0% too low, 23.8% too high |
| the rule's interval | 0.3 | 93.3% held, 2.1% too low, 4.6% too high | 94.8% held, 1.7% too low, 3.6% too high |
| the rule's interval | 0.5 | 86.9% held, 4.7% too low, 8.4% too high | 87.3% held, 4.9% too low, 7.9% too high |
| the rule's interval | 0.7 | 72.9% held, 10.5% too low, 16.5% too high | 72.5% held, 11.1% too low, 16.4% too high |

So at carry-over 0.5 to 0.7 a 95% interval can hold the truth only about 72% to 87% of the time, and a yes is the riskier side: an interval wholly above the truth is more common than one wholly below it. The exploratory tape suggests the carry-over is small (the lag-1 autocorrelation of the stretch results is 0.17), but three weeks cannot settle that, so a yes should be read as optimistic. Nothing in the rule changes because of this table: the carry-over cannot be estimated from three weeks of data. The made-up days have no rare shock days, such as a day of triple volume on which the edge is far worse. The interval describes the days that were observed. It does not promise anything about the long-run edge when such days exist and the window happens to hold none. A no is safe against that, since shocks make a maker's losses larger. A yes is not. The plain t interval falls short as soon as there is carry-over. Resampling days falls short everywhere, so it is not used.

Intervals are 95% and two-sided.

## Many pairs

For the pair-by-pair table, every pair that traded on at least 8 days is tested against zero with the same interval, and Holm's step-down procedure holds the chance of calling any pair a yes by luck at 0.05, counting only those pairs. A pair filled on fewer days is listed as too thin to test and is left out of the family. A pair that traded on one day has no spread between days to measure, so its interval says nothing. An interval with no width (every day pulled the same way) is never a yes or a no. The pair's interval in the table is widened to the family level (the level is 1 minus 0.05 divided by the number of pairs). A pair is a yes if Holm rejects it and its estimate is positive, a no if its widened interval is below zero and, as for the pooled answer, the widened interval of the `touch` rule is below zero too (when it ran), and can't tell otherwise.

The pooled result is mostly Bitcoin. On the exploratory tape 70% of the fills were in BTCUSDT and BTCUSD, which are one market quoted two ways, and 79% in the top three pairs. The pooled figure there was -2.44 bp; without the Bitcoin pairs it was -3.35 bp, and without the Bitcoin and Ethereum pairs -4.23 bp (`docs/concentration.json`). `sortaquant study` prints the pooled result without those pairs next to the pooled one. Holm's procedure holds whatever the dependence between pairs, so counting BTCUSD and BTCUSDT as two pairs costs power and nothing else. Pair results also need at least 10 days in all.

## How many days

Sessions are scheduled at 03:07, 09:07, 15:07, 21:07 UTC, each lasting 50 minutes: about 3 hours 20 minutes of market a day. With the tag in place before the first session on 27 December, 20 calendar days and 78 sessions fit before the fee change (the last day, 15 January, has two). A session is not started if it could not end five minutes before the fees change.

Each day's net bp is noisy because of how fast the edge could change from one day to the next, and that is not something the exploratory data can tell us: it comes from one stretch of one morning. The stretches above differ by 1.13 bp (standard deviation), which for a day of 20 such stretches would be 0.25 bp if stretches were independent, which they are not. So the power simulation fixes that and lets the day-to-day wander of the edge vary. Smallest true edge (in bp) that a run of this many days would show as a yes at least 80% of the time (1000 runs per cell; steps of a quarter of a basis point on a grid that includes the busy-day bias of the made-up world):

| day-to-day wander (bp) | 5 days | 10 days | 15 days | 19 days | 21 days |
| --- | --- | --- | --- | --- | --- |
| 0.25 | 0.70 | 0.45 | 0.45 | 0.45 | 0.45 |
| 0.5 | 1.15 | 0.90 | 0.65 | 0.65 | 0.65 |
| 1 | 2.05 | 1.30 | 1.05 | 1.05 | 1.05 |
| 2 | 3.61 | 2.36 | 2.11 | 1.86 | 1.86 |

If days wander by 1 bp, 19 full days can show an edge of 1.05 bp and no less. With only 5 days the figure is 2.05 bp. If the real edge is -2.4 bp and the days wander by 1 bp, the share of runs ending in a no is: 5 days 92%, 10 days 99%, 15 days 99%, 19 days 100%, 21 days 100%.

The study does not stop early or run long. It ends at the fee change whatever the interval looks like. Below **10 days** the answer is can't tell regardless of the interval, because the coverage tests above are only meaningful from there up.

## What counts as yes, no and can't tell

For the primary question, using the plain maker, strict queue rule, free making, all pairs, 95% interval over the days:

- **Yes** if the whole interval is above zero.
- **No** if the whole interval is below zero and, when it ran, the `touch` interval is also below zero.
- **Can't tell** in every other case, and always when fewer than 10 days count.

The words, filled in with the numbers, are exactly these, and `sortaquant study` prints them:

> Yes. Over {days} days the plain maker earned {bp:+.2f} basis points of the money it traded (95% interval {lo:+.2f} to {hi:+.2f}), after fees and after selling off what it held. {scope}

> No. Over {days} days the plain maker lost {loss:.2f} basis points of the money it traded (95% interval {lo:+.2f} to {hi:+.2f}), after fees and after selling off what it held, and the whole interval is below zero. {scope}

> Can't tell. Over {days} days the plain maker made {bp:+.2f} basis points of the money it traded (95% interval {lo:+.2f} to {hi:+.2f}), and that interval {why}. {more}{scope}

where the scope sentence is: This is paper money on Binance.US from {first} to {last}, in 4 sessions of 50 minutes a day (at 03:07, 09:07, 15:07 and 21:07 UTC, about 14% of the day), with the strict queue rule, orders of 50 dollars, and making free of fees. It is a slow maker: its orders reach the exchange 100 milliseconds after it decides, and the prices it reads are already late when they arrive (about 85 milliseconds on the tape recorded on one Mac; the runner's delay is not measured), so it says nothing about a fast maker.

For the second question, a comparison A minus B is "A better" if Holm's procedure over the four rejects it and A is ahead, "A worse" if it rejects it and A is behind, "not distinguishable" otherwise. The third question reads the interval for `plain-strict-jan` the same way, with `plain-touch-jan` as its touch check, and the pair table for it is Holm-corrected separately. The four comparisons of the second question are secondary. They are corrected for looking at four with Holm's procedure, and the interval printed beside each is the plain 95% one.

## Missing sessions, holidays, broken feeds, bugs found later

- **A session that does not run.** GitHub can skip or delay a scheduled run. Nothing is made up for it and no session is re-run. A day with fewer sessions counts with its smaller weight. A day with none is not a day. A session that starts and then fails (a build that does not finish, a crash in the live step, a run file that could not be written) leaves a note in `failures/` on the results branch with its time and the failing step, and no market data; the summary counts these notes. A schedule that GitHub never started, or a failed checkout, leaves nothing.
- **Holidays.** 31 December and 1 January are in. So is the weekend. The study describes those weeks, not an average week, and says so.
- **A session that does not count.** A run file is left out of every number, and listed with the reason, if: the live-versus-replay check failed (the engine's result from the raw frames did not match the one produced live); it lasted under 45 minutes; the depth feed counted as lost for more than 10% of pair-time (a pair's feed counts as lost from a dropped connection until its next depth frame, and while no message at all has come from Binance.US for two seconds; a pair that is only quiet while others speak is not lost); it was made by other code than the tag; or it ended after the fee change; or more than 1% of its frames could not be read (a change in the message format would otherwise leave days with no fills in the sample); or the plain maker had no fill at all. Nothing else is left out. A feed that dropped for a while and came back stays in, with the robot's quotes pulled while it was down, and a position at the cap when the feed comes back is unwound then. A session that ends with a lost feed values what it holds at the far side of the last book it saw (the bid for a long position, the ask for a short one), less the taker fee. Dropping the sessions whose feed was lost tends to remove violent markets, where a maker loses most, so a no is conservative and a yes is flattered.
- **After the window.** The schedule keeps firing four times a day after 15 January, but its first step ends the job once two days have passed since the window closed, before anything is built. `SUMMARY.md` and `summary.json` say "Interim, not the verdict" until `FINAL.md` exists. `FINAL.md` lists the sha256 of every run file that was counted and how many sessions each version of the code made, so a changed or removed run file shows up as a different list.
- **Size of the record.** A run file keeps every fill and minute row of the headline configuration and totals for the others. A ten-minute live session wrote a run file of 0.8 MB. Nothing in the rule depends on the size, but a branch full of run files this size is something to watch from the first live days.
- **Binance.com down.** The leader is then missing, `leader` and `brain` lose their input, and the engine says so in the run file. The primary question does not need it.
- **Lost trades.** Trade ids count up by one, so holes are counted per pair and published. They are not a reason to drop a session.
- **A bug found later.** Run files are never edited or replaced. If the engine is wrong, a fix goes under a new tag, and any result that depends on it is labelled as a separate run next to the original. A mistake in the statistics can be rerun on the stored run files, and both results are shown. The verdict on the record is the one the rule gave.
- **No second look at the answer.** Nobody reads the interval and then picks a different measure.

## What this cannot show

The robot is slow and naive (see the first question), so the answer is about a maker that is late and requotes at every price change, and not about a fast one. The tape the exploratory numbers come from shows prices that arrive late; a 10 ms delay row in `docs/EXPLORATORY.md` is therefore still a robot that sees old prices. The January fee numbers use the lowest volume tier; at the turnover this robot would have, a real account would reach a higher tier within days, so the January result is a ceiling on the fees and not a likely figure. The only fee class that stays free is the stablecoin pairs, which are a small part of the pooled number; the pair table lists them separately.

Paper fills do not move the market. The queue position is a guess, reported as a range of rules. One venue. Holiday weeks. The robot's own connection delays are not those of a person at home. Prices on the day of the fee change itself are outside the study.
