# Exploratory results

Everything here is development data. The recorder has run on one machine since 10:22 UTC on 25 December, which was Christmas Day in most of the world. This document uses the part of that tape in 123 full stretches of 10 minutes (20.5 hours), from 10:22 UTC on 25 December to 06:52 UTC on 26 December: 46,784,989 messages from Binance.US and Binance.com (634 per second). The code, the rule and this document were all written with these numbers in view, so none of it is a test. The confirmatory sessions are a different sample and have not started.

Each stretch is replayed as its own session with the engine, starting with nothing in hand. A result is the paper money earned after fees, after selling off what the robot holds as a taker, and with what it still holds at the end sold into the visible book, divided by the money it traded as a maker, in basis points (one basis point is a hundredth of a percent). USD, USDT and USDC count as the same dollar. The interval is the study's own (Student's t with a widening for carry-over from one unit to the next), with the 10-minute stretch as the unit. The study's unit is the day. Stretches from one day share one market, so these intervals are too narrow by an amount nobody can measure from this tape.

Charts: [exploratory-configurations.svg](exploratory-configurations.svg), [exploratory-markouts.svg](exploratory-markouts.svg). The commands that make every number are listed at the end.

## What makes money

Nothing did. Of the 90 configurations (5 strategies, 3 queue rules, 3 delays, 2 fee tables), 0 have a positive pooled result and 0 have an interval entirely above zero. 90 have an interval entirely below zero. The best of them is `leader-touch-10ms-free` at -2.02 (-2.20 to -1.84) bp, which is a loss, and it is the best of 90 looks, so the choosing flatters it.

The plain maker with the study's settings (strict queue rule, 100 ms delay, free making) made -2.44 (-2.71 to -2.18) bp on 49,362 fills. The same maker under the January 2027 fees made -18.50 (-19.45 to -17.55) bp. The most generous setting in the grid for the plain maker, with a 10 ms delay and the touch queue rule (nothing ahead of the order), made -2.05 (-2.24 to -1.86) bp.

![Result of every strategy and queue rule](exploratory-configurations.svg)

The chart shows the 100 ms delay. Dots are the pooled result and the lines are 95% intervals. The two panels have different scales: the free-making losses are small beside the January ones. Results in basis points of the money traded as a maker, with the 95% interval:

| strategy, queue rule | fills | free making | January fees |
| --- | --- | --- | --- |
| plain, strict | 49,362 | -2.44 (-2.71 to -2.18) | -18.50 (-19.45 to -17.55) |
| plain, pro rata | 55,804 | -2.39 (-2.64 to -2.14) | -19.83 (-20.75 to -18.90) |
| plain, touch | 98,475 | -2.20 (-2.39 to -2.00) | -23.87 (-24.63 to -23.10) |
| leader, strict | 43,644 | -2.49 (-2.73 to -2.24) | -19.22 (-20.30 to -18.14) |
| leader, pro rata | 48,157 | -2.46 (-2.69 to -2.22) | -20.26 (-21.29 to -19.23) |
| leader, touch | 82,772 | -2.22 (-2.39 to -2.04) | -24.38 (-25.19 to -23.57) |
| brain, strict | 44,531 | -2.39 (-2.66 to -2.11) | -18.47 (-19.48 to -17.45) |
| brain, pro rata | 50,277 | -2.35 (-2.60 to -2.10) | -20.10 (-21.11 to -19.09) |
| brain, touch | 88,283 | -2.22 (-2.41 to -2.03) | -24.09 (-24.95 to -23.24) |
| calm, strict | 47,164 | -2.40 (-2.65 to -2.15) | -17.00 (-18.00 to -15.99) |
| calm, pro rata | 52,301 | -2.32 (-2.55 to -2.10) | -18.29 (-19.20 to -17.38) |
| calm, touch | 90,607 | -2.18 (-2.34 to -2.02) | -22.27 (-23.05 to -21.49) |
| coin, strict | 47,005 | -2.43 (-2.72 to -2.14) | -18.32 (-19.31 to -17.33) |
| coin, pro rata | 52,827 | -2.39 (-2.66 to -2.11) | -19.94 (-20.93 to -18.94) |
| coin, touch | 92,852 | -2.25 (-2.47 to -2.02) | -24.01 (-24.84 to -23.19) |

### Delay

With free making and the strict rule, by delay of the order:

| strategy | 10 ms | 100 ms | 500 ms |
| --- | --- | --- | --- |
| plain | -2.28 (-2.54 to -2.02), 42,569 fills | -2.44 (-2.71 to -2.18), 49,362 fills | -2.63 (-2.96 to -2.30), 48,003 fills |
| leader | -2.30 (-2.56 to -2.04), 35,436 fills | -2.49 (-2.73 to -2.24), 43,644 fills | -2.74 (-3.07 to -2.42), 42,393 fills |
| brain | -2.23 (-2.50 to -1.96), 38,164 fills | -2.39 (-2.66 to -2.11), 44,531 fills | -2.65 (-2.96 to -2.34), 43,145 fills |
| calm | -2.21 (-2.44 to -1.98), 41,072 fills | -2.40 (-2.65 to -2.15), 47,164 fills | -2.54 (-2.81 to -2.27), 46,376 fills |
| coin | -2.28 (-2.54 to -2.02), 40,238 fills | -2.43 (-2.72 to -2.14), 47,005 fills | -2.61 (-2.97 to -2.26), 45,408 fills |

For the plain maker the result per dollar traded is -2.28 bp at 10 ms, -2.44 at 100 ms and -2.63 at 500 ms, on 42,569, 49,362 and 48,003 fills. 0 ms is left out of the grid on purpose. On BTCUSD alone over one session (`scripts/explore.py delay`, 3.0 hours) the plain maker has 2,426 fills at 0 ms and 6,308 at 100 ms:

| delay | strict: fills | strict: share by a price running through | strict: bp | touch: fills | touch: bp |
| --- | --- | --- | --- | --- | --- |
| 0 ms | 2,426 | 84% | -1.50 | 5,718 | -1.28 |
| 1 ms | 4,851 | 90% | -1.57 | 8,616 | -1.56 |
| 10 ms | 5,889 | 93% | -1.70 | 8,910 | -1.71 |
| 100 ms | 6,308 | 95% | -1.95 | 8,282 | -1.94 |

The fills jump between 0 ms and 1 ms and change little after 10 ms. The likely cause, which I have not traced fill by fill, is the order in which the recorder writes messages: at 0 ms a cancel takes effect at the time of the book message that shows the price move, which the recorder can write a few microseconds before the trade message of the trade the exchange matched first, so the order that was really filled is already gone. If that is right, at 0 ms the simulation loses exactly the fills that are picked off. No real account has 0 ms: the trade messages reach this recorder a median of 81 ms after the exchange's own time stamp (at least 75 ms, 8,660 trades at the start of one hour of tape). So a delay of 10 ms is the generous end of the grid.

## Where the loss comes from

| plain, strict, 100 ms | paper dollars traded as maker | sold off as taker | fees paid | net | still held at the end of the stretches |
| --- | --- | --- | --- | --- | --- |
| free making | 742,665 | 160,468 (21.6%) | 32.09 | -181.38 | 57,959 |
| January fees | 742,665 | 160,468 (21.6%) | 943.40 | -1,373.85 | 57,959 |

Of the 181.38 dollars the plain maker lost with free making, 32.09 (18%) was the taker fee on selling off and on closing the books. The rest is price moving against the fills and the half spread given up when selling off.

The markout of a fill is the move of the mid after it, in basis points, measured from the fill's own price and counted in the robot's favour. Averages over all fills, with 100 ms delay and free making:

| after the fill | plain, strict | plain, pro rata | plain, touch |
| --- | --- | --- | --- |
| 0.1 s | -0.85 | -0.87 | -0.49 |
| 1 s | -1.32 | -1.35 | -0.93 |
| 5 s | -1.41 | -1.44 | -1.01 |
| 30 s | -1.52 | -1.52 | -1.08 |
| 5 min | -1.62 | -1.41 | -0.95 |

![Average markout after a fill](exploratory-markouts.svg)

After the average fill of the plain maker (strict rule, 100 ms) the mid has moved 0.85 bp against it within 0.1 s and 1.32 bp within 1 s. After that it moves little more: 1.41 bp at 5 s, 1.62 bp at 5 minutes. Touch, which assumes nothing is ahead of the order, gets more fills and each one is a little less bad, but the markout is negative under all three rules at every horizon. The bars in the chart are 95% intervals over the stretches. The 5 minute column rests on fewer fills, because the last stretch has not yet run 5 minutes past its fills.

## Pair by pair

Plain, strict rule, 100 ms, free making. The unit is the stretch, so a pair needs at least two stretches with a fill to get an interval. Holm's correction is applied over the 35 pairs that qualify, with a family error rate of 5%, in both directions.

| pair | fills | fills by a price running through the order | paper dollars traded | stretches with a fill | result in bp (95% interval) | after Holm over the pairs |
| --- | --- | --- | --- | --- | --- | --- |
| DOGEUSD | 25 | 92% | 587 | 19 | +3.10 (-13.03 to +19.23) | can't tell |
| BNBUSD | 9 | 33% | 150 | 5 | +1.09 (-13.66 to +15.83) | can't tell |
| XLMUSD | 22 | 100% | 808 | 15 | -0.46 (-9.36 to +8.44) | can't tell |
| USDTUSD | 157 | 41% | 5,631 | 72 | -1.38 (-1.75 to -1.02) | below zero |
| BTCUSDT | 17,986 | 90% | 289,007 | 123 | -1.97 (-2.08 to -1.86) | below zero |
| USDCUSDT | 10 | 60% | 405 | 10 | -1.99 (-2.28 to -1.69) | below zero |
| ETHUSDT | 4,780 | 95% | 79,254 | 123 | -2.03 (-2.44 to -1.62) | below zero |
| BTCUSD | 16,322 | 96% | 222,965 | 123 | -2.05 (-2.22 to -1.87) | below zero |
| ZECUSDT | 1,499 | 81% | 17,867 | 122 | -2.92 (-5.12 to -0.72) | can't tell |
| XRPUSDT | 2,036 | 77% | 27,323 | 121 | -2.98 (-4.09 to -1.87) | below zero |
| ETHUSD | 1,778 | 98% | 21,151 | 121 | -3.00 (-4.39 to -1.61) | below zero |
| XRPUSD | 1,040 | 80% | 14,789 | 117 | -3.77 (-5.60 to -1.95) | below zero |
| SOLUSDT | 1,160 | 70% | 23,157 | 123 | -4.29 (-5.66 to -2.91) | below zero |
| ADAUSD | 191 | 91% | 6,210 | 83 | -4.30 (-7.42 to -1.18) | can't tell |
| SOLUSD | 511 | 66% | 8,891 | 105 | -4.32 (-7.27 to -1.37) | can't tell |
| HYPEUSD | 18 | 100% | 809 | 17 | -5.16 (-18.38 to +8.05) | can't tell |
| HBARUSDT | 155 | 94% | 2,858 | 63 | -5.50 (-9.75 to -1.24) | can't tell |
| PUMPUSDT | 808 | 98% | 5,870 | 104 | -6.65 (-10.14 to -3.16) | below zero |
| DASHUSDT | 8 | 100% | 165 | 7 | -6.98 (-38.32 to +24.35) | can't tell |
| ADAUSDT | 119 | 96% | 2,596 | 69 | -7.36 (-15.83 to +1.12) | can't tell |
| LTCUSDT | 97 | 78% | 2,815 | 58 | -7.93 (-12.35 to -3.51) | below zero |
| VETUSDT | 296 | 99% | 496 | 87 | -8.65 (-17.16 to -0.14) | can't tell |
| BNBUSDT | 10 | 60% | 202 | 7 | -9.02 (-13.30 to -4.73) | below zero |
| LINKUSD | 4 | 100% | 55 | 4 | -9.07 (-19.94 to +1.80) | can't tell |
| BTCUSDC | 92 | 96% | 2,371 | 45 | -9.22 (-16.90 to -1.54) | can't tell |
| HBARUSD | 30 | 100% | 1,174 | 20 | -9.27 (-19.82 to +1.28) | can't tell |
| DOGEUSDT | 64 | 84% | 1,907 | 44 | -9.64 (-17.09 to -2.19) | can't tell |
| ALGOUSDT | 32 | 100% | 462 | 25 | -10.47 (-27.68 to +6.74) | can't tell |
| XLMUSDT | 15 | 100% | 337 | 12 | -12.70 (-29.91 to +4.52) | can't tell |
| LINKUSDT | 27 | 100% | 601 | 22 | -12.78 (-21.70 to -3.86) | can't tell |
| SUIUSDT | 21 | 100% | 444 | 16 | -13.81 (-35.68 to +8.05) | can't tell |
| AVAXUSDT | 11 | 100% | 288 | 6 | -14.31 (-29.78 to +1.17) | can't tell |
| ZECUSD | 18 | 94% | 743 | 13 | -15.70 (-65.57 to +34.17) | can't tell |
| AVAXUSD | 4 | 75% | 151 | 4 | -18.78 (-34.15 to -3.41) | can't tell |
| SUIUSD | 6 | 17% | 75 | 3 | -24.08 (-27.16 to -21.00) | below zero |
| USDCUSD | 1 | 100% | 50 | 1 | too few fills | can't tell |

2 of 35 pairs have a positive point estimate. After correction, 0 are above zero and 13 are below. 1 pair had too few fills to be tested. A pair listed as "can't tell" is not a pair that makes money: with so few fills most intervals are too wide to say anything, and the pairs with a positive estimate have between 9 and 25 fills in 20.5 hours. A fill is one matched trade message, so an order that fills in small pieces counts several times. The study will leave out pairs that were filled on fewer than 8 days instead of testing them.

## Does the leader or the brain add anything

The two controls are only fair if they quote about as much as the brain does. `calm` quotes only while the mid has moved no more than a set number of basis points in the last 10 seconds, and `coin` quotes for a set share of ten-second blocks, drawn at random from a hash. The share of time with a quote out on this tape, strict rule, 100 ms, free making (`scripts/explore.py calibrate`, `docs/calm-calibration.json`):

| strategy | share of time a side has a quote out |
| --- | --- |
| calm, range at most 2 bp over 10 s | 36% |
| calm, range at most 5 bp over 10 s | 50% |
| calm, range at most 10 bp over 10 s | 52% |
| calm, range at most 20 bp over 10 s | 52% |
| calm, range at most 40 bp over 10 s | 52% |
| plain | 53% |
| brain | 48% |

The range threshold of 5 bp is the candidate closest to the brain's share, and `coin_share` is 0.91, the brain's share divided by the plain maker's. Both were set from this same tape, for the share of time only and not for the result. The study matrix (`sortaquant.runfile.matrix`) uses the same two values.

Same stretches, strict rule, 100 ms, free making. Each line is a paired difference over the stretches.

| strict queue rule, 100 ms, free making | difference in bp (95% interval) | after Holm over the four |
| --- | --- | --- |
| leader minus plain | -0.05 (-0.17 to +0.08) | can't tell |
| brain minus plain | +0.05 (-0.07 to +0.18) | can't tell |
| brain minus calm | +0.01 (-0.14 to +0.16) | can't tell |
| brain minus coin | +0.04 (-0.11 to +0.19) | can't tell |

The share of time each strategy had a quote out and the share of time the feed counted as stale:

| strategy | share of time a side has a quote out | share of time the depth feed was stale |
| --- | --- | --- |
| plain | 53% | 0.3% |
| leader | 51% | 0.3% |
| brain | 48% | 0.3% |
| calm | 50% | 0.3% |
| coin | 49% | 0.3% |

`leader` moves a quote when the leading price has gone past it, with a tolerance of 0 bp. That setting was fixed before this run and is the study's. It has 43,644 fills against 49,362 for `plain`, and its result per dollar traded is -2.49 (-2.73 to -2.24) bp against -2.44 (-2.71 to -2.18) bp for `plain`. The tolerances 0.5, 1 and 2 bp were run afterwards as a sensitivity check and are in the table below; none of them was chosen from.

| strict rule, 100 ms, free making | fills | new orders per second | result in bp (95% interval) | dollars still held at the ends of the stretches |
| --- | --- | --- | --- | --- |
| plain, the study's settings | 49,362 | 10 | -2.44 (-2.71 to -2.18) | 57,959 |
| plain, cap 300 dollars instead of 100 | 54,797 | 10 | -2.50 (-3.06 to -1.94) | 117,024 |
| plain, cap 1,000 dollars | 56,082 | 10 | -2.51 (-3.16 to -1.86) | 166,814 |
| plain, no limit on new orders | 106,937 | 53 | -2.43 (-2.61 to -2.25) | 69,437 |
| leader, tolerance 0 bp (the study's) | 43,644 | 10 | -2.49 (-2.73 to -2.24) | 56,522 |
| leader, tolerance 0.5 bp | 48,240 | 10 | -2.39 (-2.64 to -2.14) | 57,100 |
| leader, tolerance 1 bp | 49,093 | 10 | -2.38 (-2.63 to -2.14) | 56,856 |
| leader, tolerance 2 bp | 49,299 | 10 | -2.41 (-2.67 to -2.15) | 57,040 |

Moving the cap from 100 to 300 or 1,000 dollars changes how much the robot holds when a stretch ends, which is marked at the last mid price, so those rows partly measure the drift of a held position and are not new tests. The row without the order limit shows what the limit does to the plain maker. The brain's gates were all left switched off after its own tests (see `docs/brain-results.md`), so `brain` is `plain` after a warm-up of 60 seconds in each stretch, and the numbers say so: its difference from `plain` is zero within noise.

## What the plain maker is

The plain maker moves its quote whenever the best price moves, and it is held to Binance.US's limit of 100 new orders per 10 seconds and 200,000 per day, shared by all its pairs. Without the limit it would send 53 new orders a second on this tape, 37 per fill. With it, it sends 10 a second, 15 per fill. 91% of its fills are by a trade that printed through the order's price after the best price had moved away, inside the 100 ms the cancel takes to arrive. Those are quotes the robot was slow to move, and where the order sat in the queue matters little for them. A fill here is one matched trade message, so one order can fill in several pieces. So the result is about a robot that follows the touch, with orders of 50 dollars, a cap of 100 dollars (two same-side fills reach it, and then everything is sold off as a taker), and a 100 ms delay. It is not a result about makers who keep still, skew their quotes or hold more. The January numbers use the lowest volume tier and no BNB discount, which is the highest fee a new account would pay: the notice lists lower fees at higher volume, which this study does not model.

## Who this robot is

The result is about a slow, naive maker, and four facts about the tape and the robot say how slow.

* The tape is late. The trade messages reach this Mac a median of 83 ms after the exchange stamped them on Binance.US (158 ms at the 95th percentile, `docs/what-the-tape-says.md`). So the robot's view of the book is that old before it decides anything, and the order delay comes on top. 91% of its fills are by a trade that printed through the order's price. The 10 ms row of the delay table is therefore not a fast maker: it still sees prices that are 83 ms old.
* The leader cannot help by construction. On the tape the median pair is level with the leader (at most 3 ms behind at the median) and in one case in ten it is 16 to 99 ms behind. The robot needs 100 ms to cancel. A result of "no difference from plain" for `leader` says that a robot this slow cannot use a lead this short. It does not say the leader is useless.
* The fills are in few pairs. 70% of the plain maker's fills are in BTCUSDT and BTCUSD, which are one market quoted two ways, and 79% are in the top three pairs (BTCUSDT, BTCUSD, ETHUSDT). The pooled figure is -2.44 bp; without the Bitcoin pairs it is -3.35 bp and without the Bitcoin and Ethereum pairs -4.23 bp (`docs/concentration.json`). "All pairs together" mostly means Bitcoin, and the other pairs did worse, not better.
* A fill is a piece of a trade. The 49,362 fills are 28,554 bursts (fills of one pair and side less than a millisecond apart), and the average fill is 15.0 dollars on an order of 50. The account's order limit lets the robot send 19% of the new orders it would like to (9.9 a second against 53.3), so each pair is quoted part of the time, and which pair gets the orders depends on which of them asks first.

The stablecoin pairs (USDCUSD, USDCUSDT, USDTUSD) are the one class that stays free under the January fees. On this tape they had 168 fills and 6,086 dollars traded, and made -1.43 bp (-0.870 dollars) with the 2 bp taker fee of today. With no fee on selling off, which is the January schedule for them, the same fills come to -0.84 bp (-0.513 dollars; added back from the unwind volume, so approximate). That is too few fills to say anything, and far too small a part of the pooled number to show in it.

The January fee table in this document is the lowest volume tier. The Binance.US notice has lower rates at higher volume in a chart that was not transcribed here, so no sensitivity to those tiers was run. A real account trading what this robot trades would not stay at the lowest tier, so the January numbers are a ceiling on the fees and not a likely figure.

## How sure, and how much data

Every interval above uses 123 stretches, 20.5 hours in all, from one holiday. The study will use days, and its rule asks for at least 10 of them before it says anything but "can't tell". The plain maker's result per stretch ran from -10.2 to -1.1 bp, and 0 of 123 stretches were above zero. This tape cannot say how the result moves from one day to the next, so it cannot say how long the study needs. If the edge wanders from one day to the next by 1 bp, a run of 19 days would show an edge of 1.05 bp or more as a clear yes 80% of the time, and 5 days would need 2.05 bp (`docs/power.json`). The wander itself is not known.

Pairs differ most in how often they fill at all: the 10 busiest pairs hold 97% of the fills.

## Looking for mistakes that flatter the robot

### A market with a known answer

`scripts/theory_check.py` writes a tape in which the mid is a random walk and trades arrive at random at the best price on a random side, whatever the price does. In that market a quote at the best price earns the half spread on each fill, measured against the mid, and a trade that tells nothing about the price leaves the average markout equal to the half spread at every horizon. The arithmetic does not use the engine. The engine's markouts and its ledger are then compared with it. The ledger check is an identity: the engine's net at the mid must equal the spread capture of each fill against the mid on the tape, less fees, plus the inventory result (position times each change of the mid). Two more tapes put information in the trades: after each trade the mid moves one tick, or three, the way the trade went.

**no information, no delay, touch rule** (4 tapes of 120 minutes, 77,971 maker fills)

| after the fill | markout the arithmetic gives, bp | markout the engine gives, bp | difference |
| --- | --- | --- | --- |
| 0.1 s | +1.67 | +1.67 | -0.00 (standard error 0.00) |
| 1 s | +1.67 | +1.67 | -0.00 (standard error 0.01) |
| 5 s | +1.67 | +1.67 | +0.00 (standard error 0.01) |
| 30 s | +1.67 | +1.65 | -0.02 (standard error 0.03) |

Net at the mid, summed over the tapes: +73.98. Spread capture less fees: +74.60. Inventory result: -0.61. The largest gap between the net and the other two added up, on any tape: 4.8e-13.

**no information, no delay, strict rule** (4 tapes of 120 minutes, 60,686 maker fills)

| after the fill | markout the arithmetic gives, bp | markout the engine gives, bp | difference |
| --- | --- | --- | --- |
| 0.1 s | +1.67 | +1.67 | +0.00 (standard error 0.00) |
| 1 s | +1.67 | +1.67 | +0.00 (standard error 0.01) |
| 5 s | +1.67 | +1.67 | -0.00 (standard error 0.01) |
| 30 s | +1.67 | +1.62 | -0.05 (standard error 0.03) |

Net at the mid, summed over the tapes: +164.49. Spread capture less fees: +163.91. Inventory result: +0.58. The largest gap between the net and the other two added up, on any tape: 4.6e-13.

**a trade moves the mid one tick, no delay, strict rule** (4 tapes of 120 minutes, 57,475 maker fills)

| after the fill | markout the arithmetic gives, bp | markout the engine gives, bp | difference |
| --- | --- | --- | --- |
| 0.1 s | +0.84 | +0.83 | -0.00 (standard error 0.00) |
| 1 s | +0.84 | +0.83 | -0.00 (standard error 0.01) |
| 5 s | +0.84 | +0.81 | -0.03 (standard error 0.02) |
| 30 s | +0.84 | +0.82 | -0.01 (standard error 0.05) |

Net at the mid, summed over the tapes: +5.45. Spread capture less fees: +146.20. Inventory result: -140.75. The largest gap between the net and the other two added up, on any tape: 2.7e-13.

**a trade moves the mid three ticks, no delay, strict rule** (4 tapes of 120 minutes, 57,560 maker fills)

| after the fill | markout the arithmetic gives, bp | markout the engine gives, bp | difference |
| --- | --- | --- | --- |
| 0.1 s | -0.83 | -0.83 | -0.00 (standard error 0.01) |
| 1 s | -0.83 | -0.84 | -0.01 (standard error 0.02) |
| 5 s | -0.83 | -0.90 | -0.07 (standard error 0.04) |
| 30 s | -0.83 | -0.85 | -0.02 (standard error 0.11) |

Net at the mid, summed over the tapes: -271.51. Spread capture less fees: +144.20. Inventory result: -415.71. The largest gap between the net and the other two added up, on any tape: 7.4e-13.

**no information, 100 ms delay, strict rule** (4 tapes of 120 minutes, 50,440 maker fills)

| after the fill | markout the arithmetic gives, bp | markout the engine gives, bp | difference |
| --- | --- | --- | --- |
| 0.1 s | +1.67 | +1.51 | -0.16 (standard error 0.00) |
| 1 s | +1.67 | +1.51 | -0.16 (standard error 0.01) |
| 5 s | +1.67 | +1.51 | -0.16 (standard error 0.01) |
| 30 s | +1.67 | +1.50 | -0.17 (standard error 0.04) |

Net at the mid, summed over the tapes: +110.50. Spread capture less fees: +110.45. Inventory result: +0.05. The largest gap between the net and the other two added up, on any tape: 3.0e-13.

**no information, no delay, strict rule, January fees** (4 tapes of 120 minutes, 60,686 maker fills)

| after the fill | markout the arithmetic gives, bp | markout the engine gives, bp | difference |
| --- | --- | --- | --- |
| 0.1 s | +1.67 | +1.67 | +0.00 (standard error 0.00) |
| 1 s | +1.67 | +1.67 | +0.00 (standard error 0.01) |
| 5 s | +1.67 | +1.67 | -0.00 (standard error 0.01) |
| 30 s | +1.67 | +1.62 | -0.05 (standard error 0.03) |

Net at the mid, summed over the tapes: -7,908.36. Spread capture less fees: -7,908.94. Inventory result: +0.58. The largest gap between the net and the other two added up, on any tape: 3.0e-13.

With a 100 ms delay the engine's markouts are 0.16 bp below the arithmetic, which assumes no delay. The strategy asks to move a quote and the old order stays live for 100 ms, so a move of the price can fill it. The ledger identity still holds with the delay.

### Twenty fills followed through the raw tape

`scripts/audit_fills.py` draws 20 maker fills at random (seed 20261225) from the headline configuration over the whole tape. For each it reads the raw lines of the pair and checks, without engine code, that there was a trade of the right side, at or through the order's price, big enough, at the fill's receive time; that the order's price was the best price on its side in the minute before; and that the mid the raw book shows 0.1, 1 and 5 seconds later gives the markout the engine reports (to within 0.5 bp). 20 of 20 passed. In 20 of the 20 the trade printed at a different price from the order's, always on the order's side of it: a price that ran through the quote. The median age of the last book message at a fill was 0 ms and the oldest was 116 ms.

| pair | time (UTC) | the fill | the trade on the tape | price last best | last book message | markout at 1 s: engine / mine, bp | all checks |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BTCUSDT | 10:25:50 | sell 0.00037 at 50484.5 | 0.00037 at 50488.4 | 13 ms before | 0 ms | -0.19 / -0.19 | yes |
| ETHUSD | 12:10:58 | sell 0.0007 at 1612.81 | 0.0007 at 1612.82 | 78 ms before | 78 ms | +0.28 / +0.28 | yes |
| BTCUSD | 12:23:54 | buy 0.00025 at 50250.1 | 0.00025 at 50250.1 | 214 ms before | 0 ms | +0.28 / +0.28 | yes |
| BTCUSDT | 12:30:47 | buy 0.00037 at 50384.5 | 0.00037 at 50384.2 | 4 ms before | 0 ms | -1.36 / -1.36 | yes |
| BTCUSDT | 14:28:13 | sell 0.00037 at 49650.6 | 0.00037 at 49650.7 | 0 ms before | 0 ms | -0.43 / -0.43 | yes |
| BTCUSDT | 14:30:56 | sell 4e-05 at 49650.7 | 4e-05 at 49651.7 | 0 ms before | 0 ms | -2.15 / -2.14 | yes |
| BTCUSD | 15:58:00 | sell 4e-05 at 49362.2 | 4e-05 at 49363.4 | 200 ms before | 0 ms | -2.86 / -2.86 | yes |
| BTCUSD | 16:19:31 | buy 0.00038 at 49460.4 | 0.00038 at 49460.2 | 0 ms before | 0 ms | -1.86 / -1.86 | yes |
| BTCUSDT | 16:16:32 | buy 0.00037 at 49466.7 | 0.00037 at 49466.7 | 0 ms before | 0 ms | -1.90 / -1.90 | yes |
| BTCUSDT | 17:30:03 | sell 0.00027 at 49431.9 | 0.00037 at 49431.9 | 116 ms before | 7 ms | -0.85 / -0.85 | yes |
| BTCUSDT | 18:48:18 | sell 0.00037 at 49455.2 | 0.00037 at 49455.2 | 225 ms before | 0 ms | -0.70 / -0.70 | yes |
| ETHUSDT | 20:27:25 | buy 0.0096 at 1576.61 | 0.0096 at 1576.6 | 27 ms before | 0 ms | -0.73 / -0.73 | yes |
| XRPUSDT | 21:02:10 | buy 2.4 at 0.8129 | 2.4 at 0.8128 | 0 ms before | 0 ms | +0.62 / +0.62 | yes |
| BTCUSD | 21:31:07 | sell 0.00038 at 49667.8 | 0.00038 at 49669.5 | 70 ms before | 4 ms | -1.33 / -1.33 | yes |
| BTCUSDT | 22:09:51 | sell 0.00025 at 50202.6 | 0.00037 at 50202.9 | 38 ms before | 5 ms | -1.59 / -1.59 | yes |
| BTCUSDT | 01:55:28 | sell 0.00037 at 50036.7 | 0.00037 at 50036.8 | 8 ms before | 4 ms | -0.52 / -0.52 | yes |
| XRPUSD | 01:59:28 | sell 12.8 at 0.8171 | 12.8 at 0.8172 | 5 ms before | 0 ms | -3.67 / -3.67 | yes |
| BTCUSD | 03:05:31 | sell 0.00038 at 49564.7 | 0.00038 at 49565.2 | 51 ms before | 0 ms | -1.21 / -1.21 | yes |
| ETHUSD | 03:13:23 | buy 0.0067 at 1568.98 | 0.0067 at 1568.92 | 7 ms before | 7 ms | -2.26 / -2.26 | yes |
| BTCUSD | 06:33:16 | buy 0.00038 at 48948.3 | 0.00038 at 48948.3 | 116 ms before | 116 ms | -0.90 / -0.90 | yes |

### Other places a flattering mistake could hide

* A price from the future: the markout at each horizon is taken from the book as it stood at that moment, before the event that pushed the clock past it. The 20 fills above recompute it from the raw tape and agree.
* A mid that moves with the robot's own fill: in `engine/src/engine.rs` a pair's book is changed in three places, when a depth frame arrives, when a bookTicker arrives and when the feed drops. A fill changes the position and the cash and nothing else, so there is no path from a fill to the mid.
* Missing unwinding costs: unwinds are taker orders at the far side of the visible book, level by level, with the taker fee, and positions left at the end of a stretch are valued the same way (`closing_value`), not at the mid. The table of where the loss comes from shows the share sold off and the fees.
* Stale books: the first version of the engine pulled a pair's quotes when no depth frame of that pair had come for two seconds. Binance sends a depth frame only when the book changes, so on the raw tape the depth feed of a pair was silent for more than two seconds for 21% of the time for the median pair and 77% for the quietest (1230 minutes of tape, `scripts/feed_gaps.py`). On the first 17 stretches that rule marked 14.9% of pair time as stale and took quiet pairs out of the market for that long. The study's own rule drops a session with more than 10% of pair time lost, so it would have dropped most sessions. The engine now counts a pair as stale only after a dropped connection (until its next depth frame) or while no Binance.US message of any pair has come for two seconds. Over all 123 stretches 0.27% of pair time is stale. On the first 17 stretches the plain maker had 18,984 fills and -2.443 bp before the change (`docs/before-stale-fix.json`) and has 7,486 fills and -2.394 bp after it, so the headline number hardly moved. The drop in fills is not the stale rule: the account's order limit, added after that file was made, throttles the robot now. What the stale rule would have changed is which sessions the study keeps.
* Fills that could not happen: a fill needs a recorded trade at or through the price, after the order went live and, under the strict rule, after the queue ahead was used up. The engine's tests break each of those rules once and fail.

What the checks do not cover: queue position, which nobody can know. The strict and touch rules bound it, and the sign of the result is the same under both. Cancels ahead of an order cannot be seen on the tape, so the strict rule lets the size ahead fall only through trades at the price, and cuts it to what the book shows whenever the book shows less. A book that flickers to a smaller size pulls an order forward for good, so on a thin pair strict can give more fills than a rule that looks at trades only.

## What this says, and what it does not

On this tape a small passive maker on Binance.US lost money under every strategy, queue rule and delay in the grid, a little with free making and a lot under January's fees. The leader changed the result by -0.05 (-0.17 to +0.08) bp per dollar traded against `plain`, the brain was the plain maker, and the volatility rule and the random control are in the comparison table. None of this is a result about the days the study will measure: it is one holiday, the intervals are too narrow, and I chose the controls' settings from the same tape for their share of time.

## Commands

    uv run python scripts/explore.py calibrate --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks 123
    uv run python scripts/explore.py run --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks 123 --part 0/4 --out part0.json   (and 1/4, 2/4, 3/4)
    uv run python scripts/explore.py merge part0.json part1.json part2.json part3.json
    uv run python scripts/explore.py sensitivity --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks 123
    uv run python scripts/explore.py delay --us 'tape/binance_us/20261225/1[2-4]-*.gz' --com 'tape/binance_com/20261225/1[2-4]-*.gz'
    uv run python scripts/theory_check.py
    uv run python scripts/audit_fills.py --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz'
    uv run python scripts/feed_gaps.py --us 'tape/binance_us/*/*.gz' --minutes 1230
    uv run python scripts/power.py
    uv run python scripts/concentration.py
    uv run python scripts/tape_notes.py FOLDER_WITH_THREE_HOURS_OF_TAPE   (writes docs/what-the-tape-says.md and docs/tape-notes.json)
    uv run python scripts/coverage_wander.py
    uv run python scripts/make_site_record.py --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks 123
    uv run python scripts/render_exploratory.py
