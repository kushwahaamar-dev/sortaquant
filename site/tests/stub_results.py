"""Writes a stand-in for the `results` branch: engine output on generated tapes, moved onto different days.

Usage: uv run python site/tests/stub_results.py OUT_DIR
Three days; the middle day has two sessions. The tapes are made up (fixtures only), so these numbers prove
nothing about markets. They only give the page several days to add up.
"""

import json
import sys
from pathlib import Path

from sortaquant import generate_test_tape, replay_lines

DAY_US = 86_400_000_000
PLAN = [(1, 0), (2, 1), (3, 1), (4, 2)]  # (tape seed, day number); the middle day gets two sessions
PAIRS = ["BTCUSD", "ETHUSDT", "USDCUSD"]


def shift(node: object, by: int) -> None:
    """Moves every time in a session file by `by` microseconds."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in {"t_us", "start_us", "end_us", "minute_us"}:
                node[key] = value + by
            else:
                shift(value, by)
    elif isinstance(node, list):
        for item in node:
            shift(item, by)


def main() -> None:
    out = Path(sys.argv[1])
    sessions = []
    for seed, day in PLAN:
        us, com = generate_test_tape(PAIRS, 3000, seed)
        session = json.loads(replay_lines(json.dumps({"pairs": PAIRS}), "stub", us, com))
        session["start_us"] += day * DAY_US + seed * 3_600_000_000
        shift(session["fills"], day * DAY_US + seed * 3_600_000_000)
        shift(session["minutes"], day * DAY_US + seed * 3_600_000_000)
        session["end_us"] += day * DAY_US + seed * 3_600_000_000
        stamp = session["start_us"] // 1_000_000
        path = f"sessions/{stamp}.json"
        (out / "sessions").mkdir(parents=True, exist_ok=True)
        (out / path).write_text(json.dumps(session))
        sessions.append(
            {
                "path": path,
                "start_us": session["start_us"],
                "end_us": session["end_us"],
                "code_hash": "stub",
                "config_hash": session["config_hash"],
                "maker_fills": sum(p["maker_fills"] for p in session["pairs"]),
            }
        )
    (out / "index.json").write_text(
        json.dumps({"format": "sortaquant-index", "version": 1, "sessions": sessions})
    )


main()
