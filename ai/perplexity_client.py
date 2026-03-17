"""
ai/perplexity_client.py
-----------------------
Perplexity AI integration for:
  1. Generating / validating the human-readable summary block
  2. Optional narrative risk commentary
  3. Optional JSON-mode reasoning enrichment

Uses the OpenAI-compatible Perplexity API endpoint.
Model: sonar (online, grounded in real-time web search).
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

from openai import OpenAI

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.perplexity.ai"
_MODEL    = "sonar"


_SYSTEM_PROMPT = """You are DroneBot, an expert quantitative trading assistant
specialising in drone and defense equities.

You will receive a structured JSON trade plan. Your job is to produce a concise,
professional human-readable trade summary that a trader can act on immediately.

Format rules:
- Use plain text only (no markdown headers or bullet-point symbols except dashes).
- Start with "=== TRADE SUMMARY: {TICKER} ({SIDE}) ===" exactly.
- Include: bias, spot price, RSI, ATR, short-interest figures.
- Reproduce the entry and exit ladder in table style with rungs numbered.
- State the stop-loss price and distance percentage.
- Add 2-3 short "Notes" at the end (RSI caution, stop management, etc).
- For short trades use "sell-to-open" for entries and "buy-to-cover" for exits.
- Do NOT add any numbers that are not in the provided JSON.
"""


class PerplexityClient:
    """Wraps the Perplexity sonar API for summary generation."""

    def __init__(self, api_key: str, model: str = _MODEL) -> None:
        self._client = OpenAI(api_key=api_key, base_url=_BASE_URL)
        self._model  = model

    def generate_summary(self, result_json: Dict[str, Any]) -> str:
        """
        Given the strategy result JSON, return a formatted trade summary string.

        Falls back to local summary generation if the API call fails.
        """
        payload = json.dumps(result_json, indent=2)

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": _SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": (
                            "Here is the trade plan JSON. "
                            "Generate the trade summary:\n\n" + payload
                        ),
                    },
                ],
                temperature=0.2,
                max_tokens=1500,
            )
            summary = response.choices[0].message.content.strip()
            logger.info("Perplexity summary generated (%d chars)", len(summary))
            return summary

        except Exception as exc:
            logger.warning(
                "Perplexity API call failed (%s). Falling back to local summary.", exc
            )
            return ""   # caller falls back to local generator

    def generate_risk_commentary(self, result_json: Dict[str, Any]) -> str:
        """
        Optional: generate a short risk commentary paragraph.
        """
        payload = json.dumps(result_json, indent=2)
        prompt  = (
            "Given the following trade plan, write one short paragraph of narrative "
            "risk commentary for a trader. Focus on the key risks specific to this "
            "setup (short squeeze risk, low liquidity, sector catalysts, etc.).\n\n"
            + payload
        )
        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {"role": "system", "content": "You are a risk analyst for drone and defense equities."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.3,
                max_tokens=300,
            )
            return response.choices[0].message.content.strip()
        except Exception as exc:
            logger.warning("Perplexity risk commentary failed: %s", exc)
            return ""
