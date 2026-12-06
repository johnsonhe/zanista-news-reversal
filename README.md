# News Driven Reversal Strategy

Columbia DSI 002 · Project p051 · Zanista AI  
Johnson He, Ruyue Zhang and Yuting Wang

Can an investor buy after a sharp company-specific sell-off and earn a rebound after trading costs? This repository contains the working research dashboard, the experiments that led to it, and the final presentation. The saved results cover **November 1, 2021 through October 30, 2026**.

## Open the dashboard

From the repository root, run:

```sh
python3 -m http.server 8766 --bind 127.0.0.1 --directory zanista-news-lab/dist
```

Visit **http://127.0.0.1:8766/**. The static dashboard reads the included JSON and CSV snapshots. No account, API key or WRDS download is needed to inspect these results. Select the five-year, 14-stock view, switch between **Net profit** and **Sharpe ratio**, then open the candidate’s trades. The ticker charts below the portfolio have independent $10,000 accounts.

## Results on one shared $10,000 account

| Five-year historical replay | Net profit | Annualized Sharpe | Maximum drawdown | Buys |
|---|---:|---:|---:|---:|
| Profit candidate, 50% of available cash | $14,011.07 | 1.08 | 19.37% | 40 |
| Sharpe candidate, 10% of available cash | $4,231.71 | 1.16 | 5.70% | 40 |
| SPY buy-and-hold | $7,536.14 | 0.74 | 26.29% | 1 |

Both candidates require a previous-session fall of at least 1%, a stock-minus-SPY move at least one standard deviation below its 60-session norm, and negative average fresh material news by 9 a.m. New York time. Entry uses the session open. A close at least 15% above entry schedules a sale at the next open. Each stock can have one open position. Fees, spread and slippage total five basis points per side. The final marks include estimated selling costs. Six positions remained open in each portfolio.

The Profit rule was selected in earlier six-stock testing. The Sharpe candidate was selected using the expanded five-year history. The 14 names were manually chosen, the simulated cash rate is zero, and the opening prices approximate execution. Results are exploratory. A prospective test, a comparable-exposure benchmark and an opening-auction capacity study remain outstanding. On the original six stocks and three-year period, the first news strategy made $7.58, the revised Profit rule made $7,087.54 and SPY made $8,674.42.

## What to open

| Material | Location |
|---|---|
| Final presentation with live-demo slide, and separate script | [Presentation](presentation/) |
| Recompute headline results and trade attribution from the published ledger | [Results notebook](notebooks/portfolio_results.ipynb) |
| Website, saved backtests, trades, daily study outputs, benchmark curves, parameter search and per-stock results | [Dashboard assets](zanista-news-lab/dist/assets/) |
| News filtering, accounting, cash allocation, parameter tuning, five-year replay, stock-level reporting and tests | [Strategy code](zanista-news-lab/research/) |
| News mapping prototype, sample GDELT batch, company map and review outputs | [GDELT prototype](gdelt_reversal/) |
| 2006–2025 price-only SPY experiment, source data, daily calculations, trades, annual statistics and plots | [Price baseline](research_backtest/) |
| Six-stock and SPY price caches; eight additional company price snapshots | [Initial prices](zanista-news-lab/research/) and [expanded prices](market_data/expansion-prices/) |
| WRDS extraction notebook, query builders, mapping and data audits | [WRDS research](ravenpack_research/) |
| Original brief, dashboard screenshots, later four-page brief and literature references | [Reports](reports/), [later brief](zanista-news-lab/dist/assets/research-brief.pdf), [paper notes](zanista-news-lab/research/literature_review.json) |
| Protocol, sensitivity tests, delisting check and earlier baseline limitations | [Validation](zanista-news-lab/VALIDATION.md) and [frozen protocol](zanista-news-lab/research/professor_protocol.json) |

## Reproduce the analysis

1. **Published results.** Run the results notebook from the root or its own folder. Its calculations use Python’s standard library. The notebook reconciles the portfolio balance and trade ledger and calculates daily-return Sharpe and drawdown from the saved equity paths. The chart uses matplotlib.
2. **Tests.** From the root, run the commands below with Python 3.12. Two checks require the original WRDS records or private daily audit and skip if those inputs are absent.
3. **Independent price-only baseline.** Install numpy, pandas and matplotlib and run `python3 research_backtest/backtest.py`. The supplied snapshots allow an offline rerun. See its README for benchmark and risk-free-rate conventions.
4. **Rebuild from licensed news.** Use your own WRDS-entitled environment and the [data guide](ravenpack_research/README.md). Resolve entity mappings as of each date. The [WRDS notebook](ravenpack_research/data/Zanista_Reversal_Ready.ipynb) reads a private watchlist mapping at run time. Keep inputs in the documented sibling directories. The [research README](zanista-news-lab/README.md) documents the original six-stock release. The 14-stock extension uses `five_year_replay.build(..., extra=..., tune_sharpe=True)` with three news exports, the expanded ticker scope, historically valid mappings and the original and expanded price caches. The early bundle supplies CRSP warmup prices and a manifest. The complete five-year licensed inputs are needed to regenerate entries; the stored results can be audited independently.

```sh
python3 -m unittest discover -s zanista-news-lab/research -p 'test_*.py'
python3 -m unittest discover -s gdelt_reversal/tests -p 'test_*.py'
```

## Data access

The submission includes public prototype inputs and the project’s computed portfolio and stock-level results. Raw RavenPack/CRSP exports, per-article sentiment and story IDs, original licensed headlines, historical vendor mappings and private audit logs remain in authorized storage. The access guides describe the licensed files and schemas. Reported profits are simulations and include terminal marks for positions still held.
