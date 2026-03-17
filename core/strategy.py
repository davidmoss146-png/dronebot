"""
core/strategy.py
----------------
Strategy engine: bias, risk sizing, entry/exit ladder generation.

All ladder rungs include both real prices AND percentage offsets vs spot.
Supports long (buy-to-open / sell-to-close) and
         short (sell-to-open / buy-to-cover) setups.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.schemas import StrategyRequest


# ── Bias classifier ───────────────────────────────────────────────────────────

def classify_bias(
    trend: str,
    rsi:   Optional[float],
    side:  str,
) -> str:
    """
    Determine overall trade bias label.

    Returns: 'bullish' | 'bearish' | 'neutral' | 'caution'
    """
    if side == "long":
        if trend == "uptrend" and rsi is not None and rsi < 70:
            return "bullish"
        if trend == "downtrend" or (rsi is not None and rsi > 80):
            return "caution"
        return "neutral"
    else:  # short
        if trend == "downtrend" and rsi is not None and rsi > 30:
            return "bearish"
        if trend == "uptrend" or (rsi is not None and rsi < 20):
            return "caution"
        return "neutral"


# ── Risk sizing ───────────────────────────────────────────────────────────────

def compute_risk_metrics(
    req:        StrategyRequest,
    spot_price: float,
    atr_val:    Optional[float],
) -> Dict[str, Any]:
    """
    Compute dollar risk and max position value from account settings.
    """
    equity         = req.account.equity_usd
    max_dollar_risk = round(equity * req.account.risk_per_idea_pct / 100, 2)
    max_pos_value   = round(equity * req.account.max_position_pct / 100, 2)

    return {
        "max_dollar_risk":          max_dollar_risk,
        "planned_position_value_usd": max_pos_value,
    }


# ── Stop-loss calculation ─────────────────────────────────────────────────────

def compute_stop(
    req:           StrategyRequest,
    spot_price:    float,
    atr_val:       Optional[float],
    avg_entry:     float,
) -> Dict[str, Any]:
    """
    Compute stop-loss price and distance.

    Priority:
      1. Thesis invalidation_level (hard stop).
      2. 1.5× ATR below / above average entry if ATR is available.
    """
    invalidation = req.thesis.invalidation_level

    if req.side == "long":
        # Use the lower of invalidation level and ATR-based stop
        if atr_val:
            atr_stop = round(avg_entry - 1.5 * atr_val, 4)
            stop_price = max(invalidation, atr_stop)   # higher = tighter
            rationale = "max(invalidation_level, 1.5 × ATR below avg entry)"
        else:
            stop_price = invalidation
            rationale  = "invalidation_level (no ATR available)"
        distance_pct = round((stop_price - avg_entry) / avg_entry * 100, 2)
    else:  # short
        if atr_val:
            atr_stop = round(avg_entry + 1.5 * atr_val, 4)
            stop_price = min(invalidation, atr_stop)   # lower = tighter for shorts
            rationale = "min(invalidation_level, 1.5 × ATR above avg entry)"
        else:
            stop_price = invalidation
            rationale  = "invalidation_level (no ATR available)"
        distance_pct = round((stop_price - avg_entry) / avg_entry * 100, 2)

    return {
        "price":                       round(stop_price, 4),
        "distance_pct_from_avg_entry": distance_pct,
        "rationale":                   rationale,
    }


# ── Ladder builders ───────────────────────────────────────────────────────────

def _pct_offset(price: float, spot: float) -> float:
    return round((price - spot) / spot * 100, 2)


def build_entry_ladder(
    req:           StrategyRequest,
    spot_price:    float,
    atr_val:       Optional[float],
    max_pos_value: float,
) -> List[Dict[str, Any]]:
    """
    Build an entry ladder (limit orders spread below/above spot).

    Long  → rungs below spot (avg discount ≈ 0.5–1.5× ATR step).
    Short → rungs above spot (avg premium ≈ 0.5–1.5× ATR step).

    Weights are front-loaded on later rungs (better prices get more size).
    """
    n = req.execution.ladder_rungs
    step = (atr_val or spot_price * 0.01) * 0.75   # ≈ 0.75 ATR per rung

    # Weight scheme: each successive rung gets +5 pp more of the position
    base_weight = 1.0 / n
    extras = [i * 0.05 for i in range(n)]
    raw_weights = [base_weight + extras[i] for i in range(n)]
    total_raw = sum(raw_weights)
    weights = [w / total_raw for w in raw_weights]   # normalise to 100 %

    rungs: List[Dict[str, Any]] = []
    for i in range(n):
        rung_num = i + 1
        if req.side == "long":
            price = round(spot_price - step * i, 4)
        else:
            price = round(spot_price + step * i, 4)

        weight_pct    = round(weights[i] * 100, 1)
        alloc_usd     = max_pos_value * weights[i]
        size_shares   = max(1, int(alloc_usd / price)) if price > 0 else 0
        offset_pct    = _pct_offset(price, spot_price)

        rungs.append({
            "rung":                 rung_num,
            "price":                price,
            "offset_pct_from_spot": offset_pct,
            "size_shares":          size_shares,
            "weight_pct_of_position": weight_pct,
        })

    return rungs


def build_exit_ladder(
    req:           StrategyRequest,
    spot_price:    float,
    atr_val:       Optional[float],
    entry_rungs:   List[Dict[str, Any]],
    resistance:    List[float],
    support:       List[float],
) -> List[Dict[str, Any]]:
    """
    Build a take-profit ladder.

    Long  → sell-to-close above spot, anchored to resistance levels or ATR multiples.
    Short → buy-to-cover below spot, anchored to support levels or ATR multiples.
    """
    n   = req.execution.ladder_rungs
    atr = atr_val or spot_price * 0.01
    total_shares = sum(r["size_shares"] for r in entry_rungs)

    # Build target prices using resistance / support or ATR multiples
    if req.side == "long":
        anchors = sorted(r for r in resistance if r > spot_price)
    else:
        anchors = sorted((s for s in support if s < spot_price), reverse=True)

    targets: List[float] = []
    for i in range(1, n + 1):
        if i <= len(anchors):
            targets.append(anchors[i - 1])
        else:
            if req.side == "long":
                targets.append(round(spot_price + atr * i * 1.5, 4))
            else:
                targets.append(round(spot_price - atr * i * 1.5, 4))

    # Distribute shares evenly across exit rungs
    share_per_rung = [total_shares // n] * n
    remainder = total_shares - sum(share_per_rung)
    share_per_rung[-1] += remainder   # last rung gets the dust

    rungs: List[Dict[str, Any]] = []
    for i, price in enumerate(targets):
        rungs.append({
            "rung":                 i + 1,
            "price":                round(price, 4),
            "offset_pct_from_spot": _pct_offset(price, spot_price),
            "size_shares":          share_per_rung[i],
        })

    return rungs


# ── Main strategy evaluator ───────────────────────────────────────────────────

def evaluate(
    req:          StrategyRequest,
    indicators:   Dict[str, Any],
    short_interest: Dict[str, Any],
    execution_mode: str = "signals_only",
) -> Dict[str, Any]:
    """
    Full strategy evaluation.

    Parameters
    ----------
    req            : validated StrategyRequest
    indicators     : dict from core.indicators.compute_all()
    short_interest : dict from OrtexClient.get_short_interest()
    execution_mode : 'signals_only' | 'paper_trade' | 'live_trade'

    Returns the complete JSON output document.
    """
    spot  = indicators["spot_price"]
    atr_v = indicators.get("atr")
    rsi_v = indicators.get("rsi")
    trend = indicators.get("trend", "neutral")

    bias  = classify_bias(trend, rsi_v, req.side)

    risk  = compute_risk_metrics(req, spot, atr_v)
    max_pos_value = risk["planned_position_value_usd"]

    entry_ladder = build_entry_ladder(req, spot, atr_v, max_pos_value)
    avg_entry    = (
        sum(r["price"] * r["size_shares"] for r in entry_ladder)
        / max(sum(r["size_shares"] for r in entry_ladder), 1)
    )
    stop = compute_stop(req, spot, atr_v, avg_entry)

    exit_ladder = build_exit_ladder(
        req, spot, atr_v, entry_ladder,
        resistance=req.levels.resistance,
        support=req.levels.support,
    )

    return {
        "ticker":    req.ticker.upper(),
        "side":      req.side,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "account": {
            "equity_usd":          req.account.equity_usd,
            "risk_per_idea_pct":   req.account.risk_per_idea_pct,
            "max_position_pct":    req.account.max_position_pct,
        },
        "market": {
            "spot_price":    spot,
            "day_high":      indicators["day_high"],
            "day_low":       indicators["day_low"],
            "volume":        indicators["volume"],
            "avg_10d_volume": indicators.get("avg_volume"),
        },
        "indicators": {
            "trend":    trend,
            "rsi":      rsi_v,
            "atr":      atr_v,
            "ema_fast": indicators.get("ema_fast"),
            "ema_slow": indicators.get("ema_slow"),
        },
        "short_interest": short_interest,
        "bias":           bias,
        "risk_metrics":   risk,
        "entry_ladder":   entry_ladder,
        "stop_loss":      stop,
        "exit_ladder":    exit_ladder,
        "execution": {
            "mode":            execution_mode,
            "can_place_orders": execution_mode != "signals_only",
        },
    }
