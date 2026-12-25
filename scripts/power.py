"""How small an edge the study could show, from the exploratory chunks. Writes docs/power.json.

The exploratory chunks fix how noisy one stretch of tape is. They say nothing about how much the edge
differs from one day
to the next, because they come from one morning, so that is varied over a range instead of estimated.

    uv run python scripts/power.py [--reps 1000]
"""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from sortaquant import rule
from sortaquant.simulate import World, make_days, true_edge_bp
from sortaquant.stats import ratio_estimate

DAYS = (5, 10, 15, 19, 21)
DRIFTS_BP = (0.25, 0.5, 1.0, 2.0)
EDGES_BP = tuple(round(0.25 * i, 2) for i in range(25))
SESSIONS_PER_DAY = len(rule.SESSION_HOURS_UTC)


def power(world: World, days: int, reps: int, seed: int) -> tuple[float, float]:
    """Share of runs whose interval is wholly above zero, and wholly below zero."""
    rng = np.random.default_rng(seed)
    net, traded = make_days(rng, world, days, series=reps)
    yes = no = 0
    for i in range(reps):
        result = ratio_estimate(net[i], traded[i], rule.LEVEL, rule.METHOD)
        yes += result.lo > 0
        no += result.hi < 0
    return yes / reps, no / reps


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reps", type=int, default=1000)
    parser.add_argument("--exploratory", type=Path, default=Path("docs/exploratory.json"))
    parser.add_argument("--out", type=Path, default=Path("docs/power.json"))
    args = parser.parse_args()
    chunks = json.loads(args.exploratory.read_text())
    minutes = chunks["chunk_minutes"]
    bps = [1e4 * c["net_quote"] / c["traded_quote"] for c in chunks["chunks"]]
    chunk_sd = float(np.std(bps, ddof=1))
    per_day = SESSIONS_PER_DAY * rule.SESSION_MINUTES / minutes
    noise_sd = chunk_sd / math.sqrt(
        per_day
    )  # chunks are treated as independent, which flatters the study a little
    rows = []
    for drift in DRIFTS_BP:
        for days in DAYS:
            offset = true_edge_bp(World(phi=0.4, heavy_tails=True, drift_sd_bp=drift, noise_sd_bp=noise_sd))
            curve = []
            for edge in EDGES_BP:
                world = World(
                    phi=0.4, heavy_tails=True, edge_bp=edge, drift_sd_bp=drift, noise_sd_bp=noise_sd
                )
                curve.append((round(edge + offset, 3), power(world, days, args.reps, seed=days)[0]))
            mde = next((edge for edge, yes in curve if yes >= 0.8), None)
            rows.append({"drift_sd_bp": drift, "days": days, "mde_bp": mde})
            print(rows[-1], flush=True)
    losing = {}
    for days in DAYS:
        world = World(phi=0.4, heavy_tails=True, edge_bp=-2.4, drift_sd_bp=1.0, noise_sd_bp=noise_sd)
        losing[days] = power(world, days, args.reps, seed=100 + days)[1]
    out = {
        "chunk_minutes": minutes,
        "chunks": len(bps),
        "chunk_bp": [round(b, 3) for b in bps],
        "chunk_sd_bp": round(chunk_sd, 3),
        "day_noise_sd_bp": round(noise_sd, 3),
        "reps": args.reps,
        "mde": rows,
        "share_of_runs_saying_no_when_the_edge_is_minus_2_4_bp_and_drift_is_1_bp": losing,
    }
    args.out.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
