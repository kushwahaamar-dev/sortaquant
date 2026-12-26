"""Writes the exploratory record the page shows until the study has results: the headline configuration
on each 10-minute stretch of the recorded tape, as results only (per-pair totals and a sample of the fills).

The stretches are the same ones scripts/explore.py uses. Raw market data is not in the file.

    uv run python scripts/make_site_record.py --us F... --com F... --chunks 17
    [--out site/example/exploratory.json]
"""

import argparse
import json
import random
from pathlib import Path
from typing import Any

from explore import CHUNK_US, STUDY_LATENCY_US, config_name, expand, grid, merged_lines
from sortaquant import Fleet
from sortaquant.live import tape_lines

JsonDict = dict[str, Any]

FILLS_PER_PAIR = 120
SAMPLE_SEED = 20261225


def stretch(session: JsonDict, rng: random.Random, share: dict[str, float]) -> JsonDict:
    """One session reduced to what the page reads: pair totals, some maker fills, feed health."""
    kept = [f for f in session["fills"] if f["kind"] == "maker" and rng.random() < share.get(f["pair"], 1.0)]
    for f in kept:
        f["markout_own_bp"] = [None if m is None else round(m, 2) for m in f["markout_own_bp"]]
        f["markout_leader_bp"] = [None if m is None else round(m, 2) for m in f["markout_leader_bp"]]
    pairs = [
        {key: p[key] for key in ("symbol", "maker_fills", "unwind_fills", "net_quote", "trade_id_holes")}
        for p in session["pairs"]
    ]
    return {
        "start_us": session["start_us"],
        "end_us": session["end_us"],
        "pairs": pairs,
        "fills": kept,
        "feed": [{"gaps": f["gaps"], "longest_silence_us": f["longest_silence_us"]} for f in session["feed"]],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--us", nargs="+", required=True)
    parser.add_argument("--com", nargs="+", required=True)
    parser.add_argument("--chunks", type=int, required=True)
    parser.add_argument("--out", type=Path, default=Path("site/example/exploratory.json"))
    args = parser.parse_args()
    us, com = expand(args.us), expand(args.com)
    config = json.dumps(grid()[config_name("plain", "strict", STUDY_LATENCY_US, "making_is_free")])
    first = next(tape_lines(us))[0]
    sessions: list[JsonDict] = []
    fleet: Fleet | None = None
    current = -1
    for ts, _, venue, line in merged_lines(us, com):
        chunk = (ts - first) // CHUNK_US
        if chunk >= args.chunks:
            break
        if chunk != current:
            if fleet is not None:
                sessions.append(json.loads(fleet.finish()[0]))
            fleet, current = Fleet([config], "exploratory"), chunk
        assert fleet is not None
        fleet.feed_line(venue, line)
    if fleet is not None and current == args.chunks - 1:
        sessions.append(json.loads(fleet.finish()[0]))
    totals: dict[str, int] = {}
    for session in sessions:
        for p in session["pairs"]:
            totals[p["symbol"]] = totals.get(p["symbol"], 0) + p["maker_fills"]
    share = {s: min(1.0, FILLS_PER_PAIR / n) for s, n in totals.items() if n}
    rng = random.Random(SAMPLE_SEED)
    record = {
        "kind": "exploratory",
        "config": json.loads(config),
        "sample": f"About {FILLS_PER_PAIR} maker fills per pair, drawn at random, are kept for the fan.",
        "stretches": [stretch(s, rng, share) for s in sessions],
    }
    args.out.write_text(json.dumps(record, separators=(",", ":")) + "\n")
    print(f"{len(sessions)} stretches, {sum(len(s['fills']) for s in record['stretches'])} fills kept")


if __name__ == "__main__":
    main()
