"""Auditable GDELT company matching and long-only news-reversal research.
Python 3.10+, standard library only. No brokerage or order submission code.
"""
from __future__ import annotations
import argparse, collections, csv, hashlib, html, io, json, math, re, statistics
import unicodedata, urllib.parse, urllib.request, zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
RAW = ROOT / 'data/raw'
OUT = ROOT / 'output'
SOURCES = {
    'sec_companies.json': 'https://www.sec.gov/files/company_tickers_exchange.json',
    'constituents.csv': 'https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv',
    'lastupdate.txt': 'https://data.gdeltproject.org/gdeltv2/lastupdate.txt',
}
# These organization strings can easily refer to ordinary words, people or places.
AMBIGUOUS = set('apple amazon target meta visa oracle gap block mosaic progressive principal fox caterpillar everest paramount delta united brown best buy on semiconductor'.split())
AMBIGUOUS |= {'best buy', 'booking', 'church and dwight', 'the mosaic', 'mosaic company'}
STOP = set('a an the and or for to of in on at by with from as is are was were be this that its it says said new'.split())

def utc(value: str) -> datetime:
    d = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if d.tzinfo is None:
        raise ValueError('Timestamps must include UTC offset: '+value)
    return d.astimezone(timezone.utc)

def now(): return datetime.now(timezone.utc).isoformat()
def digest(data): return hashlib.sha256(data).hexdigest()
def read_json(path): return json.loads(Path(path).read_text())
def write_json(path, obj):
    path=Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False)+'\n')
def write_jsonl(path, rows):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows))
def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
def write_csv(path, rows, fields):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
        for row in rows:
            w.writerow({k:json.dumps(v) if isinstance(v,(list,dict)) else v for k,v in row.items() if k in fields})

def normalize(name):
    name=unicodedata.normalize('NFKD',html.unescape(name)).encode('ascii','ignore').decode().lower()
    name=re.sub(r'\(class\s+[^)]+\)','',name)
    name=re.sub(r'\s*[/\\](?:[a-z]{2}|new)[/\\]?\s*$','',name)
    name=name.replace('&',' and ').replace("'",'').replace('’','')
    name=re.sub(r'[^a-z0-9]+',' ',name)
    return ' '.join(name.split())

def base_name(name):
    words=normalize(name).split()
    while words and words[-1] in {'inc','incorporated','corp','corporation','co','company','ltd','limited','plc'}:
        words.pop()
    return ' '.join(words)

def symbol(s): return s.upper().replace('.','-')

def fetch(url, destination):
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'application/json,text/plain,*/*'})
    with urllib.request.urlopen(req,timeout=45) as r: data=r.read()
    destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
    destination.write_bytes(data)
    return {'url':url,'retrieved_at':now(),'sha256':digest(data),'bytes':len(data)}

def download_sources():
    manifest=read_json(RAW/'manifest.json') if (RAW/'manifest.json').exists() else {}
    for filename,url in SOURCES.items():
        if not (RAW/filename).exists(): manifest[filename]=fetch(url,RAW/filename)
    write_json(RAW/'manifest.json',manifest)
    return manifest

def collect_latest():
    """Fetch advertised GKG, falling back to up to four earlier 15-minute batches.
    Local files are immutable: repeat calls preserve original retrieval time.
    """
    manifest=download_sources()
    # The discovery file is mutable; archives remain immutable.
    manifest['lastupdate.txt']=fetch(SOURCES['lastupdate.txt'],RAW/'lastupdate.txt')
    line=next(line for line in (RAW/'lastupdate.txt').read_text().splitlines() if '.gkg.csv.zip' in line)
    url=line.split()[-1].replace('http:','https:')
    stamp=datetime.strptime(url.rsplit('/',1)[1][:14],'%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
    errors=[]
    for offset in range(5):
        name=(stamp-timedelta(minutes=15*offset)).strftime('%Y%m%d%H%M%S')+'.gkg.csv.zip'
        if (RAW/name).exists(): return RAW/name
        try:
            manifest[name]=fetch('https://data.gdeltproject.org/gdeltv2/'+name,RAW/name)
            with zipfile.ZipFile(RAW/name) as z:
                if z.testzip(): raise ValueError('Corrupt archive')
            manifest[name]['fallback_minutes']=15*offset
            write_json(RAW/'manifest.json',manifest)
            return RAW/name
        except Exception as exc: errors.append({'batch':name,'error':str(exc)})
    write_json(OUT/'collection_errors.json',errors)
    raise RuntimeError('No advertised/recent batch available. See collection_errors.json; do not treat this as no news.')

def build_map(sec, constituents, snapshot_at):
    fields=sec['fields']; records=[dict(zip(fields,row)) for row in sec['data']]
    by_symbol=collections.defaultdict(list)
    for r in records: by_symbol[symbol(r['ticker'])].append(r)
    entities={}; conflicts=[]
    for r in constituents:
        ticker=symbol(r['Symbol']); cik=str(int(r['CIK'])).zfill(10)
        hits=[s for s in by_symbol[ticker] if str(int(s['cik'])).zfill(10)==cik]
        if len(hits)!=1:
            conflicts.append({'ticker':ticker,'constituent_cik':cik,'reason':'SEC ticker/CIK mismatch or nonunique','sec_candidates':by_symbol[ticker]})
            continue
        s=hits[0]
        ent=entities.setdefault(cik,{'cik':cik,'legal_name':s['name'],'tickers':[], 'names':[], 'sectors':[]})
        ent['tickers'].append(ticker);ent['names'] += [s['name'],r['Security']]
        ent['sectors'].append(r['GICS Sector'])
    aliases=collections.defaultdict(set)
    for cik,e in entities.items():
        for name in e['names']:
            for alias in {normalize(name),base_name(name)}:
                if alias: aliases[alias].add(cik)
        for key in ('tickers','names','sectors'):e[key]=sorted(set(e[key]))
    return {'snapshot_at_utc':snapshot_at,'scope':'S&P-derived public snapshot cross-checked against SEC; NOT historical index membership',
            'entities':entities,'aliases':{k:sorted(v) for k,v in sorted(aliases.items())},'conflicts':conflicts}

def match_organizations(names, company_map):
    result=[]; aliases=company_map['aliases']; entities=company_map['entities']
    # Exact legal-name matches within this article can corroborate an ambiguous short name.
    corroborated=set()
    for name in names:
        key=normalize(name); ciks=aliases.get(key,[])
        if key not in AMBIGUOUS and len(ciks)==1:corroborated.add(ciks[0])
    for name in sorted(set(names)):
        key=normalize(name); ciks=aliases.get(key,[])
        ticks=sorted({t for c in ciks for t in entities[c]['tickers']})
        row={'organization':name,'normalized_alias':key,'candidate_ciks':ciks,'candidate_tickers':ticks,'ticker':None,'cik':None}
        if not ciks: row['status']='unmatched'
        elif len(ciks)>1: row['status']='alias_collision_review'
        elif key in AMBIGUOUS and ciks[0] not in corroborated:row['status']='ambiguous_name_review'
        elif len(ticks)!=1 and not entities[ciks[0]].get('preferred_ticker'):
            row['status']='share_class_review';row['cik']=ciks[0]
        else:
            row.update(status='matched',cik=ciks[0],ticker=entities[ciks[0]].get('preferred_ticker',ticks[0]))
        row['rule']='exact_normalized_organization_alias; no fuzzy or raw-ticker guessing'
        result.append(row)
    return result

def apply_overrides(company_map, overrides):
    """Explicitly sourced, dated additions only; never guesses subsidiaries."""
    date=utc(company_map['snapshot_at_utc']).date().isoformat()
    company_map['applied_overrides']=[]
    for item in overrides.get('aliases',[])+overrides.get('ticker_preferences',[]):
        if not item.get('source_url') or not item.get('valid_from'):
            raise ValueError('Overrides require source_url and valid_from')
        if not (item['valid_from']<=date and (not item.get('valid_to') or date<=item['valid_to'])):continue
        cik=item['cik']
        if cik not in company_map['entities']:raise ValueError('Override CIK absent from validated universe')
        if 'alias' in item:
            key=normalize(item['alias'])
            company_map['aliases'][key]=sorted(set(company_map['aliases'].get(key,[]))|{cik})
        else:
            ticker=symbol(item['preferred_ticker'])
            if ticker not in company_map['entities'][cik]['tickers']:raise ValueError('Preference is not a validated share class')
            company_map['entities'][cik]['preferred_ticker']=ticker
        company_map['applied_overrides'].append(item)
    return company_map

def canonical_url(url):
    p=urllib.parse.urlsplit(url)
    if p.scheme not in ('http','https') or not p.netloc:return url.strip()
    # Preserve query parameters that may identify distinct articles.
    query=[(k,v) for k,v in urllib.parse.parse_qsl(p.query,keep_blank_values=True)
           if not k.lower().startswith('utm_') and k.lower() not in {'fbclid','gclid'}]
    return urllib.parse.urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path,urllib.parse.urlencode(query),''))

def parse_gkg(fields, retrieved_at):
    if len(fields)!=27:raise ValueError(f'Expected 27 GKG columns, found {len(fields)}')
    batch=datetime.strptime(fields[0].split('-')[0],'%Y%m%d%H%M%S').replace(tzinfo=timezone.utc)
    receipt=utc(retrieved_at)
    if batch>receipt:raise ValueError('GDELT batch is later than local retrieval')
    organizations=set(filter(None,fields[13].split(';')))
    for item in fields[14].split(';'):
        if not item:continue
        name,sep,offset=item.rpartition(',')
        if sep and offset.isdigit():organizations.add(name)
    # Merge capitalization variants while retaining human-readable text.
    organizations=list({normalize(n):n for n in sorted(organizations)}.values())
    title_match=re.search(r'<PAGE_TITLE>(.*?)</PAGE_TITLE>',fields[26],re.S)
    title=html.unescape(title_match.group(1)) if title_match else ''
    url=canonical_url(fields[4]);article_key=digest(url.encode())
    tone=None
    try:
        val=float(fields[15].split(',')[0]);tone=val if math.isfinite(val) else None
    except ValueError:pass
    return {'gkg_id':fields[0], 'article_key':article_key, 'url':url,'source':fields[3],
        'gdelt_batch_utc':batch.isoformat(),'available_at_utc':receipt.isoformat(),
        'timing_basis':'actual local retrieval; not claimed historical receipt',
        'title':title,'title_sha256':digest(title.encode()),'organizations':organizations,
        'document_tone':tone,'company_sentiment':None,'material_new_information':None}

def ingest(archives, company_map, manifest):
    rows=[];errors=[];seen_ids=set()
    for path in archives:
        path=Path(path)
        if path.name not in manifest:raise ValueError('Missing archive provenance: '+path.name)
        meta=manifest[path.name]
        if digest(path.read_bytes())!=meta['sha256']:raise ValueError('Archive hash mismatch: '+path.name)
        with zipfile.ZipFile(path) as z:
            if len(z.namelist())!=1:raise ValueError('Expected one file inside GKG archive')
            csv.field_size_limit(10_000_000)
            for line,raw_line in enumerate(z.open(z.namelist()[0]),1):
                try:
                    fields=next(csv.reader([raw_line.decode('utf-8')],delimiter='\t',quoting=csv.QUOTE_NONE))
                    rec=parse_gkg(fields,meta['retrieved_at'])
                except (ValueError,UnicodeError,csv.Error) as exc:
                    errors.append({'archive':path.name,'line':line,'error':str(exc)});continue
                if rec['gkg_id'] in seen_ids:continue
                seen_ids.add(rec['gkg_id'])
                rec['matches']=match_organizations(rec['organizations'],company_map)
                rec['mapping_snapshot_at_utc']=company_map['snapshot_at_utc']
                # Matching is available only after both the directory and news are locally present.
                rec['available_at_utc']=max(utc(rec['available_at_utc']),utc(company_map['snapshot_at_utc'])).isoformat()
                rows.append(rec)
    return sorted(rows,key=lambda r:(r['available_at_utc'],r['gkg_id'])),errors

def tokens(text):return set(normalize(text).split())-STOP
def title_similarity(a,b):
    x,y=tokens(a),tokens(b)
    return len(x&y)/len(x|y) if x and y else None

def company_rows(observations):
    """One URL/company observation; exact repeats don't inflate attention.
    Updated versions stay in observations.jsonl; this export retains first observed URL.
    """
    rows=[];seen=set();history=collections.defaultdict(list)
    for obs in sorted(observations,key=lambda x:(utc(x['available_at_utc']),x['gkg_id'])):
        ciks={m['cik']:m['ticker'] for m in obs['matches'] if m['status']=='matched'}
        for cik,ticker in sorted(ciks.items()):
            key=(obs['article_key'],cik)
            if key in seen:continue
            seen.add(key)
            prior=[r for r in history[cik] if utc(r['available_at_utc'])<utc(obs['available_at_utc'])][-10:]
            scores=[title_similarity(obs['title'],r['title']) for r in prior]
            scores=[v for v in scores if v is not None]
            row={k:obs[k] for k in ['article_key','gkg_id','url','source','title','title_sha256','gdelt_batch_utc','available_at_utc','document_tone']}
            row.update(cik=cik,ticker=ticker,prior_headlines=len(prior),max_prior_title_similarity=max(scores) if scores else None,
                       company_sentiment=None,stale_information=None,material_new_information=None,
                       reversal_status='needs_company_text_review_and_price_shock')
            history[cik].append(row);rows.append(row)
    return rows

def export_pipeline():
    manifest=read_json(RAW/'manifest.json')
    with (RAW/'constituents.csv').open() as f:constituents=list(csv.DictReader(f))
    snapshot=max(manifest[n]['retrieved_at'] for n in ['sec_companies.json','constituents.csv'])
    company_map=build_map(read_json(RAW/'sec_companies.json'),constituents,snapshot)
    if (ROOT/'alias_overrides.json').exists():
        company_map=apply_overrides(company_map,read_json(ROOT/'alias_overrides.json'))
    archives=sorted(RAW.glob('*.gkg.csv.zip'))
    if not archives:raise ValueError('No GKG archives downloaded')
    observations,errors=ingest(archives,company_map,manifest)
    matched=company_rows(observations)
    review=[{'gkg_id':o['gkg_id'],'url':o['url'],'title':o['title'],**m} for o in observations for m in o['matches'] if m['status'] not in {'matched','unmatched'}]
    unmatched=collections.Counter(m['organization'] for o in observations for m in o['matches'] if m['status']=='unmatched')
    write_json(OUT/'company_map.json',company_map)
    write_jsonl(OUT/'observations.jsonl',observations)
    write_jsonl(OUT/'company_news.jsonl',matched)
    template=[{'article_key':r['article_key'],'cik':r['cik'],'ticker':r['ticker'],'title':r['title'],'url':r['url'],
        'method':'human_review','analysis_at_utc':None,'text_available_at_utc':None,'text_path':None,'text_sha256':None,
        'evidence_excerpt':None,'prior_article_keys':[],'company_relevant':None,'company_sentiment':None,
        'stale_information':None,'material_new_information':None} for r in matched]
    write_jsonl(OUT/'annotation_template.jsonl',template)
    write_csv(OUT/'company_news.csv',matched,['ticker','cik','title','url','source','available_at_utc','gdelt_batch_utc','document_tone','company_sentiment','prior_headlines','max_prior_title_similarity','reversal_status','article_key','gkg_id'])
    write_csv(OUT/'match_review.csv',review,['organization','status','candidate_tickers','candidate_ciks','title','url','gkg_id'])
    write_csv(OUT/'company_map.csv',list(company_map['entities'].values()),['cik','legal_name','tickers','names','sectors'])
    write_csv(OUT/'universe_conflicts.csv',company_map['conflicts'],['ticker','constituent_cik','reason','sec_candidates'])
    write_csv(OUT/'unmatched_organizations.csv',[{'organization':n,'count':c} for n,c in unmatched.most_common()],['organization','count'])
    write_json(OUT/'ingestion_errors.json',errors)
    statuses=collections.Counter(m['status'] for o in observations for m in o['matches'])
    summary={'created_at_utc':now(),'constituent_snapshot_rows':len(constituents),
        'companies_with_SEC_agreement':len(company_map['entities']),
        'securities_with_SEC_agreement':sum(len(e['tickers']) for e in company_map['entities'].values()),
        'excluded_constituent_rows':len(company_map['conflicts']),'alias_count':len(company_map['aliases']),
        'archives':[p.name for p in archives],'gkg_records':len(observations),'malformed_rows':len(errors),
        'organization_match_status_counts':dict(statuses),'unique_company_articles':len(matched),
        'matched_tickers':sorted({r['ticker'] for r in matched}),
        'scope':company_map['scope'],'performance_claim':'None. Matching output is not a trading backtest.',
        'timing':'Local receipt, not source publication time. Historical data collected today cannot create historical trades.'}
    write_json(OUT/'summary.json',summary)
    print(json.dumps(summary,indent=2))
    return summary

def price_shock(prices,ticker,session,cutoff,lookback=60):
    """Compute one-day stock minus SPY return; standardize on preceding 60.
    All input closes must have explicit availability timestamps.
    """
    series=collections.defaultdict(dict)
    for row in prices:
        if row['date']>session or utc(row['available_at_utc'])>cutoff:continue
        key=(row['ticker'],row['date'])
        val=float(row['adj_close'])
        if not math.isfinite(val) or val<=0:raise ValueError('Prices must be finite and positive')
        if row['date'] in series[row['ticker']]:raise ValueError('Duplicate ticker/date in prices')
        series[row['ticker']][row['date']]=val
    dates=sorted(set(series[ticker])&set(series['SPY']))
    if not dates or dates[-1]!=session or len(dates)<lookback+2:return None
    # Missing dates in either series are not silently bridged into multi-day returns.
    recent=dates[-(lookback+2):]
    for name in (ticker,'SPY'):
        if sorted(d for d in series[name] if recent[0]<=d<=session)!=recent:return None
    excess=[]
    for a,b in zip(recent,recent[1:]):
        excess.append(series[ticker][b]/series[ticker][a]-series['SPY'][b]/series['SPY'][a])
    hist=excess[:-1];sd=statistics.stdev(hist)
    return (excess[-1]-statistics.mean(hist))/sd if sd>0 else None

def screen(news,prices,annotations,session,cutoff,since,company_map):
    """Fail-closed research candidate gate. Does not place or simulate trades."""
    if cutoff<=since:raise ValueError('cutoff must follow since')
    close=datetime.fromisoformat(session+'T16:00:00').replace(tzinfo=ZoneInfo('America/New_York')).astimezone(timezone.utc)
    if cutoff<close:raise ValueError('Decision cutoff must follow completed session close')
    if utc(company_map['snapshot_at_utc'])>cutoff:raise ValueError('Company map was unavailable at cutoff')
    labels={}
    news_by_key={(n['article_key'],n['cik']):n for n in news}
    for a in annotations:
        key=(a['article_key'],a['cik'])
        if key in labels:raise ValueError('Duplicate annotation for article/company')
        labels[key]=a
    grouped=collections.defaultdict(list)
    for n in news:
        if since<utc(n['available_at_utc'])<=cutoff:grouped[n['ticker']].append(n)
    out=[]
    for ticker,items in sorted(grouped.items()):
        reasons=[];qualifying=[]
        z=price_shock(prices,ticker,session,cutoff)
        if z is None:reasons.append('insufficient_asof_price_history')
        elif z>-2:reasons.append('no_extreme_negative_price_shock')
        for n in items:
            a=labels.get((n['article_key'],n['cik']))
            if not a:
                reasons.append('unreviewed_company_news');continue
            required={'analysis_at_utc','text_available_at_utc','text_sha256','text_path','evidence_excerpt','method','company_relevant','company_sentiment','stale_information','material_new_information'}
            if not required<=a.keys():reasons.append('incomplete_annotation');continue
            strings={'analysis_at_utc','text_available_at_utc','text_sha256','text_path','evidence_excerpt','method'}
            if any(not isinstance(a[k],str) or not a[k].strip() for k in strings):
                reasons.append('incomplete_annotation');continue
            if max(utc(a['analysis_at_utc']),utc(a['text_available_at_utc']))>cutoff:
                reasons.append('annotation_or_text_unavailable_at_cutoff');continue
            text_path=(ROOT/a['text_path']).resolve()
            if not text_path.is_relative_to(ROOT.resolve()) or not text_path.is_file():
                reasons.append('missing_local_text_evidence');continue
            text=text_path.read_bytes()
            if digest(text)!=a['text_sha256'] or not a['evidence_excerpt'] or a['evidence_excerpt'] not in text.decode('utf-8'):
                reasons.append('invalid_text_evidence');continue
            if a['method'] not in {'human_review','model'}:
                reasons.append('unknown_annotation_method');continue
            if a['method']=='model':
                model_cutoff=a.get('model_training_cutoff_utc')
                if not a.get('model_id') or not model_cutoff or utc(model_cutoff)>=utc(n['available_at_utc']):
                    reasons.append('model_time_leakage_not_resolved');continue
            if a['company_relevant'] is False:continue
            if a['company_relevant'] is not True:reasons.append('uncertain_company_relevance');continue
            if a['material_new_information'] is not False:
                reasons.append('new_or_unknown_material_information');continue
            if a['company_sentiment']=='negative' and a['stale_information'] is True:
                prior=a.get('prior_article_keys',[])
                if not prior or not all((key,n['cik']) in news_by_key and
                    utc(news_by_key[(key,n['cik'])]['available_at_utc'])<utc(n['available_at_utc']) for key in prior):
                    reasons.append('missing_or_future_prior_news_evidence');continue
                qualifying.append(n['article_key'])
        if not qualifying:reasons.append('no_confirmed_stale_negative_company_news')
        out.append({'ticker':ticker,'session':session,'cutoff_utc':cutoff.isoformat(),'price_shock_z':z,
            'status':'reversal_research_candidate' if not reasons else 'abstain',
            'reasons':sorted(set(reasons)),'supporting_article_keys':qualifying,
            'next_step':'recheck overnight material news before any next-open entry; apply portfolio constraints'})
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    sub.add_parser('collect');sub.add_parser('build')
    s=sub.add_parser('screen');s.add_argument('--prices',required=True);s.add_argument('--annotations',required=True)
    s.add_argument('--session',required=True);s.add_argument('--cutoff',required=True);s.add_argument('--since',required=True)
    a=p.parse_args()
    if a.command=='collect':print(collect_latest())
    elif a.command=='build':export_pipeline()
    else:
        with open(a.prices) as f:prices=list(csv.DictReader(f))
        result=screen(read_jsonl(OUT/'company_news.jsonl'),prices,read_jsonl(a.annotations),a.session,utc(a.cutoff),utc(a.since),read_json(OUT/'company_map.json'))
        write_json(OUT/'reversal_candidates.json',result)
        print(json.dumps({'companies_evaluated':len(result),'candidates':sum(r['status']=='reversal_research_candidate' for r in result)},indent=2))

if __name__=='__main__':main()
