# DroneBot — Drone/Defense Trading Assistant

A production-ready Python trading assistant for drone and defense equities (RCAT, ONDS, AVAV, KTOS, …).

Features:
- Live market data via Alpaca (bars, quotes)
- Short-interest data via Ortex (live or realistic mock)
- RSI, ATR, EMA/SMA, volume analytics
- Long and short ladder generation (entry + exit) with real prices and % offsets
- Perplexity AI trade summary (optional, asked before each run)
- Optional Grok news sentiment
- Chat-style web UI running locally on `localhost:5000`
- CLI pipeline (`run/run_strategy.py`)
- Execution-mode guard: `signals_only` → `paper_trade` → `live_trade`

---

## 1. Setup

### Clone / unzip the project

```bash
cd dronebot
```

### Create and activate a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
```

### Install dependencies

```bash
pip install -r requirements.txt
```

### Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and fill in your keys:

| Variable | Required | Description |
|---|---|---|
| `DRONE_BOT_ALPACA_API_KEY` | Yes | Alpaca API key |
| `DRONE_BOT_ALPACA_SECRET_KEY` | Yes | Alpaca secret key |
| `DRONE_BOT_ALPACA_BASE_URL` | No | Default: paper endpoint |
| `DRONE_BOT_ORTEX_API_KEY` | No | Only needed if `ORTEX_USE_MOCK=false` |
| `DRONE_BOT_PERPLEXITY_API_KEY` | No | Required if `USE_PERPLEXITY=true` |
| `DRONE_BOT_GROK_API_KEY` | No | Required if `USE_GROK=true` |
| `ORTEX_USE_MOCK` | No | `true` (default) — use realistic mock SI data |
| `USE_PERPLEXITY` | No | `true` (default) — enable AI summaries |
| `USE_GROK` | No | `false` (default) |
| `EXECUTION_MODE` | No | `signals_only` (default) |

---

## 2. Run the Chat Web UI (recommended)

```bash
python web/app.py
```

Open [http://localhost:5000](http://localhost:5000) in your browser.

- Use the quick form in the left sidebar
- Or type naturally: `"Analyze RCAT long 5m"`
- Or paste a full strategy JSON directly into the chat input
- Toggle "Use Perplexity AI" to get an AI-generated summary

---

## 3. Run via CLI

```bash
python run/run_strategy.py --input examples/rcat_long.json
```

With AI summary:

```bash
python run/run_strategy.py --input examples/rcat_long.json --ai
```

Read from stdin:

```bash
cat examples/rcat_long.json | python run/run_strategy.py
```

---

## 4. Example strategy JSON input

```json
{
  "ticker": "RCAT",
  "timeframe": "5m",
  "side": "long",
  "account": {
    "equity_usd": 200000,
    "risk_per_idea_pct": 1.0,
    "max_position_pct": 10.0
  },
  "thesis": {
    "direction": "long",
    "play_type": "breakout",
    "time_horizon": "1-3 days",
    "invalidation_level": 0.92,
    "allow_overnight": true
  },
  "levels": {
    "support": [0.88, 0.90],
    "resistance": [1.05, 1.10, 1.18]
  },
  "indicator_config": {
    "rsi_period": 14,
    "atr_period": 14,
    "ma_fast": 9,
    "ma_slow": 20
  },
  "execution": {
    "use_ladders": true,
    "ladder_rungs": 4,
    "max_slippage_pct": 0.3
  }
}
```

---

## 5. Example summary output

```
=== TRADE SUMMARY: RCAT (LONG) ===
Bias: Bullish Uptrend, spot 1.02, RSI 63.4, ATR 0.07.
Short interest: 18.5% of float, 3.2 days to cover (ortex_mock).

Plan:
- Target position ≈ $20,000 (max 10.0% of equity), risking ≈ 1.0% (~$2,000).
- Buy-to-open ladder (price and % vs spot):
  • R1: 1.02 (+0.0%), 2,450 sh (22.0%)
  • R2: 1.0148 (-0.51%), 2,744 sh (24.6%)
  • R3: 1.0095 (-1.03%), 3,039 sh (27.3%)
  • R4: 1.0043 (-1.54%), 3,332 sh (29.9%)
- Stop loss: 0.915 (~-10.51% vs avg entry), max(invalidation_level, 1.5 × ATR below avg entry).
- Sell-to-close targets:
  • 1.05 (+2.94%), 2,891 sh
  • 1.1 (+7.84%), 2,891 sh
  • 1.18 (+15.69%), 2,891 sh
  • 1.1550 (+13.24%), 2,893 sh

Notes:
- Avoid new adds if RSI > 75 on key timeframes (current: 63.4).
- Consider tightening stop to breakeven after first TP rung fills.
- Short squeeze potential: SI is 18.5% of float with 3.2 DTC.
- Execution mode: signals_only.
```

---

## 6. Run tests

```bash
pytest tests/ -v
```

---

## 7. Project structure

```
dronebot/
├── config/
│   └── secrets.py          # env loading, client helpers
├── core/
│   ├── indicators.py       # RSI, ATR, EMA/SMA, volume
│   ├── strategy.py         # bias, ladders, stop, evaluate()
│   ├── schemas.py          # Pydantic StrategyRequest
│   └── summary.py          # local summary generator
├── brokers/
│   ├── base_client.py      # abstract broker interface
│   └── alpaca_client.py    # Alpaca implementation
├── analytics/
│   └── ortex_client.py     # Ortex live + mock
├── ai/
│   ├── perplexity_client.py
│   └── grok_client.py
├── run/
│   └── run_strategy.py     # CLI entry point
├── web/
│   ├── app.py              # Flask server
│   ├── templates/index.html
│   └── static/
│       ├── css/style.css
│       └── js/app.js
├── tests/
│   ├── test_indicators.py
│   └── test_strategy.py
├── .env.example
├── requirements.txt
└── README.md
```

---

## 8. Switching to live trading

1. Set `EXECUTION_MODE=live_trade` in `.env`
2. Set `DRONE_BOT_ALPACA_BASE_URL=https://api.alpaca.markets`
3. Ensure your Alpaca account is funded and approved for the securities you want to trade

**Warning:** live_trade mode sends real orders. Use paper_trade to test execution first.

---

## 9. Adding Ortex live data

1. Set `ORTEX_USE_MOCK=false` in `.env`
2. Set `DRONE_BOT_ORTEX_API_KEY=your_key`
3. If Ortex changes their endpoint path, update `_BASE_URL` and `_ENDPOINT` in `analytics/ortex_client.py`
