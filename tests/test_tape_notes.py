import gzip
import importlib.util
import json
from pathlib import Path

from sortaquant import generate_test_tape

ROOT = Path(__file__).resolve().parent.parent


def test_the_notes_script_runs_on_a_generated_tape(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("tape_notes", ROOT / "scripts" / "tape_notes.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    us, com = generate_test_tape(
        ["BTCUSDT", "ETHUSDT", "USDTUSD", "SOLUSD", "XRPUSD", "BTCUSD", "ETHUSD", "ADAUSD"], 6000, 3
    )
    for venue, lines in (("binance_us", us), ("binance_com", com)):
        folder = tmp_path / venue / "20261225"
        folder.mkdir(parents=True)
        with gzip.open(folder / "10-1.jsonl.gz", "wt") as handle:
            handle.write("\n".join(lines) + "\n")
    note = module.build(module.load(tmp_path))
    assert note.startswith("# What the tape says")
    assert "How far ahead the leader runs" in note
    json.dumps(note)
