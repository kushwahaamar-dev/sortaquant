def replay_files(config_json: str, code_hash: str, us: list[str], com: list[str]) -> str:
    """Replay gzip files of recorded lines and return the session file as JSON."""

def replay_lines(config_json: str, code_hash: str, us: list[str], com: list[str]) -> str:
    """Replay recorded lines already in memory and return the session file as JSON."""

def generate_test_tape(symbols: list[str], steps: int, seed: int) -> tuple[list[str], list[str]]:
    """A made-up tape in the recorder's format: (Binance.US lines, Binance.com lines)."""

def reason_sentences() -> list[tuple[str, str]]:
    """Every reason code with its plain sentence."""
