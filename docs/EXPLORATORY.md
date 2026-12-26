# Exploratory results

Everything here is development data. The recorder has run on one machine since 10:22 UTC on 25 December, which was Christmas Day in most of the world. This document uses the part of that tape in 99 full stretches of 10 minutes (16.5 hours), from 10:22 UTC on 25 December to 02:52 UTC on 26 December: 38,231,499 messages from Binance.US and Binance.com (644 per second). The code, the rule and this document were all written with these numbers in view, so none of it is a test. The confirmatory sessions are a different sample and have not started.

Each stretch is replayed as its own session with the engine, starting with nothing in hand. A result is the paper money earned after fees, after selling off what the robot holds as a taker, and with what it still holds at the end sold into the visible book, divided by the money it traded as a maker, in basis points (one basis point is a hundredth of a percent). USD, USDT and USDC count as the same dollar. The interval is the study's own (Student's t with a widening for carry-over from one unit to the next), with the 10-minute stretch as the unit. The study's unit is the day. Stretches from one day share one market, so these intervals are too narrow by an amount nobody can measure from this tape.

Charts: [exploratory-configurations.svg](exploratory-configurations.svg), [exploratory-markouts.svg](exploratory-markouts.svg). The commands that make every number are listed at the end.

## What makes money

Nothing did. Of the 90 configurations (5 strategies, 3 queue rules, 3 delays, 2 fee tables), 0 have a positive pooled result and 0 have an interval entirely above zero. 90 have an interval entirely below zero. The best of them is `leader-touch-0ms-free` at -1.31 (-1.92 to -0.69) bp, which is a loss, and it is the best of 90 looks, so the choosing flatters it.

The plain maker with the study's settings (strict queue rule, 100 ms delay, free making) made -2.39 (-2.58 to -2.21) bp on 88,672 fills. The same maker under the January 2027 fees made -16.81 (-17.70 to -15.93) bp. The most generous setting in the grid for the plain maker, with no delay at all and the touch queue rule (nothing ahead of the order), made -1.49 (-1.59 to -1.38) bp.

![Result of every strategy and queue rule](exploratory-configurations.svg)

The chart shows the 100 ms delay. Dots are the pooled result and the lines are 95% intervals. The two panels have different scales: the free-making losses are small beside the January ones. Results in basis points of the money traded as a maker, with the 95% interval:

| strategy, queue rule | fills | free making | January fees |
| --- | --- | --- | --- |
| plain, strict | 88,672 | -2.39 (-2.58 to -2.21) | -16.81 (-17.70 to -15.93) |
| plain, pro rata | 99,494 | -2.34 (-2.51 to -2.17) | -18.09 (-18.90 to -17.28) |
| plain, touch | 161,119 | -2.20 (-2.33 to -2.06) | -22.13 (-22.95 to -21.31) |
| leader, strict | 8,309 | -4.70 (-5.90 to -3.50) | -60.81 (-66.50 to -55.12) |
| leader, pro rata | 9,199 | -4.60 (-5.87 to -3.34) | -59.78 (-65.14 to -54.41) |
| leader, touch | 25,170 | -3.10 (-3.81 to -2.38) | -50.55 (-53.83 to -47.26) |
| brain, strict | 79,916 | -2.37 (-2.56 to -2.18) | -16.96 (-17.83 to -16.08) |
| brain, pro rata | 89,475 | -2.33 (-2.52 to -2.15) | -18.06 (-18.86 to -17.27) |
| brain, touch | 144,867 | -2.18 (-2.32 to -2.04) | -22.24 (-23.13 to -21.35) |
| calm, strict | 78,312 | -2.32 (-2.49 to -2.15) | -15.98 (-16.80 to -15.15) |
| calm, pro rata | 87,010 | -2.28 (-2.43 to -2.13) | -17.10 (-17.85 to -16.35) |
| calm, touch | 139,726 | -2.14 (-2.26 to -2.02) | -21.21 (-22.06 to -20.36) |
| coin, strict | 79,393 | -2.42 (-2.62 to -2.22) | -16.99 (-17.93 to -16.06) |
| coin, pro rata | 88,630 | -2.35 (-2.53 to -2.16) | -18.01 (-18.87 to -17.15) |
| coin, touch | 144,796 | -2.21 (-2.35 to -2.08) | -22.41 (-23.27 to -21.56) |

### Delay

With free making and the strict rule, by delay of the order:

| strategy | 0 ms | 100 ms | 500 ms |
| --- | --- | --- | --- |
| plain | -1.66 (-1.83 to -1.49), 41,008 fills | -2.39 (-2.58 to -2.21), 88,672 fills | -2.59 (-2.80 to -2.37), 73,082 fills |
| leader | -2.36 (-4.33 to -0.40), 1,770 fills | -4.70 (-5.90 to -3.50), 8,309 fills | -5.07 (-6.48 to -3.67), 8,815 fills |
| brain | -1.71 (-1.88 to -1.53), 36,906 fills | -2.37 (-2.56 to -2.18), 79,916 fills | -2.56 (-2.79 to -2.33), 65,782 fills |
| calm | -1.71 (-1.90 to -1.52), 35,898 fills | -2.32 (-2.49 to -2.15), 78,312 fills | -2.50 (-2.70 to -2.30), 67,277 fills |
| coin | -1.69 (-1.89 to -1.49), 36,271 fills | -2.42 (-2.62 to -2.22), 79,393 fills | -2.57 (-2.78 to -2.35), 65,541 fills |

For the plain maker the result per dollar traded falls with each step of delay (-1.66, -2.39, -2.59 bp), while the number of fills rises from 41,008 at no delay to 88,672 at 100 ms and falls to 73,082 at 500 ms. In the made-up market below, a 100 ms delay removed fills (60,686 to 50,440). On the real tape a delay added fills, and I have not traced why. One guess, untested: an order that is being moved stays live until the cancel lands, so a price that runs through it fills the old order, and those fills are the ones the price then keeps moving away from.

## Where the loss comes from

| plain, strict, 100 ms | paper dollars traded as maker | sold off as taker | fees paid | net | still held at the end of the stretches |
| --- | --- | --- | --- | --- | --- |
| free making | 1,371,261 | 305,508 (22.3%) | 61.10 | -328.33 | 55,627 |
| January fees | 1,371,261 | 305,508 (22.3%) | 1,755.17 | -2,305.72 | 55,627 |

Of the 328.33 dollars the plain maker lost with free making, 61.10 (19%) was the taker fee on selling off and on closing the books. The rest is price moving against the fills and the half spread given up when selling off.

The markout of a fill is the move of the mid after it, in basis points, measured from the fill's own price and counted in the robot's favour. Averages over all fills, with 100 ms delay and free making:

| after the fill | plain, strict | plain, pro rata | plain, touch |
| --- | --- | --- | --- |
| 0.1 s | -0.82 | -0.84 | -0.54 |
| 1 s | -1.33 | -1.35 | -1.01 |
| 5 s | -1.41 | -1.45 | -1.10 |
| 30 s | -1.43 | -1.45 | -1.14 |
| 5 min | -1.54 | -1.48 | -1.06 |

![Average markout after a fill](exploratory-markouts.svg)

After the average fill of the plain maker (strict rule, 100 ms) the mid has moved 0.82 bp against it within 0.1 s and 1.33 bp within 1 s. After that it moves little more: 1.41 bp at 5 s, 1.54 bp at 5 minutes. Touch, which assumes nothing is ahead of the order, gets more fills and each one is a little less bad, but the markout is negative under all three rules at every horizon. The bars in the chart are 95% intervals over the stretches. The 5 minute column rests on fewer fills, because the last stretch has not yet run 5 minutes past its fills.

## Pair by pair

Plain, strict rule, 100 ms, free making. The unit is the stretch, so a pair needs at least two stretches with a fill to get an interval. Holm's correction is applied over the 35 pairs that qualify, with a family error rate of 5%, in both directions.

| pair | fills | paper dollars traded | stretches with a fill | result in bp (95% interval) | after Holm over the pairs |
| --- | --- | --- | --- | --- | --- |
| DASHUSDT | 11 | 223 | 9 | +6.58 (-27.01 to +40.16) | can't tell |
| LINKUSD | 25 | 623 | 15 | +2.39 (-5.55 to +10.32) | can't tell |
| BNBUSD | 21 | 541 | 13 | +1.07 (-8.87 to +11.02) | can't tell |
| USDTUSD | 190 | 6,165 | 68 | -1.61 (-1.89 to -1.32) | below zero |
| ZECUSD | 47 | 1,590 | 19 | -1.82 (-21.06 to +17.43) | can't tell |
| BTCUSDT | 31,940 | 533,530 | 99 | -1.99 (-2.07 to -1.90) | below zero |
| BTCUSD | 29,423 | 423,318 | 99 | -2.02 (-2.13 to -1.91) | below zero |
| USDCUSDT | 11 | 454 | 10 | -2.25 (-2.95 to -1.54) | below zero |
| ETHUSDT | 9,641 | 159,835 | 99 | -2.27 (-2.49 to -2.04) | below zero |
| XRPUSDT | 3,562 | 48,081 | 98 | -2.77 (-3.52 to -2.02) | below zero |
| XRPUSD | 1,818 | 26,571 | 96 | -2.82 (-3.96 to -1.68) | below zero |
| ETHUSD | 3,098 | 36,633 | 97 | -3.02 (-3.87 to -2.17) | below zero |
| ADAUSD | 412 | 13,216 | 86 | -3.85 (-5.58 to -2.12) | below zero |
| SOLUSD | 1,022 | 16,970 | 91 | -3.89 (-5.36 to -2.42) | below zero |
| SOLUSDT | 1,964 | 35,673 | 99 | -4.04 (-4.90 to -3.17) | below zero |
| XLMUSD | 31 | 968 | 21 | -4.13 (-12.93 to +4.67) | can't tell |
| AVAXUSDT | 15 | 424 | 7 | -4.81 (-12.97 to +3.35) | can't tell |
| XLMUSDT | 14 | 385 | 11 | -4.88 (-17.60 to +7.83) | can't tell |
| ZECUSDT | 2,488 | 29,521 | 99 | -4.89 (-6.66 to -3.13) | below zero |
| VETUSDT | 633 | 1,027 | 83 | -5.10 (-11.35 to +1.15) | can't tell |
| PUMPUSDT | 1,287 | 9,357 | 88 | -5.41 (-8.09 to -2.73) | below zero |
| BNBUSDT | 9 | 256 | 7 | -5.44 (-11.02 to +0.13) | can't tell |
| AVAXUSD | 11 | 460 | 8 | -5.68 (-18.08 to +6.72) | can't tell |
| ADAUSDT | 168 | 3,831 | 69 | -6.04 (-11.52 to -0.57) | can't tell |
| HBARUSDT | 164 | 3,518 | 59 | -6.14 (-9.65 to -2.63) | below zero |
| LTCUSDT | 126 | 3,766 | 59 | -7.13 (-10.64 to -3.61) | below zero |
| DOGEUSDT | 103 | 2,954 | 52 | -7.52 (-12.51 to -2.52) | can't tell |
| HBARUSD | 36 | 1,265 | 21 | -7.57 (-13.06 to -2.09) | can't tell |
| DOGEUSD | 93 | 2,340 | 43 | -7.85 (-16.45 to +0.75) | can't tell |
| HYPEUSD | 41 | 1,836 | 31 | -8.41 (-16.25 to -0.56) | can't tell |
| ALGOUSDT | 31 | 413 | 21 | -10.74 (-30.08 to +8.59) | can't tell |
| BTCUSDC | 127 | 3,378 | 49 | -10.76 (-16.39 to -5.13) | below zero |
| LINKUSDT | 59 | 1,107 | 40 | -11.29 (-17.06 to -5.52) | below zero |
| SUIUSD | 10 | 157 | 6 | -13.52 (-33.81 to +6.78) | can't tell |
| SUIUSDT | 39 | 776 | 27 | -13.70 (-26.08 to -1.32) | can't tell |
| USDCUSD | 2 | 100 | 1 | too few fills | can't tell |

3 of 35 pairs have a positive point estimate. After correction, 0 are above zero and 17 are below. 1 pair had too few fills to be tested. A pair listed as "can't tell" is not a pair that makes money: with so few fills most intervals are too wide to say anything, and the pairs with a positive estimate have between 11 and 25 fills in 16.5 hours.

## Does the leader or the brain add anything

The two controls are only fair if they quote about as much as the brain does. `calm` quotes only while the mid has moved no more than a set number of basis points in the last 10 seconds, and `coin` quotes for a set share of ten-second blocks, drawn at random from a hash. The share of time with a quote out on this tape, strict rule, 100 ms, free making (`scripts/explore.py calibrate`, `docs/calm-calibration.json`):

| strategy | share of time a side has a quote out |
| --- | --- |
| calm, range at most 2 bp over 10 s | 39% |
| calm, range at most 5 bp over 10 s | 64% |
| calm, range at most 10 bp over 10 s | 78% |
| calm, range at most 20 bp over 10 s | 84% |
| calm, range at most 40 bp over 10 s | 85% |
| plain | 87% |
| brain | 78% |

The range threshold of 10 bp is the candidate closest to the brain's share, and `coin_share` is 0.9, the brain's share divided by the plain maker's. Both were set from this same tape, for the share of time only and not for the result. The study matrix (`sortaquant.runfile.matrix`) uses the same two values.

Same stretches, strict rule, 100 ms, free making. Each line is a paired difference over the stretches.

| strict queue rule, 100 ms, free making | difference in bp (95% interval) | better by more than noise |
| --- | --- | --- |
| leader minus plain | -2.30 (-3.35 to -1.26) | no |
| brain minus plain | +0.02 (-0.07 to +0.11) | can't tell |
| brain minus calm | -0.05 (-0.15 to +0.05) | can't tell |
| brain minus coin | +0.05 (-0.07 to +0.16) | can't tell |

The share of time each strategy had a quote out and the share of time the feed counted as stale:

| strategy | share of time a side has a quote out | share of time the depth feed was stale |
| --- | --- | --- |
| plain | 87% | 0.3% |
| leader | 88% | 0.3% |
| brain | 78% | 0.3% |
| calm | 78% | 0.3% |
| coin | 78% | 0.3% |

`leader` quotes about as often as `plain` but gets 11 times fewer fills. Its result per dollar traded is worse (-4.70 (-5.90 to -3.50) bp against -2.39 (-2.58 to -2.21) bp for `plain`). The brain's gates were all left switched off after its own tests (see `docs/brain-results.md`), so `brain` is `plain` after a warm-up of 60 seconds in each stretch, and the numbers say so: its difference from `plain` is zero within noise.

## How sure, and how much data

Every interval above uses 99 stretches, 16.5 hours in all, from one holiday. The study will use days, and its rule asks for at least 10 of them before it says anything but "can't tell". The plain maker's result per stretch ran from -6.3 to -1.5 bp, and 0 of 99 stretches were above zero. This tape cannot say how the result moves from one day to the next, so it cannot say how long the study needs. If the edge wanders from one day to the next by 1 bp, a run of 19 days would show an edge of 1.05 bp or more as a clear yes 80% of the time, and 5 days would need 1.80 bp (`docs/power.json`). The wander itself is not known.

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

`scripts/audit_fills.py` draws 20 maker fills at random (seed 20261225) from the headline configuration over the whole tape. For each it reads the raw lines of the pair and checks, without engine code, that there was a trade of the right side, at or through the order's price, big enough, at the fill's receive time; that the order's price was the best price on its side in the minute before; and that the mid the raw book shows 0.1, 1 and 5 seconds later gives the markout the engine reports (to within 0.5 bp). 20 of 20 passed. In 18 of the 20 the trade printed at a different price from the order's, always on the order's side of it: a price that ran through the quote. The median age of the last book message at a fill was 0 ms and the oldest was 149 ms.

| pair | time (UTC) | the fill | the trade on the tape | price last best | last book message | markout at 1 s: engine / mine, bp | all checks |
| --- | --- | --- | --- | --- | --- | --- | --- |
| BTCUSDT | 10:25:10 | buy 0.00037 at 50442.8 | 0.00037 at 50441.6 | 8 ms before | 0 ms | -1.15 / -1.15 | yes |
| BTCUSDT | 11:39:07 | sell 0.00025 at 50231.1 | 0.00037 at 50231.3 | 149 ms before | 149 ms | -0.01 / -0.01 | yes |
| BTCUSDT | 11:57:16 | buy 0.00037 at 50371.5 | 0.00037 at 50371.4 | 12 ms before | 0 ms | -1.24 / -1.24 | yes |
| BTCUSDT | 12:01:37 | sell 0.00037 at 50347.2 | 0.00037 at 50347.4 | 14 ms before | 8 ms | -0.05 / -0.05 | yes |
| BTCUSD | 13:32:15 | buy 0.00038 at 49574.6 | 0.00038 at 49574.6 | 134 ms before | 134 ms | +0.45 / +0.45 | yes |
| ETHUSD | 13:22:35 | buy 0.0067 at 1586.05 | 0.0067 at 1586.02 | 0 ms before | 0 ms | -1.73 / -1.73 | yes |
| BTCUSDT | 13:57:17 | buy 0.00037 at 49766.7 | 0.00037 at 49766.4 | 6 ms before | 0 ms | -0.63 / -0.63 | yes |
| ETHUSDT | 14:36:30 | buy 0.0112 at 1578.4 | 0.0112 at 1578.4 | 4 ms before | 4 ms | -0.82 / -0.82 | yes |
| ADAUSD | 14:45:58 | sell 384.4 at 0.13004 | 423.1 at 0.13006 | 7 ms before | 0 ms | -3.46 / -3.46 | yes |
| BTCUSD | 14:55:29 | buy 4e-05 at 49541.5 | 4e-05 at 49539.8 | 45 ms before | 2 ms | -0.46 / -0.46 | yes |
| BTCUSD | 15:45:14 | buy 0.00038 at 49189.7 | 0.00038 at 49189 | 0 ms before | 0 ms | -0.84 / -0.84 | yes |
| BTCUSDT | 16:43:30 | buy 0.00037 at 49391.2 | 0.00037 at 49390.9 | 182 ms before | 2 ms | -0.96 / -0.96 | yes |
| BTCUSDT | 18:17:03 | buy 0.00023 at 49417.7 | 0.00037 at 49415.9 | 127 ms before | 0 ms | -1.14 / -1.14 | yes |
| XRPUSD | 18:47:31 | buy 20.7 at 0.8137 | 1190.9 at 0.8136 | 0 ms before | 0 ms | -1.84 / -1.84 | yes |
| BTCUSD | 19:34:48 | buy 0.00037 at 49514.3 | 0.00037 at 49513.2 | 129 ms before | 0 ms | -1.12 / -1.12 | yes |
| PUMPUSDT | 21:04:47 | buy 562 at 0.0031257 | 562 at 0.0031256 | 11 ms before | 0 ms | -3.36 / -3.36 | yes |
| BTCUSD | 23:23:15 | buy 0.00016 at 49842.1 | 0.00038 at 49842.1 | 0 ms before | 0 ms | -0.61 / -0.61 | yes |
| BTCUSDT | 23:41:47 | sell 0.00037 at 49901.1 | 0.00037 at 49901.2 | 11 ms before | 11 ms | -0.78 / -0.78 | yes |
| BTCUSDT | 01:08:46 | sell 0.00026 at 49818.8 | 0.01003 at 49823.4 | 74 ms before | 9 ms | -0.50 / -0.50 | yes |
| BTCUSDT | 01:32:11 | sell 3e-05 at 50047.1 | 3e-05 at 50047.4 | 90 ms before | 0 ms | -0.72 / -0.72 | yes |

### Other places a flattering mistake could hide

* A price from the future: the markout at each horizon is taken from the book as it stood at that moment, before the event that pushed the clock past it. The 20 fills above recompute it from the raw tape and agree.
* A mid that moves with the robot's own fill: in `engine/src/engine.rs` a pair's book is changed in three places, when a depth frame arrives, when a bookTicker arrives and when the feed drops. A fill changes the position and the cash and nothing else, so there is no path from a fill to the mid.
* Missing unwinding costs: unwinds are taker orders at the far side of the visible book, level by level, with the taker fee, and positions left at the end of a stretch are valued the same way (`closing_value`), not at the mid. The table of where the loss comes from shows the share sold off and the fees.
* Stale books: the first version of the engine pulled a pair's quotes when no depth frame of that pair had come for two seconds. Binance sends a depth frame only when the book changes, so on the raw tape the depth feed of a pair was silent for more than two seconds for 20% of the time for the median pair and 76% for the quietest (990 minutes of tape, `scripts/feed_gaps.py`). On the first 17 stretches that rule marked 14.9% of pair time as stale and took quiet pairs out of the market for that long. The study's own rule drops a session with more than 10% of pair time lost, so it would have dropped most sessions. The engine now counts a pair as stale only after a dropped connection (until its next depth frame) or while no Binance.US message of any pair has come for two seconds. Over all 99 stretches 0.26% of pair time is stale. On the first 17 stretches the plain maker had 18,984 fills and -2.443 bp before the change (`docs/before-stale-fix.json`) and has 19,077 fills and -2.442 bp after it, so the headline number hardly moved. What it would have changed is which sessions the study keeps.
* Fills that could not happen: a fill needs a recorded trade at or through the price, after the order went live and, under the strict rule, after the queue ahead was used up. The engine's tests break each of those rules once and fail.

What the checks do not cover: queue position, which nobody can know. The strict and touch rules bound it, and the sign of the result is the same under both. Cancels ahead of an order cannot be seen on the tape, so the strict rule moves the order forward only on trades.

## What this says, and what it does not

On this tape a small passive maker on Binance.US lost money under every strategy, queue rule and delay in the grid, a little with free making and a lot under January's fees. The leader made it worse, the brain was the plain maker, and the volatility rule and the random control did about as badly. None of this is a result about the days the study will measure: it is one holiday, the intervals are too narrow, and I chose the controls' settings from the same tape for their share of time.

## Commands

    uv run python scripts/explore.py calibrate --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks 99
    uv run python scripts/explore.py run --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks 99 --part 0/4 --out part0.json   (and 1/4, 2/4, 3/4)
    uv run python scripts/explore.py merge part0.json part1.json part2.json part3.json
    uv run python scripts/theory_check.py
    uv run python scripts/audit_fills.py --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz'
    uv run python scripts/feed_gaps.py --us 'tape/binance_us/*/*.gz' --minutes 990
    uv run python scripts/power.py
    uv run python scripts/render_exploratory.py
