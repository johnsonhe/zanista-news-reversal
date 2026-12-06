'use strict';

const tuneUi = {
  report: null,
  candidates: new Map(),
  objective: studyEl('tuned-objective'),
  period: studyEl('tuned-period'),
};

function tuneNewsLabel(mode) {
  return mode === 'daily' ? 'Negative average' : 'Strong negative article';
}

function tuneRuleLabel(model) {
  return `${tuneNewsLabel(model.newsMode)} · drop ≥${model.dropPct}% · Z ≤−${model.relativeZ} · ${model.cashPct}% cash · ${cashRuleLabel(model.rule)}`;
}

function tuneCells(values, selected = false) {
  return `<tr${selected ? ' class="study-selected"' : ''}>${values.map(v => `<td>${studyEscape(v)}</td>`).join('')}</tr>`;
}

function tuneContext() {
  const { report, objective, period, candidates } = tuneUi;
  const id = objective.value === "sharpe" && period.value === "expanded" && report.sharpeSearch
    ? "expanded-sharpe" : report.winners[objective.value];
  return {
    model: candidates.get(id),
    comparison: report.periods[period.value],
    finalist: report.finalists[id],
    key: period.value,
  };
}

function drawTunedReversal() {
  if (!tuneUi.report) return;
  const { model, finalist, comparison, key } = tuneContext();
  if (!finalist) return;
  const original = tuneUi.report.finalists[model.id].periods.five;
  const comparisonCurve = model.id === 'expanded-sharpe'
    ? tuneUi.report.finalists[tuneUi.report.winners.profit].periods.expanded.equity
    : key === 'expanded' && original ? original.equity : comparison.strictTarget15.equity;
  drawPortfolioComparison('tuned-equity', comparison, [
    [comparison.spy.equity, '#e5b66f'],
    [comparisonCurve, '#839ee9'],
    [finalist.periods[key].equity, '#8de4b9'],
  ]);
}

function renderTunedScreens() {
  const rows = tuneUi.report.screens.map(screen => tuneCells([
    tuneNewsLabel(screen.newsMode), `${screen.dropPct}%`, `−${screen.relativeZ}`,
    screen.periods.training, screen.periods.validation, screen.periods.test, screen.periods.full,
  ], screen.newsMode === 'daily' && screen.dropPct === 3 && screen.relativeZ === 2));
  studyEl('tuned-screens').innerHTML = studyTable(
    ['News screen', 'Minimum drop', 'Maximum Z', 'Training', '2025', '2026', 'Three years'], rows,
  );
}

function renderTunedRanks() {
  const { report, objective, candidates } = tuneUi;
  const rows = report.rankings[objective.value].slice(0, 12).map((id, index) => {
    const model = candidates.get(id);
    const val = model.development.validation;
    return tuneCells([
      index + 1, tuneRuleLabel(model), model.development.training.distinctBuyDates,
      val.distinctBuyDates, val.exits, studyMoney(val.profit), studyNum(val.sharpe),
    ], index === 0);
  });
  studyEl('tuned-ranks').innerHTML = rows.length
    ? studyTable(['Rank', 'Rule', 'Training buy dates', '2025 buy dates', '2025 sales', '2025 net profit', '2025 Sharpe'], rows)
    : '<p class="study-explanation">The activity filters left no candidates to rank.</p>';
}

function renderTunedComparisons(finalist, comparison, result, key) {
  const rows = [
    cashComparisonRow('Selected candidate', result.metrics, false, true),
    cashComparisonRow('Strict entry · same cash size and exit', finalist.strictMatch[key], false),
    cashComparisonRow('Previous strict entry · 25% cash · 15% target', comparison.strictTarget15.metrics, false),
    cashComparisonRow('Previous strict entry · 25% cash · 5% target', comparison.strict.metrics, false),
    cashComparisonRow('Original signal-sized reversal', comparison.baseline.metrics, false),
    cashComparisonRow('SPY buy & hold', comparison.spy.metrics, true),
  ];
  const { report } = tuneUi;
  if (key === 'expanded' && report.sharpeSearch) {
    const isNewSharpe = tuneUi.objective.value === 'sharpe';
    const otherId = isNewSharpe ? report.winners.profit : 'expanded-sharpe';
    rows.splice(1, 0, cashComparisonRow(isNewSharpe ? 'Profit candidate · 14 stocks' : 'Five-year Sharpe leader · 14 stocks',
      report.finalists[otherId].periods.expanded.metrics, false));
    if (isNewSharpe) rows.splice(2, 0, cashComparisonRow('Previous Sharpe candidate · 14 stocks',
      report.finalists[report.winners.sharpe].periods.expanded.metrics, false));
  }
  if (key === 'expanded' && finalist.periods.five) {
    rows.splice(1, 0, cashComparisonRow('Same candidate · original 6 stocks', finalist.periods.five.metrics, false));
  }
  if (key === 'five' || key === 'expanded') {
    rows.push(cashComparisonRow('Original reversal with attention', comparison.attentionBaseline.metrics, false));
  }
  if (key === 'test') {
    rows.push(cashComparisonRow('Selected rule · higher trading costs', finalist.higherCostTest, false));
    rows.push(cashComparisonRow('Same price and exit rules · no news filter', finalist.priceOnlyTest, false));
  }
  studyEl('tuned-comparisons').innerHTML = studyTable(
    ['Comparison', 'Net profit', 'Net return', 'Sharpe', 'Drawdown', 'Avg. invested', 'Buys', 'Open at end'], rows,
  );
}

function renderTunedRules(model) {
  const objective = tuneUi.objective.value === 'profit' ? 'profit' : 'Sharpe ratio';
  const expanded = model.id === 'expanded-sharpe';
  studyEl('tuned-rule-heading').textContent = expanded
    ? 'How the five-year Sharpe leader trades'
    : `How the 2025 ${objective} leader trades`;
  studyEl('tuned-selection-note').textContent = expanded
    ? 'This rule was selected using the full 14-stock, five-year replay. Other periods show the original six-stock candidates.'
    : 'This rule comes from the original 2025 ranking. The 14-stock view has a separately selected five-year Sharpe leader.';
  const news = model.newsMode === 'daily'
    ? 'The fresh major company stories available by 9 a.m. New York time must be negative on average.'
    : 'At least one fresh major company story available by 9 a.m. New York time must be strongly negative.';
  const exit = {
    next: 'Sell at the following trading day’s open, regardless of the gain or loss.',
    hold: 'Keep holding through the end of the test. This rule schedules no sale.',
  }[model.rule] ?? `Wait for the stock to close at least ${model.rule}% above the buy price, after adjusting for dividends. Sell at the next open, where the gain can differ from the target. There is no stop-loss or time limit.`;
  const steps = [
    ['Spot an unusual drop.', `The stock must fall at least ${model.dropPct}% the prior session. Its return minus SPY’s must also be at least ${model.relativeZ} standard deviation${model.relativeZ === 1 ? '' : 's'} below its average over the preceding 60 sessions.`],
    ['Check the news.', news + ' Earnings and legal events can qualify. Routine price recaps are excluded.'],
    ['Buy at the market open.', `Set aside ${model.cashPct}% of the cash currently available for the buy, including costs. Skip the buy if the account already holds the stock.`],
    [model.rule === 'hold' ? 'Keep the position.' : 'Follow the exit rule.', exit],
  ];
  studyEl('tuned-rule-steps').innerHTML = steps.map(([label, detail]) =>
    `<li><strong>${studyEscape(label)}</strong> ${studyEscape(detail)}</li>`).join('');
}

function renderCandidateHighlight(key) {
  const { report, candidates } = tuneUi;
  const profit = candidates.get(report.winners.profit);
  const expanded = key === 'expanded' && report.sharpeSearch;
  const sharpe = candidates.get(expanded ? 'expanded-sharpe' : report.winners.sharpe);
  studyEl('tuned-shared-rule').textContent = expanded
    ? `Both look for a drop of at least ${profit.dropPct}% that is unusually large versus SPY, with negative average sentiment across fresh major news. Both aim for a ${profit.rule}% gain.`
    : `Both look for a drop of at least ${profit.dropPct}% that is unusually large versus SPY and use ${profit.cashPct}% of available cash per buy.`;
  const differences = expanded
    ? [
      ['Profit', `Uses ${profit.cashPct}% of available cash per buy, giving each trade a larger impact on the account.`],
      ['Sharpe', `Uses ${sharpe.cashPct}% of available cash per buy to limit account swings.`],
    ]
    : [
      ['Profit', `Requires negative news on average and aims for a ${profit.rule}% gain.`],
      ['Sharpe', `Requires one strongly negative major story and aims for a ${sharpe.rule}% gain.`],
    ];
  studyEl('tuned-different-rules').innerHTML = differences.map(([label, detail]) =>
    `<li><strong>${studyEscape(label)}</strong> · ${studyEscape(detail)}</li>`).join('');
}

function renderTunedReversal() {
  renderTunedRanks();
  const { model, finalist, comparison, key } = tuneContext();
  studyEl('tuned-finalists').hidden = !finalist;
  if (!finalist) return;
  const result = finalist.periods[key];
  const m = result.metrics;
  const isNewSharpe = model.id === 'expanded-sharpe';
  const search = tuneUi.report.sharpeSearch;
  tuneUi.objective.options[1].textContent = key === 'expanded' && search
    ? 'Sharpe · five-year leader' : 'Sharpe · original 2025 leader';
  studyEl('tuned-status').textContent = isNewSharpe
    ? `${search.configurations} rules compared on the 14-stock replay. The Sharpe leader was selected using the full five years and required buys on at least ${search.minimumBuyDates} distinct dates.`
    : tuneUi.originalStatus;
  renderCandidateHighlight(key);
  renderTunedRules(model);
  const cards = [
    ['NET PROFIT', studyMoney(m.profit), `${studyPct(m.totalReturn, 2)} after costs`],
    ['NET SHARPE', studyNum(m.sharpe), `SPY ${studyNum(comparison.spy.metrics.sharpe)}`],
    ['EXECUTED BUYS', m.entries, `${m.exits} sold · ${m.openPositions} still open`],
    ['MAX DRAWDOWN', studyPct(m.maxDrawdown, 2), `${studyPct(m.averageExposure, 2)} average invested`],
  ];
  studyEl('tuned-metrics').innerHTML = cards.map(([label, value, detail]) =>
    `<div><small>${label}</small><strong>${value}</strong><small>${detail}</small></div>`).join('');
  renderTunedComparisons(finalist, comparison, result, key);
  studyEl('tuned-legend').textContent = isNewSharpe
    ? 'Mint: five-year Sharpe leader. Blue: Profit candidate. Both use 14 stocks. Amber: SPY.'
    : key === 'expanded' && finalist.periods.five
    ? 'Mint: selected candidate across 14 stocks. Blue: same candidate across the original 6 stocks. Amber: SPY.'
    : 'Mint: selected candidate. Blue: strict entry with 25% cash and a 15% target. Amber: SPY.';

  const interval = finalist.testUncertainty?.sharpe95;
  const sensitivity = 'Higher cost uses 0.17% per side versus 0.05% in the main case. The price-only comparison can invest more often.';
  studyEl('tuned-risk').textContent = isNewSharpe
    ? `This is an in-sample result from ${comparison.start} to ${comparison.end}. In a separate check, the rule picked by 2025 Sharpe alone earned ${studyMoney(search.validationCheck.metrics2026.profit)} with a Sharpe of ${studyNum(search.validationCheck.metrics2026.sharpe)} in January–October 2026.`
    : key === 'test' && interval
    ? `2026 Sharpe range from the block bootstrap: ${interval.map(x => studyNum(x)).join(' to ')}. This range treats the selected rule as fixed. ${sensitivity}`
    : (key === 'five' || key === 'expanded')
      ? `${comparison.start} to ${comparison.end}. ${key === "expanded" ? "The 14-stock watchlist uses current listings selected for this study. " : ""}The candidates retain their original six-stock ranking. This historical replay includes the 2025 ranking period.`
      : '';
  const trades = result.trades.map(trade => tuneCells([
    trade.ticker, trade.category, studyPct(trade.dropReturn, 2), trade.entryDate,
    trade.exitDate || `Open as of ${trade.markDate}`, studyMoney(trade.cashUsed), studyMoney(trade.netPnl), studyPct(trade.netReturn, 2),
    studyMoney(trade.accountCash), studyMoney(trade.accountHoldings),
    studyMoney(trade.accountCash + trade.accountHoldings),
  ]));
  studyEl('tuned-trades').innerHTML = trades.length
    ? '<p class="study-explanation">Balances show the whole account immediately after each sale. For open trades, they show the period-end account, with holdings valued at the final close less estimated selling costs.</p>' + studyTable(['Ticker', 'Major event', 'Prior drop', 'Buy date', 'Sale or mark', 'Cash used', 'Net P&L', 'Net profit %', 'Cash balance', 'Holdings value', 'Combined value'], trades)
    : '<p class="study-explanation">No qualifying buys in this period.</p>';
  drawTunedReversal();
}

function joinFiveYearCandidates(report, five, key) {
  report.periods[key] = {
    ...five, strict: five.strict['25-5'], strictTarget15: five.strict['25-15'],
    baseline: five.baseline.major, attentionBaseline: five.baseline.corroborated,
  };
  for (const [id, finalist] of Object.entries(report.finalists)) {
    const model = tuneUi.candidates.get(id);
    finalist.periods[key] = five.finalists[id];
    finalist.strictMatch[key] = five.strict[`${model.cashPct}-${model.rule}`].metrics;
  }
  if (key === 'expanded' && five.sharpeSearch) {
    const model = { ...five.sharpeSearch.model, id: 'expanded-sharpe' };
    report.sharpeSearch = five.sharpeSearch;
    tuneUi.candidates.set(model.id, model);
    report.finalists[model.id] = {
      periods: { expanded: five.finalists[model.id] },
      strictMatch: { expanded: five.strict[`${model.cashPct}-${model.rule}`].metrics },
    };
  }
  addFiveYearOption(tuneUi.period, key);
  tuneUi.period.value = key;
}

async function loadTunedReversal() {
  try {
    const response = await fetch('assets/tuned-reversal.json?v=3');
    if (!response.ok) throw new Error('Tuning results unavailable');
    const report = await response.json();
    tuneUi.report = report;
    tuneUi.candidates = new Map(report.candidates.map(model => [model.id, model]));
    const [five, expanded] = await Promise.all([loadFiveYearReplay(), loadExpandedReplay()]);
    if (five) joinFiveYearCandidates(report, five, 'five');
    if (expanded) joinFiveYearCandidates(report, expanded, 'expanded');
    const status = report.descriptiveOnly
      ? `None met the activity floor. The 2025 leaders shown here are exploratory and no setting was promoted.`
      : `${report.eligibleCount} met the activity floor and were ranked using 2025 only.`;
    tuneUi.originalStatus = `${report.candidates.length} configurations tested in the original six-stock tuning study. ${status}`;
    renderTunedScreens();
    for (const control of [tuneUi.objective, tuneUi.period]) {
      control.addEventListener('change', renderTunedReversal);
    }
    renderTunedReversal();
    observeStudyCanvas('tuned-equity', drawTunedReversal);
  } catch (error) {
    studyEl('tuned-status').textContent = 'Tuning results could not be loaded. Reload to try again.';
    console.error(error);
  }
}

loadTunedReversal();
