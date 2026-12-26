"""Run files made by hand, with exactly the money and the dates a test needs."""

from sortaquant.runfile import FORMAT, VERSION, JsonDict

MINUTE_US = 60_000_000
DAY_US = 86_400 * 1_000_000
START_US = 1_798_761_600_000_000  # 2027-01-01 00:00 UTC


def make_run(
    start_us: int,
    net: dict[str, float],
    traded: dict[str, float],
    names: tuple[str, ...] = ("plain-strict-free", "plain-strict-jan"),
    minutes: int = 50,
    identical: bool = True,
    stale_share: float = 0.0,
    code_hash: str = "tag",
    maker_fills: int = 5,
    bad_lines: int = 0,
    unreadable_frames: int = 0,
    fills: list[JsonDict] | None = None,
) -> JsonDict:
    end_us = start_us + minutes * MINUTE_US
    runs = []
    for name in names:
        run: JsonDict = {
            "name": name,
            "config": {},
            "config_hash": "c" * 64,
            "pairs": [
                {"symbol": s, "maker_fills": maker_fills, "net_quote": str(net[s]), "trade_id_holes": 0}
                for s in net
            ],
            "summary": {
                "fills": {s: {"maker": {"n": 5, "notional": traded[s]}} for s in net},
                "quoting": {
                    s: {"minutes": minutes, "stale_us": int(stale_share * (end_us - start_us))} for s in net
                },
            },
        }
        if name == "plain-strict-free":
            run["fills"] = fills or []
            run["minutes"] = []
        runs.append(run)
    return {
        "format": FORMAT,
        "version": VERSION,
        "code_hash": code_hash,
        "engine_version": "0.2.0",
        "instruments_fetched": "2026-12-25",
        "start_us": start_us,
        "end_us": end_us,
        "markout_horizons_us": [100_000, 1_000_000, 5_000_000, 30_000_000, 300_000_000],
        "feed": [],
        "bad_lines": bad_lines,
        "check": {
            "configs": len(names),
            "frames": {"us": 1000, "com": 1000},
            "unreadable_frames": unreadable_frames,
            "identical": identical,
            "differs": [],
        },
        "skipped": {},
        "runs": runs,
    }
