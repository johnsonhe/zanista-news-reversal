"""Frozen GDELT DOC article sample, six companies, quarterly windows.
No API key. Keep queries spaced and preserve cap/error metadata.
"""
import datetime as dt,hashlib,json,pathlib,time,urllib.parse,urllib.request
ROOT=pathlib.Path(__file__).resolve().parent
OUT=ROOT/'news';OUT.mkdir(exist_ok=True)
COMPANIES={'AAPL':'"Apple"','MSFT':'"Microsoft"','NVDA':'"Nvidia"','AMD':'"Advanced Micro Devices"','TSLA':'"Tesla"','BA':'"Boeing"'}
START=dt.datetime(2023,11,15,tzinfo=dt.timezone.utc);END=dt.datetime(2026,11,14,tzinfo=dt.timezone.utc)
windows=[];a=START
while a<END:
    month=((a.month-1)//3+1)*3+1;year=a.year
    if month>12:month=1;year+=1
    b=min(dt.datetime(year,month,1,tzinfo=dt.timezone.utc),END)
    windows.append((a,b));a=b
manifest=[];last=0
for ticker,company in COMPANIES.items():
 for a,b in windows:
    name=f'{ticker}_{a:%Y%m%d}_{b:%Y%m%d}.json';path=OUT/name
    params=dict(query=company+' sourcelang:english (domainis:reuters.com OR domainis:cnbc.com)',mode='artlist',format='json',maxrecords=250,sort='datedesc',startdatetime=a.strftime('%Y%m%d%H%M%S'),enddatetime=(b-dt.timedelta(seconds=1)).strftime('%Y%m%d%H%M%S'))
    url='https://api.gdeltproject.org/api/v2/doc/doc?'+urllib.parse.urlencode(params)
    if path.exists():
        saved=json.loads(path.read_text());manifest.append(saved['metadata']);continue
    meta={'ticker':ticker,'start':a.isoformat(),'end_exclusive':b.isoformat(),'query':params['query'],'url':url,'max_records':250,'retrieved_at':dt.datetime.now(dt.timezone.utc).isoformat(),'status':'error'}
    for attempt in range(1):
        wait=7-(time.monotonic()-last)
        if wait>0:time.sleep(wait)
        last=time.monotonic()
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'})
            with urllib.request.urlopen(req,timeout=12) as r:raw=r.read()
            j=json.loads(raw);articles=j.get('articles',[])
            if not isinstance(articles,list):raise ValueError('Invalid article list')
            meta.update(status='ok',count=len(articles),possibly_capped=len(articles)>=250,response_sha256=hashlib.sha256(raw).hexdigest())
            path.write_text(json.dumps({'metadata':meta,'articles':articles}))
            print(ticker,a.date(),len(articles),'CAPPED' if len(articles)>=250 else '',flush=True)
            break
        except Exception as exc:
            meta['error']=str(exc)
    if meta['status']!='ok':
        path.write_text(json.dumps({'metadata':meta,'articles':[]}));print('FAILED',ticker,a.date(),meta['error'],flush=True)
    manifest.append(meta)
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2))
(OUT/'manifest.json').write_text(json.dumps(manifest,indent=2))
print('DONE',sum(m.get('count',0) for m in manifest),'articles',len(manifest),'queries',flush=True)
