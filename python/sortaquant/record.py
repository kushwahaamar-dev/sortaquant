"""Records the public streams to gzip files, one per venue and UTC hour, in the format the engine replays.

Each line is {"r": receive time in ns, "m": the raw message} or {"r": ..., "gap": reason} when a connection
was lost or opened.
"""

import asyncio
import datetime as dt
import gzip
import time
from pathlib import Path
from typing import IO

from sortaquant.feeds import ENDPOINTS, Sink, pump


class TapeSink(Sink):
    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.folder = folder
        self.started = int(time.time())
        self._open: dict[str, tuple[str, IO[str]]] = {}

    def line(self, venue: str, line: str) -> None:
        stamp = dt.datetime.now(dt.UTC).strftime("%Y%m%d/%H")
        current = self._open.get(venue)
        if current is None or current[0] != stamp:
            if current:
                current[1].close()
            path = self.folder / f"binance_{venue}" / f"{stamp}-{self.started}.jsonl.gz"
            path.parent.mkdir(parents=True, exist_ok=True)
            current = (stamp, gzip.open(path, "at", compresslevel=5))  # noqa: SIM115 - open until the hour changes
            self._open[venue] = current
        current[1].write(line + "\n")

    def flush(self) -> None:
        for _, file in self._open.values():
            file.flush()

    def close(self) -> None:
        for _, file in self._open.values():
            file.close()


async def _record(sink: TapeSink, seconds: float | None) -> None:
    pumps = [asyncio.create_task(pump(venue, sink)) for venue in ENDPOINTS]
    try:
        waited = 0.0
        while seconds is None or waited < seconds:
            await asyncio.sleep(5)
            waited += 5
            sink.flush()
    finally:
        for task in pumps:
            task.cancel()
        await asyncio.gather(*pumps, return_exceptions=True)


def record(folder: Path, minutes: float | None = None) -> None:
    """Records until interrupted, or for `minutes`."""
    sink = TapeSink(folder)
    try:
        asyncio.run(_record(sink, minutes * 60 if minutes else None))
    except KeyboardInterrupt:
        pass
    finally:
        sink.close()
