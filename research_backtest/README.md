# Reversal research: reproducible public-data baseline

This package tests a **price-only SPY strategy**. It does not test an LLM,
news novelty, historical S&P 500 constituent selection or a stock-specific
residual-return strategy. The numerical results cannot be attributed to news.

## Run

Use Python 3.12 with `numpy`, `pandas`, and `matplotlib` installed, then run:

```sh
python backtest.py
```

The script uses the supplied raw data files, so rerunning the backtest does not
require network access. Results overwrite `results/` and charts overwrite `figures/`.
The report-generation script additionally needs `reportlab` and `pypdf` and uses
local report layout paths; it is supplied as the authoring source, not a portable
report-generation command. The backtest itself is portable.

## Rules fixed before running this backtest

- Sample: January 3, 2006 through December 31, 2025, 5,031 trading-day returns.
- Input: Yahoo Finance SPY dividend-adjusted closes, with pre-2006 warmup data.
- Mean and sample standard deviation use the **previous** 20 sessions, excluding
  the current signal session. Z = (current adjusted close - mean) / deviation.
- While in cash, enter when Z <= -2. While invested, exit when Z >= 0.
- A signal observed after a session's close executes at the **next session's
  close**. Returns accrue only after execution, not on the signal day or the
  intervening execution-day move. This intentionally differs from the original
  brief's next-opening-auction assumption.
- Hold either 100% SPY or 100% cash; no leverage, short sales or stop-loss.
- Each buy and sale costs 5 basis points (0.05%); both the strategy and benchmark
  pay these costs. Zero/5/10/20-basis-point round trips are also shown as a fixed
  cost sensitivity, not as parameter optimization.
- Cash earns the same daily risk-free return used for Sharpe: the RF column of
  Kenneth French's daily three-factor data. Actual brokerage cash yields differ.
- The benchmark buys at the close before the first sample return and is sold at
  the final close. The strategy starts in cash and sells any remaining position
  at the final close. Both start with $10,000 before costs.
- Adjusted-price returns approximate reinvested distributions. Fractional holdings
  are allowed. Taxes and variable price impact are excluded; ETF-level expenses
  are already reflected in the observed fund prices.

## Daily accounting and statistics

Before the end-of-day trade:

`gross_return = prior_close_position * SPY_return + (1-prior_close_position) * RF`

After trading:

`net_return = (1+gross_return) * (1 - 0.0005 * abs(new_position-old_position)) - 1`

Annual returns compound daily net returns. CAGR uses 252 trading days per year.
Sharpe is sqrt(252) times the mean of daily net returns minus RF, divided by the
sample standard deviation of those excess returns. Volatility uses daily net
returns. Maximum drawdown includes the starting account value as a possible peak.
Calendar-year drawdown starts fresh each year; the full-period drawdown does not.
The later-period 2021-2025 slice carries the original strategy's positions; it is
not a freshly initialized simulation or a prospectively registered holdout.

No threshold optimization was performed. These are historical descriptive
estimates; no confidence interval or statistical significance is asserted.

## Files and data provenance

- `data/spy_yahoo.json`: raw Yahoo Finance response, 2005-2025.
- `data/ff_daily.zip`: raw daily factor archive; only RF is used, through 2025.
- `results/summary.json`: main statistics, assumptions, URLs and SHA-256 hashes.
- `results/daily_backtest.csv`: input prices, Z-scores, positions and daily returns.
- `results/trade_log.csv`: all 97 completed trades, including signal/entry/exit dates.
- `results/annual_metrics.csv`: annual returns, Sharpe, volatility and drawdown.
- `results/cost_sensitivity.csv`: the four cost cases.
- `figures/`: growth, drawdown, annual return and annual Sharpe charts.
- `backtest.py`: reproducible calculation and meaningful implementation checks.

Sources were downloaded October 30, 2026. The French archive identifies its release
as the September 2026 CRSP database. Its RF column uses Ibbotson T-bill data through
May 2024 and the ICE BofA US 1-Month Treasury Bill Index from June 2024.

Price adjustment documentation: https://help.yahoo.com/kb/SLN28256.html

Risk-free source: https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html

## What the results show

At the main cost assumption, reversal CAGR is 5.13%, Sharpe 0.31 and maximum
drawdown -38.37%; buy-and-hold CAGR is 10.93%, Sharpe 0.55 and maximum drawdown
-55.19%. Lower drawdown does not establish better risk-adjusted performance.
The strategy is invested about 20.3% of sessions. A 70.1% trade win rate does not
compensate for missed market gains and occasional large losing trades.

Checks cover missing data, date order, signal-to-trade timing, position lags,
independent vectorized P&L reconciliation, history-prefix invariance (except final
forced liquidation), cash-only behavior and trade-count reconciliation.
