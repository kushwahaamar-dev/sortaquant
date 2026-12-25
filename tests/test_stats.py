import json
import math
from pathlib import Path

import numpy as np
import pytest
from sortaquant import rule
from sortaquant.simulate import World, coverage
from sortaquant.stats import (
    ALLOWANCE,
    holm,
    paired_estimate,
    ratio_estimate,
    t_cdf,
    t_quantile,
)

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize(
    ("p", "df", "expected"),
    [
        (0.975, 1, 12.7062),
        (0.975, 4, 2.7764),
        (0.975, 10, 2.2281),
        (0.975, 20, 2.0860),
        (0.995, 9, 3.2498),
        (0.9, 2, 1.8856),
    ],
)
def test_t_quantile_matches_published_tables(p: float, df: int, expected: float) -> None:
    assert t_quantile(p, df) == pytest.approx(expected, abs=5e-4)


def test_t_cdf_is_symmetric_and_reaches_the_normal() -> None:
    assert t_cdf(1.3, 7) + t_cdf(-1.3, 7) == pytest.approx(1.0)
    assert t_cdf(1.96, 100_000) == pytest.approx(0.975, abs=1e-4)


def test_ratio_is_the_sum_over_the_sum_and_the_interval_matches_a_hand_calculation() -> None:
    net = np.array([1.0, 2.0, 3.0, 6.0])
    traded = np.array([1000.0, 2000.0, 1000.0, 4000.0])
    result = ratio_estimate(net, traded, method="t")
    ratio = 12.0 / 8000.0
    assert result.bp == pytest.approx(ratio * 1e4)
    pulls = (net - ratio * traded) / traded.mean()
    se = pulls.std(ddof=1) / math.sqrt(4)
    half = t_quantile(0.975, 3) * se
    assert (result.lo, result.hi) == pytest.approx(((ratio - half) * 1e4, (ratio + half) * 1e4))


def test_widening_for_dependence_scales_the_half_width() -> None:
    rng = np.random.default_rng(1)
    net, traded = rng.normal(0, 1, 12), rng.uniform(1, 2, 12) * 100
    plain = ratio_estimate(net, traded, method="t")
    widened = ratio_estimate(net, traded, method="t_allow")
    assert (widened.hi - widened.lo) == pytest.approx((plain.hi - plain.lo) * ALLOWANCE)
    assert widened.bp == plain.bp


def test_paired_difference_of_identical_series_is_exactly_zero_with_no_width() -> None:
    net, traded = np.array([1.0, -2.0, 3.0, 1.0]), np.array([10.0, 20.0, 30.0, 25.0])
    result = paired_estimate(net, traded, net, traded)
    assert (result.bp, result.lo, result.hi) == (0.0, 0.0, 0.0)


def test_paired_difference_is_the_difference_of_the_two_ratios() -> None:
    traded = np.array([100.0, 200.0, 150.0])
    a, b = np.array([3.0, 5.0, 4.0]), np.array([1.0, 1.0, 2.0])
    result = paired_estimate(a, traded, b, traded)
    assert result.bp == pytest.approx((12.0 / 450.0 - 4.0 / 450.0) * 1e4)


def test_inputs_that_cannot_give_an_answer_are_refused() -> None:
    with pytest.raises(ValueError, match="at least two"):
        ratio_estimate(np.array([1.0]), np.array([1.0]))
    with pytest.raises(ValueError, match="no money"):
        ratio_estimate(np.array([1.0, 2.0]), np.array([0.0, 0.0]))


def test_holm_rejects_in_order_and_stops_at_the_first_failure() -> None:
    assert holm([0.001, 0.04, 0.03, 0.2], 0.05) == [True, False, False, False]
    assert holm([0.01, 0.011, 0.012], 0.05) == [True, True, True]
    assert holm([0.2, 0.3], 0.05) == [False, False]


def test_every_made_up_world_is_reproducible() -> None:
    assert coverage(World(), 5, 50, "t", seed=2) == coverage(World(), 5, 50, "t", seed=2)


@pytest.mark.parametrize("days", [5, 10, 21])
def test_the_rule_interval_holds_its_promise_at_each_number_of_days(days: int) -> None:
    """With the day-to-day carry-over the rule allows for (0.3, here 0.4 to be unkind), tails as heavy as t
    with 3 degrees of
    freedom, 95% intervals must cover between 92% and 98% of the time. 1,500 runs give a standard error
    under 0.6 points."""
    result = coverage(World(phi=0.4, heavy_tails=True), days, 1500, rule.METHOD, seed=11)
    assert 0.92 <= result.covered <= 0.98, result


def test_the_plain_interval_would_fail_the_same_test() -> None:
    result = coverage(World(phi=0.4, heavy_tails=True), 10, 1500, "t", seed=11)
    assert result.covered < 0.92, result


def test_the_published_coverage_table_agrees_with_the_rule() -> None:
    table = json.loads((ROOT / "docs" / "coverage.json").read_text())
    cells = [c for c in table["cells"] if c["method"] == rule.METHOD and c["phi"] <= 0.4]
    assert len(cells) == 2 * 2 * 3
    assert all(c["reps"] >= 4000 and 0.93 <= c["covered"] <= 0.99 for c in cells)
