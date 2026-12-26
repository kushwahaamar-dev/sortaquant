"""Writes the exploratory record the page shows until the study has results: the headline configuration
on each 10-minute stretch of the recorded tape, in the shape of `record.json` (sortaquant.pagerecord):
per-pair totals and intervals computed from every fill, and a sample of the fills for the fan.

The stretches are the same ones scripts/explore.py uses. Raw market data is not in the file.

    uv run python scripts/make_site_record.py --us F... --com F... --chunks 17
    [--out site/example/exploratory.json]
"""

import argparse
import json
from pathlib import Path
from typing import Any

from explore import CHUNK_US, STUDY_LATENCY_US, config_name, expand, grid, merged_lines
from sortaquant import Fleet, pagerecord
from sortaquant.live import tape_lines

JsonDict = dict[str, Any]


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
    views = [
        {key: session[key] for key in ("start_us", "end_us", "pairs", "fills", "feed")}
        for session in sessions
    ]
    record = pagerecord.from_stretches(views)
    record["config"] = json.loads(config)
    args.out.write_text(json.dumps(record, separators=(",", ":")) + "\n")
    print(f"{len(sessions)} stretches, {sum(len(rows) for rows in record['fills'].values())} fills kept")


if __name__ == "__main__":
    main()
