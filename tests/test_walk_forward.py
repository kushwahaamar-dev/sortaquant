"""Unit tests for Purged and Embargoed Walk-Forward Validator and Markout Analyzer."""

import pytest

from sortaquant.adapters.replay import MarketReplayAdapter
from sortaquant.validation.markout import MarkoutAnalyzer
from sortaquant.validation.walk_forward import WalkForwardValidator


def test_markout_analyzer():
    analyzer = MarkoutAnalyzer(target_half_spread_bps=0.60)
    # Empty fills test
    rep_empty = analyzer.generate_report([])
    assert rep_empty.total_fills == 0
    assert rep_empty.is_gate1_healthy is True


def test_markout_analyzer_adverse_selection_per_regime():
    from sortaquant.core.types import RegimeState, Side
    from sortaquant.sim.simulator import SimulatedFillRecord

    regime = next(iter(RegimeState))

    def fill(side, mid_1s):
        return SimulatedFillRecord(
            fill_id="f", order_id="o", side=side, price=100.0, size=1.0, fee=0.0,
            timestamp_ns=0, mid_at_fill=100.0, regime=regime, markout_1s_mid=mid_1s,
        )

    # Buy then mid drops 1bp, sell then mid rises 1bp: both are adverse by 1bp.
    rep = MarkoutAnalyzer(target_half_spread_bps=0.60).generate_report(
        [fill(Side.BUY, 99.99), fill(Side.SELL, 100.01)]
    )
    assert rep.buy_fills == 1 and rep.sell_fills == 1
    assert rep.as_1s_bps == pytest.approx(1.0)
    assert rep.per_regime_as[regime.name] == pytest.approx(1.0)
    assert rep.is_gate1_healthy is False


def test_walk_forward_cross_validation_splits():
    # Generate 350 ticks of regime dataset
    bbos, trades = MarketReplayAdapter.generate_synthetic_regime_dataset(n_ticks=350, seed=42)

    validator = WalkForwardValidator(
        n_splits=3,
        purge_window_ticks=20,
        embargo_window_ticks=20,
        maker_fee_bps=0.0,
    )

    report = validator.run_walk_forward(bbos, trades)

    assert report.n_splits > 0
    assert len(report.splits) == report.n_splits
    for s in report.splits:
        assert s.train_size > 0
        assert s.test_size > 0
        assert s.test_max_dd_pct >= 0.0
        assert s.embargo_gap == 40
        assert s.fitted is True
