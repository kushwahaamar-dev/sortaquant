"""The file the page reads for its table and its fan: `record.json` on the results branch, and the same shape
for the exploratory record the page ships with.

The page does no statistics of its own. Intervals and the words yes, no and can't tell come from
sortaquant.study, so the page cannot disagree with the verdict the tagged code prints. The file holds
per-pair totals and a sample of fills (side, time, markouts), never market data.
"""

import random
from collections import defaultdict
from typing import Protocol

import numpy as np

from sortaquant.runfile import HEADLINE, JsonDict
from sortaquant.stats import Floats
from sortaquant.study import Days, classify, pair_table, pooled

FORMAT = "sortaquant-record"
VERSION = 1
BURST_US = 1000
"""Pieces of one trade message that were matched against one order arrive within a millisecond of each other.
Fills of one pair and side that close together are counted as one burst."""
FILLS_PER_PAIR = 120
RECENT_SESSIONS = 4
SAMPLE_SEED = 20261225


class Units(Protocol):
    """What the study's tables need from the periods that serve as the unit of an interval."""

    days: list[str]

    def series(
        self, name: str, pair: str | None = None, skip: tuple[str, ...] = ()
    ) -> tuple[Floats, Floats] | None: ...

    def pairs(self, name: str) -> list[str]: ...


class Stretches:
    """Exploratory periods (each a stretch of the tape) as the units of an interval, in place of days."""

    def __init__(self, views: list[JsonDict]) -> None:
        self.days = [str(i) for i in range(len(views))]
        self._net: list[dict[str, float]] = []
        self._traded: list[dict[str, float]] = []
        for view in views:
            self._net.append({p["symbol"]: float(p["net_quote"]) for p in view["pairs"]})
            traded: dict[str, float] = defaultdict(float)
            for row in view["fills"]:
                if row["kind"] == "maker":
                    traded[row["pair"]] += float(row["price"]) * float(row["qty"])
            self._traded.append(traded)

    def series(
        self, name: str, pair: str | None = None, skip: tuple[str, ...] = ()
    ) -> tuple[Floats, Floats] | None:
        def pick(book: list[dict[str, float]]) -> Floats:
            return np.array(
                [sum(v for k, v in b.items() if pair in (None, k) and not k.startswith(skip)) for b in book]
            )

        return pick(self._net), pick(self._traded)

    def pairs(self, name: str) -> list[str]:
        return sorted({s for net in self._net for s in net})


def view_of_run(run: JsonDict) -> JsonDict:
    """A run file reduced to the headline configuration, in the shape `build` reads."""
    headline = next(r for r in run["runs"] if r["name"] == HEADLINE)
    return {
        "start_us": run["start_us"],
        "end_us": run["end_us"],
        "pairs": headline["pairs"],
        "fills": headline["fills"],
        "feed": run["feed"],
    }


def count_bursts(rows: list[JsonDict]) -> int:
    last: dict[tuple[str, str], int] = {}
    bursts = 0
    for row in rows:
        key = (row["pair"], row["side"])
        if key not in last or row["t_us"] - last[key] >= BURST_US:
            bursts += 1
        last[key] = row["t_us"]
    return bursts


def median_wait_s(rows: list[JsonDict]) -> float | None:
    """Median time between one burst of fills and the next, over the sessions given, in seconds."""
    starts: list[int] = []
    last = -(10**18)
    for row in sorted(rows, key=lambda r: r["t_us"]):
        if row["t_us"] - last >= BURST_US:
            starts.append(row["t_us"])
        last = row["t_us"]
    if len(starts) < 2:
        return None
    return float(np.median(np.diff(starts))) / 1e6


def _shown(row: JsonDict) -> JsonDict | None:
    """The pair's estimate with the interval widened for looking at every pair, which is the one its result
    word is based on."""
    if "estimate" not in row:
        return None
    wide = row["family_interval"]
    return {"bp": row["estimate"]["bp"], "lo": wide["lo"], "hi": wide["hi"]}


def _sample(rows: list[JsonDict], rng: random.Random) -> list[JsonDict]:
    keep = rng.sample(rows, FILLS_PER_PAIR) if len(rows) > FILLS_PER_PAIR else rows
    return [
        {
            "side": r["side"],
            "t_us": r["t_us"],
            "markout_own_bp": [None if m is None else round(m, 2) for m in r["markout_own_bp"]],
            "markout_leader_bp": [None if m is None else round(m, 2) for m in r["markout_leader_bp"]],
        }
        for r in sorted(keep, key=lambda r: r["t_us"])
    ]


def build(
    kind: str,
    views: list[JsonDict],
    units: Units,
    recent: int | None = None,
) -> JsonDict:
    """The page's record from sessions (`views`, oldest first) and the units their intervals are over.
    `recent` limits the fan's sample of fills to the latest sessions."""
    maker = [[r for r in v["fills"] if r["kind"] == "maker"] for v in views]
    by_pair: dict[str, list[JsonDict]] = defaultdict(list)
    for rows in maker:
        for row in rows:
            by_pair[row["pair"]].append(row)
    table = pair_table(units, HEADLINE)  # type: ignore[arg-type]
    all_est = pooled(units, HEADLINE)  # type: ignore[arg-type]
    n = len(units.days)
    pairs = []
    for row in table:
        sym = row["pair"]
        rows = by_pair.get(sym, [])
        marks = [r["markout_own_bp"][1] for r in rows if r["markout_own_bp"][1] is not None]
        pairs.append(
            {
                "symbol": sym,
                "fills": len(rows),
                "bursts": count_bursts(rows),
                "wait_s": median_wait_s(rows),
                "mo1_bp": round(sum(marks) / len(marks), 2) if marks else None,
                "units": n,
                "estimate": _shown(row),
                "result": row["result"],
                "active_units": row.get("active_days"),
            }
        )
    window = views[-recent:] if recent else views
    rng = random.Random(SAMPLE_SEED)
    sample_rows: dict[str, list[JsonDict]] = defaultdict(list)
    for rows in maker[len(views) - len(window) :]:
        for row in rows:
            sample_rows[row["pair"]].append(row)
    flat = [r for rows in maker for r in rows]
    gaps = [sum(len(f["gaps"]) for f in v["feed"]) for v in views]
    silence = max((f["longest_silence_us"] for v in views for f in v["feed"]), default=0)
    return {
        "format": FORMAT,
        "version": VERSION,
        "kind": kind,
        "sessions": len(views),
        "units": n,
        "first_us": views[0]["start_us"] if views else None,
        "last_us": views[-1]["end_us"] if views else None,
        "gap_sessions": sum(1 for g in gaps if g),
        "longest_silence_s": silence / 1e6,
        "all": {
            "fills": len(flat),
            "bursts": count_bursts(flat),
            "estimate": None if all_est is None else {"bp": all_est.bp, "lo": all_est.lo, "hi": all_est.hi},
            "result": classify(all_est, n),
        },
        "pairs": pairs,
        "fills": {sym: _sample(rows, rng) for sym, rows in sorted(sample_rows.items())},
    }


def from_runs(days: Days) -> JsonDict:
    """The record of the sessions that count, in units of days."""
    return build("results", [view_of_run(r) for r in days.kept], days, RECENT_SESSIONS)


def from_stretches(views: list[JsonDict]) -> JsonDict:
    """The exploratory record: one view per stretch of the recorded tape, each a unit of its own. The caller
    passes full sessions, so counts and waits do not come from the sample."""
    return build("exploratory", views, Stretches(views))
