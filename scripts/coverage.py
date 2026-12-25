"""How often the study's intervals hold the truth on made-up days, at 5, 10 and 21 days. Writes docs/coverage.json.

    uv run python scripts/coverage.py [--reps 4000]
"""

import argparse
import itertools
import json
from pathlib import Path

from sortaquant.simulate import World, coverage, true_edge_bp

DAYS = (5, 10, 21)
PHIS = (0.0, 0.4, 0.7)
METHODS = ("t", "t_allow", "boot")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=4000)
    parser.add_argument("--out", type=Path, default=Path("docs/coverage.json"))
    args = parser.parse_args()
    cells = []
    for heavy, phi, days, method in itertools.product((False, True), PHIS, DAYS, METHODS):
        world = World(phi=phi, heavy_tails=heavy)
        result = coverage(world, days, args.reps, method)
        cells.append(
            {
                "heavy_tails": heavy,
                "phi": phi,
                "days": days,
                "method": method,
                "reps": result.reps,
                "covered": round(result.covered, 4),
                "se": round(result.se, 4),
                "mean_width_bp": round(result.mean_width_bp, 3),
                "true_bp": round(true_edge_bp(world), 4),
            }
        )
        print(cells[-1], flush=True)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"level": 0.95, "cells": cells}, indent=1) + "\n")


if __name__ == "__main__":
    main()
