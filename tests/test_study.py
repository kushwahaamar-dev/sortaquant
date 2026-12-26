import datetime as dt
import hashlib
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
        "frames unreadable": day_run(6, 1.0, unreadable_frames=40),
        "no fills": day_run(7, 1.0, maker_fills=0),
    }
    for reason, run in cases.items():
        assert why_dropped(run, "tag") == reason
    assert why_dropped(good, "tag") is None
    summary = summarize([good, *cases.values()], "tag")
    assert summary["sessions"] == 9 and summary["sessions_counted"] == 1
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


def test_a_changed_message_format_that_makes_most_frames_unreadable_drops_the_session() -> None:
    assert why_dropped(day_run(0, 1.0, bad_lines=5000), "tag") == "frames unreadable"
    assert why_dropped(day_run(0, 1.0, bad_lines=10, unreadable_frames=5), "tag") is None


def test_the_unreadable_limit_is_one_percent_of_frames_not_half() -> None:
    # make_run has 2000 frames. The engine and the runner count the same lines, so 14 of them is 0.7%.
    assert why_dropped(day_run(0, 1.0, bad_lines=14, unreadable_frames=14), "tag") is None
    assert why_dropped(day_run(0, 1.0, bad_lines=21, unreadable_frames=21), "tag") == "frames unreadable"


def _pair_runs(days: int, thin_days: int) -> list[dict]:  # type: ignore[type-arg]
    """BTCUSD trades every day; THIN trades on the first `thin_days` days only, always at a profit."""
    runs = []
    for d in range(days):
        traded = {"BTCUSD": 1000.0, "THIN": 1000.0 if d < thin_days else 0.0}
        net = {"BTCUSD": -0.2 + 0.1 * (d % 3), "THIN": 0.6 if d < thin_days else 0.0}
        runs.append(make_run(START_US + d * DAY_US, net, traded))
    return runs


def test_a_pair_that_traded_on_one_day_is_too_thin_to_test_and_never_a_yes() -> None:
    table = {r["pair"]: r for r in summarize(_pair_runs(15, thin_days=1))["pairs"]}
    assert table["THIN"]["result"] == "too thin" and table["THIN"]["active_days"] == 1
    assert "estimate" not in table["THIN"]
    assert table["BTCUSD"]["result"] != "yes"


def test_a_pair_with_enough_active_days_is_tested_like_any_other() -> None:
    table = {r["pair"]: r for r in summarize(_pair_runs(15, thin_days=rule.MIN_PAIR_DAYS))["pairs"]}
    assert "estimate" in table["THIN"]


def test_thin_pairs_do_not_enter_the_correction() -> None:
    few = {r["pair"]: r for r in summarize(_pair_runs(15, thin_days=1))["pairs"]}
    more = {r["pair"]: r for r in summarize(_pair_runs(15, thin_days=12))["pairs"]}
    assert few["BTCUSD"]["family_interval"]["hi"] < more["BTCUSD"]["family_interval"]["hi"]


def test_an_interval_with_no_width_is_never_a_yes_or_a_no() -> None:
    runs = [make_run(START_US + d * DAY_US, {"BTCUSD": 1.0}, {"BTCUSD": 1000.0}) for d in range(15)]
    summary = summarize(runs)
    assert summary["pooled"]["se"] == 0
    assert summary["verdict"] == "cant_tell"
    assert summary["pairs"][0]["result"] == "cant_tell"


def _january_runs(strict_bp: float, touch_bp: float) -> list[dict]:  # type: ignore[type-arg]
    names = ("plain-strict-free", "plain-strict-jan", "plain-touch-jan")
    rng = np.random.default_rng(5)
    runs = []
    for d in range(15):
        run = make_run(START_US + d * DAY_US, {"BTCUSD": 0.0}, {"BTCUSD": 10_000.0}, names)
        for entry in run["runs"]:
            bp = {"plain-strict-jan": strict_bp, "plain-touch-jan": touch_bp}.get(entry["name"], 0.0)
            entry["pairs"][0]["net_quote"] = str((bp + 0.3 * rng.standard_normal()) / 1e4 * 10_000)
        runs.append(run)
    return runs


def test_a_january_loss_that_vanishes_under_the_touch_rule_is_not_a_no() -> None:
    assert summarize(_january_runs(-3.0, -3.0))["january_verdict"] == "no"
    assert summarize(_january_runs(-3.0, 0.0))["january_verdict"] == "cant_tell"


def _comparison_runs(leader_and_brain_bp: float) -> list[dict]:  # type: ignore[type-arg]
    """Leader and brain earn `leader_and_brain_bp` more than the others, give or take a fixed wobble."""
    names = (
        "plain-strict-free",
        "leader-strict-free",
        "brain-strict-free",
        "calm-strict-free",
        "coin-strict-free",
    )
    runs = []
    for d in range(15):
        wobble = [0.5, -0.5][d % 2] if d < 14 else 0.0
        run = make_run(START_US + d * DAY_US, {"BTCUSD": 0.0}, {"BTCUSD": 10_000.0}, names)
        for entry in run["runs"]:
            better = entry["name"] in ("leader-strict-free", "brain-strict-free")
            entry["pairs"][0]["net_quote"] = str((leader_and_brain_bp + wobble) if better else 0.0)
        runs.append(run)
    return runs


def test_a_comparison_that_clears_zero_on_its_own_but_not_after_looking_at_four_is_not_better() -> None:
    # Each of the four differences has p = 0.03: under 0.05 alone, over 0.05 / 4 after the correction.
    comparisons = summarize(_comparison_runs(0.42))["comparisons"]
    assert all(c["estimate"]["lo"] > 0 for c in comparisons if c["a"] == "brain-strict-free")
    assert {c["result"] for c in comparisons} == {"not distinguishable"}


def test_a_big_difference_survives_the_correction() -> None:
    results = {(c["a"], c["b"]): c["result"] for c in summarize(_comparison_runs(3.0))["comparisons"]}
    assert results[("brain-strict-free", "plain-strict-free")] == "a better"
    assert results[("brain-strict-free", "calm-strict-free")] == "a better"


def test_the_summary_file_says_interim_until_the_final_verdict_is_written(tmp_path: Path) -> None:
    root = tmp_path / "results"
    source = tmp_path / "run.json"
    source.write_text(json.dumps(day_run(0, 1.0)))
    add_run(root, source)
    refresh(root)
    assert "Interim, not the verdict" in (root / "SUMMARY.md").read_text()
    write_final(root)
    assert "Interim" not in (root / "SUMMARY.md").read_text()
    assert "Interim" not in (root / "FINAL.md").read_text()


def test_the_final_file_lists_a_hash_of_every_counted_run_file_and_the_code_behind_it(tmp_path: Path) -> None:
    root = tmp_path / "results"
    for day in range(2):
        source = tmp_path / f"run{day}.json"
        source.write_text(json.dumps(day_run(day, 1.0)))
        add_run(root, source)
    other = tmp_path / "other.json"
    other.write_text(json.dumps(day_run(5, 1.0, code_hash="someone else")))
    add_run(root, other)
    write_final(root, "tag")
    text = (root / "FINAL.md").read_text()
    counted = sorted((root / "sessions").glob("*/*/*/*.json"))[:2]
    for path in counted:
        assert hashlib.sha256(path.read_bytes()).hexdigest() in text
    assert (
        hashlib.sha256(sorted((root / "sessions").glob("*/*/*/*.json"))[2].read_bytes()).hexdigest()
        not in text
    )
    assert "tag  2" in text and "someone else  1" in text


def test_a_note_for_a_failed_session_is_counted_in_the_summary(tmp_path: Path) -> None:
    root = tmp_path / "results"
    (root / "failures/2027/01/02").mkdir(parents=True)
    note = {"at_utc": "2027-01-02T03:12:00Z", "note": "the live step failed"}
    (root / "failures/2027/01/02/031200.json").write_text(json.dumps(note))
    summary = refresh(root)
    assert summary["failures"] == [note]
    assert "failed sessions with a note: 1" in (root / "SUMMARY.md").read_text()


def test_a_tag_on_the_latest_day_still_leaves_room_for_the_minimum_of_days() -> None:
    starts = rule.sessions_from(rule.LATEST_TAG_DAY)
    days = {day_of_start(us) for us in starts}
    assert len(days) >= rule.MIN_DAYS + 3
    assert len({day_of_start(us) for us in rule.sessions_from("2027-01-07")}) < rule.MIN_DAYS + 3


def test_from_the_third_session_of_the_twenty_sixth_there_are_twenty_one_days_and_eighty_sessions() -> None:
    starts = rule.sessions_from("2026-12-26")[2:]
    assert dt.datetime.fromtimestamp(starts[0] / 1e6, dt.UTC).hour == 15
    assert len(starts) == 80 and len({day_of_start(us) for us in starts}) == 21


def day_of_start(us: int) -> str:
    return dt.datetime.fromtimestamp(us / 1e6, dt.UTC).strftime("%Y-%m-%d")
