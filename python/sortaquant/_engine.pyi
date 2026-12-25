def replay_files(config_json: str, code_hash: str, us: list[str], com: list[str]) -> str:
    """Replay gzip files of recorded lines and return the session file as JSON."""

def replay_lines(config_json: str, code_hash: str, us: list[str], com: list[str]) -> str:
    """Replay recorded lines already in memory and return the session file as JSON."""

def generate_test_tape(symbols: list[str], steps: int, seed: int) -> tuple[list[str], list[str]]:
    """A made-up tape in the recorder's format: (Binance.US lines, Binance.com lines)."""

def reason_sentences() -> list[tuple[str, str]]:
    """Every reason code with its plain sentence."""

def brain_fit_files(us: list[str], from_us: int, to_us: int, commit: str) -> str:
    """Fit the brain on Binance.US files, using lines received in [from_us, to_us); returns JSON."""

def brain_trace_files(
    params_json: str, us: list[str], from_us: int, to_us: int
) -> tuple[list[str], list[list[float]]]:
    """What the brain's signals did each warm second: the pair of every row, and the rows."""

def brain_synthetic_checks(seed: int) -> tuple[float, list[tuple[float, float]]]:
    """Change-point alarm starts per calm hour, and the share of 8, 6 and 4 sigma steps caught within 3 s."""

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
