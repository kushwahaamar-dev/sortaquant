import json
from pathlib import Path

from fakes import DAY_US, START_US, make_run
from sortaquant import pagerecord
from sortaquant.results import add_run, refresh
from sortaquant.study import Days


def fill(pair: str, side: str, t_us: int, mo1: float = -1.0) -> dict:  # type: ignore[type-arg]
    return {
        "kind": "maker",
        "pair": pair,
        "side": side,
        "t_us": t_us,
        "price": "100",
        "qty": "0.5",
        "markout_own_bp": [0.0, mo1, 0.0, 0.0, None],
        "markout_leader_bp": [None] * 5,
    }


def test_pieces_of_one_trade_are_one_burst() -> None:
    t = START_US
    rows = [
        fill("BTCUSD", "buy", t),
        fill("BTCUSD", "buy", t + 300),
        fill("BTCUSD", "buy", t + 900),
        fill("BTCUSD", "sell", t + 900),
        fill("BTCUSD", "buy", t + 5_000_000),
    ]
    assert pagerecord.count_bursts(rows) == 3
    assert pagerecord.median_wait_s(rows) == 5.0


def test_the_page_record_is_written_by_refresh_and_agrees_with_the_summary(tmp_path: Path) -> None:
    root = tmp_path / "results"
    for day in range(12):
        start = START_US + day * DAY_US + 3 * 3_600_000_000
        rows = [fill("BTCUSD", "buy", start + 10_000_000), fill("BTCUSD", "buy", start + 10_000_200)]
        run = make_run(
            start,
            {"BTCUSD": -0.0002 * (1 + day % 3), "ETHUSD": 0.0},
            {"BTCUSD": 100.0, "ETHUSD": 50.0},
            fills=rows,
        )
        file = tmp_path / f"{day}.json"
        file.write_text(json.dumps(run))
        add_run(root, file)
    summary = refresh(root)
    record = json.loads((root / "record.json").read_text())
    assert record["format"] == "sortaquant-record" and record["kind"] == "results"
    assert record["sessions"] == 12 and record["units"] == 12
    btc = next(p for p in record["pairs"] if p["symbol"] == "BTCUSD")
    assert btc["fills"] == 24 and btc["bursts"] == 12
    assert btc["mo1_bp"] == -1.0
    shown = next(p for p in summary["pairs"] if p["pair"] == "BTCUSD")
    assert btc["result"] == shown["result"]
    assert btc["estimate"]["lo"] == shown["family_interval"]["lo"]
    assert record["all"]["result"] == summary["verdict"]
    assert abs(record["all"]["estimate"]["bp"] - summary["pooled"]["bp"]) < 0.001
    assert len(record["fills"]["BTCUSD"]) <= pagerecord.FILLS_PER_PAIR


def test_a_pair_is_not_called_no_when_the_touch_rule_does_not_agree(tmp_path: Path) -> None:
    days = []
    for d in range(12):
        run = make_run(
            START_US + d * DAY_US + 3 * 3_600_000_000,
            {"BTCUSD": -0.0002 * (1 + d % 2)},
            {"BTCUSD": 100.0},
            names=("plain-strict-free", "plain-touch-free"),
        )
        # The generous queue guess earns money on the same days.
        run["runs"][1]["pairs"][0]["net_quote"] = str(0.0002 * (1 + d % 2))
        days.append(run)
    from sortaquant.study import pair_table

    rows = pair_table(Days(days), "plain-strict-free", "plain-touch-free")
    assert rows[0]["result"] == "cant_tell"
    assert pair_table(Days(days), "plain-strict-free")[0]["result"] == "no"


def test_the_summary_also_shows_the_pooled_result_without_the_bitcoin_and_ethereum_pairs() -> None:
    from sortaquant.study import summarize

    runs = [
        make_run(
            START_US + d * DAY_US,
            {"BTCUSD": -0.02, "XRPUSD": 0.04 * (1 + 0.1 * (d % 3))},
            {"BTCUSD": 100.0, "XRPUSD": 100.0},
        )
        for d in range(12)
    ]
    summary = summarize(runs)
    assert abs(summary["pooled"]["bp"] - 1.2) < 0.01  # (-2 bp and +4.4 bp on equal traded value)
    assert abs(summary["pooled_without_btc_eth"]["bp"] - 4.4) < 0.01
