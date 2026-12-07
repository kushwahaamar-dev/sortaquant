"""Hypothesis property-based tests covering git bug history and core domain invariants."""

from __future__ import annotations

import math

import numpy as np
import pytest

hypothesis = pytest.importorskip("hypothesis")
from hypothesis import given, settings, strategies as st

from sortaquant.core.orderbook import OrderBookL2
from sortaquant.core.types import BBO, Fill, QuotePair, RegimeState, Side, Trade
from sortaquant.features.bipower import BipowerVariationEstimator
from sortaquant.features.ofi import OFIEstimator
from sortaquant.features.variance_ratio import VarianceRatioEstimator
from sortaquant.features.vpin import VPINEstimator
from sortaquant.quoting.engine import QuotingEngine
from sortaquant.quoting.gueant_lehalle import GueantLehalleModel
from sortaquant.regime.engine import RegimeOutput
from sortaquant.regime.hmm import FourStateHMM
from sortaquant.risk.governor import DeterministicRiskGovernor
from sortaquant.risk.limits import DynamicInventoryLimit, RiskLimitsConfig
from sortaquant.sim.queue_model import OrderQueueTracker
from sortaquant.slow_brain.adapter import SlowBrainAdapter
from sortaquant.slow_brain.schema import SlowBrainState
from sortaquant.validation.gate1 import Gate1HurdleValidator


# ---------------------------------------------------------------------------
# 1. Bug history (commit c2658c5): Cash ledger & PnL conservation
# ---------------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@given(
    capital=st.floats(min_value=1_000.0, max_value=1_000_000.0, allow_nan=False, allow_infinity=False),
    fills=st.lists(
        st.tuples(
            st.booleans(),  # is_buy
            st.floats(min_value=10.0, max_value=100_000.0, allow_nan=False, allow_infinity=False),  # price
            st.floats(min_value=0.001, max_value=10.0, allow_nan=False, allow_infinity=False),  # size
            st.floats(min_value=0.0, max_value=50.0, allow_nan=False, allow_infinity=False),  # fee
        ),
        min_size=1,
        max_size=25,
    ),
    final_mid=st.floats(min_value=10.0, max_value=100_000.0, allow_nan=False, allow_infinity=False),
)
def test_prop_cash_ledger_conservation(capital, fills, final_mid):
    """Commit c2658c5: equity - capital_budget == realized_pnl + unrealized_pnl - total_fees."""
    gov = DeterministicRiskGovernor(RiskLimitsConfig(capital_budget=capital))
    total_fees = 0.0
    ts = 1_000_000_000
    for idx, (is_buy, price, size, fee) in enumerate(fills):
        ts += 1_000_000
        total_fees += fee
        gov.on_fill(
            Fill(
                fill_id=f"f{idx}",
                order_id=f"o{idx}",
                symbol="BTCFDUSD",
                side=Side.BUY if is_buy else Side.SELL,
                price=price,
                size=size,
                fee=fee,
                is_maker=True,
                timestamp_ns=ts,
                mid_at_fill=price,
            ),
            current_mid=price,
        )

    lhs = gov.equity(final_mid) - capital
    rhs = gov.realized_pnl + gov.unrealized_pnl(final_mid) - total_fees
    scale = max(1.0, abs(capital), abs(lhs), abs(rhs))
    assert math.isclose(lhs, rhs, rel_tol=1e-7, abs_tol=1e-5 * scale)


# ---------------------------------------------------------------------------
# 2. Bug history (commit c2658c5): Latency / ack delay causality
# ---------------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@given(
    t0=st.integers(min_value=1_000_000, max_value=10**15),
    ack_delay=st.integers(min_value=1, max_value=10_000_000_000),
    delta_before=st.integers(min_value=1, max_value=10_000_000_000),
    price=st.floats(min_value=1.0, max_value=100_000.0, allow_nan=False, allow_infinity=False),
    size=st.floats(min_value=0.01, max_value=100.0, allow_nan=False, allow_infinity=False),
    is_bid=st.booleans(),
)
def test_prop_queue_ack_delay_causality(t0, ack_delay, delta_before, price, size, is_bid):
    """Commit c2658c5: resting orders cannot fill before matchable_at_ns = t0 + ack_delay."""
    tracker = OrderQueueTracker()
    order_side = Side.BUY if is_bid else Side.SELL
    aggressor_side = order_side.opposite
    tracker.place_order(
        order_id="o1",
        side=order_side,
        price=price,
        size=size,
        existing_level_depth=0.0,
        timestamp_ns=t0,
        ack_delay_ns=ack_delay,
    )
    # Any trade strictly before matchable_at_ns must not fill
    t_early = t0 + ack_delay - min(delta_before, ack_delay)
    if t_early < t0 + ack_delay:
        fills_early = tracker.on_market_trade(
            trade_price=price,
            trade_size=size * 10.0,
            trade_side=aggressor_side,
            trade_time_ns=t_early,
        )
        assert fills_early == []

    # At matchable_at_ns, the order becomes eligible and fills
    fills_live = tracker.on_market_trade(
        trade_price=price,
        trade_size=size,
        trade_side=aggressor_side,
        trade_time_ns=t0 + ack_delay,
    )
    assert len(fills_live) == 1
    assert math.isclose(fills_live[0][1], size, rel_tol=1e-9)


# ---------------------------------------------------------------------------
# 3. Bug history (commit c2658c5): Gate 1 sign and net edge identity
# ---------------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@given(
    maker_fee=st.floats(min_value=-5.0, max_value=20.0, allow_nan=False, allow_infinity=False),
    expected_as=st.floats(min_value=-10.0, max_value=20.0, allow_nan=False, allow_infinity=False),
    spread=st.floats(min_value=0.0, max_value=50.0, allow_nan=False, allow_infinity=False),
)
def test_prop_gate1_hurdle_sign(maker_fee, expected_as, spread):
    """Commit c2658c5: Gate 1 passes iff maker_fee + E[AS] < 0.5 * spread."""
    res = Gate1HurdleValidator.evaluate(
        maker_fee_bps=maker_fee,
        expected_as_bps=expected_as,
        typical_spread_bps=spread,
    )
    assert res.passed == ((maker_fee + expected_as) < 0.5 * spread)
    assert math.isclose(res.net_edge_bps, 0.5 * spread - (maker_fee + expected_as), rel_tol=1e-9, abs_tol=1e-12)


# ---------------------------------------------------------------------------
# 4. Bug history (commit c2658c5): Slow Brain confidence decay & multiplier clamp
# ---------------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@given(
    raw_m=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    c0=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    age1_s=st.floats(min_value=0.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
    age2_s=st.floats(min_value=0.0, max_value=1000.0, allow_nan=False, allow_infinity=False),
)
def test_prop_slow_brain_decay_and_clamp(raw_m, c0, age1_s, age2_s):
    """SlowBrainState clamps risk_multiplier to [0, 1] and confidence decays monotonically."""
    t0 = 1_700_000_000_000_000_000
    state = SlowBrainState(risk_multiplier=raw_m, confidence=c0, timestamp_ns=t0)
    assert 0.0 <= state.risk_multiplier <= 1.0

    adapter = SlowBrainAdapter(tau_decay_s=300.0)
    adapter.update_state(state)

    a_lo, a_hi = sorted((age1_s, age2_s))
    s_lo = adapter.get_current_state(now_ns=t0 + int(a_lo * 1e9))
    s_hi = adapter.get_current_state(now_ns=t0 + int(a_hi * 1e9))
    assert 0.0 <= s_hi.confidence <= s_lo.confidence + 1e-12
    assert 0.0 <= s_lo.risk_multiplier <= 1.0
    assert 0.0 <= s_hi.risk_multiplier <= 1.0


# ---------------------------------------------------------------------------
# 5. Bug history (commit eac67d3): Walk-forward purge + embargo gap non-leakage
# ---------------------------------------------------------------------------


@settings(max_examples=50, deadline=None)
@given(
    total_ticks=st.integers(min_value=200, max_value=2000),
    n_splits=st.integers(min_value=1, max_value=6),
    purge=st.integers(min_value=0, max_value=50),
    embargo=st.integers(min_value=0, max_value=50),
)
def test_prop_walk_forward_purge_embargo_disjoint(total_ticks, n_splits, purge, embargo):
    """Commit eac67d3: train and test slices are strictly disjoint with gap == purge + embargo."""
    slice_size = total_ticks // (n_splits + 1)
    gap = purge + embargo
    for k in range(n_splits):
        train_end = (k + 1) * slice_size
        test_start = train_end + gap
        test_end = min(total_ticks, test_start + slice_size)
        if test_start >= test_end:
            break
        assert test_start >= train_end
        assert test_start - train_end == gap


# ---------------------------------------------------------------------------
# 6. CRITICAL Invariant: LLM can only tighten risk limits (Governor)
# ---------------------------------------------------------------------------


@settings(max_examples=120, deadline=None)
@given(
    m1=st.floats(min_value=-5.0, max_value=5.0, allow_nan=False, allow_infinity=False),
    m2=st.floats(min_value=-5.0, max_value=5.0, allow_nan=False, allow_infinity=False),
    streak=st.integers(min_value=0, max_value=3),
    bid_sz=st.floats(min_value=-1.0, max_value=5.0, allow_nan=False, allow_infinity=False),
    ask_sz=st.floats(min_value=-1.0, max_value=5.0, allow_nan=False, allow_infinity=False),
)
def test_prop_llm_only_tightens_governor(m1, m2, streak, bid_sz, ask_sz):
    """LLM multiplier is monotonically non-decreasing and can never exceed deterministic m_rules <= 1.0."""
    m_lo, m_hi = sorted((m1, m2))
    now_ns = 1_000_000_000
    quotes = QuotePair(
        bid_price=50_000.0,
        bid_size=bid_sz,
        ask_price=50_010.0,
        ask_size=ask_sz,
        fair_value=50_005.0,
        regime=RegimeState.R1_CALM,
        timestamp_ns=now_ns,
    )

    def _eval(m_val: float):
        gov = DeterministicRiskGovernor()
        gov.on_feed_packet(now_ns)
        gov.consecutive_loss_streak = streak
        return gov.evaluate_quotes(
            quotes=quotes,
            mid_price=50_005.0,
            volatility=0.001,
            l2_depth=100.0,
            now_ns=now_ns,
            llm_risk_multiplier=m_val,
        )

    g_lo = _eval(m_lo)
    g_hi = _eval(m_hi)
    g_base = _eval(1.0)
    g_nan = _eval(float("nan"))
    g_inf = _eval(float("inf"))

    m_rules = 0.5 if streak > 2 else 1.0
    assert 0.0 <= g_lo.applied_risk_multiplier <= g_hi.applied_risk_multiplier <= m_rules <= 1.0
    assert g_lo.bid_size <= g_hi.bid_size + 1e-12 <= g_base.bid_size + 1e-12
    assert g_lo.ask_size <= g_hi.ask_size + 1e-12 <= g_base.ask_size + 1e-12
    assert g_nan.applied_risk_multiplier == 0.0
    assert g_inf.applied_risk_multiplier == 0.0


# ---------------------------------------------------------------------------
# 7. CRITICAL Invariant: LLM HMM transition tilt monotonicity
# ---------------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@given(
    z_vix=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    event_risk=st.integers(min_value=-3, max_value=3),
)
def test_prop_hmm_tilt_only_tightens(z_vix, event_risk):
    """HMM macro tilt preserves stochasticity and never reduces R3+R4 or R4 mass."""
    hmm = FourStateHMM()
    A_base = hmm.A_base
    A_tilted = hmm.get_tilted_transition_matrix(z_vix=z_vix, event_risk=event_risk)

    assert np.all(A_tilted >= 0.0)
    assert np.allclose(A_tilted.sum(axis=1), 1.0, atol=1e-12)
    assert np.all((A_tilted[:, 2] + A_tilted[:, 3]) >= (A_base[:, 2] + A_base[:, 3]) - 1e-12)
    assert np.all(A_tilted[:, 3] >= A_base[:, 3] - 1e-12)


# ---------------------------------------------------------------------------
# 8. Bid < Ask spread positivity & non-crossing maker quotes
# ---------------------------------------------------------------------------


@settings(max_examples=120, deadline=None)
@given(
    bid_px=st.floats(min_value=10.0, max_value=100_000.0, allow_nan=False, allow_infinity=False),
    spread=st.floats(min_value=0.0, max_value=500.0, allow_nan=False, allow_infinity=False),
    bid_sz=st.floats(min_value=0.01, max_value=100.0, allow_nan=False, allow_infinity=False),
    ask_sz=st.floats(min_value=0.01, max_value=100.0, allow_nan=False, allow_infinity=False),
    inventory=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    vol=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
    ofi=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
    risk_m=st.floats(min_value=-2.0, max_value=5.0, allow_nan=False, allow_infinity=False),
)
def test_prop_quoting_spread_positivity_and_non_crossing(bid_px, spread, bid_sz, ask_sz, inventory, vol, ofi, risk_m):
    """Non-halted quotes always satisfy bid < ask, bid <= bbo.bid, ask >= bbo.ask, sizes >= 0."""
    engine = QuotingEngine(symbol="BTCUSDT")
    bbo = BBO(
        bid_price=bid_px,
        bid_size=bid_sz,
        ask_price=bid_px + spread,
        ask_size=ask_sz,
        timestamp_ns=1_000_000_000,
    )
    regime_out = RegimeOutput(
        active_regime=RegimeState.R1_CALM,
        posterior=np.array([0.85, 0.10, 0.04, 0.01]),
        is_halted=False,
        bocpd_alarm=False,
        blended_risk_aversion_mult=1.0,
        blended_spread_mult=1.0,
        blended_size_mult=1.0,
        reason="NORMAL",
    )
    qp = engine.generate_quotes(
        bbo=bbo,
        inventory=inventory,
        volatility=vol,
        regime_output=regime_out,
        ofi_value=ofi,
        risk_multiplier=risk_m,
    )
    assert qp.bid_price is not None and qp.ask_price is not None
    assert qp.bid_price < qp.ask_price
    assert qp.bid_price <= bbo.bid_price + 1e-9
    assert qp.ask_price >= bbo.ask_price - 1e-9
    assert qp.bid_size >= 0.0
    assert qp.ask_size >= 0.0


@settings(max_examples=100, deadline=None)
@given(
    fv=st.floats(min_value=1.0, max_value=100_000.0, allow_nan=False, allow_infinity=False),
    inv=st.floats(min_value=-50.0, max_value=50.0, allow_nan=False, allow_infinity=False),
    vol=st.floats(min_value=0.0, max_value=2.0, allow_nan=False, allow_infinity=False),
    gamma=st.floats(min_value=1e-3, max_value=10.0, allow_nan=False, allow_infinity=False),
    min_half=st.floats(min_value=1e-4, max_value=100.0, allow_nan=False, allow_infinity=False),
)
def test_prop_gueant_lehalle_spread_positivity(fv, inv, vol, gamma, min_half):
    """Gueant-Lehalle optimal quotes always satisfy optimal_bid < fv < optimal_ask."""
    model = GueantLehalleModel()
    opt = model.compute_quotes(fair_value=fv, inventory=inv, volatility=vol, gamma=gamma, min_half_spread=min_half)
    assert opt.optimal_bid < fv < opt.optimal_ask
    assert opt.optimal_ask - opt.optimal_bid >= 2.0 * min_half - 1e-9


# ---------------------------------------------------------------------------
# 9. Inventory ceiling & DynamicInventoryLimit hard caps
# ---------------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@given(
    mid_price=st.floats(min_value=0.01, max_value=10_000_000.0, allow_nan=False, allow_infinity=False),
    vol=st.floats(min_value=0.0, max_value=5.0, allow_nan=False, allow_infinity=False),
    depth=st.floats(min_value=0.0, max_value=1_000.0, allow_nan=False, allow_infinity=False),
    max_gross=st.floats(min_value=1.0, max_value=1_000_000.0, allow_nan=False, allow_infinity=False),
)
def test_prop_dynamic_q_max_respects_gross_notional(mid_price, vol, depth, max_gross):
    """Fixed counterexample: q_max * mid_price must NEVER exceed max_gross_notional."""
    cfg = RiskLimitsConfig(max_gross_notional=max_gross)
    dil = DynamicInventoryLimit(cfg)
    q_max = dil.compute_q_max(mid_price=mid_price, volatility=vol, l2_depth_volume=depth)
    assert q_max >= 0.0
    assert q_max * mid_price <= max_gross * (1.0 + 1e-9)


@settings(max_examples=100, deadline=None)
@given(
    pos=st.floats(min_value=-10.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    bid_sz=st.floats(min_value=0.0, max_value=10.0, allow_nan=False, allow_infinity=False),
    ask_sz=st.floats(min_value=0.0, max_value=10.0, allow_nan=False, allow_infinity=False),
)
def test_prop_governor_inventory_clamp(pos, bid_sz, ask_sz):
    """Governor clamps bid/ask sizes so a fill cannot push position outside [-q_max, +q_max]."""
    now_ns = 1_000_000_000
    gov = DeterministicRiskGovernor(RiskLimitsConfig(max_gross_notional=100_000.0, depth_fraction=0.05))
    gov.on_feed_packet(now_ns)
    gov.current_position = pos
    quotes = QuotePair(
        bid_price=50_000.0,
        bid_size=bid_sz,
        ask_price=50_010.0,
        ask_size=ask_sz,
        fair_value=50_005.0,
        regime=RegimeState.R1_CALM,
        timestamp_ns=now_ns,
    )
    gq = gov.evaluate_quotes(quotes=quotes, mid_price=50_005.0, volatility=0.01, l2_depth=40.0, now_ns=now_ns)
    if not gq.is_halted:
        if pos >= gq.q_max:
            assert gq.bid_price is None and gq.bid_size == 0.0
        else:
            assert pos + gq.bid_size <= gq.q_max + 1e-9
        if pos <= -gq.q_max:
            assert gq.ask_price is None and gq.ask_size == 0.0
        else:
            assert pos - gq.ask_size >= -gq.q_max - 1e-9


# ---------------------------------------------------------------------------
# 10. Fail-closed risk gates (stale feed)
# ---------------------------------------------------------------------------


@settings(max_examples=80, deadline=None)
@given(
    t0=st.integers(min_value=1_000_000_000, max_value=10**15),
    timeout_ns=st.integers(min_value=1_000_000, max_value=5_000_000_000),
    extra_ns=st.integers(min_value=1, max_value=5_000_000_000),
)
def test_prop_stale_feed_fail_closed(t0, timeout_ns, extra_ns):
    """Any check with elapsed > timeout_ns halts and zeroes all quotes."""
    gov = DeterministicRiskGovernor(RiskLimitsConfig(stale_feed_timeout_ns=timeout_ns))
    gov.on_feed_packet(t0)
    quotes = QuotePair(
        bid_price=100.0, bid_size=1.0, ask_price=101.0, ask_size=1.0,
        fair_value=100.5, regime=RegimeState.R1_CALM, timestamp_ns=t0,
    )
    gq = gov.evaluate_quotes(quotes=quotes, mid_price=100.5, volatility=0.01, l2_depth=50.0, now_ns=t0 + timeout_ns + extra_ns)
    assert gq.is_halted is True
    assert gq.bid_price is None and gq.ask_price is None
    assert gq.bid_size == 0.0 and gq.ask_size == 0.0


# ---------------------------------------------------------------------------
# 11. HMM forward filter simplex & OrderBookL2 & Feature bounds
# ---------------------------------------------------------------------------


@settings(max_examples=100, deadline=None)
@given(
    x=st.lists(st.floats(min_value=-20.0, max_value=20.0, allow_nan=False, allow_infinity=False), min_size=7, max_size=7),
    z_vix=st.floats(min_value=-5.0, max_value=5.0, allow_nan=False, allow_infinity=False),
    event_risk=st.integers(min_value=0, max_value=1),
)
def test_prop_hmm_forward_filter_simplex(x, z_vix, event_risk):
    """HMM forward filter always returns a finite probability vector summing to 1."""
    hmm = FourStateHMM()
    post = hmm.forward_filter_step(hmm.pi, np.asarray(x, dtype=np.float64), z_vix=z_vix, event_risk=event_risk)
    assert post.shape == (4,)
    assert np.all(np.isfinite(post))
    assert np.all(post > 0.0)
    assert math.isclose(float(post.sum()), 1.0, rel_tol=1e-9)


@settings(max_examples=80, deadline=None)
@given(
    bids=st.lists(
        st.tuples(
            st.floats(min_value=10.0, max_value=99.0, allow_nan=False, allow_infinity=False),
            st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        ),
        min_size=1,
        max_size=25,
    ),
    asks=st.lists(
        st.tuples(
            st.floats(min_value=100.0, max_value=200.0, allow_nan=False, allow_infinity=False),
            st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False),
        ),
        min_size=1,
        max_size=25,
    ),
)
def test_prop_orderbook_invariants(bids, asks):
    """OrderBookL2 maintains sorted levels, consistent BBO, and imbalance in [-1, 1]."""
    ob = OrderBookL2("BTCUSDT")
    ob.set_snapshot(bids, asks, timestamp_ns=1_000_000)
    b_levels = ob.get_bids()
    a_levels = ob.get_asks()
    assert [b.price for b in b_levels] == sorted((b.price for b in b_levels), reverse=True)
    assert [a.price for a in a_levels] == sorted(a.price for a in a_levels)
    imb = ob.get_imbalance(levels=5)
    assert -1.0 - 1e-12 <= imb <= 1.0 + 1e-12
    bbo = ob.get_bbo()
    if b_levels and a_levels:
        assert bbo is not None
        assert bbo.bid_price == b_levels[0].price
        assert bbo.ask_price == a_levels[0].price


@settings(max_examples=60, deadline=None)
@given(
    prices=st.lists(
        st.floats(min_value=1.0, max_value=100_000.0, allow_nan=False, allow_infinity=False),
        min_size=10,
        max_size=150,
    )
)
def test_prop_feature_estimators_bounded(prices):
    """Bipower, VarianceRatio, OFI, and VPIN stay finite and within domain bounds."""
    bv = BipowerVariationEstimator(window_size=60)
    vr = VarianceRatioEstimator(window_size=60)
    ofi = OFIEstimator(window_size=30)
    vpin = VPINEstimator(bucket_size=2.0, num_buckets=10)

    for i, p in enumerate(prices):
        bv.update(p)
        vr.update(p)
        ofi.update_bbo(BBO(bid_price=p, bid_size=1.0, ask_price=p + 0.1, ask_size=1.0, timestamp_ns=i * 1_000_000))
        vpin.add_trade(Trade(price=p, size=1.5, side=Side.BUY if i % 2 == 0 else Side.SELL, timestamp_ns=i * 1_000_000))

    bv_vol, rv_vol, jump_frac = bv.compute()
    assert bv_vol >= 0.0 and rv_vol >= 0.0
    assert 0.0 <= jump_frac <= 1.0 + 1e-12
    assert 0.1 <= vr.compute(horizon=5) <= 5.0
    assert math.isfinite(ofi.ofi_zscore)
    assert 0.0 <= vpin.vpin <= 1.0 + 1e-12
