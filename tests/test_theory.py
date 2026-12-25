import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

import theory_check as theory


def check(push: int, minutes: int = 20) -> dict[str, Any]:
    session, mids = theory.run(
        minutes, seed=11, push_ticks=push, rule="strict", fees="making_is_free", latency_us=0
    )
    return theory.summarize(session, mids, push)


def test_the_ledger_matches_spread_capture_fees_and_inventory() -> None:
    for push in (0, 3):
        result = check(push)
        rebuilt = result["spread_capture_less_fees"] + result["inventory_result"]
        assert abs(result["measured_net_at_mid"] - rebuilt) < 1e-6


def test_a_maker_with_no_information_is_worth_half_a_spread_per_fill() -> None:
    for row in check(0)["markouts"][:3]:
        assert abs(row["difference_bp"]) < 4 * row["standard_error_bp"] + 0.005, row


def test_information_moves_the_markout_by_the_size_of_the_push() -> None:
    for push in (1, 3):
        for row in check(push)["markouts"][:3]:
            assert abs(row["difference_bp"]) < 4 * row["standard_error_bp"] + 0.005, row
    assert check(3)["markouts"][0]["measured_bp"] < 0
