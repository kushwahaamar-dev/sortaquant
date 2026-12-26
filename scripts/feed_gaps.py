"""How often each pair's depth feed is quiet for longer than the engine's stale limit, on the raw tape.

The engine pulls a pair's quotes when no depth frame has arrived for two seconds. If a quiet pair simply sends
nothing when its book does not change, that rule would be taking quiet pairs out of the market, and a result
that quotes only on busy pairs would look better than it is. This counts, per pair, the share of time the last
depth frame was older than the limit.

    uv run python scripts/feed_gaps.py --us F... --from-minute 0 --minutes 30 --out docs/feed-gaps.json
"""

import argparse
import glob
import json
from pathlib import Path

from sortaquant.live import tape_lines

STALE_US = 2_000_000


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--us", nargs="+", required=True)
    parser.add_argument("--from-minute", type=int, default=0)
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--out", type=Path, default=Path("docs/feed-gaps.json"))
    args = parser.parse_args()
    files = sorted(p for pattern in args.us for p in glob.glob(pattern))
    last: dict[str, int] = {}
    quiet: dict[str, int] = {}
    frames: dict[str, int] = {}
    start = end = 0
    for ts, line in tape_lines(files):
        start = start or ts + args.from_minute * 60_000_000
        end = end or start + args.minutes * 60_000_000
        if ts < start:
            continue
        if ts >= end:
            break
        at = line.find("@depth20")
        if at < 0:
            continue
        symbol = line[line.rfind('"', 0, at) + 1 : at].upper()
        if symbol in last:
            quiet[symbol] = quiet.get(symbol, 0) + max(0, ts - last[symbol] - STALE_US)
        frames[symbol] = frames.get(symbol, 0) + 1
        last[symbol] = ts
    window = end - start
    pairs = {s: {"frames": frames[s], "quiet_share": quiet.get(s, 0) / window} for s in sorted(frames)}
    args.out.write_text(
        json.dumps({"minutes": args.minutes, "from_minute": args.from_minute, "pairs": pairs}, indent=1)
        + "\n"
    )
    shares = sorted(p["quiet_share"] for p in pairs.values())
    print(f"{len(pairs)} pairs, median quiet share {shares[len(shares) // 2]:.4f}, largest {shares[-1]:.4f}")


if __name__ == "__main__":
    main()
