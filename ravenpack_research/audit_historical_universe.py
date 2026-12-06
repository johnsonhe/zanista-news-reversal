"""Unpack and audit the local historical-universe bundle without printing records."""
from pathlib import Path
from collections import Counter
from contextlib import contextmanager
import argparse, csv, io, json, zipfile, hashlib, math

ROOT=Path(__file__).resolve().parent
@contextmanager
def rows(path):
    with zipfile.ZipFile(path) as archive:
        members=[m for m in archive.namelist() if m.endswith('.csv')]
        if len(members)!=1:raise ValueError('Expected one CSV per inner ZIP')
        with archive.open(members[0]) as raw:
            yield csv.DictReader(io.TextIOWrapper(raw,encoding='utf-8-sig'))

def missing(value):return value is None or value.strip().upper() in {'','NA','N/A','NAN','NONE','NULL','.'}

def audit(bundle,dest):
    dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(bundle) as archive:
        for member in archive.infolist():
            if member.is_dir():continue
            if Path(member.filename).name!=member.filename:raise ValueError('Unexpected nested path in research bundle')
            target=dest/member.filename
            if target.exists() and target.read_bytes()!=archive.read(member):raise ValueError('Existing file differs; preserve it before replacing')
            target.write_bytes(archive.read(member))
    manifest=json.loads((dest/'manifest.json').read_text())
    verified_hashes=0
    for name,expected in manifest.get('file_sha256',{}).items():
        with (dest/name).open('rb') as raw:actual=hashlib.file_digest(raw,'sha256').hexdigest()
        if actual!=expected:raise ValueError('Research bundle hash mismatch')
        verified_hashes+=1
    summary={k:manifest.get(k) for k in ['actual_end','members','price_rows','delisting_rows','mapped_securities','securities_with_news','news_event_rows','news_status','ambiguous_news_rows_excluded','unmatched_news_rows_excluded']}
    summary['verified_file_hashes']=verified_hashes
    with rows(dest/'formation_members.csv.zip') as records:
        summary['formation_member_fields']=records.fieldnames
        member_count=sum(1 for _ in records)
    summary['formation_members_count_verified']=member_count
    with rows(dest/'crsp_daily.csv.zip') as records:
        summary['price_fields']=records.fieldnames
        nulls=Counter(); dates=[]; count=0;nonpositive_open=negative_close=invalid_return=zero_adjustment=0
        for row in records:
            count+=1;dates.append(row['date'])
            try:nonpositive_open+=float(row['openprc'])<=0
            except (ValueError,TypeError):pass
            try:negative_close+=float(row['prc'])<0
            except (ValueError,TypeError):pass
            try:invalid_return+=not math.isfinite(float(row['ret'])) or float(row['ret']) < -1
            except (ValueError,TypeError):pass
            try:zero_adjustment+=float(row['cfacpr'])<=0
            except (ValueError,TypeError):pass
            for field in ['openprc','prc','ret','retx','vol','shrout','cfacpr','cfacshr']:
                if missing(row.get(field)):nulls[field]+=1
        summary.update(price_rows_verified=count,first_price_date=min(dates),last_price_date=max(dates),missing_price_fields=dict(nulls),nonpositive_open_rows=nonpositive_open,negative_quoted_close_rows=negative_close,invalid_nonmissing_return_rows=invalid_return,nonpositive_adjustment_factor_rows=zero_adjustment)
    with rows(dest/'delistings.csv.zip') as records:
        codes=Counter();actual=active=unknown=0
        for row in records:
            code=row.get('dlstcd','').strip()
            try:code=str(int(float(code)))
            except (ValueError,TypeError):unknown+=1
            codes[code]+=1
            if code=='100':active+=1
            elif code.isdigit() and int(code)>=200:actual+=1
        summary.update(delisting_code_counts=dict(codes),active_end_vintage_records=active,genuine_delisting_records=actual,unknown_delisting_code_records=unknown)
    with rows(dest/'news_relevance90.csv.zip') as records:
        summary['news_fields']=records.fieldnames
        counts=Counter(); count=0;nulls=Counter(); dates=[]
        for row in records:
            count+=1;counts[row['research_permno']]+=1;dates.append(row['timestamp_utc'])
            for field in ['event_sentiment_score','event_relevance','event_similarity_days']:
                if missing(row.get(field)):nulls[field]+=1
        summary.update(news_rows_verified=count,securities_with_news_verified=len(counts),first_news_receipt=min(dates),last_news_receipt=max(dates),missing_news_fields=dict(nulls))
    with rows(dest/'historical_news_links.csv.zip') as records:
        summary['historical_link_fields']=records.fieldnames
    with rows(dest/'historical_names.csv.zip') as records:
        summary['historical_name_fields']=records.fieldnames
    (ROOT/'output/historical_top25_audit.json').write_text(json.dumps(summary,indent=2))
    print(json.dumps(summary,indent=2))
    return summary

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('bundle',type=Path);parser.add_argument('--dest',type=Path,default=ROOT/'data/historical_top25');args=parser.parse_args()
    audit(args.bundle,args.dest)
