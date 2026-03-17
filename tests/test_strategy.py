"""
tests/test_strategy.py
-----------------------
Unit tests for core/strategy.py — bias, stop, and ladder logic.
Validates that all rungs include real prices AND pct offsets.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from core.strategy import (
    classify_bias,
    compute_risk_metrics,
    compute_stop,
    build_entry_ladder,
    build_exit_ladder,
    evaluate,
)
from core.schemas import StrategyRequest


# ── Fixtures ──────────────────────────────────────────────────────────────────

def make_request(side="long", equity=200_000, rungs=4, invalidation=0.90):
    return StrategyRequest.model_validate({
        "ticker": "RCAT",
        "timeframe": "5m",
        "side": side,
        "account": {
            "equity_usd":       equity,
            "risk_per_idea_pct": 1.0,
            "max_position_pct":  10.0,
        },
        "thesis": {
            "direction":          side,
            "play_type":          "breakout",
            "time_horizon":       "1-3 days",
            "invalidation_level": invalidation,
            "allow_overnight":    True,
        },
        "levels": {
            "support":    [0.88, 0.90],
            "resistance": [1.05, 1.10, 1.18],
        },
        "indicator_config": {"rsi_period": 14, "atr_period": 14, "ma_fast": 9, "ma_slow": 20},
        "execution": {"use_ladders": True, "ladder_rungs": rungs, "max_slippage_pct": 0.3},
    })


def make_indicators(spot=1.02, rsi_val=63.4, atr_val=0.07, trend="uptrend"):
    return {
        "trend":        trend,
        "rsi":          rsi_val,
        "atr":          atr_val,
        "ema_fast":     1.01,
        "ema_slow":     0.98,
        "sma_fast":     1.005,
        "sma_slow":     0.975,
        "avg_volume":   3_120_000.0,
        "volume_ratio": 1.47,
        "day_high":     1.07,
        "day_low":      0.96,
        "spot_price":   spot,
        "volume":       4_583_200,
    }


MOCK_SI = {
    "short_interest_pct_float": 18.5,
    "days_to_cover":            3.2,
    "short_interest_shares":    4_200_000,
    "cost_to_borrow_avg_pct":   12.3,
    "utilisation_pct":          82.0,
    "on_loan_pct_float":        17.1,
    "source":                   "ortex_mock",
    "available":                True,
}


# ── Bias ──────────────────────────────────────────────────────────────────────

class TestClassifyBias:
    def test_long_uptrend_normal_rsi(self):
        assert classify_bias("uptrend", 63.4, "long") == "bullish"

    def test_long_overbought(self):
        assert classify_bias("uptrend", 82.0, "long") == "caution"

    def test_long_downtrend(self):
        assert classify_bias("downtrend", 55.0, "long") == "caution"

    def test_short_downtrend_normal_rsi(self):
        assert classify_bias("downtrend", 38.0, "short") == "bearish"

    def test_short_oversold(self):
        assert classify_bias("downtrend", 18.0, "short") == "caution"

    def test_neutral_trend(self):
        assert classify_bias("neutral", 50.0, "long") == "neutral"


# ── Risk metrics ──────────────────────────────────────────────────────────────

class TestRiskMetrics:
    def test_dollar_risk(self):
        req    = make_request(equity=200_000)
        result = compute_risk_metrics(req, 1.02, 0.07)
        assert result["max_dollar_risk"] == 2_000.0          # 1% of 200k

    def test_max_position_value(self):
        req    = make_request(equity=200_000)
        result = compute_risk_metrics(req, 1.02, 0.07)
        assert result["planned_position_value_usd"] == 20_000.0  # 10% of 200k


# ── Stop loss ─────────────────────────────────────────────────────────────────

class TestComputeStop:
    def test_long_stop_below_entry(self):
        req    = make_request(side="long", invalidation=0.92)
        stop   = compute_stop(req, 1.02, 0.07, avg_entry=1.02)
        assert stop["price"] < 1.02

    def test_long_distance_pct_negative(self):
        req    = make_request(side="long", invalidation=0.90)
        stop   = compute_stop(req, 1.02, 0.07, avg_entry=1.02)
        assert stop["distance_pct_from_avg_entry"] < 0

    def test_short_stop_above_entry(self):
        req    = make_request(side="short", invalidation=1.20)
        stop   = compute_stop(req, 1.02, 0.07, avg_entry=1.02)
        assert stop["price"] > 1.02

    def test_short_distance_pct_positive(self):
        req    = make_request(side="short", invalidation=1.20)
        stop   = compute_stop(req, 1.02, 0.07, avg_entry=1.02)
        assert stop["distance_pct_from_avg_entry"] > 0


# ── Entry ladder ──────────────────────────────────────────────────────────────

class TestEntryLadder:
    def test_correct_rung_count(self):
        req    = make_request(rungs=4)
        ladder = build_entry_ladder(req, 1.02, 0.07, 20_000.0)
        assert len(ladder) == 4

    def test_long_entries_at_or_below_spot(self):
        req    = make_request(side="long", rungs=4)
        ladder = build_entry_ladder(req, 1.02, 0.07, 20_000.0)
        for rung in ladder:
            assert rung["price"] <= 1.02 + 1e-6

    def test_short_entries_at_or_above_spot(self):
        req    = make_request(side="short", rungs=4)
        ladder = build_entry_ladder(req, 1.02, 0.07, 20_000.0)
        for rung in ladder:
            assert rung["price"] >= 1.02 - 1e-6

    def test_weights_sum_to_100(self):
        req    = make_request(rungs=4)
        ladder = build_entry_ladder(req, 1.02, 0.07, 20_000.0)
        total  = sum(r["weight_pct_of_position"] for r in ladder)
        assert total == pytest.approx(100.0, abs=1.0)

    def test_pct_offset_field_present_and_correct(self):
        spot   = 1.02
        req    = make_request(rungs=3)
        ladder = build_entry_ladder(req, spot, 0.07, 20_000.0)
        for rung in ladder:
            expected_pct = round((rung["price"] - spot) / spot * 100, 2)
            assert rung["offset_pct_from_spot"] == pytest.approx(expected_pct, abs=0.02)

    def test_size_shares_positive(self):
        req    = make_request(rungs=4)
        ladder = build_entry_ladder(req, 1.02, 0.07, 20_000.0)
        for rung in ladder:
            assert rung["size_shares"] > 0


# ── Exit ladder ───────────────────────────────────────────────────────────────

class TestExitLadder:
    def test_correct_rung_count(self):
        req    = make_request(rungs=3)
        entry  = build_entry_ladder(req, 1.02, 0.07, 20_000.0)
        exit_l = build_exit_ladder(req, 1.02, 0.07, entry,
                                   resistance=[1.05, 1.10, 1.18],
                                   support=[0.88, 0.90])
        assert len(exit_l) == 3

    def test_long_exits_above_spot(self):
        req    = make_request(side="long", rungs=3)
        entry  = build_entry_ladder(req, 1.02, 0.07, 20_000.0)
        exit_l = build_exit_ladder(req, 1.02, 0.07, entry,
                                   resistance=[1.05, 1.10, 1.18],
                                   support=[])
        for rung in exit_l:
            assert rung["price"] > 1.02

    def test_short_exits_below_spot(self):
        req    = make_request(side="short", rungs=3, invalidation=1.20)
        entry  = build_entry_ladder(req, 1.02, 0.07, 20_000.0)
        exit_l = build_exit_ladder(req, 1.02, 0.07, entry,
                                   resistance=[],
                                   support=[0.88, 0.82, 0.75])
        for rung in exit_l:
            assert rung["price"] < 1.02

    def test_exit_offset_pct_field_present(self):
        spot   = 1.02
        req    = make_request(rungs=3)
        entry  = build_entry_ladder(req, spot, 0.07, 20_000.0)
        exit_l = build_exit_ladder(req, spot, 0.07, entry,
                                   resistance=[1.05, 1.10, 1.18],
                                   support=[])
        for rung in exit_l:
            assert "offset_pct_from_spot" in rung


# ── Full evaluate pipeline ────────────────────────────────────────────────────

class TestEvaluate:
    def test_output_keys(self):
        req    = make_request()
        ind    = make_indicators()
        result = evaluate(req, ind, MOCK_SI, "signals_only")
        for key in ("ticker", "side", "timestamp", "account", "market",
                    "indicators", "short_interest", "bias", "risk_metrics",
                    "entry_ladder", "stop_loss", "exit_ladder", "execution"):
            assert key in result, f"Missing key: {key}"

    def test_execution_mode_signals_only(self):
        req    = make_request()
        result = evaluate(req, make_indicators(), MOCK_SI, "signals_only")
        assert result["execution"]["mode"] == "signals_only"
        assert result["execution"]["can_place_orders"] is False

    def test_ticker_uppercase(self):
        req    = make_request()
        result = evaluate(req, make_indicators(), MOCK_SI, "signals_only")
        assert result["ticker"] == "RCAT"
