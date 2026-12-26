"""Measure the recorded tape and write docs/what-the-tape-says.md.

Usage: python3 scripts/tape_notes.py TAPE_DIR [--out docs/what-the-tape-says.md]
Every number in the note comes from this script. The note is exploratory: it uses the whole tape,
including hours the brain is later tested on, and nothing in the engine is tuned from it by hand.
"""

import argparse
import glob
import gzip
import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

Array = NDArray[np.float64]
ROOT = Path(__file__).resolve().parent.parent
INSTRUMENTS = ROOT / "engine" / "data" / "instruments-2026-12-25.json"
SEC = 1e9  # receive times are nanoseconds


class Series:
    """Rows of one stream, as float columns."""

    def __init__(self) -> None:
        self.rows: list[tuple[float, ...]] = []
        self.array: Array = np.empty((0, 0))

    def freeze(self) -> Array:
        self.array = np.array(self.rows, dtype=np.float64) if self.rows else np.empty((0, 0))
        self.rows = []
        return self.array


class Tape:
    """Book tops (r, bid, ask, bid qty, ask qty), trades (r, exchange ms, px, qty, buyer_is_maker),
    depth frames (r, bid, ask, bid value of 5 levels, ask value of 5 levels) per lower-case symbol."""

    def __init__(self) -> None:
        self.tops: dict[str, dict[str, Array]] = {"us": {}, "com": {}}
        self.trades: dict[str, dict[str, Array]] = {"us": {}, "com": {}}
        self.depth: dict[str, Array] = {}
        self.lines = {"us": 0, "com": 0}
        self.first = 0.0
        self.last = 0.0
        self.files: list[str] = []


def read_venue(venue: str, folder: Path, tape: Tape) -> None:
    tops: dict[str, Series] = defaultdict(Series)
    trades: dict[str, Series] = defaultdict(Series)
    depth: dict[str, Series] = defaultdict(Series)
    for path in sorted(glob.glob(str(folder / "*" / "*.jsonl.gz"))):
        tape.files.append(str(Path(path).relative_to(folder.parent)))
        with gzip.open(path, "rt") as handle:
            try:
                for text in handle:
                    if not text.endswith("\n") or '"stream"' not in text:
                        continue
                    try:
                        row = json.loads(text)
                    except json.JSONDecodeError:
                        continue
                    tape.lines[venue] += 1
                    r = float(row["r"])
                    tape.first = r if tape.first == 0.0 else min(tape.first, r)
                    tape.last = max(tape.last, r)
                    symbol, kind = row["m"]["stream"].split("@", 1)
                    data = row["m"]["data"]
                    if kind == "bookTicker":
                        tops[symbol].rows.append(
                            (r, float(data["b"]), float(data["a"]), float(data["B"]), float(data["A"]))
                        )
                    elif kind == "trade":
                        trades[symbol].rows.append(
                            (
                                r,
                                float(data.get("T", r / 1e6)),
                                float(data["p"]),
                                float(data["q"]),
                                float(data["m"]),
                            )
                        )
                    elif kind.startswith("depth20") and venue == "us":
                        bids, asks = data["bids"], data["asks"]
                        depth[symbol].rows.append(
                            (
                                r,
                                float(bids[0][0]),
                                float(asks[0][0]),
                                sum(float(p) * float(q) for p, q in bids[:5]),
                                sum(float(p) * float(q) for p, q in asks[:5]),
                            )
                        )
            except EOFError:
                pass
    tape.tops[venue] = {k: v.freeze() for k, v in tops.items()}
    tape.trades[venue] = {k: v.freeze() for k, v in trades.items()}
    if venue == "us":
        tape.depth = {k: v.freeze() for k, v in depth.items()}


def load(folder: Path) -> Tape:
    tape = Tape()
    read_venue("us", folder / "binance_us", tape)
    read_venue("com", folder / "binance_com", tape)
    return tape


def mid_on_grid(top: Array, grid: Array) -> Array:
    i = np.searchsorted(top[:, 0], grid, side="right") - 1
    mid: Array = (top[np.clip(i, 0, None), 1] + top[np.clip(i, 0, None), 2]) / 2
    mid[i < 0] = np.nan
    return mid


def lagged_correlations(leader: Array, follower: Array, window: int, lags: range) -> dict[int, float]:
    """Correlation of the leader's return over `window` steps with the follower's return `lag` steps later."""
    rl = np.log(leader[window:] / leader[:-window])
    rf = np.log(follower[window:] / follower[:-window])
    out: dict[int, float] = {}
    for lag in lags:
        a, b = (rl[: len(rl) - lag], rf[lag:]) if lag >= 0 else (rl[-lag:], rf[: len(rf) + lag])
        ok = ~np.isnan(a) & ~np.isnan(b)
        out[lag] = float(np.corrcoef(a[ok], b[ok])[0, 1])
    return out


def table(header: list[str], rows: list[list[str]]) -> str:
    line = "| " + " | ".join(header) + " |\n|" + "|".join(" --- " for _ in header) + "|\n"
    return line + "".join("| " + " | ".join(row) + " |\n" for row in rows)


def pairs_with_leader() -> list[tuple[str, str]]:
    instruments = json.loads(INSTRUMENTS.read_text())["instruments"]
    return [(i["symbol"].lower(), i["leader"].lower()) for i in instruments if i["leader"]]


FACTS: dict[str, float] = {}
"""The few numbers other documents quote, written to docs/tape-notes.json."""

FOCUS = ["btcusdt", "btcusd", "ethusdt", "ethusd", "solusd", "xrpusd", "adausd"]


def section_span(tape: Tape) -> str:
    start = datetime.fromtimestamp(tape.first / SEC, UTC)
    end = datetime.fromtimestamp(tape.last / SEC, UTC)
    minutes = (tape.last - tape.first) / SEC / 60
    return (
        f"Tape from {start:%Y-%m-%d %H:%M} to {end:%Y-%m-%d %H:%M} UTC, {minutes:.0f} minutes, "
        f"{tape.lines['us']:,} Binance.US lines and {tape.lines['com']:,} Binance.com lines "
        f"in {len(tape.files)} files. Times are when this Mac received each message.\n"
    )


def section_delay(tape: Tape) -> str:
    rows = []
    medians: list[float] = []
    for venue, label in (("us", "Binance.US"), ("com", "Binance.com")):
        samples = [t[:, 0] / 1e6 - t[:, 1] for t in tape.trades[venue].values() if len(t)]
        if not samples:
            continue
        delay = np.concatenate(samples)
        p = np.percentile(delay, [5, 50, 95])
        rows.append([label, f"{len(delay):,}", f"{p[0]:.0f}", f"{p[1]:.0f}", f"{p[2]:.0f}"])
        medians.append(float(p[1]))
        FACTS[f"delay_median_ms_{venue}"] = float(p[1])
        FACTS[f"delay_p95_ms_{venue}"] = float(p[2])
    text = table(["venue", "trades", "5 %", "median", "95 %"], rows)
    return (
        "Receive time minus the exchange's own trade time, in milliseconds. This mixes the network, the exchange's "
        "publishing delay and any offset between this Mac's clock and the exchange's.\n\n"
        + text
        + f"\nThe two venues reach this Mac about {abs(medians[-1] - medians[0]):.0f} ms apart at the median, so a "
        "machine near the exchange would measure about the same lead as this one, shifted by the difference in its "
        "own two delays. What this tape cannot show is how far the exchange's own publishing differs between the "
        "venues.\n"
    )


def section_lead(tape: Tape) -> str:
    start = max(min(t[0, 0] for t in tape.tops[v].values() if len(t)) for v in ("us", "com")) + SEC
    end = min(max(t[-1, 0] for t in tape.tops[v].values() if len(t)) for v in ("us", "com")) - SEC
    grid = np.arange(start, end, 5e6)
    leaders = dict(pairs_with_leader())
    rows = []
    shares: list[float] = []
    peaks: list[int] = []
    for symbol in FOCUS:
        lead = leaders[symbol]
        if symbol not in tape.tops["us"] or lead not in tape.tops["com"]:
            continue
        corr = lagged_correlations(
            mid_on_grid(tape.tops["com"][lead], grid),
            mid_on_grid(tape.tops["us"][symbol], grid),
            2,
            range(-24, 41, 2),
        )
        peak = max(corr, key=lambda k: corr[k])
        before = sum(v for k, v in corr.items() if k < 0)
        after = sum(v for k, v in corr.items() if k > 0)
        rows.append([symbol, f"{peak * 5} ms", f"{corr[peak]:.2f}", f"{after / (after + before):.2f}"])
        shares.append(after / (after + before))
        peaks.append(peak * 5)
    text = table(
        ["pair", "peak lag", "correlation at peak", "share of correlation at lags after the leader"], rows
    )
    return (
        "Correlation between the leader's mid-price return over 10 ms and the pair's return at a later lag, "
        "with the mid read every 5 ms and lags from -120 to +200 ms. A positive lag means the pair moved after the "
        "leader.\n\n"
        + text
        + f"\nThe peak lag is {min(peaks)} to {max(peaks)} ms, so at this resolution the leader and the pair "
        f"move together. {min(shares):.0%} to {max(shares):.0%} of the correlation sits at lags after the leader, "
        "which is the part a robot can use.\n"
    )


def section_follow(tape: Tape) -> str:
    leaders = dict(pairs_with_leader())
    rows = []
    tails: list[float] = []
    medians: list[float] = []
    for symbol, move_bp in (
        ("btcusdt", 1.0),
        ("btcusd", 1.0),
        ("ethusdt", 2.0),
        ("ethusd", 2.0),
        ("solusd", 3.0),
    ):
        us, lead = tape.tops["us"][symbol], tape.tops["com"][leaders[symbol]]
        delays = follow_delays(us, lead, move_bp)
        if len(delays) == 0:
            continue
        reached = delays[~np.isnan(delays)]
        p = np.percentile(reached, [25, 50, 75, 90])
        rows.append(
            [symbol, f"{move_bp:g} bp", str(len(delays)), f"{len(reached) / len(delays):.2f}"]
            + [f"{x:.0f}" for x in p]
        )
        tails.append(float(p[3]))
        medians.append(float(p[1]))
    FACTS["follow_median_ms_max"] = max(medians)
    FACTS["follow_p90_ms_min"], FACTS["follow_p90_ms_max"] = min(tails), max(tails)
    text = table(
        ["pair", "leader move", "events", "followed within 2 s", "25 %", "median", "75 %", "90 %"],
        rows,
    )
    return (
        "Event study. An event is a move of the leader's mid by at least the stated size within 100 ms (at most one "
        "per second). The delay runs from the end of that move until the pair's mid has covered half of it, in "
        "milliseconds; negative means the pair got there first.\n\n"
        + text
        + f"\nThe median pair is level with the leader. In one case in ten it is {min(tails):.0f} to "
        f"{max(tails):.0f} ms behind, and that is the window in which the leader's price is news.\n"
    )


def follow_delays(us: Array, lead: Array, move_bp: float) -> Array:
    lead_t = lead[:, 0]
    lead_mid = (lead[:, 1] + lead[:, 2]) / 2
    us_t = us[:, 0]
    us_mid = (us[:, 1] + us[:, 2]) / 2
    since = np.searchsorted(lead_t, lead_t - 100e6, side="left")
    move = (lead_mid - lead_mid[since]) / lead_mid[since] * 1e4
    delays: list[float] = []
    last = -1e18
    for i in np.where(np.abs(move) >= move_bp)[0]:
        if lead_t[i] - last < SEC:
            continue
        last = lead_t[i]
        k0 = int(np.searchsorted(us_t, lead_t[since[i]], side="right")) - 1
        if k0 < 0:
            continue
        need = 0.5 * (lead_mid[i] - lead_mid[since[i]])
        sign = np.sign(need)
        seg = us_mid[k0 + 1 : k0 + 4000]
        times = us_t[k0 + 1 : k0 + 4000]
        hit = np.where(sign * (seg - us_mid[k0]) >= abs(need))[0]
        late = (times[hit[0]] - lead_t[i]) / 1e6 if len(hit) else np.inf
        delays.append(late if late < 2000 else np.nan)
    return np.array(delays)


def section_exchange_clock(tape: Tape) -> str:
    us, com = tape.trades["us"].get("btcusdt"), tape.trades["com"].get("btcusdt")
    if us is None or com is None or len(us) < 100:
        return ""
    start = max(us[0, 1], com[0, 1]) + 1000
    end = min(us[-1, 1], com[-1, 1]) - 1000
    grid = np.arange(start, end, 5.0)
    prices = []
    for t in (com, us):
        i = np.searchsorted(t[:, 1], grid, side="right") - 1
        prices.append(t[np.clip(i, 0, None), 2])
    corr = lagged_correlations(prices[0], prices[1], 4, range(-24, 41, 2))
    peak = max(corr, key=lambda k: corr[k])
    return (
        "Same check on the exchange's own clock, using trade prices of BTCUSDT on both venues (so receive delays "
        f"drop out): peak at {peak * 5} ms, correlation {corr[peak]:.2f}, {len(us):,} Binance.US trades "
        f"against {len(com):,} on Binance.com.\n"
    )


def section_predict(tape: Tape) -> str:
    leaders = dict(pairs_with_leader())
    start = max(min(t[0, 0] for t in tape.tops[v].values() if len(t)) for v in ("us", "com")) + SEC
    end = min(max(t[-1, 0] for t in tape.tops[v].values() if len(t)) for v in ("us", "com")) - SEC
    grid = np.arange(start, end, 10e6)
    rows = []
    for symbol in FOCUS:
        us = mid_on_grid(tape.tops["us"][symbol], grid)
        lead = mid_on_grid(tape.tops["com"][leaders[symbol]], grid)
        gap = (us / lead - 1) * 1e4
        offset = slow_offset(gap, 6000)
        gone = gap - offset
        cells = [symbol, f"{np.nanstd(gone):.2f}"]
        for steps in (10, 100):
            ahead = (np.roll(us, -steps) / us - 1) * 1e4
            ahead[-steps:] = np.nan
            ok = ~np.isnan(gone) & ~np.isnan(ahead)
            x, y = -gone[ok], ahead[ok]
            slope = float(np.cov(x, y)[0, 1] / np.var(x, ddof=1))
            cells += [f"{slope:.2f}", f"{np.corrcoef(x, y)[0, 1] ** 2:.3f}"]
        rows.append(cells)
    text = table(
        ["pair", "gap sd (bp)", "slope 100 ms", "R2 100 ms", "slope 1 s", "R2 1 s"],
        rows,
    )
    return (
        "How much the leader's price says about where the pair goes next. The gap is the pair's mid over the "
        "leader's mid minus its own slow average (60 s), in basis points. The slope is how many basis points the "
        "pair's mid moves toward the leader over the next 100 ms or 1 s per basis point of gap.\n\n" + text
    )


def slow_offset(gap: Array, steps: int) -> Array:
    """Running average of the gap with a time constant of `steps` samples, starting at its first values' median."""
    out = np.empty_like(gap)
    current = float(np.nanmedian(gap[:1000]))
    weight = 1.0 / steps
    for i, value in enumerate(gap):
        if not np.isnan(value):
            current += weight * (value - current)
        out[i] = current
    return out


def section_gap(tape: Tape) -> str:
    leaders = dict(pairs_with_leader())
    start = max(min(t[0, 0] for t in tape.tops[v].values() if len(t)) for v in ("us", "com")) + SEC
    end = min(max(t[-1, 0] for t in tape.tops[v].values() if len(t)) for v in ("us", "com")) - SEC
    grid = np.arange(start, end, 1e9)
    usdt_usd = mid_on_grid(tape.tops["us"]["usdtusd"], grid)
    rows = []
    for symbol in [
        "btcusdt",
        "btcusd",
        "btcusdc",
        "ethusdt",
        "ethusd",
        "solusdt",
        "solusd",
        "xrpusdt",
        "xrpusd",
        "adausdt",
        "adausd",
    ]:
        if symbol not in tape.tops["us"] or len(tape.tops["us"][symbol]) < 100:
            continue
        gap = (
            mid_on_grid(tape.tops["us"][symbol], grid) / mid_on_grid(tape.tops["com"][leaders[symbol]], grid)
            - 1
        ) * 1e4
        chunks = np.array_split(gap, max(2, len(gap) // 600))
        medians = np.array([np.nanmedian(c) for c in chunks])
        rows.append(
            [
                symbol,
                f"{np.nanmedian(gap):.2f}",
                f"{np.nanstd(gap):.2f}",
                f"{medians.min():.2f} to {medians.max():.2f}",
            ]
        )
    text = table(["pair", "median gap (bp)", "sd (bp)", "range of 10-minute medians (bp)"], rows)
    usdt = (np.nanmedian(usdt_usd) - 1) * 1e4
    return (
        "The pair's mid over the leader's mid (Binance.com always quotes in USDT), sampled every second, in basis "
        f"points. USDTUSD on Binance.US had a median mid of {np.nanmedian(usdt_usd):.4f}, which is {usdt:.2f} bp "
        "from one dollar; that is the size of the dollar-pair gap to expect.\n\n" + text
    )


def section_trades(tape: Tape) -> str:
    horizons = [0.1, 1.0, 5.0, 30.0]
    buckets = [(0.0, 10.0), (10.0, 100.0), (100.0, 1000.0), (1000.0, 1e12)]
    sums: dict[int, list[list[float]]] = {
        b: [[] for _ in range(len(horizons) + 1)] for b in range(len(buckets))
    }
    for symbol in ["btcusdt", "btcusd", "ethusdt", "ethusd", "solusd", "xrpusd"]:
        trades, top = tape.trades["us"].get(symbol), tape.tops["us"].get(symbol)
        if trades is None or top is None or len(trades) < 50:
            continue

        def mid_at(times: Array, top: Array = top) -> Array:
            return mid_on_grid(top, times)

        sign = np.where(trades[:, 4] == 1.0, -1.0, 1.0)
        notional = trades[:, 2] * trades[:, 3]
        t0 = trades[:, 0]
        before = mid_at(t0 - 0.3 * SEC)
        valid = t0 + 31 * SEC < top[-1, 0]
        moves = [sign * (mid_at(t0) / before - 1) * 1e4] + [
            sign * (mid_at(t0 + h * SEC) / before - 1) * 1e4 for h in horizons
        ]
        for b, (low, high) in enumerate(buckets):
            pick = valid & (notional >= low) & (notional < high)
            for column, values in enumerate(moves):
                sums[b][column].extend(values[pick & ~np.isnan(values)].tolist())
    rows = []
    for b, (low, high) in enumerate(buckets):
        count = len(sums[b][0])
        if count == 0:
            continue
        label = f"{low:g} to {high:g}" if high < 1e11 else f"over {low:g}"
        rows.append([label, f"{count:,}"] + [f"{np.mean(sums[b][c]):.2f}" for c in range(len(horizons) + 1)])
    text = table(
        ["trade size (USD)", "trades", "at the trade", "+100 ms", "+1 s", "+5 s", "+30 s"],
        rows,
    )
    return (
        "Average move of the pair's mid in the trade's direction (up after a buyer-initiated trade, down after a "
        "seller-initiated one), in basis points, from the mid 300 ms before the trade arrived. BTC, ETH, SOL and "
        "XRP pairs pooled. Trade times are receive times, so the first column holds the part of the move the "
        "trade itself made.\n\n" + text
    )


def section_hours(tape: Tape) -> str:
    start = tape.first
    width = 1800.0 * SEC
    cells: dict[str, list[tuple[list[float], list[float]]]] = {}
    count = int((tape.last - start) // width) + 1
    names = ["btcusdt", "ethusdt", "solusd", "adausd"]
    for symbol in names:
        frames = tape.depth.get(symbol)
        if frames is None:
            continue
        which = ((frames[:, 0] - start) // width).astype(int)
        spread = (frames[:, 2] - frames[:, 1]) / ((frames[:, 2] + frames[:, 1]) / 2) * 1e4
        depth = (frames[:, 3] + frames[:, 4]) / 2
        cells[symbol] = [(spread[which == k].tolist(), depth[which == k].tolist()) for k in range(count)]
    rows = []
    for k in range(count):
        label = datetime.fromtimestamp((start + k * width) / SEC, UTC).strftime("%m-%d %H:%M")
        row = [label]
        for symbol in names:
            spreads, depths = cells[symbol][k] if symbol in cells else ([], [])
            row.append(
                f"{np.median(spreads):.2f} / {np.median(depths) / 1000:.1f}" if len(spreads) > 20 else ""
            )
        rows.append(row)
    text = table(["half hour from (UTC)", *[f"{n}: spread bp / depth k$" for n in names]], rows)
    return (
        "Median spread (basis points) and median size resting in the best five levels on each side (thousands of "
        "dollars, average of bid and ask) in each half hour, from the depth frames.\n\n" + text
    )


def build(tape: Tape) -> str:
    parts = [
        ("The tape", section_span(tape)),
        ("How late messages arrive", section_delay(tape)),
        (
            "How far ahead the leader runs",
            section_lead(tape) + "\n" + section_follow(tape) + "\n" + section_exchange_clock(tape),
        ),
        ("What the leader says about the next move", section_predict(tape)),
        ("The gap between Binance.US and Binance.com", section_gap(tape)),
        ("What happens after a trade", section_trades(tape)),
        ("Spread and depth through the hours", section_hours(tape)),
    ]
    text = "# What the tape says\n\nProduced by `python3 scripts/tape_notes.py`. Exploratory: nothing here is a result.\n\n"
    return text + "".join(f"## {title}\n\n{body}\n" for title, body in parts)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("tape", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "what-the-tape-says.md")
    args = parser.parse_args()
    note = build(load(args.tape))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(note)
    (args.out.parent / "tape-notes.json").write_text(json.dumps(FACTS, indent=1) + "\n")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
