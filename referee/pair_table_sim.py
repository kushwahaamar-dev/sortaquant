"""How often the pair-by-pair table calls a pair a yes by luck, on made-up days built from the real fill
counts of the 99 recorded stretches. Not part of the study.

    uv run python referee/pair_table_sim.py [reps]

Prints the single-fill case first, then the share of runs with any "yes" when every pair's true edge is 0,
with the table as written and with pairs that traded on fewer than 8 days left out.
"""

import sys

import numpy as np
from numpy.typing import NDArray
from sortaquant import study

# maker fills per pair over the 99 stretches (990 minutes), plain-strict-100ms-free
FILLS = np.array(
    [
        31940,
        29423,
        127,
        9641,
        3098,
        3562,
        1818,
        2488,
        47,
        1964,
        1022,
        1287,
        168,
        412,
        103,
        93,
        126,
        164,
        36,
        14,
        31,
        31,
        39,
        10,
        59,
        25,
        21,
        9,
        15,
        11,
        41,
        633,
        11,
        190,
        2,
        11,
    ]
)
PER_DAY = FILLS * (19 * 200 / 990) / 19  # the study: 19 days of 200 minutes
Series = dict[str, tuple[NDArray[np.float64], NDArray[np.float64]]]


class Fake:
    """Stands in for study.Days: only what pair_table reads."""

    def __init__(self, n: int, series: Series) -> None:
        self.days = list(range(n))
        self.series_by_pair = series

    def pairs(self, name: str) -> list[str]:
        return list(self.series_by_pair)

    def series(self, name: str, pair: str | None = None) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
        return self.series_by_pair[str(pair)]


def ar1(rng: np.random.Generator, n: int, phi: float = 0.4) -> NDArray[np.float64]:
    out = np.empty(n)
    out[0] = rng.standard_normal()
    for i in range(1, n):
        out[i] = phi * out[i - 1] + np.sqrt(1 - phi**2) * rng.standard_normal()
    return out


def made_up(rng: np.random.Generator, n: int, edge_bp: float) -> Series:
    volume, wander = np.exp(0.5 * ar1(rng, n) - 0.125), ar1(rng, n)
    out: Series = {}
    for k, rate in enumerate(PER_DAY):
        fills = rng.poisson(rate * volume * np.exp(0.7 * rng.standard_normal(n) - 0.245))
        traded = fills * 15.0 * (0.5 + rng.random(n))
        noise = 25 * rng.standard_t(3, n) / np.sqrt(3) / np.sqrt(np.maximum(fills, 1))
        out[f"P{k}"] = (np.where(fills > 0, (edge_bp + wander + noise) / 1e4 * traded, 0.0), traded)
    return out


def share_with_a_yes(n: int, reps: int, min_days: int) -> float:
    rng = np.random.default_rng(n)
    hits = 0
    for _ in range(reps):
        series = {p: s for p, s in made_up(rng, n, 0.0).items() if (s[1] > 0).sum() >= min_days}
        rows = study.pair_table(Fake(n, series), "x")  # type: ignore[arg-type]
        hits += any(r["result"] == "yes" for r in rows)
    return hits / reps


def main() -> None:
    reps = int(sys.argv[1]) if len(sys.argv) > 1 else 500
    one = np.zeros(19), np.zeros(19)
    one[0][4], one[1][4] = 0.3, 50.0
    row = study.pair_table(Fake(19, {"ONE_FILL_ONE_DAY": one}), "x")[0]  # type: ignore[arg-type]
    print("a pair with one fill on one day:", row["result"], row["estimate"])
    for n in (10, 15, 19):
        print(
            f"{n} days, every true edge 0: any yes as written {share_with_a_yes(n, reps, 0):.3f}, "
            f"pairs with under 8 active days left out {share_with_a_yes(n, reps, 8):.3f}"
        )


if __name__ == "__main__":
    main()
