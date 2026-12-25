# What the tape says

Produced by `python3 scripts/tape_notes.py`. Exploratory: nothing here is a result.

## The tape

Tape from 2026-12-25 10:22 to 2026-12-25 12:15 UTC, 113 minutes, 1,689,233 Binance.US lines and 4,095,858 Binance.com lines in 6 files. Times are when this Mac received each message.

## How late messages arrive

Receive time minus the exchange's own trade time, in milliseconds. This mixes the network, the exchange's publishing delay and any offset between this Mac's clock and the exchange's.

| venue | trades | 5 % | median | 95 % |
| --- | --- | --- | --- | --- |
| Binance.US | 43,117 | 78 | 86 | 280 |
| Binance.com | 420,715 | 79 | 90 | 410 |

The two venues reach this Mac about 4 ms apart at the median, so a machine near the exchange would measure about the same lead as this one, shifted by the difference in its own two delays. What this tape cannot show is how far the exchange's own publishing differs between the venues.

## How far ahead the leader runs

Correlation between the leader's mid-price return over 10 ms and the pair's return at a later lag, with the mid read every 5 ms and lags from -120 to +200 ms. A positive lag means the pair moved after the leader.

| pair | peak lag | correlation at peak | share of correlation at lags after the leader |
| --- | --- | --- | --- |
| btcusdt | 0 ms | 0.33 | 0.67 |
| btcusd | 0 ms | 0.35 | 0.65 |
| ethusdt | 0 ms | 0.35 | 0.72 |
| ethusd | 0 ms | 0.31 | 0.74 |
| solusd | 0 ms | 0.24 | 0.81 |
| xrpusd | 0 ms | 0.30 | 0.81 |
| adausd | 0 ms | 0.12 | 0.84 |

The peak lag is 0 to 0 ms, so at this resolution the leader and the pair move together. 65% to 84% of the correlation sits at lags after the leader, which is the part a robot can use.

Event study. An event is a move of the leader's mid by at least the stated size within 100 ms (at most one per second). The delay runs from the end of that move until the pair's mid has covered half of it, in milliseconds; negative means the pair got there first.

| pair | leader move | events | followed within 2 s | 25 % | median | 75 % | 90 % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| btcusdt | 1 bp | 960 | 0.96 | -13 | 0 | 5 | 80 |
| btcusd | 1 bp | 960 | 0.96 | -14 | -0 | 4 | 47 |
| ethusdt | 2 bp | 247 | 1.00 | -10 | -1 | 2 | 24 |
| ethusd | 2 bp | 247 | 0.98 | -5 | 0 | 6 | 39 |
| solusd | 3 bp | 93 | 0.91 | -1 | 1 | 9 | 41 |

The median pair is level with the leader. In one case in ten it is 24 to 80 ms behind, and that is the window in which the leader's price is news.

Same check on the exchange's own clock, using trade prices of BTCUSDT on both venues (so receive delays drop out): peak at 0 ms, correlation 0.23, 14,125 Binance.US trades against 417,467 on Binance.com.

## What the leader says about the next move

How much the leader's price says about where the pair goes next. The gap is the pair's mid over the leader's mid minus its own slow average (60 s), in basis points. The slope is how many basis points the pair's mid moves toward the leader over the next 100 ms or 1 s per basis point of gap.

| pair | gap sd (bp) | slope 100 ms | R2 100 ms | slope 1 s | R2 1 s |
| --- | --- | --- | --- | --- | --- |
| btcusdt | 0.40 | 0.09 | 0.020 | 0.19 | 0.006 |
| btcusd | 0.39 | 0.09 | 0.017 | 0.18 | 0.006 |
| ethusdt | 0.40 | 0.15 | 0.031 | 0.33 | 0.011 |
| ethusd | 0.50 | 0.10 | 0.027 | 0.30 | 0.016 |
| solusd | 0.67 | 0.05 | 0.013 | 0.18 | 0.014 |
| xrpusd | 0.64 | 0.04 | 0.009 | 0.09 | 0.003 |
| adausd | 1.76 | 0.03 | 0.009 | 0.03 | 0.002 |

## The gap between Binance.US and Binance.com

The pair's mid over the leader's mid (Binance.com always quotes in USDT), sampled every second, in basis points. USDTUSD on Binance.US had a median mid of 0.9996, which is -3.55 bp from one dollar; that is the size of the dollar-pair gap to expect.

| pair | median gap (bp) | sd (bp) | range of 10-minute medians (bp) |
| --- | --- | --- | --- |
| btcusdt | -0.00 | 0.41 | -0.04 to 0.00 |
| btcusd | -3.65 | 0.48 | -4.18 to -3.43 |
| btcusdc | -3.81 | 0.75 | -4.08 to -3.49 |
| ethusdt | 0.06 | 0.44 | -0.06 to 0.19 |
| ethusd | -3.64 | 0.56 | -4.19 to -3.43 |
| solusdt | 0.00 | 0.66 | 0.00 to 0.00 |
| solusd | -4.01 | 0.72 | -4.02 to -3.21 |
| xrpusdt | 0.00 | 0.63 | 0.00 to 0.60 |
| xrpusd | -3.61 | 0.75 | -4.21 to -3.01 |
| adausdt | -0.38 | 1.61 | -1.50 to 0.00 |
| adausd | -4.11 | 1.97 | -5.25 to -1.88 |

## What happens after a trade

Average move of the pair's mid in the trade's direction (up after a buyer-initiated trade, down after a seller-initiated one), in basis points, from the mid 300 ms before the trade arrived. BTC, ETH, SOL and XRP pairs pooled. Trade times are receive times, so the first column holds the part of the move the trade itself made.

| trade size (USD) | trades | at the trade | +100 ms | +1 s | +5 s | +30 s |
| --- | --- | --- | --- | --- | --- | --- |
| 0 to 10 | 7,262 | 0.41 | 0.95 | 1.49 | 1.66 | 1.77 |
| 10 to 100 | 24,927 | 0.45 | 1.15 | 1.73 | 1.78 | 1.65 |
| 100 to 1000 | 1,840 | 0.49 | 1.46 | 2.00 | 2.33 | 1.71 |
| over 1000 | 703 | 0.22 | 1.28 | 2.14 | 2.21 | 2.48 |

## Spread and depth through the hours

Median spread (basis points) and median size resting in the best five levels on each side (thousands of dollars, average of bid and ask) in each half hour, from the depth frames.

| half hour from (UTC) | btcusdt: spread bp / depth k$ | ethusdt: spread bp / depth k$ | solusd: spread bp / depth k$ | adausd: spread bp / depth k$ |
| --- | --- | --- | --- | --- |
| 12-25 10:22 | 0.10 / 6.6 | 0.86 / 7.8 | 1.61 / 24.6 | 4.49 / 6.4 |
| 12-25 10:52 | 0.10 / 8.3 | 0.75 / 8.6 | 1.61 / 29.0 | 4.53 / 6.8 |
| 12-25 11:22 | 0.10 / 4.6 | 0.68 / 6.3 | 1.61 / 27.5 | 4.52 / 7.2 |
| 12-25 11:52 | 0.10 / 4.0 | 0.68 / 6.6 | 1.60 / 25.2 | 3.77 / 6.4 |

