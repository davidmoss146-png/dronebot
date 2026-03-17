"""
run/run_strategy.py
-------------------
CLI entry point.

Usage:
    python run/run_strategy.py --input examples/rcat_long.json
    cat examples/rcat_long.json | python run/run_strategy.py

Pipeline:
  1. Load + validate strategy JSON via Pydantic StrategyRequest
  2. Fetch historical bars from Alpaca
  3. Compute indicators
  4. Fetch short-interest from Ortex (live or mock)
  5. Run strategy engine → result JSON
  6. Optionally call Perplexity for AI summary (asks user first)
  7. Print pretty JSON + summary block
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

# ── Make sure project root is on sys.path ─────────────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config.secrets import (
    get_alpaca_client,
    get_alpaca_data_client,
    get_alpaca_base_url,
    get_alpaca_api_key,
    get_alpaca_secret_key,
    get_ortex_client,
    get_execution_mode,
    use_perplexity,
    get_perplexity_client,
    use_grok,
    get_grok_client,
)
from brokers.alpaca_client import AlpacaClient
from core.schemas    import StrategyRequest
from core.indicators import compute_all
from core.strategy   import evaluate
from core import summary as local_summary

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)
logger = logging.getLogger("run_strategy")


def run(req: StrategyRequest, ask_ai: bool = False) -> dict:
    """
    Execute the full strategy pipeline and return the result dict.
    Also returns the summary string as result['_summary'].
    """
    exec_mode = get_execution_mode()
    paper     = get_alpaca_base_url() != "https://api.alpaca.markets"

    # ── Step 1: Alpaca data ───────────────────────────────────────────────────
    logger.info("Fetching bars for %s (%s)…", req.ticker, req.timeframe)
    broker = AlpacaClient(
        api_key=get_alpaca_api_key(),
        secret_key=get_alpaca_secret_key(),
        paper=paper,
        execution_mode=exec_mode,
    )
    bars = broker.get_historical_bars(
        ticker=req.ticker,
        timeframe=req.timeframe,
    )
    if not bars:
        raise RuntimeError(f"No bars returned for {req.ticker} on {req.timeframe}.")

    # ── Step 2: Indicators ────────────────────────────────────────────────────
    logger.info("Computing indicators…")
    indicators = compute_all(
        bars,
        rsi_period=req.indicator_config.rsi_period,
        atr_period=req.indicator_config.atr_period,
        ma_fast=req.indicator_config.ma_fast,
        ma_slow=req.indicator_config.ma_slow,
    )

    # ── Step 3: Short-interest ────────────────────────────────────────────────
    logger.info("Fetching short-interest for %s…", req.ticker)
    ortex = get_ortex_client()
    si    = ortex.get_short_interest(req.ticker)

    # ── Step 4: Strategy evaluation ───────────────────────────────────────────
    logger.info("Evaluating strategy…")
    result = evaluate(req, indicators, si, exec_mode)

    # ── Step 5: Summary generation ────────────────────────────────────────────
    summary_text = ""

    if ask_ai and use_perplexity():
        try:
            pclient      = get_perplexity_client()
            summary_text = pclient.generate_summary(result)
        except Exception as exc:
            logger.warning("Perplexity unavailable (%s). Using local summary.", exc)

    if not summary_text:
        summary_text = local_summary.generate(result)

    # Optionally attach Grok sentiment (kept separate, not in core JSON)
    if use_grok():
        try:
            grok     = get_grok_client()
            sentiment = grok.get_sentiment(req.ticker)
            result["_grok_sentiment"] = sentiment
        except Exception as exc:
            logger.warning("Grok unavailable: %s", exc)

    result["_summary"] = summary_text
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="DroneBot strategy evaluator — signals only mode."
    )
    parser.add_argument(
        "--input", "-i",
        type=str,
        default=None,
        help="Path to strategy JSON file (omit to read from stdin)",
    )
    parser.add_argument(
        "--ai",
        action="store_true",
        default=False,
        help="Call Perplexity AI to generate the summary block",
    )
    args = parser.parse_args()

    # Read JSON
    if args.input:
        raw = Path(args.input).read_text()
    else:
        raw = sys.stdin.read()

    data = json.loads(raw)
    req  = StrategyRequest.model_validate(data)

    # If --ai not passed, ask interactively
    ask_ai = args.ai
    if not ask_ai and sys.stdin.isatty():
        ans = input("Use Perplexity AI for the summary? [y/N]: ").strip().lower()
        ask_ai = ans in ("y", "yes")

    result = run(req, ask_ai=ask_ai)

    # Pull out internal-only keys before printing
    summary_text = result.pop("_summary", "")
    result.pop("_grok_sentiment", None)

    print(json.dumps(result, indent=2))
    print()
    print(summary_text)


if __name__ == "__main__":
    main()
