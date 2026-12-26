"""The file one scheduled run commits: every configuration's result for the same 50 minutes of market.

One configuration, the headline (`plain`, strict queue, free making), keeps its full session: every fill
with its markouts and
every minute row. The others keep per-pair totals and sums of markouts, which is what the statistics need
and keeps a run
file to a few megabytes. Raw market data is never in it.
"""

import json
from typing import Any

from sortaquant import config_problem

FORMAT = "sortaquant-run"
VERSION = 1
STRATEGIES = ("plain", "leader", "brain", "calm", "coin")
RULES = ("strict", "pro_rata", "touch")
FEES = {"making_is_free": "free", "january2027": "jan"}
HEADLINE = "plain-strict-free"
HORIZONS = 5

JsonDict = dict[str, Any]


def run_name(config: JsonDict) -> str:
    return f"{config['strategy']}-{config['queue_rule']}-{FEES[config['fees']]}"


CALM_MAX_RANGE_BP = 10.0
COIN_SHARE = 0.9
"""Chosen so calm and coin quote as often as brain does on the recorded tape (docs/calm-calibration.json)."""


def matrix() -> dict[str, str]:
    """Every configuration the study means to run, by name, as the JSON the engine reads."""
    extras: dict[str, JsonDict] = {
        "calm": {"calm_max_range_bp": CALM_MAX_RANGE_BP},
        "coin": {"coin_share": COIN_SHARE},
    }
    configs = [
        {"strategy": strategy, "queue_rule": rule, "fees": fees, **extras.get(strategy, {})}
        for strategy in STRATEGIES
        for rule in RULES
        for fees in FEES
    ]
    return {run_name(config): json.dumps(config) for config in configs}


def split_buildable(configs: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """The configurations the engine can run now, and for each of the others the reason it cannot."""
    runnable: dict[str, str] = {}
    skipped: dict[str, str] = {}
    for name, text in configs.items():
        problem = config_problem(text)
        if problem is None:
            runnable[name] = text
        else:
            skipped[name] = problem
    return runnable, skipped


def _sums() -> JsonDict:
    return {"n": 0, "through": 0, "notional": 0.0, "own_sum": [0.0] * HORIZONS, "own_n": [0] * HORIZONS,
            "leader_sum": [0.0] * HORIZONS, "leader_n": [0] * HORIZONS}  # fmt: skip


def summarize(session: JsonDict) -> JsonDict:
    """Per-pair totals of a session: fills by kind with markout sums, and quoting time."""
    pairs: dict[str, JsonDict] = {}
    for row in session["fills"]:
        entry = pairs.setdefault(row["pair"], {"maker": _sums(), "unwind": _sums()})[row["kind"]]
        entry["n"] += 1
        entry["through"] += int(row["through"])
        entry["notional"] += float(row["price"]) * float(row["qty"])
        for key, markouts in (("own", row["markout_own_bp"]), ("leader", row["markout_leader_bp"])):
            for h, value in enumerate(markouts):
                if value is not None:
                    entry[f"{key}_sum"][h] += value
                    entry[f"{key}_n"][h] += 1
    quoting: dict[str, JsonDict] = {}
    for minute in session["minutes"]:
        entry = quoting.setdefault(
            minute["pair"],
            {
                "minutes": 0, "bid_quote_us": 0, "ask_quote_us": 0, "stale_us": 0, "orders_sent": 0,
                "orders_refused": 0,
            },
        )
        entry["minutes"] += 1
        for key in ("bid_quote_us", "ask_quote_us", "stale_us", "orders_sent", "orders_refused"):
            entry[key] += minute[key]
    return {"fills": pairs, "quoting": quoting}


def build_run(sessions: dict[str, str], skipped: dict[str, str], check: JsonDict, code_hash: str) -> JsonDict:
    """The run file from each configuration's session JSON, as the engine wrote it."""
    parsed = {name: json.loads(text) for name, text in sessions.items()}
    reference = parsed.get(HEADLINE) or next(iter(parsed.values()))
    runs = []
    for name, session in parsed.items():
        run: JsonDict = {
            "name": name,
            "config": session["config"],
            "config_hash": session["config_hash"],
            "pairs": session["pairs"],
            "summary": summarize(session),
        }
        if name == HEADLINE:
            run["fills"] = session["fills"]
            run["minutes"] = session["minutes"]
        runs.append(run)
    return {
        "format": FORMAT,
        "version": VERSION,
        "code_hash": code_hash,
        "engine_version": reference["engine_version"],
        "instruments_fetched": reference["instruments_fetched"],
        "start_us": reference["start_us"],
        "end_us": reference["end_us"],
        "markout_horizons_us": reference["markout_horizons_us"],
        "feed": reference["feed"],
        "bad_lines": reference["bad_lines"],
        "check": check,
        "skipped": skipped,
        "runs": runs,
    }


def _civil(days: int) -> tuple[int, int, int]:
    z = days + 719_468
    era, doe = divmod(z, 146_097)
    yoe = (doe - doe // 1460 + doe // 36_524 - doe // 146_096) // 365
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    day = doy - (153 * mp + 2) // 5 + 1
    month = mp + 3 if mp < 10 else mp - 9
    return yoe + era * 400 + (month <= 2), month, day


def session_path(start_us: int) -> str:
    """Where a run that started at `start_us` goes on the results branch (the same rule as the engine's
    layout)."""
    seconds = start_us // 1_000_000
    year, month, day = _civil(seconds // 86_400)
    minute_of_day = seconds % 86_400 // 60
    return f"sessions/{year:04}/{month:02}/{day:02}/{minute_of_day // 60:02}{minute_of_day % 60:02}.json"


def index_entry(run: JsonDict) -> JsonDict:
    """The line `index.json` keeps for a run file, in the shape of schema/index-1.schema.json."""
    headline = next((r for r in run["runs"] if r["name"] == HEADLINE), run["runs"][0])
    return {
        "path": session_path(run["start_us"]),
        "start_us": run["start_us"],
        "end_us": run["end_us"],
        "code_hash": run["code_hash"],
        "config_hash": headline["config_hash"],
        "maker_fills": sum(p["maker_fills"] for p in headline["pairs"]),
    }
