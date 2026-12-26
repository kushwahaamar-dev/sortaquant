"""Command line: record the streams, replay recorded files, run a live paper session, and read the record."""

import argparse
import glob
import json
import sys
from pathlib import Path
from typing import Any

from sortaquant import replay_files


def _files(patterns: list[str]) -> list[str]:
    return sorted(path for pattern in patterns for path in glob.glob(pattern))


def _record(args: argparse.Namespace) -> int:
    from sortaquant.record import record

    print(f"recording to {args.out} (Ctrl-C to stop)")
    record(args.out, args.minutes)
    return 0


def _replay(args: argparse.Namespace) -> int:
    config = args.config.read_text() if args.config else "{}"
    session = replay_files(config, args.code_hash, _files(args.us), _files(args.com))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(session + "\n")
    print(f"wrote {args.out}")
    print(_describe(json.loads(session)))
    return 0


def _describe(session: dict[str, Any]) -> str:
    """Two lines about a session file: what the robot did, and what it came to per unit traded."""
    pairs = session["pairs"]
    makers = [f for f in session["fills"] if f["kind"] == "maker"]
    traded = sum(float(f["price"]) * float(f["qty"]) for f in makers)
    net = sum(float(p["net_quote"]) for p in pairs)
    minutes = (session["end_us"] - session["start_us"]) / 60e6
    result = f"{net / traded * 1e4:+.2f} basis points of {traded:,.0f} traded" if traded else "nothing traded"
    return (
        f"{len(pairs)} pairs over {minutes:.1f} minutes: {len(makers)} maker fills, "
        f"{sum(p['unwind_fills'] for p in pairs)} unwind fills\n"
        f"net {net:+.2f} in quote money after fees and unwinding, {result}"
    )


def _live(args: argparse.Namespace) -> int:
    from sortaquant.live import run_live, write_run

    tape = (_files(args.us), _files(args.com)) if args.from_tape else None
    run = run_live(args.minutes, args.code_hash, tape=tape)
    write_run(run, args.out)
    check = run["check"]
    print(f"wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")
    print(f"configurations run {check['configs']}, skipped {len(run['skipped'])}, frames {check['frames']}")
    print(
        "replay from the saved frames gave "
        + ("the same session files" if check["identical"] else f"DIFFERENT files for {check['differs']}")
    )
    return 0 if check["identical"] else 1


def _study(args: argparse.Namespace) -> int:
    from sortaquant.study import load_runs, render, summarize

    summary = summarize(load_runs(args.results), args.code_hash)
    if args.json:
        args.json.write_text(json.dumps(summary, indent=2) + "\n")
    print(render(summary))
    return 0


def _add(args: argparse.Namespace) -> int:
    from sortaquant.results import add_run, refresh

    print(f"placed {add_run(args.results, args.run_file)}")
    refresh(args.results, args.code_hash)
    return 0


def _final(args: argparse.Namespace) -> int:
    from sortaquant.results import write_final

    print("wrote FINAL.md" if write_final(args.results, args.code_hash) else "FINAL.md was already there")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sortaquant", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    record = commands.add_parser("record", help="record both public streams to gzip files")
    record.add_argument("--out", type=Path, required=True, help="folder for the tape")
    record.add_argument("--minutes", type=float, help="stop after this long (default: until interrupted)")
    record.set_defaults(run=_record)

    replay = commands.add_parser("replay", help="replay recorded files through one configuration")
    replay.add_argument("--us", nargs="+", required=True, help="Binance.US files, or patterns, in time order")
    replay.add_argument(
        "--com", nargs="+", required=True, help="Binance.com files, or patterns, in time order"
    )
    replay.add_argument("--config", type=Path, help="configuration as JSON; defaults to the plain strategy")
    replay.add_argument("--code-hash", required=True, help="git commit of the code being run")
    replay.add_argument("--out", type=Path, required=True)
    replay.set_defaults(run=_replay)

    live = commands.add_parser("live", help="run every configuration on paper against the live streams")
    live.add_argument("--minutes", type=float, default=50)
    live.add_argument("--code-hash", required=True, help="git commit of the code being run")
    live.add_argument("--out", type=Path, required=True, help="the run file to write")
    live.add_argument("--from-tape", action="store_true", help="feed recorded files instead of the streams")
    live.add_argument("--us", nargs="+", default=[], help="with --from-tape: Binance.US files")
    live.add_argument("--com", nargs="+", default=[], help="with --from-tape: Binance.com files")
    live.set_defaults(run=_live)

    study = commands.add_parser("study", help="read the run files and print the answer under the rule")
    study.add_argument("--results", type=Path, required=True, help="the results branch, checked out")
    study.add_argument("--code-hash", help="count only runs made by this commit")
    study.add_argument("--json", type=Path, help="also write the summary as JSON")
    study.set_defaults(run=_study)

    add = commands.add_parser("add", help="place a run file on the results branch and rebuild the summary")
    add.add_argument("run_file", type=Path)
    add.add_argument("--results", type=Path, required=True)
    add.add_argument("--code-hash", help="count only runs made by this commit")
    add.set_defaults(run=_add)

    final = commands.add_parser("final", help="write the verdict once, after the study window has closed")
    final.add_argument("--results", type=Path, required=True)
    final.add_argument("--code-hash", help="count only runs made by this commit")
    final.set_defaults(run=_final)

    args = parser.parse_args(argv)
    return int(args.run(args))


if __name__ == "__main__":
    sys.exit(main())
