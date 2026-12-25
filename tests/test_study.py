import json
from pathlib import Path

import numpy as np
import pytest
from fakes import DAY_US, START_US, make_run
from sortaquant import rule
from sortaquant.results import add_run, refresh, write_final
from sortaquant.study import Days, summarize, verdict_text, why_dropped

PAIRS = ["BTCUSD", "ETHUSD"]


def day_run(day: int, bp: float, hour: int = 3, **kwargs: object) -> dict:  # type: ignore[type-arg]
    traded = {"BTCUSD": 10_000.0, "ETHUSD": 5_000.0}
    net = {s: bp / 1e4 * traded[s] for s in PAIRS}
    return make_run(START_US + day * DAY_US + hour * 3_600_000_000, net, traded, **kwargs)  # type: ignore[arg-type]


def wobbly_runs(days: int, centre_bp: float, wobble: float = 0.3) -> list[dict]:  # type: ignore[type-arg]
    rng = np.random.default_rng(4)
    return [day_run(d, centre_bp + wobble * rng.standard_normal()) for d in range(days)]


def test_a_clearly_losing_maker_gets_no_and_the_words_follow_the_rule() -> None:
    summary = summarize(wobbly_runs(15, -2.4))
    assert summary["verdict"] == "no"
    assert summary["verdict_text"].startswith("No. Over 15 days the plain maker lost 2.")
    assert "Binance.US from 1 January 2027 to 15 January 2027" in summary["verdict_text"]
    assert summary["generous"] is None


def test_a_loss_that_vanishes_under_the_generous_queue_rule_is_not_a_no() -> None:
    names = ("plain-strict-free", "plain-touch-free")
    traded = {"BTCUSD": 10_000.0}
    rng = np.random.default_rng(2)
    runs = []
    for d in range(15):
        strict = {"BTCUSD": (-2.4 + 0.3 * rng.standard_normal()) / 1e4 * 10_000}
        touch = {"BTCUSD": (0.0 + 0.3 * rng.standard_normal()) / 1e4 * 10_000}
        run = make_run(START_US + d * DAY_US, strict, traded, names)
        run["runs"][1]["pairs"][0]["net_quote"] = str(touch["BTCUSD"])
        runs.append(run)
    summary = summarize(runs)
    assert summary["verdict"] == "cant_tell"
    assert "more generous guess about the queue" in summary["verdict_text"]


def test_a_clearly_winning_maker_gets_yes() -> None:
    summary = summarize(wobbly_runs(15, 1.5))
    assert summary["verdict"] == "yes"
    assert summary["verdict_text"].startswith("Yes. Over 15 days the plain maker earned +1.")


def test_an_interval_around_zero_is_cant_tell_and_says_how_many_days_are_missing() -> None:
    summary = summarize(wobbly_runs(12, 0.05, wobble=1.0))
    assert summary["verdict"] == "cant_tell"
    assert "does not clear zero" in summary["verdict_text"]
    assert summary["days_needed"] and summary["days_needed"] > 12


def test_fewer_days_than_the_minimum_is_cant_tell_whatever_the_interval_says() -> None:
    summary = summarize(wobbly_runs(rule.MIN_DAYS - 1, -5.0, wobble=0.01))
    assert summary["verdict"] == "cant_tell"
    assert f"fewer than {rule.MIN_DAYS} days" in summary["verdict_text"]


def test_no_sessions_at_all_is_cant_tell() -> None:
    summary = summarize([])
    assert summary["verdict"] == "cant_tell" and summary["days"] == 0
    assert "No session that counts" in summary["verdict_text"]


def test_dropped_sessions_are_counted_by_reason_and_never_replaced() -> None:
    good = day_run(0, 1.0)
    cases = {
        "live and replay differ": day_run(1, 1.0, identical=False),
        "too short": day_run(2, 1.0, minutes=20),
        "feed lost too long": day_run(3, 1.0, stale_share=0.5),
        "other code": day_run(4, 1.0, code_hash="someone else"),
        "after the fee change": make_run(
            rule.FEE_CHANGE_US + 3_600_000_000, {"BTCUSD": 1.0}, {"BTCUSD": 1.0}
        ),
        "no headline run": day_run(5, 1.0, names=("plain-strict-jan",)),
    }
    for reason, run in cases.items():
        assert why_dropped(run, "tag") == reason
    assert why_dropped(good, "tag") is None
    summary = summarize([good, *cases.values()], "tag")
    assert summary["sessions"] == 7 and summary["sessions_counted"] == 1
    assert summary["sessions_dropped"] == dict.fromkeys(cases, 1)


def test_a_session_that_straddles_the_fee_change_is_dropped() -> None:
    run = make_run(rule.FEE_CHANGE_US - 10 * 60_000_000, {"BTCUSD": 1.0}, {"BTCUSD": 1.0})
    assert why_dropped(run) == "after the fee change"


def test_thin_days_count_and_days_add_their_sessions() -> None:
    runs = [day_run(0, 1.0, hour=3), day_run(0, 3.0, hour=9), day_run(1, 2.0, hour=3)]
    days = Days(runs)
    assert days.days == ["2027-01-01", "2027-01-02"]
    net, traded = days.series("plain-strict-free") or (None, None)
    assert traded is not None and net is not None
    assert list(traded) == [30_000.0, 15_000.0]
    assert net[0] == pytest.approx((1.0 + 3.0) / 1e4 * 15_000)


def test_pairs_are_corrected_for_looking_at_many() -> None:
    runs = []
    rng = np.random.default_rng(8)
    for d in range(14):
        traded = {f"P{i}": 1000.0 for i in range(30)}
        net = {s: float(rng.normal(0.0, 0.3)) for s in traded}
        net["P0"] += 0.8  # one pair with a real edge
        runs.append(make_run(START_US + d * DAY_US, net, traded))
    table = {r["pair"]: r for r in summarize(runs)["pairs"]}
    assert table["P0"]["result"] == "yes"
    assert sum(r["result"] == "yes" for r in table.values()) == 1


def test_paired_comparison_is_made_only_when_both_configurations_ran() -> None:
    runs = [day_run(d, 1.0) for d in range(12)]
    assert all(c["result"] == "not run" for c in summarize(runs)["comparisons"])


def test_results_branch_files_are_placed_by_date_and_never_overwritten(tmp_path: Path) -> None:
    run = day_run(0, 1.0)
    source = tmp_path / "run.json"
    source.write_text(json.dumps(run))
    root = tmp_path / "results"
    placed = add_run(root, source)
    assert placed == root / "sessions/2027/01/01/0300.json"
    with pytest.raises(FileExistsError):
        add_run(root, source)
    summary = refresh(root)
    index = json.loads((root / "index.json").read_text())
    assert [e["path"] for e in index["sessions"]] == ["sessions/2027/01/01/0300.json"]
    assert summary["sessions_counted"] == 1 and (root / "SUMMARY.md").exists()


def test_the_final_verdict_is_written_once(tmp_path: Path) -> None:
    root = tmp_path / "results"
    source = tmp_path / "run.json"
    source.write_text(json.dumps(day_run(0, 1.0)))
    add_run(root, source)
    assert write_final(root) is True
    first = (root / "FINAL.md").read_text()
    assert first.startswith("Can't tell.")
    assert write_final(root) is False
    assert (root / "FINAL.md").read_text() == first


def test_verdict_wording_has_a_sentence_for_each_outcome() -> None:
    assert set(rule.WORDING) == {"yes", "no", "cant_tell"}
    assert verdict_text(None, Days([])).startswith("Can't tell.")
