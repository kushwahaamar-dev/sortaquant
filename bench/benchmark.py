"""Repeatable performance benchmark for sortaquant hot paths."""

from __future__ import annotations

import cProfile
import io
import pstats
import statistics
import time
from typing import Callable, Tuple

import numpy as np

from sortaquant.adapters.replay import MarketReplayAdapter
from sortaquant.core.orderbook import OrderBookL2
from sortaquant.sim.simulator import TickSimulator
from sortaquant.validation.walk_forward import WalkForwardValidator


def time_fn(fn: Callable[[], None], runs: int = 7, warmup: int = 1) -> Tuple[float, float, float]:
    """Returns (median_ms, min_ms, max_ms) over `runs` executions."""
    for _ in range(warmup):
        fn()
    times_ms = []
    for _ in range(runs):
        t0 = time.perf_counter()
        fn()
        times_ms.append((time.perf_counter() - t0) * 1000.0)
    return statistics.median(times_ms), min(times_ms), max(times_ms)


def bench_tick_sim(n_ticks: int = 2000) -> Callable[[], None]:
    bbos, trades = MarketReplayAdapter.generate_synthetic_regime_dataset(n_ticks=n_ticks, seed=42)

    def _run() -> None:
        sim = TickSimulator(symbol="BTCFDUSD", maker_fee_bps=0.0)
        sim.run_tape(bbos, trades)
        _ = sim.summarize()

    return _run


def bench_walk_forward(n_ticks: int = 1000) -> Callable[[], None]:
    bbos, trades = MarketReplayAdapter.generate_synthetic_regime_dataset(n_ticks=n_ticks, seed=42)

    def _run() -> None:
        wf = WalkForwardValidator(n_splits=3, purge_window_ticks=20, embargo_window_ticks=20)
        _ = wf.run_walk_forward(bbos, trades)

    return _run


def bench_orderbook(n_ticks: int = 5000, n_levels: int = 20) -> Callable[[], None]:
    rng = np.random.default_rng(42)
    snapshots = []
    mid = 60000.0
    for i in range(n_ticks):
        mid += float(rng.normal(0.0, 1.0))
        bids = [(round(mid - 0.5 - k * 0.5, 2), float(rng.uniform(0.1, 5.0))) for k in range(n_levels)]
        asks = [(round(mid + 0.5 + k * 0.5, 2), float(rng.uniform(0.1, 5.0))) for k in range(n_levels)]
        snapshots.append((bids, asks, 1_700_000_000_000_000_000 + i * 100_000_000))

    def _run() -> None:
        ob = OrderBookL2("BTCUSDT")
        for bids, asks, ts in snapshots:
            ob.set_snapshot(bids, asks, timestamp_ns=ts)
            _ = ob.get_bbo()
            _ = ob.get_depth_volume(levels=5)
            _ = ob.get_imbalance(levels=5)

    return _run


def main() -> None:
    benchmarks = [
        ("tick_sim_2000", bench_tick_sim(2000), 7),
        ("walk_forward_1000", bench_walk_forward(1000), 5),
        ("orderbook_5000x20", bench_orderbook(5000, 20), 7),
    ]

    print("=== sortaquant benchmark ===")
    for name, fn, runs in benchmarks:
        med, lo, hi = time_fn(fn, runs=runs, warmup=1)
        print(f"{name:22s} runs={runs}  median={med:8.2f} ms  range=[{lo:7.2f}, {hi:7.2f}] ms")

    print("\n=== cProfile top 15 cumulative (tick_sim_2000) ===")
    prof = cProfile.Profile()
    fn = bench_tick_sim(2000)
    prof.enable()
    fn()
    prof.disable()
    buf = io.StringIO()
    pstats.Stats(prof, stream=buf).sort_stats("tottime").print_stats(15)
    print(buf.getvalue())

    print("=== cProfile top 10 tottime (walk_forward_1000) ===")
    prof2 = cProfile.Profile()
    fn2 = bench_walk_forward(1000)
    prof2.enable()
    fn2()
    prof2.disable()
    buf2 = io.StringIO()
    pstats.Stats(prof2, stream=buf2).sort_stats("tottime").print_stats(10)
    print(buf2.getvalue())


if __name__ == "__main__":
    main()
