"""
brokers/base_client.py
----------------------
Abstract broker interface.  All concrete broker implementations must
subclass BrokerBase and implement every abstract method.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class BrokerBase(ABC):
    """Minimal broker abstraction used by the strategy pipeline."""

    # ── Market data ───────────────────────────────────────────────────────────

    @abstractmethod
    def get_historical_bars(
        self,
        ticker: str,
        timeframe: str,
        lookback: int,
    ) -> List[Dict[str, Any]]:
        """
        Return a list of OHLCV bar dicts, oldest-first.

        Each dict must contain at minimum:
            timestamp (str ISO-8601)
            open  (float)
            high  (float)
            low   (float)
            close (float)
            volume (int)
        """

    @abstractmethod
    def get_latest_quote(self, ticker: str) -> Dict[str, Any]:
        """
        Return the latest quote for *ticker*.

        Returned dict must contain at minimum:
            ask_price  (float)
            bid_price  (float)
            mid_price  (float)   – computed by implementation
            timestamp  (str ISO-8601)
        """

    # ── Order management ─────────────────────────────────────────────────────

    @abstractmethod
    def submit_order(self, order_params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Submit a trade order.

        In signals_only mode implementations must only log and return a
        simulated response without sending anything to a live exchange.

        order_params keys (all required):
            ticker   (str)
            side     ("buy" | "sell")
            qty      (int)
            type     ("market" | "limit" | "stop" | "stop_limit")
            limit_price  (float | None)
            stop_price   (float | None)
            time_in_force ("day" | "gtc" | "ioc")

        Returns a dict with at minimum:
            order_id  (str)
            status    (str)
            simulated (bool)
        """

    @abstractmethod
    def cancel_order(self, order_id: str) -> bool:
        """
        Cancel an open order by ID.

        Returns True if the cancellation was accepted.
        In signals_only mode, always returns True without sending anything.
        """
