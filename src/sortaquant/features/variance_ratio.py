"""Variance Ratio Estimator (Lo-MacKinlay 1988).

Tests for mean-reversion (VR < 1) vs trending/momentum dynamics (VR > 1) across horizons.
"""

from __future__ import annotations

from collections import deque
import math
from typing import Deque, Tuple


class VarianceRatioEstimator:
    """Computes Lo-MacKinlay variance ratio over a sliding price history."""

    def __init__(self, window_size: int = 200, horizons: Tuple[int, ...] = (2, 5, 10)):
        self.window_size = window_size
        self.horizons = horizons
        self._max_returns = max(1, window_size - 1)
        self._log_prices: Deque[float] = deque(maxlen=window_size)
        self._r1: Deque[float] = deque()
        self._sum_r1: float = 0.0
        self._sum_r1_sq: float = 0.0
        self._updates: int = 0

    def update(self, price: float) -> None:
        if price <= 0:
            return
        log_p = math.log(price)
        if self._log_prices:
            r_new = log_p - self._log_prices[-1]
            if len(self._r1) >= self._max_returns:
                r_old = self._r1.popleft()
                self._sum_r1 -= r_old
                self._sum_r1_sq -= r_old * r_old
            self._r1.append(r_new)
            self._sum_r1 += r_new
            self._sum_r1_sq += r_new * r_new
            self._updates += 1
            if self._updates >= 1024:
                self._sum_r1 = sum(self._r1)
                self._sum_r1_sq = sum(r * r for r in self._r1)
                self._updates = 0
        self._log_prices.append(log_p)

    @property
    def ready(self) -> bool:
        return len(self._log_prices) >= max(self.horizons) * 4

    def compute(self, horizon: int = 5) -> float:
        """Computes VR(q) = Var(r^q) / (q * Var(r))."""
        m = len(self._log_prices)
        if m < horizon * 3:
            return 1.0

        n = len(self._r1)
        if n < horizon or n < 2:
            return 1.0

        mean1 = self._sum_r1 / n
        var1 = max(0.0, (self._sum_r1_sq - n * mean1 * mean1) / (n - 1))
        if var1 < 1e-12:
            return 1.0

        lp = list(self._log_prices)
        nq = m - horizon
        if nq < 2:
            return 1.0

        sum_q = 0.0
        sum_q_sq = 0.0
        for i in range(nq):
            rq = lp[i + horizon] - lp[i]
            sum_q += rq
            sum_q_sq += rq * rq

        mean_q = sum_q / nq
        var_q = max(0.0, (sum_q_sq - nq * mean_q * mean_q) / (nq - 1))

        vr = var_q / (horizon * var1)
        return min(5.0, max(0.1, vr))
