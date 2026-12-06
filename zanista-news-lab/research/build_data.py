"""Build a reproducible, three-year, GDELT headline-reversal research snapshot."""
import csv,datetime as dt,hashlib,json,math,pathlib,re,statistics,urllib.parse
from zoneinfo import ZoneInfo
from major_news import classify, select_event, EVENT_RULES, COMMENTARY
ROOT=pathlib.Path(__file__).resolve().parent;DIST=ROOT.parent/'dist';NY=ZoneInfo('America/New_York')
START='2023-11-15';END='2026-11-13';INITIAL=10000.;COST=.0005
NAMES={'AAPL':('Apple','Consumer technology'),'MSFT':('Microsoft','Cloud & software'),'NVDA':('Nvidia','Semiconductors'),'AMD':('AMD','Semiconductors'),'TSLA':('Tesla','Electric vehicles'),'BA':('Boeing','Aerospace')}
CIKS={'AAPL':'0000320193','MSFT':'0000789019','NVDA':'0001045810','AMD':'0000002488','TSLA':'0001318605','BA':'0000012927'}
PATTERNS={'AAPL':r'\bapple\b|\baapl\b','MSFT':r'\bmicrosoft\b|\bmsft\b','NVDA':r'\bnvidia\b|\bnvda\b','AMD':r'\bamd\b|\badvanced micro devices\b','TSLA':r'\btesla\b|\btsla\b','BA':r'\bboeing\b'}
NEGATIVE={'fall','falls','fell','drop','drops','dropped','slump','slumps','plunge','plunges','loss','losses','warning','warns','weak','weaker','miss','misses','cut','cuts','decline','declines','selloff','sell-off','probe','investigation','recall','recalls','lawsuit','sues','crash','crashes','ban','bans','delay','delays','down','lower','lowest','fears','concerns','slows','slower','disappoints','pressure','strike','strikes','halt','halts','rejects','trouble','risk','risks','tumbles','tumble'}
POSITIVE={'rise','rises','rose','gain','gains','surge','surges','rally','rallies','record','beat','beats','boost','boosts','strong','stronger','up','higher','upgrade','upgrades','growth','soars','jumps','jump'}
MATERIAL=re.compile(r'\b(earnings|guidance|forecast|forecasts|outlook|revenue|profits|profit|acquisition|merger|recall|recalls|ban|bans|lawsuit|sues|crash|crashes|investigation|probe|strike|strikes|tariff|tariffs|export|exports)\b',re.I)
STOP=set('a an the and or for to of in on at by with from as is are was were be this that its it says said'.split())

def price_data(ticker):
 j=json.loads((ROOT/(ticker+'.json')).read_text())['chart']['result'][0];q=j['indicators']['quote'][0];adj=j['indicators']['adjclose'][0]['adjclose'];rows=[]
 for i,ts in enumerate(j['timestamp']):
  if adj[i] is None or q['close'][i] is None:continue
  date=dt.datetime.fromtimestamp(ts,dt.timezone.utc).astimezone(NY).date().isoformat();factor=adj[i]/q['close'][i]
  if date>END:continue
  rows.append(dict(date=date,open=q['open'][i],high=q['high'][i],low=q['low'][i],close=q['close'][i],volume=q['volume'][i],adjClose=adj[i],adjOpen=q['open'][i]*factor))
 assert len({r['date'] for r in rows})==len(rows)
 return rows
def seen(value):return dt.datetime.strptime(value,'%Y%m%dT%H%M%SZ').replace(tzinfo=dt.timezone.utc)
def token_set(t):return set(re.findall(r'[a-z0-9]+',t.lower()))-STOP
def similarity(a,b):
 x,y=token_set(a),token_set(b);return len(x&y)/len(x|y) if x and y else 0
def headline_sentiment(title):
 sequence=re.findall(r"[a-z]+(?:['’-][a-z]+)*",title.lower().replace('’',"'"))
 negators={'not','no','never',"isn't","aren't","wasn't","weren't","doesn't","don't","didn't","won't","cannot","can't"}
 neg=sorted({word for i,word in enumerate(sequence) if word in NEGATIVE and not set(sequence[max(0,i-3):i])&negators})
 words=set(sequence);pos=sorted(words&POSITIVE)
 return neg,pos,len(pos)-len(neg)
def company_focus(ticker,title):
 # Require the company early in the headline, or explicit financial discussion.
 # Incidental app-store mentions are a common false association for Apple.
 if ticker=='AAPL' and re.search(r'\b(?:tops?|on|in|via|from)\s+(?:the\s+)?apple(?:\s*\x27s)?\s+app\s*store',title,re.I):return False
 match=re.search(PATTERNS[ticker],title,re.I)
 return bool(match and (match.start()<45 or re.search(r'\b(shares|stock|stocks|profit|profits|revenue|earnings|sales|valuation)\b',title,re.I)))
def articles(ticker):
 result={};coverage=[]
 files=sorted((ROOT/'news').glob(ticker+'_*.json'))+sorted(f for f in (ROOT/'archive_events').glob('*.json') if f.name!='manifest.json')
 archive_counts={'requested':0,'successful':0,'failed':0}
 for f in files:
  j=json.loads(f.read_text());archive=f.parent.name=='archive_events'
  if archive:
   archive_counts['requested']+=1;archive_counts['successful' if j['metadata']['status']=='ok' else 'failed']+=1
  else:coverage.append(j['metadata'])
  for a in j.get('articles',[]):
   title=a.get('title','')
   if not re.search(PATTERNS[ticker],title,re.I):continue
   try:when=seen(a['seendate'])
   except (ValueError,KeyError):continue
   if not START<=when.astimezone(NY).date().isoformat()<=END:continue
   url=a['url'];p=urllib.parse.urlsplit(url);host=(p.hostname or '').lower()
   if not archive and not (host=='reuters.com' or host.endswith('.reuters.com') or host=='cnbc.com' or host.endswith('.cnbc.com')):continue
   key=hashlib.sha256(url.encode()).hexdigest()[:16];neg,pos,score=headline_sentiment(title)
   r={'id':key,'title':title,'url':url,'source':a.get('domain',host),'sourceKind':'GKG archive' if archive else 'DOC API','timingBasis':a.get('timing_basis','Historical GDELT seendate; original version not independently verified'),'seenAt':when.isoformat(),'date':when.astimezone(NY).date().isoformat(),'negativeWords':neg,'positiveWords':pos,'sentimentScore':score,'sentiment':'negative' if score<0 else 'positive' if score>0 else 'unclear','materialTopic':bool(MATERIAL.search(title)),'companyFocus':company_focus(ticker,title),'priceRecap':bool(re.search(r'\b(shares|stock|stocks)\b',title,re.I))}
   r.update(classify(title))
   if key not in result or when<dt.datetime.fromisoformat(result[key]['seenAt']):result[key]=r
 rows=sorted(result.values(),key=lambda r:r['seenAt'])
 for i,r in enumerate(rows):
  prior=[a for a in rows[:i] if dt.datetime.fromisoformat(a['seenAt'])<dt.datetime.fromisoformat(r['seenAt']) and (dt.datetime.fromisoformat(r['seenAt'])-dt.datetime.fromisoformat(a['seenAt'])).days<=90][-10:]
  scores=[(similarity(r['title'],a['title']),a['id']) for a in prior]
  best=max(scores,default=(0,None));r['repetition']=round(best[0],3);r['priorArticleId']=best[1];r['priorHeadlineCount']=len(prior)
 return rows,coverage,archive_counts

def stats(returns,wealth):
 if not returns:return None
 total=wealth[-1]/INITIAL-1;sd=statistics.stdev(returns) if len(returns)>1 else 0;peak=INITIAL;dd=0
 for x in wealth:peak=max(peak,x);dd=min(dd,x/peak-1)
 return {'profit':round(wealth[-1]-INITIAL,2),'totalReturn':total,'annualizedReturn':(1+total)**(252/len(returns))-1,'sharpe':statistics.mean(returns)/sd*math.sqrt(252) if sd>1e-12 else None,'volatility':sd*math.sqrt(252),'maxDrawdown':dd,'endingValue':round(wealth[-1],2)}

def simulate(rows,signals):
 cash=INITIAL;shares=0.;entry=None;trades=[];curve=[];returns=[];pending=None
 for i,r in enumerate(rows):
  prior=cash+shares*(rows[i-1]['adjClose'] if i else r['adjOpen'])
  if pending and not shares:
   invested=cash;shares=cash*(1-COST)/r['adjOpen'];cash=0
   entry={'id':len(trades)+1,'entryDate':r['date'],'entryPrice':r['open'],'entryIndex':i,'capital':invested,'signalDate':pending['date'],'news':pending['news'],'shockZ':pending['z'],'reason':pending['reason'],**{k:pending[k] for k in ['supportingNews','publisherCount','publishers','category','priceDrop','importanceReason'] if k in pending}}
   pending=None
  if shares and (i-entry['entryIndex']>=4 or i==len(rows)-1):
   cash=shares*r['adjClose']*(1-COST);shares=0
   trades.append({**{k:v for k,v in entry.items() if k!='entryIndex'},'exitDate':r['date'],'exitPrice':r['close'],'profit':cash-entry['capital'],'return':cash/entry['capital']-1,'sessions':i-entry['entryIndex']+1,'exitReason':'End of data' if i==len(rows)-1 and i-entry['entryIndex']<4 else 'Five-session exit'})
   entry=None
  value=cash+shares*r['adjClose'];ret=value/prior-1
  returns.append(ret);curve.append(value)
  if r['date'] in signals and shares==0 and i<len(rows)-1:pending=signals[r['date']]
 metrics=stats(returns,curve);metrics.update(tradeCount=len(trades),winRate=sum(t['profit']>0 for t in trades)/len(trades) if trades else None,evaluationStatus='evaluated',sharpeExplanation='Calculated from daily net returns; zero-rate reference.' if trades else 'Undefined: no qualifying trades, so cash stays constant and return variability is zero.')
 return {'metrics':metrics,'trades':trades,'equity':[round(x,2) for x in curve],'returns':returns}

def build():
 spy_full=price_data('SPY');spyd={r['date']:r for r in spy_full};output={};alltrades=[]
 for ticker,(name,sector) in NAMES.items():
  full=price_data(ticker);full=[r for r in full if r['date'] in spyd];news,coverage,archive_counts=articles(ticker);hist=[];events=[];signals={};corroborated_signals={}
  for i,r in enumerate(full):
   if not i:continue
   prev=full[i-1];r['dailyReturn']=r['adjClose']/prev['adjClose']-1
   excess=r['dailyReturn']-(spyd[r['date']]['adjClose']/spyd[prev['date']]['adjClose']-1)
   z=(excess-statistics.mean(hist[-60:]))/statistics.stdev(hist[-60:]) if len(hist)>=60 and statistics.stdev(hist[-60:]) else None
   hist.append(excess);r['shockZ']=round(z,3) if z is not None else None
   if r['date']<START:continue
   cutoff=dt.datetime.fromisoformat(r['date']+'T16:15:00').replace(tzinfo=NY).astimezone(dt.timezone.utc)
   window=[a for a in news if dt.timedelta(0)<=cutoff-dt.datetime.fromisoformat(a['seenAt'])<=dt.timedelta(hours=72)]
   linked=sorted(window,key=lambda a:(a['date']==r['date'],-abs((cutoff-dt.datetime.fromisoformat(a['seenAt'])).total_seconds())),reverse=True)
   if z is not None and (abs(z)>=2 or abs(r['dailyReturn'])>=.04):
    major_linked=[n for n in linked if n.get('majorCategory') and n['companyFocus'] and cutoff-dt.datetime.fromisoformat(n['seenAt'])<=dt.timedelta(hours=36)]
    ev={'date':r['date'],'return':r['dailyReturn'],'z':z,'direction':'down' if r['dailyReturn']<0 else 'up','news':major_linked[:5],'signal':False}
    events.append(ev)
    selected=select_event(linked,cutoff,r['dailyReturn'],z,PATTERNS[ticker])
    if selected:
     signals[r['date']]={'date':r['date'],'z':z,'reason':'Major company event + at least 3% decline + relative-return Z ≤ −2',**selected};ev['signal']=True
     ev['news']=[selected['news']]+[n for n in selected['supportingNews'] if n['id']!=selected['news']['id']]
     ev['importanceReason']=selected['importanceReason']
     ev['publisherCount']=selected['publisherCount']
     if selected['publisherCount']>=2:corroborated_signals[r['date']]=signals[r['date']]
  rows=[r for r in full if START<=r['date']<=END];assert rows
  base=simulate(rows,signals);corroborated=simulate(rows,corroborated_signals)
  stock_returns=[];spy_returns=[];stock_eq=[];spy_eq=[];stock_v=INITIAL;spy_v=INITIAL
  for i,r in enumerate(rows):
   prev=full[full.index(r)-1];sr=r['adjClose']/prev['adjClose']-1;br=spyd[r['date']]['adjClose']/spyd[prev['date']]['adjClose']-1
   if i==0:sr=(1+sr)*(1-COST)-1;br=(1+br)*(1-COST)-1
   if i==len(rows)-1:sr=(1+sr)*(1-COST)-1;br=(1+br)*(1-COST)-1
   stock_v*=1+sr;spy_v*=1+br;stock_returns.append(sr);spy_returns.append(br);stock_eq.append(round(stock_v,2));spy_eq.append(round(spy_v,2))
  for mode,sim in [('major',base),('corroborated',corroborated)]:
   for t in sim['trades']:alltrades.append({'ticker':ticker,'mode':mode,**t})
  output[ticker]={'name':name,'cik':CIKS[ticker],'sector':sector,'prices':[{k:v for k,v in r.items() if k not in {'adjClose','adjOpen'}} for r in rows],
      'news':news,'events':events,'strategies':{'major':base,'corroborated':corroborated},'stock':{'metrics':stats(stock_returns,stock_eq),'equity':stock_eq},'spy':{'metrics':stats(spy_returns,spy_eq),'equity':spy_eq},
      'coverage':{'queries':len(coverage),'successful':sum(c['status']=='ok' for c in coverage),'failed':sum(c['status']!='ok' for c in coverage),'capped':sum(c.get('possibly_capped',False) for c in coverage),'articles':len(news),'archiveBatches':archive_counts,'windows':[{k:c.get(k) for k in ['start','end_exclusive','status','count','possibly_capped','error']} for c in coverage]},
      'lastPrice':rows[-1]['close'],'lastChange':rows[-1]['dailyReturn']}
  print(ticker,'news',len(news),'events',len(events),'major trades',base['metrics']['tradeCount'],'multiple publishers',corroborated['metrics']['tradeCount'],flush=True)
 data={'meta':{
  'title':'Zanista · Major News Reversal Lab','schemaVersion':2,'start':START,'end':END,
  'builtAt':dt.datetime.now(dt.timezone.utc).isoformat(),'initialCapital':INITIAL,'costPerSide':COST,
  'holdSessions':5,'lookback':60,'entryZ':-2,'minimumDailyDrop':.03,'riskFreeAnnual':0,
  'newsWindowHours':36,'majorEventRules':EVENT_RULES,'excludedCommentaryPattern':COMMENTARY.pattern,
  'newsProviders':['Reuters','CNBC','Financial/news publisher whitelist in archival fallback'],
  'queryDescription':'Quarterly GDELT DOC article lists (Reuters/CNBC, max 250/window), plus GKG archives at 14/16/18/20 UTC on selected negative-shock dates. Both are incomplete samples; failures remain coverage gaps.',
  'timing':'DOC historical seendate, or GKG batch time plus an assumed 15-minute delay, approximates availability. Original text versions and live receipt were not verified.',
  'strategyDescription':'Require a specific major corporate event in a company-focused headline within 36h, a daily stock decline of at least 3%, and stock-minus-SPY return Z <= -2 against the prior 60 sessions. Exclude commentary, analyst actions, speculation and previews. Buy next open, sell fifth-session close. One position per stock; cash earns zero; no leverage or stop. Each lens is fully simulated.',
  'coverageVariant':'Multiple-publisher lens requires at least two distinct publisher groups reporting the same event category with two shared non-generic headline words before the signal cutoff. This measures breadth of coverage, not independent verification.',
  'causality':'Material-event classification is based on headlines and observable price impact; it does not prove that a report caused the move or that a decline was irrational.'},'stocks':output}
 (DIST/'assets').mkdir(parents=True,exist_ok=True)
 (DIST/'assets/data.json').write_text(json.dumps(data,separators=(',',':')))
 (DIST/'assets/methodology.json').write_text(json.dumps(data['meta'],indent=2))
 provenance={'priceFiles':{t:{'source':f'https://query1.finance.yahoo.com/v8/finance/chart/{t}?range=5y&interval=1d&events=div%2Csplits','sha256':hashlib.sha256((ROOT/(t+'.json')).read_bytes()).hexdigest(),'downloadedAtUTC':dt.datetime.fromtimestamp((ROOT/(t+'.json')).stat().st_mtime,dt.timezone.utc).isoformat()} for t in [*NAMES,'SPY']},'companyMap':{t:{'name':NAMES[t][0],'cik':CIKS[t],'headlinePattern':PATTERNS[t]} for t in NAMES},'archiveSampling':'111 negative-shock dates × 4 fixed intraday batches. Some batches may be unavailable. Not continuous news coverage.'}
 (DIST/'assets/provenance.json').write_text(json.dumps(provenance,indent=2))
 (DIST/'assets/trades.json').write_text(json.dumps(alltrades,indent=2))
 cols=['ticker','mode','entryDate','exitDate','entryPrice','exitPrice','signalDate','shockZ','priceDrop','category','publisherCount','importanceReason','profit','return','sessions','exitReason','newsTitle','newsURL']
 with (DIST/'assets/trades.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore');w.writeheader();w.writerows([{**t,'newsTitle':t['news']['title'],'newsURL':t['news']['url']} for t in alltrades])
 return data
if __name__=='__main__':build()
