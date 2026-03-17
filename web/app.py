"""
web/app.py
----------
Flask web server powering the DroneBot chat UI.

Endpoints:
  GET  /                    – serve the chat UI
  POST /api/analyze         – run strategy pipeline, return JSON + summary
  GET  /api/health          – health check
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

from flask import Flask, jsonify, render_template, request
from flask_cors import CORS

# Make sure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.schemas    import StrategyRequest
from core.indicators import compute_all
from core.strategy   import evaluate
from core            import summary as local_summary
from config.secrets  import (
    get_alpaca_api_key,
    get_alpaca_secret_key,
    get_alpaca_base_url,
    get_ortex_client,
    get_execution_mode,
    use_perplexity,
    get_perplexity_client,
    use_grok,
    get_grok_client,
)
from brokers.alpaca_client import AlpacaClient

app    = Flask(__name__, template_folder="templates", static_folder="static")
CORS(app)
logger = logging.getLogger("web.app")
logging.basicConfig(level=logging.INFO)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health")
def health():
    return jsonify({"status": "ok", "mode": get_execution_mode()})


@app.route("/api/analyze", methods=["POST"])
def analyze():
    """
    Accept a StrategyRequest JSON body, run the pipeline,
    return { result: {...}, summary: "..." }.

    Optional query param: ?ai=true  to call Perplexity.
    """
    try:
        data = request.get_json(force=True)
        if not data:
            return jsonify({"error": "Empty or invalid JSON body."}), 400

        req = StrategyRequest.model_validate(data)
    except Exception as exc:
        return jsonify({"error": f"Invalid strategy request: {exc}"}), 422

    ask_ai = request.args.get("ai", "false").lower() in ("1", "true", "yes")

    try:
        exec_mode = get_execution_mode()
        paper     = get_alpaca_base_url() != "https://api.alpaca.markets"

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
            return jsonify({"error": f"No market data returned for {req.ticker}."}), 502

        indicators = compute_all(
            bars,
            rsi_period=req.indicator_config.rsi_period,
            atr_period=req.indicator_config.atr_period,
            ma_fast=req.indicator_config.ma_fast,
            ma_slow=req.indicator_config.ma_slow,
        )

        ortex = get_ortex_client()
        si    = ortex.get_short_interest(req.ticker)

        result = evaluate(req, indicators, si, exec_mode)

        # Summary
        summary_text = ""
        if ask_ai and use_perplexity():
            try:
                pclient      = get_perplexity_client()
                summary_text = pclient.generate_summary(result)
            except Exception as exc:
                logger.warning("Perplexity failed: %s", exc)

        if not summary_text:
            summary_text = local_summary.generate(result)

        # Optional Grok sentiment
        grok_data = None
        if use_grok():
            try:
                grok_data = get_grok_client().get_sentiment(req.ticker)
            except Exception:
                pass

        return jsonify({
            "result":         result,
            "summary":        summary_text,
            "grok_sentiment": grok_data,
        })

    except Exception as exc:
        logger.exception("Pipeline error")
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    import os
    port = int(os.environ.get("PORT", 5000))
    # Debug mode off in production (Railway sets PORT)
    debug = port == 5000
    app.run(debug=debug, host="0.0.0.0", port=port)
