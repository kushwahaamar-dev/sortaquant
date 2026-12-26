"""The `results` branch: where run files are placed and the files derived from them are rewritten.

    sessions/YYYY/MM/DD/HHMM.json   one run file per scheduled session, never edited
    index.json                      one entry per run file (schema/index-1.schema.json)
    summary.json, SUMMARY.md        the answer so far, rebuilt from the run files every time
    record.json                     what the page draws: per-pair totals and a sample of fills (pagerecord.py)
    FINAL.md                        the verdict, written once when the study window has closed

Everything except `sessions/` and FINAL.md is derived, so two runs that race can each rebuild it from the
files on disk.
"""

import json
import shutil
from pathlib import Path

from sortaquant import pagerecord
from sortaquant.runfile import FORMAT, JsonDict, index_entry, session_path
from sortaquant.study import Days, load_runs, render, summarize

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


def refresh(root: Path, code_hash: str | None = None) -> JsonDict:
    """Rewrites index.json, summary.json and SUMMARY.md from the run files under `root`."""
    runs = load_runs(root)
    index = {"format": INDEX_FORMAT, "version": 1, "sessions": [index_entry(run) for run in runs]}
    (root / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    summary = summarize(runs, code_hash)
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
    target.write_text(summary["verdict_text"] + "\n\n```\n" + render(summary) + "\n```\n")
    refresh(root, code_hash)
    return True
