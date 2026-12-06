# Zanista News Reversal Lab

This private static dashboard implements the professor's daily sentiment/attention
research framework around a material-news reversal strategy. It supersedes the
old sampled-GDELT experiment. Six stocks: AAPL, MSFT, NVDA, AMD, TSLA and BA.

## Current deliverables

- `dist/index.html`: shared-portfolio study, 64 configurations, period selectors,
  source/event/liquidity diagnostics, requirement audit and per-stock charts.
- `dist/assets/research-brief.pdf`: exactly four pages; three paper reviews and
  one computed strategy-results page. A copy is generated in `output/pdf/`.
- `dist/assets/professor.json`: complete computed study with costs, turnover,
  exposure, beta, long/short contributions and bootstrap uncertainty.
- `dist/assets/daily-signals.csv`: computed weights, aggregate attention and
  coverage flags; licensed D/S and story references are kept locally.
- `VALIDATION.md`: tested invariants, results, scope and outstanding data needs.

## Data and reproduction

Use Python 3.12 and the pinned `research/requirements.txt`. The main build reads
licensed files **outside** this repository:

- `../ravenpack_research/data/raw/news_relevance90.csv.zip`
- `../ravenpack_research/data/watchlist_entities.json`
- `../ravenpack_research/data/watchlist_mapping.csv`

The focus export contains 110,270 high-company-relevance event rows from the
975,896-row six-company export. Rows are not unique articles. Receipt coverage
runs Aug 2023-Oct 2026; test prices stop at the last covered trading session,
October 30, 2026. Missing sentiment remains missing, not a neutral article score.

```sh
python3 -m pip install -r research/requirements.txt
python3 research/build_release.py
python3 -m unittest discover -s research -p 'test_*.py'
python3 research/build_brief.py
node --check dist/assets/app.js
node --check dist/assets/study.js
python3 -m http.server 8766 --bind 127.0.0.1 --directory dist
```

The frozen protocol is `research/professor_protocol.json`; the frozen model is
`research/selected_model.json`. A different input hash or selection requires an
explicitly versioned study. Do not silently overwrite these files to obtain a
more attractive result. Training is 2023-24; validation 2025; the 2026 holdout is
retrospective because its prices had been viewed in an earlier prototype.
No new post-freeze forward observations are loaded.

## Trading rule

News received between consecutive 9am New York cutoffs, including weekends,
feeds article scores (distinct events averaged within each article) and then a
daily company average. Use relevance >=90, event relevance >=70, similarity days
>=1, and a matching material event/headline for the primary reversal model.
Negative daily material sentiment plus a prior >=3% price decline and
stock-minus-SPY return Z <=-2 starts long reversal exposure. The Z reference uses
only the prior 60 sessions. Attention counts relevant articles, including
unscored follow-ups, against the previous 60 sessions.

Daily size is 2% x the negative smoothed signal. Compare half-lives 0,1,3,5.
Attention multiplies weights by 1 + clipped positive attention Z (range 1-3).
Select on validation only, requiring at least two episodes and five exposed
intervals. The current validation contains only one episode for every half-life,
so the predefined no-carryover fallback is used. Both primary models share it.

Orders rebalance at session opens; returns are open-to-open, with liquidation at
the final evaluation close. Weights decay instead of being renormalized to full
investment. Gross exposure <=100%, cash return and Sharpe reference 0%.
Opening quotes and dividend adjustments are daily-data proxies, not verified
intraday fills. Ordinary costs per side: 2bp spread + 2bp slippage + 1bp commission.
Higher-cost sensitivity: 5 + 10 + 2bp. The short-capable engine blocks unknown
borrow availability; current strategies are long-only.

The shared portfolio has one $10,000 capital base across six stocks. Individual
chart sleeves are separate $10,000 single-stock tests using the same 2% sizing;
do not add their ending balances and label that a $10,000 portfolio.

## License boundary

Keep raw RavenPack/CRSP records, identifiers, original headlines, individual scores
and source taxonomy local or on authorized WRDS infrastructure. No raw licensed
file belongs in Git, `dist/`, a hosted download, or an external LLM request.
Our computed trading results, generic labels and aggregate counts are hosted.
The detailed local audit is `../ravenpack_research/output/professor_daily_signals.csv`.
Tests reject licensed record fields and original headlines relabeled as public
news titles. Input and price file hashes are in `dist/assets/provenance.json`.

## Historical-universe robustness adapter

`research/historical_robustness.py` consumes the separately formed October-2023
liquid top-25 CRSP/RavenPack bundle in ignored sibling `data/historical_top25/`.
The existing account CRSP vintage stops Dec 31, 2024. This adapter's early-period
study is separate from the six-company recent holdout, retains later delistings
when present, and refuses missing terminal payoffs or invalid execution inputs.
See `../ravenpack_research/HISTORICAL_TOP25_DOWNLOAD.md` for the completed WRDS
bundle and `audit_historical_universe.py` for safe local import.

## Legacy scripts

`research/build_data.py` is reusable legacy price/accounting code; its direct
entry point rebuilds the old GDELT experiment. `research/ravenpack_backtest.py`
is the superseded fixed-five-session prototype. Run **professor_framework.py**
for the current dashboard. GDELT was useful as a free public prototype; it no
longer generates the displayed strategy signals.

## Hosting

Preserve `.openai/hosting.json` site identity and the owner-only audience. Package
`dist/` with the Sites source helper from the exact pushed source commit. No
licensed local audit is included in the deployment archive.
