"""Bipower Variation Volatility Estimator (Barndorff-Nielsen & Shephard 2004).

Separates continuous diffusive volatility from discrete Poisson jump components.
"""

from __future__ import annotations

from collections import deque
import math
from typing import Deque, Optional, Tuple

_HALF_PI = math.pi * 0.5


class BipowerVariationEstimator:
    """Computes Realized Bipower Variation (BV) and Realized Volatility (RV).

    BV = (pi / 2) * sum_{i=2}^N |r_i| * |r_{i-1}|
    RV = sum_{i=1}^N r_i^2
    """

    def __init__(self, window_size: int = 100):
        self.window_size = window_size
        self._max_returns = max(1, window_size - 1)
        self._returns: Deque[float] = deque()
        self._last_log_price: Optional[float] = None
        self._price_count: int = 0
        self._rv_sum: float = 0.0
        self._bv_prod_sum: float = 0.0
        self._updates: int = 0

    def update(self, price: float) -> None:
        if price <= 0:
            return
        log_p = math.log(price)
        self._price_count = min(self.window_size, self._price_count + 1)
        if self._last_log_price is not None:
            r_new = log_p - self._last_log_price
            rets = self._returns
            if len(rets) >= self._max_returns:
                r_old = rets.popleft()
                self._rv_sum -= r_old * r_old
                if rets:
                    self._bv_prod_sum -= abs(r_old) * abs(rets[0])
            if rets:
                self._bv_prod_sum += abs(rets[-1]) * abs(r_new)
            rets.append(r_new)
            self._rv_sum += r_new * r_new
            self._updates += 1
            if self._updates >= 1024:
                self._resync()
        self._last_log_price = log_p

    def _resync(self) -> None:
        rets = self._returns
        self._rv_sum = sum(r * r for r in rets)
        bv = 0.0
        prev = None
        for r in rets:
            ar = abs(r)
            if prev is not None:
                bv += prev * ar
            prev = ar
        self._bv_prod_sum = bv
        self._updates = 0

    @property
    def ready(self) -> bool:
        return self._price_count >= 5

    def compute(self) -> Tuple[float, float, float]:
        """Returns (bipower_vol, realized_vol, jump_fraction).

        All volatilities are normalized per-interval.
        """
        n_ret = len(self._returns)
        if n_ret < 2:
            return 0.0, 0.0, 0.0

        rv = max(0.0, self._rv_sum)
        bv = _HALF_PI * max(0.0, self._bv_prod_sum)

        jump_var = max(0.0, rv - bv)
        jump_ratio = jump_var / rv if rv > 1e-12 else 0.0

        bv_vol = math.sqrt(max(0.0, bv / n_ret))
        rv_vol = math.sqrt(max(0.0, rv / n_ret))
        return bv_vol, rv_vol, jump_ratio
