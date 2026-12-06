"""Filter the raw export to verified issuers on this computer, without printing content."""
import csv, gzip, json
from collections import Counter, defaultdict
from audit_export import ROOT, TICKERS, REQUIRED, reader

entities = json.loads((ROOT/'data/watchlist_entities.json').read_text())
if any(len(entities.get(t, [])) != 1 for t in TICKERS):
    raise SystemExit('Resolve ambiguous or missing company identities first.')
reverse = {entities[t][0]: t for t in TICKERS}
source = ROOT/'data/raw/news_equities.csv.zip'
destination = ROOT/'data/news_six_issuers.csv.gz'
kept = Counter()
stories = defaultdict(set)
ranges = {}
discarded = total = 0
with reader(source) as rows, gzip.open(destination, 'wt', encoding='utf-8', newline='', compresslevel=3) as out:
    original = rows.fieldnames or []
    rows.fieldnames = [name.lower() for name in original]
    if REQUIRED - set(rows.fieldnames):
        raise SystemExit('Required news fields missing; consult export audit.')
    writer = csv.DictWriter(out, fieldnames=['research_ticker'] + [name for name in rows.fieldnames if name != 'research_ticker'])
    writer.writeheader()
    for row in rows:
        total += 1
        ticker = reverse.get(row['rp_entity_id'].strip())
        if ticker is None:
            discarded += 1
            continue
        writer.writerow({**row, 'research_ticker': ticker})
        kept[ticker] += 1
        stories[ticker].add(row['rp_story_id'])
        stamp = row['timestamp_utc']
        if stamp:
            lo, hi = ranges.get(ticker, (stamp, stamp))
            ranges[ticker] = (min(lo, stamp), max(hi, stamp))

report = {
    'raw_rows': total, 'unrelated_issuer_rows_removed': discarded,
    'event_rows_by_ticker': {t: kept[t] for t in TICKERS},
    'unique_stories_by_ticker': {t: len(stories[t]) for t in TICKERS},
    'receipt_ranges_by_ticker': ranges,
    'file': destination.name,
    'note': 'All sentiment, relevance and novelty observations retained. Event rows are not trade or article counts. This is an issuer-filtered raw input, not a backtest.',
}
(ROOT/'output/news_preparation_audit.json').write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
