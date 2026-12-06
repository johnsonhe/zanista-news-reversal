"""Local-only export checks. Never print news text or individual identifiers."""
from pathlib import Path
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv, io, json, zipfile, hashlib

ROOT = Path(__file__).resolve().parent
TICKERS = ['AAPL', 'MSFT', 'NVDA', 'AMD', 'TSLA', 'BA']
REQUIRED = {'rp_entity_id', 'timestamp_utc', 'rp_story_id',
            'event_sentiment_score', 'relevance', 'event_relevance',
            'event_similarity_key', 'event_similarity_days', 'category',
            'rp_source_id', 'provider_story_id', 'headline', 'event_text'}
MISSING = {'', '.', 'NA', 'N/A', 'NULL', 'NAN', 'NONE'}

@contextmanager
def reader(path):
    if path.suffix == '.zip':
        with zipfile.ZipFile(path) as archive:
            members = [n for n in archive.namelist() if n.endswith('.csv')]
            if len(members) != 1:
                raise ValueError('Expected exactly one CSV in export ZIP')
            with archive.open(members[0]) as raw:
                yield csv.DictReader(io.TextIOWrapper(raw, encoding='utf-8-sig'))
    else:
        with path.open(encoding='utf-8-sig', newline='') as raw:
            yield csv.DictReader(raw)

def audit(path):
    with path.open('rb') as raw:
        digest = hashlib.file_digest(raw, 'sha256').hexdigest()
    result = {'file': path.name, 'bytes': path.stat().st_size, 'sha256': digest}
    n = 0
    nulls = Counter()
    counts = Counter()
    invalid_scores = Counter()
    counts_by_year = Counter()
    stories = defaultdict(set)
    unrelated = 0
    minimum = maximum = None
    identity_file = ROOT/'data/watchlist_entities.json'
    identities = json.loads(identity_file.read_text()) if identity_file.exists() else {}
    reverse = {values[0]: ticker for ticker, values in identities.items() if len(values) == 1}
    with reader(path) as rows:
        fields = rows.fieldnames or []
        result['columns'] = fields
        canonical_fields = [field.lower() for field in fields]
        rows.fieldnames = canonical_fields
        is_news = 'timestamp_utc' in canonical_fields
        for row in rows:
            n += 1
            if is_news:
                stamp = row.get('timestamp_utc', '').strip()
                if stamp:
                    minimum = min(minimum, stamp) if minimum else stamp
                    maximum = max(maximum, stamp) if maximum else stamp
                    counts_by_year[stamp[:4]] += 1
                for field in REQUIRED:
                    if row.get(field, '').strip().upper() in MISSING:
                        nulls[field] += 1
                for field, low, high in [('event_sentiment_score', -1, 1),
                                         ('relevance', 0, 100), ('event_relevance', 0, 100),
                                         ('event_similarity_days', 0, 365)]:
                    value = row.get(field, '').strip()
                    if value.upper() not in MISSING:
                        try:
                            if not low <= float(value) <= high:
                                invalid_scores[field] += 1
                        except ValueError:
                            invalid_scores[field] += 1
                ticker = reverse.get(row.get('rp_entity_id', '').strip(), row.get('ticker', '').strip().upper())
                if ticker in TICKERS:
                    counts[ticker] += 1
                    if row.get('rp_story_id', '').strip().upper() not in MISSING:
                        stories[ticker].add(row['rp_story_id'])
                else:
                    unrelated += 1
        result['rows'] = n
        if is_news:
            result.update(missing_required_columns=sorted(REQUIRED-set(canonical_fields)),
                          first_receipt_utc=minimum, last_receipt_utc=maximum,
                          missing_values=dict(nulls), invalid_score_values=dict(invalid_scores),
                          rows_by_receipt_year=dict(counts_by_year), rows_by_requested_ticker=dict(counts),
                          unique_stories_by_ticker={t: len(stories[t]) for t in TICKERS},
                          unrelated_issuer_rows=unrelated,
                          missing_requested_tickers=[t for t in TICKERS if not counts[t]])
    return result

if __name__ == '__main__':
    summaries = [audit(path) for path in sorted((ROOT/'data/raw').glob('*'))
                 if path.suffix in {'.csv', '.zip'}]
    (ROOT/'output').mkdir(exist_ok=True)
    (ROOT/'output/export_audit.json').write_text(json.dumps(summaries, indent=2))
    for item in summaries:
        print(item['file'], 'rows:', item['rows'], 'columns:', len(item['columns']))
        if 'missing_required_columns' in item:
            print('Missing required columns:', item['missing_required_columns'])
            print('Receipt range:', item['first_receipt_utc'], item['last_receipt_utc'])
            print('Rows by requested ticker:', item['rows_by_requested_ticker'])
