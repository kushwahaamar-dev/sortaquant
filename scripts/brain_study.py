"""Fit the brain on the declared fitting hours, test it on the hold-out, and write docs/brain-results.md.

Usage:
  python3 scripts/brain_study.py fit TAPE_DIR
  python3 scripts/brain_study.py report TAPE_DIR --until 2026-12-25T12:30:00 --workdir DIR
  (rebuild the Python module so the engine carries the gate that report wrote)
  python3 scripts/brain_study.py quote TAPE_DIR --until 2026-12-25T12:30:00 --workdir DIR

The fitting hours and the hold-out are the ones declared in docs/brain-acceptance.md. Every configuration this
script runs is appended to docs/brain-trials.tsv, so the number of tries can be counted.
"""

import argparse
import glob
import gzip
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from sortaquant import brain_fit_files, brain_synthetic_checks, brain_trace_files, replay_files

Array = NDArray[np.float64]
ROOT = Path(__file__).resolve().parent.parent
PARAMS = ROOT / "engine" / "data" / "brain-params.json"
TRIALS = ROOT / "docs" / "brain-trials.tsv"
RESULTS = ROOT / "docs" / "brain-results.md"
SWEEP = ROOT / "docs" / "brain-sweep.json"
SWEEP_DOC = ROOT / "docs" / "brain-sweep.md"

FIT_FROM = int(datetime(2026, 12, 25, 10, 30, tzinfo=UTC).timestamp() * 1e6)
FIT_TO = int(datetime(2026, 12, 25, 11, 30, tzinfo=UTC).timestamp() * 1e6)
HOLD_FROM = FIT_TO
WARM_US = 60_000_000
BUSIEST = 8
HORIZON = 30
LEADER_EDGES = [0.0, 0.5, 1.0, 2.0]

# Columns of a trace row.
T, MID, RET, RV10, SPREAD, TOX, Z, CP, ALARM, SINCE, B0, B1, B2 = range(13)


def commit() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()


def note_trial(kind: str, config: str, window: str, looked_at_holdout: bool) -> None:
    TRIALS.parent.mkdir(parents=True, exist_ok=True)
    if not TRIALS.exists():
        TRIALS.write_text("when_utc\tkind\tconfiguration\twindow\tlooked_at_holdout\n")
    with TRIALS.open("a") as handle:
        now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M")
        handle.write(f"{now}\t{kind}\t{config}\t{window}\t{'yes' if looked_at_holdout else 'no'}\n")


def files(tape: Path, venue: str) -> list[str]:
    return sorted(glob.glob(str(tape / venue / "*" / "*.jsonl.gz")))


def fit(tape: Path) -> None:
    params = brain_fit_files(files(tape, "binance_us"), FIT_FROM, FIT_TO, commit())
    PARAMS.write_text(params + "\n")
    info = json.loads(params)
    note_trial(
        "fit",
        "hmm 3 states, 3 features, tercile start, pairs with median 10 s volatility under 0.05 bp left out",
        "fit hours",
        False,
    )
    print(f"wrote {PARAMS}: {info['fit']['lines']:,} lines, {info['fit']['pairs_used']} pairs")


def slice_tape(tape: Path, venue: str, start_us: int, end_us: int, out: Path) -> str:
    """Copies lines received in [start_us, end_us) to a new file. The tape itself is only read."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(out, "wt") as target:
        for path in files(tape, venue):
            with gzip.open(path, "rt") as handle:
                try:
                    for line in handle:
                        if not line.endswith("\n"):
                            break
                        head = line.split('"r":', 1)[1].lstrip()
                        stamp = int(head[: len(head) - len(head.lstrip("0123456789"))]) // 1000
                        if stamp >= end_us:
                            break
                        if stamp >= start_us:
                            target.write(line)
                except EOFError:
                    pass
    return str(out)


def trace(params_json: str, tape: Path, start_us: int, end_us: int) -> dict[str, Array]:
    symbols, rows = brain_trace_files(params_json, files(tape, "binance_us"), start_us - WARM_US, end_us)
    table = np.array(rows, dtype=np.float64)
    out: dict[str, Array] = {}
    names = np.array(symbols)
    for symbol in sorted(set(symbols)):
        part = table[names == symbol]
        out[symbol] = part[part[:, T] * 1e6 >= start_us]
    return out


def auc(score: Array, label: NDArray[np.bool_]) -> float:
    """Area under the ROC curve, with ties given the average rank."""
    _, inverse, counts = np.unique(score, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    ranks = (ends - (counts - 1) / 2.0)[inverse]
    positives = int(label.sum())
    negatives = len(label) - positives
    return float((ranks[label].sum() - positives * (positives + 1) / 2) / (positives * negatives))


def future_move(rows: Array) -> Array:
    """Mid change over the next 30 seconds in basis points, NaN where the seconds are not consecutive."""
    mid, t = rows[:, MID], rows[:, T]
    out = np.full(len(rows), np.nan)
    ahead = (mid[HORIZON:] - mid[:-HORIZON]) / mid[:-HORIZON] * 1e4
    ok = (t[HORIZON:] - t[:-HORIZON]) == HORIZON
    out[: len(ahead)] = np.where(ok, ahead, np.nan)
    return out


def recent_max_z(rows: Array) -> Array:
    z = np.abs(rows[:, Z])
    out = z.copy()
    for lag in range(1, 10):
        out[lag:] = np.maximum(out[lag:], z[:-lag])
    return out


def pooled(rows_by_pair: dict[str, Array], pairs: list[str], thresholds: dict[str, float]) -> dict[str, Any]:
    scores: dict[str, list[Array]] = {
        k: [] for k in ("stressed", "change point", "toxicity", "volatility", "max z")
    }
    labels: list[NDArray[np.bool_]] = []
    signed: list[Array] = []
    moves: list[Array] = []
    for pair in pairs:
        rows = rows_by_pair[pair]
        move = future_move(rows)
        ok = ~np.isnan(move)
        labels.append(np.abs(move[ok]) >= thresholds[pair])
        signed.append(rows[ok, TOX])
        moves.append(move[ok])
        scores["stressed"].append(rows[ok, B2])
        scores["change point"].append(rows[ok, CP])
        scores["toxicity"].append(np.abs(rows[ok, TOX]))
        scores["volatility"].append(rows[ok, RV10])
        scores["max z"].append(recent_max_z(rows)[ok])
    label = np.concatenate(labels)
    result: dict[str, Any] = {k: auc(np.concatenate(v), label) for k, v in scores.items()}
    result["tox_corr"] = float(np.corrcoef(np.concatenate(signed), np.concatenate(moves))[0, 1])
    result["n"] = len(label)
    result["top_share"] = float(label.mean())
    return result


def slice_pair(tape: Path, work: Path, start_us: int, end_us: int, name: str) -> tuple[list[str], list[str]]:
    us = slice_tape(tape, "binance_us", start_us, end_us, work / f"{name}-us.jsonl.gz")
    com = slice_tape(tape, "binance_com", start_us, end_us, work / f"{name}-com.jsonl.gz")
    return [us], [com]


def run_strategy(
    strategy: str, edge: float, us: list[str], com: list[str], code_hash: str
) -> dict[str, float]:
    config = {"strategy": strategy, "leader_edge_bp": edge}
    session = json.loads(replay_files(json.dumps(config), code_hash, us, com))
    seconds = (session["end_us"] - session["start_us"]) / 1e6
    pairs = session["pairs"]
    quoted = sum(m["bid_quote_us"] + m["ask_quote_us"] for m in session["minutes"]) / 2e6
    markouts = [
        f["markout_own_bp"][1]
        for f in session["fills"]
        if f["kind"] == "maker" and f["markout_own_bp"][1] is not None
    ]
    return {
        "net": sum(float(p["net_quote"]) for p in pairs),
        "fills": float(sum(p["maker_fills"] for p in pairs)),
        "unwinds": float(sum(p["unwind_fills"] for p in pairs)),
        "quoted_share": quoted / (seconds * max(1, len(pairs))),
        "markout_1s": float(np.mean(markouts)) if markouts else float("nan"),
    }


def table(header: list[str], rows: list[list[str]]) -> str:
    out = "| " + " | ".join(header) + " |\n|" + "|".join(" --- " for _ in header) + "|\n"
    return out + "".join("| " + " | ".join(row) + " |\n" for row in rows)


def verdict(ok: bool) -> str:
    return "pass" if ok else "FAIL"


def replay_set(
    tape: Path,
    work: Path,
    name: str,
    start_us: int,
    end_us: int,
    configs: list[tuple[str, float]],
    code: str,
    holdout: bool,
) -> dict[str, dict[str, float]]:
    us, com = slice_pair(tape, work, start_us - WARM_US, end_us, name)
    results: dict[str, dict[str, float]] = {}
    for strategy, edge in configs:
        label = f"{strategy} edge {edge:g} bp" if strategy == "leader" else strategy
        results[label] = run_strategy(strategy, edge, us, com, code)
        note_trial(
            "replay",
            label + ", strict queue, making is free",
            "hold-out" if holdout else "fit hours",
            holdout,
        )
    return results


def strategy_table(by_name: dict[str, dict[str, float]]) -> str:
    return table(
        [
            "strategy",
            "net (quote units)",
            "maker fills",
            "unwind rows",
            "share of time quoting",
            "1 s markout (bp)",
        ],
        [
            [
                n,
                f"{v['net']:.2f}",
                f"{v['fills']:.0f}",
                f"{v['unwinds']:.0f}",
                f"{v['quoted_share']:.2f}",
                f"{v['markout_1s']:.2f}",
            ]
            for n, v in by_name.items()
        ],
    )


def sweep(tape: Path, work: Path) -> None:
    """Runs plain, the leader at four edges, and the brain on the fitting hours. The best leader edge by net is kept."""
    configs = [("plain", 0.0)] + [("leader", e) for e in LEADER_EDGES] + [("brain", 0.0)]
    results = replay_set(tape, work, "fit", FIT_FROM, FIT_TO, configs, commit(), False)
    best = max(LEADER_EDGES, key=lambda e: results[f"leader edge {e:g} bp"]["net"])
    SWEEP.write_text(json.dumps({"chosen_edge_bp": best, "results": results}, indent=2) + "\n")
    SWEEP_DOC.write_text(
        "# Leader edge, picked on the fitting hours\n\n"
        "Four edges were tried and the one with the highest net was kept. Fitting hours 10:30 to 11:30 UTC, strict queue "
        "rule, free fee season, all 36 pairs, money summed across quote currencies. The brain's gate is not switched on "
        "yet in this run.\n\n" + strategy_table(results) + f"\nKept: {best:g} bp.\n"
    )
    print(f"kept edge {best:g} bp")


def report(tape: Path, until: datetime, work: Path) -> None:
    end_us = int(until.timestamp() * 1e6)
    params_json = PARAMS.read_text()
    params = json.loads(params_json)
    code = commit()
    out: list[str] = []
    out.append("# What the brain's signals did\n")
    out.append(
        "Written by `python3 scripts/brain_study.py report`. The numbers to meet are in docs/brain-acceptance.md, "
        "which was committed before any of this ran.\n"
    )
    out.append(
        f"Fitting hours 10:30 to 11:30 UTC on 25 December 2026. Hold-out 11:30 to {until:%H:%M} UTC. "
        f"Engine commit {code[:10]}. Fit used {params['fit']['lines']:,} lines "
        f"(sha256 {params['fit']['data_sha256'][:16]}...) and {params['fit']['pairs_used']} pairs.\n"
    )

    calm, jumps = brain_synthetic_checks(2026)
    note_trial(
        "synthetic", "bocpd hazard 1/120 prior (0,0.1,2,2), alarm mass r<=4 >= 0.5", "synthetic", False
    )
    out.append("## Change points on synthetic returns\n")
    out.append(
        table(
            ["check", "result", "needed", ""],
            [
                [
                    "alarm starts per calm hour (20 hours, Student t, 4 degrees of freedom)",
                    f"{calm:.2f}",
                    "at most 1.0",
                    verdict(calm <= 1.0),
                ],
                *[
                    [
                        f"step of {size:g} standard deviations caught within 3 s",
                        f"{share:.2f}",
                        "at least 0.90" if size == 8 else "report only",
                        verdict(share >= 0.9) if size == 8 else "",
                    ]
                    for size, share in jumps
                ],
            ],
        )
    )

    rows_hold = trace(params_json, tape, HOLD_FROM, end_us)
    rows_fit = trace(params_json, tape, FIT_FROM, FIT_TO)
    note_trial("trace", "signals as fitted", "fit hours", False)
    note_trial("trace", "signals as fitted", "hold-out", True)
    activity = {s: int(np.count_nonzero(r[:, RET])) for s, r in rows_hold.items()}
    busiest = sorted(activity, key=lambda s: -activity[s])[:BUSIEST]
    hours = {s: len(r) / 3600 for s, r in rows_hold.items()}
    starts = {s: float(rows_hold[s][:, ALARM].sum()) / hours[s] for s in busiest}

    out.append("## Change points on the hold-out tape\n")
    out.append(f"Eight busiest pairs (most seconds with a price change): {', '.join(busiest)}.\n")
    median_rate = float(np.median(list(starts.values())))
    jump_total = jump_followed = 0
    for s in busiest:
        r = rows_hold[s]
        for i in np.where(np.abs(r[:, Z]) >= 6)[0]:
            jump_total += 1
            jump_followed += int(r[i : i + 4, ALARM].sum() > 0 or r[i, SINCE] < 4)
    out.append(
        table(
            ["check", "result", "needed", ""],
            [
                [
                    "alarm starts per pair-hour, median of the 8",
                    f"{median_rate:.1f}",
                    "at most 8",
                    verdict(median_rate <= 8),
                ],
                [
                    "real jumps (one-second return of 6 or more standardised units) followed by an alarm within 3 s",
                    f"{jump_followed} of {jump_total}",
                    "report only",
                    "",
                ],
            ],
        )
    )

    hmm = params["hmm"]
    diag = [hmm["trans"][s][s] for s in range(3)]
    gaps = [hmm["mean"][s + 1][0] - hmm["mean"][s][0] for s in range(2)]
    argmax = np.concatenate([np.argmax(r[:, B0 : B2 + 1], axis=1) for r in rows_hold.values()])
    occupancy = [float(np.mean(argmax == s)) for s in range(3)]
    out.append("## The hidden Markov model\n")
    out.append(
        table(
            ["check", "result", "needed", ""],
            [
                [
                    "diagonal of the learnt transition matrix",
                    ", ".join(f"{d:.3f}" for d in diag),
                    "each at least 0.9",
                    verdict(min(diag) >= 0.9),
                ],
                [
                    "gaps between state means of the log volatility",
                    ", ".join(f"{g:.2f}" for g in gaps),
                    "each at least 0.5",
                    verdict(min(gaps) >= 0.5),
                ],
                [
                    "time in the stressed state, hold-out",
                    f"{occupancy[2]:.1%}",
                    "0.5 % to 15 %",
                    verdict(0.005 <= occupancy[2] <= 0.15),
                ],
                [
                    "time in the calm state, hold-out",
                    f"{occupancy[0]:.1%}",
                    "at least 50 %",
                    verdict(occupancy[0] >= 0.5),
                ],
            ],
        )
    )
    out.append(
        "Transition matrix rows (calm, active, stressed): "
        + "; ".join(", ".join(f"{p:.3f}" for p in row) for row in hmm["trans"])
        + ".\n"
    )
    out.append(
        "State means of (log volatility, log spread, log of one plus flow): "
        + "; ".join("(" + ", ".join(f"{m:.2f}" for m in row) + ")" for row in hmm["mean"])
        + ".\n"
    )

    thresholds = {
        s: float(np.nanpercentile(np.abs(future_move(rows_fit[s])), 80)) for s in busiest if s in rows_fit
    }
    usable = [s for s in busiest if s in thresholds]
    info = pooled(rows_hold, usable, thresholds)
    base = info["volatility"]
    flags = {
        "stressed_state": info["stressed"] >= 0.55 and info["stressed"] - base >= 0.01,
        "change_point": info["change point"] >= 0.55 and info["change point"] - base >= 0.01,
        "toxicity": info["toxicity"] >= 0.55 and info["toxicity"] - base >= 0.01,
    }
    out.append("## Does each signal carry anything\n")
    out.append(
        f"Target: the next 30 seconds' absolute mid change is in the pair's top fifth (its fit-hours 80th percentile). "
        f"{info['n']:,} seconds from {len(usable)} pairs; {info['top_share']:.1%} of them are in the top fifth.\n"
    )
    names = {"stressed": "stressed state", "change point": "change-point mass", "toxicity": "flow size"}
    rows = [
        [label, f"{info[key]:.3f}", f"{info[key] - base:+.3f}", verdict(ok)]
        for (key, label), ok in zip(names.items(), flags.values(), strict=True)
    ]
    rows.append(["trailing 10 s volatility (the one-line rule)", f"{base:.3f}", "", ""])
    rows.append(
        [
            "largest recent one-second return, standardised (added after C1 and C2 failed)",
            f"{info['max z']:.3f}",
            f"{info['max z'] - base:+.3f}",
            "",
        ]
    )
    out.append(table(["signal", "area under ROC", "minus the volatility rule", "needs 0.55 and +0.01"], rows))
    out.append(
        f"Sign of the flow: correlation between signed flow and the next 30 seconds' signed move is "
        f"{info['tox_corr']:+.3f} (needs at least +0.05: {verdict(info['tox_corr'] >= 0.05)}).\n"
    )
    per_pair = {s: pooled(rows_hold, [s], {s: thresholds[s]}) for s in usable}
    note_trial(
        "diagnostic", "area under ROC inside each pair (added after the pooled test failed)", "hold-out", True
    )
    keys = ["stressed", "change point", "toxicity", "volatility", "max z"]
    out.append(
        "The pooled area mixes pairs with different base rates. Inside each pair, same target, same signals "
        "(added after the pooled test failed; it does not change the decision above):\n"
    )
    out.append(
        table(
            ["pair", "top fifth", *keys],
            [[s, f"{per_pair[s]['top_share']:.1%}", *[f"{per_pair[s][k]:.3f}" for k in keys]] for s in usable]
            + [
                ["mean of the eight", "", *[f"{np.mean([per_pair[s][k] for s in usable]):.3f}" for k in keys]]
            ],
        )
    )
    left_out = [n for n, ok in zip(names.values(), flags.values(), strict=True) if not ok]
    out.append(
        "Signals that carry nothing by this rule and are not in the gate: "
        + (", ".join(left_out) or "none")
        + ".\n"
    )
    params["gate"] = flags
    PARAMS.write_text(json.dumps(params, indent=2) + "\n")

    RESULTS.write_text("\n".join(out))
    print(f"wrote {RESULTS}; rebuild the module so the engine carries the new gate, then run `quote`")


def quote(tape: Path, until: datetime, work: Path) -> None:
    """Replays plain, the leader and the brain on the hold-out and appends the table to the results."""
    end_us = int(until.timestamp() * 1e6)
    edge = json.loads(SWEEP.read_text())["chosen_edge_bp"]
    gate = json.loads(PARAMS.read_text())["gate"]
    configs = [("plain", 0.0), ("leader", edge), ("brain", 0.0)]
    hold = replay_set(tape, work, "hold", HOLD_FROM, end_us, configs, commit(), True)
    out = ["## Quoting\n"]
    out.append(
        f"Hold-out, strict queue rule, fees as in the free season, all 36 pairs. The leader's edge of {edge:g} bp was "
        "picked on the fitting hours (docs/brain-sweep.md). The brain's gate: "
        + ", ".join(f"{k.replace('_', ' ')} {'on' if v else 'off'}" for k, v in gate.items())
        + ". Money is summed across quote currencies.\n"
    )
    out.append(strategy_table(hold))
    ratio = hold["brain"]["quoted_share"] / max(1e-9, hold["plain"]["quoted_share"])
    out.append(
        f"Q1: the brain quotes {ratio:.0%} of the time plain does (needs at least 70 %: {verdict(ratio >= 0.7)}).\n"
    )
    trials = [line.split("\t") for line in TRIALS.read_text().splitlines()[1:]]
    seen = sum(1 for t in trials if t[4] == "yes")
    out.append("## Count of configurations\n")
    out.append(
        f"{len(trials)} configurations or runs are listed in docs/brain-trials.tsv, {seen} of them on the hold-out. "
        "The list holds the failed first change-point configuration, the numpy variants tried after it failed, "
        "both fits, and every strategy run.\n"
    )
    text = RESULTS.read_text().split("## Quoting")[0].rstrip("\n")
    RESULTS.write_text(text + "\n\n" + "\n".join(out))
    print(f"wrote {RESULTS}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["fit", "sweep", "report", "quote"])
    parser.add_argument("tape", type=Path)
    parser.add_argument("--until", type=datetime.fromisoformat)
    parser.add_argument("--workdir", type=Path)
    args = parser.parse_args()
    if args.command == "fit":
        fit(args.tape)
    elif args.command == "sweep":
        sweep(args.tape, args.workdir)
    elif args.command == "report":
        report(args.tape, args.until.replace(tzinfo=UTC), args.workdir)
    else:
        quote(args.tape, args.until.replace(tzinfo=UTC), args.workdir)


if __name__ == "__main__":
    main()
