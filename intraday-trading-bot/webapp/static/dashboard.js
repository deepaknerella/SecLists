/* global LightweightCharts, STATUS_URL */

const chart = LightweightCharts.createChart(document.getElementById('chart'), {
  layout: { background: { color: '#11151d' }, textColor: '#9aa4b2' },
  grid: { vertLines: { color: '#1e2330' }, horzLines: { color: '#1e2330' } },
  timeScale: { timeVisible: true, secondsVisible: false },
});
const series = chart.addCandlestickSeries({
  upColor: '#4ade80', downColor: '#f87171', borderVisible: false,
  wickUpColor: '#4ade80', wickDownColor: '#f87171',
});

function toUnixSeconds(s) {
  return Math.floor(new Date(s).getTime() / 1000);
}

async function refresh() {
  try {
    const res = await fetch(STATUS_URL, { cache: 'no-store' });
    if (!res.ok) return;
    const data = await res.json();
    if (!data) return;

    document.getElementById('symbol').textContent = data.symbol || '--';
    const badge = document.getElementById('market-badge');
    if (data.market_open) {
      badge.textContent = 'MARKET OPEN';
      badge.className = 'badge open';
    } else {
      badge.textContent = 'MARKET CLOSED';
      badge.className = 'badge closed';
    }
    document.getElementById('asof').textContent = 'as of ' + (data.checked_at || '--');

    if (data.candles && data.candles.length) {
      const bars = data.candles.map((c) => ({
        time: toUnixSeconds(c.Datetime), open: c.Open, high: c.High, low: c.Low, close: c.Close,
      }));
      series.setData(bars);

      if (data.history && data.history.length) {
        const markers = data.history.map((h) => ({
          time: toUnixSeconds(h.time),
          position: h.action === 'BUY' ? 'belowBar' : 'aboveBar',
          color: h.action === 'BUY' ? '#4ade80' : '#f87171',
          shape: h.action === 'BUY' ? 'arrowUp' : 'arrowDown',
          text: h.action,
        }));
        series.setMarkers(markers);
      }
      chart.timeScale().fitContent();
    }

    if (data.latest) {
      const v = document.getElementById('verdict');
      v.textContent = data.latest.action;
      v.className = 'verdict ' + data.latest.action;
      const sign = data.latest.score >= 0 ? '+' : '';
      document.getElementById('confidence').textContent =
        `confidence ${data.latest.confidence} · score ${sign}${data.latest.score}/100`;

      document.getElementById('plan').innerHTML = data.latest.action !== 'HOLD' ? `
        <tr><td>Entry</td><td>${data.latest.entry}</td></tr>
        <tr><td>Stop-loss</td><td>${data.latest.stop_loss}</td></tr>
        <tr><td>Take-profit</td><td>${data.latest.take_profit}</td></tr>` : '<tr><td colspan="2">No trade meets the bar right now.</td></tr>';

      const noteEl = document.getElementById('note');
      if (data.latest.note) {
        noteEl.style.display = 'block';
        noteEl.textContent = data.latest.note;
      } else {
        noteEl.style.display = 'none';
      }

      document.getElementById('reasoning').innerHTML =
        (data.latest.reasoning || []).map((r) => `<li>${r}</li>`).join('');
    }

    const tbody = document.querySelector('#history tbody');
    tbody.innerHTML = (data.history || []).slice().reverse().map((h) => `
      <tr class="history-${h.action}">
        <td>${h.time}</td><td>${h.action}</td><td>${h.price}</td><td>${h.confidence}</td><td>${h.score}</td>
      </tr>`).join('');

    if (data.watchlist && data.watchlist.length) {
      const wtbody = document.querySelector('#watchlist tbody');
      wtbody.innerHTML = data.watchlist.map((r) => {
        const isTop = r.symbol === data.primary_symbol;
        const cls = r.skipped_reason ? 'watchlist-skipped' : `watchlist-${r.action}`;
        const score = r.score === null || r.score === undefined ? '--' : `${r.score >= 0 ? '+' : ''}${r.score}`;
        return `
        <tr class="${cls}${isTop ? ' watchlist-top' : ''}">
          <td>${isTop ? '★ ' : ''}${r.symbol}</td>
          <td>${r.skipped_reason ? 'SKIPPED' : r.action}</td>
          <td>${r.confidence || '--'}</td>
          <td>${score}</td>
          <td>${Math.round(r.avg_volume).toLocaleString()}</td>
          <td>${r.volatility_pct}%</td>
          <td>${r.skipped_reason || ''}</td>
        </tr>`;
      }).join('');
    }

    document.getElementById('errors').innerHTML =
      (data.errors || []).slice(-3).map((e) => `<div class="err">${e}</div>`).join('');
  } catch (e) {
    console.error(e);
  }
}

refresh();
setInterval(refresh, 5000);
