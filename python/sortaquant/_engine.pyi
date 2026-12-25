def replay_files(config_json: str, code_hash: str, us: list[str], com: list[str]) -> str:
    """Replay gzip files of recorded lines and return the session file as JSON."""

def replay_lines(config_json: str, code_hash: str, us: list[str], com: list[str]) -> str:
    """Replay recorded lines already in memory and return the session file as JSON."""

def generate_test_tape(symbols: list[str], steps: int, seed: int) -> tuple[list[str], list[str]]:
    """A made-up tape in the recorder's format: (Binance.US lines, Binance.com lines)."""

def reason_sentences() -> list[tuple[str, str]]:
    """Every reason code with its plain sentence."""

def config_problem(config_json: str) -> str | None:
    """None if the configuration can run, otherwise why it cannot."""

def instrument_list() -> list[tuple[str, str | None, str]]:
    """Symbol, leading Binance.com symbol and fee class of every pair."""

class Fleet:
    """Engines fed the same live lines, one per configuration."""

    def __init__(self, configs: list[str], code_hash: str) -> None: ...
    def feed_line(self, venue: str, line: str) -> bool:
        """Feed one recorder-format line from "us" or "com". False when the line could not be read."""

    def finish(self) -> list[str]:
        """End every session and return the session files as JSON."""
