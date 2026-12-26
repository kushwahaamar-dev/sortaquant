"""From run files to the answer: which sessions count, the table of days, the estimates and the verdict in
the words
fixed in advance (sortaquant.rule)."""

import datetime as dt
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from sortaquant import rule
from sortaquant.runfile import HEADLINE, JsonDict
from sortaquant.stats import Estimate, Floats, holm, paired_estimate, ratio_estimate

Day = str


def load_runs(root: Path) -> list[JsonDict]:
    """Every run file under `root/sessions`, oldest first."""
    runs = [json.loads(path.read_text()) for path in sorted((root / "sessions").glob("*/*/*/*.json"))]
    return sorted(runs, key=lambda run: run["start_us"])


def day_of(run: JsonDict) -> Day:
    return dt.datetime.fromtimestamp(run["start_us"] / 1e6, dt.UTC).strftime("%Y-%m-%d")


def _by_name(run: JsonDict) -> dict[str, JsonDict]:
    return {r["name"]: r for r in run["runs"]}


def why_dropped(run: JsonDict, code_hash: str | None = None) -> str | None:
    """The reason a run file does not count, or None if it does."""
    if code_hash is not None and run["code_hash"] != code_hash:
        return "other code"
    if run["start_us"] >= rule.FEE_CHANGE_US or run["end_us"] > rule.FEE_CHANGE_US:
        return "after the fee change"
    if not run["check"]["identical"]:
        return "live and replay differ"
    if run["end_us"] - run["start_us"] < rule.MIN_SESSION_US:
        return "too short"
    headline = _by_name(run).get(HEADLINE)
    if headline is None:
        return "no headline run"
    quoting = headline["summary"]["quoting"]
    stale = sum(q["stale_us"] for q in quoting.values())
    if stale > rule.MAX_STALE_SHARE * len(quoting) * (run["end_us"] - run["start_us"]):
        return "feed lost too long"
    frames = sum(run["check"]["frames"].values())
    # The engine and the runner count the same lines, so take the larger of the two, not their sum.
    unreadable = max(run["bad_lines"], run["check"].get("unreadable_frames", 0))
    if frames and unreadable > rule.MAX_UNREADABLE_SHARE * frames:
        return "frames unreadable"
    if sum(pair["maker_fills"] for pair in headline["pairs"]) == 0:
        return "no fills"
    return None


class Days:
    """Money earned and money traded per day, from the runs that count."""

    def __init__(self, runs: list[JsonDict], code_hash: str | None = None) -> None:
        self.kept: list[JsonDict] = []
        self.dropped: list[tuple[str, str]] = []
        for run in runs:
            reason = why_dropped(run, code_hash)
            if reason:
                self.dropped.append((day_of(run), reason))
            else:
                self.kept.append(run)
        self.days: list[Day] = sorted({day_of(run) for run in self.kept})

    def series(
        self, name: str, pair: str | None = None, skip: tuple[str, ...] = ()
    ) -> tuple[Floats, Floats] | None:
        """(net, traded) for each day, for one pair or all pairs added together, leaving out pairs whose
        symbol starts with one of `skip`. None if this configuration never ran."""
        net: dict[Day, float] = defaultdict(float)
        traded: dict[Day, float] = defaultdict(float)
        seen = False
        for run in self.kept:
            found = _by_name(run).get(name)
            if found is None:
                continue
            seen = True
            day = day_of(run)
            for row in found["pairs"]:
                if pair in (None, row["symbol"]) and not row["symbol"].startswith(skip):
                    net[day] += float(row["net_quote"])
            for symbol, fills in found["summary"]["fills"].items():
                if pair in (None, symbol) and not symbol.startswith(skip):
                    traded[day] += fills["maker"]["notional"]
        if not seen:
            return None
        return (
            np.array([net[d] for d in self.days]),
            np.array([traded[d] for d in self.days]),
        )

    def pairs(self, name: str) -> list[str]:
        symbols = {
            row["symbol"] for run in self.kept for r in run["runs"] if r["name"] == name for row in r["pairs"]
        }
        return sorted(symbols)


def _round(estimate: Estimate) -> JsonDict:
    return {
        "bp": round(estimate.bp, 3),
        "lo": round(estimate.lo, 3),
        "hi": round(estimate.hi, 3),
        "se": round(estimate.se, 3),
        "days": estimate.days,
    }


def pooled(days: Days, name: str, level: float = rule.LEVEL, skip: tuple[str, ...] = ()) -> Estimate | None:
    series = days.series(name, skip=skip)
    if series is None or len(days.days) < 2 or series[1].sum() <= 0:
        return None
    return ratio_estimate(*series, level=level, method=rule.METHOD)


def classify(estimate: Estimate | None, days: int, generous: Estimate | None = None) -> str:
    """ "yes", "no" or "cant_tell" for one interval, under the rule.

    A yes needs the strict queue rule's interval above zero. A no needs it below zero and, when the touch
    rule (the most generous one) ran, that interval below zero too: nobody can know the queue position, so a
    loss that disappears under a generous guess is not a no. An interval with no width (every day pulled the
    same way, which happens when almost nothing traded) is never a yes or a no.
    """
    if estimate is None or days < rule.MIN_DAYS or estimate.se <= 0:
        return "cant_tell"
    if estimate.lo > 0:
        return "yes"
    if estimate.hi < 0 and (generous is None or generous.hi < 0):
        return "no"
    return "cant_tell"


def days_needed(estimate: Estimate) -> int | None:
    """About how many days of the same kind would put the interval clear of zero, if the estimate is right."""
    if estimate.bp == 0 or estimate.se <= 0:
        return None
    from sortaquant.stats import t_quantile

    need = estimate.days
    for _ in range(20):
        t = t_quantile(1 - (1 - rule.LEVEL) / 2, max(need - 1, 1))
        need = math.ceil(estimate.days * (t * estimate.se / abs(estimate.bp)) ** 2)
    return max(need, rule.MIN_DAYS)


def pair_table(days: Days, name: str, generous: str | None = None) -> list[JsonDict]:
    """Every pair that traded, with its interval at the family level and whether it clears zero after Holm's
    correction. A pair filled on fewer than MIN_PAIR_DAYS days is listed as too thin to test and is not part
    of the family. As for the pooled answer, a no also needs the family interval under the `generous` queue
    rule (the touch rule) to be below zero, when that configuration ran."""
    rows: list[JsonDict] = []
    tested: list[tuple[str, Estimate]] = []
    for symbol in days.pairs(name):
        series = days.series(name, symbol)
        if series is None or len(days.days) < 2 or series[1].sum() <= 0:
            rows.append({"pair": symbol, "result": "no fills"})
        elif int((series[1] > 0).sum()) < rule.MIN_PAIR_DAYS:
            rows.append({"pair": symbol, "result": "too thin", "active_days": int((series[1] > 0).sum())})
        else:
            tested.append((symbol, ratio_estimate(*series, level=rule.LEVEL, method=rule.METHOD)))
    family = len(tested)
    for symbol, est in tested:
        wide = ratio_estimate(*days.series(name, symbol), level=1 - rule.ALPHA / family, method=rule.METHOD)  # type: ignore[misc]
        p_two = 2 * min(est.p_above_zero, 1 - est.p_above_zero)
        row: JsonDict = {
            "pair": symbol,
            "estimate": _round(est),
            "family_interval": _round(wide),
            "p_two_sided": p_two,
        }
        touch = days.series(generous, symbol) if generous else None
        if touch is not None and touch[1].sum() > 0:
            row["generous_family_hi"] = round(
                ratio_estimate(*touch, level=1 - rule.ALPHA / family, method=rule.METHOD).hi, 3
            )
        rows.append(row)
    rejected = holm([r["p_two_sided"] for r in rows if "estimate" in r], rule.ALPHA)
    it = iter(rejected)
    enough_days = len(days.days) >= rule.MIN_DAYS
    for row in rows:
        if "estimate" in row:
            ok = next(it)
            real = enough_days and row["estimate"]["se"] > 0
            row["result"] = (
                "yes"
                if ok and row["estimate"]["bp"] > 0 and real
                else "no"
                if row["family_interval"]["hi"] < 0 and row.get("generous_family_hi", -1) < 0 and real
                else "cant_tell"
            )
    return sorted(rows, key=lambda r: (r["result"] in ("no fills", "too thin"), r["pair"]))


def comparisons(days: Days) -> list[JsonDict]:
    """How much better each of the four contenders did, with Holm's correction over the ones that ran. The
    interval printed is the plain 95% one; "better" and "worse" need the corrected test as well."""
    out: list[JsonDict] = []
    for a, b in rule.COMPARISONS:
        sa, sb = days.series(a), days.series(b)
        if sa is None or sb is None or len(days.days) < 2 or sa[1].sum() <= 0 or sb[1].sum() <= 0:
            out.append({"a": a, "b": b, "result": "not run"})
            continue
        est = paired_estimate(*sa, *sb, level=rule.LEVEL, method=rule.METHOD)
        out.append(
            {
                "a": a,
                "b": b,
                "estimate": _round(est),
                "p_two_sided": 2 * min(est.p_above_zero, 1 - est.p_above_zero),
            }
        )
    ran = [row for row in out if "estimate" in row]
    rejected = holm([row["p_two_sided"] for row in ran], rule.ALPHA)
    for row, ok in zip(ran, rejected, strict=True):
        bp = row["estimate"]["bp"]
        enough = len(days.days) >= rule.MIN_DAYS and row["estimate"]["se"] > 0
        row["result"] = ("a better" if bp > 0 else "a worse") if ok and enough else "not distinguishable"
    return out


def _date(day: Day) -> str:
    return dt.date.fromisoformat(day).strftime("%-d %B %Y")


def verdict_text(estimate: Estimate | None, days: Days, generous: Estimate | None = None) -> str:
    n = len(days.days)
    if n == 0:
        return "Can't tell. No session that counts has been recorded yet."
    if estimate is None:
        return (
            f"Can't tell. Only {n} day so far; an interval needs at least two days."
            if n == 1
            else ("Can't tell. Nothing was traded on the days so far.")
        )
    kind = classify(estimate, n, generous)
    scope = rule.SCOPE.format(first=_date(days.days[0]), last=_date(days.days[-1]))
    fields: dict[str, Any] = {
        "days": n,
        "bp": estimate.bp,
        "lo": estimate.lo,
        "hi": estimate.hi,
        "loss": -estimate.bp,
        "scope": scope,
    }
    if kind == "cant_tell":
        if n < rule.MIN_DAYS:
            fields["why"] = f"rests on fewer than {rule.MIN_DAYS} days"
        elif estimate.hi < 0:
            fields["why"] = (
                "is below zero, but a more generous guess about the queue does not rule out a gain"
            )
        else:
            fields["why"] = "does not clear zero"
        need = days_needed(estimate)
        fields["more"] = (
            f"About {need} days like these would settle it if the estimate holds. " if need else ""
        )
    return rule.WORDING[kind].format(**fields)


def summarize(runs: list[JsonDict], code_hash: str | None = None) -> JsonDict:
    """Everything the page and the README print about the record, as one JSON-ready dictionary."""
    days = Days(runs, code_hash)
    head = pooled(days, rule.HEADLINE)
    generous = pooled(days, rule.GENEROUS)
    mostly_btc = pooled(days, rule.HEADLINE, skip=rule.BIG_TWO)
    jan = pooled(days, rule.JANUARY)
    jan_generous = pooled(days, rule.JANUARY_GENEROUS)
    n = len(days.days)
    dropped: dict[str, int] = defaultdict(int)
    for _, reason in days.dropped:
        dropped[reason] += 1
    return {
        "sessions": len(runs),
        "sessions_counted": len(days.kept),
        "sessions_dropped": dict(dropped),
        "code_hashes": dict(Counter(run["code_hash"] for run in runs)),
        "code_hash": code_hash,
        "days": n,
        "first_day": days.days[0] if days.days else None,
        "last_day": days.days[-1] if days.days else None,
        "failures": [],
        "headline": rule.HEADLINE,
        "pooled": _round(head) if head else None,
        "verdict": classify(head, n, generous),
        "verdict_text": verdict_text(head, days, generous),
        "generous": _round(generous) if generous else None,
        "pooled_without_btc_eth": _round(mostly_btc) if mostly_btc else None,
        "days_needed": days_needed(head) if head else None,
        "january": _round(jan) if jan else None,
        "january_verdict": classify(jan, n, jan_generous),
        "january_pairs": pair_table(days, rule.JANUARY, rule.JANUARY_GENEROUS) if n >= 2 else [],
        "pairs": pair_table(days, rule.HEADLINE, rule.GENEROUS) if n >= 2 else [],
        "comparisons": comparisons(days) if n >= 2 else [],
    }


def _interval(row: JsonDict) -> str:
    return f"{row['bp']:+7.2f}  [{row['lo']:+.2f}, {row['hi']:+.2f}]"


def render(summary: JsonDict, interim: bool = False) -> str:
    """The summary as plain text for a terminal or a job log. `interim` says in front that this is not the
    verdict."""
    lines = (
        ["Interim, not the verdict. The verdict is written once, when the study window has closed.", ""]
        if interim
        else []
    ) + [
        f"sessions counted {summary['sessions_counted']} of {summary['sessions']}"
        + (f", dropped: {summary['sessions_dropped']}" if summary["sessions_dropped"] else ""),
        *([f"failed sessions with a note: {len(summary['failures'])}"] if summary["failures"] else []),
        f"days {summary['days']}"
        + (f" ({summary['first_day']} to {summary['last_day']})" if summary["days"] else ""),
        "",
        summary["verdict_text"],
    ]
    if summary["generous"]:
        lines += ["", f"with the generous (touch) queue rule: {_interval(summary['generous'])} basis points"]
    if summary["pooled_without_btc_eth"]:
        lines += [
            "",
            "all pairs except the Bitcoin and Ethereum pairs: "
            f"{_interval(summary['pooled_without_btc_eth'])} basis points",
        ]
    if summary["january"]:
        lines += [
            "",
            f"under January's fees, all pairs: {_interval(summary['january'])} basis points "
            f"({summary['january_verdict']})",
        ]
    for title, rows in (
        ("pair by pair, free making", summary["pairs"]),
        ("pair by pair, January fees", summary["january_pairs"]),
    ):
        if rows:
            lines += ["", title + " (basis points, 95% interval; result after correcting for all pairs)"]
            lines += [
                f"  {r['pair']:9} {_interval(r['estimate']) if 'estimate' in r else '':28} {r['result']}"
                for r in rows
            ]
    for c in summary["comparisons"]:
        shown = _interval(c["estimate"]) if "estimate" in c else ""
        lines.append(f"{c['a']} minus {c['b']}: {shown} {c['result']}")
    return "\n".join(lines)
