"""Order Flow Imbalance (OFI) Estimator (Cont, Kukanov & Stoikov 2014).

Measures net shifts in limit order book supply and demand to predict short-horizon price impact.
"""

from __future__ import annotations

from collections import deque
import math
from typing import Deque, List, Optional
from sortaquant.core.types import BBO, BookLevel


def _side_ofi_delta(p: float, p_prev: float, q: float, q_prev: float, is_bid: bool) -> float:
    if p > p_prev:
        return q if is_bid else -q_prev
    if p == p_prev:
        return q - q_prev
    return -q_prev if is_bid else q


class OFIEstimator:
    """Computes single-level and multi-level Order Flow Imbalance."""

    def __init__(self, window_size: int = 50, multi_level_decay: float = 0.5):
        self.window_size = window_size
        self.multi_level_decay = multi_level_decay
        self._prev_bbo: Optional[BBO] = None
        self._prev_bids: Optional[List[BookLevel]] = None
        self._prev_asks: Optional[List[BookLevel]] = None
        self._ofi_history: Deque[float] = deque()
        self._sum: float = 0.0
        self._sum_sq: float = 0.0
        self._updates: int = 0

    def update_bbo(self, current_bbo: BBO) -> float:
        """Computes Level-1 OFI between previous and current BBO."""
        prev = self._prev_bbo
        if prev is None:
            self._prev_bbo = current_bbo
            return 0.0

        delta_b = _side_ofi_delta(current_bbo.bid_price, prev.bid_price, current_bbo.bid_size, prev.bid_size, True)
        delta_a = _side_ofi_delta(current_bbo.ask_price, prev.ask_price, current_bbo.ask_size, prev.ask_size, False)
        ofi = delta_b - delta_a
        self._prev_bbo = current_bbo

        hist = self._ofi_history
        if len(hist) >= self.window_size:
            old = hist.popleft()
            self._sum -= old
            self._sum_sq -= old * old
        hist.append(ofi)
        self._sum += ofi
        self._sum_sq += ofi * ofi
        self._updates += 1
        if self._updates >= 1024:
            self._sum = sum(hist)
            self._sum_sq = sum(x * x for x in hist)
            self._updates = 0

        return ofi

    def update_multilevel(
        self,
        bids: List[BookLevel],
        asks: List[BookLevel],
        max_levels: int = 5,
    ) -> float:
        """Computes exponentially decayed multi-level OFI across top K levels."""
        if not bids or not asks:
            return 0.0

        if self._prev_bids is None or self._prev_asks is None:
            self._prev_bids = bids[:max_levels]
            self._prev_asks = asks[:max_levels]
            return 0.0

        total_ofi = 0.0
        n_levels = min(len(bids), len(asks), len(self._prev_bids), len(self._prev_asks), max_levels)

        for k in range(n_levels):
            weight = math.exp(-self.multi_level_decay * k)
            cur_b, prev_b = bids[k], self._prev_bids[k]
            cur_a, prev_a = asks[k], self._prev_asks[k]
            delta_b = _side_ofi_delta(cur_b.price, prev_b.price, cur_b.size, prev_b.size, True)
            delta_a = _side_ofi_delta(cur_a.price, prev_a.price, cur_a.size, prev_a.size, False)
            total_ofi += weight * (delta_b - delta_a)

        self._prev_bids = bids[:max_levels]
        self._prev_asks = asks[:max_levels]
        return total_ofi

    @property
    def rolling_ofi(self) -> float:
        """Returns the cumulative rolling OFI over the sliding window."""
        return self._sum if self._ofi_history else 0.0

    @property
    def ofi_zscore(self) -> float:
        n = len(self._ofi_history)
        if n < 5:
            return 0.0
        mean = self._sum / n
        var = max(0.0, self._sum_sq / n - mean * mean)
        std = math.sqrt(var)
        if std < 1e-12:
            return 0.0
        return (self._ofi_history[-1] - mean) / std
