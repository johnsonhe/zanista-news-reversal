# RavenPack data — ready for news reversal research

Downloaded and checked on **November 16, 2026** through the user's WRDS access. Product: **RPA 1.0 Equities, Dow Jones and PR Edition** (`ravenpack_dj`).

The files cover **August 1, 2023–October 31, 2026** for **AAPL, MSFT, NVDA, AMD, TSLA and BA**. August–October 2023 supplies warm-up history for a three-year evaluation ending in October 2026. WRDS explicitly lists October 31, 2026 as its maximum available date; November news is unavailable in this edition at retrieval time.

## Files to use

| Local file | Contents |
| --- | --- |
| `data/raw/news_equities.csv.zip` | **975,896 company-news records**, all relevance levels |
| `data/raw/news_relevance90.csv.zip` | **110,270 records** where company relevance is at least 90 |
| `data/raw/entity_mapping.csv.zip` | 3,393,463 historical identifier mapping records, with start/end dates |
| `data/raw/source_list.csv.zip` | 105,928 source-reference records |
| `data/raw/taxonomy.csv` | 6,895 event-category definitions |
| `data/watchlist_mapping.csv` | Resolved six-company identifier mappings, preserving historical validity ranges |
| `data/news_direct.sql` | Exact SQL used for the clean export; no mapping joins |
| `data/Zanista_Reversal_Ready.ipynb` | Self-contained notebook for rerunning the export in WRDS Jupyter |
| `output/export_audit.json` | Local integrity, coverage, missing-value and score-range checks |

Both news files contain **52 RavenPack news fields plus `research_ticker`**. Required fields include receipt timestamps, story and provider identifiers, sentiment, company/event relevance, event similarity, category, publisher, headline and event excerpt. Full article bodies are not included. Identifiers remain text; missing sentiment remains empty, while zero remains neutral.

## Company coverage

| Stock | All records | Relevance ≥90 |
| --- | ---: | ---: |
| AAPL | 95,022 | 18,494 |
| MSFT | 625,598 | 16,834 |
| NVDA | 114,083 | 30,412 |
| AMD | 24,137 | 6,936 |
| TSLA | 73,013 | 25,673 |
| BA | 44,043 | 11,921 |

These are company-news/event records, **not distinct articles or trades**. One article can produce several records. The audit separately counts distinct story IDs per company.

## Checks and important limits

The complete local audit found all required columns, all six requested companies, **zero unrelated issuer rows**, and no out-of-range nonmissing scores. The raw receipt range runs from August 1, 2023 at 00:25:00.157 UTC to October 31, 2026 at 23:39:24.411 UTC.

In the relevance ≥90 file, **79,674 records have event sentiment**; **30,596 do not**. Missing sentiment/classification must not be treated as neutral news or silently converted into a trading signal. Keep relevant articles for attention counts, and require available event sentiment for scored signals.

Relevance ≥90 means the company is central to the article. It does **not** establish that the news is major. For the reversal strategy, also evaluate event prominence (the professor suggests ≥70), material event categories, independent coverage and an observable price shock. Preserve repeated coverage and event-age fields so stale-news reversal can be tested. Do not automatically apply the guide's freshness filter or switch this project to momentum.

Before backtesting, deduplicate company/event observations within stories, respect mapping validity dates and choose the intended US listing. Use receipt time with a 9am New York cutoff and a later feasible entry; preserve weekends and holidays. This fixed six-stock demonstration is not a historical S&P 500 universe. Today's historical archive may contain backfilled scores; receipt time alone does not prove the scores existed live on the original date.

## What fixed the download

Chrome blocked the form's result pop-up. More significantly, the WRDS form generated a security-mapping join that multiplied news rows. Even the ID-only form query included a non-distinct mapping join. The clean export was produced in the user's **WRDS Jupyter** session by removing those four joins and selecting directly from the 2023–2026 native news tables. Mapping data is retained separately. The earlier saved web-form queries are diagnostics, not the recommended download route.

Use the self-contained notebook above for future exports. It embeds the verified SQL, writes both news subsets, and prints only progress and aggregate counts. Its chunked retrieval uses the [official WRDS Python API](https://github.com/wharton/wrds/blob/main/wrds/sql.py). `audit_export.py` reruns the local checks without printing news records. `prepare_news.py` optionally produces a single gzip CSV with ticker labels.

## Data handling

Raw content stays on the user's computer and their authorized WRDS environment. Data and outputs are excluded from Git. No raw news was uploaded to the hosted dashboard. The [RavenPack notice on WRDS](https://wrds-www.wharton.upenn.edu/pages/support/manuals-and-overviews/ravenpack/chatgpt-and-ravenpack-data/) prohibits uploading content to ChatGPT or unauthorized third-party platforms. Keep subsequent processing and any sharing within the university's license.

This acquisition does not compute returns, Sharpe ratios or trading results.
