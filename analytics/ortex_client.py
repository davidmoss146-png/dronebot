"""
analytics/ortex_client.py
--------------------------
Ortex short-interest integration.

Two implementations:
  - OrtexClient    : live REST API (requires DRONE_BOT_ORTEX_API_KEY)
  - MockOrtexClient: realistic mock data (default when ORTEX_USE_MOCK=true)

Switch via .env:  ORTEX_USE_MOCK=true | false
"""

from __future__ import annotations

import logging
import random
from typing import Any, Dict

import requests

logger = logging.getLogger(__name__)

# ── Data model ────────────────────────────────────────────────────────────────

def _empty_si() -> Dict[str, Any]:
    return {
        "short_interest_pct_float": None,
        "days_to_cover":            None,
        "short_interest_shares":    None,
        "cost_to_borrow_avg_pct":   None,
        "utilisation_pct":          None,
        "on_loan_pct_float":        None,
        "source":                   "ortex",
        "available":                False,
    }


# ── Live client ───────────────────────────────────────────────────────────────

class OrtexClient:
    """
    Live Ortex REST client.

    Ortex API base: https://api.ortex.com  (subject to your subscription tier)
    Auth: Bearer token via Authorization header.

    NOTE: Ortex's endpoint paths may vary by subscription.
    Adjust _BASE_URL and _ENDPOINT if your contract uses a different path.
    """

    _BASE_URL = "https://api.ortex.com/v1"
    _ENDPOINT = "/short-interest/{ticker}"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key
        self._session = requests.Session()
        self._session.headers.update({
            "Authorization": f"Bearer {api_key}",
            "Accept":        "application/json",
        })

    def get_short_interest(self, ticker: str) -> Dict[str, Any]:
        """
        Fetch short-interest data for *ticker* from Ortex.

        Returns a dict matching the shared schema.
        Falls back to empty_si() on any error.
        """
        url = self._BASE_URL + self._ENDPOINT.format(ticker=ticker.upper())
        try:
            resp = self._session.get(url, timeout=10)
            resp.raise_for_status()
            data = resp.json()

            return {
                "short_interest_pct_float": _safe_float(data, "shortInterestPctFloat"),
                "days_to_cover":            _safe_float(data, "daysToCover"),
                "short_interest_shares":    _safe_int(data,   "shortInterestShares"),
                "cost_to_borrow_avg_pct":   _safe_float(data, "costToBorrowAvgPct"),
                "utilisation_pct":          _safe_float(data, "utilisationPct"),
                "on_loan_pct_float":        _safe_float(data, "onLoanPctFloat"),
                "source":                   "ortex",
                "available":                True,
            }
        except requests.HTTPError as exc:
            logger.warning("Ortex HTTP error for %s: %s", ticker, exc)
        except Exception as exc:
            logger.warning("Ortex fetch failed for %s: %s", ticker, exc)

        return _empty_si()

    def merge_into_context(
        self, context: Dict[str, Any], ticker: str
    ) -> Dict[str, Any]:
        """Fetch SI data and inject it into *context* under key 'short_interest'."""
        context["short_interest"] = self.get_short_interest(ticker)
        return context


# ── Mock client ───────────────────────────────────────────────────────────────

# Realistic short-interest profiles per ticker
_MOCK_PROFILES: Dict[str, Dict[str, Any]] = {
    "RCAT": {
        "short_interest_pct_float": 18.5,
        "days_to_cover":            3.2,
        "short_interest_shares":    4_200_000,
        "cost_to_borrow_avg_pct":   12.3,
        "utilisation_pct":          82.0,
        "on_loan_pct_float":        17.1,
    },
    "ONDS": {
        "short_interest_pct_float": 9.7,
        "days_to_cover":            2.1,
        "short_interest_shares":    1_800_000,
        "cost_to_borrow_avg_pct":   6.4,
        "utilisation_pct":          61.0,
        "on_loan_pct_float":        9.2,
    },
    "AVAV": {
        "short_interest_pct_float": 5.3,
        "days_to_cover":            1.8,
        "short_interest_shares":    980_000,
        "cost_to_borrow_avg_pct":   0.35,
        "utilisation_pct":          38.0,
        "on_loan_pct_float":        5.1,
    },
    "KTOS": {
        "short_interest_pct_float": 7.1,
        "days_to_cover":            2.5,
        "short_interest_shares":    3_100_000,
        "cost_to_borrow_avg_pct":   0.55,
        "utilisation_pct":          44.0,
        "on_loan_pct_float":        6.8,
    },
}

# Generic fallback for unknown tickers
_DEFAULT_MOCK = {
    "short_interest_pct_float": 8.0,
    "days_to_cover":            2.0,
    "short_interest_shares":    500_000,
    "cost_to_borrow_avg_pct":   2.0,
    "utilisation_pct":          50.0,
    "on_loan_pct_float":        7.5,
}


class MockOrtexClient:
    """
    Mock Ortex client returning realistic static data with small random noise.
    Use when ORTEX_USE_MOCK=true or when no Ortex API key is available.
    """

    def get_short_interest(self, ticker: str) -> Dict[str, Any]:
        profile = _MOCK_PROFILES.get(ticker.upper(), _DEFAULT_MOCK).copy()

        # Add ±5 % noise so repeated calls feel live
        def _jitter(val: float, spread: float = 0.05) -> float:
            return round(val * (1 + random.uniform(-spread, spread)), 2)

        return {
            "short_interest_pct_float": _jitter(profile["short_interest_pct_float"]),
            "days_to_cover":            _jitter(profile["days_to_cover"]),
            "short_interest_shares":    int(profile["short_interest_shares"] * (1 + random.uniform(-0.02, 0.02))),
            "cost_to_borrow_avg_pct":   _jitter(profile["cost_to_borrow_avg_pct"]),
            "utilisation_pct":          _jitter(profile["utilisation_pct"]),
            "on_loan_pct_float":        _jitter(profile["on_loan_pct_float"]),
            "source":                   "ortex_mock",
            "available":                True,
        }

    def merge_into_context(
        self, context: Dict[str, Any], ticker: str
    ) -> Dict[str, Any]:
        context["short_interest"] = self.get_short_interest(ticker)
        return context


# ── Helpers ───────────────────────────────────────────────────────────────────

def _safe_float(d: Dict, key: str) -> float | None:
    try:
        return float(d[key])
    except (KeyError, TypeError, ValueError):
        return None


def _safe_int(d: Dict, key: str) -> int | None:
    try:
        return int(d[key])
    except (KeyError, TypeError, ValueError):
        return None
