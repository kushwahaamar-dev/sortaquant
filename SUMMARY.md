```
Interim, not the verdict. The verdict is written once, when the study window has closed.

sessions counted 16 of 16
days 8 (2026-12-26 to 2027-01-02)

Can't tell. Over 8 days the plain maker made -2.35 basis points of the money it traded (95% interval -2.63 to -2.08), and that interval rests on fewer than 10 days. About 10 days like these would settle it if the estimate holds. This is paper money on Binance.US from 26 December 2026 to 2 January 2027, in 4 sessions of 50 minutes a day (at 03:07, 09:07, 15:07 and 21:07 UTC, about 14% of the day), with the strict queue rule, orders of 50 dollars, and making free of fees. It is a slow maker: its orders reach the exchange 100 milliseconds after it decides, and the prices it reads are already late when they arrive (about 85 milliseconds on the tape recorded on one Mac, about 70 and 55 on two GitHub runners in a rehearsal), so it says nothing about a fast maker.

with the generous (touch) queue rule:   -2.01  [-2.06, -1.96] basis points

all pairs except the Bitcoin and Ethereum pairs:   -4.42  [-6.10, -2.75] basis points

under January's fees, all pairs:  -19.15  [-21.08, -17.21] basis points (cant_tell)

pair by pair, free making (basis points, 95% interval; result after correcting for all pairs)
  ADAUSD      -4.02  [-8.18, +0.15]      cant_tell
  ADAUSDT     -5.13  [-9.83, -0.43]      cant_tell
  BTCUSD      -2.05  [-2.26, -1.84]      cant_tell
  BTCUSDC     -6.62  [-14.10, +0.85]     cant_tell
  BTCUSDT     -1.83  [-1.99, -1.67]      cant_tell
  ETHUSD      -2.21  [-2.86, -1.55]      cant_tell
  ETHUSDT     -1.68  [-2.03, -1.33]      cant_tell
  HBARUSDT    -9.48  [-14.13, -4.84]     cant_tell
  LTCUSDT     -5.67  [-17.55, +6.21]     cant_tell
  PUMPUSDT    -4.08  [-5.54, -2.63]      cant_tell
  SOLUSD      -3.29  [-5.41, -1.17]      cant_tell
  SOLUSDT     -2.70  [-4.75, -0.64]      cant_tell
  USDTUSD     -0.87  [-1.46, -0.28]      cant_tell
  XRPUSD      -2.10  [-3.88, -0.33]      cant_tell
  XRPUSDT     -2.40  [-5.77, +0.98]      cant_tell
  ZECUSDT     -5.47  [-7.15, -3.80]      cant_tell
  ALGOUSDT                               too thin
  AVAXUSD                                too thin
  AVAXUSDT                               too thin
  BNBUSD                                 too thin
  BNBUSDT                                too thin
  DASHUSDT                               too thin
  DOGEUSD                                too thin
  DOGEUSDT                               too thin
  HBARUSD                                too thin
  HYPEUSD                                too thin
  LINKUSD                                too thin
  LINKUSDT                               too thin
  SUIUSD                                 too thin
  SUIUSDT                                too thin
  USDCUSD                                too thin
  USDCUSDT                               too thin
  VETUSDT                                too thin
  XLMUSD                                 too thin
  XLMUSDT                                too thin
  ZECUSD                                 too thin

pair by pair, January fees (basis points, 95% interval; result after correcting for all pairs)
  ADAUSD     -84.86  [-105.45, -64.28]   cant_tell
  ADAUSDT    -89.17  [-113.31, -65.04]   cant_tell
  BTCUSD      -3.69  [-3.91, -3.47]      cant_tell
  BTCUSDC     -8.42  [-15.92, -0.92]     cant_tell
  BTCUSDT     -3.46  [-3.62, -3.29]      cant_tell
  ETHUSD     -33.41  [-35.95, -30.86]    cant_tell
  ETHUSDT    -31.50  [-33.61, -29.38]    cant_tell
  HBARUSDT   -89.10  [-102.49, -75.70]   cant_tell
  LTCUSDT    -99.89  [-134.48, -65.30]   cant_tell
  PUMPUSDT   -58.83  [-61.72, -55.95]    cant_tell
  SOLUSD     -43.27  [-53.35, -33.18]    cant_tell
  SOLUSDT    -37.22  [-43.31, -31.12]    cant_tell
  USDTUSD     -0.03  [-0.10, +0.04]      cant_tell
  XRPUSD     -36.73  [-43.71, -29.76]    cant_tell
  XRPUSDT    -36.52  [-43.18, -29.85]    cant_tell
  ZECUSDT    -76.18  [-83.97, -68.38]    cant_tell
  ALGOUSDT                               too thin
  AVAXUSD                                too thin
  AVAXUSDT                               too thin
  BNBUSD                                 too thin
  BNBUSDT                                too thin
  DASHUSDT                               too thin
  DOGEUSD                                too thin
  DOGEUSDT                               too thin
  HBARUSD                                too thin
  HYPEUSD                                too thin
  LINKUSD                                too thin
  LINKUSDT                               too thin
  SUIUSD                                 too thin
  SUIUSDT                                too thin
  USDCUSD                                too thin
  USDCUSDT                               too thin
  VETUSDT                                too thin
  XLMUSD                                 too thin
  XLMUSDT                                too thin
  ZECUSD                                 too thin
leader-strict-free minus plain-strict-free:   +0.02  [-0.12, +0.17] not distinguishable
brain-strict-free minus plain-strict-free:   +0.01  [-0.11, +0.13] not distinguishable
brain-strict-free minus calm-strict-free:   -0.16  [-0.50, +0.17] not distinguishable
brain-strict-free minus coin-strict-free:   -0.04  [-0.29, +0.20] not distinguishable
```
