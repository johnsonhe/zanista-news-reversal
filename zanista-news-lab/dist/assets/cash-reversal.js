'use strict';

const cashReversal = {
  data: null,
  size: document.getElementById('cash-reversal-size'),
  rule: document.getElementById('cash-reversal-rule'),
  period: document.getElementById('cash-reversal-period'),
  spy: document.getElementById('cash-reversal-spy'),
};

function cashRuleLabel(rule) {
  if (rule === 'next') return 'One-session exit';
  if (rule === 'hold') return 'Hold with no sell rule';
  return `${rule}% profit target`;
}

function cashReversalSelection() {
  const { data, size, rule, period } = cashReversal;
  const key = period.value;
  return {
    period: data.periods[key],
    model: data.models[`${size.value}-${rule.value}`].periods[key],
    hold: data.models[`${size.value}-hold`].periods[key],
  };
}

function drawCashReversal() {
  if (!cashReversal.data) return;
  const { period, model, hold } = cashReversalSelection();
  const colors = [
    [period.baseline.equity, '#aabac6'],
    ...(cashReversal.rule.value === 'hold' ? [] : [[hold.equity, '#839ee9']]),
    [model.equity, '#8de4b9'],
  ];
  studyEl('cash-reversal-spy-legend').hidden = !cashReversal.spy.checked;
  if (cashReversal.spy.checked) colors.unshift([period.spy.equity, '#e5b66f']);
  drawPortfolioComparison('cash-reversal-equity', period, colors);
}

function drawPortfolioComparison(canvasId, period, colors) {
  const { ctx, w, h } = studyCanvas(canvasId);
  if (!w || !h) return;
  const amounts = [10000, ...colors.flatMap(([values]) => values)];
  const low = Math.min(...amounts) * 0.998;
  const high = Math.max(...amounts) * 1.002;
  const pad = { left: 62, right: 15, top: 17, bottom: 27 };
  const x = i => pad.left + i * (w - pad.left - pad.right) / (period.dates.length - 1);
  const y = v => pad.top + (high - v) * (h - pad.top - pad.bottom) / (high - low);
  ctx.fillStyle = '#a7b9c6';
  ctx.strokeStyle = '#293b49';
  ctx.lineWidth = 0.75;
  for (let i = 0; i < 4; i++) {
    const value = low + (high - low) * i / 3;
    const lineY = y(value);
    ctx.beginPath();
    ctx.moveTo(pad.left, lineY);
    ctx.lineTo(w - pad.right, lineY);
    ctx.stroke();
    ctx.fillText('$' + Math.round(value).toLocaleString('en-US'), 4, lineY + 4);
  }
  for (const [values, color] of colors) studyLine(ctx, values, x, y, color);
  ctx.fillText(period.start, pad.left, h - 7);
  ctx.textAlign = 'right';
  ctx.fillText(period.end, w - pad.right, h - 7);
}

function cashComparisonRow(label, metrics, benchmark, selected = false) {
  const m = metrics;
  const fields = [
    label, studyMoney(m.profit), studyPct(m.totalReturn, 2), studyNum(m.sharpe),
    studyPct(m.maxDrawdown, 2), studyPct(m.averageExposure ?? m.averageGrossExposure, 2),
    benchmark ? 'Benchmark' : m.entries ?? m.tradeCount,
    m.openPositions ?? 'None',
  ];
  return `<tr${selected ? ' class="study-selected"' : ''}>${fields.map(v => `<td>${studyEscape(v)}</td>`).join('')}</tr>`;
}

function renderCashReversal() {
  const { data, size, rule } = cashReversal;
  const { period, model } = cashReversalSelection();
  const m = model.metrics;
  studyEl('cash-reversal-status').textContent =
    `${period.start} to ${period.end} · ${period.setups} qualifying setups. ${data.selection.reason}`;
  const cards = [
    ['NET PROFIT', studyMoney(m.profit), `${studyPct(m.totalReturn, 2)} after costs`],
    ['NET SHARPE', studyNum(m.sharpe), `SPY ${studyNum(period.spy.metrics.sharpe)}`],
    ['EXECUTED BUYS', m.entries, `${m.exits} sold · ${m.openPositions} still open`],
    ['MAX DRAWDOWN', studyPct(m.maxDrawdown, 2), `${studyPct(m.averageExposure, 2)} average invested`],
  ];
  studyEl('cash-reversal-metrics').innerHTML = cards.map(([label, value, detail]) =>
    `<div><small>${label}</small><strong>${value}</strong><small>${detail}</small></div>`).join('');
  studyEl('cash-reversal-hold-legend').hidden = rule.value === 'hold';

  const key = cashReversal.period.value;
  if (key === 'five' || key === 'expanded') studyEl('cash-reversal-status').textContent =
    `${period.start} to ${period.end} · ${key === "expanded" ? "14 stocks" : "6 stocks"} · ${period.setups} qualifying setups. The entry, cash sizing, and exit rules are the same in both portfolios.`;
  const rows = data.exitOptions.map(option => cashComparisonRow(
    cashRuleLabel(option), data.models[`${size.value}-${option}`].periods[key].metrics,
    false, option === rule.value,
  ));
  rows.push(cashComparisonRow('Original reversal · signal sizing', period.baseline.metrics, false));
  rows.push(cashComparisonRow('SPY buy & hold', period.spy.metrics, true));
  studyEl('cash-reversal-comparisons').innerHTML = studyTable(
    ['Exit rule', 'Net profit', 'Net return', 'Sharpe', 'Drawdown', 'Avg. invested', 'Buys', 'Open at end'], rows,
  );

  const trades = model.trades.map(trade => {
    const outcome = trade.exitDate
      ? `${trade.status} · ${trade.exitDate} open at ${studyMoney(trade.exitPrice)}`
      : `Open · ${trade.markDate} close at ${studyMoney(trade.markPrice)}`;
    const fields = [
      trade.ticker, `${trade.category} · ${studyPct(trade.dropReturn, 2)} prior drop`,
      `${trade.entryDate} open at ${studyMoney(trade.entryPrice)}`, studyMoney(trade.cashUsed),
      trade.triggerDate && rule.value !== 'next' ? trade.triggerDate : 'No target trigger',
      outcome, studyMoney(trade.netPnl), studyPct(trade.netReturn, 2),
    ];
    return `<tr>${fields.map(v => `<td>${studyEscape(v)}</td>`).join('')}</tr>`;
  });
  studyEl('cash-reversal-trades').innerHTML =
    `<p class="study-explanation">${m.skippedSignals} signals skipped while a stock was already held or cash was exhausted. Open-position P&amp;L is unrealized.</p>` +
    (trades.length ? studyTable(
      ['Ticker', 'News and drop', 'Buy', 'Cash used', 'Target reached', 'Sale or mark', 'Net P&L', 'Net return'], trades,
    ) : '<p class="study-explanation">No eligible buys for this configuration.</p>');
  drawCashReversal();
}

let fiveYearRequest;
function loadFiveYearReplay() {
  fiveYearRequest ??= fetch('assets/five-year-replay.json?v=1')
    .then(response => {
      if (!response.ok) throw new Error('Five-year results unavailable');
      return response.json();
    })
    .catch(error => {
      console.warn(error);
      return null;
    });
  return fiveYearRequest;
}

let expandedRequest;
function loadExpandedReplay() {
  expandedRequest ??= fetch('assets/expanded-replay.json?v=2')
    .then(response => {
      if (!response.ok) throw new Error('Expanded replay unavailable');
      return response.json();
    })
    .catch(error => {
      console.warn(error);
      return null;
    });
  return expandedRequest;
}

function addFiveYearOption(select, key) {
  const label = key === 'expanded' ? 'Five years · 14 stocks' : 'Five years · original 6 stocks';
  select.add(new Option(label, key), 0);
}

function joinFiveYearCash(data, five, key) {
  data.periods[key] = {
    ...five, setups: five.strictSetups, baseline: five.baseline.major,
  };
  for (const [id, model] of Object.entries(data.models)) {
    model.periods[key] = five.strict[id];
  }
  addFiveYearOption(cashReversal.period, key);
}

async function loadCashReversal() {
  try {
    const response = await fetch('assets/cash-reversal.json?v=1');
    if (!response.ok) throw new Error('Cash reversal results unavailable');
    cashReversal.data = await response.json();
    const [five, expanded] = await Promise.all([loadFiveYearReplay(), loadExpandedReplay()]);
    if (five) joinFiveYearCash(cashReversal.data, five, 'five');
    if (expanded) {
      joinFiveYearCash(cashReversal.data, expanded, 'expanded');
      cashReversal.period.value = 'expanded';
    }
    const selected = cashReversal.data.models[cashReversal.data.selection.id];
    cashReversal.size.value = String(selected.cashPct);
    cashReversal.rule.value = selected.rule;
    for (const control of [cashReversal.size, cashReversal.rule, cashReversal.period]) {
      control.addEventListener('change', renderCashReversal);
    }
    cashReversal.spy.addEventListener('change', drawCashReversal);
    renderCashReversal();
    observeStudyCanvas('cash-reversal-equity', drawCashReversal);
  } catch (error) {
    studyEl('cash-reversal-status').textContent = 'Cash reversal results could not be loaded. Reload to try again.';
    console.error(error);
  }
}

loadCashReversal();
