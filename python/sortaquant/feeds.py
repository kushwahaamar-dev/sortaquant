"""The two public streams, read-only: Binance.US for the books and trades, Binance.com for the leading price.

Both come over one combined websocket each. A dropped connection is written down as a gap and reopened after a pause that
doubles up to 30 seconds. Nothing here can place an order: the streams are public and the code has no keys.
"""

import asyncio
import json
import time

import websockets

from sortaquant import instrument_list

BOOK_STREAMS = ("depth20@100ms", "bookTicker", "trade")
ENDPOINTS = {
    "us": "wss://stream.binance.us:9443/stream?streams=",
    "com": "wss://data-stream.binance.vision/stream?streams=",
}
SILENCE_LIMIT_S = 30
MAX_WAIT_S = 30.0


def stream_names() -> dict[str, list[str]]:
    """The stream names to subscribe to on each venue, from the engine's own instrument list."""
    pairs = instrument_list()
    leaders = sorted({leader for _, leader, _ in pairs if leader})
    return {
        "us": [f"{symbol.lower()}@{kind}" for symbol, _, _ in pairs for kind in BOOK_STREAMS],
        "com": [f"{leader.lower()}@bookTicker" for leader in leaders],
    }


class Sink:
    """Receives what the streams deliver, already stamped with the local receive time in microseconds."""

    def __init__(self) -> None:
        self._last_us = 0

    def stamp(self) -> int:
        """Receive time in microseconds, forced to rise by at least one with every call, so that two messages
        never share a time and a replay merges both venues in exactly the order they arrived."""
        self._last_us = max(time.time_ns() // 1000, self._last_us + 1)
        return self._last_us

    def message(self, venue: str, raw: str) -> None:
        self.line(venue, '{"r":%d,"m":%s}' % (self.stamp() * 1000, raw))

    def gap(self, venue: str, reason: str) -> None:
        self.line(venue, json.dumps({"r": self.stamp() * 1000, "gap": reason[:200]}))

    def line(self, venue: str, line: str) -> None:
        raise NotImplementedError


async def pump(venue: str, sink: Sink, base_url: str | None = None, streams: list[str] | None = None) -> None:
    """Reads one venue until cancelled, reconnecting after every failure."""
    url = (base_url or ENDPOINTS[venue]) + "/".join(streams or stream_names()[venue])
    wait = 1.0
    while True:
        try:
            async with websockets.connect(url, max_queue=None, ping_interval=20, open_timeout=15) as ws:
                wait = 1.0
                sink.gap(venue, "connected")
                while True:
                    raw = await asyncio.wait_for(ws.recv(), timeout=SILENCE_LIMIT_S)
                    sink.message(venue, raw if isinstance(raw, str) else raw.decode())
        except Exception as error:  # a stream can fail in many ways and every one gets the same treatment
            sink.gap(venue, f"{type(error).__name__}: {error}")
            await asyncio.sleep(wait)
            wait = min(wait * 2, MAX_WAIT_S)
