"""Paper market maker on Binance.US books. The engine is Rust; this package is the way in from Python."""

from sortaquant._engine import (
    brain_fit_files,
    brain_synthetic_checks,
    brain_trace_files,
    generate_test_tape,
    reason_sentences,
    replay_files,
    replay_lines,
)

__all__ = [
    "brain_fit_files",
    "brain_synthetic_checks",
    "brain_trace_files",
    "generate_test_tape",
    "reason_sentences",
    "replay_files",
    "replay_lines",
]
