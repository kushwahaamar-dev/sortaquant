"""The `results` branch: where run files are placed and the files derived from them are rewritten.

    sessions/YYYY/MM/DD/HHMM.json   one run file per scheduled session, never edited
    failures/YYYY/MM/DD/*.json      a note for a session that failed (no market data), never edited
    index.json                      one entry per run file (schema/index-1.schema.json)
    summary.json, SUMMARY.md        the answer so far, rebuilt from the run files every time
    record.json                     what the page draws: per-pair totals and a sample of fills (pagerecord.py)
    FINAL.md                        the verdict, written once when the study window has closed

Everything except `sessions/` and FINAL.md is derived, so two runs that race can each rebuild it from the
files on disk.
"""

import hashlib
import json
import shutil
from pathlib import Path

from sortaquant import pagerecord
from sortaquant.runfile import FORMAT, JsonDict, index_entry, session_path
from sortaquant.study import Days, load_runs, render, summarize, why_dropped

INDEX_FORMAT = "sortaquant-index"


def add_run(root: Path, run_file: Path) -> Path:
    """Copies a run file to its dated place under `root`. Refuses to overwrite one that is already there."""
    run = json.loads(run_file.read_text())
    if run.get("format") != FORMAT:
        raise ValueError(f"{run_file} is not a {FORMAT} file")
    target = root / session_path(run["start_us"])
    if target.exists():
        raise FileExistsError(f"{target} exists already; run files are never replaced")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(run_file, target)
    return target


def load_failures(root: Path) -> list[JsonDict]:
    """The notes the workflow left for sessions that failed, oldest first."""
    notes = [json.loads(path.read_text()) for path in sorted((root / "failures").glob("*/*/*/*.json"))]
    return sorted(notes, key=lambda note: note["at_utc"])


def refresh(root: Path, code_hash: str | None = None) -> JsonDict:
    """Rewrites index.json, summary.json and SUMMARY.md from the run files under `root`."""
    runs = load_runs(root)
    index = {"format": INDEX_FORMAT, "version": 1, "sessions": [index_entry(run) for run in runs]}
    (root / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    summary = summarize(runs, code_hash)
    summary["failures"] = load_failures(root)
    (root / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    (root / "record.json").write_text(
        json.dumps(pagerecord.from_runs(Days(runs, code_hash)), separators=(",", ":")) + "\n"
    )
    interim = not (root / "FINAL.md").exists()
    (root / "SUMMARY.md").write_text("```\n" + render(summary, interim) + "\n```\n")
    return summary


def write_final(root: Path, code_hash: str | None = None) -> bool:
    """Writes FINAL.md once. Returns False if it was already there."""
    target = root / "FINAL.md"
    if target.exists():
        return False
    summary = refresh(root, code_hash)
    target.write_text(
        summary["verdict_text"] + "\n\n```\n" + render(summary) + "\n```\n\n" + _evidence(root, summary)
    )
    refresh(root, code_hash)
    return True


def _evidence(root: Path, summary: JsonDict) -> str:
    """What lets a reader check that the files behind the verdict are the ones counted: the sha256 of each,
    and how many sessions each version of the code made."""
    kept = [
        path
        for path in sorted((root / "sessions").glob("*/*/*/*.json"))
        if why_dropped(json.loads(path.read_text()), summary["code_hash"]) is None
    ]
    lines = ["Counted run files, with their sha256:", ""]
    lines += [
        f"    {hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(root)}" for path in kept
    ]
    lines += ["", "Sessions per code hash (every run file, counted or not):", ""]
    lines += [f"    {code}  {n}" for code, n in sorted(summary["code_hashes"].items())]
    if summary["failures"]:
        lines += ["", f"Failed sessions with a note in failures/: {len(summary['failures'])}"]
    return "\n".join(lines) + "\n"
