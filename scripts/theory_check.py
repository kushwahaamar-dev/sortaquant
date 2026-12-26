"""A market with a known answer, run through the engine, to see whether its money agrees with
arithmetic.

The mid price is a random walk, the book keeps a half spread of two ticks, and trades arrive at
random at the best price on a random side, whatever the price does. A maker quoting at the best
price in that market learns nothing from being filled, so with no quote delay each fill is worth one
half spread against the mid, at every horizon. Independently of that, the ledger must satisfy

    net at mid = sum over fills of (side * qty * (mid at the fill - fill price)) - fees + inventory result

where the inventory result is the position times each change of the mid, summed over the tape. The
mid and the fill times come from the tape the script wrote, the quantities and prices from the
engine.

Other markets add information: after every trade the mid moves one or three ticks the way the trade
went. A fill is then worth the half spread less that push.

    uv run python scripts/theory_check.py [--minutes 120] [--out docs/theory-check.json]
"""

import argparse
import json
import random
from itertools import pairwise
from pathlib import Path
from typing import Any

from sortaquant import replay_lines

JsonDict = dict[str, Any]

SYMBOL = "SOLUSD"
TICK = 0.01
START_TICKS = 12_000
HALF_SPREAD_TICKS = 2
STEP_NS = 100_000_000
START_NS = 1_798_300_000_000_000_000
MOVE_CHANCE = 0.3
TRADES_PER_SECOND = 3.0
HORIZON_NAMES = ("100 ms", "1 s", "5 s", "30 s", "5 min")


def price(ticks: int) -> str:
    return f"{ticks * TICK:.8f}"


def book_lines(r: int, mid: int, rng: random.Random, update_id: int) -> list[str]:
    bid, ask = mid - HALF_SPREAD_TICKS, mid + HALF_SPREAD_TICKS
    bq, aq = rng.uniform(0.2, 1.0), rng.uniform(0.2, 1.0)
    ticker = {
        "u": update_id,
        "s": SYMBOL,
        "b": price(bid),
        "B": f"{bq:.8f}",
        "a": price(ask),
        "A": f"{aq:.8f}",
    }
    bids = [[price(bid - i), f"{bq if i == 0 else rng.uniform(0.2, 1.0):.8f}"] for i in range(5)]
    asks = [[price(ask + i), f"{aq if i == 0 else rng.uniform(0.2, 1.0):.8f}"] for i in range(5)]
    depth = {"lastUpdateId": update_id, "bids": bids, "asks": asks}
    stream = SYMBOL.lower()
    return [
        json.dumps({"r": r, "m": {"stream": f"{stream}@bookTicker", "data": ticker}}, separators=(",", ":")),
        json.dumps(
            {"r": r + 1000, "m": {"stream": f"{stream}@depth20@100ms", "data": depth}}, separators=(",", ":")
        ),
    ]


def trade_line(r: int, trade_id: int, ticks: int, qty: float, seller_hits_bid: bool) -> str:
    data = {
        "e": "trade", "E": r // 1_000_000, "s": SYMBOL, "t": trade_id, "p": price(ticks), "q": f"{qty:.8f}",
        "T": r // 1_000_000, "m": seller_hits_bid, "M": True,
    }  # fmt: skip
    return json.dumps(
        {"r": r, "m": {"stream": f"{SYMBOL.lower()}@trade", "data": data}}, separators=(",", ":")
    )


def make_tape(minutes: int, seed: int, push_ticks: int) -> tuple[list[str], list[tuple[int, int]]]:
    """One pair, a frame every 100 ms, and the mid in ticks from each receive time on.

    `push_ticks` is how far a trade moves the mid the way the trade went."""
    rng = random.Random(seed)
    lines = [json.dumps({"r": START_NS, "gap": "connected"})]
    mid, trade_id, update_id = START_TICKS, 1000, 1
    mids = [(START_NS, mid)]
    for step in range(minutes * 600):
        r = START_NS + (step + 1) * STEP_NS
        if rng.random() < MOVE_CHANCE:
            mid += rng.choice((-1, 1))
        lines += book_lines(r, mid, rng, update_id)
        mids.append((r, mid))
        update_id += 1
        arrivals = sorted(rng.random() for _ in range(_poisson(rng, TRADES_PER_SECOND * 0.1)))
        for offset in arrivals:
            at = r + 2_000_000 + int(offset * (STEP_NS - 4_000_000))
            sell = rng.random() < 0.5
            ticks = mid - HALF_SPREAD_TICKS if sell else mid + HALF_SPREAD_TICKS
            trade_id += 1
            lines.append(trade_line(at, trade_id, ticks, rng.uniform(0.3, 1.5), sell))
            if push_ticks:
                mid += -push_ticks if sell else push_ticks
                update_id += 1
                lines += book_lines(at + 500_000, mid, rng, update_id)
                mids.append((at + 500_000, mid))
    return lines, mids


def _poisson(rng: random.Random, mean: float) -> int:
    limit, k, p = 2.718281828459045**-mean, 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def run(
    minutes: int, seed: int, push_ticks: int, rule: str, fees: str, latency_us: int
) -> tuple[JsonDict, list[tuple[int, int]]]:
    lines, mids = make_tape(minutes, seed, push_ticks)
    # The check is about the engine's arithmetic, so the account's order limits are lifted.
    config = json.dumps(
        {
            "queue_rule": rule,
            "fees": fees,
            "latency_us": latency_us,
            "pairs": [SYMBOL],
            "orders_per_10s": 1_000_000,
            "orders_per_day": 1_000_000,
        }
    )
    session = json.loads(
        replay_lines(config, "theory", lines, [json.dumps({"r": START_NS, "gap": "connected"})])
    )
    return session, mids


def predicted_markout_bp(fills: list[JsonDict], push_ticks: int) -> list[float]:
    """The expected markout of each fill: (half spread - push) over the fill price."""
    return [(HALF_SPREAD_TICKS - push_ticks) * TICK / float(f["price"]) * 1e4 for f in fills]


def mid_at(mids: list[tuple[int, int]], t_us: int) -> int:
    """The mid in ticks the last book message at or before this time (in microseconds) showed."""
    lo, hi = 0, len(mids) - 1
    while lo < hi:
        middle = (lo + hi + 1) // 2
        if mids[middle][0] // 1000 <= t_us:
            lo = middle
        else:
            hi = middle - 1
    return mids[lo][1]


def summarize(session: JsonDict, mids: list[tuple[int, int]], push_ticks: int) -> JsonDict:
    fills = [f for f in session["fills"] if f["kind"] == "maker"]
    pair = session["pairs"][0]
    sign = {"buy": 1, "sell": -1}
    capture = sum(
        sign[f["side"]] * float(f["qty"]) * (mid_at(mids, f["t_us"]) * TICK - float(f["price"]))
        for f in session["fills"]
    )
    fees = sum(float(f["fee_quote"]) for f in session["fills"])
    final_mid = mids[-1][1] * TICK
    marked = float(pair["cash_quote"]) + float(pair["position"]) * final_mid
    inventory = 0.0
    position, at = 0.0, 0
    rows = session["fills"]
    for (_, m0), (r1, m1) in pairwise(mids):
        while at < len(rows) and rows[at]["t_us"] <= r1 // 1000:
            position = float(rows[at]["position_after"])
            at += 1
        inventory += position * (m1 - m0) * TICK
    horizons = []
    for h, name in enumerate(HORIZON_NAMES):
        got = [
            (f["markout_own_bp"][h], expected)
            for f, expected in zip(fills, predicted_markout_bp(fills, push_ticks), strict=True)
            if f["markout_own_bp"][h] is not None
        ]
        diffs = [m - p for m, p in got]
        mean = sum(diffs) / len(diffs)
        sd = (sum((d - mean) ** 2 for d in diffs) / (len(diffs) - 1)) ** 0.5
        horizons.append(
            {
                "horizon": name,
                "fills": len(diffs),
                "measured_bp": sum(m for m, _ in got) / len(got),
                "predicted_bp": sum(p for _, p in got) / len(got),
                "difference_bp": mean,
                "standard_error_bp": sd / len(diffs) ** 0.5,
            }
        )
    return {
        "maker_fills": len(fills),
        "unwind_fills": len(session["fills"]) - len(fills),
        "markouts": horizons,
        "measured_net_at_mid": marked,
        "spread_capture_less_fees": capture - fees,
        "inventory_result": inventory,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=int, default=120)
    parser.add_argument("--seeds", type=int, default=4)
    parser.add_argument("--out", type=Path, default=Path("docs/theory-check.json"))
    args = parser.parse_args()
    cases = [
        ("no information, no delay, touch rule", 0, "touch", "making_is_free", 0),
        ("no information, no delay, strict rule", 0, "strict", "making_is_free", 0),
        ("a trade moves the mid one tick, no delay, strict rule", 1, "strict", "making_is_free", 0),
        ("a trade moves the mid three ticks, no delay, strict rule", 3, "strict", "making_is_free", 0),
        ("no information, 100 ms delay, strict rule", 0, "strict", "making_is_free", 100_000),
        ("no information, no delay, strict rule, January fees", 0, "strict", "january2027", 0),
    ]  # fmt: skip
    out = []
    for label, push, rule, fees, latency in cases:
        runs = []
        for seed in range(args.seeds):
            session, mids = run(args.minutes, seed, push, rule, fees, latency)
            runs.append(summarize(session, mids, push))
        out.append({"label": label, "push_ticks": push, "rule": rule, "latency_us": latency, "runs": runs})
        print(label, flush=True)
    args.out.write_text(json.dumps({"minutes": args.minutes, "cases": out}, indent=1) + "\n")


if __name__ == "__main__":
    main()
