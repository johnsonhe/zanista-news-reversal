# Validation and findings - November 23, 2026

This report supersedes the earlier sampled-GDELT validation. All current website strategy results use locally processed RavenPack. The study is a six-company development panel, not a broad-market or truly untouched validation.

## Completed checks

48 automated tests pass, including historical identifier validity, weekend/DST cutoffs, event/article weighting, exact reruns, freshness, signal decay, delayed entry, gross limits, explicit short availability, invalid execution-price rejection, costs, period-end liquidation, account/episode reconciliation, source-data publication boundaries and supporting local story references. Both browser strategy lenses and all six ticker selectors were exercised. All four study periods and the 64-row experiment table/filter were checked. Mobile page width was checked at 390px and desktop at 1440px without whole-page horizontal overflow. Live publication QA caught and fixed a hidden-workspace chart race; resize observers now redraw study, event-age and historical charts on first reveal.

## Protocol and selection

- Full window: November 1, 2023-October 30, 2026; 752 execution intervals.
- Training: 2023-24; validation: 2025; retrospective holdout: January 2-October 30, 2026 (209 intervals).
- Compare no carryover and 1/3/5-session half-lives. Every baseline candidate has only one validation episode; none meets the predeclared minimum of two episodes and five exposed intervals. The fixed fallback h=0 is used. It is not an estimated optimum.
- The same half-life is used for attention and sentiment-only models. No selection on 2026 outcomes.
- The 2026 period was already inspected in v3; it cannot be made truly untouched afterward. The frozen protocol names a forward window from November 17, 2026, but no post-freeze data have been loaded and no forward performance is claimed.

## Retrospective holdout results

| Model | Net profit on $10,000 | Net return | Net Sharpe | Episodes | Active intervals |
|---|---:|---:|---:|---:|---:|
| Sentiment-only reversal | $1.84 | +0.018% | 0.42 | 3 | 4 |
| Attention-weighted reversal | $6.16 | +0.062% | 0.69 | 3 | 4 |
| SPY buy and hold | $1095.96 | +10.960% | 1.09 | Not comparable | 209 |

Attention improves the descriptive Sharpe in this sample, but there are only three episodes. Both variants trail SPY total return and Sharpe. Different average exposure makes raw total returns especially hard to compare: the professor's 2% x signal rule leaves almost all capital in cash. No reliable trading edge is established.

Attention model conditional five-session-block-bootstrap Sharpe interval: -1.67 to 1.85. Constant-return resamples have undefined Sharpe; 982 of 1000 draws have a defined ratio. This does not correct stock/model selection bias or turn overlapping setups into independent events.

## Essential comparisons

| Test, sentiment-only at fallback h=0 | Net return | Net Sharpe | Episodes |
|---|---:|---:|---:|
| Immediate / ordinary costs | +0.018% | 0.42 | 3 |
| One trading day later | +0.039% | 1.00 | 3 |
| Higher costs | +0.009% | 0.21 | 3 |
| Generic price recaps included | -0.024% | -0.35 | 11 |

These are fixed comparisons, not a search for a new primary result. Generic recaps are excluded from the main material-news reversal models. The separate directional-sentiment control is long-only because historical borrow availability is unknown.

## Execution and audit boundary

News windows run between consecutive 9am New York cutoffs, including weekends; exact-cutoff receipts are conservatively deferred. Orders use the following session open. Open-to-open returns are used until the final interval, which ends at the evaluation period's closing liquidation. Each split starts flat and ends at its own close, preventing a 2025 selection from using a 2026 exit. Daily opening prices and dividend adjustments are proxies, not verified intraday fills. Ordinary per-side costs are 2bp half-spread + 2bp slippage + 1bp commission; higher costs are 5 + 10 + 2bp. Gross exposure is capped at 100%; cash and the Sharpe reference earn zero.

Trade episodes can contain daily rebalancing. Episode returns are contributions relative to account value at entry. The chart now positions opening exits at the opening quote and final liquidations at the closing quote.

Full daily D/S, attention counts and supporting story IDs are in the licensed local `../ravenpack_research/output/professor_daily_signals.csv`. The hosted site contains only computed weights, generic event labels, aggregate counts and results. Raw news, individual sentiment records, provider/entity/story IDs and original headlines are not hosted. Input SHA256 and frozen protocol/model checks prevent silent selection/data changes.

## Remaining data-dependent requirements

- The account's inspected CRSP daily and delisting vintage stops December 31, 2024. The completed historical top-25 export has now been downloaded, hash-audited and evaluated for its separate earlier-period check. It cannot supply a 2025/26 broad-universe holdout.
- No historical stock-locate/borrow availability or fee series was identified. Unknown shorts are blocked; fixed financing/borrow cost assumptions only exercise supported accounting paths.
- Independent feed-health logs and an exact vendor archive-release identifier are absent. Suspected empty-feed windows and missing sentiment are flagged; the input archive is hash-versioned.
- A truly untouched forward outcome requires new data received after the frozen research protocol. The website is a frozen research snapshot, not a live signal feed.

## Literature and team-ready brief

`research/literature_review.json` documents Tetlock (2011) on stale news, Da/Engelberg/Gao (2011) on attention, and the fixed 2025 arXiv v6 of Lopez-Lira/Tang on LLM prediction. Two foundational papers and one modern benchmark are distinguished from a claim to three recent state-of-the-art strategies. The four-page PDF has one page per paper and one page for our own strategy results. It identifies what is implemented versus a future LLM comparison.

## Reproduce

```sh
python3 -m pip install -r research/requirements.txt
python3 research/build_release.py
python3 -m unittest discover -s research -p "test_*.py"
python3 research/build_brief.py
node --check dist/assets/app.js
node --check dist/assets/study.js
```

Raw licensed input remains outside this repository. See README.md for paths and the optional historical-universe adapter.

## Completed historical-universe robustness check

Downloaded and hash-audited on Nov 23: 25 listings formed Oct 31, 2023; evaluated 2023-11-01 through 2024-12-31. Includes 1 genuine delisting and 142,435 news/event rows. This is a descriptive earlier-period check, not a 2025/26 validation.

| Setting, ordinary costs | Net profit | Net return | Sharpe | Episodes |
|---|---:|---:|---:|---:|
| Sentiment only | $-3.03 | -0.030% | -0.93 | 4 |
| With attention | $-8.77 | -0.088% | -0.93 | 4 |

Both fixed-setting earlier-period models lose money after costs. Historical company-size and formation-liquidity groups are now included. All 16 half-life/attention/cost combinations are evaluated; they do not replace the frozen primary configuration. Delisting-payoff timing and conversion to cash are disclosed approximations. Original news/CRSP records and the broader daily signal audit remain in the ignored sibling project.
