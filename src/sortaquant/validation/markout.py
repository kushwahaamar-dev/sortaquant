"""Post-Trade Price Markout and Adverse Selection Attribution Engine."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List
import numpy as np

from sortaquant.core.types import RegimeState, Side
from sortaquant.sim.simulator import SimulatedFillRecord


@dataclass
class MarkoutReport:
    total_fills: int
    buy_fills: int
    sell_fills: int
    as_100ms_bps: float
    as_1s_bps: float
    as_5s_bps: float
    as_30s_bps: float
    is_gate1_healthy: bool
    per_regime_as: Dict[str, float]


class MarkoutAnalyzer:
    """Computes rigorous post-trade markouts to quantify adverse selection."""

    def __init__(self, target_half_spread_bps: float = 0.60):
        self.target_half_spread_bps = target_half_spread_bps

    def generate_report(self, fills: List[SimulatedFillRecord]) -> MarkoutReport:
        if not fills:
            return MarkoutReport(
                total_fills=0,
                buy_fills=0,
                sell_fills=0,
                as_100ms_bps=0.0,
                as_1s_bps=0.0,
                as_5s_bps=0.0,
                as_30s_bps=0.0,
                is_gate1_healthy=True,
                per_regime_as={},
            )

        buy_count = sum(1 for f in fills if f.side == Side.BUY)
        sell_count = sum(1 for f in fills if f.side == Side.SELL)

        def _as_mean(subset: List[SimulatedFillRecord], attr: str) -> float:
            vals = [
                (f.price - getattr(f, attr)) / f.price * f.side.sign * 10_000.0
                for f in subset
                if getattr(f, attr) is not None
            ]
            return float(np.mean(vals)) if vals else 0.0

        as_100ms = _as_mean(fills, "markout_100ms_mid")
        as_1s = _as_mean(fills, "markout_1s_mid")
        as_5s = _as_mean(fills, "markout_5s_mid")
        as_30s = _as_mean(fills, "markout_30s_mid")

        is_healthy = as_1s < self.target_half_spread_bps

        per_regime: Dict[str, float] = {}
        for r in RegimeState:
            r_fills = [f for f in fills if f.regime == r]
            if r_fills:
                per_regime[r.name] = _as_mean(r_fills, "markout_1s_mid")

        return MarkoutReport(
            total_fills=len(fills),
            buy_fills=buy_count,
            sell_fills=sell_count,
            as_100ms_bps=as_100ms,
            as_1s_bps=as_1s,
            as_5s_bps=as_5s,
            as_30s_bps=as_30s,
            is_gate1_healthy=is_healthy,
            per_regime_as=per_regime,
        )
