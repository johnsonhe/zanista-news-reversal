# GDELT company matching for news reversal

This working prototype collects GDELT news metadata, matches organization mentions
to public-company identifiers and tickers, and prepares a **long-only news-reversal
research screen**. It does not trade positive sentiment or run a momentum strategy.

## What is built

- A dated map of **500 companies / 503 securities**, cross-checked between a public
  S&P 500 constituent snapshot and the SEC ticker/CIK directory.
- **1,108 normalized company-name aliases**, including legal names and conservative
  shortened versions. CIK is stored as a ten-character string, preserving zeros.
- A GDELT archive reader with source hashes, actual local retrieval timestamps,
  headline extraction, organization matching and malformed-record quarantine.
- A company/news export, an ambiguity queue, an unmatched-name queue, and editable
  evidence templates for the reversal research.
- A reversal candidate screen that requires a large negative price shock AND
  reviewed stale negative company news. Missing evidence causes abstention.
- 24 automated tests covering mapping, duplicate handling, timing and signal gates.

## Real-data check on November 15, 2026

The supplied 12:00 UTC GDELT archive contains 382 source rows. The parser accepted
381 and quarantined one with invalid UTF-8. It produced **12 unique company/article
links** across **BA, MA, MSFT and NVDA**. One `best buy` organization mention was
flagged for review. There were 803 unmatched organization mentions; many belong to
governments, private firms or entities outside the selected stock universe.

These numbers measure processing results, **not matching precision or returns**.
GDELT can misidentify organizations, and a correctly identified company may only
be mentioned in passing. A human-labeled sample is still needed to estimate
matching precision and article relevance. This single weekend batch is a smoke
test, not a representative financial-news sample.

The newest advertised archives returned 404 during setup, so this demonstration
uses an earlier available batch. It does not imply continuous feed coverage.

## Start here

Python 3.10 or newer; no third-party packages or API keys are needed for this stage.
Run these commands from the `gdelt_reversal` directory:

```sh
# Rebuild every output from the supplied frozen source files; no network needed.
python3 pipeline.py build

# Download the latest available GDELT batch, then rebuild.
python3 pipeline.py collect
python3 pipeline.py build

# Run the implementation tests.
python3 -m unittest discover -s tests -v
```

`collect` is a one-off command, not a scheduled background process. It checks the
advertised batch and up to four earlier 15-minute batches, records failures and
raises an error if none are available. Missing files must not be counted as
"no news." Supplied company snapshots remain frozen; refresh them in a separate
versioned research directory when updating the universe.

## Useful outputs

| File | Purpose |
|---|---|
| `output/company_map.csv` | Company name, CIK, securities and sector |
| `output/company_map.json` | Full map, aliases, snapshot time and exceptions |
| `output/company_news.csv` | Readable company–article links and headlines |
| `output/company_news.jsonl` | Machine-readable linked records |
| `output/observations.jsonl` | All accepted source observations and match reasons |
| `output/match_review.csv` | Ambiguous names, alias collisions and unresolved share classes |
| `output/unmatched_organizations.csv` | Names for expanding the map after review |
| `output/universe_conflicts.csv` | Constituent/SEC identifier disagreements; currently empty |
| `output/annotation_template.jsonl` | Blank evidence forms; copy before editing |
| `output/ingestion_errors.json` | Quarantined input records |
| `output/summary.json` | Processing counts and limitations |

## How company matching works

1. Join the public constituent list to the SEC directory using **both ticker and
   CIK**. Exclude disagreements instead of silently guessing.
2. Normalize capitalization, punctuation, selected jurisdiction suffixes, and
   company suffixes. Preserve the original names for auditing.
3. Match against GDELT's organization fields, not arbitrary words in a headline.
4. Require a unique company match. Common names such as `Apple`, `Amazon`, `Target`,
   `Meta`, `Visa`, `Oracle` and `Best Buy` need corroboration or review. For example,
   `Apple Inc.` can resolve AAPL; a bare `Apple` mention is not automatically accepted.
5. Preserve multiple share classes. `Alphabet` is associated with GOOG and GOOGL;
   it is flagged until an explicit research preference is supplied. A company
   mention alone does not establish the intended security.

There is no fuzzy matching, substring guessing, automatic subsidiary-to-parent
mapping, or universal "ticker word" matching. This favors precision over coverage.
It deliberately misses some names until aliases are reviewed.

### Adding an alias or choosing a share class

Edit `alias_overrides.json`, then rebuild. Add a source and dates for each decision.
The following is a **format example**, not an enabled mapping:

```json
{
  "aliases": [
    {
      "alias": "REVIEWED COMPANY OR BRAND NAME",
      "cik": "0001652044",
      "valid_from": "2026-11-15",
      "valid_to": null,
      "source_url": "https://verified-source.example/ownership"
    }
  ],
  "ticker_preferences": [
    {
      "cik": "0001652044",
      "preferred_ticker": "GOOGL",
      "valid_from": "2026-11-15",
      "valid_to": null,
      "source_url": "https://verified-source.example/share-classes"
    }
  ]
}
```

An override cannot create a company outside the validated snapshot or choose an
unvalidated share class. Alias collisions still require review. Subsidiary aliases
are a research decision about exposure, not a claim that parent and subsidiary
news have identical price effects.

## Reversal research only

The candidate rule is:

1. For a completed session, calculate the stock's daily return minus SPY's return.
2. Compare it with that stock's previous 60 such daily differences. Require a
   standardized shock of **-2 or lower**. At least 62 aligned closing prices are
   needed to obtain 60 preceding returns plus today's return.
3. Require negative company-specific news that repeats earlier information, with
   no important new facts. Evidence must identify earlier company articles that
   were already available. A repeated headline alone is not sufficient.
4. Veto a candidate if any linked article in the decision window is unreviewed,
   materially new or unclear about materiality. Articles reviewed as irrelevant
   to the company are excluded.
5. Before an eventual next-opening entry, recheck overnight developments. A later
   portfolio implementation should apply the brief's 5% stock / 20% sector /
   100% total limits, a five-session holding period and news-triggered exits.

The current screen produces **research candidates**, not orders or portfolio
weights. Portfolio simulation, exits, costs and return statistics are not yet
implemented for the GDELT strategy. The earlier SPY-only backtest is separate.

### Why tone is not a trading signal

`document_tone` is GDELT's overall article tone. It is not sentiment toward a
particular company, an estimate of fair value, or a probability of reversal.
`company_sentiment`, `stale_information` and `material_new_information` remain
unknown until reviewed. No automatic LLM classification is claimed or run here.

The export also calculates maximum word-set overlap with up to ten preceding
company headlines. The column reports how much actual prior history is available.
This is a headline-repetition feature, **not** proof of stale information. Same-time
observations do not count as prior knowledge. Distinct URLs are retained as separate
coverage; exact URL repeats do not inflate article counts. Syndicated stories with
different URLs still need story clustering for a refined attention measure.

### Inputs for the screen

Price CSV fields:

```text
date,ticker,adj_close,available_at_utc
```

Include SPY and the stocks, enough completed sessions, dividend-adjusted closes and
explicit offset-aware timestamps showing when each close was available. Missing
dates are not silently bridged between a stock and SPY.

Copy `output/annotation_template.jsonl` to a separate reviewed file. Each annotation
needs company relevance, company sentiment, staleness, materiality, earlier story
keys, the time its source text was available, the time of analysis, and a local
UTF-8 text file with its SHA-256 hash and an exact supporting excerpt. Paths are
relative to this project and must stay inside it. Obtain and retain article text
only where access and reuse are permitted; no full article bodies are bundled.

For model annotations, also record `method: "model"`, `model_id` and
`model_training_cutoff_utc`. A documented cutoff preceding the news is a necessary
check, not proof against every form of model contamination. For manual annotations,
use `method: "human_review"`; retrospective human knowledge remains a limitation.

Example command structure (substitute your actual files and decision window):

```sh
python3 pipeline.py screen \
  --prices data/prices.csv \
  --annotations data/reviewed_news.jsonl \
  --session 2026-11-16 \
  --since 2026-11-13T21:15:00Z \
  --cutoff 2026-11-16T21:15:00Z
```

This writes `output/reversal_candidates.json` with supporting story keys and
explicit reasons for abstention. The dates above illustrate a future run; no
November 16 market data or results have been generated. Use an exchange calendar
to choose real completed sessions and decision windows; the screen does not
implement a holiday calendar.

## Timing, data quality and scope

- Archive filenames identify GDELT batches. They do not prove when our system
  could trade. This prototype uses **actual local retrieval time** and the company
  map's availability time. An archive downloaded today cannot create a historical
  trade yesterday. Rebuilds preserve original retrieval times and source hashes.
- Company and index snapshots are current research snapshots, not historical
  membership, ticker histories or delisting coverage. Historical backtesting needs
  separately versioned, point-in-time records.
- The public constituent list is community-maintained, not licensed official S&P
  membership. SEC agreement checks identifiers; it does not certify index membership.
- Quarantined records and missing archives are coverage gaps. They are not neutral
  sentiment. The single sample cannot establish completeness of company news.
- Matching and annotation review must precede performance claims. None of the
  supplied GDELT outputs is a news-reversal Sharpe ratio or return backtest.

## Sources

- [GDELT GKG codebook](https://data.gdeltproject.org/documentation/GDELT-Global_Knowledge_Graph_Codebook-V2.1.pdf)
- [GDELT current-batch index](https://data.gdeltproject.org/gdeltv2/lastupdate.txt)
- [SEC company/ticker/exchange directory](https://www.sec.gov/files/company_tickers_exchange.json)
- [Public S&P 500 constituent dataset](https://github.com/datasets/s-and-p-500-companies)

Original download URLs, timestamps, byte counts and SHA-256 hashes are in
`data/raw/manifest.json`. Code is dependency-free; third-party source data retains
its own terms.
