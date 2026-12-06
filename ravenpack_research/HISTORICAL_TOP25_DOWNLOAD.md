# Historical top-25 robustness dataset

The export has finished on WRDS and was **downloaded and locally audited on November 23, 2026**.

Local bundle: `~/Downloads/zanista_historical_top25_20261116_155018.zip` (12,095,407 bytes).
Unpacked licensed inputs: `data/historical_top25/`. Aggregate audit: `output/historical_top25_audit.json`. All eight manifest file hashes verified. The delisting audit found **one genuine delisting** and 24 active/end-of-vintage records.
No existing six-company export files were changed.

- WRDS Jupyter root directory: `zanista_historical_top25_20261116_155018/`
- Completed bundle in the same root: `zanista_historical_top25_20261116_155018.zip`
- Size shown by Jupyter: 11.5 MB.
- Existing notebook: `zanista_reversal_export.ipynb` (new cells appended only).
- Actual CRSP cutoff: **2024-12-31**, verified for `crsp` and `crsp_q_stock`.
- This is a separate early-period robustness study; it cannot validate 2025/2026.

## Download and audit

In the authenticated WRDS Jupyter file browser, select the completed ZIP, open its
context menu, and click **Download**. Keep the bundle on the authorized research
machine. The automated Download AX action did not activate; a coordinate fallback
was stopped by user interaction. Browser work was stopped to avoid competing with
the active lecture. Do not keep switching focus without an explicit pause.

After download, run the metadata-only auditor:

```sh
python3 \
  ravenpack_research/audit_historical_universe.py \
  ~/Downloads/zanista_historical_top25_20261116_155018.zip
```

It unpacks to the ignored local directory
`ravenpack_research/data/historical_top25/`, preserving all ZIP members, and writes
only aggregate checks/schema metadata to
`ravenpack_research/output/historical_top25_audit.json`. It never prints raw
records, security identifiers, headlines or sentiment scores. Existing different
files are preserved by refusing an overwrite.

## Verified completed export summary

- 25 frozen historically chosen primary stock listings.
- 8,783 CRSP daily rows, with warm-up beginning August 2023.
- 25 historical mapping-resolved securities, all with news.
- 142,435 RavenPack company-relevance >=90 event rows.
- 25 raw rows in the CRSP delisting table: **not 25 confirmed delistings**.
  CRSP code 100 denotes still active; the local audit reports codes separately.
- Historical names, shares outstanding, corporate distributions and adjustment
  factors are included. Historical securities-lending availability is absent.

Universe selection uses only October 2023 information: US common-share codes
10/11, exchange codes 1/2/3, at least 15 October sessions, October 31 closing price
at least $5, then the top 25 by mean daily dollar volume. One primary share class
per PERMCO is chosen by that formation-period liquidity. Membership is frozen on
October 31, 2023. No later-survival filter is applied. Original formation and price
files were preserved during the news-mapping repair.

## Bundle members

- `formation_members.csv.zip`
- `crsp_daily.csv.zip`
- `historical_names.csv.zip`
- `delistings.csv.zip`
- `distributions.csv.zip`
- `entity_mapping.csv.zip`
- `historical_news_links.csv.zip`
- `news_relevance90.csv.zip`
- `selection.sql`
- `manifest.json`
- `README.txt`

Mapping intersects historical CUSIP/name intervals with RavenPack mapping validity
ranges. News is queried directly from the yearly native RavenPack tables. Only
rows with one unambiguous historical security link are exported; ambiguous or
unmatched rows are counted in the manifest, not guessed. Event rows are not unique
articles or trades.

## Verified/declared schemas

`formation_members`: `permno, permco, formation_adv, formation_sessions,
last_formation_date, formation_last_price, formation_ticker, listing_rank`.

`crsp_daily` (verified accessible source metadata): `cusip, permno, permco, issuno,
hexcd, hsiccd, date, bidlo, askhi, prc, vol, ret, bid, ask, shrout, cfacpr, cfacshr,
openprc, numtrd, retx`.

`delistings` (verified source metadata): `permno, dlstdt, dlstcd, nwperm, nwcomp,
nextdt, dlamt, dlretx, dlprc, dlpdt, dlret, permco, compno, issuno, hexcd, hsiccd,
cusip, acperm, accomp`.

`historical_news_links`: `rp_entity_id, permno, ticker, start, end`.

`news_relevance90`: `rp_entity_id, timestamp_utc, rp_story_id, relevance,
event_sentiment_score, event_relevance, event_similarity_key,
event_similarity_days, category, group, type, sub_type, topic, event_text,
rp_source_id, provider_id, provider_story_id, headline, rp_story_event_index,
news_type, research_permno, research_ticker`.

`historical_names` preserves the source's complete `SELECT *` schema. Required
columns used successfully by the exporter are `permno, namedt, nameendt, ncusip,
ticker`. Read its complete actual header locally after download rather than
assuming additional field names. `distributions` similarly preserves the full
source schema; its queried date field is `exdt`.

## Reproduction

`wrds_historical_universe_export.py` is the full standalone WRDS extractor.
`wrds_resume_historical_news.py` resumes only mapping/news from an already created
formation/price directory, preserving its saved membership and CRSP files. The
initial mapping SQL encountered a driver TypeError with a literal SQL percent
pattern; the repair uses `POSITION('CUSIP' IN UPPER(data_type)) > 0` and completed.

All raw files are licensed. Keep them out of the website repository and hosted
assets. Publish only computed research outputs and aggregate counts. No historical
short availability, lending fee history, empirical execution spreads or verified
point-in-time news-score version is supplied by this bundle.
