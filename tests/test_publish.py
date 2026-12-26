import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from fakes import DAY_US, START_US, make_run
from sortaquant import rule

ROOT = Path(__file__).resolve().parent.parent
REAL = Path(sys.executable).parent / "sortaquant"


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def remote(tmp_path: Path) -> Path:
    path = tmp_path / "remote.git"
    git("init", "--bare", "--quiet", str(path))
    return path


def env_for(remote: Path, **extra: str) -> dict[str, str]:
    return {
        **os.environ,
        "REMOTE": remote.as_uri(),
        "CODE_HASH": "tag",
        "SORTAQUANT": str(REAL),
        "PUBLISH_PAUSE": "0",
        **extra,
    }


def run_file(tmp_path: Path, name: str, day: int, hour: int = 3) -> Path:
    traded = {"BTCUSD": 10_000.0}
    run = make_run(START_US + day * DAY_US + hour * 3_600_000_000, {"BTCUSD": 1.0}, traded)
    path = tmp_path / name
    path.write_text(json.dumps(run))
    return path


def results_of(remote: Path, tmp_path: Path) -> Path:
    clone = tmp_path / "clone"
    git("clone", "--quiet", "--branch", "results", remote.as_uri(), str(clone))
    return clone


def publish(remote: Path, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(ROOT / "scripts/publish_result.sh"), *args],
        env=env_for(remote, **extra),
        capture_output=True,
        text=True,
    )


def test_the_first_run_creates_the_branch(remote: Path, tmp_path: Path) -> None:
    done = publish(remote, "add", str(run_file(tmp_path, "a.json", 0)))
    assert done.returncode == 0, done.stderr
    clone = results_of(remote, tmp_path)
    assert (clone / "sessions/2027/01/01/0300.json").exists()
    assert (
        json.loads((clone / "index.json").read_text())["sessions"][0]["path"]
        == "sessions/2027/01/01/0300.json"
    )
    assert (clone / "summary.json").exists()
    assert git("log", "--format=%an", cwd=clone).strip() == "sortaquant forward"


def test_two_runs_publishing_at_once_both_land(remote: Path, tmp_path: Path) -> None:
    files = [run_file(tmp_path, f"{i}.json", i) for i in range(4)]
    procs = [
        subprocess.Popen(
            [str(ROOT / "scripts/publish_result.sh"), "add", str(f)],
            env=env_for(remote, PUBLISH_ATTEMPTS="20"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for f in files
    ]
    assert [p.wait() for p in procs] == [0, 0, 0, 0]
    clone = results_of(remote, tmp_path)
    index = json.loads((clone / "index.json").read_text())
    assert len(index["sessions"]) == 4
    assert json.loads((clone / "summary.json").read_text())["sessions_counted"] == 4
    assert len(git("log", "--format=%H", cwd=clone).split()) == 4


def test_a_push_that_loses_the_race_is_repeated_from_a_fresh_copy(remote: Path, tmp_path: Path) -> None:
    marker = tmp_path / "rejected-once"
    hook = remote / "hooks" / "pre-receive"
    hook.write_text(
        f'#!/bin/sh\nif [ ! -e "{marker}" ]; then touch "{marker}"; echo "stale" >&2; exit 1; fi\n'
    )
    hook.chmod(0o755)
    done = publish(remote, "add", str(run_file(tmp_path, "a.json", 0)))
    assert done.returncode == 0 and "attempt 2" in done.stdout, done.stdout + done.stderr


def test_giving_up_is_loud(remote: Path, tmp_path: Path) -> None:
    hook = remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    done = publish(remote, "add", str(run_file(tmp_path, "a.json", 0)), PUBLISH_ATTEMPTS="2")
    assert done.returncode == 1 and "could not publish after 2 attempts" in done.stderr


def test_a_run_file_is_never_replaced(remote: Path, tmp_path: Path) -> None:
    first = run_file(tmp_path, "a.json", 0)
    assert publish(remote, "add", str(first)).returncode == 0
    again = publish(remote, "add", str(first))
    assert again.returncode != 0 and "never replaced" in again.stderr


def test_a_failed_session_leaves_a_note_with_no_market_data(remote: Path, tmp_path: Path) -> None:
    done = publish(remote, "failed", 'build success, session "failure"')
    assert done.returncode == 0, done.stderr
    clone = results_of(remote, tmp_path)
    (note,) = (clone / "failures").glob("*/*/*/*.json")
    body = json.loads(note.read_text())
    assert body["note"] == "build success, session failure"
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", body["at_utc"])


STUB = """#!/bin/sh
echo "$@" >> "$STUB_LOG"
if [ "$1" = live ]; then
  echo "live sees REMOTE=${REMOTE-unset} GITHUB_TOKEN=${GITHUB_TOKEN-unset}" >> "$STUB_LOG"
  while [ "$#" -gt 0 ]; do [ "$1" = --out ] && out=$2; shift; done
  cp "$STUB_RUN" "$out"
  exit "${STUB_STATUS:-0}"
fi
exec "$REAL_SORTAQUANT" "$@"
"""


def forward(
    remote: Path, tmp_path: Path, now: int, status: int = 0
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    stub = tmp_path / "stub.sh"
    stub.write_text(STUB)
    stub.chmod(0o755)
    log = tmp_path / "calls.log"
    log.write_text("")
    env = env_for(
        remote,
        SORTAQUANT=str(stub),
        REAL_SORTAQUANT=str(REAL),
        STUB_LOG=str(log),
        STUB_RUN=str(run_file(tmp_path, "stub-run.json", 0)),
        STUB_STATUS=str(status),
        FORWARD_NOW=str(now),
        GITHUB_TOKEN="secret",
    )
    done = subprocess.run([str(ROOT / "scripts/forward.sh")], env=env, capture_output=True, text=True)
    return done, log.read_text().splitlines()


def test_forward_runs_a_session_and_publishes_it(remote: Path, tmp_path: Path) -> None:
    done, calls = forward(remote, tmp_path, now=1_798_800_000)
    assert done.returncode == 0, done.stderr
    assert calls[0].startswith("live --minutes 50 --code-hash tag --out ")
    assert (results_of(remote, tmp_path) / "sessions/2027/01/01/0300.json").exists()


def test_the_live_session_does_not_get_the_push_credentials(remote: Path, tmp_path: Path) -> None:
    done, calls = forward(remote, tmp_path, now=1_798_800_000)
    assert done.returncode == 0, done.stderr
    assert calls[1] == "live sees REMOTE=unset GITHUB_TOKEN=unset"


def test_forward_publishes_a_failed_check_and_still_fails(remote: Path, tmp_path: Path) -> None:
    done, _ = forward(remote, tmp_path, now=1_798_800_000, status=1)
    assert done.returncode == 1
    assert (results_of(remote, tmp_path) / "sessions/2027/01/01/0300.json").exists()


def test_forward_after_the_window_publishes_the_verdict_once_and_runs_nothing(
    remote: Path, tmp_path: Path
) -> None:
    done, calls = forward(remote, tmp_path, now=rule.FEE_CHANGE_US // 1_000_000 + 3 * 3600)
    assert done.returncode == 0, done.stderr
    assert not any(call.startswith("live") for call in calls)
    assert (results_of(remote, tmp_path) / "FINAL.md").exists()
    again, _ = forward(remote, tmp_path, now=rule.FEE_CHANGE_US // 1_000_000 + 9 * 3600)
    assert again.returncode == 0 and "nothing to publish" in again.stdout


def test_a_session_that_could_not_finish_before_the_fees_change_is_not_started(
    remote: Path, tmp_path: Path
) -> None:
    done, calls = forward(remote, tmp_path, now=rule.FEE_CHANGE_US // 1_000_000 - 54 * 60)
    assert done.returncode == 0 and not any(call.startswith("live") for call in calls)


def test_the_script_and_the_rule_agree_on_when_the_window_closes() -> None:
    text = (ROOT / "scripts/forward.sh").read_text()
    assert int(re.search(r"window_end=(\d+)", text).group(1)) * 1_000_000 == rule.FEE_CHANGE_US  # type: ignore[union-attr]
