"""Paper market maker on Binance.US books. The engine is Rust; this package is the way in from Python."""

from sortaquant._engine import generate_test_tape, reason_sentences, replay_files, replay_lines

__all__ = ["generate_test_tape", "reason_sentences", "replay_files", "replay_lines"]
