"""Run in WRDS after supplying SCOPE={entity_id:ticker}; DIRECT_SQL is optional."""
from pathlib import Path
from collections import Counter
import datetime, io, json, re, zipfile
import pandas as pd
import wrds

if 'DIRECT_SQL' in globals():
    sql, removed = DIRECT_SQL, 0
else:
    source = Path.home() / 'web_query_output' / 'omzjqbgktlafjewa.sql'
    sql = source.read_text()
    join_pattern = (r'LEFT JOIN\s*\(\s*SELECT\s+rp_entity_id\s+'
                    r'FROM ravenpack_common\.wrds_rpa_company_mappings\s*\) AS id_table\s+'
                    r'ON ravenpack_dj\.rpa_djpr_equities_\d+\.rp_entity_id = id_table\.rp_entity_id')
    sql, removed = re.subn(join_pattern, '', sql)
    assert removed == 4, 'Unexpected query structure; stop for review.'
assert 'JOIN' not in sql.upper(), 'Mapping joins are not permitted in this export.'
assert set(SCOPE) == set(re.findall(r"'([A-F0-9]{6})'", sql)), 'Company scope mismatch.'
assert sql.lstrip().startswith('SELECT') and not any(word in sql.upper() for word in ['DELETE ', 'UPDATE ', 'INSERT ', 'DROP '])

if 'db' not in globals():
    db = wrds.Connection()
stamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
outdir = Path.home() / ('zanista_reversal_clean_' + stamp)
outdir.mkdir()
(outdir/'news_direct.sql').write_text(sql)
counts = Counter()
focused_counts = Counter()
first_receipt = last_receipt = None
total = focused_total = 0
header = True

with zipfile.ZipFile(outdir/'news_equities.csv.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as all_zip, \
     zipfile.ZipFile(outdir/'news_relevance90.csv.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as focused_zip:
    with all_zip.open('news_equities.csv', 'w', force_zip64=True) as all_raw, \
         focused_zip.open('news_relevance90.csv', 'w', force_zip64=True) as focused_raw:
        with io.TextIOWrapper(all_raw, encoding='utf-8', newline='') as all_text, \
             io.TextIOWrapper(focused_raw, encoding='utf-8', newline='') as focused_text:
            for chunk in db.raw_sql(sql, chunksize=50000, return_iter=True, coerce_float=False):
                chunk = chunk.copy()
                chunk['research_ticker'] = chunk['rp_entity_id'].map(SCOPE)
                assert chunk['research_ticker'].notna().all(), 'Unexpected company in direct export.'
                relevant = chunk[pd.to_numeric(chunk['relevance'], errors='coerce') >= 90]
                chunk.to_csv(all_text, index=False, header=header)
                relevant.to_csv(focused_text, index=False, header=header)
                header = False
                counts.update(chunk['research_ticker'].value_counts().to_dict())
                focused_counts.update(relevant['research_ticker'].value_counts().to_dict())
                total += len(chunk)
                focused_total += len(relevant)
                times = chunk['timestamp_utc'].dropna()
                if len(times):
                    lo, hi = str(times.min()), str(times.max())
                    first_receipt = min(first_receipt, lo) if first_receipt else lo
                    last_receipt = max(last_receipt, hi) if last_receipt else hi
                print('EXPORTED', total, 'event rows;', focused_total, 'with relevance >=90', flush=True)

manifest = {
    'source': 'WRDS ravenpack_dj RPA 1.0 Dow Jones and PR Edition',
    'requested_start': '2023-08-01', 'requested_end': '2026-10-31',
    'mapping_joins_removed': removed,
    'news_variables': 52, 'added_column': 'research_ticker',
    'rows': total, 'rows_by_ticker': dict(counts),
    'company_focused_rows': focused_total, 'company_focused_rows_by_ticker': dict(focused_counts),
    'first_receipt_utc': first_receipt, 'last_receipt_utc': last_receipt,
    'note': 'Native event rows, not distinct articles or trades. No mapping joins. All sentiment directions and novelty levels retained. Company-focused subset requires relevance>=90; major-event and reversal rules are applied later.',
}
(outdir/'export_manifest.json').write_text(json.dumps(manifest, indent=2))
(outdir/'README.txt').write_text('Licensed RavenPack content: retain in your authorized research environment. Do not upload raw content to ChatGPT or unauthorized third-party sites. Two exports: all six-company event rows, and the company-relevance>=90 subset. Company mapping tables were downloaded separately. Event sentiment missing values remain empty; zero remains neutral. SQL queries native tables without the WRDS form mapping join. Date range includes a warm-up period. No trading performance is computed here.\n')
bundle = outdir.with_suffix('.zip')
with zipfile.ZipFile(bundle, 'w', zipfile.ZIP_STORED) as archive:
    for path in outdir.iterdir():
        archive.write(path, path.name)
print('EXPORT_COMPLETE', bundle.name, json.dumps(manifest), flush=True)
