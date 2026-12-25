import hashlib
import json
from pathlib import Path

import jsonschema
from sortaquant import generate_test_tape, reason_sentences, replay_lines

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
