"""
brokers/alpaca_client.py
------------------------
Concrete Alpaca implementation of BrokerBase.

Uses alpaca-py (the official Alpaca SDK).
Execution is gated by EXECUTION_MODE:
  - signals_only  → orders are logged only, never sent
  - paper_trade   → orders go to paper endpoint
  - live_trade    → orders go to live endpoint (use with care)
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest, StockLatestQuoteRequest
from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest, LimitOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

from brokers.base_client import BrokerBase

logger = logging.getLogger(__name__)

# Map user-facing timeframe strings → alpaca-py TimeFrame objects
_TIMEFRAME_MAP: Dict[str, TimeFrame] = {
    "1m":  TimeFrame(1,  TimeFrameUnit.Minute),
    "5m":  TimeFrame(5,  TimeFrameUnit.Minute),
    "15m": TimeFrame(15, TimeFrameUnit.Minute),
    "30m": TimeFrame(30, TimeFrameUnit.Minute),
    "1h":  TimeFrame(1,  TimeFrameUnit.Hour),
    "4h":  TimeFrame(4,  TimeFrameUnit.Hour),
    "1d":  TimeFrame(1,  TimeFrameUnit.Day),
}

# Default lookback window per timeframe (in days)
_LOOKBACK_DAYS: Dict[str, int] = {
    "1m": 5, "5m": 10, "15m": 15, "30m": 20,
    "1h": 30, "4h": 60, "1d": 90,
}


class AlpacaClient(BrokerBase):
    """
    Alpaca broker + data client.

    Parameters
    ----------
    api_key        : Alpaca API key
    secret_key     : Alpaca secret key
    paper          : True → paper endpoint (default), False → live endpoint
    execution_mode : 'signals_only' | 'paper_trade' | 'live_trade'
    """

    def __init__(
        self,
        api_key: str,
        secret_key: str,
        paper: bool = True,
        execution_mode: str = "signals_only",
    ) -> None:
        self._execution_mode = execution_mode
        self._trading = TradingClient(
            api_key=api_key,
            secret_key=secret_key,
            paper=paper,
        )
        self._data = StockHistoricalDataClient(
            api_key=api_key,
            secret_key=secret_key,
        )
        logger.info(
            "AlpacaClient initialised — paper=%s, mode=%s", paper, execution_mode
        )

    # ── Market data ───────────────────────────────────────────────────────────

    def get_historical_bars(
        self,
        ticker: str,
        timeframe: str = "5m",
        lookback: int = 0,
    ) -> List[Dict[str, Any]]:
        """
        Fetch OHLCV bars from Alpaca.

        Parameters
        ----------
        ticker    : e.g. "RCAT"
        timeframe : e.g. "5m", "1h", "1d"
        lookback  : number of bars to return (0 = use default window for TF)
        """
        tf = _TIMEFRAME_MAP.get(timeframe)
        if tf is None:
            raise ValueError(
                f"Unknown timeframe '{timeframe}'. "
                f"Valid options: {list(_TIMEFRAME_MAP)}"
            )

        days_back = _LOOKBACK_DAYS.get(timeframe, 30)
        start_dt = datetime.now(timezone.utc) - timedelta(days=days_back)

        request = StockBarsRequest(
            symbol_or_symbols=ticker,
            timeframe=tf,
            start=start_dt,
        )

        bars_response = self._data.get_stock_bars(request)
        # alpaca-py returns a BarSet — access via .data dict
        raw_bars = bars_response.data.get(ticker, [])

        result: List[Dict[str, Any]] = []
        for bar in raw_bars:
            result.append({
                "timestamp": bar.timestamp.isoformat(),
                "open":   float(bar.open),
                "high":   float(bar.high),
                "low":    float(bar.low),
                "close":  float(bar.close),
                "volume": int(bar.volume),
            })

        if lookback and lookback > 0:
            result = result[-lookback:]

        logger.debug(
            "Fetched %d bars for %s (%s)", len(result), ticker, timeframe
        )
        return result

    def get_latest_quote(self, ticker: str) -> Dict[str, Any]:
        """Return latest NBBO quote for *ticker*."""
        request = StockLatestQuoteRequest(symbol_or_symbols=ticker)
        response = self._data.get_stock_latest_quote(request)
        quote = response[ticker]

        ask = float(quote.ask_price)
        bid = float(quote.bid_price)
        mid = round((ask + bid) / 2, 4)

        return {
            "ticker":     ticker,
            "ask_price":  ask,
            "bid_price":  bid,
            "mid_price":  mid,
            "timestamp":  quote.timestamp.isoformat(),
        }

    # ── Order management ─────────────────────────────────────────────────────

    def submit_order(self, order_params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Submit or simulate a trade order based on execution_mode.
        """
        ticker        = order_params["ticker"]
        side_str      = order_params["side"].lower()          # "buy" | "sell"
        qty           = int(order_params["qty"])
        order_type    = order_params.get("type", "market")
        limit_price   = order_params.get("limit_price")
        tif_str       = order_params.get("time_in_force", "day")

        side = OrderSide.BUY if side_str == "buy" else OrderSide.SELL
        tif  = TimeInForce.DAY if tif_str == "day" else TimeInForce.GTC

        if self._execution_mode == "signals_only":
            sim_id = f"SIM-{uuid.uuid4().hex[:8].upper()}"
            logger.info(
                "[SIGNALS ONLY] Order NOT sent — %s %s x%d @ %s",
                side_str.upper(), ticker, qty,
                limit_price or "MARKET",
            )
            return {
                "order_id":  sim_id,
                "status":    "simulated",
                "simulated": True,
                "ticker":    ticker,
                "side":      side_str,
                "qty":       qty,
                "type":      order_type,
                "limit_price": limit_price,
            }

        # paper_trade or live_trade — actually send to Alpaca
        try:
            if order_type == "limit" and limit_price is not None:
                req = LimitOrderRequest(
                    symbol=ticker,
                    qty=qty,
                    side=side,
                    time_in_force=tif,
                    limit_price=limit_price,
                )
            else:
                req = MarketOrderRequest(
                    symbol=ticker,
                    qty=qty,
                    side=side,
                    time_in_force=tif,
                )
            order = self._trading.submit_order(req)
            logger.info(
                "Order submitted — id=%s %s %s x%d",
                order.id, side_str.upper(), ticker, qty,
            )
            return {
                "order_id":  str(order.id),
                "status":    str(order.status),
                "simulated": False,
                "ticker":    ticker,
                "side":      side_str,
                "qty":       qty,
            }
        except Exception as exc:
            logger.error("Order submission failed: %s", exc)
            raise

    def cancel_order(self, order_id: str) -> bool:
        """Cancel an open order. No-op in signals_only mode."""
        if self._execution_mode == "signals_only":
            logger.info("[SIGNALS ONLY] Cancel NOT sent for order %s", order_id)
            return True
        try:
            self._trading.cancel_order_by_id(order_id)
            logger.info("Order %s cancelled.", order_id)
            return True
        except Exception as exc:
            logger.error("Cancel failed for %s: %s", order_id, exc)
            return False
