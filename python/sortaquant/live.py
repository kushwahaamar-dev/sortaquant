"""The live runner: reads both streams, runs every configuration on paper at once, and checks itself at the
end.

All raw frames go to a temporary folder as they arrive, in the recorder's format. When the time is up each
configuration is
replayed from those frames and its session file must match the one made live, byte for byte. The frames are
then deleted;
only results leave this module.
"""

import asyncio
import gzip
import heapq
import json
import tempfile
import time
from collections.abc import Iterable, Iterator, Mapping
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import IO

from sortaquant import Fleet, replay_files
from sortaquant.feeds import ENDPOINTS, Sink, pump
from sortaquant.runfile import JsonDict, build_run, matrix, split_buildable

REPLAY_PROCESSES = 4
PROGRESS_EVERY_S = 60


class LiveSink(Sink):
    """Writes each frame down and feeds it to every engine, in that order."""

    def __init__(self, fleet: Fleet, folder: Path) -> None:
        super().__init__()
        self.fleet = fleet
        self.paths = {venue: folder / f"{venue}.jsonl.gz" for venue in ENDPOINTS}
        self._files: dict[str, IO[str]] = {
            venue: gzip.open(path, "wt", compresslevel=1)  # noqa: SIM115 - open until close()
            for venue, path in self.paths.items()
        }
        self.counts = dict.fromkeys(ENDPOINTS, 0)
        self.unreadable = 0

    def line(self, venue: str, line: str) -> None:
        self._files[venue].write(line + "\n")
        self.counts[venue] += 1
        if not self.fleet.feed_line(venue, line):
            self.unreadable += 1

    def close(self) -> None:
        for file in self._files.values():
            file.close()


def _replay(args: tuple[str, str, Path, Path]) -> str:
    config, code_hash, us, com = args
    return replay_files(config, code_hash, [str(us)], [str(com)])


def verify(configs: dict[str, str], live: dict[str, str], code_hash: str, sink: LiveSink) -> JsonDict:
    """Replays the saved frames under every configuration and compares with what the live engines wrote."""
    jobs = [(text, code_hash, sink.paths["us"], sink.paths["com"]) for text in configs.values()]
    with ProcessPoolExecutor(max_workers=REPLAY_PROCESSES) as pool:
        replayed = list(pool.map(_replay, jobs))
    differs = [name for name, again in zip(configs, replayed, strict=True) if again != live[name]]
    return {
        "configs": len(configs),
        "frames": dict(sink.counts),
        "identical": not differs,
        "differs": differs,
    }


def tape_lines(paths: list[str]) -> Iterator[tuple[int, str]]:
    """(receive time in microseconds, line) from recorded files. A file cut off in the middle just ends
    there."""
    for path in paths:
        try:
            with gzip.open(path, "rt") as file:
                for line in file:
                    if line.endswith("\n"):
                        yield int(line[1 : line.index(",")].split(":")[1]) // 1000, line[:-1]
        except EOFError:
            continue


def feed_lines(sink: LiveSink, us: Iterable[tuple[int, str]], com: Iterable[tuple[int, str]]) -> None:
    """Runs recorded lines, each with its receive time, through the live path: same code, no network."""
    merged = heapq.merge(((ts, 0, "us", line) for ts, line in us), ((ts, 1, "com", line) for ts, line in com))
    for _, _, venue, line in merged:
        sink.line(venue, line)


async def _watch(sink: LiveSink, seconds: float) -> None:
    started = time.monotonic()
    while (left := seconds - (time.monotonic() - started)) > 0:
        await asyncio.sleep(min(left, PROGRESS_EVERY_S))
        spent = time.monotonic() - started
        print(f"{spent / 60:5.1f} min  frames us={sink.counts['us']} com={sink.counts['com']}", flush=True)


async def _collect(sink: LiveSink, seconds: float, urls: Mapping[str, str | None]) -> None:
    pumps = [asyncio.create_task(pump(venue, sink, urls.get(venue))) for venue in ENDPOINTS]
    try:
        await _watch(sink, seconds)
    finally:
        for task in pumps:
            task.cancel()
        await asyncio.gather(*pumps, return_exceptions=True)


def run_live(
    minutes: float,
    code_hash: str,
    urls: Mapping[str, str | None] | None = None,
    tape: tuple[list[str], list[str]] | None = None,
) -> JsonDict:
    """One session: the run file as a dict. `tape` swaps the streams for recorded files."""
    runnable, skipped = split_buildable(matrix())
    fleet = Fleet(list(runnable.values()), code_hash)
    with tempfile.TemporaryDirectory(prefix="sortaquant-frames-") as folder:
        sink = LiveSink(fleet, Path(folder))
        try:
            if tape is not None:
                feed_lines(sink, tape_lines(tape[0]), tape_lines(tape[1]))
            else:
                asyncio.run(_collect(sink, minutes * 60, urls or {}))
        finally:
            sink.close()
        live = dict(zip(runnable, fleet.finish(), strict=True))
        check = verify(runnable, live, code_hash, sink)
    check["unreadable_frames"] = sink.unreadable
    return build_run(live, skipped, check, code_hash)


def write_run(run: JsonDict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(run, separators=(",", ":")) + "\n")
