"""Replays recorded tape in short chunks, each as its own fresh session, and writes docs/exploratory.json.

The chunks are the only data the study's power argument rests on. They are development data: the rule is written with
them in view and the confirmatory sessions are not.

    uv run python scripts/exploratory.py --us <files> --com <files> [--chunk-minutes 10]
"""

import argparse
import glob
import json
from pathlib import Path

from sortaquant import replay_lines
from sortaquant.live import tape_lines
from sortaquant.rule import HEADLINE
from sortaquant.runfile import matrix

CODE_HASH = "exploratory"


def chunk_stats(session: dict[str, object]) -> dict[str, float]:
    pairs = session["pairs"]
    net = sum(float(p["net_quote"]) for p in pairs)  # type: ignore[attr-defined,union-attr]
    traded = sum(
        float(f["price"]) * float(f["qty"]) for f in session["fills"] if f["kind"] == "maker"  # type: ignore[attr-defined,union-attr]
    )
    return {
        "net_quote": net,
        "traded_quote": traded,
        "maker_fills": sum(p["maker_fills"] for p in pairs),  # type: ignore[attr-defined,union-attr]
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--us", nargs="+", required=True)
    parser.add_argument("--com", nargs="+", required=True)
    parser.add_argument("--chunk-minutes", type=int, default=10)
    parser.add_argument("--out", type=Path, default=Path("docs/exploratory.json"))
    args = parser.parse_args()
    us = sorted(p for pattern in args.us for p in glob.glob(pattern))
    com = sorted(p for pattern in args.com for p in glob.glob(pattern))
    size_us = args.chunk_minutes * 60 * 1_000_000
    config = matrix()[HEADLINE]
    first = next(tape_lines(us))[0]
    buckets: dict[int, tuple[list[str], list[str]]] = {}
    for slot, paths in ((0, us), (1, com)):
        for ts, line in tape_lines(paths):
            buckets.setdefault((ts - first) // size_us, ([], []))[slot].append(line)
    last = max(buckets)
    chunks = []
    for index in sorted(buckets):
        if index == last:  # the newest chunk is still filling
            continue
        stats = chunk_stats(json.loads(replay_lines(config, CODE_HASH, *buckets[index])))
        stats["start_us"] = first + index * size_us
        chunks.append(stats)
        print(stats, flush=True)
    args.out.write_text(json.dumps({"config": HEADLINE, "chunk_minutes": args.chunk_minutes, "chunks": chunks}, indent=1) + "\n")


if __name__ == "__main__":
    main()
