"""
config/secrets.py
-----------------
Load and validate environment variables from .env.
Provides typed helpers to construct API clients.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# Load .env from project root (one level up from config/)
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=_ENV_PATH, override=False)


# ── Alpaca ────────────────────────────────────────────────────────────────────

def get_alpaca_api_key() -> str:
    return _require("DRONE_BOT_ALPACA_API_KEY")


def get_alpaca_secret_key() -> str:
    return _require("DRONE_BOT_ALPACA_SECRET_KEY")


def get_alpaca_base_url() -> str:
    return os.getenv(
        "DRONE_BOT_ALPACA_BASE_URL",
        "https://paper-api.alpaca.markets",
    )


def get_alpaca_client():
    """Return a configured alpaca-py REST client."""
    from alpaca.trading.client import TradingClient
    return TradingClient(
        api_key=get_alpaca_api_key(),
        secret_key=get_alpaca_secret_key(),
        paper=(get_alpaca_base_url() != "https://api.alpaca.markets"),
    )


def get_alpaca_data_client():
    """Return a configured alpaca-py historical data client."""
    from alpaca.data.historical import StockHistoricalDataClient
    return StockHistoricalDataClient(
        api_key=get_alpaca_api_key(),
        secret_key=get_alpaca_secret_key(),
    )


# ── Ortex ─────────────────────────────────────────────────────────────────────

def get_ortex_api_key() -> Optional[str]:
    """Ortex key is optional; returns None if not set."""
    return os.getenv("DRONE_BOT_ORTEX_API_KEY")


def ortex_use_mock() -> bool:
    return os.getenv("ORTEX_USE_MOCK", "true").lower() in ("1", "true", "yes")


def get_ortex_client():
    """Return an OrtexClient (live or mock based on ORTEX_USE_MOCK flag)."""
    from analytics.ortex_client import OrtexClient, MockOrtexClient
    if ortex_use_mock():
        return MockOrtexClient()
    key = get_ortex_api_key()
    if not key:
        raise EnvironmentError(
            "DRONE_BOT_ORTEX_API_KEY is not set and ORTEX_USE_MOCK is false."
        )
    return OrtexClient(api_key=key)


# ── Perplexity ────────────────────────────────────────────────────────────────

def get_perplexity_api_key() -> Optional[str]:
    return os.getenv("DRONE_BOT_PERPLEXITY_API_KEY")


def use_perplexity() -> bool:
    return os.getenv("USE_PERPLEXITY", "true").lower() in ("1", "true", "yes")


def get_perplexity_client():
    """Return a PerplexityClient."""
    from ai.perplexity_client import PerplexityClient
    key = get_perplexity_api_key()
    if not key:
        raise EnvironmentError("DRONE_BOT_PERPLEXITY_API_KEY is not set.")
    return PerplexityClient(api_key=key)


# ── Grok ──────────────────────────────────────────────────────────────────────

def get_grok_api_key() -> Optional[str]:
    return os.getenv("DRONE_BOT_GROK_API_KEY")


def use_grok() -> bool:
    return os.getenv("USE_GROK", "false").lower() in ("1", "true", "yes")


def get_grok_client():
    """Return a GrokClient (only when USE_GROK=true)."""
    from ai.grok_client import GrokClient
    key = get_grok_api_key()
    if not key:
        raise EnvironmentError("DRONE_BOT_GROK_API_KEY is not set.")
    return GrokClient(api_key=key)


# ── Execution mode ────────────────────────────────────────────────────────────

def get_execution_mode() -> str:
    """Returns one of: signals_only | paper_trade | live_trade."""
    mode = os.getenv("EXECUTION_MODE", "signals_only").lower()
    valid = {"signals_only", "paper_trade", "live_trade"}
    if mode not in valid:
        raise ValueError(f"EXECUTION_MODE must be one of {valid}, got: {mode!r}")
    return mode


# ── Internal helper ───────────────────────────────────────────────────────────

def _require(key: str) -> str:
    val = os.getenv(key)
    if not val:
        raise EnvironmentError(
            f"Required environment variable '{key}' is not set. "
            "Copy .env.example to .env and fill in your keys."
        )
    return val
