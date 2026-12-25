# What the tape says

Produced by `python3 scripts/tape_notes.py`. Exploratory: nothing here is a result.

## The tape

Tape from 2026-12-25 10:22 to 2026-12-25 10:54 UTC, 32 minutes, 645,694 Binance.US lines and 1,576,170 Binance.com lines in 2 files. Times are when this Mac received each message.

## How late messages arrive

Receive time minus the exchange's own trade time, in milliseconds. This mixes the network, the exchange's publishing delay and any offset between this Mac's clock and the exchange's.

| venue | trades | 5 % | median | 95 % |
| --- | --- | --- | --- | --- |
| Binance.US | 18,213 | 79 | 91 | 215 |
| Binance.com | 162,525 | 81 | 95 | 230 |

The two venues reach this Mac about 4 ms apart at the median, so a machine near the exchange would measure about the same lead as this one, shifted by the difference in its own two delays. What this tape cannot show is how far the exchange's own publishing differs between the venues.

## How far ahead the leader runs

Correlation between the leader's mid-price return over 10 ms and the pair's return at a later lag, with the mid read every 5 ms and lags from -120 to +200 ms. A positive lag means the pair moved after the leader.

| pair | peak lag | correlation at peak | share of correlation at lags after the leader |
| --- | --- | --- | --- |
| btcusdt | 0 ms | 0.35 | 0.65 |
| btcusd | 0 ms | 0.37 | 0.65 |
| ethusdt | 0 ms | 0.37 | 0.71 |
| ethusd | 0 ms | 0.30 | 0.73 |
| solusd | 0 ms | 0.31 | 0.80 |
| xrpusd | 0 ms | 0.31 | 0.78 |
| adausd | 0 ms | 0.13 | 0.79 |

The peak lag is 0 to 0 ms, so at this resolution the leader and the pair move together. 65% to 80% of the correlation sits at lags after the leader, which is the part a robot can use.

Event study. An event is a move of the leader's mid by at least the stated size within 100 ms (at most one per second). The delay runs from the end of that move until the pair's mid has covered half of it, in milliseconds; negative means the pair got there first.

| pair | leader move | events | followed within 2 s | 25 % | median | 75 % | 90 % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| btcusdt | 1 bp | 428 | 0.97 | -12 | 0 | 5 | 85 |
| btcusd | 1 bp | 428 | 0.97 | -14 | -1 | 4 | 78 |
| ethusdt | 2 bp | 154 | 0.99 | -12 | -1 | 2 | 20 |
| ethusd | 2 bp | 154 | 0.98 | -6 | 0 | 6 | 34 |
| solusd | 3 bp | 44 | 0.93 | -3 | 1 | 5 | 23 |

The median pair is level with the leader. In one case in ten it is 20 to 85 ms behind, and that is the window in which the leader's price is news.

Same check on the exchange's own clock, using trade prices of BTCUSDT on both venues (so receive delays drop out): peak at 0 ms, correlation 0.20, 5,346 Binance.US trades against 161,128 on Binance.com.

## What the leader says about the next move

How much the leader's price says about where the pair goes next. The gap is the pair's mid over the leader's mid minus its own slow average (60 s), in basis points. The slope is how many basis points the pair's mid moves toward the leader over the next 100 ms or 1 s per basis point of gap.

| pair | gap sd (bp) | slope 100 ms | R2 100 ms | slope 1 s | R2 1 s |
| --- | --- | --- | --- | --- | --- |
| btcusdt | 0.31 | 0.26 | 0.064 | 0.56 | 0.021 |
| btcusd | 0.29 | 0.28 | 0.062 | 0.53 | 0.016 |
| ethusdt | 0.44 | 0.23 | 0.049 | 0.40 | 0.010 |
| ethusd | 0.54 | 0.19 | 0.055 | 0.53 | 0.027 |
| solusd | 0.58 | 0.08 | 0.017 | 0.24 | 0.013 |
| xrpusd | 0.63 | 0.06 | 0.012 | 0.11 | 0.003 |
| adausd | 1.87 | 0.03 | 0.011 | 0.03 | 0.002 |

## The gap between Binance.US and Binance.com

The pair's mid over the leader's mid (Binance.com always quotes in USDT), sampled every second, in basis points. USDTUSD on Binance.US had a median mid of 0.9996, which is -4.05 bp from one dollar; that is the size of the dollar-pair gap to expect.

| pair | median gap (bp) | sd (bp) | range of 10-minute medians (bp) |
| --- | --- | --- | --- |
| btcusdt | -0.03 | 0.35 | -0.04 to 0.00 |
| btcusd | -4.05 | 0.32 | -4.16 to -3.94 |
| btcusdc | -3.76 | 0.81 | -4.05 to -3.60 |
| ethusdt | 0.06 | 0.48 | -0.03 to 0.15 |
| ethusd | -3.92 | 0.60 | -4.18 to -3.71 |
| solusdt | 0.00 | 0.70 | 0.00 to 0.00 |
| solusd | -4.00 | 0.60 | -4.02 to -4.00 |
| xrpusdt | 0.00 | 0.58 | 0.00 to 0.00 |
| xrpusd | -3.63 | 0.68 | -4.21 to -3.62 |
| adausdt | -0.75 | 1.77 | -1.13 to -0.00 |
| adausd | -4.49 | 1.93 | -5.24 to -3.75 |

## What happens after a trade

Average move of the pair's mid in the trade's direction (up after a buyer-initiated trade, down after a seller-initiated one), in basis points, from the mid 300 ms before the trade arrived. BTC, ETH, SOL and XRP pairs pooled. Trade times are receive times, so the first column holds the part of the move the trade itself made.

| trade size (USD) | trades | at the trade | +100 ms | +1 s | +5 s | +30 s |
| --- | --- | --- | --- | --- | --- | --- |
| 0 to 10 | 2,423 | 0.47 | 1.10 | 1.66 | 1.71 | 1.80 |
| 10 to 100 | 10,417 | 0.51 | 1.29 | 1.93 | 1.82 | 1.80 |
| 100 to 1000 | 865 | 0.39 | 1.54 | 2.20 | 2.67 | 1.97 |
| over 1000 | 337 | -0.19 | 0.49 | 1.87 | 1.79 | 2.28 |

## Spread and depth through the hours

Median spread (basis points) and median size resting in the best five levels on each side (thousands of dollars, average of bid and ask) in each half hour, from the depth frames.

| half hour from (UTC) | btcusdt: spread bp / depth k$ | ethusdt: spread bp / depth k$ | solusd: spread bp / depth k$ | adausd: spread bp / depth k$ |
| --- | --- | --- | --- | --- |
| 12-25 10:22 | 0.10 / 6.6 | 0.86 / 7.8 | 1.61 / 24.6 | 4.49 / 6.4 |
| 12-25 10:52 | 0.08 / 9.2 | 0.74 / 9.3 | 3.20 / 28.5 | 4.50 / 7.1 |

