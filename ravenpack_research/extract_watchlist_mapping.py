"""Create a local candidate map; retain validity ranges and flag ambiguous tickers."""
import csv, json, re
from collections import defaultdict
from audit_export import ROOT, TICKERS, reader

source = ROOT/'data/raw/entity_mapping.csv.zip'
candidates = defaultdict(set)
roots = {'AAPL':'appleinc', 'MSFT':'microsoft', 'NVDA':'nvidia',
         'AMD':'advancedmicrodevices', 'TSLA':'tesla', 'BA':'boeing'}
def normalized(text):
    return re.sub('[^a-z0-9]', '', text.lower())
with reader(source) as rows:
    for row in rows:
        value = row.get('data_value', '').strip().upper()
        kind = row.get('data_type', '').strip().lower()
        if value in TICKERS and 'ticker' in kind:
            candidates[value].add(row['rp_entity_id'])

ids = set().union(*candidates.values()) if candidates else set()
out = ROOT/'data/watchlist_mapping_candidates.csv'
count = 0
issuer_matches = defaultdict(set)
with reader(source) as rows, out.open('w', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=rows.fieldnames)
    writer.writeheader()
    for row in rows:
        if row['rp_entity_id'] in ids:
            writer.writerow(row)
            count += 1
            for ticker, root in roots.items():
                if row['rp_entity_id'] in candidates[ticker] and root in normalized(row['data_value']):
                    issuer_matches[ticker].add(row['rp_entity_id'])
resolved = {t: sorted(issuer_matches[t]) for t in TICKERS}
(ROOT/'data/watchlist_entities.json').write_text(json.dumps(resolved, indent=2))
if all(len(resolved[t]) == 1 for t in TICKERS):
    resolved_ids = {resolved[t][0] for t in TICKERS}
    with out.open(newline='') as f, (ROOT/'data/watchlist_mapping.csv').open('w', newline='') as dst:
        rows = csv.DictReader(f)
        writer = csv.DictWriter(dst, fieldnames=rows.fieldnames)
        writer.writeheader()
        for row in rows:
            if row['rp_entity_id'] in resolved_ids:
                writer.writerow(row)
summary = {
    'candidate_entity_counts_by_ticker': {t: len(candidates[t]) for t in TICKERS},
    'mapping_rows_saved': count,
    'issuer_name_match_counts': {t: len(resolved[t]) for t in TICKERS},
    'status': 'Issuer names checked against the requested companies; preserve validity ranges and verify US listing in the price join.',
    'matching': 'Exact ticker value; data_type contains ticker; all historical ranges retained.',
}
(ROOT/'output/watchlist_mapping_audit.json').write_text(json.dumps(summary, indent=2))
print(json.dumps(summary, indent=2))
