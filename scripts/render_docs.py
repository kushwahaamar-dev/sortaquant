"""Fills docs/STUDY.md.tmpl and README.md.tmpl with numbers read from files, and writes the two documents.

    uv run python scripts/render_docs.py          write both
    uv run python scripts/render_docs.py --check  fail if either is out of date (tests do this)

A placeholder is {{name}}. Numbers come from the rule, docs/coverage.json, docs/power.json,
docs/exploratory.json and the captured command output in docs/examples. Nothing is typed in twice.
"""

import argparse
import datetime as dt
import itertools
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

from sortaquant import instrument_list, rule
from sortaquant.stats import ALLOWANCE, DEPENDENCE

ROOT = Path(__file__).resolve().parent.parent
TARGETS = {"docs/STUDY.md.tmpl": "docs/STUDY.md", "README.md.tmpl": "README.md"}


def load(name: str) -> dict[str, Any]:
    result: dict[str, Any] = json.loads((ROOT / "docs" / name).read_text())
    return result


def table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    return "\n".join(lines + ["| " + " | ".join(row) + " |" for row in rows])


def coverage_table() -> str:
    cells = load("coverage.json")["cells"]
    rows = []
    for method, label in (
        ("t", "plain t interval"),
        ("t_allow", "the rule's interval"),
        ("boot", "resampling days"),
    ):
        for heavy in (False, True):
            for phi in (0.0, 0.4, 0.7):
                picked = {
                    c["days"]: c
                    for c in cells
                    if (c["method"], c["heavy_tails"], c["phi"]) == (method, heavy, phi)
                }
                rows.append(
                    [label, "heavy" if heavy else "normal", f"{phi:.1f}"]
                    + [f"{100 * picked[d]['covered']:.1f}%" for d in (5, 10, 21)]
                )
    return table(["interval", "tails", "carry-over", "5 days", "10 days", "21 days"], rows)


def power_table() -> str:
    power = load("power.json")
    days = sorted({r["days"] for r in power["mde"]})
    rows = []
    for drift in sorted({r["drift_sd_bp"] for r in power["mde"]}):
        got = {r["days"]: r["mde_bp"] for r in power["mde"] if r["drift_sd_bp"] == drift}
        rows.append([f"{drift:g}"] + ["over 6" if got[d] is None else f"{got[d]:.2f}" for d in days])
    return table(["day-to-day wander (bp)"] + [f"{d} days" for d in days], rows)


def fee_rows() -> str:

    classes: dict[str, list[str]] = {}
    for symbol, _, fee_class in instrument_list():
        classes.setdefault(fee_class, []).append(symbol)
    rates = {"bitcoin": "1.5 / 2.5", "major": "25 / 40", "other": "50 / 90", "stablecoin": "0 / 0"}
    return table(
        ["fee group", "maker / taker from 15 January (bp)", "pairs"],
        [
            [name, rates[name], ", ".join(classes[name])]
            for name in ("bitcoin", "major", "other", "stablecoin")
        ],
    )


def wander_table() -> str:
    cells = load("coverage-wander.json")["cells"]
    rows = []
    for method, label in (("t", "plain t interval"), ("t_allow", "the rule's interval")):
        for phi in (0.3, 0.5, 0.7):
            picked = {c["days"]: c for c in cells if (c["method"], c["phi"]) == (method, phi)}
            rows.append(
                [label, f"{phi:.1f}"]
                + [
                    f"{100 * picked[d]['covered']:.1f}% held, {100 * picked[d]['too_low']:.1f}% too low, "
                    f"{100 * picked[d]['too_high']:.1f}% too high"
                    for d in (10, 21)
                ]
            )
    return table(["interval", "carry-over", "10 days", "21 days"], rows)


def lag1(xs: list[float]) -> float:
    a = [x - sum(xs) / len(xs) for x in xs]
    return sum(u * v for u, v in itertools.pairwise(a)) / sum(u * u for u in a)


def mde(power: dict[str, Any], days: int) -> str:
    """The smallest edge shown at 80% power when days wander by 1 bp."""
    return next(f"{r['mde_bp']:.2f}" for r in power["mde"] if r["drift_sd_bp"] == 1.0 and r["days"] == days)


def values() -> dict[str, str]:
    expl = load("exploratory.json")
    power = load("power.json")
    chunk_bp = power["chunk_bp"]
    pooled = (
        1e4 * sum(c["net_quote"] for c in expl["chunks"]) / sum(c["traded_quote"] for c in expl["chunks"])
    )
    say = {
        "yes": rule.WORDING["yes"],
        "no": rule.WORDING["no"],
        "cant_tell": rule.WORDING["cant_tell"],
    }
    grid = load("exploratory-grid.json")
    sens = load("exploratory-sensitivity.json")
    head = grid["chunks"]["plain-strict-100ms-free"]
    seconds = len(head) * grid["chunk_us"] / 1e6
    free = sens["chunks"]["plain-no-order-limit"]
    through = sum(c["maker"]["through"] for c in head)
    fills = sum(c["maker"]["n"] for c in head)
    config = rule.sessions_from(rule.LATEST_TAG_DAY)
    left = rule.sessions_from("2026-12-26")[2:]  # the tag comes between the second and third session that day
    late_days = len({start // 86_400_000_000 for start in config})
    size = re.search(r"wrote \S+ \(([\d.]+) MB\)", (ROOT / "docs/examples/live.txt").read_text())
    notes = load("tape-notes.json")
    conc = load("concentration.json")
    rehearsal = load("rehearsal.json")
    wander = load("coverage-wander.json")
    site = json.loads((ROOT / "site/example/exploratory.json").read_text())
    rule_cells = [c for c in wander["cells"] if c["method"] == "t_allow"]
    traded = sum(c["traded_quote"] for c in expl["chunks"])
    fills_made = sum(c["maker_fills"] for c in expl["chunks"])
    out = {
        "tape_delay_ms": f"{5 * round(notes['delay_median_ms_us'] / 5)}",
        "follow_median_max": f"{notes['follow_median_ms_max']:.0f}",
        "follow_p90_min": f"{notes['follow_p90_ms_min']:.0f}",
        "follow_p90_max": f"{notes['follow_p90_ms_max']:.0f}",
        "btc_share": f"{100 * conc['btc_fill_share']:.0f}",
        "top3_share": f"{100 * conc['top3_fill_share']:.0f}",
        "pooled_bp": f"{conc['pooled_bp']:+.2f}",
        "without_btc": f"{conc['pooled_without_btc_bp']:+.2f}",
        "without_btc_eth": f"{conc['pooled_without_btc_eth_bp']:+.2f}",
        "wander_sd": f"{wander['drift_sd_bp']:g}",
        "noise_sd": f"{wander['noise_sd_bp']:g}",
        "wander_reps": f"{wander['cells'][0]['reps']:,}",
        "wander_table": wander_table(),
        "wander_low": f"{100 * min(c['covered'] for c in rule_cells if c['phi'] >= 0.7):.0f}",
        "wander_mid": f"{100 * max(c['covered'] for c in rule_cells if c['phi'] == 0.5):.0f}",
        "chunk_lag1": f"{lag1(chunk_bp):.2f}",
        "exploratory_bursts": f"{site['all']['bursts']:,}",
        "avg_fill": f"{traded / fills_made:.1f}",
        "latest_tag": dt.date.fromisoformat(rule.LATEST_TAG_DAY).strftime("%-d %B %Y"),
        "late_days": str(late_days),
        "late_margin": str(late_days - rule.MIN_DAYS),
        "min_pair_days": str(rule.MIN_PAIR_DAYS),
        "max_unreadable": f"{100 * rule.MAX_UNREADABLE_SHARE:.0f}",
        "leader_edge": re.search(
            r"DEFAULT_EDGE_BP: f64 = ([\d.]+);", (ROOT / "engine/src/config.rs").read_text()
        ).group(1),  # type: ignore[union-attr]
        "orders_10s": "100",
        "orders_day": "200,000",
        "orders_rate": f"{sum(c['orders'] for c in head) / seconds:.0f}",
        "orders_free_rate": f"{sum(c['orders'] for c in free) / seconds:.0f}",
        "through_share": f"{100 * through / fills:.0f}",
        "days_left": str(len({start // 86_400_000_000 for start in left})),
        "sessions_left": str(len(left)),
        "rehearsal_minutes": " and ".join(str(s["minutes"]) for s in rehearsal["sessions"]),
        "rehearsal_delay_first": f"{rehearsal['sessions'][0]['trade_delay_ms']['median']:.0f}",
        "rehearsal_delay_second": f"{rehearsal['sessions'][1]['trade_delay_ms']['median']:.0f}",
        "rehearsal_trades": " and ".join(str(s["trade_delay_ms"]["trades"]) for s in rehearsal["sessions"]),
        "run_file_size": f"A ten-minute live session wrote a run file of {size.group(1)} MB." if size else "",
        "min_days": str(rule.MIN_DAYS),
        "level": f"{100 * rule.LEVEL:.0f}",
        "alpha": f"{rule.ALPHA:g}",
        "session_minutes": str(rule.SESSION_MINUTES),
        "session_hours": ", ".join(f"{h:02d}:07" for h in rule.SESSION_HOURS_UTC),
        "dependence": f"{DEPENDENCE:g}",
        "allowance": f"{ALLOWANCE:.2f}",
        "max_stale": f"{100 * rule.MAX_STALE_SHARE:.0f}",
        "tag": rule.STUDY_TAG,
        "coverage_table": coverage_table(),
        "power_table": power_table(),
        "fee_table": fee_rows(),
        "pair_count": str(len(instrument_list())),
        "chunk_minutes": str(expl["chunk_minutes"]),
        "chunk_count": str(len(chunk_bp)),
        "chunk_worst": f"{min(chunk_bp):+.2f}",
        "chunk_best": f"{max(chunk_bp):+.2f}",
        "chunk_middle": f"{statistics.median(chunk_bp):+.2f}",
        "chunk_sd": f"{power['chunk_sd_bp']:.2f}",
        "exploratory_bp": f"{pooled:+.2f}",
        "exploratory_fills": f"{sum(c['maker_fills'] for c in expl['chunks']):,}",
        "exploratory_traded": f"{sum(c['traded_quote'] for c in expl['chunks']):,.0f}",
        "day_noise": f"{power['day_noise_sd_bp']:.2f}",
        "power_reps": str(power["reps"]),
        "mde_19": mde(power, 19),
        "mde_5": mde(power, 5),
        "no_share": ", ".join(
            f"{int(d)} days {100 * s:.0f}%"
            for d, s in power[
                "share_of_runs_saying_no_when_the_edge_is_minus_2_4_bp_and_drift_is_1_bp"
            ].items()
        ),
        "say_yes": say["yes"],
        "say_no": say["no"],
        "say_cant": say["cant_tell"],
        "scope": rule.SCOPE,
    }
    for path in sorted((ROOT / "docs" / "examples").glob("*.txt")):
        out[f"example_{path.stem}"] = path.read_text().rstrip("\n")
    return out


def render(text: str, table_values: dict[str, str]) -> str:
    def fill(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in table_values:
            raise KeyError(f"no value for {{{{{key}}}}}")
        return table_values[key]

    return re.sub(r"\{\{(\w+)\}\}", fill, text)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    table_values = values()
    stale = []
    for source, target in TARGETS.items():
        text = render((ROOT / source).read_text(), table_values)
        if args.check:
            if (ROOT / target).read_text() != text:
                stale.append(target)
        else:
            (ROOT / target).write_text(text)
    if stale:
        print("out of date:", ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
