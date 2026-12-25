import gzip
import hashlib
import json
from pathlib import Path

import jsonschema
from sortaquant import generate_test_tape, reason_sentences, replay_files, replay_lines

ROOT = Path(__file__).resolve().parent.parent
SYMBOLS = ["BTCUSD", "ETHUSDT", "USDCUSD"]


def run(config: str = "{}", seed: int = 7) -> str:
    us, com = generate_test_tape(SYMBOLS, 3000, seed)
    return replay_lines(config, "test-hash", us, com)


def test_session_satisfies_the_schema() -> None:
    schema = json.loads((ROOT / "schema" / "session-1.schema.json").read_text())
    jsonschema.validate(json.loads(run()), schema)


def test_python_gives_the_same_bytes_as_rust() -> None:
    golden = (ROOT / "engine" / "tests" / "golden" / "session-seed7.sha256").read_text().strip()
    assert hashlib.sha256(run().encode()).hexdigest() == golden


def test_bad_configuration_is_a_value_error() -> None:
    try:
        run('{"latency_us": -5}')
    except ValueError as error:
        assert "latency_us" in str(error)
    else:
        raise AssertionError("expected a ValueError")


def test_every_reason_has_a_sentence() -> None:
    reasons = dict(reason_sentences())
    assert len(reasons) == 12
    assert all(text.endswith(".") for text in reasons.values())


def write_pieces(folder: Path, name: str, lines: list[str], pieces: int) -> list[str]:
    size = -(-len(lines) // pieces)
    paths = []
    for i in range(pieces):
        path = folder / f"{name}-{i}.jsonl.gz"
        path.write_bytes(gzip.compress(("\n".join(lines[i * size : (i + 1) * size]) + "\n").encode()))
        paths.append(str(path))
    return paths


def test_files_cut_into_pieces_give_the_bytes_of_the_lines(tmp_path: Path) -> None:
    us, com = generate_test_tape(SYMBOLS, 1500, 3)
    config = '{"queue_rule": "pro_rata", "strategy": "calm", "calm_max_range_bp": 50.0}'
    whole = replay_lines(config, "h", us, com)
    for pieces in (1, 4):
        got = replay_files(
            config,
            "h",
            write_pieces(tmp_path, f"us{pieces}", us, pieces),
            write_pieces(tmp_path, f"com{pieces}", com, pieces),
        )
        assert got == whole


def test_a_file_still_being_written_is_read_to_its_last_complete_line(tmp_path: Path) -> None:
    us, com = generate_test_tape(SYMBOLS, 600, 3)
    (us_path,) = write_pieces(tmp_path, "us", us, 1)
    (com_path,) = write_pieces(tmp_path, "com", com, 1)
    data = Path(us_path).read_bytes()
    Path(us_path).write_bytes(data[: len(data) * 3 // 4])
    cut = json.loads(replay_files("{}", "h", [us_path], [com_path]))
    full = json.loads(replay_lines("{}", "h", us, com))
    assert cut["bad_lines"] == 0
    assert 0 < cut["end_us"] <= full["end_us"]
    assert cut["feed"][0]["messages"] < full["feed"][0]["messages"]


def test_a_missing_file_is_a_value_error() -> None:
    try:
        replay_files("{}", "h", ["/no/such/file.gz"], [])
    except ValueError as error:
        assert "file.gz" in str(error)
    else:
        raise AssertionError("expected a ValueError")
