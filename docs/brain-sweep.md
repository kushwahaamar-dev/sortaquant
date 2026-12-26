# Leader edge, picked on the fitting hours

This is a record of an earlier rule. There the edge was how far from fair value a quote had to sit at all times, so a larger edge meant fewer fills. The leader now moves a quote only when fair value has passed it, with a default edge of 0, and nothing here was used to choose that. See `docs/leader-and-brain.md`.

Four edges were tried and the one with the highest net was kept. Fitting hours 10:30 to 11:30 UTC, strict queue rule, free fee season, all 36 pairs, money summed across quote currencies. The brain's gate is not switched on yet in this run.

| strategy | net (quote units) | maker fills | unwind rows | share of time quoting | 1 s markout (bp) |
| --- | --- | --- | --- | --- | --- |
| plain | -42.98 | 11895 | 935 | 0.77 | -1.62 |
| leader edge 0 bp | -36.53 | 10031 | 795 | 0.78 | -1.56 |
| leader edge 0.5 bp | -18.50 | 4218 | 333 | 0.78 | -1.85 |
| leader edge 1 bp | -11.34 | 2033 | 156 | 0.78 | -2.11 |
| leader edge 2 bp | -8.23 | 1011 | 74 | 0.78 | -2.28 |
| brain | -41.54 | 11660 | 886 | 0.76 | -1.60 |

Kept: 2 bp.
