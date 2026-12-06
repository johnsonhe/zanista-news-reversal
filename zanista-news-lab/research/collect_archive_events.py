"""GDELT raw-archive fallback: fixed pre-close batches on price-shock dates.
This is event-triggered sampling, not complete daily news coverage.
"""
import concurrent.futures,csv,datetime as dt,hashlib,html,importlib.util,io,json,pathlib,re,time,urllib.parse,urllib.request,zipfile
ROOT=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('builder',ROOT/'build_data.py');b=importlib.util.module_from_spec(spec);spec.loader.exec_module(b)
OUT=ROOT/'archive_events';OUT.mkdir(exist_ok=True)
PUBLISHERS={'reuters.com','cnbc.com','finance.yahoo.com','marketwatch.com','bbc.com','bbc.co.uk','theguardian.com','apnews.com','ft.com','bloomberg.com','investing.com','barrons.com','businessinsider.com','fortune.com','fool.com','cnn.com','wsj.com'}
spy={r['date']:r for r in b.price_data('SPY')};dates=set();shock_by_stock={}
for ticker in b.NAMES:
 rows=b.price_data(ticker);hist=[];shocks=[]
 for i,r in enumerate(rows):
  if not i or r['date'] not in spy or rows[i-1]['date'] not in spy:continue
  prev=rows[i-1];excess=r['adjClose']/prev['adjClose']-spy[r['date']]['adjClose']/spy[prev['date']]['adjClose']
  z=(excess-b.statistics.mean(hist[-60:]))/b.statistics.stdev(hist[-60:]) if len(hist)>=60 and b.statistics.stdev(hist[-60:]) else None
  if r['date']>=b.START and z is not None and z<=-2:dates.add(r['date']);shocks.append(r['date'])
  hist.append(excess)
 shock_by_stock[ticker]=shocks
jobs=[(date,hour) for date in sorted(dates) for hour in [14,16,18,20]]

def fetch(job):
 date,hour=job;stamp=date.replace('-','')+f'{hour:02d}0000';path=OUT/(stamp+'.json')
 if path.exists():return json.loads(path.read_text())['metadata']
 url=f'https://data.gdeltproject.org/gdeltv2/{stamp}.gkg.csv.zip';meta={'batch':stamp,'url':url,'status':'error','retrieved_at':dt.datetime.now(dt.timezone.utc).isoformat(),'sampling':'Four fixed 15-minute batches on each negative price-shock date; not all intraday news'};articles=[]
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=15) as r:raw=r.read()
  meta['sha256']=hashlib.sha256(raw).hexdigest();meta['bytes']=len(raw)
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   bad=0;rows=0
   for line in z.open(z.namelist()[0]):
    try:
     fields=line.decode('utf-8').rstrip('\n').split('\t')
     if len(fields)!=27:bad+=1;continue
     rows+=1
     if '-T' in fields[0]:continue
     host=(urllib.parse.urlsplit(fields[4]).hostname or '').lower()
     if not any(host==p or host.endswith('.'+p) for p in PUBLISHERS):continue
     m=re.search(r'<PAGE_TITLE>(.*?)</PAGE_TITLE>',fields[26],re.S)
     if not m:continue
     title=html.unescape(m.group(1))
     if not any(re.search(p,title,re.I) for p in b.PATTERNS.values()):continue
     batch=dt.datetime.strptime(stamp,'%Y%m%d%H%M%S').replace(tzinfo=dt.timezone.utc)
     available=batch+dt.timedelta(minutes=15)
     articles.append({'url':fields[4],'title':title,'domain':host,'seendate':available.strftime('%Y%m%dT%H%M%SZ'),'archive_gkg_id':fields[0],'gdelt_batch_utc':batch.isoformat(),'timing_basis':'Archive batch plus assumed 15-minute availability delay; retrospective approximation'})
    except (UnicodeError,ValueError):bad+=1
  meta.update(status='ok',count=len(articles),rows=rows,quarantined_rows=bad)
 except Exception as e:meta['error']=str(e)
 path.write_text(json.dumps({'metadata':meta,'articles':articles}))
 return meta

if __name__=='__main__':
 manifest=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
  for i,m in enumerate(ex.map(fetch,jobs),1):
   manifest.append(m)
   if i%20==0:print(i,'/',len(jobs),'files;',sum(x.get('count',0) for x in manifest),'company headlines;',sum(x['status']!='ok' for x in manifest),'missing',flush=True)
 (OUT/'manifest.json').write_text(json.dumps({'metadata':{'shock_dates':shock_by_stock,'batches_per_date':[14,16,18,20],'status':'sampling_plan'},'windows':manifest},indent=2))
 print('DONE',len(manifest),'archive requests',sum(x.get('count',0) for x in manifest),'headlines',flush=True)
