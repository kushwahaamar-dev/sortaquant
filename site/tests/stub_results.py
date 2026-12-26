"""Writes a stand-in for the `results` branch the way the study does: engine output on generated tapes, made
into run files, moved onto different days, added with `add_run` and summarised with `refresh`. The page tests
read this, so they see the real file formats.

Usage: uv run python site/tests/stub_results.py OUT_DIR
Three days; the middle day has two sessions. The tapes are made up (fixtures only), so these numbers prove
nothing about markets. They only give the page several days to add up.
"""

import json
import shutil
import sys
from pathlib import Path

from sortaquant import generate_test_tape, replay_lines
from sortaquant.results import add_run, refresh
from sortaquant.runfile import HEADLINE, build_run

DAY_US = 86_400_000_000
PLAN = [(1, 0), (2, 1), (3, 1), (4, 2)]  # (tape seed, day number); the middle day gets two sessions
PAIRS = ["BTCUSD", "ETHUSDT", "USDCUSD"]
TIMES = {"t_us", "start_us", "end_us", "minute_us"}


def shift(node: object, by: int) -> None:
    """Moves every time in a run file by `by` microseconds."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in TIMES:
                node[key] = value + by
            else:
                shift(value, by)
    elif isinstance(node, list):
        for item in node:
            shift(item, by)


def main() -> None:
    out = Path(sys.argv[1])
    scratch = out / "scratch"
    scratch.mkdir(parents=True, exist_ok=True)
    for seed, day in PLAN:
        us, com = generate_test_tape(PAIRS, 3000, seed)
        text = replay_lines(json.dumps({"pairs": PAIRS}), "stub", us, com)
        check = {"configs": 1, "frames": {"us": 1000, "com": 1000}, "unreadable_frames": 0, "identical": True}
        run = build_run({HEADLINE: text}, {}, check, "stub")
        shift(run, day * DAY_US + seed * 3_600_000_000)
        run["end_us"] = (
            run["start_us"] + 50 * 60_000_000
        )  # the made-up tape is short; the rule wants 45 minutes
        path = scratch / f"{seed}.json"
        path.write_text(json.dumps(run))
        add_run(out, path)
    shutil.rmtree(scratch)
    refresh(out)


main()
