from pathlib import Path
import json,importlib.metadata
base=Path(__file__).resolve().parent.parent;study=json.loads((base/'dist/assets/professor.json').read_text());meta=json.loads((base/'dist/assets/methodology.json').read_text())
fmt=lambda x:f'{x*100:+.3f}%'
a=study['primary']['major']['test'];b=study['primary']['corroborated']['test'];sp=a['spy']['metrics']
import unittest
test_count=unittest.defaultTestLoader.discover(str(base/'research'),pattern='test_*.py').countTestCases()
lines=['# Validation and findings - November 23, 2026','','This report supersedes the earlier sampled-GDELT validation. All current website strategy results use locally processed RavenPack. The study is a six-company development panel, not a broad-market or truly untouched validation.','','## Completed checks','','44 automated tests pass, including historical identifier validity, weekend/DST cutoffs, event/article weighting, exact reruns, freshness, signal decay, delayed entry, gross limits, explicit short availability, invalid execution-price rejection, costs, period-end liquidation, account/episode reconciliation, source-data publication boundaries and supporting local story references. Both browser strategy lenses and all six ticker selectors were exercised. All four study periods and the 64-row experiment table/filter were checked. Mobile page width was checked at 390px and desktop at 1440px without whole-page horizontal overflow. Live publication QA caught and fixed a hidden-workspace chart race; resize observers now redraw study, event-age and historical charts on first reveal.','','## Protocol and selection','','- Full window: November 1, 2023-October 30, 2026; 752 execution intervals.','- Training: 2023-24; validation: 2025; retrospective holdout: January 2-October 30, 2026 (209 intervals).','- Compare no carryover and 1/3/5-session half-lives. Every baseline candidate has only one validation episode; none meets the predeclared minimum of two episodes and five exposed intervals. The fixed fallback h=0 is used. It is not an estimated optimum.','- The same half-life is used for attention and sentiment-only models. No selection on 2026 outcomes.','- The 2026 period was already inspected in v3; it cannot be made truly untouched afterward. The frozen protocol names a forward window from November 17, 2026, but no post-freeze data have been loaded and no forward performance is claimed.','','## Retrospective holdout results','', '| Model | Net profit on $10,000 | Net return | Net Sharpe | Episodes | Active intervals |','|---|---:|---:|---:|---:|---:|']
for name,r in [('Sentiment-only reversal',a),('Attention-weighted reversal',b)]:
 m=r['metrics'];lines.append(f'| {name} | ${m["profit"]:.2f} | {fmt(m["totalReturn"])} | {m["sharpe"]:.2f} | {m["tradeCount"]} | {m["activeIntervals"]} |')
lines.append(f'| SPY buy and hold | ${sp["profit"]:.2f} | {fmt(sp["totalReturn"])} | {sp["sharpe"]:.2f} | Not comparable | 209 |')
lines += ['', 'Attention improves the descriptive Sharpe in this sample, but there are only three episodes. Both variants trail SPY total return and Sharpe. Different average exposure makes raw total returns especially hard to compare: the professor\'s 2% x signal rule leaves almost all capital in cash. No reliable trading edge is established.','',f'Attention model conditional five-session-block-bootstrap Sharpe interval: {b["uncertainty"]["sharpe95"][0]:.2f} to {b["uncertainty"]["sharpe95"][1]:.2f}. Constant-return resamples have undefined Sharpe; {b["uncertainty"].get("definedSharpeDraws","unknown")} of {b["uncertainty"]["draws"]} draws have a defined ratio. This does not correct stock/model selection bias or turn overlapping setups into independent events.','','## Essential comparisons','','| Test, sentiment-only at fallback h=0 | Net return | Net Sharpe | Episodes |','|---|---:|---:|---:|']
for label,predicate in [('Immediate / ordinary costs',lambda r:not r['delay'] and r['cost']=='ordinary' and not r['recaps']),('One trading day later',lambda r:r['delay']==1 and r['cost']=='ordinary' and not r['recaps']),('Higher costs',lambda r:not r['delay'] and r['cost']=='higher' and not r['recaps']),('Generic price recaps included',lambda r:not r['delay'] and r['cost']=='ordinary' and r['recaps'])]:
 row=next(r for r in study['experiments'] if r['halfLife']==0 and not r['attention'] and predicate(r));m=row['periods']['test']['net'];lines.append(f'| {label} | {fmt(m["totalReturn"])} | {m["sharpe"]:.2f} | {m["tradeCount"]} |')
lines += ['','These are fixed comparisons, not a search for a new primary result. Generic recaps are excluded from the main material-news reversal models. The separate directional-sentiment control is long-only because historical borrow availability is unknown.','','## Execution and audit boundary','','News windows run between consecutive 9am New York cutoffs, including weekends; exact-cutoff receipts are conservatively deferred. Orders use the following session open. Open-to-open returns are used until the final interval, which ends at the evaluation period\'s closing liquidation. Each split starts flat and ends at its own close, preventing a 2025 selection from using a 2026 exit. Daily opening prices and dividend adjustments are proxies, not verified intraday fills. Ordinary per-side costs are 2bp half-spread + 2bp slippage + 1bp commission; higher costs are 5 + 10 + 2bp. Gross exposure is capped at 100%; cash and the Sharpe reference earn zero.','','Trade episodes can contain daily rebalancing. Episode returns are contributions relative to account value at entry. The chart now positions opening exits at the opening quote and final liquidations at the closing quote.','','Full daily D/S, attention counts and supporting story IDs are in the licensed local `../ravenpack_research/output/professor_daily_signals.csv`. The hosted site contains only computed weights, generic event labels, aggregate counts and results. Raw news, individual sentiment records, provider/entity/story IDs and original headlines are not hosted. Input SHA256 and frozen protocol/model checks prevent silent selection/data changes.','','## Remaining data-dependent requirements','','- The account\'s inspected CRSP daily and delisting vintage stops December 31, 2024. A completed historical top-25 export exists on WRDS for a separate earlier-period check; its download/reconciliation status is tracked independently. It cannot supply a 2025/26 broad-universe holdout.','- No historical stock-locate/borrow availability or fee series was identified. Unknown shorts are blocked; fixed financing/borrow cost assumptions only exercise supported accounting paths.','- Independent feed-health logs and an exact vendor archive-release identifier are absent. Suspected empty-feed windows and missing sentiment are flagged; the input archive is hash-versioned.','- A truly untouched forward outcome requires new data received after the frozen research protocol. The website is a frozen research snapshot, not a live signal feed.','','## Literature and team-ready brief','','`research/literature_review.json` documents Tetlock (2011) on stale news, Da/Engelberg/Gao (2011) on attention, and the fixed 2025 arXiv v6 of Lopez-Lira/Tang on LLM prediction. Two foundational papers and one modern benchmark are distinguished from a claim to three recent state-of-the-art strategies. The four-page PDF has one page per paper and one page for our own strategy results. It identifies what is implemented versus a future LLM comparison.','','## Reproduce','','```sh','python3 -m pip install -r research/requirements.txt','python3 research/build_release.py','python3 -m unittest discover -s research -p "test_*.py"','python3 research/build_brief.py','node --check dist/assets/app.js','node --check dist/assets/study.js','```','','Raw licensed input remains outside this repository. See README.md for paths and the optional historical-universe adapter.']
lines=[line.replace('44 automated tests pass',f'{test_count} automated tests pass') for line in lines]
if (base/'dist/assets/historical-study.json').exists():
 h=json.loads((base/'dist/assets/historical-study.json').read_text())
 lines += ['', '## Completed historical-universe robustness check', '', f"Downloaded and hash-audited on Nov 23: {h['universeCount']} listings formed Oct 31, 2023; evaluated {h['start']} through {h['end']}. Includes {h['actualDelistings']} genuine delisting and {h['newsEventRows']:,} news/event rows. This is a descriptive earlier-period check, not a 2025/26 validation.", '', '| Setting, ordinary costs | Net profit | Net return | Sharpe | Episodes |', '|---|---:|---:|---:|---:|']
 for row in h['simulations']:
  if row['primary']:
   m=row['net'];label='With attention' if row['attention'] else 'Sentiment only'
   lines.append(f"| {label} | ${m['profit']:.2f} | {fmt(m['totalReturn'])} | {m['sharpe']:.2f} | {m['tradeCount']} |")
 lines += ['', 'Both fixed-setting earlier-period models lose money after costs. Historical company-size and formation-liquidity groups are now included. All 16 half-life/attention/cost combinations are evaluated; they do not replace the frozen primary configuration. Delisting-payoff timing and conversion to cash are disclosed approximations. Original news/CRSP records and the broader daily signal audit remain in the ignored sibling project.']
 lines=[line.replace('A completed historical top-25 export exists on WRDS for a separate earlier-period check; its download/reconciliation status is tracked independently.', 'The completed historical top-25 export has now been downloaded, hash-audited and evaluated for its separate earlier-period check.') for line in lines]
(base/'VALIDATION.md').write_text('\n'.join(lines)+'\n')
readme='''# Zanista News Reversal Lab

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
'''
(base/'README.md').write_text(readme)
versions={name:importlib.metadata.version(name) for name in ['numpy','matplotlib','reportlab','pypdf']}
(base/'research/requirements.txt').write_text('\n'.join(name+'=='+version for name,version in versions.items())+'\n')
print(json.dumps({'documentation':'updated','dependencies':versions}))
