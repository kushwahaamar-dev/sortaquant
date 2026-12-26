import re
from pathlib import Path
from typing import Any

import yaml
from sortaquant import rule

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = yaml.safe_load((ROOT / ".github/workflows/forward.yml").read_text())
STEPS: list[dict[str, Any]] = WORKFLOW["jobs"]["session"]["steps"]


def test_it_runs_on_a_schedule_only_at_the_hours_in_the_rule() -> None:
    triggers = WORKFLOW[True]  # YAML reads the key `on` as the boolean True
    assert list(triggers) == ["schedule"]
    (entry,) = triggers["schedule"]
    minute, hours, *rest = entry["cron"].split()
    assert rest == ["*", "*", "*"] and 0 < int(minute) < 60
    assert tuple(int(h) for h in hours.split(",")) == rule.SESSION_HOURS_UTC


def test_it_asks_for_the_least_it_can_work_with() -> None:
    assert WORKFLOW["permissions"] == {"contents": "write"}
    assert WORKFLOW["concurrency"]["cancel-in-progress"] is False


def test_every_action_is_pinned_to_a_commit() -> None:
    used = [step["uses"] for step in STEPS if "uses" in step]
    assert used
    assert all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", ref) for ref in used), used


def test_the_only_secret_is_the_token_github_provides() -> None:
    text = (ROOT / ".github/workflows/forward.yml").read_text()
    assert set(re.findall(r"secrets\.(\w+)", text)) == {"GITHUB_TOKEN"}


def test_it_runs_the_code_of_the_tag_and_the_script_that_is_in_it() -> None:
    checkout = next(step for step in STEPS if str(step.get("uses", "")).startswith("actions/checkout"))
    assert checkout["with"]["ref"] == f"refs/tags/{rule.STUDY_TAG}"
    assert checkout["with"]["persist-credentials"] is False
    assert any("scripts/forward.sh" in step.get("run", "") for step in STEPS)


def test_the_session_is_as_long_as_the_rule_says() -> None:
    assert "SESSION_MINUTES" not in (ROOT / ".github/workflows/forward.yml").read_text()
    assert re.search(
        rf"minutes=\$\{{SESSION_MINUTES:-{rule.SESSION_MINUTES}\}}", (ROOT / "scripts/forward.sh").read_text()
    )


def test_every_step_after_the_date_check_waits_for_the_window_to_be_open() -> None:
    guard, *rest = STEPS
    assert guard["id"] == "window"
    assert all(step.get("if") == "steps.window.outputs.active == 'true'" for step in rest)
    limit = int(re.search(r"\+ 2 \* 86400|-lt \$\(\((\d+) \+ 2 \* 86400\)\)", guard["run"]).group(1))  # type: ignore[union-attr]
    assert limit * 1_000_000 == rule.FEE_CHANGE_US


def test_the_pull_request_workflow_can_only_read_and_pins_its_actions() -> None:
    ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    assert ci["permissions"] == {"contents": "read"}
    used = [step["uses"] for step in ci["jobs"]["check"]["steps"] if "uses" in step]
    assert all(re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", ref) for ref in used), used
