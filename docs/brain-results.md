# What the brain's signals did

Written by `python3 scripts/brain_study.py report`. The numbers to meet are in docs/brain-acceptance.md, which was committed before any of this ran.

Fitting hours 10:30 to 11:30 UTC on 25 December 2026. Hold-out 11:30 to 12:28 UTC. Engine commit 5ec95e9eb3. Fit used 1,077,160 lines (sha256 24bcf1e95f9eb2d4...) and 33 pairs.

## Change points on synthetic returns

| check | result | needed |  |
| --- | --- | --- | --- |
| alarm starts per calm hour (20 hours, Student t, 4 degrees of freedom) | 15.25 | at most 1.0 | FAIL |
| step of 8 standard deviations caught within 3 s | 0.67 | at least 0.90 | FAIL |
| step of 6 standard deviations caught within 3 s | 0.48 | report only |  |
| step of 4 standard deviations caught within 3 s | 0.26 | report only |  |

## Change points on the hold-out tape

Eight busiest pairs (most seconds with a price change): ETHUSD, ETHUSDT, ZECUSD, BTCUSDT, ADAUSD, BTCUSD, ZECUSDT, VETUSDT.

| check | result | needed |  |
| --- | --- | --- | --- |
| alarm starts per pair-hour, median of the 8 | 61.0 | at most 8 | FAIL |
| real jumps (one-second return of 6 or more standardised units) followed by an alarm within 3 s | 51 of 60 | report only |  |

## The hidden Markov model

| check | result | needed |  |
| --- | --- | --- | --- |
| diagonal of the learnt transition matrix | 0.910, 0.898, 0.943 | each at least 0.9 | FAIL |
| gaps between state means of the log volatility | 1.41, 0.07 | each at least 0.5 | FAIL |
| time in the stressed state, hold-out | 36.3% | 0.5 % to 15 % | FAIL |
| time in the calm state, hold-out | 38.0% | at least 50 % | FAIL |

Transition matrix rows (calm, active, stressed): 0.910, 0.030, 0.059; 0.016, 0.898, 0.086; 0.029, 0.028, 0.943.

State means of (log volatility, log spread, log of one plus flow): (-1.27, -0.04, 0.67); (0.14, -0.01, 0.64); (0.21, 0.03, 0.61).

## Does each signal carry anything

Target: the next 30 seconds' absolute mid change is in the pair's top fifth (its fit-hours 80th percentile). 27,600 seconds from 8 pairs; 9.2% of them are in the top fifth.

| signal | area under ROC | minus the volatility rule | needs 0.55 and +0.01 |
| --- | --- | --- | --- |
| stressed state | 0.560 | -0.047 | FAIL |
| change-point mass | 0.442 | -0.166 | FAIL |
| flow size | 0.544 | -0.063 | FAIL |
| trailing 10 s volatility (the one-line rule) | 0.608 |  |  |
| largest recent one-second return, standardised (added after C1 and C2 failed) | 0.443 | -0.165 |  |

Sign of the flow: correlation between signed flow and the next 30 seconds' signed move is -0.042 (needs at least +0.05: FAIL).

The pooled area mixes pairs with different base rates. Inside each pair, same target, same signals (added after the pooled test failed; it does not change the decision above):

| pair | top fifth | stressed | change point | toxicity | volatility | max z |
| --- | --- | --- | --- | --- | --- | --- |
| ETHUSD | 4.0% | 0.465 | 0.541 | 0.662 | 0.490 | 0.525 |
| ETHUSDT | 4.0% | 0.485 | 0.491 | 0.530 | 0.492 | 0.506 |
| ZECUSD | 14.3% | 0.510 | 0.562 | 0.445 | 0.543 | 0.548 |
| BTCUSDT | 6.6% | 0.507 | 0.511 | 0.482 | 0.578 | 0.551 |
| ADAUSD | 6.5% | 0.434 | 0.416 | 0.572 | 0.422 | 0.422 |
| BTCUSD | 6.5% | 0.556 | 0.529 | 0.557 | 0.588 | 0.555 |
| ZECUSDT | 14.0% | 0.512 | 0.535 | 0.546 | 0.521 | 0.527 |
| VETUSDT | 17.7% | 0.538 | 0.546 | 0.506 | 0.559 | 0.544 |
| mean of the eight |  | 0.501 | 0.516 | 0.538 | 0.524 | 0.522 |

Signals that carry nothing by this rule and are not in the gate: stressed state, change-point mass, flow size.

## Quoting

Hold-out, strict queue rule, fees as in the free season, all 36 pairs. The leader's edge of 2 bp was picked on the fitting hours (docs/brain-sweep.md). The brain's gate: stressed state off, change point off, toxicity off. Money is summed across quote currencies.

| strategy | net (quote units) | maker fills | unwind rows | share of time quoting | 1 s markout (bp) |
| --- | --- | --- | --- | --- | --- |
| plain | -14.92 | 5911 | 495 | 0.73 | -1.39 |
| leader edge 2 bp | -0.88 | 445 | 22 | 0.77 | -1.40 |
| brain | -15.58 | 5765 | 507 | 0.74 | -1.30 |

Q1: the brain quotes 101% of the time plain does (needs at least 70 %: pass).

## Count of configurations

42 configurations or runs are listed in docs/brain-trials.tsv, 6 of them on the hold-out. The list holds the failed first change-point configuration, the numpy variants tried after it failed, both fits, and every strategy run.
