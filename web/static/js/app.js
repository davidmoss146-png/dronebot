/* DroneBot Chat UI — app.js */

const chatMessages = document.getElementById('chatMessages');
const chatInput    = document.getElementById('chatInput');
const btnSend      = document.getElementById('btnSend');
const btnQuick     = document.getElementById('btnQuickAnalyze');
const clearBtn     = document.getElementById('clearChat');

// ── Auto-resize textarea ──────────────────────────────────────────────────────
chatInput.addEventListener('input', () => {
  chatInput.style.height = 'auto';
  chatInput.style.height = Math.min(chatInput.scrollHeight, 140) + 'px';
});

chatInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); }
});

btnSend.addEventListener('click', sendMessage);
btnQuick.addEventListener('click', runQuickAnalysis);
clearBtn.addEventListener('click', () => {
  chatMessages.innerHTML = '';
  appendBotText('Chat cleared. Ready for a new analysis.');
});

// ── Watchlist click → pre-fill quick form ─────────────────────────────────────
document.querySelectorAll('.watch-item').forEach(item => {
  item.addEventListener('click', () => {
    document.querySelectorAll('.watch-item').forEach(i => i.classList.remove('active'));
    item.classList.add('active');
    document.getElementById('qTicker').value = item.dataset.ticker;
  });
});

// ── Health check on load ──────────────────────────────────────────────────────
fetch('/api/health')
  .then(r => r.json())
  .then(d => {
    document.getElementById('modeBadge').textContent = d.mode.replace(/_/g, ' ');
  })
  .catch(() => {});

// ── Message helpers ───────────────────────────────────────────────────────────

function now() {
  return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function appendUserMessage(text) {
  const div = document.createElement('div');
  div.className = 'message user-message';
  div.innerHTML = `
    <div class="msg-avatar">U</div>
    <div class="msg-content">
      <div class="msg-text">${escHtml(text)}</div>
      <div class="msg-time">${now()}</div>
    </div>`;
  chatMessages.appendChild(div);
  scrollBottom();
  return div;
}

function appendSpinner() {
  const div = document.createElement('div');
  div.className = 'message bot-message';
  div.id = 'spinner-msg';
  div.innerHTML = `
    <div class="msg-avatar">D</div>
    <div class="msg-content">
      <div class="msg-text spinner">
        <div class="dot-pulse"><span></span><span></span><span></span></div>
        Fetching data…
      </div>
    </div>`;
  chatMessages.appendChild(div);
  scrollBottom();
  return div;
}

function removeSpinner() {
  const el = document.getElementById('spinner-msg');
  if (el) el.remove();
}

function appendBotText(text) {
  const div = document.createElement('div');
  div.className = 'message bot-message';
  div.innerHTML = `
    <div class="msg-avatar">D</div>
    <div class="msg-content">
      <div class="msg-text">${text}</div>
      <div class="msg-time">${now()}</div>
    </div>`;
  chatMessages.appendChild(div);
  scrollBottom();
}

function appendTradeCard(result, summary, jsonPayload) {
  const side        = result.side;
  const ticker      = result.ticker;
  const market      = result.market;
  const ind         = result.indicators;
  const si          = result.short_interest;
  const risk        = result.risk_metrics;
  const entry       = result.entry_ladder || [];
  const exit_l      = result.exit_ladder  || [];
  const stop        = result.stop_loss;
  const bias        = result.bias || 'neutral';

  const sideClass   = side === 'long' ? 'badge-long'  : 'badge-short';
  const biasClass   = `badge-${bias}`;

  // Pills
  const rsiPill  = ind.rsi  != null  ? `<span class="pill pill-rsi">RSI ${ind.rsi}</span>` : '';
  const atrPill  = ind.atr  != null  ? `<span class="pill pill-atr">ATR ${ind.atr}</span>` : '';
  const siPill   = si?.short_interest_pct_float != null ? `<span class="pill pill-si">SI ${si.short_interest_pct_float}%</span>` : '';
  const ctbPill  = si?.cost_to_borrow_avg_pct   != null ? `<span class="pill pill-ctb">CTB ${si.cost_to_borrow_avg_pct}%</span>` : '';

  // Entry rows
  const entryRows = entry.map(r => `
    <tr>
      <td>R${r.rung}</td>
      <td>$${r.price}</td>
      <td class="${r.offset_pct_from_spot >= 0 ? 'offset-pos' : 'offset-neg'}">${fmtPct(r.offset_pct_from_spot)}</td>
      <td>${r.size_shares.toLocaleString()}</td>
      <td>${r.weight_pct_of_position}%</td>
    </tr>`).join('');

  // Exit rows
  const exitRows = exit_l.map(r => `
    <tr>
      <td>TP${r.rung}</td>
      <td>$${r.price}</td>
      <td class="${r.offset_pct_from_spot >= 0 ? 'offset-pos' : 'offset-neg'}">${fmtPct(r.offset_pct_from_spot)}</td>
      <td>${r.size_shares.toLocaleString()}</td>
      <td>—</td>
    </tr>`).join('');

  const stopOffset = stop ? fmtPct(stop.distance_pct_from_avg_entry) : '—';

  const card = document.createElement('div');
  card.className = 'message bot-message';
  card.innerHTML = `
    <div class="msg-avatar">D</div>
    <div class="msg-content">
      <div class="trade-card">
        <div class="trade-card-header">
          <span class="tc-ticker">${ticker}</span>
          <span class="badge ${sideClass}">${side.toUpperCase()}</span>
          <span class="badge ${biasClass}">${bias}</span>
          <span style="margin-left:auto;font-size:12px;color:var(--text-dim)">
            spot $${market.spot_price}
          </span>
        </div>

        <div class="ind-pills">
          ${rsiPill}${atrPill}${siPill}${ctbPill}
          <span class="pill">${ind.trend}</span>
        </div>

        <div class="ladder-section">
          <div class="ladder-title">${side === 'long' ? 'Buy-to-open' : 'Sell-to-open'} — Entry Ladder</div>
          <table class="ladder-table">
            <thead><tr><th>Rung</th><th>Price</th><th>% vs Spot</th><th>Shares</th><th>Weight</th></tr></thead>
            <tbody>${entryRows}</tbody>
          </table>
        </div>

        <div class="stop-row">
          Stop: $${stop?.price ?? '—'} (${stopOffset} vs avg entry) — ${stop?.rationale ?? ''}
        </div>

        <div class="ladder-section">
          <div class="ladder-title">${side === 'long' ? 'Sell-to-close' : 'Buy-to-cover'} — Exit Ladder</div>
          <table class="ladder-table">
            <thead><tr><th>Rung</th><th>Price</th><th>% vs Spot</th><th>Shares</th><th>Weight</th></tr></thead>
            <tbody>${exitRows}</tbody>
          </table>
        </div>

        <div class="risk-row">
          <span>Risk $${risk.max_dollar_risk.toLocaleString()}</span>
          <span>Max pos $${risk.planned_position_value_usd.toLocaleString()}</span>
          <span>Mode: ${result.execution.mode.replace(/_/g,' ')}</span>
        </div>

        <div class="json-toggle" onclick="toggleJson(this)">▶ Show raw JSON</div>
        <div class="json-block">${escHtml(JSON.stringify(jsonPayload, null, 2))}</div>
      </div>

      ${summary ? `<pre class="summary-pre">${escHtml(summary)}</pre>` : ''}
      <div class="msg-time">${now()}</div>
    </div>`;

  chatMessages.appendChild(card);
  scrollBottom();
}

function toggleJson(el) {
  const block = el.nextElementSibling;
  const open  = block.style.display === 'block';
  block.style.display = open ? 'none' : 'block';
  el.textContent = open ? '▶ Show raw JSON' : '▼ Hide raw JSON';
}

// ── Send message (natural language or JSON) ──────────────────────────────────

function sendMessage() {
  const text = chatInput.value.trim();
  if (!text) return;
  chatInput.value = '';
  chatInput.style.height = 'auto';
  appendUserMessage(text);

  // Try to parse as JSON first
  let payload = null;
  try { payload = JSON.parse(text); } catch (_) {}

  if (payload && payload.ticker) {
    submitAnalysis(payload, false);
    return;
  }

  // Natural language parser
  payload = parseNaturalLanguage(text);
  if (payload) {
    submitAnalysis(payload, document.getElementById('useAI').checked);
  } else {
    appendBotText(
      'Could not parse your request. Try: <em>"Analyze RCAT long 5m"</em> '
      + 'or paste a full strategy JSON.'
    );
  }
}

function runQuickAnalysis() {
  const ticker       = document.getElementById('qTicker').value;
  const side         = document.getElementById('qSide').value;
  const tf           = document.getElementById('qTf').value;
  const equity       = parseFloat(document.getElementById('qEquity').value) || 200000;
  const invalidation = parseFloat(document.getElementById('qInvalidation').value) || (side === 'long' ? equity * 0.0004 : equity * 0.0004);
  const support      = parseCSV(document.getElementById('qSupport').value);
  const resist       = parseCSV(document.getElementById('qResist').value);
  const useAI        = document.getElementById('useAI').checked;

  const payload = buildPayload(ticker, side, tf, equity, invalidation, support, resist);
  appendUserMessage(`Analyze ${ticker} ${side.toUpperCase()} (${tf}) — equity $${equity.toLocaleString()}`);
  submitAnalysis(payload, useAI);
}

async function submitAnalysis(payload, useAI) {
  const spinner = appendSpinner();
  const url     = `/api/analyze${useAI ? '?ai=true' : ''}`;

  try {
    const resp = await fetch(url, {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(payload),
    });
    removeSpinner();

    const data = await resp.json();

    if (!resp.ok || data.error) {
      appendBotText(`<span style="color:var(--red)">Error: ${escHtml(data.error || resp.statusText)}</span>`);
      return;
    }

    appendTradeCard(data.result, data.summary, data.result);

    if (data.grok_sentiment) {
      appendBotText(
        `<strong>Grok sentiment (${data.grok_sentiment.ticker}):</strong> `
        + `${data.grok_sentiment.sentiment} — ${escHtml(data.grok_sentiment.summary)}`
      );
    }

  } catch (err) {
    removeSpinner();
    appendBotText(`<span style="color:var(--red)">Network error: ${escHtml(err.message)}</span>`);
  }
}

// ── Natural language parser ───────────────────────────────────────────────────

function parseNaturalLanguage(text) {
  const t     = text.toLowerCase();
  const tickers = ['rcat','onds','avav','ktos','pltr','lmt','rtx','noc'];
  let ticker = null;
  for (const tk of tickers) {
    if (t.includes(tk)) { ticker = tk.toUpperCase(); break; }
  }
  if (!ticker) return null;

  const side = t.includes('short') ? 'short' : 'long';
  let tf = '5m';
  for (const c of ['1d','4h','1h','30m','15m','5m','1m']) {
    if (t.includes(c)) { tf = c; break; }
  }

  const equityMatch = t.match(/\$?([\d,]+)k?\b/);
  let equity = 200000;
  if (equityMatch) {
    equity = parseFloat(equityMatch[1].replace(/,/g,''));
    if (t.includes('k')) equity *= 1000;
  }

  return buildPayload(ticker, side, tf, equity, null, [], []);
}

// ── Payload builder ───────────────────────────────────────────────────────────

function buildPayload(ticker, side, tf, equity, invalidation, support, resist) {
  // Sensible default invalidation if not supplied
  if (!invalidation || isNaN(invalidation)) {
    // Will be overridden server-side by ATR-based stop
    invalidation = side === 'long' ? 0.01 : 99999;
  }
  return {
    ticker,
    timeframe: tf,
    side,
    account: {
      equity_usd:       equity,
      risk_per_idea_pct: 1.0,
      max_position_pct:  10.0,
    },
    thesis: {
      direction:          side,
      play_type:          'breakout',
      time_horizon:       '1-3 days',
      invalidation_level: invalidation,
      allow_overnight:    true,
    },
    levels: { support, resistance: resist },
    indicator_config: { rsi_period: 14, atr_period: 14, ma_fast: 9, ma_slow: 20 },
    execution: { use_ladders: true, ladder_rungs: 4, max_slippage_pct: 0.3 },
  };
}

// ── Utilities ─────────────────────────────────────────────────────────────────

function scrollBottom() {
  chatMessages.scrollTop = chatMessages.scrollHeight;
}

function escHtml(s) {
  return String(s)
    .replace(/&/g,'&amp;')
    .replace(/</g,'&lt;')
    .replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;');
}

function fmtPct(v) {
  if (v == null) return '—';
  const sign = v >= 0 ? '+' : '';
  return `${sign}${v}%`;
}

function parseCSV(str) {
  return str.split(',').map(s => parseFloat(s.trim())).filter(n => !isNaN(n));
}
