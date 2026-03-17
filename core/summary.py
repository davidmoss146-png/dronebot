"""
core/summary.py
---------------
Local (no-AI) trade summary block generator.

Produces the same ladder-table style output as the Perplexity summary,
but uses only the data already in the result JSON — no new numbers.

Used as primary output when USE_PERPLEXITY=false or as fallback when
the Perplexity API call fails.
"""

from __future__ import annotations

from typing import Any, Dict


def generate(result: Dict[str, Any]) -> str:
    """
    Build a human-readable trade summary from the result JSON.

    Returns a formatted string suitable for console output or chat display.
    """
    ticker    = result["ticker"]
    side      = result["side"].upper()
    market    = result["market"]
    ind       = result["indicators"]
    si        = result["short_interest"]
    risk      = result["risk_metrics"]
    entry_l   = result["entry_ladder"]
    exit_l    = result["exit_ladder"]
    stop      = result["stop_loss"]
    bias      = result.get("bias", "n/a").capitalize()
    trend     = ind.get("trend", "n/a").capitalize()
    exec_mode = result["execution"]["mode"]

    side_label  = side
    entry_verb  = "Buy-to-open"  if side == "LONG" else "Sell-to-open"
    exit_verb   = "Sell-to-close" if side == "LONG" else "Buy-to-cover"

    lines = []

    # ── Header ────────────────────────────────────────────────────────────────
    lines.append(f"=== TRADE SUMMARY: {ticker} ({side_label}) ===")

    # ── Market context ────────────────────────────────────────────────────────
    rsi_str = f", RSI {ind['rsi']}" if ind.get("rsi") is not None else ""
    atr_str = f", ATR {ind['atr']}" if ind.get("atr") is not None else ""
    lines.append(
        f"Bias: {bias} {trend}, spot {market['spot_price']}{rsi_str}{atr_str}."
    )

    # ── Short interest ────────────────────────────────────────────────────────
    if si.get("available"):
        si_pct  = si.get("short_interest_pct_float", "n/a")
        dtc     = si.get("days_to_cover", "n/a")
        src     = si.get("source", "ortex")
        lines.append(
            f"Short interest: {si_pct}% of float, {dtc} days to cover ({src})."
        )
    else:
        lines.append("Short interest: data unavailable.")

    lines.append("")
    lines.append("Plan:")

    # ── Position sizing ───────────────────────────────────────────────────────
    eq     = result["account"]["equity_usd"]
    risk_p = result["account"]["risk_per_idea_pct"]
    max_p  = result["account"]["max_position_pct"]
    lines.append(
        f"- Target position ≈ {_fmt_usd(risk['planned_position_value_usd'])} "
        f"(max {max_p}% of equity), risking ≈ {risk_p}% "
        f"(~{_fmt_usd(risk['max_dollar_risk'])})."
    )

    # ── Entry ladder ──────────────────────────────────────────────────────────
    lines.append(f"- {entry_verb} ladder (price and % vs spot):")
    for r in entry_l:
        sign = "+" if r["offset_pct_from_spot"] >= 0 else ""
        lines.append(
            f"  • R{r['rung']}: {r['price']} "
            f"({sign}{r['offset_pct_from_spot']}%), "
            f"{r['size_shares']:,} sh ({r['weight_pct_of_position']}%)"
        )

    # ── Stop loss ─────────────────────────────────────────────────────────────
    stop_sign = "+" if stop["distance_pct_from_avg_entry"] >= 0 else ""
    lines.append(
        f"- Stop loss: {stop['price']} "
        f"(~{stop_sign}{stop['distance_pct_from_avg_entry']}% vs avg entry), "
        f"{stop['rationale']}."
    )

    # ── Exit ladder ───────────────────────────────────────────────────────────
    lines.append(f"- {exit_verb} targets:")
    for r in exit_l:
        sign = "+" if r["offset_pct_from_spot"] >= 0 else ""
        lines.append(
            f"  • {r['price']} ({sign}{r['offset_pct_from_spot']}%), "
            f"{r['size_shares']:,} sh"
        )

    # ── Notes ─────────────────────────────────────────────────────────────────
    lines.append("")
    lines.append("Notes:")
    rsi_val = ind.get("rsi")
    if side == "LONG":
        if rsi_val is not None:
            lines.append(
                f"- Avoid new adds if RSI > 75 on key timeframes "
                f"(current: {rsi_val})."
            )
        lines.append(
            "- Consider tightening stop to breakeven after first TP rung fills."
        )
        if si.get("short_interest_pct_float") and si["short_interest_pct_float"] > 15:
            lines.append(
                f"- Short squeeze potential: SI is {si['short_interest_pct_float']}% "
                f"of float with {si.get('days_to_cover')} DTC."
            )
    else:  # SHORT
        if rsi_val is not None:
            lines.append(
                f"- Avoid new adds if RSI < 25 on key timeframes "
                f"(current: {rsi_val})."
            )
        lines.append(
            "- Cover partial on first TP rung; trail stop on remainder."
        )
        if si.get("cost_to_borrow_avg_pct") and si["cost_to_borrow_avg_pct"] > 20:
            lines.append(
                f"- High borrow cost: {si['cost_to_borrow_avg_pct']}% CTB — "
                "factor into hold duration."
            )

    lines.append(f"- Execution mode: {exec_mode}.")

    return "\n".join(lines)


def _fmt_usd(value: float) -> str:
    """Format a dollar amount with commas and no decimals if >= 1000."""
    if value >= 1000:
        return f"${value:,.0f}"
    return f"${value:.2f}"
