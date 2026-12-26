# The study

This is the rule for the confirmatory study, written before any confirmatory data exists. The code that runs it is tagged `study-1` and the schedule runs that tag. Nothing in this file can be changed after the tag. If something turns out to be wrong, the repository gets a new, labelled note and the old rule and result stay as they were.

Numbers in this file come from files in the repository (`docs/coverage.json`, `docs/power.json`, `docs/exploratory.json`) and a test fails if they disagree.

## What we already know, and why that matters

A recorder has run on one machine since 10:22 UTC on 25 December 2026. Everything measured on it is exploratory, including the numbers below, and the rule was written with them in view. The confirmatory sessions are a different sample.

On the 99 stretches of 10 minutes recorded so far, each replayed as its own session, the plain maker with the strict queue rule made -2.39 basis points of the money it traded (one basis point, bp, is a hundredth of a percent). That was 88,672 fills and about 1,371,261 dollars of paper trading. The stretches ranged from -2.40, -2.24, -2.19, -2.60, -2.00, -1.84, -2.93, -1.77, -1.75, -2.39, -1.63, -1.84, -2.54, -1.97, -2.09, -6.31, -2.87, -2.62, -1.82, -2.33, -2.06, -2.27, -2.20, -3.52, -1.87, -2.51, -2.17, -2.92, -3.06, -2.36, -2.28, -1.99, -2.38, -1.65, -2.58, -2.03, -2.12, -3.66, -2.01, -2.27, -2.67, -2.48, -2.51, -2.26, -1.68, -2.29, -1.59, -2.60, -2.43, -2.17, -1.86, -1.96, -2.13, -1.85, -2.05, -1.77, -1.81, -2.30, -2.59, -1.83, -1.76, -2.75, -2.80, -3.24, -2.02, -1.78, -2.32, -1.87, -1.91, -2.64, -2.89, -2.59, -3.05, -2.28, -2.69, -2.08, -2.03, -2.11, -2.14, -2.33, -2.41, -1.65, -3.13, -2.05, -2.16, -1.85, -1.58, -3.32, -2.06, -3.09, -2.13, -2.27, -2.36, -1.76, -2.40, -2.60, -1.48, -3.22, -3.70 bp. So the likely answer to the first question is no, and the study is built so that a no is worth something and a surprise is not wasted.

## The questions

1. **Primary.** While making is free on Binance.US, does a small passive maker earn money once being picked off and the taker fee for getting rid of inventory are counted? First all 36 pairs together, then pair by pair, corrected for looking at many.
2. **Second.** Does reading the leading price on Binance.com protect the maker (`leader`)? Does the regime signal (`brain`) add anything over a plain maker, over one volatility rule (`calm`), and over quoting at random for the same share of the time (`coin`)? These are paired comparisons on the same days.
3. **Third.** The same fills under the fees from 15 January 2027: what is left.

Only `plain` with the strict queue rule and free making has to run for question 1. The study runs whatever the tagged code can build and every run file lists what it skipped and why. A comparison whose either side did not run is reported as "not run" and counts as can't tell.

## What is run

- **Venue and data.** Binance.US, read from its public stream: the twenty best levels of each book every 100 ms, the best bid and offer, and every trade. The leading price is the best bid and offer of the matching Binance.com symbol. Pairs with no such symbol (HYPEUSD and the three stablecoin pairs) have no leader.
- **Pairs.** All 36 pairs the exchange lists as active on 25 December 2026, from `engine/data/instruments-2026-12-25.json`. Amounts quoted in USDT or USDC are counted as dollars.
- **Strategies.** `plain` joins the best price on both sides. `leader` is the same but pulls a quote the leader has moved past. `brain` is plain gated by regime signals. `calm` is plain, quiet when one volatility measure is high. `coin` is plain, quiet at random for the same share of time as `brain`.
- **Size.** Each order is 50 dollars. The robot stops adding to a side when holding would pass 100 dollars. When its position comes within half an order of that cap it sells (or buys back) the whole position as a taker, one delay after the trigger, walking the visible book level by level. This unwind rule is ours, not the exchange's.
- **Delay.** 100 milliseconds between a decision and the exchange acting on it. An order moved to a new price goes to the back of the queue.
- **Queue rules.** `strict`: only trades at the order's price move it forward, and a shrinking book never does. `touch`: any trade at or through the price fills it. `pro_rata`: the size ahead shrinks in proportion when the book shrinks. The queue position cannot be known, so these are bounds on fills, not on profit. Every claim of a yes needs `strict`. A no also needs `touch` to be below zero when `touch` ran, because a loss that vanishes under a generous guess is not a loss we know about.
- **Fills.** At the order's own price, partial fills allowed. A trade through the price fills at most the trade's size, which may understate fills.
- **Paper fills do not move the market.** The real book never reacts to the robot.

### Fees

Until 15 January 2027, 7:00 New York time (12:00 UTC), Binance.US charges makers 0 and takers 2 bp on every pair (https://www.binance.us/fees). After that:

| fee group | maker / taker from 15 January (bp) | pairs |
| --- | --- | --- |
| bitcoin | 1.5 / 2.5 | BTCUSDT, BTCUSD, BTCUSDC |
| major | 25 / 40 | ETHUSDT, ETHUSD, XRPUSDT, XRPUSD, SOLUSDT, SOLUSD, BNBUSD, BNBUSDT |
| other | 50 / 90 | ZECUSDT, ZECUSD, PUMPUSDT, ADAUSDT, ADAUSD, DOGEUSDT, DOGEUSD, LTCUSDT, HBARUSDT, HBARUSD, XLMUSDT, XLMUSD, ALGOUSDT, SUIUSDT, SUIUSD, LINKUSDT, LINKUSD, AVAXUSDT, AVAXUSD, HYPEUSD, VETUSDT, DASHUSDT |
| stablecoin | 0 / 0 | USDTUSD, USDCUSD, USDCUSDT |

(https://support.binance.us/en/articles/19013181-updates-to-advanced-spot-trading-fees-effective-january-15-2027). The third question is answered by running the same sessions with those rates, in the configuration `plain-strict-jan`.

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

The rule's interval keeps its promise at carry-over 0 and 0.4, at 5, 10 and 21 days. It holds about 85% to 90% when the carry-over is 0.7, so if days really are that alike the intervals are too narrow and a yes or no could be wrong more often than 5%. The plain t interval falls short as soon as there is carry-over. Resampling days falls short everywhere, so it is not used.

Intervals are 95% and two-sided.

## Many pairs

For the pair-by-pair table, every pair that traded is tested against zero with the same interval, and Holm's step-down procedure holds the chance of calling any pair a yes by luck at 0.05, counting only the pairs that traded. The pair's interval in the table is widened to the family level (the level is 1 minus 0.05 divided by the number of pairs). A pair is a yes if Holm rejects it and its estimate is positive, a no if its widened interval is below zero, and can't tell otherwise. Pair results need at least 10 days.

## How many days

Sessions are scheduled at 03:07, 09:07, 15:07, 21:07 UTC, each lasting 50 minutes: about 3 hours 20 minutes of market a day. With the tag in place from 27 December, 19 days of sessions fit before the fee change.

Each day's net bp is noisy because of how fast the edge could change from one day to the next, and that is not something the exploratory data can tell us: it comes from one stretch of one morning. The stretches above differ by 0.62 bp (standard deviation), which for a day of 20 such stretches would be 0.14 bp if stretches were independent, which they are not. So the power simulation fixes that and lets the day-to-day wander of the edge vary. Smallest true edge (in bp) that a run of this many days would show as a yes at least 80% of the time (1000 runs per cell; steps of a quarter of a basis point on a grid that includes the busy-day bias of the made-up world):

| day-to-day wander (bp) | 5 days | 10 days | 15 days | 19 days | 21 days |
| --- | --- | --- | --- | --- | --- |
| 0.25 | 0.70 | 0.45 | 0.45 | 0.45 | 0.45 |
| 0.5 | 1.15 | 0.65 | 0.65 | 0.65 | 0.65 |
| 1 | 1.80 | 1.30 | 1.05 | 1.05 | 1.05 |
| 2 | 3.61 | 2.61 | 2.11 | 1.86 | 1.86 |

If days wander by 1 bp, 19 days can show an edge of 1.05 bp and no less. With only 5 days the figure is 1.80 bp. If the real edge is -2.4 bp and the days wander by 1 bp, the share of runs ending in a no is: 5 days 93%, 10 days 99%, 15 days 99%, 19 days 100%, 21 days 100%.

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

where the scope sentence is: This is paper money on Binance.US from {first} to {last}, with the strict queue rule, a 100 millisecond delay, orders of 50 dollars, and making free of fees.

For the second question, a comparison A minus B is "A better" if its interval is above zero, "A worse" if below, "not distinguishable" otherwise. The third question reads the interval for `plain-strict-jan` the same way, and the pair table for it is Holm-corrected separately.

## Missing sessions, holidays, broken feeds, bugs found later

- **A session that does not run.** GitHub can skip or delay a scheduled run. Nothing is made up for it and no session is re-run. A day with fewer sessions counts with its smaller weight. A day with none is not a day.
- **Holidays.** 31 December and 1 January are in. So is the weekend. The study describes those weeks, not an average week, and says so.
- **A session that does not count.** A run file is left out of every number, and listed with the reason, if: the live-versus-replay check failed (the engine's result from the raw frames did not match the one produced live); it lasted under 45 minutes; the depth feed counted as lost for more than 10% of pair-time (a pair's feed counts as lost from a dropped connection until its next depth frame, and while no message at all has come from Binance.US for two seconds; a pair that is only quiet while others speak is not lost); it was made by other code than the tag; or it ended after the fee change. Nothing else is left out. A feed that dropped for a while and came back stays in, with the robot's quotes pulled while it was down.
- **Binance.com down.** The leader is then missing, `leader` and `brain` lose their input, and the engine says so in the run file. The primary question does not need it.
- **Lost trades.** Trade ids count up by one, so holes are counted per pair and published. They are not a reason to drop a session.
- **A bug found later.** Run files are never edited or replaced. If the engine is wrong, a fix goes under a new tag, and any result that depends on it is labelled as a separate run next to the original. A mistake in the statistics can be rerun on the stored run files, and both results are shown. The verdict on the record is the one the rule gave.
- **No second look at the answer.** Nobody reads the interval and then picks a different measure.

## What this cannot show

Paper fills do not move the market. The queue position is a guess, reported as a range of rules. One venue. Holiday weeks. The robot's own connection delays are not those of a person at home. Prices on the day of the fee change itself are outside the study.
