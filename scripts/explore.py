"""Runs every strategy, queue rule, delay and fee table over the recorded tape, one 10-minute session
at a time.

Only totals are written, never market data. The tape is development data, so everything this makes
is exploratory.

    uv run python scripts/explore.py run   --us F... --com F... --chunks 17 --part 0/4 --out part0.json
    uv run python scripts/explore.py calibrate --us F... --com F... --chunks 99
    uv run python scripts/explore.py merge part0.json part1.json ... --out docs/exploratory-grid.json
    uv run python scripts/explore.py sensitivity --us F... --com F... --chunks 17
    uv run python scripts/explore.py delay --us F... --com F...
"""

import argparse
import glob
import gzip
import heapq
import json
from pathlib import Path
from typing import Any

from sortaquant import Fleet
from sortaquant.live import tape_lines
from sortaquant.runfile import CALM_MAX_RANGE_BP, COIN_SHARE, FEES, RULES, STRATEGIES, summarize

JsonDict = dict[str, Any]

CHUNK_US = 10 * 60 * 1_000_000
LATENCIES_US = (10_000, 100_000, 500_000)
STUDY_LATENCY_US = 100_000
CODE_HASH = "exploratory"
LEADER_EDGES_BP = (0.5, 1.0, 2.0)
"""Tried next to the leader's own setting (0: moved as soon as fair value passes the quote), and reported as a
sensitivity check, not chosen from."""
DELAY_CHECK_US = (0, 1_000, 10_000, 100_000)
CALM_CANDIDATES_BP = (2.0, 5.0, 10.0, 20.0, 40.0)
HORIZONS = (100_000, 1_000_000, 5_000_000, 30_000_000, 300_000_000)
PAIR_KEYS = (
    "net",
    "maker_n",
    "maker_notional",
    "unwind_n",
    "unwind_notional",
    "own_1s_sum",
    "own_1s_n",
    "through_n",
    "orders",
)


def config_name(strategy: str, rule: str, latency_us: int, fees: str) -> str:
    return f"{strategy}-{rule}-{latency_us // 1000}ms-{FEES[fees]}"


def grid() -> dict[str, JsonDict]:
    configs: dict[str, JsonDict] = {}
    for strategy in STRATEGIES:
        for rule in RULES:
            for latency_us in LATENCIES_US:
                for fees in FEES:
                    config: JsonDict = {
                        "strategy": strategy,
                        "queue_rule": rule,
                        "fees": fees,
                        "latency_us": latency_us,
                    }
                    if strategy == "coin":
                        config["coin_share"] = COIN_SHARE
                    if strategy == "calm":
                        config["calm_max_range_bp"] = CALM_MAX_RANGE_BP
                    configs[config_name(strategy, rule, latency_us, fees)] = config
    return configs


def zero() -> JsonDict:
    return {
        "net": 0.0,
        "fees": 0.0,
        "maker": {
            "n": 0,
            "through": 0,
            "notional": 0.0,
            "own_sum": [0.0] * 5,
            "own_n": [0] * 5,
            "leader_sum": [0.0] * 5,
            "leader_n": [0] * 5,
        },
        "unwind": {"n": 0, "notional": 0.0},
        "orders": 0,
        "quoting_us": 0,
        "stale_us": 0,
        "pair_time_us": 0,
        "end_inventory_quote": 0.0,
    }  # fmt: skip


def totals(session: JsonDict) -> tuple[JsonDict, dict[str, list[float]]]:
    """One session as a total over pairs, and per pair the few numbers the pair table needs."""
    summary = summarize(session)
    total = zero()
    rows: dict[str, list[float]] = {}
    ends = {m["pair"]: m for m in session["minutes"]}
    for pair in session["pairs"]:
        symbol = pair["symbol"]
        fills = summary["fills"].get(symbol, {})
        maker = fills.get(
            "maker", {"n": 0, "through": 0, "notional": 0.0, "own_sum": [0.0] * 5, "own_n": [0] * 5}
        )
        unwind = fills.get("unwind", {"n": 0, "notional": 0.0})
        net = float(pair["net_quote"])
        fees = float(pair["maker_fee_quote"]) + float(pair["taker_fee_quote"])
        total["net"] += net
        total["fees"] += fees
        total["maker"]["n"] += maker["n"]
        total["maker"]["through"] += maker["through"]
        total["maker"]["notional"] += maker["notional"]
        for key in ("own_sum", "own_n", "leader_sum", "leader_n"):
            for h, value in enumerate(maker.get(key, [0] * 5)):
                total["maker"][key][h] += value
        total["unwind"]["n"] += unwind["n"]
        total["unwind"]["notional"] += unwind["notional"]
        last = ends.get(symbol)
        if last:
            total["end_inventory_quote"] += abs(float(last["position_end"]) * float(last["mid_close"]))
        quoting = summary["quoting"].get(symbol)
        if quoting:
            total["orders"] += quoting["orders_sent"]
            total["quoting_us"] += quoting["bid_quote_us"] + quoting["ask_quote_us"]
            total["stale_us"] += quoting["stale_us"]
            total["pair_time_us"] += quoting["minutes"] * 60_000_000
        rows[symbol] = [
            net,
            maker["n"],
            maker["notional"],
            unwind["n"],
            unwind["notional"],
            maker["own_sum"][1],
            maker["own_n"][1],
            maker["through"],
            quoting["orders_sent"] if quoting else 0,
        ]
    return total, rows


def merged_lines(us: list[str], com: list[str]) -> Any:
    return heapq.merge(
        ((ts, 0, "us", line) for ts, line in tape_lines(us)),
        ((ts, 1, "com", line) for ts, line in tape_lines(com)),
    )


def expand(patterns: list[str]) -> list[str]:
    return sorted(path for pattern in patterns for path in glob.glob(pattern))


def replay_chunks(
    us: list[str], com: list[str], chunks: int, configs: dict[str, JsonDict], detailed: set[str]
) -> JsonDict:
    """Every configuration over each stretch, as separate sessions. `detailed` also keeps per-pair rows."""
    names = list(configs)
    first = next(tape_lines(us))[0]
    results: dict[str, list[JsonDict]] = {name: [] for name in names}
    pair_rows: dict[str, list[dict[str, list[float]]]] = {name: [] for name in detailed}
    chunk_messages: list[int] = []
    fleet: Fleet | None = None
    current = -1
    count = 0

    def close() -> None:
        assert fleet is not None
        for name, text in zip(names, fleet.finish(), strict=True):
            total, rows = totals(json.loads(text))
            results[name].append(total)
            if name in detailed:
                pair_rows[name].append(rows)
        chunk_messages.append(count)

    for ts, _, venue, line in merged_lines(us, com):
        chunk = (ts - first) // CHUNK_US
        if chunk >= chunks:
            break
        if chunk != current:
            if fleet is not None:
                close()
            fleet = Fleet([json.dumps(configs[n]) for n in names], CODE_HASH)
            current, count = chunk, 0
        assert fleet is not None
        fleet.feed_line(venue, line)
        count += 1
    if fleet is not None and current == chunks - 1:
        close()
    return {
        "first_us": first,
        "chunk_us": CHUNK_US,
        "configs": configs,
        "chunk_messages": chunk_messages,
        "chunks": results,
        "pairs": pair_rows,
    }


def run(args: argparse.Namespace) -> None:
    configs = grid()
    names = [n for n in configs if args.only is None or configs[n]["strategy"] == args.only]
    index, parts = (int(x) for x in args.part.split("/"))
    mine = {n: configs[n] for n in names[index::parts]}
    detailed = {
        n for n in mine if mine[n]["latency_us"] == STUDY_LATENCY_US and n.endswith("-free") and "strict" in n
    }
    out = replay_chunks(expand(args.us), expand(args.com), args.chunks, mine, detailed)
    args.out.write_text(json.dumps(out, separators=(",", ":")))
    print(f"part {args.part}: {len(mine)} configurations, {len(out['chunk_messages'])} chunks", flush=True)


def calibrate(args: argparse.Namespace) -> None:
    """How much of the time each volatility threshold of `calm` quotes, next to `plain` and `brain`."""
    base = {"queue_rule": "strict", "fees": "making_is_free", "latency_us": STUDY_LATENCY_US}
    configs = {
        "plain": {**base, "strategy": "plain"},
        "brain": {**base, "strategy": "brain"},
        **{
            f"calm-{bp:g}": {**base, "strategy": "calm", "calm_max_range_bp": bp} for bp in CALM_CANDIDATES_BP
        },
    }
    out = replay_chunks(expand(args.us), expand(args.com), args.chunks, configs, set())
    shares = {}
    for name, chunks in out["chunks"].items():
        quoting = sum(c["quoting_us"] for c in chunks)
        pair_time = sum(c["pair_time_us"] for c in chunks)
        shares[name] = quoting / (2 * pair_time)
    result = {"stretches": len(out["chunk_messages"]), "share_of_time_quoting": shares}
    args.out.write_text(json.dumps(result, indent=1) + "\n")
    print(json.dumps(shares, indent=1))


def sensitivity_configs() -> dict[str, JsonDict]:
    """One change at a time from the study's headline settings, to see what the headline rests on."""
    base: JsonDict = {
        "strategy": "plain",
        "queue_rule": "strict",
        "fees": "making_is_free",
        "latency_us": STUDY_LATENCY_US,
    }
    configs: dict[str, JsonDict] = {
        "plain": base,
        "plain-cap-300": {**base, "cap_quote": "300"},
        "plain-cap-1000": {**base, "cap_quote": "1000"},
        "plain-no-order-limit": {**base, "orders_per_10s": 4_000_000_000, "orders_per_day": 4_000_000_000},
    }
    for edge in LEADER_EDGES_BP:
        configs[f"leader-edge-{edge:g}"] = {**base, "strategy": "leader", "leader_edge_bp": edge}
    return configs


def sensitivity(args: argparse.Namespace) -> None:
    """Totals per stretch for the sensitivity configurations, so the document can show them as such."""
    configs = sensitivity_configs()
    out = replay_chunks(expand(args.us), expand(args.com), args.chunks, configs, set())
    args.out.write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(f"{len(configs)} configurations, {len(out['chunk_messages'])} chunks", flush=True)


def delay(args: argparse.Namespace) -> None:
    """The plain maker on BTCUSD over the given files as one session, at several delays, under the strict and
    the touch queue rule."""
    rows = []
    for latency_us in DELAY_CHECK_US:
        for rule in ("strict", "touch"):
            config = {
                "strategy": "plain",
                "queue_rule": rule,
                "fees": "making_is_free",
                "latency_us": latency_us,
                "pairs": ["BTCUSD"],
            }
            session = replay_lines_of(config, expand(args.us), expand(args.com))
            makers = [f for f in session["fills"] if f["kind"] == "maker"]
            traded = sum(float(f["price"]) * float(f["qty"]) for f in makers)
            net = sum(float(p["net_quote"]) for p in session["pairs"])
            hours = (session["end_us"] - session["start_us"]) / 3.6e9
            rows.append(
                {
                    "latency_us": latency_us,
                    "queue_rule": rule,
                    "fills": len(makers),
                    "through": sum(f["through"] for f in makers),
                    "traded": traded,
                    "net": net,
                }
            )
            print(rows[-1], flush=True)
    out = {"pair": "BTCUSD", "hours": hours, "rows": rows, "recorder_lag": recorder_lag(expand(args.us)[0])}
    args.out.write_text(json.dumps(out, indent=1) + "\n")


def recorder_lag(path: str, lines: int = 400_000) -> JsonDict:
    """How long after the exchange's own time stamp the recorder saw each trade, at the start of one file."""
    lags = []
    with gzip.open(path, "rt") as file:
        for line, text in enumerate(file):
            if line >= lines:
                break
            if '@trade"' in text and text.endswith("\n"):
                message = json.loads(text)
                lags.append(message["r"] / 1e6 - message["m"]["data"]["T"])
    lags.sort()
    return {
        "file": Path(path).name,
        "trades": len(lags),
        "median_ms": lags[len(lags) // 2],
        "min_ms": lags[0],
    }


def replay_lines_of(config: JsonDict, us: list[str], com: list[str]) -> JsonDict:
    fleet = Fleet([json.dumps(config)], CODE_HASH)
    for _, _, venue, line in merged_lines(us, com):
        fleet.feed_line(venue, line)
    session: JsonDict = json.loads(fleet.finish()[0])
    return session


def merge(args: argparse.Namespace) -> None:
    parts = [json.loads(p.read_text()) for p in args.parts]
    head = parts[0]
    if any(p["first_us"] != head["first_us"] or p["chunk_messages"] != head["chunk_messages"] for p in parts):
        raise SystemExit("the parts do not describe the same tape")
    merged: JsonDict = {
        "first_us": head["first_us"],
        "chunk_us": head["chunk_us"],
        "chunk_messages": head["chunk_messages"],
        "pair_keys": list(PAIR_KEYS),
        "configs": {},
        "chunks": {},
        "pairs": {},
    }
    for part in parts:
        for key in ("configs", "chunks", "pairs"):
            merged[key].update(part[key])
    order = list(grid())
    for key in ("configs", "chunks"):
        merged[key] = {n: merged[key][n] for n in order}
    args.out.write_text(json.dumps(merged, separators=(",", ":")) + "\n")
    headline = merged["chunks"][config_name("plain", "strict", STUDY_LATENCY_US, "making_is_free")]
    legacy = {
        "config": "plain-strict-free",
        "chunk_minutes": CHUNK_US // 60_000_000,
        "chunks": [
            {
                "net_quote": c["net"],
                "traded_quote": c["maker"]["notional"],
                "maker_fills": c["maker"]["n"],
                "start_us": merged["first_us"] + i * CHUNK_US,
            }
            for i, c in enumerate(headline)
        ],
    }
    args.legacy.write_text(json.dumps(legacy, indent=1) + "\n")
    print(f"wrote {args.out} and {args.legacy}")


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("run")
    p.add_argument("--us", nargs="+", required=True)
    p.add_argument("--com", nargs="+", required=True)
    p.add_argument("--chunks", type=int, required=True)
    p.add_argument("--part", default="0/1")
    p.add_argument("--only", help="run only the configurations of this strategy")
    p.add_argument("--out", type=Path, required=True)
    p.set_defaults(func=run)
    c = sub.add_parser("calibrate")
    c.add_argument("--us", nargs="+", required=True)
    c.add_argument("--com", nargs="+", required=True)
    c.add_argument("--chunks", type=int, required=True)
    c.add_argument("--out", type=Path, default=Path("docs/calm-calibration.json"))
    c.set_defaults(func=calibrate)
    sens = sub.add_parser("sensitivity")
    sens.add_argument("--us", nargs="+", required=True)
    sens.add_argument("--com", nargs="+", required=True)
    sens.add_argument("--chunks", type=int, required=True)
    sens.add_argument("--out", type=Path, default=Path("docs/exploratory-sensitivity.json"))
    sens.set_defaults(func=sensitivity)
    d = sub.add_parser("delay")
    d.add_argument("--us", nargs="+", required=True)
    d.add_argument("--com", nargs="+", required=True)
    d.add_argument("--out", type=Path, default=Path("docs/delay-check.json"))
    d.set_defaults(func=delay)
    m = sub.add_parser("merge")
    m.add_argument("parts", nargs="+", type=Path)
    m.add_argument("--out", type=Path, default=Path("docs/exploratory-grid.json"))
    m.add_argument("--legacy", type=Path, default=Path("docs/exploratory.json"))
    m.set_defaults(func=merge)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
