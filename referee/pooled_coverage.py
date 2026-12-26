"""How often the study's pooled interval holds the long-run ratio, on made-up studies that differ from
sortaquant.simulate: dropped sessions, a weekly pattern, rare shock days. Not part of the study.

    uv run python referee/pooled_coverage.py [reps]
"""

import sys

import numpy as np
from sortaquant.stats import ratio_estimate


def study(rng: np.random.Generator, n: int, drop: float, shock: float, weekly: float, phi: float = 0.4):
    z, zv = rng.standard_normal(n + 30), rng.standard_normal(n + 30)
    e, v = np.empty(n + 30), np.empty(n + 30)
    e[0], v[0] = z[0], zv[0]
    for i in range(1, n + 30):
        e[i] = phi * e[i - 1] + np.sqrt(1 - phi**2) * z[i]
        v[i] = phi * v[i - 1] + np.sqrt(1 - phi**2) * zv[i]
    e, v = e[30:], v[30:]
    weekend = (rng.integers(0, 7) + np.arange(n)) % 7 >= 5
    volume = np.exp(0.5 * v) * np.where(weekend, 0.6, 1.0)
    edge = -2.4 + 0.7 * e - 0.28 * v + weekly * np.where(weekend, 1.0, -0.4)
    big = rng.random(n) < shock
    volume, edge = np.where(big, volume * 3, volume), np.where(big, edge - 6, edge)
    net, traded = np.zeros(n), np.zeros(n)
    for d in range(n):
        keep = rng.random(4) >= drop
        size = volume[d] * np.exp(0.3 * rng.standard_normal(4))
        traded[d] = (size * keep).sum()
        net[d] = ((edge[d] + 0.8 * rng.standard_normal(4)) * size * keep).sum() / 1e4
    ok = traded > 0
    return net[ok], traded[ok]


def long_run(drop: float, shock: float, weekly: float) -> float:
    rng = np.random.default_rng(7)
    parts = [study(rng, 400, drop, shock, weekly) for _ in range(200)]
    return sum(p[0].sum() for p in parts) / sum(p[1].sum() for p in parts) * 1e4


def main() -> None:
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    for label, (drop, shock, weekly) in {
        "nothing extra": (0, 0, 0),
        "15% of sessions dropped": (0.15, 0, 0),
        "weekly pattern of 1 bp": (0, 0, 1.0),
        "2% shock days (3x volume, 6 bp worse)": (0, 0.02, 0),
        "5% shock days": (0, 0.05, 0),
    }.items():
        truth = long_run(drop, shock, weekly)
        rng = np.random.default_rng(0)
        cells = []
        for n in (10, 19):
            hits = 0
            for _ in range(reps):
                r = ratio_estimate(*study(rng, n, drop, shock, weekly), 0.95, "t_allow")
                hits += r.lo <= truth <= r.hi
            cells.append(f"{n} days {hits / reps:.3f}")
        print(f"{label}: true {truth:.2f} bp, coverage " + ", ".join(cells), flush=True)


if __name__ == "__main__":
    main()
