"""Cut a short fixture out of a recorded tape: a few pairs, a few minutes, both venues.

The raw tape is not published, so the fixture stays outside the repository.
Usage: python3 scripts/make_fixture.py TAPE_DIR OUT_DIR --pairs BTCUSD ETHUSDT XRPUSDT \
    --skip-minutes 2 --minutes 3
Writes OUT_DIR/us.jsonl.gz and OUT_DIR/com.jsonl.gz in the recorder's line format.
"""

import argparse
import glob
import gzip
import json
from collections.abc import Callable, Iterator
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTRUMENTS = ROOT / "engine" / "data" / "instruments-2026-12-25.json"


def lines(folder: Path) -> Iterator[tuple[int, str]]:
    """Complete lines of every file of a venue, in file order, as (receive ns, text)."""
    for path in sorted(glob.glob(str(folder / "*" / "*.jsonl.gz"))):
        with gzip.open(path, "rt") as handle:
            try:
                for text in handle:
                    if not text.endswith("\n"):
                        return
                    try:
                        yield json.loads(text)["r"], text
                    except (json.JSONDecodeError, KeyError):
                        continue
            except EOFError:
                return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("tape", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", nargs="+", required=True)
    parser.add_argument("--skip-minutes", type=float, default=0)
    parser.add_argument("--minutes", type=float, required=True)
    args = parser.parse_args()

    listed = {row["symbol"]: row for row in json.loads(INSTRUMENTS.read_text())["instruments"]}
    us_streams = {f"{symbol.lower()}@" for symbol in args.pairs}
    com_streams = {
        f"{listed[symbol]['leader'].lower()}@bookTicker" for symbol in args.pairs if listed[symbol]["leader"]
    }
    first = next(ns for ns, _ in lines(args.tape / "binance_us"))
    start = first + int(args.skip_minutes * 60e9)
    end = start + int(args.minutes * 60e9)

    args.out.mkdir(parents=True, exist_ok=True)
    venues: list[tuple[str, str, Callable[[str], bool]]] = [
        ("binance_us", "us", lambda stream: stream.split("@")[0] + "@" in us_streams),
        ("binance_com", "com", lambda stream: stream in com_streams),
    ]
    for venue, name, keep in venues:
        count = 0
        with gzip.open(args.out / f"{name}.jsonl.gz", "wt") as out:
            for ns, text in lines(args.tape / venue):
                if not start <= ns < end:
                    continue
                message = json.loads(text).get("m")
                if message is None or keep(message["stream"]):
                    out.write(text)
                    count += 1
        print(f"{name}: {count} lines")


if __name__ == "__main__":
    main()
