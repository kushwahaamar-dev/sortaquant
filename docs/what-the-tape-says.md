# What the tape says

Produced by `python3 scripts/tape_notes.py`. Exploratory: nothing here is a result.

## The tape

Tape from 2026-12-26 00:00 to 2026-12-26 02:59 UTC, 180 minutes, 1,816,605 Binance.US lines and 3,708,368 Binance.com lines in 6 files. Times are when this Mac received each message.

## How late messages arrive

Receive time minus the exchange's own trade time, in milliseconds. This mixes the network, the exchange's publishing delay and any offset between this Mac's clock and the exchange's.

| venue | trades | 5 % | median | 95 % |
| --- | --- | --- | --- | --- |
| Binance.US | 40,846 | 78 | 83 | 158 |
| Binance.com | 317,190 | 79 | 85 | 164 |

The two venues reach this Mac about 2 ms apart at the median, so a machine near the exchange would measure about the same lead as this one, shifted by the difference in its own two delays. What this tape cannot show is how far the exchange's own publishing differs between the venues.

## How far ahead the leader runs

Correlation between the leader's mid-price return over 10 ms and the pair's return at a later lag, with the mid read every 5 ms and lags from -120 to +200 ms. A positive lag means the pair moved after the leader.

| pair | peak lag | correlation at peak | share of correlation at lags after the leader |
| --- | --- | --- | --- |
| btcusdt | 0 ms | 0.34 | 0.66 |
| btcusd | 0 ms | 0.37 | 0.65 |
| ethusdt | 0 ms | 0.33 | 0.71 |
| ethusd | 0 ms | 0.32 | 0.70 |
| solusd | 0 ms | 0.32 | 0.82 |
| xrpusd | 0 ms | 0.27 | 0.83 |
| adausd | 0 ms | 0.13 | 0.92 |

The peak lag is 0 to 0 ms, so at this resolution the leader and the pair move together. 65% to 92% of the correlation sits at lags after the leader, which is the part a robot can use.

Event study. An event is a move of the leader's mid by at least the stated size within 100 ms (at most one per second). The delay runs from the end of that move until the pair's mid has covered half of it, in milliseconds; negative means the pair got there first.

| pair | leader move | events | followed within 2 s | 25 % | median | 75 % | 90 % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| btcusdt | 1 bp | 824 | 0.98 | -18 | -2 | 3 | 47 |
| btcusd | 1 bp | 824 | 0.99 | -18 | -1 | 3 | 16 |
| ethusdt | 2 bp | 158 | 0.99 | -15 | -1 | 4 | 20 |
| ethusd | 2 bp | 158 | 0.99 | -10 | 0 | 6 | 29 |
| solusd | 3 bp | 104 | 0.97 | 0 | 3 | 16 | 99 |

The median pair is level with the leader. In one case in ten it is 16 to 99 ms behind, and that is the window in which the leader's price is news.

Same check on the exchange's own clock, using trade prices of BTCUSDT on both venues (so receive delays drop out): peak at 0 ms, correlation 0.21, 12,330 Binance.US trades against 311,878 on Binance.com.

## What the leader says about the next move

How much the leader's price says about where the pair goes next. The gap is the pair's mid over the leader's mid minus its own slow average (60 s), in basis points. The slope is how many basis points the pair's mid moves toward the leader over the next 100 ms or 1 s per basis point of gap.

| pair | gap sd (bp) | slope 100 ms | R2 100 ms | slope 1 s | R2 1 s |
| --- | --- | --- | --- | --- | --- |
| btcusdt | 0.20 | 0.23 | 0.046 | 0.35 | 0.008 |
| btcusd | 0.20 | 0.24 | 0.046 | 0.37 | 0.008 |
| ethusdt | 0.27 | 0.18 | 0.045 | 0.30 | 0.009 |
| ethusd | 0.37 | 0.09 | 0.024 | 0.20 | 0.008 |
| solusd | 0.64 | 0.04 | 0.011 | 0.14 | 0.010 |
| xrpusd | 0.58 | 0.04 | 0.012 | 0.09 | 0.005 |
| adausd | 1.48 | 0.05 | 0.020 | 0.05 | 0.005 |

## The gap between Binance.US and Binance.com

The pair's mid over the leader's mid (Binance.com always quotes in USDT), sampled every second, in basis points. USDTUSD on Binance.US had a median mid of 0.9994, which is -6.35 bp from one dollar; that is the size of the dollar-pair gap to expect.

| pair | median gap (bp) | sd (bp) | range of 10-minute medians (bp) |
| --- | --- | --- | --- |
| btcusdt | 0.03 | 0.23 | 0.02 to 0.07 |
| btcusd | -6.35 | 0.41 | -6.77 to -5.84 |
| btcusdc | -6.36 | 0.77 | -6.88 to -5.80 |
| ethusdt | 0.16 | 0.31 | -0.09 to 0.31 |
| ethusd | -6.08 | 0.54 | -6.56 to -5.33 |
| solusdt | 0.00 | 0.69 | 0.00 to 0.00 |
| solusd | -6.52 | 0.71 | -6.59 to -5.71 |
| xrpusdt | 0.00 | 0.56 | 0.00 to 0.61 |
| xrpusd | -6.11 | 0.71 | -6.71 to -5.50 |
| adausdt | -0.38 | 1.44 | -1.53 to 0.77 |
| adausd | -6.52 | 1.95 | -8.41 to -4.61 |

## What happens after a trade

Average move of the pair's mid in the trade's direction (up after a buyer-initiated trade, down after a seller-initiated one), in basis points, from the mid 300 ms before the trade arrived. BTC, ETH, SOL and XRP pairs pooled. Trade times are receive times, so the first column holds the part of the move the trade itself made.

| trade size (USD) | trades | at the trade | +100 ms | +1 s | +5 s | +30 s |
| --- | --- | --- | --- | --- | --- | --- |
| 0 to 10 | 7,169 | 0.33 | 0.94 | 1.15 | 0.98 | 1.05 |
| 10 to 100 | 20,642 | 0.39 | 1.25 | 1.68 | 1.74 | 1.86 |
| 100 to 1000 | 2,185 | 0.32 | 1.30 | 1.72 | 2.05 | 1.86 |
| over 1000 | 803 | 0.30 | 1.55 | 1.99 | 2.35 | 2.60 |

## Spread and depth through the hours

Median spread (basis points) and median size resting in the best five levels on each side (thousands of dollars, average of bid and ask) in each half hour, from the depth frames.

| half hour from (UTC) | btcusdt: spread bp / depth k$ | ethusdt: spread bp / depth k$ | solusd: spread bp / depth k$ | adausd: spread bp / depth k$ |
| --- | --- | --- | --- | --- |
| 12-26 00:00 | 0.10 / 3.7 | 0.63 / 6.6 | 1.64 / 28.6 | 6.13 / 8.4 |
| 12-26 00:30 | 0.10 / 5.8 | 0.69 / 8.6 | 1.63 / 31.7 | 6.11 / 8.0 |
| 12-26 01:00 | 0.10 / 5.6 | 0.69 / 9.5 | 1.63 / 30.3 | 5.38 / 8.2 |
| 12-26 01:30 | 0.09 / 4.2 | 0.63 / 8.7 | 1.63 / 31.3 | 6.11 / 8.8 |
| 12-26 02:00 | 0.08 / 4.1 | 0.69 / 8.4 | 1.63 / 28.0 | 5.37 / 9.2 |
| 12-26 02:30 | 0.13 / 7.1 | 0.76 / 8.6 | 1.65 / 26.8 | 6.14 / 9.0 |

