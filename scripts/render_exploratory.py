"""Writes docs/EXPLORATORY.md and its two charts from the files the exploratory commands leave in docs/.

    uv run python scripts/render_exploratory.py          write
    uv run python scripts/render_exploratory.py --check  fail if the document is out of date (a test does this)

Inputs: exploratory-grid.json (scripts/explore.py), theory-check.json (scripts/theory_check.py),
fill-audit.json (scripts/audit_fills.py), feed-gaps.json (scripts/feed_gaps.py). Every number in the
document is computed here from those files.
"""

import argparse
import datetime
import json
import math
import sys
from pathlib import Path
from typing import Any

import numpy as np
from sortaquant import instrument_list, rule, runfile
from sortaquant.stats import Estimate, holm, paired_estimate, ratio_estimate, t_quantile

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
JsonDict = dict[str, Any]

STRATEGIES = ("plain", "leader", "brain", "calm", "coin")
RULES = ("strict", "pro_rata", "touch")
DELAYS_MS = (10, 100, 500)
HORIZONS = ("0.1 s", "1 s", "5 s", "30 s", "5 min")
BLUE, ORANGE, GREY = "#257de0", "#f47230", "#8a8f9a"


def load(name: str) -> JsonDict:
    result: JsonDict = json.loads((DOCS / name).read_text())
    return result


def name_of(strategy: str, rule_name: str, delay_ms: int, fees: str) -> str:
    return f"{strategy}-{rule_name}-{delay_ms}ms-{fees}"


def stamp(us: int) -> str:
    return datetime.datetime.fromtimestamp(us / 1e6, datetime.UTC).strftime("%H:%M")


def series(grid: JsonDict, name: str, field: str) -> np.ndarray:
    chunks = grid["chunks"][name]
    if field == "net":
        return np.array([c["net"] for c in chunks])
    if field == "traded":
        return np.array([c["maker"]["notional"] for c in chunks])
    raise KeyError(field)


def estimate(grid: JsonDict, name: str) -> Estimate:
    return ratio_estimate(series(grid, name, "net"), series(grid, name, "traded"), method=rule.METHOD)


def bp_cell(e: Estimate) -> str:
    return f"{e.bp:+.2f} ({e.lo:+.2f} to {e.hi:+.2f})"


def table(header: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    return "\n".join(lines + ["| " + " | ".join(row) + " |" for row in rows])


def fills_of(grid: JsonDict, name: str) -> int:
    return sum(c["maker"]["n"] for c in grid["chunks"][name])


def configuration_table(grid: JsonDict) -> str:
    rows = []
    for strategy in STRATEGIES:
        for rule_name in RULES:
            free = name_of(strategy, rule_name, 100, "free")
            jan = name_of(strategy, rule_name, 100, "jan")
            rows.append(
                [
                    f"{strategy}, {rule_name.replace('_', ' ')}",
                    f"{fills_of(grid, free):,}",
                    bp_cell(estimate(grid, free)),
                    bp_cell(estimate(grid, jan)),
                ]
            )
    return table(["strategy, queue rule", "fills", "free making", "January fees"], rows)


def delay_table(grid: JsonDict) -> str:
    rows = []
    for strategy in STRATEGIES:
        row = [strategy]
        for delay in DELAYS_MS:
            name = name_of(strategy, "strict", delay, "free")
            row.append(f"{bp_cell(estimate(grid, name))}, {fills_of(grid, name):,} fills")
        rows.append(row)
    return table(["strategy"] + [f"{d} ms" for d in DELAYS_MS], rows)


def overview(grid: JsonDict) -> JsonDict:
    every = {name: estimate(grid, name) for name in grid["chunks"]}
    best = max(every, key=lambda n: every[n].bp)
    return {
        "count": len(every),
        "positive": sum(e.bp > 0 for e in every.values()),
        "above_zero": sum(e.lo > 0 for e in every.values()),
        "below_zero": sum(e.hi < 0 for e in every.values()),
        "best": best,
        "best_estimate": every[best],
    }


def markout_table(grid: JsonDict) -> str:
    header = ["after the fill"]
    columns = []
    for rule_name in RULES:
        name = name_of("plain", rule_name, 100, "free")
        header.append(f"plain, {rule_name.replace('_', ' ')}")
        chunks = grid["chunks"][name]
        cells = []
        for h in range(5):
            sums = np.array([c["maker"]["own_sum"][h] for c in chunks])
            counts = np.array([c["maker"]["own_n"][h] for c in chunks])
            cells.append(float(sums.sum() / counts.sum()))
        columns.append(cells)
    rows = [[HORIZONS[h]] + [f"{col[h]:+.2f}" for col in columns] for h in range(5)]
    return table(header, rows)


def markout_by_chunk(grid: JsonDict, name: str, h: int) -> tuple[float, float, float]:
    chunks = grid["chunks"][name]
    sums = np.array([c["maker"]["own_sum"][h] for c in chunks])
    counts = np.array([c["maker"]["own_n"][h] for c in chunks])
    means = sums[counts > 0] / counts[counts > 0]
    half = t_quantile(0.975, len(means) - 1) * float(means.std(ddof=1)) / math.sqrt(len(means))
    return float(sums.sum() / counts.sum()), float(means.mean()) - half, float(means.mean()) + half


def where_it_goes(grid: JsonDict) -> str:
    rows = []
    for strategy in ("plain",):
        for fees, label in (("free", "free making"), ("jan", "January fees")):
            chunks = grid["chunks"][name_of(strategy, "strict", 100, fees)]
            maker = sum(c["maker"]["notional"] for c in chunks)
            unwind = sum(c["unwind"]["notional"] for c in chunks)
            paid = sum(c["fees"] for c in chunks)
            net = sum(c["net"] for c in chunks)
            held = sum(c["end_inventory_quote"] for c in chunks)
            rows.append(
                [
                    label,
                    f"{maker:,.0f}",
                    f"{unwind:,.0f} ({100 * unwind / maker:.1f}%)",
                    f"{paid:,.2f}",
                    f"{net:+,.2f}",
                    f"{held:,.0f}",
                ]
            )
    return table(
        [
            "plain, strict, 100 ms",
            "paper dollars traded as maker",
            "sold off as taker",
            "fees paid",
            "net",
            "still held at the end of the stretches",
        ],
        rows,
    )


def pair_table(grid: JsonDict) -> tuple[str, JsonDict]:
    name = name_of("plain", "strict", 100, "free")
    rows_by_chunk = grid["pairs"][name]
    keys = grid["pair_keys"]
    index = {k: i for i, k in enumerate(keys)}
    symbols = sorted({s for chunk in rows_by_chunk for s in chunk})
    results = []
    for symbol in symbols:
        net = np.array([chunk.get(symbol, [0.0] * len(keys))[index["net"]] for chunk in rows_by_chunk])
        traded = np.array(
            [chunk.get(symbol, [0.0] * len(keys))[index["maker_notional"]] for chunk in rows_by_chunk]
        )
        fills = int(sum(chunk.get(symbol, [0] * len(keys))[index["maker_n"]] for chunk in rows_by_chunk))
        through = int(sum(chunk.get(symbol, [0] * len(keys))[index["through_n"]] for chunk in rows_by_chunk))
        stretches = int((traded > 0).sum())
        e = ratio_estimate(net, traded, method=rule.METHOD) if traded.sum() > 0 and len(net) > 1 else None
        results.append(
            {
                "symbol": symbol,
                "fills": fills,
                "through": through,
                "traded": float(traded.sum()),
                "stretches": stretches,
                "estimate": e,
            }
        )
    traded_pairs = [r for r in results if r["estimate"] is not None and r["stretches"] >= 2]
    p_two = [2 * min(r["estimate"].p_above_zero, 1 - r["estimate"].p_above_zero) for r in traded_pairs]
    rejected = holm(p_two)
    for r, p, rej in zip(traded_pairs, p_two, rejected, strict=True):
        r["p"], r["holm"] = p, rej
    traded_pairs.sort(key=lambda r: r["estimate"].bp, reverse=True)
    quiet = [r for r in results if r not in traded_pairs]
    body = []
    for r in traded_pairs:
        e = r["estimate"]
        verdict = "above zero" if r["holm"] and e.bp > 0 else "below zero" if r["holm"] else "can't tell"
        body.append(
            [
                r["symbol"],
                f"{r['fills']:,}",
                f"{100 * r['through'] / r['fills']:.0f}%" if r["fills"] else "none",
                f"{r['traded']:,.0f}",
                f"{r['stretches']}",
                bp_cell(e),
                verdict,
            ]
        )
    for r in quiet:
        body.append(
            [
                r["symbol"],
                f"{r['fills']:,}",
                f"{100 * r['through'] / r['fills']:.0f}%" if r["fills"] else "none",
                f"{r['traded']:,.0f}",
                f"{r['stretches']}",
                "too few fills",
                "can't tell",
            ]
        )
    summary = {
        "pairs": len(results),
        "tested": len(traded_pairs),
        "above": sum(1 for r in traded_pairs if r["holm"] and r["estimate"].bp > 0),
        "below": sum(1 for r in traded_pairs if r["holm"] and r["estimate"].bp < 0),
        "positive": sum(1 for r in traded_pairs if r["estimate"].bp > 0),
        "quiet": len(quiet),
        "positive_fills": sorted(r["fills"] for r in traded_pairs if r["estimate"].bp > 0),
    }
    return table(
        [
            "pair",
            "fills",
            "fills by a price running through the order",
            "paper dollars traded",
            "stretches with a fill",
            "result in bp (95% interval)",
            "after Holm over the pairs",
        ],
        body,
    ), summary


def comparison_table(grid: JsonDict) -> str:
    """The four comparisons with Holm's correction over the four, as the study does it."""
    found = []
    for a, b in rule.COMPARISONS:
        names = [n.replace("-strict-free", "-strict-100ms-free") for n in (a, b)]
        e = paired_estimate(
            series(grid, names[0], "net"),
            series(grid, names[0], "traded"),
            series(grid, names[1], "net"),
            series(grid, names[1], "traded"),
            method=rule.METHOD,
        )
        found.append((a, b, e, 2 * min(e.p_above_zero, 1 - e.p_above_zero)))
    rejected = holm([p for *_, p in found])
    rows = []
    for (a, b, e, _), ok in zip(found, rejected, strict=True):
        result = ("better" if e.bp > 0 else "worse") if ok else "can't tell"
        rows.append([f"{a.split('-')[0]} minus {b.split('-')[0]}", bp_cell(e), result])
    return table(
        [
            "strict queue rule, 100 ms, free making",
            "difference in bp (95% interval)",
            "after Holm over the four",
        ],
        rows,
    )


def sensitivity_table(grid: JsonDict, sens: JsonDict) -> str:
    """One setting changed at a time, next to the study's own."""
    seconds = len(grid["chunk_messages"]) * grid["chunk_us"] / 1e6
    labels = {
        "plain": "plain, the study's settings",
        "plain-cap-300": "plain, cap 300 dollars instead of 100",
        "plain-cap-1000": "plain, cap 1,000 dollars",
        "plain-no-order-limit": "plain, no limit on new orders",
        "leader-edge-0.5": "leader, tolerance 0.5 bp",
        "leader-edge-1": "leader, tolerance 1 bp",
        "leader-edge-2": "leader, tolerance 2 bp",
    }
    rows = []
    sources = {**sens["chunks"], "leader-edge-0": grid["chunks"][name_of("leader", "strict", 100, "free")]}
    labels["leader-edge-0"] = "leader, tolerance 0 bp (the study's)"
    for key in (
        "plain",
        "plain-cap-300",
        "plain-cap-1000",
        "plain-no-order-limit",
        "leader-edge-0",
        "leader-edge-0.5",
        "leader-edge-1",
        "leader-edge-2",
    ):
        chunks = sources[key]
        e = ratio_estimate(
            np.array([c["net"] for c in chunks]),
            np.array([c["maker"]["notional"] for c in chunks]),
            method=rule.METHOD,
        )
        rows.append(
            [
                labels[key],
                f"{sum(c['maker']['n'] for c in chunks):,}",
                f"{sum(c['orders'] for c in chunks) / seconds:.0f}",
                bp_cell(e),
                f"{sum(c['end_inventory_quote'] for c in chunks):,.0f}",
            ]
        )
    return table(
        [
            "strict rule, 100 ms, free making",
            "fills",
            "new orders per second",
            "result in bp (95% interval)",
            "dollars still held at the ends of the stretches",
        ],
        rows,
    )


def delay_check_table(check: JsonDict) -> str:
    by = {(r["latency_us"], r["queue_rule"]): r for r in check["rows"]}
    delays = sorted({r["latency_us"] for r in check["rows"]})
    rows = []
    for d in delays:
        strict, touch = by[(d, "strict")], by[(d, "touch")]
        rows.append(
            [
                f"{d // 1000} ms",
                f"{strict['fills']:,}",
                f"{100 * strict['through'] / strict['fills']:.0f}%",
                f"{1e4 * strict['net'] / strict['traded']:+.2f}",
                f"{touch['fills']:,}",
                f"{1e4 * touch['net'] / touch['traded']:+.2f}",
            ]
        )
    return table(
        [
            "delay",
            "strict: fills",
            "strict: share by a price running through",
            "strict: bp",
            "touch: fills",
            "touch: bp",
        ],
        rows,
    )


def duty_table(grid: JsonDict) -> tuple[str, dict[str, float]]:
    rows, share = [], {}
    for strategy in STRATEGIES:
        chunks = grid["chunks"][name_of(strategy, "strict", 100, "free")]
        quoting = sum(c["quoting_us"] for c in chunks)
        total = sum(c["pair_time_us"] for c in chunks)
        stale = sum(c["stale_us"] for c in chunks)
        share[strategy] = quoting / (2 * total)
        rows.append([strategy, f"{100 * quoting / (2 * total):.0f}%", f"{100 * stale / total:.1f}%"])
    return table(
        ["strategy", "share of time a side has a quote out", "share of time the depth feed was stale"], rows
    ), share


def theory_tables(theory: JsonDict) -> str:
    out = []
    for case in theory["cases"]:
        rows = []
        for h in (0, 1, 2, 3):
            fills = [r["markouts"][h] for r in case["runs"]]
            measured = float(np.mean([f["measured_bp"] for f in fills]))
            predicted = float(np.mean([f["predicted_bp"] for f in fills]))
            se = float(np.sqrt(sum(f["standard_error_bp"] ** 2 for f in fills)) / len(fills))
            rows.append(
                [
                    HORIZONS[h],
                    f"{predicted:+.2f}",
                    f"{measured:+.2f}",
                    f"{measured - predicted:+.2f} (standard error {se:.2f})",
                ]
            )
        ledger = [
            (r["measured_net_at_mid"], r["spread_capture_less_fees"], r["inventory_result"])
            for r in case["runs"]
        ]
        worst = max(abs(m - c - i) for m, c, i in ledger)
        out.append(
            f"**{case['label']}** ({len(case['runs'])} tapes of {theory['minutes']} minutes, "
            f"{sum(r['maker_fills'] for r in case['runs']):,} maker fills)\n\n"
            + table(
                [
                    "after the fill",
                    "markout the arithmetic gives, bp",
                    "markout the engine gives, bp",
                    "difference",
                ],
                rows,
            )
            + f"\n\nNet at the mid, summed over the tapes: {sum(m for m, _, _ in ledger):+,.2f}. Spread capture less fees: "
            f"{sum(c for _, c, _ in ledger):+,.2f}. Inventory result: {sum(i for _, _, i in ledger):+,.2f}. "
            f"The largest gap between the net and the other two added up, on any tape: {worst:.1e}."
        )
    return "\n\n".join(out)


def audit_table(audit: JsonDict) -> tuple[str, JsonDict]:
    rows = []
    for a in audit["fills"]:
        trade = a["trade"]
        mo = a["markouts"][1]
        rows.append(
            [
                a["pair"],
                datetime.datetime.fromtimestamp(a["t_us"] / 1e6, datetime.UTC).strftime("%H:%M:%S"),
                f"{a['side']} {a['qty']:g} at {a['price']:g}",
                "none" if trade is None else f"{trade['qty']:g} at {trade['price']:g}",
                "no"
                if a["last_time_best_ms_before"] is None
                else f"{a['last_time_best_ms_before']:,.0f} ms before",
                "?" if a["checks"]["book_age_ms"] is None else f"{a['checks']['book_age_ms']:,.0f} ms",
                "n/a" if mo["engine_bp"] is None else f"{mo['engine_bp']:+.2f} / {mo['mine_bp']:+.2f}",
                "yes" if a["passed"] else "NO",
            ]
        )
    summary = {
        "count": len(audit["fills"]),
        "passed": sum(a["passed"] for a in audit["fills"]),
        "oldest_book_ms": max((a["checks"]["book_age_ms"] or 0) for a in audit["fills"]),
        "median_book_ms": float(np.median([a["checks"]["book_age_ms"] or 0 for a in audit["fills"]])),
    }
    return (
        table(
            [
                "pair",
                "time (UTC)",
                "the fill",
                "the trade on the tape",
                "price last best",
                "last book message",
                "markout at 1 s: engine / mine, bp",
                "all checks",
            ],
            rows,
        ),
        summary,
    )


# ---------------------------------------------------------------- charts


def svg_page(width: int, height: int, body: str, label: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
        f'role="img" aria-label="{label}" font-family="Helvetica, Arial, sans-serif" font-size="12">\n'
        "<style>text{fill:#1b2230}.grid{stroke:#e2dccd}.axis{stroke:#5b6474}.zero{stroke:#5b6474;stroke-dasharray:3 3}"
        "@media (prefers-color-scheme: dark){text{fill:#ece8df}.grid{stroke:#2b3340}.axis,.zero{stroke:#a0a8b6}"
        "svg{background:#14181f}}</style>\n"
        f'<rect width="{width}" height="{height}" fill="none"/>\n{body}</svg>\n'
    )


def configuration_chart(grid: JsonDict) -> str:
    rows = [(s, r) for s in STRATEGIES for r in RULES]
    left, top, row_h, panel_w, gap = 130, 40, 20, 280, 60
    height = top + row_h * len(rows) + 50
    width = left + 2 * panel_w + gap + 20
    body = []
    panels = (("free", "Making is free", BLUE), ("jan", "January 2027 fees", ORANGE))
    for p, (fees, title, color) in enumerate(panels):
        x0 = left + p * (panel_w + gap)
        seen = [estimate(grid, name_of(s, r, 100, fees)) for s, r in rows]
        step = next(
            s
            for s in (0.5, 1, 2, 5, 10, 20, 50)
            if (max(e.hi for e in seen) - min(e.lo for e in seen)) / s <= 6
        )
        lo = math.floor(min(e.lo for e in seen) / step) * step
        hi = math.ceil(max(0.0, max(e.hi for e in seen)) / step) * step

        def x_of(v: float, x0: int = x0, lo: float = lo, hi: float = hi) -> float:
            return x0 + (min(max(v, lo), hi) - lo) / (hi - lo) * panel_w

        body.append(f'<text x="{x0}" y="22" font-weight="bold">{title}</text>')
        ticks = np.arange(lo, hi + step / 2, step)
        for tick in ticks:
            body.append(
                f'<line class="grid" x1="{x_of(tick):.1f}" x2="{x_of(tick):.1f}" y1="{top - 8}" y2="{top + row_h * len(rows)}"/>'
            )
            body.append(
                f'<text x="{x_of(tick):.1f}" y="{top + row_h * len(rows) + 16}" text-anchor="middle">{tick:g}</text>'
            )
        body.append(
            f'<line class="zero" x1="{x_of(0):.1f}" x2="{x_of(0):.1f}" y1="{top - 8}" y2="{top + row_h * len(rows)}"/>'
        )
        body.append(
            f'<text x="{x0 + panel_w / 2}" y="{top + row_h * len(rows) + 36}" text-anchor="middle">basis points of the money traded</text>'
        )
        for i, (strategy, rule_name) in enumerate(rows):
            e = estimate(grid, name_of(strategy, rule_name, 100, fees))
            y = top + i * row_h + row_h / 2
            if p == 0:
                body.append(
                    f'<text x="{left - 8}" y="{y + 4}" text-anchor="end">{strategy}, {rule_name.replace("_", " ")}</text>'
                )
            body.append(
                f'<line x1="{x_of(e.lo):.1f}" x2="{x_of(e.hi):.1f}" y1="{y}" y2="{y}" stroke="{color}" stroke-width="2"/>'
            )
            body.append(f'<circle cx="{x_of(e.bp):.1f}" cy="{y}" r="4" fill="{color}"/>')
    return svg_page(
        width,
        height,
        "\n".join(body),
        "Result of every strategy and queue rule, in basis points, with intervals",
    )


def markout_chart(grid: JsonDict) -> str:
    width, height, left, top, w, h = 520, 330, 60, 30, 430, 230
    xs = [0.1, 1, 5, 30, 300]
    lx = [math.log10(x) for x in xs]

    def x_of(v: float) -> float:
        return left + (math.log10(v) - lx[0]) / (lx[-1] - lx[0]) * w

    curves = {}
    for rule_name in RULES:
        name = name_of("plain", rule_name, 100, "free")
        curves[rule_name] = [markout_by_chunk(grid, name, k) for k in range(5)]
    values = [v for c in curves.values() for t in c for v in t]
    lo, hi = math.floor(min([*values, 0.0])), math.ceil(max([*values, 0.0]))

    def y_of(v: float) -> float:
        return top + (hi - v) / (hi - lo) * h

    body = [f'<line class="zero" x1="{left}" x2="{left + w}" y1="{y_of(0):.1f}" y2="{y_of(0):.1f}"/>']
    for v in range(lo, hi + 1):
        body.append(f'<line class="grid" x1="{left}" x2="{left + w}" y1="{y_of(v):.1f}" y2="{y_of(v):.1f}"/>')
        body.append(f'<text x="{left - 8}" y="{y_of(v) + 4:.1f}" text-anchor="end">{v}</text>')
    for x, label in zip(xs, HORIZONS, strict=True):
        body.append(f'<text x="{x_of(x):.1f}" y="{top + h + 18}" text-anchor="middle">{label}</text>')
    body.append(
        f'<text x="{left + w / 2}" y="{top + h + 40}" text-anchor="middle">time after the fill</text>'
    )
    body.append(
        f'<text x="14" y="{top + h / 2}" transform="rotate(-90 14 {top + h / 2})" text-anchor="middle">average markout, basis points</text>'
    )
    styles = {"strict": (BLUE, ""), "pro_rata": (ORANGE, "6 3"), "touch": (GREY, "2 3")}
    for i, rule_name in enumerate(RULES):
        color, dash = styles[rule_name]
        points = [(x_of(x), y_of(c[0])) for x, c in zip(xs, curves[rule_name], strict=True)]
        path = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
        body.append(
            f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-dasharray="{dash}"/>'
        )
        for x, (mean, low, high) in zip(xs, curves[rule_name], strict=True):
            body.append(
                f'<line x1="{x_of(x) + 3 * i - 3:.1f}" x2="{x_of(x) + 3 * i - 3:.1f}" y1="{y_of(low):.1f}" y2="{y_of(high):.1f}" stroke="{color}"/>'
            )
            body.append(f'<circle cx="{x_of(x):.1f}" cy="{y_of(mean):.1f}" r="3" fill="{color}"/>')
        body.append(
            f'<line x1="{left + 12 + 120 * i}" x2="{left + 36 + 120 * i}" y1="14" y2="14" stroke="{color}" stroke-width="2" stroke-dasharray="{dash}"/>'
        )
        body.append(f'<text x="{left + 42 + 120 * i}" y="18">{rule_name.replace("_", " ")}</text>')
    return svg_page(
        width, height, "\n".join(body), "Average markout after a fill, by time since the fill and queue rule"
    )


# ---------------------------------------------------------------- the document


def plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def when(us: int) -> str:
    return datetime.datetime.fromtimestamp(us / 1e6, datetime.UTC).strftime("%H:%M UTC on %-d %B")


def markout_sentence(grid: JsonDict) -> str:
    name = name_of("plain", "strict", 100, "free")
    mean = [markout_by_chunk(grid, name, h)[0] for h in range(5)]
    return (
        f"After the average fill of the plain maker (strict rule, 100 ms) the mid has moved {-mean[0]:.2f} bp against it "
        f"within 0.1 s and {-mean[1]:.2f} bp within 1 s. After that it moves little more: {-mean[2]:.2f} bp at 5 s, "
        f"{-mean[4]:.2f} bp at 5 minutes. Touch, which assumes nothing is ahead of the order, gets more fills and "
        f"each one is a little less bad, but the markout is negative under all three rules at every horizon."
    )


def delay_sentence(grid: JsonDict, check: JsonDict) -> str:
    fills = [fills_of(grid, name_of("plain", "strict", d, "free")) for d in DELAYS_MS]
    bps = [estimate(grid, name_of("plain", "strict", d, "free")).bp for d in DELAYS_MS]
    by = {(r["latency_us"], r["queue_rule"]): r for r in check["rows"]}
    zero, hundred = by[(0, "strict")], by[(100_000, "strict")]
    lag = check["recorder_lag"]
    return (
        f"For the plain maker the result per dollar traded is {bps[0]:+.2f} bp at 10 ms, {bps[1]:+.2f} at 100 ms and {bps[2]:+.2f} at 500 ms, "
        f"on {fills[0]:,}, {fills[1]:,} and {fills[2]:,} fills. 0 ms is left out of the grid on purpose. "
        f"On BTCUSD alone over one session (`scripts/explore.py delay`, {check['hours']:.1f} hours) the plain maker has {zero['fills']:,} fills at 0 ms and "
        f"{hundred['fills']:,} at 100 ms:\n\n{delay_check_table(check)}\n\n"
        f"The fills jump between 0 ms and 1 ms and change little after 10 ms. The likely cause, which I have not traced fill by fill, is the order in which the recorder writes messages: "
        "at 0 ms a cancel takes effect at the time of the book message that shows the price move, which the recorder can write a few microseconds before the trade message of the trade the exchange matched first, "
        "so the order that was really filled is already gone. If that is right, at 0 ms the simulation loses exactly the fills that are picked off. No real account has 0 ms: "
        f"the trade messages reach this recorder a median of {lag['median_ms']:.0f} ms after the exchange's own time stamp (at least {lag['min_ms']:.0f} ms, "
        f"{lag['trades']:,} trades at the start of one hour of tape). So a delay of 10 ms is the generous end of the grid."
    )


def loss_sentence(grid: JsonDict) -> str:
    chunks = grid["chunks"][name_of("plain", "strict", 100, "free")]
    paid = sum(c["fees"] for c in chunks)
    net = sum(c["net"] for c in chunks)
    return (
        f"Of the {-net:,.2f} dollars the plain maker lost with free making, {paid:,.2f} ({100 * paid / -net:.0f}%) was the taker fee "
        "on selling off and on closing the books. The rest is price moving against the fills and the half spread given up when selling off."
    )


def calibration_section(cal: JsonDict, grid: JsonDict) -> str:
    shares = cal["share_of_time_quoting"]
    calm = {float(k.split("-")[1]): v for k, v in shares.items() if k.startswith("calm-")}
    target = shares["brain"]
    best = min(calm, key=lambda bp: abs(calm[bp] - target))
    if (
        best != runfile.CALM_MAX_RANGE_BP
        or abs(runfile.COIN_SHARE - round(shares["brain"] / shares["plain"], 2)) > 1e-9
    ):
        raise SystemExit(
            "sortaquant.runfile does not use the calm threshold and coin share that docs/calm-calibration.json gives"
        )
    rows = [
        [f"calm, range at most {bp:g} bp over 10 s", f"{100 * share:.0f}%"]
        for bp, share in sorted(calm.items())
    ]
    rows += [["plain", f"{100 * shares['plain']:.0f}%"], ["brain", f"{100 * target:.0f}%"]]
    return (
        "The two controls are only fair if they quote about as much as the brain does. `calm` quotes only while the mid has moved "
        "no more than a set number of basis points in the last 10 seconds, and `coin` quotes for a set share of ten-second "
        "blocks, drawn at random from a hash. The share of time with a quote out on this tape, strict rule, 100 ms, free making "
        "(`scripts/explore.py calibrate`, `docs/calm-calibration.json`):\n\n"
        + table(["strategy", "share of time a side has a quote out"], rows)
        + f"\n\nThe range threshold of {best:g} bp is the candidate closest to the brain's share, and `coin_share` is "
        f"{runfile.COIN_SHARE:g}, the brain's share divided by the plain maker's. Both were set from this same tape, for the "
        "share of time only and not for the result. The study matrix (`sortaquant.runfile.matrix`) uses the same two values."
    )


def stale_bullet(grid: JsonDict, gaps: JsonDict, before: JsonDict) -> str:
    quiet_shares = sorted(p["quiet_share"] for p in gaps["pairs"].values())
    old = before["configs"][name_of("plain", "strict", 100, "free")]
    old_share = old["stale_us"] / (old["pair_minutes"] * 60e6)
    now = stale_share(grid)
    fills_first, bp_first = first_stretches(grid, before["chunks"])
    return (
        "* Stale books: the first version of the engine pulled a pair's quotes when no depth frame of that pair had come for two "
        "seconds. Binance sends a depth frame only when the book changes, so on the raw tape the depth feed of a pair was silent for "
        f"more than two seconds for {100 * quiet_shares[len(quiet_shares) // 2]:.0f}% of the time for the median pair and "
        f"{100 * quiet_shares[-1]:.0f}% for the quietest ({gaps['minutes']} minutes of tape, `scripts/feed_gaps.py`). "
        f"On the first {before['chunks']} stretches that rule marked {100 * old_share:.1f}% of pair time as stale and took quiet "
        "pairs out of the market for that long. The study's own rule drops a session with more than "
        f"{100 * rule.MAX_STALE_SHARE:.0f}% of pair time lost, so it would have dropped most sessions. The engine now counts a pair "
        "as stale only after a dropped connection (until its next depth frame) or while no Binance.US message of any pair has "
        f"come for two seconds. Over all {len(grid['chunk_messages'])} stretches {100 * now:.2f}% of pair time is stale. "
        f"On the first {before['chunks']} stretches the plain maker had {old['maker_fills']:,} fills and {old['bp']:+.3f} bp before the "
        f"change (`docs/before-stale-fix.json`) and has {fills_first:,} fills and {bp_first:+.3f} bp after it, so the headline "
        "number hardly moved. The drop in fills is not the stale rule: the account's order limit, added after that file was made, throttles the robot now. "
        "What the stale rule would have changed is which sessions the study keeps."
    )


def first_stretches(grid: JsonDict, count: int) -> tuple[int, float]:
    chunks = grid["chunks"][name_of("plain", "strict", 100, "free")][:count]
    bp = 1e4 * sum(c["net"] for c in chunks) / sum(c["maker"]["notional"] for c in chunks)
    return sum(c["maker"]["n"] for c in chunks), bp


def power_sentence() -> str:
    power = load("power.json")
    at = {r["days"]: r["mde_bp"] for r in power["mde"] if r["drift_sd_bp"] == 1.0}
    return (
        "If the edge wanders from one day to the next by 1 bp, a run of 19 days would show an edge of "
        f"{at[19]:.2f} bp or more as a clear yes 80% of the time, and 5 days would need {at[5]:.2f} bp (`docs/power.json`). "
        "The wander itself is not known."
    )


def render() -> dict[str, str]:
    grid = load("exploratory-grid.json")
    theory = load("theory-check.json")
    audit = load("fill-audit.json")
    gaps = load("feed-gaps.json")
    before = load("before-stale-fix.json")
    cal = load("calm-calibration.json")
    check = load("delay-check.json")
    sens = load("exploratory-sensitivity.json")
    first = grid["first_us"]
    chunks = len(grid["chunk_messages"])
    last = first + chunks * grid["chunk_us"]
    over = overview(grid)
    pairs_md, pairs_summary = pair_table(grid)
    duty_md, _ = duty_table(grid)
    audit_md, audit_summary = audit_table(audit)
    headline = name_of("plain", "strict", 100, "free")
    headline_e = estimate(grid, headline)
    jan_e = estimate(grid, name_of("plain", "strict", 100, "jan"))
    touch_e = estimate(grid, name_of("plain", "touch", 10, "free"))
    leader_name = name_of("leader", "strict", 100, "free")
    leader_e = estimate(grid, leader_name)
    leader_diff = paired_estimate(
        series(grid, leader_name, "net"),
        series(grid, leader_name, "traded"),
        series(grid, headline, "net"),
        series(grid, headline, "traded"),
        method=rule.METHOD,
    )
    messages = sum(grid["chunk_messages"])
    stretch_bp = [
        1e4 * c["net"] / c["maker"]["notional"]
        for c in grid["chunks"][headline]
        if c["maker"]["notional"] > 0
    ]
    lines_per_sec = messages / (chunks * grid["chunk_us"] / 1e6)
    case_delay = next(c for c in theory["cases"] if "100 ms delay" in c["label"])
    delay_gap = float(
        np.mean(
            [r["markouts"][1]["measured_bp"] - r["markouts"][1]["predicted_bp"] for r in case_delay["runs"]]
        )
    )
    through = sum(1 for a in audit["fills"] if a["trade"] and abs(a["trade"]["price"] - a["price"]) > 1e-12)
    text = f"""# Exploratory results

Everything here is development data. The recorder has run on one machine since {when(first)}, which was Christmas Day in most of the world. This document uses the part of that tape in {chunks} full stretches of 10 minutes ({chunks / 6:.1f} hours), from {when(first)} to {when(last)}: {messages:,} messages from Binance.US and Binance.com ({lines_per_sec:,.0f} per second). The code, the rule and this document were all written with these numbers in view, so none of it is a test. The confirmatory sessions are a different sample and have not started.

Each stretch is replayed as its own session with the engine, starting with nothing in hand. A result is the paper money earned after fees, after selling off what the robot holds as a taker, and with what it still holds at the end sold into the visible book, divided by the money it traded as a maker, in basis points (one basis point is a hundredth of a percent). USD, USDT and USDC count as the same dollar. The interval is the study's own (Student's t with a widening for carry-over from one unit to the next), with the 10-minute stretch as the unit. The study's unit is the day. Stretches from one day share one market, so these intervals are too narrow by an amount nobody can measure from this tape.

Charts: [exploratory-configurations.svg](exploratory-configurations.svg), [exploratory-markouts.svg](exploratory-markouts.svg). The commands that make every number are listed at the end.

## What makes money

Nothing did. Of the {over["count"]} configurations (5 strategies, 3 queue rules, 3 delays, 2 fee tables), {over["positive"]} have a positive pooled result and {over["above_zero"]} have an interval entirely above zero. {over["below_zero"]} have an interval entirely below zero. The best of them is `{over["best"]}` at {bp_cell(over["best_estimate"])} bp, which is a loss, and it is the best of {over["count"]} looks, so the choosing flatters it.

The plain maker with the study's settings (strict queue rule, 100 ms delay, free making) made {bp_cell(headline_e)} bp on {fills_of(grid, headline):,} fills. The same maker under the January 2027 fees made {bp_cell(jan_e)} bp. The most generous setting in the grid for the plain maker, with a 10 ms delay and the touch queue rule (nothing ahead of the order), made {bp_cell(touch_e)} bp.

![Result of every strategy and queue rule](exploratory-configurations.svg)

The chart shows the 100 ms delay. Dots are the pooled result and the lines are 95% intervals. The two panels have different scales: the free-making losses are small beside the January ones. Results in basis points of the money traded as a maker, with the 95% interval:

{configuration_table(grid)}

### Delay

With free making and the strict rule, by delay of the order:

{delay_table(grid)}

{delay_sentence(grid, check)}

## Where the loss comes from

{where_it_goes(grid)}

{loss_sentence(grid)}

The markout of a fill is the move of the mid after it, in basis points, measured from the fill's own price and counted in the robot's favour. Averages over all fills, with 100 ms delay and free making:

{markout_table(grid)}

![Average markout after a fill](exploratory-markouts.svg)

{markout_sentence(grid)} The bars in the chart are 95% intervals over the stretches. The 5 minute column rests on fewer fills, because the last stretch has not yet run 5 minutes past its fills.

## Pair by pair

Plain, strict rule, 100 ms, free making. The unit is the stretch, so a pair needs at least two stretches with a fill to get an interval. Holm's correction is applied over the {pairs_summary["tested"]} pairs that qualify, with a family error rate of 5%, in both directions.

{pairs_md}

{pairs_summary["positive"]} of {pairs_summary["tested"]} pairs have a positive point estimate. After correction, {pairs_summary["above"]} are above zero and {pairs_summary["below"]} are below. {plural(pairs_summary["quiet"], "pair")} had too few fills to be tested. A pair listed as "can't tell" is not a pair that makes money: with so few fills most intervals are too wide to say anything, and the pairs with a positive estimate have between {pairs_summary["positive_fills"][0]} and {pairs_summary["positive_fills"][-1]} fills in {chunks / 6:.1f} hours. A fill is one matched trade message, so an order that fills in small pieces counts several times. The study will leave out pairs that were filled on fewer than {rule.MIN_PAIR_DAYS} days instead of testing them.

## Does the leader or the brain add anything

{calibration_section(cal, grid)}

Same stretches, strict rule, 100 ms, free making. Each line is a paired difference over the stretches.

{comparison_table(grid)}

The share of time each strategy had a quote out and the share of time the feed counted as stale:

{duty_md}

`leader` moves a quote when the leading price has gone past it, with a tolerance of 0 bp. That setting was fixed before this run and is the study's. It has {fills_of(grid, leader_name):,} fills against {fills_of(grid, headline):,} for `plain`, and its result per dollar traded is {bp_cell(leader_e)} bp against {bp_cell(headline_e)} bp for `plain`. The tolerances 0.5, 1 and 2 bp were run afterwards as a sensitivity check and are in the table below; none of them was chosen from.

{sensitivity_table(grid, sens)}

Moving the cap from 100 to 300 or 1,000 dollars changes how much the robot holds when a stretch ends, which is marked at the last mid price, so those rows partly measure the drift of a held position and are not new tests. The row without the order limit shows what the limit does to the plain maker. The brain's gates were all left switched off after its own tests (see `docs/brain-results.md`), so `brain` is `plain` after a warm-up of 60 seconds in each stretch, and the numbers say so: its difference from `plain` is zero within noise.

## What the plain maker is

{plain_paragraph(grid, sens)}

{who_section(grid)}## How sure, and how much data

Every interval above uses {chunks} stretches, {chunks / 6:.1f} hours in all, from one holiday. The study will use days, and its rule asks for at least {rule.MIN_DAYS} of them before it says anything but "can't tell". The plain maker's result per stretch ran from {min(stretch_bp):+.1f} to {max(stretch_bp):+.1f} bp, and {sum(b > 0 for b in stretch_bp)} of {len(stretch_bp)} stretches were above zero. This tape cannot say how the result moves from one day to the next, so it cannot say how long the study needs. {power_sentence()}

Pairs differ most in how often they fill at all: the 10 busiest pairs hold {top_share(grid)}% of the fills.

## Looking for mistakes that flatter the robot

### A market with a known answer

`scripts/theory_check.py` writes a tape in which the mid is a random walk and trades arrive at random at the best price on a random side, whatever the price does. In that market a quote at the best price earns the half spread on each fill, measured against the mid, and a trade that tells nothing about the price leaves the average markout equal to the half spread at every horizon. The arithmetic does not use the engine. The engine's markouts and its ledger are then compared with it. The ledger check is an identity: the engine's net at the mid must equal the spread capture of each fill against the mid on the tape, less fees, plus the inventory result (position times each change of the mid). Two more tapes put information in the trades: after each trade the mid moves one tick, or three, the way the trade went.

{theory_tables(theory)}

With a 100 ms delay the engine's markouts are {abs(delay_gap):.2f} bp below the arithmetic, which assumes no delay. The strategy asks to move a quote and the old order stays live for 100 ms, so a move of the price can fill it. The ledger identity still holds with the delay.

### Twenty fills followed through the raw tape

`scripts/audit_fills.py` draws {audit_summary["count"]} maker fills at random (seed {audit["seed"]}) from the headline configuration over the whole tape. For each it reads the raw lines of the pair and checks, without engine code, that there was a trade of the right side, at or through the order's price, big enough, at the fill's receive time; that the order's price was the best price on its side in the minute before; and that the mid the raw book shows 0.1, 1 and 5 seconds later gives the markout the engine reports (to within 0.5 bp). {audit_summary["passed"]} of {audit_summary["count"]} passed. In {through} of the {audit_summary["count"]} the trade printed at a different price from the order's, always on the order's side of it: a price that ran through the quote. The median age of the last book message at a fill was {audit_summary["median_book_ms"]:.0f} ms and the oldest was {audit_summary["oldest_book_ms"]:,.0f} ms.

{audit_md}

### Other places a flattering mistake could hide

* A price from the future: the markout at each horizon is taken from the book as it stood at that moment, before the event that pushed the clock past it. The 20 fills above recompute it from the raw tape and agree.
* A mid that moves with the robot's own fill: in `engine/src/engine.rs` a pair's book is changed in three places, when a depth frame arrives, when a bookTicker arrives and when the feed drops. A fill changes the position and the cash and nothing else, so there is no path from a fill to the mid.
* Missing unwinding costs: unwinds are taker orders at the far side of the visible book, level by level, with the taker fee, and positions left at the end of a stretch are valued the same way (`closing_value`), not at the mid. The table of where the loss comes from shows the share sold off and the fees.
{stale_bullet(grid, gaps, before)}
* Fills that could not happen: a fill needs a recorded trade at or through the price, after the order went live and, under the strict rule, after the queue ahead was used up. The engine's tests break each of those rules once and fail.

What the checks do not cover: queue position, which nobody can know. The strict and touch rules bound it, and the sign of the result is the same under both. Cancels ahead of an order cannot be seen on the tape, so the strict rule lets the size ahead fall only through trades at the price, and cuts it to what the book shows whenever the book shows less. A book that flickers to a smaller size pulls an order forward for good, so on a thin pair strict can give more fills than a rule that looks at trades only.

## What this says, and what it does not

On this tape a small passive maker on Binance.US lost money under every strategy, queue rule and delay in the grid, a little with free making and a lot under January's fees. The leader changed the result by {bp_cell(leader_diff)} bp per dollar traded against `plain`, the brain was the plain maker, and the volatility rule and the random control are in the comparison table. None of this is a result about the days the study will measure: it is one holiday, the intervals are too narrow, and I chose the controls' settings from the same tape for their share of time.

## Commands

    uv run python scripts/explore.py calibrate --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks {chunks}
    uv run python scripts/explore.py run --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks {chunks} --part 0/4 --out part0.json   (and 1/4, 2/4, 3/4)
    uv run python scripts/explore.py merge part0.json part1.json part2.json part3.json
    uv run python scripts/explore.py sensitivity --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks {chunks}
    uv run python scripts/explore.py delay --us 'tape/binance_us/20261225/1[2-4]-*.gz' --com 'tape/binance_com/20261225/1[2-4]-*.gz'
    uv run python scripts/theory_check.py
    uv run python scripts/audit_fills.py --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz'
    uv run python scripts/feed_gaps.py --us 'tape/binance_us/*/*.gz' --minutes {gaps["minutes"]}
    uv run python scripts/power.py
    uv run python scripts/concentration.py
    uv run python scripts/tape_notes.py FOLDER_WITH_THREE_HOURS_OF_TAPE   (writes docs/what-the-tape-says.md and docs/tape-notes.json)
    uv run python scripts/coverage_wander.py
    uv run python scripts/make_site_record.py --us 'tape/binance_us/*/*.gz' --com 'tape/binance_com/*/*.gz' --chunks {chunks}
    uv run python scripts/render_exploratory.py
"""
    return {
        "EXPLORATORY.md": text,
        "exploratory-configurations.svg": configuration_chart(grid),
        "exploratory-markouts.svg": markout_chart(grid),
    }


def plain_paragraph(grid: JsonDict, sens: JsonDict) -> str:
    name = name_of("plain", "strict", 100, "free")
    chunks = grid["chunks"][name]
    seconds = len(chunks) * grid["chunk_us"] / 1e6
    fills = sum(c["maker"]["n"] for c in chunks)
    through = sum(c["maker"]["through"] for c in chunks)
    orders = sum(c["orders"] for c in chunks)
    free = sens["chunks"]["plain-no-order-limit"]
    free_orders = sum(c["orders"] for c in free)
    free_fills = sum(c["maker"]["n"] for c in free)
    return (
        f"The plain maker moves its quote whenever the best price moves, and it is held to Binance.US's limit of 100 new orders per 10 seconds "
        f"and 200,000 per day, shared by all its pairs. Without the limit it would send {free_orders / seconds:.0f} new orders a second on this tape, "
        f"{free_orders / free_fills:.0f} per fill. With it, it sends {orders / seconds:.0f} a second, {orders / fills:.0f} per fill. {100 * through / fills:.0f}% of its fills are by a trade that printed through the order's price after the "
        "best price had moved away, inside the 100 ms the cancel takes to arrive. Those are quotes the robot was slow to move, and where the order sat in the queue matters little for them. "
        "A fill here is one matched trade message, so one order can fill in several pieces. So the result is about a robot that follows the touch, "
        "with orders of 50 dollars, a cap of 100 dollars (two same-side fills reach it, and then everything is sold off as a taker), and a 100 ms delay. "
        "It is not a result about makers who keep still, skew their quotes or hold more. The January numbers use the lowest volume tier and no BNB discount, "
        "which is the highest fee a new account would pay: the notice lists lower fees at higher volume, which this study does not model."
    )


def who_section(grid: JsonDict) -> str:
    """What the headline number is about: how late the tape is, how the leader's lead compares, how few pairs
    make the fills, what a fill is, and the one fee class that is free."""
    notes = load("tape-notes.json")
    conc = load("concentration.json")
    site = json.loads((ROOT / "site/example/exploratory.json").read_text())
    name = name_of("plain", "strict", 100, "free")
    chunks = grid["chunks"][name]
    fills = sum(c["maker"]["n"] for c in chunks)
    through = sum(c["maker"]["through"] for c in chunks)
    traded = sum(c["maker"]["notional"] for c in chunks)
    stable = {symbol for symbol, _, fee_class in instrument_list() if fee_class == "stablecoin"}
    keys = grid["pair_keys"]
    net = n = notional = sold = 0.0
    for chunk in grid["pairs"][name]:
        for symbol, row in chunk.items():
            if symbol in stable:
                net += row[keys.index("net")]
                n += row[keys.index("maker_n")]
                notional += row[keys.index("maker_notional")]
                sold += row[keys.index("unwind_notional")]
    # Until 15 January a taker pays 2 bp on every pair, stablecoins included. From then on they pay nothing.
    net_january = net + 2e-4 * sold
    sens = load("exploratory-sensitivity.json")
    seconds = len(chunks) * grid["chunk_us"] / 1e6
    sent = sum(c["orders"] for c in chunks) / seconds
    wanted = sum(c["orders"] for c in sens["chunks"]["plain-no-order-limit"]) / seconds
    stable_text = (
        f"The stablecoin pairs ({', '.join(sorted(stable))}) are the one class that stays free under the January "
        f"fees. On this tape they had {int(n):,} fills and {notional:,.0f} dollars traded, and made "
        f"{1e4 * net / notional:+.2f} bp ({net:+.3f} dollars) with the 2 bp taker fee of today. With no fee on "
        f"selling off, which is the January schedule for them, the same fills come to {1e4 * net_january / notional:+.2f} bp "
        f"({net_january:+.3f} dollars; added back from the unwind volume, so approximate). That is too few fills to say anything, and "
        "far too small a part of the pooled number to show in it."
        if notional
        else "The stablecoin pairs had no fills."
    )
    return f"""## Who this robot is

The result is about a slow, naive maker, and four facts about the tape and the robot say how slow.

* The tape is late. The trade messages reach this Mac a median of {notes["delay_median_ms_us"]:.0f} ms after the exchange stamped them on Binance.US ({notes["delay_p95_ms_us"]:.0f} ms at the 95th percentile, `docs/what-the-tape-says.md`). So the robot's view of the book is that old before it decides anything, and the order delay comes on top. {100 * through / fills:.0f}% of its fills are by a trade that printed through the order's price. The 10 ms row of the delay table is therefore not a fast maker: it still sees prices that are {notes["delay_median_ms_us"]:.0f} ms old.
* The leader cannot help by construction. On the tape the median pair is level with the leader (at most {notes["follow_median_ms_max"]:.0f} ms behind at the median) and in one case in ten it is {notes["follow_p90_ms_min"]:.0f} to {notes["follow_p90_ms_max"]:.0f} ms behind. The robot needs 100 ms to cancel. A result of "no difference from plain" for `leader` says that a robot this slow cannot use a lead this short. It does not say the leader is useless.
* The fills are in few pairs. {100 * conc["btc_fill_share"]:.0f}% of the plain maker's fills are in BTCUSDT and BTCUSD, which are one market quoted two ways, and {100 * conc["top3_fill_share"]:.0f}% are in the top three pairs ({", ".join(conc["top3"])}). The pooled figure is {conc["pooled_bp"]:+.2f} bp; without the Bitcoin pairs it is {conc["pooled_without_btc_bp"]:+.2f} bp and without the Bitcoin and Ethereum pairs {conc["pooled_without_btc_eth_bp"]:+.2f} bp (`docs/concentration.json`). "All pairs together" mostly means Bitcoin, and the other pairs did worse, not better.
* A fill is a piece of a trade. The {fills:,} fills are {site["all"]["bursts"]:,} bursts (fills of one pair and side less than a millisecond apart), and the average fill is {traded / fills:.1f} dollars on an order of 50. The account's order limit lets the robot send {100 * sent / wanted:.0f}% of the new orders it would like to ({sent:.1f} a second against {wanted:.1f}), so each pair is quoted part of the time, and which pair gets the orders depends on which of them asks first.

{stable_text}

The January fee table in this document is the lowest volume tier. The Binance.US notice has lower rates at higher volume in a chart that was not transcribed here, so no sensitivity to those tiers was run. A real account trading what this robot trades would not stay at the lowest tier, so the January numbers are a ceiling on the fees and not a likely figure.

"""


def top_share(grid: JsonDict) -> str:
    name = name_of("plain", "strict", 100, "free")
    totals: dict[str, int] = {}
    for chunk in grid["pairs"][name]:
        for symbol, row in chunk.items():
            totals[symbol] = totals.get(symbol, 0) + int(row[grid["pair_keys"].index("maker_n")])
    ordered = sorted(totals.values(), reverse=True)
    return f"{100 * sum(ordered[:10]) / sum(ordered):.0f}"


def stale_share(grid: JsonDict) -> float:
    chunks = grid["chunks"][name_of("plain", "strict", 100, "free")]
    return sum(c["stale_us"] for c in chunks) / sum(c["pair_time_us"] for c in chunks)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    files = render()
    stale = [n for n, text in files.items() if not (DOCS / n).exists() or (DOCS / n).read_text() != text]
    if args.check:
        if stale:
            sys.exit(f"out of date: {', '.join(stale)}: run scripts/render_exploratory.py")
        return
    for name, text in files.items():
        (DOCS / name).write_text(text)
        print(f"wrote docs/{name}")


if __name__ == "__main__":
    main()
