"""
ai/grok_client.py
-----------------
Optional Grok (xAI) integration for web/news sentiment.

Only used when USE_GROK=true in .env.
Results are clearly separated from the main Perplexity output
and must NOT be mixed into the primary JSON result.

Uses the OpenAI-compatible xAI API endpoint.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from openai import OpenAI

logger = logging.getLogger(__name__)

_BASE_URL = "https://api.x.ai/v1"
_MODEL    = "grok-3-latest"


class GrokClient:
    """Optional Grok client for sector/ticker sentiment."""

    def __init__(self, api_key: str, model: str = _MODEL) -> None:
        self._client = OpenAI(api_key=api_key, base_url=_BASE_URL)
        self._model  = model

    def get_sentiment(self, ticker: str, sector: str = "drone defense") -> Dict[str, Any]:
        """
        Ask Grok for recent news sentiment on *ticker* / *sector*.

        Returns a dict:
        {
            "ticker"   : str
            "sentiment": "bullish" | "bearish" | "neutral" | "mixed"
            "summary"  : str   – 2-3 sentence narrative
            "source"   : "grok"
        }

        Falls back to neutral on any failure.
        """
        prompt = (
            f"What is the current news sentiment for {ticker} in the "
            f"{sector} sector? Give me a 2–3 sentence summary and a one-word "
            f"sentiment label: bullish, bearish, neutral, or mixed."
        )

        try:
            response = self._client.chat.completions.create(
                model=self._model,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are a financial news analyst specialising in "
                            "defense, drone, and small-cap equities. Be concise and factual."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=200,
            )
            text = response.choices[0].message.content.strip()

            # Simple heuristic to extract sentiment label
            lower = text.lower()
            if "bullish" in lower:
                label = "bullish"
            elif "bearish" in lower:
                label = "bearish"
            elif "mixed" in lower:
                label = "mixed"
            else:
                label = "neutral"

            logger.info("Grok sentiment for %s: %s", ticker, label)
            return {
                "ticker":    ticker,
                "sentiment": label,
                "summary":   text,
                "source":    "grok",
            }

        except Exception as exc:
            logger.warning("Grok sentiment fetch failed for %s: %s", ticker, exc)
            return {
                "ticker":    ticker,
                "sentiment": "neutral",
                "summary":   "Grok sentiment unavailable.",
                "source":    "grok",
            }
