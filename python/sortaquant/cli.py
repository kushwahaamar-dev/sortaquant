"""Command line: replay recorded files through the engine."""

import argparse
import glob
from pathlib import Path

from sortaquant import replay_files


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sortaquant")
    commands = parser.add_subparsers(dest="command", required=True)
    replay = commands.add_parser("replay", help="replay recorded files and write a session file")
    replay.add_argument("--us", nargs="+", required=True, help="Binance.US files, or patterns, in time order")
    replay.add_argument(
        "--com", nargs="+", required=True, help="Binance.com files, or patterns, in time order"
    )
    replay.add_argument("--config", type=Path, help="configuration as JSON; defaults to the plain strategy")
    replay.add_argument("--code-hash", required=True, help="git commit of the code being run")
    replay.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    config = args.config.read_text() if args.config else "{}"
    us = sorted(path for pattern in args.us for path in glob.glob(pattern))
    com = sorted(path for pattern in args.com for path in glob.glob(pattern))
    session = replay_files(config, args.code_hash, us, com)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(session + "\n")
    print(f"wrote {args.out}")
    return 0
