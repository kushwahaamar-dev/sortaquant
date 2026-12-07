"""Level 2 Limit Order Book with microsecond depth and imbalance calculation."""

from __future__ import annotations

import heapq
from typing import Dict, List, Optional, Tuple
from sortaquant.core.types import BookLevel, BBO, Side


class OrderBookL2:
    def __init__(self, symbol: str = "BTCUSDT"):
        self.symbol = symbol
        self._bids: Dict[float, float] = {}  # price -> size
        self._asks: Dict[float, float] = {}  # price -> size
        self._last_update_ns: int = 0
        self._sequence_id: int = 0

    @property
    def last_update_ns(self) -> int:
        return self._last_update_ns

    @property
    def sequence_id(self) -> int:
        return self._sequence_id

    def clear(self) -> None:
        self._bids.clear()
        self._asks.clear()

    def update_level(self, side: Side, price: float, size: float, timestamp_ns: int = 0) -> None:
        target = self._bids if side == Side.BUY else self._asks
        if size <= 1e-12:
            target.pop(price, None)
        else:
            target[price] = size
        if timestamp_ns > 0:
            self._last_update_ns = timestamp_ns

    def apply_delta(
        self,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        timestamp_ns: int = 0,
        sequence_id: int = 0,
    ) -> None:
        for p, s in bids:
            self.update_level(Side.BUY, p, s, timestamp_ns)
        for p, s in asks:
            self.update_level(Side.SELL, p, s, timestamp_ns)
        if timestamp_ns > 0:
            self._last_update_ns = timestamp_ns
        if sequence_id > 0:
            self._sequence_id = sequence_id

    def set_snapshot(
        self,
        bids: List[Tuple[float, float]],
        asks: List[Tuple[float, float]],
        timestamp_ns: int = 0,
        sequence_id: int = 0,
    ) -> None:
        self._bids = {p: s for p, s in bids if s > 1e-12}
        self._asks = {p: s for p, s in asks if s > 1e-12}
        if timestamp_ns > 0:
            self._last_update_ns = timestamp_ns
        if sequence_id > 0:
            self._sequence_id = sequence_id

    def get_bids(self, levels: Optional[int] = None) -> List[BookLevel]:
        if levels is not None:
            top = heapq.nlargest(levels, self._bids.items())
            return [BookLevel(price=p, size=s) for p, s in top]
        return [BookLevel(price=p, size=self._bids[p]) for p in sorted(self._bids, reverse=True)]

    def get_asks(self, levels: Optional[int] = None) -> List[BookLevel]:
        if levels is not None:
            top = heapq.nsmallest(levels, self._asks.items())
            return [BookLevel(price=p, size=s) for p, s in top]
        return [BookLevel(price=p, size=self._asks[p]) for p in sorted(self._asks)]

    def get_bbo(self) -> Optional[BBO]:
        if not self._bids or not self._asks:
            return None
        best_bid = max(self._bids)
        best_ask = min(self._asks)
        return BBO(
            bid_price=best_bid,
            bid_size=self._bids[best_bid],
            ask_price=best_ask,
            ask_size=self._asks[best_ask],
            timestamp_ns=self._last_update_ns,
        )

    def get_depth_volume(self, levels: int = 5) -> Tuple[float, float]:
        bid_vol = sum(s for _, s in heapq.nlargest(levels, self._bids.items()))
        ask_vol = sum(s for _, s in heapq.nsmallest(levels, self._asks.items()))
        return bid_vol, ask_vol

    def get_imbalance(self, levels: int = 5) -> float:
        bid_vol, ask_vol = self.get_depth_volume(levels)
        total = bid_vol + ask_vol
        if total <= 1e-12:
            return 0.0
        return (bid_vol - ask_vol) / total

    def get_micro_price(self) -> Optional[float]:
        bbo = self.get_bbo()
        if bbo is None:
            return None
        return bbo.micro_price
