"""Run in authenticated WRDS Jupyter; raw licensed output stays on WRDS/local disk.
Frozen, historically selected sample. Does not print security IDs or news records.
"""
from pathlib import Path
from collections import defaultdict, Counter
import datetime as dt
import hashlib, io, json, re, zipfile
import pandas as pd
import wrds

REQUESTED_END = '2024-12-31'  # Actual account CRSP vintage verified 2026-11-16.
START = '2023-11-01'
WARMUP = '2023-08-01'
SCHEMA = 'crsp_q_stock'


def lit(value):
    return "'" + str(value).replace("'", "''") + "'"


def iso(value, default):
    if value is None or pd.isna(value):
        return default
    try:
        return str(pd.Timestamp(value).date())
    except (ValueError, TypeError):
        return default


def dump_zip(frame, path, name):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        with z.open(name, 'w', force_zip64=True) as raw:
            with io.TextIOWrapper(raw, encoding='utf-8', newline='') as text:
                frame.to_csv(text, index=False)


def extract(db):
    out = Path.home() / ('zanista_historical_top25_' + dt.datetime.now().strftime('%Y%m%d_%H%M%S'))
    out.mkdir()
    price_columns = set(db.raw_sql(f'SELECT * FROM {SCHEMA}.dsf LIMIT 0').columns)
    required = {'permno','date','prc','openprc','vol','ret','retx','shrout','cfacpr','cfacshr'}
    assert required <= price_columns, 'CRSP schema requires explicit review'
    coverage = db.raw_sql(f"SELECT MAX(date)::text AS last_date FROM {SCHEMA}.dsf").iloc[0]['last_date']
    end = min(REQUESTED_END, coverage)
    assert end >= START, 'No overlapping historical equity coverage'
    # Resolve overlapping name rows deterministically, using only formation data.
    # One US primary share class per PERMCO: highest October dollar volume.
    sql = f"""
    WITH daily AS (
      SELECT DISTINCT ON (p.permno,p.date) p.permno,p.permco,p.date,p.prc,p.vol,
             n.ticker,n.ncusip,n.shrcd,n.exchcd
      FROM {SCHEMA}.dsf p JOIN {SCHEMA}.dsenames n
        ON p.permno=n.permno AND p.date BETWEEN n.namedt AND n.nameendt
      WHERE p.date BETWEEN '2023-10-01' AND '2023-10-31'
      ORDER BY p.permno,p.date,n.namedt DESC,n.nameendt DESC
    ), liquidity AS (
      SELECT permno,permco,AVG(ABS(prc)*vol) AS formation_adv,
        COUNT(DISTINCT date) AS formation_sessions,MAX(date) AS last_formation_date,
        (ARRAY_AGG(ABS(prc) ORDER BY date DESC))[1] AS formation_last_price,
        (ARRAY_AGG(ticker ORDER BY date DESC))[1] AS formation_ticker
      FROM daily WHERE shrcd IN (10,11) AND exchcd IN (1,2,3)
      GROUP BY permno,permco
      HAVING COUNT(DISTINCT date)>=15 AND MAX(date)='2023-10-31'
    ), primary_listing AS (
      SELECT *,ROW_NUMBER() OVER (PARTITION BY permco ORDER BY formation_adv DESC,permno) AS listing_rank
      FROM liquidity WHERE formation_last_price>=5
    )
    SELECT * FROM primary_listing WHERE listing_rank=1
    ORDER BY formation_adv DESC,permno LIMIT 25
    """
    members=db.raw_sql(sql)
    assert len(members)==25 and members.permno.nunique()==25
    ids=','.join(str(int(x)) for x in members.permno)
    prices=db.raw_sql(f"SELECT * FROM {SCHEMA}.dsf WHERE permno IN ({ids}) AND date BETWEEN '{WARMUP}' AND '{end}' ORDER BY permno,date")
    names=db.raw_sql(f"SELECT * FROM {SCHEMA}.dsenames WHERE permno IN ({ids}) AND namedt<='{end}' AND nameendt>='{WARMUP}' ORDER BY permno,namedt")
    delist=db.raw_sql(f"SELECT * FROM {SCHEMA}.dsedelist WHERE permno IN ({ids}) AND dlstdt BETWEEN '{WARMUP}' AND '{end}' ORDER BY permno,dlstdt")
    distributions=db.raw_sql(f"SELECT * FROM {SCHEMA}.dsedist WHERE permno IN ({ids}) AND exdt BETWEEN '{WARMUP}' AND '{end}' ORDER BY permno,exdt")
    for label,frame in [('formation_members',members),('crsp_daily',prices),('historical_names',names),('delistings',delist),('distributions',distributions)]:
        dump_zip(frame,out/(label+'.csv.zip'),label+'.csv')
    manifest={
      'source':SCHEMA,'study':'Frozen historical liquid-stock sample; separate early-period robustness study',
      'formation_start':'2023-10-01','formation_end':'2023-10-31','strategy_start':START,
      'price_warmup_start':WARMUP,'requested_end':REQUESTED_END,'actual_end':end,
      'crsp_vintage_last_date':coverage,'selection':'Top 25 US common-stock primary listings by October 2023 mean daily dollar volume; share codes 10/11, exchange codes 1/2/3, at least 15 October sessions, Oct31 price >= $5; primary share class is maximum October dollar volume per PERMCO. Frozen Oct31, no survival filter.',
      'members':len(members),'price_rows':len(prices),'historical_name_rows':len(names),
      'delisting_rows':len(delist),'distribution_rows':len(distributions),
      'last_observed_price_date':str(prices.date.max()),
      'short_availability':'Unavailable; exclude shorts unless a separate historical locate/borrow file is supplied.',
      'costs':'No empirical execution-cost or securities-lending file is included; use transparently labeled cost scenarios.',
      'return_instructions':'Use CRSP adjusted prices/open prices and total-return fields with distribution timing; preserve signed-price quote flags. Apply (1+ret)*(1+dlret)-1 on delisting dates when both are available; do not silently replace missing delisting returns. Daily opens alone do not validate exact dividend reinvestment timing.',
      'news_status':'pending_mapping',
    }
    (out/'selection.sql').write_text(sql)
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
    manifest['file_sha256']={f.name:hashlib.file_digest(f.open('rb'),'sha256').hexdigest() for f in out.glob('*.zip')}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2,default=str))
    (out/'README.txt').write_text('Licensed WRDS research data. Keep raw data on authorized research machines. Do not upload raw records, identifiers, headlines, sentiment scores or taxonomy into ChatGPT or a hosted website. This is a separate early-period robustness sample ending at the actual CRSP vintage cutoff, not a 2025/2026 validation. Raw opens, adjustments, distributions and delisting records must be handled explicitly in the backtest. Historical short availability is not supplied.\n')
    bundle=out.with_suffix('.zip')
    with zipfile.ZipFile(bundle,'w',zipfile.ZIP_STORED) as archive:
        for file in out.iterdir():archive.write(file,file.name)
    summary={key:manifest.get(key) for key in ['actual_end','members','price_rows','delisting_rows','mapped_securities','securities_with_news','news_event_rows','news_status']}
    print('HISTORICAL_UNIVERSE_EXPORT',bundle.name,json.dumps(summary,default=str),flush=True)
    return bundle,manifest

if __name__=='__main__':
    if 'db' not in globals():db=wrds.Connection()
    historical_bundle,historical_manifest=extract(db)
