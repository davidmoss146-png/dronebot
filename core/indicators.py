"""
core/indicators.py
------------------
Pure-Python / NumPy technical indicator library.

All functions accept a list of OHLCV bar dicts (oldest-first) matching
the format returned by BrokerBase.get_historical_bars().

No external TA library dependency — calculations are transparent and testable.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple


# ── Type alias ────────────────────────────────────────────────────────────────
Bars = List[Dict[str, Any]]


# ── Price extraction helpers ──────────────────────────────────────────────────

def closes(bars: Bars) -> List[float]:
    return [float(b["close"]) for b in bars]

def highs(bars: Bars) -> List[float]:
    return [float(b["high"]) for b in bars]

def lows(bars: Bars) -> List[float]:
    return [float(b["low"]) for b in bars]

def volumes(bars: Bars) -> List[int]:
    return [int(b["volume"]) for b in bars]


# ── RSI ───────────────────────────────────────────────────────────────────────

def rsi(bars: Bars, period: int = 14) -> Optional[float]:
    """
    Wilder's RSI (same as TradingView default).

    Returns the most-recent RSI value, or None if not enough bars.
    """
    c = closes(bars)
    if len(c) < period + 1:
        return None

    deltas = [c[i] - c[i - 1] for i in range(1, len(c))]
    gains  = [max(d, 0.0) for d in deltas]
    losses = [abs(min(d, 0.0)) for d in deltas]

    # Initial averages (simple average of first *period* values)
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    # Wilder smoothing for remaining values
    for i in range(period, len(deltas)):
        avg_gain = (avg_gain * (period - 1) + gains[i])  / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period

    if avg_loss == 0:
        return 100.0

    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)


# ── ATR ───────────────────────────────────────────────────────────────────────

def atr(bars: Bars, period: int = 14) -> Optional[float]:
    """
    Average True Range (Wilder smoothing).

    Returns the most-recent ATR value, or None if not enough bars.
    """
    h = highs(bars)
    l = lows(bars)
    c = closes(bars)

    if len(bars) < period + 1:
        return None

    trs: List[float] = []
    for i in range(1, len(bars)):
        tr = max(
            h[i] - l[i],
            abs(h[i] - c[i - 1]),
            abs(l[i] - c[i - 1]),
        )
        trs.append(tr)

    # Initial ATR = simple average of first *period* TRs
    atr_val = sum(trs[:period]) / period

    # Wilder smoothing
    for i in range(period, len(trs)):
        atr_val = (atr_val * (period - 1) + trs[i]) / period

    return round(atr_val, 6)


# ── Moving averages ───────────────────────────────────────────────────────────

def ema(bars: Bars, period: int) -> Optional[float]:
    """
    Exponential Moving Average of close prices.

    Returns the most-recent EMA value, or None if not enough bars.
    """
    c = closes(bars)
    if len(c) < period:
        return None

    k = 2 / (period + 1)
    val = sum(c[:period]) / period          # seed with SMA
    for price in c[period:]:
        val = price * k + val * (1 - k)
    return round(val, 6)


def sma(bars: Bars, period: int) -> Optional[float]:
    """
    Simple Moving Average of close prices.

    Returns the most-recent SMA value, or None if not enough bars.
    """
    c = closes(bars)
    if len(c) < period:
        return None
    return round(sum(c[-period:]) / period, 6)


# ── Volume analytics ──────────────────────────────────────────────────────────

def avg_volume(bars: Bars, period: int = 10) -> Optional[float]:
    """Rolling average volume over the last *period* bars."""
    v = volumes(bars)
    if len(v) < period:
        return None
    return round(sum(v[-period:]) / period, 2)


def volume_ratio(bars: Bars, period: int = 10) -> Optional[float]:
    """
    Current bar's volume divided by the rolling average.
    Values > 1.5 indicate above-average activity.
    """
    v = volumes(bars)
    if len(v) < period + 1:
        return None
    avg = sum(v[-(period + 1):-1]) / period
    if avg == 0:
        return None
    return round(v[-1] / avg, 3)


# ── Trend classification ──────────────────────────────────────────────────────

def classify_trend(
    ema_fast: Optional[float],
    ema_slow: Optional[float],
    current_price: float,
) -> str:
    """
    Simple EMA-based trend label.

    Returns one of: 'uptrend' | 'downtrend' | 'neutral'
    """
    if ema_fast is None or ema_slow is None:
        return "neutral"
    if ema_fast > ema_slow and current_price > ema_fast:
        return "uptrend"
    if ema_fast < ema_slow and current_price < ema_fast:
        return "downtrend"
    return "neutral"


# ── Aggregate indicator bundle ────────────────────────────────────────────────

def compute_all(
    bars: Bars,
    rsi_period: int  = 14,
    atr_period: int  = 14,
    ma_fast:    int  = 9,
    ma_slow:    int  = 20,
    vol_period: int  = 10,
) -> Dict[str, Any]:
    """
    Compute all indicators in one call.

    Returns a dict compatible with the JSON output schema:
    {
        trend        : str
        rsi          : float | None
        atr          : float | None
        ema_fast     : float | None
        ema_slow     : float | None
        sma_fast     : float | None
        sma_slow     : float | None
        avg_volume   : float | None
        volume_ratio : float | None
        day_high     : float
        day_low      : float
        spot_price   : float
        volume       : int
    }
    """
    if not bars:
        raise ValueError("bars list is empty — cannot compute indicators.")

    last_bar   = bars[-1]
    spot_price = float(last_bar["close"])
    day_high   = max(float(b["high"])  for b in bars[-78:])   # ≈ 1 trading day of 5m bars
    day_low    = min(float(b["low"])   for b in bars[-78:])
    day_vol    = sum(int(b["volume"])  for b in bars[-78:])

    _rsi       = rsi(bars, rsi_period)
    _atr       = atr(bars, atr_period)
    _ema_fast  = ema(bars, ma_fast)
    _ema_slow  = ema(bars, ma_slow)
    _sma_fast  = sma(bars, ma_fast)
    _sma_slow  = sma(bars, ma_slow)
    _avg_vol   = avg_volume(bars, vol_period)
    _vol_ratio = volume_ratio(bars, vol_period)
    _trend     = classify_trend(_ema_fast, _ema_slow, spot_price)

    return {
        "trend":        _trend,
        "rsi":          _rsi,
        "atr":          _atr,
        "ema_fast":     _ema_fast,
        "ema_slow":     _ema_slow,
        "sma_fast":     _sma_fast,
        "sma_slow":     _sma_slow,
        "avg_volume":   _avg_vol,
        "volume_ratio": _vol_ratio,
        "day_high":     round(day_high,  4),
        "day_low":      round(day_low,   4),
        "spot_price":   round(spot_price, 4),
        "volume":       day_vol,
    }
