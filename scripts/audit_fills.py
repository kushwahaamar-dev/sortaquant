"""Follows randomly chosen maker fills of the headline configuration back to the raw tape.

The engine's own code is not used to judge a fill. For each fill this reads the raw lines of the pair around
it and asks:

  * Was there a trade at the fill's receive time, on the right side, at the order's price or through it, big
    enough for the fill?
  * Was the order's price the best price on its side shortly before the fill?
  * How old was the last book message when the fill happened?
  * Does the mid the raw book shows 0.1, 1 and 5 seconds later give the markout the engine reports?

    uv run python scripts/audit_fills.py --us F... --com F... --grid docs/exploratory-grid.json --count 20
    --out docs/fill-audit.json
"""

import argparse
import bisect
import glob
import json
import random
from pathlib import Path
from typing import Any

from explore import CHUNK_US, STUDY_LATENCY_US, config_name, grid, merged_lines
from sortaquant import Fleet
from sortaquant.live import tape_lines

JsonDict = dict[str, Any]

HEADLINE = config_name("plain", "strict", STUDY_LATENCY_US, "making_is_free")
LOOK_BACK_US = 60_000_000
HORIZONS_US = (100_000, 1_000_000, 5_000_000)
MARKOUT_TOLERANCE_BP = 0.5


def choose(grid_file: JsonDict, count: int, seed: int) -> list[tuple[int, str, int]]:
    """(chunk, pair, which maker fill of that pair in that chunk), drawn uniformly over all maker fills."""
    pool = [
        (chunk, pair, k)
        for chunk, rows in enumerate(grid_file["pairs"][HEADLINE])
        for pair, row in rows.items()
        for k in range(int(row[1]))
    ]
    return sorted(random.Random(seed).sample(pool, count))


def chunk_fills(us: list[str], com: list[str], first_us: int, chunks: set[int]) -> dict[int, list[JsonDict]]:
    """The maker fills of the headline configuration in each asked-for stretch, in one pass over the tape."""
    config = json.dumps(grid()[HEADLINE])
    done: dict[int, list[JsonDict]] = {}
    fleet: Fleet | None = None
    current = -1

    def close() -> None:
        assert fleet is not None
        session: JsonDict = json.loads(fleet.finish()[0])
        done[current] = [f for f in session["fills"] if f["kind"] == "maker"]

    for ts, _, venue, line in merged_lines(us, com):
        chunk = (ts - first_us) // CHUNK_US
        if chunk > max(chunks):
            break
        if chunk != current:
            if fleet is not None:
                close()
            fleet = Fleet([config], "audit") if chunk in chunks else None
            current = chunk
        if fleet is not None:
            fleet.feed_line(venue, line)
    if fleet is not None:
        close()
    return done


def raw_window(us: list[str], windows: dict[str, list[tuple[int, int]]]) -> dict[str, JsonDict]:
    """For each pair, its raw trades and top of book with receive times, inside the windows asked for."""
    found: dict[str, JsonDict] = {s: {"book": [], "trades": []} for s in windows}
    marks = {s.lower(): s for s in windows}
    low = min(a for spans in windows.values() for a, _ in spans)
    high = max(b for spans in windows.values() for _, b in spans)
    for ts, line in tape_lines(us):
        if ts < low:
            continue
        if ts > high:
            break
        start = line.find('"stream":"')
        if start < 0:
            continue
        stream = line[start + 10 : line.index('"', start + 10)]
        name, _, kind = stream.partition("@")
        symbol = marks.get(name)
        if symbol is None or not any(a <= ts <= b for a, b in windows[symbol]):
            continue
        data = json.loads(line)["m"]["data"]
        if kind == "bookTicker":
            found[symbol]["book"].append((ts, float(data["b"]), float(data["a"]), "ticker"))
        elif kind.startswith("depth20"):
            found[symbol]["book"].append((ts, float(data["bids"][0][0]), float(data["asks"][0][0]), "depth"))
        elif kind == "trade":
            found[symbol]["trades"].append(
                (ts, int(data["t"]), float(data["p"]), float(data["q"]), bool(data["m"]))
            )
    return found


def mid_after(book: list[tuple[int, float, float, str]], times: list[int], t_us: int) -> float | None:
    index = bisect.bisect_right(times, t_us) - 1
    if index < 0:
        return None
    _, bid, ask, _ = book[index]
    return (bid + ask) / 2


def examine(fill: JsonDict, raw: JsonDict) -> JsonDict:
    t, side, px, qty = fill["t_us"], fill["side"], float(fill["price"]), float(fill["qty"])
    book = raw["book"]
    times = [row[0] for row in book]
    trades_now = [tr for tr in raw["trades"] if tr[0] == t]
    right_side = [tr for tr in trades_now if tr[4] == (side == "buy")]
    reaches = [tr for tr in right_side if (tr[2] <= px if side == "buy" else tr[2] >= px)]
    trade = reaches[0] if reaches else None
    before = bisect.bisect_left(times, t)
    last = book[before - 1] if before else None
    recent = [row for row in book[:before] if row[0] >= t - LOOK_BACK_US]
    best = [row[1] if side == "buy" else row[2] for row in recent]
    on_best = px in best
    last_best_time = max((row[0] for row, p in zip(recent, best, strict=True) if p == px), default=None)
    markouts = []
    for h, horizon in enumerate(HORIZONS_US):
        mid = mid_after(book, times, t + horizon)
        mine = None if mid is None else (1 if side == "buy" else -1) * (mid - px) / px * 1e4
        theirs = fill["markout_own_bp"][h]
        markouts.append({"mine_bp": mine, "engine_bp": theirs})
    ok_markouts = all(
        m["mine_bp"] is None
        or m["engine_bp"] is None
        or abs(m["mine_bp"] - m["engine_bp"]) <= MARKOUT_TOLERANCE_BP
        for m in markouts
    )
    best_now = None if last is None else (last[1] if side == "buy" else last[2])
    checks = {
        "trade_at_that_instant": trade is not None,
        "trade_big_enough": trade is not None and trade[3] + 1e-12 >= qty,
        "price_was_best_recently": on_best,
        "book_age_ms": None if last is None else (t - last[0]) / 1000,
        "markouts_agree": ok_markouts,
    }
    return {
        "pair": fill["pair"],
        "t_us": t,
        "side": side,
        "price": px,
        "qty": qty,
        "trade": None if trade is None else {"id": trade[1], "price": trade[2], "qty": trade[3]},
        "best_price_just_before": best_now,
        "last_time_best_ms_before": None if last_best_time is None else (t - last_best_time) / 1000,
        "markouts": markouts,
        "checks": checks,
        "passed": all(
            [
                checks["trade_at_that_instant"],
                checks["trade_big_enough"],
                checks["price_was_best_recently"],
                checks["markouts_agree"],
            ]
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--us", nargs="+", required=True)
    parser.add_argument("--com", nargs="+", required=True)
    parser.add_argument("--grid", type=Path, default=Path("docs/exploratory-grid.json"))
    parser.add_argument("--count", type=int, default=20)
    parser.add_argument("--seed", type=int, default=20261225)
    parser.add_argument("--out", type=Path, default=Path("docs/fill-audit.json"))
    args = parser.parse_args()
    us = sorted(p for pattern in args.us for p in glob.glob(pattern))
    com = sorted(p for pattern in args.com for p in glob.glob(pattern))
    grid_file = json.loads(args.grid.read_text())
    picks = choose(grid_file, args.count, args.seed)
    by_chunk = chunk_fills(us, com, grid_file["first_us"], {c for c, _, _ in picks})
    chosen: list[JsonDict] = []
    for chunk, pair, k in picks:
        chosen.append([f for f in by_chunk[chunk] if f["pair"] == pair][k])
    windows: dict[str, list[tuple[int, int]]] = {}
    for f in chosen:
        span = (f["t_us"] - LOOK_BACK_US - 1_000_000, f["t_us"] + max(HORIZONS_US) + 1_000_000)
        windows.setdefault(f["pair"], []).append(span)
    raw = raw_window(us, windows)
    audited = [examine(f, raw[f["pair"]]) for f in chosen]
    args.out.write_text(json.dumps({"seed": args.seed, "fills": audited}, indent=1) + "\n")
    print(f"{sum(a['passed'] for a in audited)} of {len(audited)} fills passed")


if __name__ == "__main__":
    main()
