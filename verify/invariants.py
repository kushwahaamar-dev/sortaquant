"""Formal verification of core RAIM market-making and risk invariants using Z3.

Run with:
    /Users/amar/Codes/ak/_overhaul/.venv/bin/python verify/invariants.py

Each theorem encodes the exact arithmetic/control-flow semantics of the
corresponding module in `src/sortaquant/` and checks UNSAT on the negation
of the safety property. Any SAT result prints a concrete counterexample and
exits with a non-zero status code.
"""

from __future__ import annotations

import sys
from typing import Callable, List, Tuple

import z3


def z3_min(a: z3.ArithRef, b: z3.ArithRef) -> z3.ArithRef:
    return z3.If(a <= b, a, b)


def z3_max(a: z3.ArithRef, b: z3.ArithRef) -> z3.ArithRef:
    return z3.If(a >= b, a, b)


def prove(name: str, solver: z3.Solver) -> bool:
    """Checks UNSAT on a solver containing premises + negated property."""
    res = solver.check()
    if res == z3.unsat:
        print(f"[PROVED] {name}")
        return True
    if res == z3.sat:
        print(f"[COUNTEREXAMPLE] {name}")
        print(f"  model: {solver.model()}")
        return False
    print(f"[UNKNOWN] {name}: {solver.reason_unknown()}")
    return False


# ---------------------------------------------------------------------------
# 1. CRITICAL: "The LLM can only tighten risk limits" (Governor multiplier)
# ---------------------------------------------------------------------------


def _governor_applied_multiplier(streak: z3.IntRef, m_llm: z3.ArithRef) -> Tuple[z3.ArithRef, z3.ArithRef]:
    """Exact model of DeterministicRiskGovernor.evaluate_quotes lines 206-208."""
    m_rules = z3.If(streak > 2, z3.RealVal("0.5"), z3.RealVal("1.0"))
    m_llm_clamped = z3_min(z3.RealVal("1.0"), z3_max(z3.RealVal("0.0"), m_llm))
    applied = z3_min(m_rules, m_llm_clamped)
    return m_rules, applied


def verify_llm_multiplier_upper_bound() -> bool:
    """For all streak >= 0 and ANY real m_llm (even m_llm > 1 or < 0):
    0 <= applied <= m_rules <= 1.0. The LLM can never loosen risk."""
    s = z3.Solver()
    streak = z3.Int("streak")
    m_llm = z3.Real("m_llm")
    s.add(streak >= 0)
    m_rules, applied = _governor_applied_multiplier(streak, m_llm)
    # Negation of safety property
    s.add(z3.Or(applied < 0, applied > m_rules, applied > 1))
    return prove("1a. LLM risk multiplier upper-bounded by deterministic m_rules <= 1.0", s)


def verify_llm_multiplier_monotonicity() -> bool:
    """For all streak >= 0 and m_1 <= m_2: applied(m_1) <= applied(m_2)."""
    s = z3.Solver()
    streak = z3.Int("streak")
    m1, m2 = z3.Reals("m1 m2")
    s.add(streak >= 0, m1 <= m2)
    _, a1 = _governor_applied_multiplier(streak, m1)
    _, a2 = _governor_applied_multiplier(streak, m2)
    s.add(a1 > a2)
    return prove("1b. LLM risk multiplier is monotonically non-decreasing in m_llm", s)


def verify_llm_never_increases_quote_sizes() -> bool:
    """With inventory clamping included, any m_llm yields bid/ask sizes <= baseline (m_llm = 1.0)."""
    s = z3.Solver()
    streak = z3.Int("streak")
    m_llm, raw_bid, raw_ask, pos, q_max = z3.Reals("m_llm raw_bid raw_ask pos q_max")
    s.add(streak >= 0, raw_bid >= 0, raw_ask >= 0, q_max >= 0)

    def governed_sizes(m: z3.ArithRef) -> Tuple[z3.ArithRef, z3.ArithRef]:
        _, app = _governor_applied_multiplier(streak, m)
        bs = raw_bid * app
        as_ = raw_ask * app
        out_b = z3.If(pos >= q_max, z3.RealVal(0), z3.If(pos + bs > q_max, z3_max(z3.RealVal(0), q_max - pos), bs))
        out_a = z3.If(pos <= -q_max, z3.RealVal(0), z3.If(pos - as_ < -q_max, z3_max(z3.RealVal(0), q_max + pos), as_))
        return out_b, out_a

    b_llm, a_llm = governed_sizes(m_llm)
    b_base, a_base = governed_sizes(z3.RealVal("1.0"))
    s.add(z3.Or(b_llm > b_base, a_llm > a_base, b_llm < 0, a_llm < 0))
    return prove("1c. LLM can only tighten (never increase) governed bid/ask sizes", s)


# ---------------------------------------------------------------------------
# 2. CRITICAL: LLM HMM Transition Tilt Monotonicity
# ---------------------------------------------------------------------------


def verify_hmm_tilt_stochastic_and_monotone() -> bool:
    """In FourStateHMM.get_tilted_transition_matrix:
    Since pos_vix = max(0, z_vix) >= 0 and pos_event = max(0, event_risk) >= 0,
    tilt_r3 = exp(0.35*pos_vix + 0.8*pos_event) >= 1 and
    tilt_r4 = exp(0.50*pos_vix + 1.5*pos_event) >= tilt_r3 >= 1.
    Prove for ANY valid stochastic row (a0, a1, a2, a3):
      - tilted row sums to 1 and all entries >= 0
      - total stress+break mass (a2' + a3') >= (a2 + a3)
      - R4 flash-crash mass a3' >= a3
    """
    s = z3.Solver()
    a0, a1, a2, a3 = z3.Reals("a0 a1 a2 a3")
    t3, t4 = z3.Reals("t3 t4")
    s.add(a0 >= 0, a1 >= 0, a2 >= 0, a3 >= 0, a0 + a1 + a2 + a3 == 1)
    # Exact range of exp(0.35*v + 0.8*e) and exp(0.50*v + 1.5*e) for v >= 0, e >= 0
    s.add(t3 >= 1, t4 >= t3)

    denom = a0 + a1 + a2 * t3 + a3 * t4
    # denom >= a0 + a1 + a2 + a3 == 1 > 0
    a0p = a0 / denom
    a1p = a1 / denom
    a2p = (a2 * t3) / denom
    a3p = (a3 * t4) / denom

    bad = z3.Or(
        denom <= 0,
        a0p < 0,
        a1p < 0,
        a2p < 0,
        a3p < 0,
        (a0p + a1p + a2p + a3p) != 1,
        (a2p + a3p) < (a2 + a3),
        a3p < a3,
    )
    s.add(bad)
    return prove("2. LLM HMM transition tilt preserves stochasticity and never loosens R3/R4 risk", s)


# ---------------------------------------------------------------------------
# 3. Bid < Ask Spread Positivity & Non-Crossing Maker Quotes
# ---------------------------------------------------------------------------


def verify_quoting_spread_positivity_and_non_crossing() -> bool:
    """In QuotingEngine.generate_quotes:
    After tick rounding, `if bid >= ask: bid = ask - tick`, and
    `bid_f = min(bid, bbo_bid)`, `ask_f = max(ask, bbo_ask)`.
    Prove for all tick > 0, all raw_bid, raw_ask, and all bbo_bid <= bbo_ask:
      - bid_f < ask_f (in fact ask_f - bid_f >= tick)
      - bid_f <= bbo_bid and ask_f >= bbo_ask (never marketable / never crosses BBO)
    """
    s = z3.Solver()
    tick, bid_r, ask_r, bbo_bid, bbo_ask = z3.Reals("tick bid_r ask_r bbo_bid bbo_ask")
    s.add(tick > 0, bbo_bid <= bbo_ask)

    # After discrete rounding (any real values bid_r, ask_r)
    bid_safe = z3.If(bid_r >= ask_r, ask_r - tick, bid_r)
    ask_safe = ask_r

    bid_final = z3_min(bid_safe, bbo_bid)
    ask_final = z3_max(ask_safe, bbo_ask)

    bad = z3.Or(
        bid_final >= ask_final,
        bid_final > bbo_bid,
        ask_final < bbo_ask,
    )
    s.add(bad)
    return prove("3a. QuotingEngine enforces strict bid < ask and non-crossing maker quotes", s)


def verify_gueant_lehalle_spread_positivity() -> bool:
    """In GueantLehalleModel.compute_quotes:
    delta_bid = max(min_half, base + (2q + 1)*vol_term)
    delta_ask = max(min_half, base - (2q - 1)*vol_term)
    optimal_bid = fv - delta_bid, optimal_ask = fv + delta_ask.
    Prove for all fv, q, min_half > 0, base >= 0, vol_term >= 0:
      optimal_bid < fv < optimal_ask and optimal_ask - optimal_bid >= 2 * min_half.
    """
    s = z3.Solver()
    fv, q, min_half, base, vol_term = z3.Reals("fv q min_half base vol_term")
    s.add(min_half > 0, base >= 0, vol_term >= 0)

    delta_bid = z3_max(min_half, base + (2 * q + 1) * vol_term)
    delta_ask = z3_max(min_half, base - (2 * q - 1) * vol_term)
    opt_bid = fv - delta_bid
    opt_ask = fv + delta_ask

    s.add(z3.Or(opt_bid >= fv, opt_ask <= fv, opt_ask - opt_bid < 2 * min_half))
    return prove("3b. Gueant-Lehalle optimal quotes satisfy optimal_bid < fv < optimal_ask", s)


# ---------------------------------------------------------------------------
# 4. Inventory & Exposure Ceiling Enforcement
# ---------------------------------------------------------------------------


def verify_inventory_ceiling_enforcement() -> bool:
    """In DeterministicRiskGovernor.evaluate_quotes:
    - If pos <= q_max: pos + out_bid_size <= q_max (full bid fill cannot breach +q_max)
    - If pos >= q_max: out_bid_size == 0 (bids cancelled)
    - If pos >= -q_max: pos - out_ask_size >= -q_max (full ask fill cannot breach -q_max)
    - If pos <= -q_max: out_ask_size == 0 (asks cancelled)
    """
    s = z3.Solver()
    pos, q_max, bid_sz, ask_sz = z3.Reals("pos q_max bid_sz ask_sz")
    s.add(q_max > 0, bid_sz >= 0, ask_sz >= 0)

    out_bid = z3.If(
        pos >= q_max,
        z3.RealVal(0),
        z3.If(pos + bid_sz > q_max, z3_max(z3.RealVal(0), q_max - pos), bid_sz),
    )
    out_ask = z3.If(
        pos <= -q_max,
        z3.RealVal(0),
        z3.If(pos - ask_sz < -q_max, z3_max(z3.RealVal(0), q_max + pos), ask_sz),
    )

    bad = z3.Or(
        out_bid < 0,
        out_ask < 0,
        z3.And(pos <= q_max, pos + out_bid > q_max),
        z3.And(pos >= q_max, out_bid != 0),
        z3.And(pos >= -q_max, pos - out_ask < -q_max),
        z3.And(pos <= -q_max, out_ask != 0),
    )
    s.add(bad)
    return prove("4a. Governor inventory clamp prevents any single fill from breaching +/- Q_max", s)


def verify_dynamic_q_max_respects_all_caps() -> bool:
    """In DynamicInventoryLimit.compute_q_max:
    q_max = max(0.0, min(q_var, q_depth, q_gross)).
    Prove for all positive capital_budget, z_score, sigma, sqrt_h, mid_price,
    depth_fraction, depth, max_gross_notional:
      0 <= q_max <= q_var, q_max <= q_depth, and q_max * mid_price <= max_gross_notional.
    (Note: previously `max(0.001, q_max)` violated this when q_gross < 0.001!)
    """
    s = z3.Solver()
    B, z_sc, sigma, sqrt_h, mid, c_dep, depth, max_gross = z3.Reals(
        "B z_sc sigma sqrt_h mid c_dep depth max_gross"
    )
    s.add(B > 0, z_sc > 0, sigma >= z3.RealVal("0.0001"), sqrt_h >= 1, mid > 0, c_dep > 0, depth >= z3.RealVal("0.1"), max_gross > 0)

    q_var = (B / (z_sc * sigma * sqrt_h)) / mid
    q_depth = c_dep * depth
    q_gross = max_gross / mid
    q_max = z3_max(z3.RealVal(0), z3_min(q_var, z3_min(q_depth, q_gross)))

    s.add(z3.Or(q_max < 0, q_max > q_var, q_max > q_depth, q_max * mid > max_gross))
    return prove("4b. DynamicInventoryLimit q_max strictly respects VaR, depth, and gross notional caps", s)


# ---------------------------------------------------------------------------
# 5. Cash Ledger & PnL Conservation (Inductive Step across all fill transitions)
# ---------------------------------------------------------------------------


def verify_cash_ledger_pnl_conservation() -> bool:
    """Inductive proof of DeterministicRiskGovernor.on_fill + _apply_inventory_delta:
    Invariant I(cash, pos, avg, realized, fees):
        (cash + pos * mid - B) == realized + unrealized(pos, avg, mid) - fees
    where unrealized(pos, avg, mid) = pos * (mid - avg) for both long and short
    (note: when pos < 0, |pos|*(avg - mid) == (-pos)*(avg - mid) == pos*(mid - avg)).

    Prove that for ANY valid pre-state satisfying I, and ANY fill (BUY or SELL,
    price > 0, size > 0, fee >= 0), across all 4 position transitions (open from flat,
    same-direction add, partial/exact close, flip through zero), the post-state
    satisfies I for ALL mid > 0.
    """
    s = z3.Solver()
    B, cash, pos, avg, realized, fees = z3.Reals("B cash pos avg realized fees")
    price, size, fee, mid = z3.Reals("price size fee mid")
    is_buy = z3.Bool("is_buy")

    s.add(B > 0, price > 0, size > 0, fee >= 0, mid > 0)

    # Pre-state invariant (independent of mid: cash + pos * avg - B == realized - fees)
    # Note: (cash + pos*mid - B) - (realized + pos*(mid - avg) - fees) == cash + pos*avg - B - realized + fees
    s.add(cash + pos * avg - B == realized - fees)
    s.add(z3.Implies(pos == 0, avg == 0))

    signed = z3.If(is_buy, size, -size)
    cash_next = z3.If(is_buy, cash - price * size - fee, cash + price * size - fee)
    fees_next = fees + fee

    # Exact transition from _apply_inventory_delta (ignoring 1e-12 float dust)
    same_or_flat = z3.Or(pos == 0, z3.And(pos > 0, signed > 0), z3.And(pos < 0, signed < 0))
    pos_next = pos + signed

    abs_pos = z3.If(pos >= 0, pos, -pos)
    abs_signed = size  # size > 0
    abs_pos_next = z3.If(pos_next >= 0, pos_next, -pos_next)

    # Case 1: flat or adding
    avg_add = z3.If(pos == 0, price, (abs_pos * avg + abs_signed * price) / abs_pos_next)
    realized_add = realized

    # Case 2: reducing / closing / flipping
    close_size = z3_min(abs_pos, abs_signed)
    realized_delta = z3.If(pos > 0, (price - avg) * close_size, (avg - price) * close_size)
    realized_reduce = realized + realized_delta
    avg_reduce = z3.If(pos_next == 0, z3.RealVal(0), z3.If(abs_signed > close_size, price, avg))

    avg_next = z3.If(same_or_flat, avg_add, avg_reduce)
    realized_next = z3.If(same_or_flat, realized_add, realized_reduce)

    equity_next = cash_next + pos_next * mid
    unrealized_next = z3.If(
        pos_next == 0,
        z3.RealVal(0),
        z3.If(pos_next > 0, pos_next * (mid - avg_next), (-pos_next) * (avg_next - mid)),
    )

    # Negation of post-state conservation invariant
    s.add((equity_next - B) != (realized_next + unrealized_next - fees_next))
    return prove("5. Cash ledger conservation: equity - B == realized + unrealized - fees (all fill cases)", s)


# ---------------------------------------------------------------------------
# 6. Fail-Closed Risk Gates & Hysteresis
# ---------------------------------------------------------------------------


def verify_fail_closed_risk_gates() -> bool:
    """In DeterministicRiskGovernor.evaluate_quotes:
    If ANY hard gate triggers (stale feed, drawdown halt, active streak pause,
    or rate limit exhausted), output MUST have bid_size == 0, ask_size == 0,
    no active prices, and applied_multiplier == 0.
    Furthermore, drawdown halt is latching (once breached, stays halted).
    """
    s = z3.Solver()
    stale, dd_halted_prev, streak_paused, can_send = z3.Bools("stale dd_halted_prev streak_paused can_send")
    now_ns, pause_until_ns = z3.Ints("now_ns pause_until_ns")
    hwm, equity, max_dd_pct = z3.Reals("hwm equity max_dd_pct")
    raw_bid_sz, raw_ask_sz, m_llm = z3.Reals("raw_bid_sz raw_ask_sz m_llm")

    s.add(hwm > 0, max_dd_pct > 0, raw_bid_sz >= 0, raw_ask_sz >= 0)

    hwm_new = z3_max(hwm, equity)
    dd_breach = (hwm_new - equity) / hwm_new >= max_dd_pct
    dd_halted_now = z3.Or(dd_halted_prev, dd_breach)
    active_pause = z3.And(streak_paused, now_ns < pause_until_ns)

    any_gate = z3.Or(stale, dd_halted_now, active_pause, z3.Not(can_send))
    out_bid_sz = z3.If(any_gate, z3.RealVal(0), raw_bid_sz)
    out_ask_sz = z3.If(any_gate, z3.RealVal(0), raw_ask_sz)
    has_bid = z3.Not(any_gate)
    has_ask = z3.Not(any_gate)

    bad = z3.Or(
        z3.And(any_gate, z3.Or(out_bid_sz != 0, out_ask_sz != 0, has_bid, has_ask)),
        z3.And(dd_halted_prev, z3.Not(dd_halted_now)),
    )
    s.add(bad)
    return prove("6a. Fail-closed risk gates zero all quotes and drawdown halt is latching", s)


def verify_regime_hysteresis_no_premature_release() -> bool:
    """In RegimeEngine.update:
    - If pi_r4 >= halt_thresh or bocpd_alarm => is_halted = True and blended_size = 0
    - If already halted and pi_r4 >= release_thresh => stays halted and ticks_below_release = 0
    - Release requires sustained pi_r4 < release_thresh for >= confirm_ticks.
    """
    s = z3.Solver()
    pi_r4, halt_t, rel_t = z3.Reals("pi_r4 halt_t rel_t")
    bocpd_alarm, was_halted = z3.Bools("bocpd_alarm was_halted")
    ticks_prev, confirm_ticks = z3.Ints("ticks_prev confirm_ticks")

    s.add(0 <= pi_r4, pi_r4 <= 1, 0 < rel_t, rel_t < halt_t, halt_t <= 1)
    s.add(ticks_prev >= 0, confirm_ticks >= 1)

    trigger = z3.Or(pi_r4 >= halt_t, bocpd_alarm)
    can_count = z3.And(was_halted, z3.Not(trigger), pi_r4 < rel_t)
    ticks_next = z3.If(trigger, 0, z3.If(can_count, ticks_prev + 1, 0))
    is_halted_next = z3.If(
        trigger,
        True,
        z3.If(was_halted, z3.If(z3.And(pi_r4 < rel_t, ticks_prev + 1 >= confirm_ticks), False, True), False),
    )

    bad = z3.Or(
        z3.And(trigger, z3.Not(is_halted_next)),
        z3.And(was_halted, pi_r4 >= rel_t, z3.Or(z3.Not(is_halted_next), ticks_next != 0)),
        z3.And(was_halted, ticks_prev + 1 < confirm_ticks, z3.Not(is_halted_next)),
    )
    s.add(bad)
    return prove("6b. Regime hysteresis halts immediately and never releases prematurely", s)


def main() -> int:
    checks: List[Callable[[], bool]] = [
        verify_llm_multiplier_upper_bound,
        verify_llm_multiplier_monotonicity,
        verify_llm_never_increases_quote_sizes,
        verify_hmm_tilt_stochastic_and_monotone,
        verify_quoting_spread_positivity_and_non_crossing,
        verify_gueant_lehalle_spread_positivity,
        verify_inventory_ceiling_enforcement,
        verify_dynamic_q_max_respects_all_caps,
        verify_cash_ledger_pnl_conservation,
        verify_fail_closed_risk_gates,
        verify_regime_hysteresis_no_premature_release,
    ]
    print("=== sortaquant formal invariant verification (Z3) ===")
    results = [fn() for fn in checks]
    passed = sum(results)
    total = len(results)
    print(f"=== {passed}/{total} invariants proved ===")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
