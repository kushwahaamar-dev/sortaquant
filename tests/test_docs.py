import importlib.util
import json
from pathlib import Path
from typing import Any

import jsonschema
from fakes import START_US, make_run
from referencing import Registry, Resource
from sortaquant import Fleet, generate_test_tape, pagerecord, rule
from sortaquant.runfile import HEADLINE, build_run, matrix, split_buildable

ROOT = Path(__file__).resolve().parent.parent


def _load_renderer() -> Any:
    spec = importlib.util.spec_from_file_location("render_docs", ROOT / "scripts" / "render_docs.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_readme_and_study_are_what_the_templates_and_the_numbers_give() -> None:
    renderer = _load_renderer()
    values = renderer.values()
    for source, target in renderer.TARGETS.items():
        assert (ROOT / target).read_text() == renderer.render((ROOT / source).read_text(), values), (
            f"{target} is out of date: run scripts/render_docs.py"
        )


def test_the_delay_the_text_quotes_is_the_one_the_tape_notes_measured() -> None:
    notes = json.loads((ROOT / "docs" / "tape-notes.json").read_text())
    quoted = 5 * round(notes["delay_median_ms_us"] / 5)
    assert f"about {quoted} milliseconds on the tape" in rule.SCOPE
    sessions = json.loads((ROOT / "docs" / "rehearsal.json").read_text())["sessions"]
    runners = [5 * round(s["trade_delay_ms"]["median"] / 5) for s in sessions]
    assert f"about {runners[0]} and {runners[1]} on two GitHub runners" in rule.SCOPE
    page = (ROOT / "site/index.html").read_text()
    assert f"already {min(runners)} to {quoted} milliseconds old" in page


def test_the_exploratory_record_the_page_ships_has_the_shape_of_the_results_branch_record() -> None:
    shipped = json.loads((ROOT / "site/example/exploratory.json").read_text())
    assert shipped["format"] == pagerecord.FORMAT and shipped["kind"] == "exploratory"
    assert {"sessions", "units", "all", "pairs", "fills"} <= set(shipped)
    assert all({"symbol", "fills", "bursts", "estimate", "result"} <= set(p) for p in shipped["pairs"])
    sampled = [f for rows in shipped["fills"].values() for f in rows]
    assert all("t_us" in f and len(f["markout_own_bp"]) == 5 for f in sampled)


def test_the_captured_output_shows_the_four_commands_and_a_passing_check() -> None:
    folder = ROOT / "docs" / "examples"
    first_lines = {p.stem: p.read_text().splitlines()[0] for p in folder.glob("*.txt")}
    assert set(first_lines) == {"record", "replay", "live", "study"}
    assert all(line.startswith("$ sortaquant ") for line in first_lines.values())
    assert "gave the same session files" in (folder / "live.txt").read_text()


def test_every_placeholder_in_the_templates_has_a_value() -> None:
    renderer = _load_renderer()
    values = renderer.values()
    for source in renderer.TARGETS:
        text = renderer.render((ROOT / source).read_text(), values)
        assert "{{" not in text


def _validator() -> jsonschema.Draft202012Validator:
    schemas = {
        name: json.loads((ROOT / "schema" / name).read_text())
        for name in ("run-1.schema.json", "session-1.schema.json")
    }
    registry = Registry().with_resources(
        [(name, Resource.from_contents(body)) for name, body in schemas.items()]
    )
    return jsonschema.Draft202012Validator(schemas["run-1.schema.json"], registry=registry)


def test_a_run_file_made_from_a_real_engine_satisfies_the_schema() -> None:
    us, _ = generate_test_tape(["BTCUSD", "ETHUSDT"], 800, 3)
    runnable, skipped = split_buildable(matrix())
    fleet = Fleet(list(runnable.values()), "h")
    for line in us:
        fleet.feed_line("us", line)
    sessions = dict(zip(runnable, fleet.finish(), strict=True))
    run = build_run(
        sessions,
        skipped,
        {"configs": 2, "frames": {"us": 1, "com": 0}, "identical": True, "differs": []},
        "h",
    )
    _validator().validate(run)
    assert any("fills" in r for r in run["runs"] if r["name"] == HEADLINE)


def test_the_schema_rejects_a_run_missing_its_check() -> None:
    run = make_run(START_US, {"BTCUSD": 1.0}, {"BTCUSD": 1.0})
    del run["check"]
    errors = list(_validator().iter_errors(run))
    assert errors and "check" in errors[0].message
