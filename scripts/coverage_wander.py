"""Coverage when the edge wanders from day to day more than a day's own noise does, which is the
unkind case for any interval built from days. Writes docs/coverage-wander.json.

    uv run python scripts/coverage_wander.py [--reps 4000]

The worlds are the ones of scripts/coverage.py with the edge's day-to-day wander at 2 bp and each day's noise
at 0.5 bp, normal tails, and carry-over 0.3, 0.5 and 0.7. One-sided misses are counted too: how often the
interval lies wholly below the truth (a no that is too gloomy) and wholly above it (a yes that is too rosy).
"""

import argparse
import json
from pathlib import Path

import numpy as np
from sortaquant.simulate import World, make_days, true_edge_bp
from sortaquant.stats import ratio_estimate

DAYS = (10, 21)
PHIS = (0.3, 0.5, 0.7)
METHODS = ("t", "t_allow")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=4000)
    parser.add_argument("--out", type=Path, default=Path("docs/coverage-wander.json"))
    args = parser.parse_args()
    cells = []
    for phi in PHIS:
        world = World(phi=phi, heavy_tails=False, drift_sd_bp=2.0, noise_sd_bp=0.5)
        truth = true_edge_bp(world)
        for days in DAYS:
            net, traded = make_days(np.random.default_rng(0), world, days, series=args.reps)
            for method in METHODS:
                below = above = 0
                for i in range(args.reps):
                    est = ratio_estimate(net[i], traded[i], 0.95, method)
                    below += est.hi < truth
                    above += est.lo > truth
                cells.append(
                    {
                        "phi": phi,
                        "days": days,
                        "method": method,
                        "reps": args.reps,
                        "covered": round(1 - (below + above) / args.reps, 4),
                        "too_low": round(below / args.reps, 4),
                        "too_high": round(above / args.reps, 4),
                    }
                )
                print(cells[-1], flush=True)
    args.out.write_text(json.dumps({"drift_sd_bp": 2.0, "noise_sd_bp": 0.5, "cells": cells}, indent=1) + "\n")


if __name__ == "__main__":
    main()
