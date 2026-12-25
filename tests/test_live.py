import asyncio
import json
import socket
import threading
from pathlib import Path

import pytest
import websockets
from sortaquant import Fleet, config_problem, generate_test_tape, replay_lines
from sortaquant.live import LiveSink, feed_lines, run_live, verify
from sortaquant.runfile import HEADLINE, matrix, session_path, split_buildable

SYMBOLS = ["BTCUSD", "ETHUSDT", "USDCUSD"]
PORTS = range(42050, 42060)


def free_ports(count: int) -> list[int]:
    """Ports in the range set aside for this project that nobody is listening on right now."""
    free = []
    for port in PORTS:
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", port)) != 0:
                free.append(port)
    assert len(free) >= count, "ports 42050 to 42059 are all busy"
    return free[:count]


def receive_time_us(line: str) -> int:
    return int(line[1 : line.index(",")].split(":")[1]) // 1000


def stamped(lines: list[str]) -> list[tuple[int, str]]:
    return [(receive_time_us(line), line) for line in lines]


def test_the_matrix_names_every_configuration_once() -> None:
    names = list(matrix())
    assert len(names) == len(set(names)) == 5 * 3 * 2
    assert HEADLINE in names


def test_only_what_is_built_runs_and_the_rest_says_why(tmp_path: Path) -> None:
    runnable, skipped = split_buildable(matrix())
    assert set(runnable) == {"plain-strict-free", "plain-strict-jan"}
    assert all("not built yet" in reason for reason in skipped.values())
    assert config_problem('{"latency_us": -1}') is not None


def test_fleet_gives_the_same_bytes_as_replaying_the_same_lines(tmp_path: Path) -> None:
    us, com = generate_test_tape(SYMBOLS, 1500, 5)
    configs = list(split_buildable(matrix())[0].values())
    fleet = Fleet(configs, "h")
    sink = LiveSink(fleet, tmp_path)
    feed_lines(sink, stamped(us), stamped(com))
    sink.close()
    live = fleet.finish()
    assert live == [replay_lines(config, "h", us, com) for config in configs]
    assert any(json.loads(text)["fills"] for text in live)


def test_a_line_that_cannot_be_read_is_counted_in_every_engine() -> None:
    fleet = Fleet(['{"fees": "january2027"}', "{}"], "h")
    assert fleet.feed_line("us", "not json") is False
    assert [json.loads(text)["bad_lines"] for text in fleet.finish()] == [1, 1]


def test_session_paths_follow_the_rust_layout() -> None:
    assert session_path(0) == "sessions/1970/01/01/0000.json"
    assert session_path(1_798_194_149_000_000) == "sessions/2026/12/25/1022.json"
    assert session_path(1_800_014_400_000_000) == "sessions/2027/01/15/1200.json"
    assert session_path(1_709_164_800_000_000) == "sessions/2024/02/29/0000.json"


def frames(lines: list[str]) -> list[str]:
    """The `m` part of recorded lines, which is what a combined stream sends."""
    return [json.dumps(json.loads(line)["m"]) for line in lines if '"m"' in line]


class FakeExchange:
    """Serves recorded frames on two local ports. The first Binance.US connection is cut after a few
    frames."""

    def __init__(self, us: list[str], com: list[str]) -> None:
        self.ports = dict(zip(("us", "com"), free_ports(2), strict=True))
        self.frames = {"us": us, "com": com}
        self.connections = {"us": 0, "com": 0}
        self.loop = asyncio.new_event_loop()
        self.ready = threading.Event()
        self.stopped = asyncio.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._serve())

    async def _serve(self) -> None:
        async def handler_for(venue: str):  # type: ignore[no-untyped-def]
            async def handler(ws: websockets.ServerConnection) -> None:
                self.connections[venue] += 1
                first = self.connections[venue] == 1
                for i, frame in enumerate(self.frames[venue]):
                    if venue == "us" and first and i == 40:
                        await ws.close(code=1011)
                        return
                    await ws.send(frame)
                    await asyncio.sleep(0.0005)
                await asyncio.sleep(60)

            return handler

        async with (
            websockets.serve(await handler_for("us"), "127.0.0.1", self.ports["us"]),
            websockets.serve(await handler_for("com"), "127.0.0.1", self.ports["com"]),
        ):
            self.ready.set()
            await self.stopped.wait()

    def __enter__(self) -> "FakeExchange":
        self.thread.start()
        assert self.ready.wait(5)
        return self

    def __exit__(self, *_: object) -> None:
        self.loop.call_soon_threadsafe(self.stopped.set)
        self.thread.join(5)


def test_live_runner_survives_a_dropped_connection_and_matches_its_own_replay() -> None:
    us, com = generate_test_tape(SYMBOLS, 600, 9)
    with FakeExchange(frames(us), frames(com)) as exchange:
        urls = {venue: f"ws://127.0.0.1:{port}/stream?streams=" for venue, port in exchange.ports.items()}
        run = run_live(0.12, "h", urls)
    assert exchange.connections["us"] >= 2, "the runner should have reconnected"
    reasons = [gap["reason"] for gap in run["feed"][0]["gaps"]]
    assert reasons[0] == "connected" and len(reasons) >= 3
    assert any("ConnectionClosed" in reason for reason in reasons)
    assert run["check"]["identical"] is True
    assert run["check"]["frames"]["us"] > 100
    names = [r["name"] for r in run["runs"]]
    assert names == ["plain-strict-free", "plain-strict-jan"]
    assert "fills" in run["runs"][0] and "fills" not in run["runs"][1]


def test_a_session_that_differs_from_its_replay_is_reported(tmp_path: Path) -> None:
    us, com = generate_test_tape(SYMBOLS, 300, 3)
    configs = {"plain-strict-free": matrix()["plain-strict-free"]}
    fleet = Fleet(list(configs.values()), "h")
    sink = LiveSink(fleet, tmp_path)
    feed_lines(sink, stamped(us), stamped(com))
    sink.close()
    live = dict(zip(configs, fleet.finish(), strict=True))
    assert verify(configs, live, "h", sink)["identical"] is True
    tampered = {name: text.replace('"bad_lines": 0', '"bad_lines": 1') for name, text in live.items()}
    assert tampered != live
    result = verify(configs, tampered, "h", sink)
    assert result["identical"] is False and result["differs"] == ["plain-strict-free"]


def test_two_frames_never_share_a_receive_time_even_if_the_clock_stands_still(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import sortaquant.feeds as feeds

    monkeypatch.setattr(feeds.time, "time_ns", lambda: 1_800_000_000_000_000_000)
    sink = feeds.Sink()
    stamps = [sink.stamp() for _ in range(5)]
    assert stamps == sorted(set(stamps)) and len(stamps) == 5
