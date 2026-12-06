"""Resume only mapping/news in a completed historical-universe price directory."""
from pathlib import Path
from collections import defaultdict, Counter
import datetime as dt, hashlib, io, json, re, zipfile
import pandas as pd

def lit(value): return "'"+str(value).replace("'","''")+"'"
def iso(value,default):
    if value is None or pd.isna(value):return default
    try:return str(pd.Timestamp(value).date())
    except (ValueError,TypeError):return default

def dump_zip(frame,path,name):
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        with z.open(name,'w',force_zip64=True) as raw:
            with io.TextIOWrapper(raw,encoding='utf-8',newline='') as target:frame.to_csv(target,index=False)

def resume_historical_news(db,out):
    out=Path(out)
    WARMUP='2023-08-01'; START='2023-11-01'; end='2024-12-31'
    members=pd.read_csv(out/'formation_members.csv.zip')
    prices=pd.read_csv(out/'crsp_daily.csv.zip')
    names=pd.read_csv(out/'historical_names.csv.zip',dtype={'ncusip':str,'ticker':str})
    delist=pd.read_csv(out/'delistings.csv.zip')
    distributions=pd.read_csv(out/'distributions.csv.zip')
    assert len(members)==25
    manifest={'source':'crsp_q_stock','study':'Frozen top25 US common-stock primary listings from October 2023; separate early-period robustness dataset','formation_start':'2023-10-01','formation_end':'2023-10-31','strategy_start':START,'price_warmup_start':WARMUP,'actual_end':end,'crsp_vintage_last_date':end,'selection':'Top25 primary listings, one PERMCO share class chosen by October dollar volume. US common shares 10/11; exchanges 1/2/3; minimum 15 formation sessions; Oct31 price >= $5. No later survival filter. Original saved formation_members.csv.zip preserved during this resume.','members':len(members),'price_rows':len(prices),'historical_name_rows':len(names),'delisting_rows':len(delist),'distribution_rows':len(distributions),'last_observed_price_date':str(prices.date.max()),'short_availability':'Not supplied; shorts must be excluded without a separate historical locate file','news_status':'pending_mapping'}
    # Discover the reference table from metadata instead of guessing its name.
    reference_candidates=[]
    for table in db.list_tables(library='ravenpack_common'):
        if not re.fullmatch(r'[A-Za-z0-9_]+',table) or not any(x in table.lower() for x in ['mapping','entity']):
            continue
        try:
            columns=set(db.raw_sql(f'SELECT * FROM ravenpack_common.{table} LIMIT 0').columns)
            if {'rp_entity_id','data_type','data_value','range_start','range_end'}<=columns:
                reference_candidates.append(table)
        except Exception:
            pass
    if not reference_candidates:
        manifest['news_status']='No accessible entity mapping table with required historical fields'
    else:
        # Prefer the non-WRDS reference table. Every join below is local/in-memory,
        # so repeated mapping rows cannot multiply the direct news SQL export.
        reference_candidates.sort(key=lambda x:('wrds' in x.lower(),len(x),x))
        reference=reference_candidates[0]
        cusips=sorted({str(x).strip().upper()[:8] for x in names.ncusip.dropna() if re.fullmatch(r'[A-Za-z0-9]{8,9}',str(x).strip())})
        values=','.join(lit(x) for x in cusips)
        mappings=db.raw_sql(f"SELECT * FROM ravenpack_common.{reference} WHERE POSITION('CUSIP' IN UPPER(data_type))>0 AND LEFT(UPPER(data_value),8) IN ({values})")
        dump_zip(mappings,out/'entity_mapping.csv.zip','entity_mapping.csv')
        links=[]
        for _,name in names.iterrows():
            cusip=str(name.ncusip).strip().upper()[:8]
            nstart=iso(name.namedt,WARMUP);nend=iso(name.nameendt,end)
            for _,mapping in mappings[mappings.data_value.astype(str).str.upper().str[:8]==cusip].iterrows():
                lo=max(WARMUP,nstart,iso(mapping.range_start,WARMUP))
                hi=min(end,nend,iso(mapping.range_end,end))
                if lo<=hi:
                    links.append({'rp_entity_id':str(mapping.rp_entity_id),'permno':int(name.permno),'ticker':str(name.ticker),'start':lo,'end':hi})
        linkframe=pd.DataFrame(links).drop_duplicates()
        dump_zip(linkframe,out/'historical_news_links.csv.zip','historical_news_links.csv')
        scope=defaultdict(list)
        for link in links:scope[link['rp_entity_id']].append(link)
        manifest.update(mapping_table='ravenpack_common.'+reference,mapped_securities=int(linkframe.permno.nunique()) if len(linkframe) else 0,mapping_intervals=len(linkframe))
        if not scope:
            manifest['news_status']='No historical CUSIP mappings resolved; stop before news extraction'
        else:
            assert all(re.fullmatch(r'[A-Za-z0-9]+',key) for key in scope)
            entity_values=','.join(lit(x) for x in sorted(scope))
            fields=['rp_entity_id','timestamp_utc','rp_story_id','relevance','event_sentiment_score','event_relevance','event_similarity_key','event_similarity_days','category','group','type','sub_type','topic','event_text','rp_source_id','provider_id','provider_story_id','headline','rp_story_event_index','news_type']
            news_tables=set(db.list_tables(library='ravenpack_dj'))
            news_total=ambiguous=unmatched=0
            by_security=Counter();header=True
            with zipfile.ZipFile(out/'news_relevance90.csv.zip','w',zipfile.ZIP_DEFLATED,compresslevel=3) as archive:
                with archive.open('news_relevance90.csv','w',force_zip64=True) as raw:
                    with io.TextIOWrapper(raw,encoding='utf-8',newline='') as target:
                        for year in range(int(WARMUP[:4]),int(end[:4])+1):
                            table=f'rpa_djpr_equities_{year}'
                            if table not in news_tables:raise RuntimeError('Required yearly news table unavailable')
                            select=','.join('"'+x+'"' for x in fields)
                            query=f"SELECT {select} FROM ravenpack_dj.{table} WHERE rp_entity_id IN ({entity_values}) AND relevance>=90 AND timestamp_utc>='{max(WARMUP,str(year)+'-01-01')}' AND timestamp_utc<'{min((pd.Timestamp(end)+pd.Timedelta(days=1)).strftime('%Y-%m-%d'),str(year+1)+'-01-01')}'"
                            for chunk in db.raw_sql(query,chunksize=50000,return_iter=True,coerce_float=False):
                                kept=[]
                                for record in chunk.to_dict('records'):
                                    day=iso(record['timestamp_utc'],None)
                                    eligible=[l for l in scope[str(record['rp_entity_id'])] if l['start']<=day<=l['end']]
                                    unique={l['permno'] for l in eligible}
                                    if not unique:unmatched+=1;continue
                                    if len(unique)!=1:ambiguous+=1;continue
                                    link=eligible[0]
                                    kept.append({**record,'research_permno':str(link['permno']),'research_ticker':link['ticker']})
                                if kept:
                                    frame=pd.DataFrame(kept)
                                    frame.to_csv(target,index=False,header=header);header=False
                                    news_total+=len(frame);by_security.update(frame.research_permno.value_counts().to_dict())
            manifest.update(news_status='completed',news_event_rows=news_total,securities_with_news=len(by_security),ambiguous_news_rows_excluded=ambiguous,unmatched_news_rows_excluded=unmatched,news_fields=fields,news_relevance_minimum=90)
    manifest['created_at_utc']=dt.datetime.now(dt.timezone.utc).isoformat()
    manifest['file_sha256']={}
    for file in out.glob('*.zip'):
        with file.open('rb') as raw:manifest['file_sha256'][file.name]=hashlib.file_digest(raw,'sha256').hexdigest()
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2,default=str))
    (out/'README.txt').write_text('Licensed WRDS research data: keep raw records, identifiers and news text on authorized research machines. This early-period study ends Dec31,2024 because that is the account CRSP vintage cutoff; it is not a 2025/2026 validation. Include distributions/delisting returns and resolve missing terminal prices explicitly. Historical stock-borrow availability is not included. Original formation and price files preserved.\n')
    bundle=out.with_suffix('.zip')
    with zipfile.ZipFile(bundle,'w',zipfile.ZIP_STORED) as archive:
        for file in out.iterdir():archive.write(file,file.name)
    summary={key:manifest.get(key) for key in ['actual_end','members','price_rows','delisting_rows','mapped_securities','securities_with_news','news_event_rows','news_status']}
    print('HISTORICAL_UNIVERSE_EXPORT',bundle.name,json.dumps(summary,default=str),flush=True)
    return bundle,manifest

historical_out=sorted(p for p in Path.home().glob('zanista_historical_top25_*') if p.is_dir())[-1]
try:
    historical_bundle,historical_manifest=resume_historical_news(db,historical_out)
except Exception as historical_error:
    import traceback
    safe_message=str(historical_error).splitlines()[0][:160]
    print('HISTORICAL_RESUME_ERROR',type(historical_error).__name__,safe_message)
    traceback_positions=[{'function':f.name,'line':f.lineno} for f in traceback.extract_tb(historical_error.__traceback__)]
    (historical_out/'resume_error_metadata.json').write_text(json.dumps({'error_type':type(historical_error).__name__,'message':safe_message,'positions':traceback_positions},indent=2))
    print('HISTORICAL_RESUME_POSITIONS',json.dumps(traceback_positions))
