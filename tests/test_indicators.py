"""
tests/test_indicators.py
-------------------------
Unit tests for core/indicators.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from core.indicators import rsi, atr, ema, sma, avg_volume, volume_ratio, compute_all


def make_bars(closes, highs=None, lows=None, volumes=None):
    """Build a minimal bar list from a list of close prices."""
    n = len(closes)
    highs   = highs   or [c * 1.01 for c in closes]
    lows    = lows    or [c * 0.99 for c in closes]
    volumes = volumes or [1_000_000] * n
    return [
        {"timestamp": f"2026-01-{i+1:02d}T09:30:00Z",
         "open": closes[i], "high": highs[i], "low": lows[i],
         "close": closes[i], "volume": volumes[i]}
        for i in range(n)
    ]


# ── RSI ───────────────────────────────────────────────────────────────────────

class TestRSI:
    def test_returns_none_if_too_few_bars(self):
        bars = make_bars([1.0] * 10)
        assert rsi(bars, period=14) is None

    def test_all_gains_returns_100(self):
        # Strictly increasing prices → RSI = 100
        closes = [float(i) for i in range(1, 30)]
        bars   = make_bars(closes)
        result = rsi(bars, period=14)
        assert result == 100.0

    def test_all_losses_returns_0(self):
        closes = [float(30 - i) for i in range(30)]
        bars   = make_bars(closes)
        result = rsi(bars, period=14)
        assert result == 0.0

    def test_neutral_market_near_50(self):
        # Alternating +1 / -1 → should be close to 50
        closes = [10.0 + (1 if i % 2 == 0 else -1) * 0.1 for i in range(30)]
        bars   = make_bars(closes)
        result = rsi(bars, period=14)
        assert 40 <= result <= 60

    def test_range(self):
        import random
        random.seed(42)
        closes = [10 + random.gauss(0, 0.2) for _ in range(50)]
        bars   = make_bars(closes)
        result = rsi(bars, period=14)
        assert result is not None
        assert 0 <= result <= 100


# ── ATR ───────────────────────────────────────────────────────────────────────

class TestATR:
    def test_returns_none_if_too_few_bars(self):
        bars = make_bars([1.0] * 10)
        assert atr(bars, period=14) is None

    def test_constant_bars_returns_small_atr(self):
        # Flat price → TR = high-low = 1% of price (from make_bars default ±1%)
        bars = make_bars([1.0] * 30)
        result = atr(bars, period=14)
        assert result is not None
        # With ±1% H/L bands, ATR should be roughly 0.02 (high - low)
        assert result == pytest.approx(0.02, rel=0.05)

    def test_atr_positive(self):
        import random
        random.seed(7)
        closes = [10 + random.gauss(0, 0.3) for _ in range(40)]
        bars   = make_bars(closes)
        result = atr(bars, period=14)
        assert result is not None
        assert result > 0


# ── EMA / SMA ─────────────────────────────────────────────────────────────────

class TestMovingAverages:
    def test_ema_returns_none_if_too_few(self):
        bars = make_bars([1.0] * 5)
        assert ema(bars, period=9) is None

    def test_sma_returns_none_if_too_few(self):
        bars = make_bars([1.0] * 5)
        assert sma(bars, period=9) is None

    def test_ema_flat_equals_price(self):
        bars   = make_bars([5.0] * 30)
        result = ema(bars, period=9)
        assert result == pytest.approx(5.0, rel=1e-6)

    def test_sma_flat_equals_price(self):
        bars   = make_bars([5.0] * 30)
        result = sma(bars, period=9)
        assert result == pytest.approx(5.0, rel=1e-6)

    def test_ema_reacts_faster_than_sma(self):
        # Rising series: EMA should be closer to latest price than SMA
        # Use a longer rising series so EMA has time to pull ahead
        closes = list(range(1, 61))   # 60 bars
        bars   = make_bars([float(c) for c in closes])
        e = ema(bars, period=9)
        s = sma(bars, period=9)
        latest = float(closes[-1])
        assert abs(latest - e) <= abs(latest - s)


# ── Volume ────────────────────────────────────────────────────────────────────

class TestVolume:
    def test_avg_volume(self):
        vols = [1_000_000] * 20
        bars = make_bars([1.0] * 20, volumes=vols)
        result = avg_volume(bars, period=10)
        assert result == pytest.approx(1_000_000.0)

    def test_volume_ratio_above_average(self):
        vols = [1_000_000] * 20
        vols[-1] = 3_000_000   # last bar is 3× average
        bars = make_bars([1.0] * 20, volumes=vols)
        ratio = volume_ratio(bars, period=10)
        assert ratio == pytest.approx(3.0, rel=0.05)


# ── Compute all ───────────────────────────────────────────────────────────────

class TestComputeAll:
    def test_returns_all_keys(self):
        import random
        random.seed(1)
        closes = [1.0 + random.gauss(0, 0.02) for _ in range(100)]
        bars   = make_bars(closes)
        result = compute_all(bars)
        for key in ("trend", "rsi", "atr", "ema_fast", "ema_slow",
                    "spot_price", "day_high", "day_low", "volume"):
            assert key in result, f"Missing key: {key}"

    def test_spot_price_equals_last_close(self):
        closes = [float(i) for i in range(1, 101)]
        bars   = make_bars(closes)
        result = compute_all(bars)
        assert result["spot_price"] == pytest.approx(100.0)

    def test_raises_on_empty_bars(self):
        with pytest.raises(ValueError):
            compute_all([])
