"""Professor framework. Licensed input and traceability remain in sibling project.

The website receives only computed trading outputs, generic labels and aggregates.
A retrospective holdout is NOT called untouched: its prices were seen in v3.
"""
from __future__ import annotations
import bisect, collections, csv, datetime as dt, hashlib, io, json, math, pathlib, re, statistics, zipfile
import numpy as np
import build_data as legacy
from ravenpack_backtest import material_category, number, clock, START, END, PRIVATE

ROOT=pathlib.Path(__file__).resolve().parent
ASSETS=ROOT.parent/'dist/assets'
TICKERS=list(legacy.NAMES)
CAPITAL=10000.
HALVES=[0,1,3,5]
PERIODS={'training':('2023-11-01','2024-12-31'),'validation':('2025-01-01','2025-12-31'),'test':('2026-01-01',END),'full':(START,END)}
COSTS={'ordinary':{'halfSpread':.0002,'slippage':.0002,'commission':.0001,'financingAnnual':.05,'borrowAnnual':.03},'higher':{'halfSpread':.0005,'slippage':.001,'commission':.0002,'financingAnnual':.08,'borrowAnnual':.06}}
MIN_SIGNAL=.0005
RECAP=re.compile(r'\b(?:shares?|stocks?)\b.{0,55}\b(?:fall\w*|drop\w*|rise\w*|gain\w*|slump\w*|surge\w*|lower|higher|down|up|plung\w*|rall\w*|tumb\w*)\b',re.I)
PROTOCOL={'start':START,'end':END,'periods':PERIODS,'halfLives':HALVES,'relevanceMinimum':90,'eventRelevanceMinimum':70,'freshnessDaysMinimum':1,'baseWeight':.02,'grossExposureCap':1.,'minimumSignalMagnitude':MIN_SIGNAL,'attentionMultiplier':'1 + min(2,max(0,article-count Z versus previous 60 trading days))','decisionTime':'09:00 America/New_York','entryTime':'09:30 New York open','returnInterval':'execution open to following open; final interval ends at final close','costs':COSTS,'selection':'Pick baseline reversal half-life by validation net Sharpe among models with >=2 episodes and >=5 exposed intervals; tie-break net return then shorter half-life. If none are eligible use h=0. Apply same chosen h to attention model. Do not select on test.','testStatus':'2026 is a chronological retrospective holdout excluded from this selection, but was inspected in the earlier prototype. A truly untouched test starts prospectively after protocol freeze.','prospectiveTestStart':'2026-11-17','universe':'Six-company development panel; broader historical universe is a separate data requirement.','shortPolicy':'Unknown historical borrow availability means shorting is disabled, not assumed available.'}


def number(value):
    try:
        x=float(value)
        return x if math.isfinite(x) else None
    except (ValueError,TypeError):return None


def receipt(value):
    x=dt.datetime.fromisoformat(value.strip().replace('Z','+00:00'))
    return x.replace(tzinfo=dt.timezone.utc) if x.tzinfo is None else x.astimezone(dt.timezone.utc)


def day(value, default):
    text=str(value or '').strip()
    if text.lower() in {'','nan','nat','none','null','.'}:return default
    for fmt in ['%Y-%m-%d','%Y%m%d','%m/%d/%Y']:
        try:return dt.datetime.strptime(text[:10] if '-' in text else text,fmt).date()
        except ValueError:pass
    raise ValueError('Unrecognized mapping validity date')


def mapping_ranges():
    ids=json.loads((PRIVATE/'data/watchlist_entities.json').read_text())
    result=collections.defaultdict(list)
    with (PRIVATE/'data/watchlist_mapping.csv').open() as f:
        for row in csv.DictReader(f):
            if 'ticker' not in row['data_type'].lower():continue
            t=row['data_value'].upper().strip()
            if t in ids and row['rp_entity_id'] in ids[t]:
                result[(t,row['rp_entity_id'])].append((day(row['range_start'],dt.date.min),day(row['range_end'],dt.date.max)))
    if any(not any(key[0]==t for key in result) for t in TICKERS):raise ValueError('Missing historical ticker mapping')
    return result


def valid_mapping(ticker, entity, when, ranges):
    date=when.date()
    return any(a<=date<=z for a,z in ranges.get((ticker,entity),[]))


def text_key(value):return re.sub(r'\s+',' ',re.sub(r'[^a-z0-9 ]',' ',value.lower())).strip()


def collapse_rows(rows, ranges):
    """Distinct event scores within one article VERSION; do not print rows."""
    versions={};audit=collections.Counter()
    for row in rows:
        t=row.get('research_ticker');audit['inputRows']+=1
        when=receipt(row['timestamp_utc'])
        if t not in TICKERS or not valid_mapping(t,row['rp_entity_id'],when,ranges):
            audit['mappingRejectedRows']+=1;continue
        relevance=number(row.get('relevance'))
        if relevance is None or relevance<90:continue
        base=(row.get('provider_id',''),row.get('provider_story_id') or row['rp_story_id'])
        k=(t,base,when)
        article=versions.setdefault(k,{'ticker':t,'base':base,'when':when,'source':row['rp_source_id'],'storyIds':set(),'headline':row['headline'],'texts':set(),'events':{},'hasSentiment':False,'recap':False,'category':None})
        article['storyIds'].add(row['rp_story_id'])
        excerpt=text_key(row.get('event_text',''))
        if excerpt:article['texts'].add(excerpt)
        material=material_category(row)
        # Recap flag means generic price narration without a material event;
        # genuine earnings headlines containing 'shares fall' are not recaps.
        article['recap']=bool(RECAP.search(row['headline'])) and not bool(material_category({**row,'category':'earnings profit legal regulatory safety strike product price executive tariff production','group':'','type':'','sub_type':'','topic':''}))
        ess,er,age=(number(row.get(k)) for k in ['event_sentiment_score','event_relevance','event_similarity_days'])
        if ess is None: audit['missingSentimentRows']+=1;continue
        if not -1<=ess<=1:raise ValueError('Sentiment outside supported scale')
        article['hasSentiment']=True
        if er is None or er<70:continue
        eventkey=(row.get('category',''),row.get('event_similarity_key',''),excerpt or row.get('rp_story_event_index',''))
        event={'score':ess,'fresh':age is not None and age>=1,'age':age,'material':material,'category':material}
        article['events'].setdefault(eventkey,event)
        if material:article['category']=material
    result=collections.defaultdict(list)
    for a in versions.values():
        a['textHash']=hashlib.sha256((text_key(a['headline'])+'|'+ '|'.join(sorted(a['texts']))).encode()).hexdigest()
        a.pop('texts'); result[a['ticker']].append(a)
    for t in result:result[t].sort(key=lambda a:a['when'])
    audit['articleVersions']=sum(map(len,result.values()))
    return result,dict(audit)


def read_articles():
    ranges=mapping_ranges()
    source=PRIVATE/'data/raw/news_relevance90.csv.zip'
    with zipfile.ZipFile(source) as z:
        with z.open(next(n for n in z.namelist() if n.endswith('.csv'))) as raw:
            rows=csv.DictReader(io.TextIOWrapper(raw,encoding='utf-8-sig'))
            rows.fieldnames=[x.lower() for x in rows.fieldnames]
            articles,audit=collapse_rows(rows,ranges)
    audit['inputSha256']=hashlib.sha256(source.read_bytes()).hexdigest()
    audit['product']='RPA 1.0 Dow Jones / PR edition'
    audit['archiveReleaseVersion']='Not supplied by export; file SHA256 identifies this exact input snapshot'
    return articles,audit


def assign_articles(articles, dates):
    """[previous 09:00, current 09:00); exactly-at-cutoff held to next day."""
    cutoffs=[clock(date,9) for date in dates]
    daily=[[] for _ in dates];reruns=0
    fingerprints={}
    for a in articles:
        i=bisect.bisect_right(cutoffs,a['when'])
        if i==0 or i>=len(dates):continue
        # Exact same text from one source inside 72h is a rerun. Changed text
        # and new follow-up articles remain eligible for attention.
        fingerprint=(a['source'],a['textHash'])
        last=fingerprints.get(fingerprint)
        if last is not None and a['when']-last<=dt.timedelta(hours=72):
            reruns+=1;continue
        fingerprints[fingerprint]=a['when']
        daily[i].append(a)
    # Repeated provider IDs in a single window count once, using the latest
    # version actually received BEFORE that cutoff.
    for i,items in enumerate(daily):
        bybase={}
        for a in items:bybase[a['base']]=a
        daily[i]=list(bybase.values())
    return daily,reruns


def article_score(article, material_only, fresh=True):
    values=[e['score'] for e in article['events'].values() if (not fresh or e['fresh']) and (not material_only or e['material'])]
    return statistics.mean(values) if values else None


def features_from_articles(daily, dates, prices):
    counts=[len(items) for items in daily]
    result=[]
    for i,(items,date) in enumerate(zip(daily,dates)):
        hist=counts[max(0,i-60):i]
        sd=statistics.stdev(hist) if len(hist)>=60 else 0
        z=(counts[i]-statistics.mean(hist))/sd if sd>0 else 0.
        variants={}
        for key,material_only,include_recaps,fresh in [('material',True,False,True),('withRecaps',False,True,True),('allNoRecaps',False,False,True),('staleAllowed',True,False,False)]:
            selected=[a for a in items if (include_recaps or not a['recap']) and (not material_only or a['category'])]
            # Reversal recap ablation adds generic recaps to the material set;
            # other minor news stays excluded from reversal diagnostics.
            if key=='withRecaps':selected=[a for a in selected if a['category'] or a['recap']]
            scores=[v for a in selected if (v:=article_score(a,(bool(a['category']) if key=='withRecaps' else material_only),fresh)) is not None]
            if key=='staleAllowed':scores=[v for a in selected if (v:=article_score(a,True,False)) is not None]
            variants[key]={'D':statistics.mean(scores) if scores else 0.,'qualifyingArticles':len(scores),'missingSentimentArticles':sum(not a['hasSentiment'] for a in selected)}
        categories=collections.Counter(a['category'] for a in items if a['category'])
        category=categories.most_common(1)[0][0] if categories else None
        material_scores = [
            (score, a['category'])
            for a in items
            if a['category'] and not a['recap']
            and (score := article_score(a, True, True)) is not None
        ]
        strongest_material = min(material_scores, default=(None, None))
        r=prices[i];previous=prices[i-1] if i else None
        result.append({'date':date,'cutoff':clock(date,9).isoformat(),'relevantArticles':counts[i],'attentionZ':z,'attentionWarmup':len(hist)>=60,'variants':variants,'category':category,'sources':set(a['source'] for a in items if a['category']),'storyIds':sorted({s for a in items for s in a['storyIds']}),'qualifyingStoryIds':sorted({s for a in items if a['category'] and not a['recap'] and article_score(a,True,True) is not None for s in a['storyIds']}),'noNews':not bool(items),'noQualifyingEvents':variants['material']['qualifyingArticles']==0,'missingSentiment':bool(items) and any(not a['hasSentiment'] for a in items),'feedState':'unverified','shockDate':previous['date'] if previous else None,'shockReturn':previous.get('dailyReturn',0) if previous else 0,'shockZ':previous.get('shockZ') if previous else None,'dollarVolume60':statistics.mean(x['close']*x['volume'] for x in prices[max(0,i-60):i]) if i else None,'priorClose':previous['close'] if previous else None})
        result[-1]['strongestMaterialArticle'] = strongest_material
    return result


def smooth(values,half_life):
    last=0.;out=[];lam=2**(-1/half_life) if half_life else 0.
    for value in values:
        # None represents an explicit feed gap; do not invent a neutral score.
        if value is None:out.append(None);continue
        last=lam*last+(1-lam)*value;out.append(last)
    return out


def raw_targets(features,half_life,attention=False,variant='material',directional=False,delay=0):
    scores=smooth([f['variants'][variant]['D'] if f['feedState']!='suspected_gap' else None for f in features],half_life)
    targets=[];active=False
    for f,s in zip(features,scores):
        d=f['variants'][variant]['D']
        if s is None:
            active=False;targets.append(0.);continue
        if directional:
            desired=.02*s # Negative orders are blocked unless borrow data exist.
        else:
            shock=f['shockReturn']<=-.03 and f['shockZ'] is not None and f['shockZ']<=-2
            if shock and d<0 and f['variants'][variant]['qualifyingArticles']>0:active=True
            if s>=-MIN_SIGNAL:active=False
            desired=.02*max(0,-s) if active else 0.
        factor=1+min(2,max(0,f['attentionZ'])) if attention and f['attentionWarmup'] else 1.
        targets.append(desired*factor if abs(desired)>=.02*MIN_SIGNAL else 0.)
    if delay:targets=[0.]*delay+targets[:-delay]
    return targets,scores


def cap_weights(weights,available=None):
    w=np.asarray(weights,dtype=float).copy()
    if available is None:available=np.zeros_like(w,dtype=bool)
    blocked=(w<0)&~np.asarray(available,dtype=bool)
    w[blocked]=0
    gross=np.abs(w).sum()
    if gross>1:w/=gross
    return w,int(blocked.sum())


def metrics(returns,wealth,initial=CAPITAL):
    vals=np.asarray(returns,float);eq=np.asarray(wealth,float)
    if not len(vals):return None
    sd=float(np.std(vals,ddof=1)) if len(vals)>1 else 0.
    peak=np.maximum.accumulate(np.r_[initial,eq])[1:]
    return {'profit':float(eq[-1]-initial),'endingValue':float(eq[-1]),'totalReturn':float(eq[-1]/initial-1),'annualizedReturn':float((eq[-1]/initial)**(252/len(vals))-1),'sharpe':float(np.mean(vals)/sd*math.sqrt(252)) if sd>1e-12 else None,'volatility':sd*math.sqrt(252),'maxDrawdown':float(np.min(np.minimum(0,eq/peak-1))),'evaluationStatus':'evaluated'}


def simulate(price_arrays,targets,dates,cost_name='ordinary',borrow_available=None,record=False):
    """Self-financing cash/share accounting with open-to-open rebalancing."""
    targets=np.asarray(targets,float)
    if targets.ndim==1:targets=targets[:,None]
    opens=np.array([[p['adjOpen'] for p in rows] for rows in price_arrays]).T
    closes=np.array([[p['adjClose'] for p in rows] for rows in price_arrays]).T
    quoted=np.array([[p['open'] for p in rows] for rows in price_arrays]).T
    n,k=opens.shape;cfg=COSTS[cost_name];rate=sum(cfg[c] for c in ['halfSpread','slippage','commission'])
    cash=CAPITAL;shares=np.zeros(k);wealth=[];returns=[];gross_returns=[];orders=[];weights=[]
    costs=collections.Counter();blocked=0;longpnl=shortpnl=0.;turnovers=[];episodes=[None]*k;trades=[]
    for i in range(n):
        pre=float(cash+np.dot(shares,opens[i]));old=shares*opens[i]
        available=borrow_available[i] if borrow_available is not None else None
        desired,bad=cap_weights(targets[i],available);blocked+=bad
        if np.any((desired!=0)&(~np.isfinite(opens[i])|(opens[i]<=0))):
            raise ValueError('Cannot execute a nonzero target without a valid opening price')
        after=pre
        for _ in range(30):
            new_after=pre-float(np.abs(desired*after-old).sum())*rate
            if abs(new_after-after)<1e-10:break
            after=new_after
        notionals=desired*new_after;delta=notionals-old;fees=np.abs(delta)*rate
        cash=pre-float(notionals.sum())-float(fees.sum());shares=np.divide(notionals,opens[i],out=np.zeros(k),where=opens[i]>0)
        turnover=float(np.abs(delta).sum())
        for j in range(k):
            if episodes[j] is not None and (not desired[j] or (old[j]*desired[j]<0)):
                ep=episodes[j];ep['profit']-=float(abs(old[j])*rate);ep['exitDate']=dates[i];ep['exitPrice']=float(quoted[i,j]);ep['exitAt']='open';ep['exitReason']='Signal faded / changed or unavailable position';ep['sessions']=i-ep.pop('entryIndex');ep['return']=ep['profit']/ep.pop('accountAtEntry');trades.append(ep);episodes[j]=None
            if episodes[j] is None and desired[j]:
                episodes[j]={'assetIndex':j,'id':len(trades)+1,'entryDate':dates[i],'entryPrice':float(quoted[i,j]),'entryIndex':i,'accountAtEntry':pre,'profit':0.,'side':'long' if desired[j]>0 else 'short'}
            if record and abs(delta[j])>1e-7:orders.append({'assetIndex':j,'date':dates[i],'action':'BUY' if delta[j]>0 else 'SELL','notional':float(abs(delta[j])),'weightAfter':float(desired[j]),'cost':float(fees[j])})
        end=opens[i+1] if i+1<n else closes[i]
        days=(dt.date.fromisoformat(dates[i+1])-dt.date.fromisoformat(dates[i])).days if i+1<n else 1
        market=shares*(end-opens[i]);borrow=np.maximum(-notionals,0)*cfg['borrowAnnual']*days/365
        finance=max(-cash,0)*cfg['financingAnnual']*days/365
        exitfees=np.abs(shares*end)*rate if i==n-1 else np.zeros(k)
        if i==n-1:turnover+=float(np.abs(shares*end).sum())
        closing=np.array([abs(old[j])*rate if old[j] and (not desired[j] or old[j]*desired[j]<0) else 0. for j in range(k)])
        pnl=market-fees-borrow-exitfees
        for j in range(k):
            # A closing fee was already allocated to the ending episode above.
            if episodes[j] is not None:episodes[j]['profit']+=float(pnl[j]+closing[j])
        longpnl+=float((pnl+closing)[desired>0].sum())-float(closing[old>0].sum())
        shortpnl+=float((pnl+closing)[desired<0].sum())-float(closing[old<0].sum())
        cash-=float(borrow.sum()+finance+exitfees.sum())
        value=float(cash+np.dot(shares,end));ret=value/pre-1
        wealth.append(value);returns.append(ret);gross_returns.append(float(market.sum()/pre));weights.append(desired.tolist());turnovers.append(turnover/pre)
        for field in ['halfSpread','slippage','commission']:costs[field]+=turnover*cfg[field]
        costs['borrow']+=float(borrow.sum());costs['financing']+=finance
        if i==n-1:
            for j,ep in enumerate(episodes):
                if ep is not None:
                    ep['exitDate']=dates[i];ep['exitPrice']=price_arrays[j][i]['close'];ep['exitAt']='close';ep['exitReason']='Period-end liquidation';ep['sessions']=i-ep.pop('entryIndex')+1;ep['return']=ep['profit']/ep.pop('accountAtEntry');trades.append(ep)
            cash=value;shares[:]=0
    eq=np.asarray(wealth);ret=np.asarray(returns);ws=np.asarray(weights)
    m=metrics(ret,eq);m.update(tradeCount=len(trades),winRate=sum(t['profit']>0 for t in trades)/len(trades) if trades else None,turnoverOneWay=float(sum(turnovers)),annualizedTurnover=float(sum(turnovers)*252/n),averageGrossExposure=float(np.abs(ws).sum(axis=1).mean()),maxGrossExposure=float(np.abs(ws).sum(axis=1).max()),averageNetExposure=float(ws.sum(axis=1).mean()),longContribution=longpnl/CAPITAL,shortContribution=shortpnl/CAPITAL,blockedShortOrders=blocked,activeIntervals=int((np.abs(ws).sum(axis=1)>0).sum()),costs=dict(costs))
    gross_eq=CAPITAL*np.cumprod(1+np.asarray(gross_returns))
    return {'metrics':m,'grossMetrics':metrics(gross_returns,gross_eq),'equity':wealth,'returns':returns,'grossReturns':gross_returns,'weights':weights,'trades':trades,'orders':orders}


def annual(dates,sim,spy):
    result=[]
    for year in sorted({d[:4] for d in dates}):
        ids=[i for i,d in enumerate(dates) if d.startswith(year)]
        def one(x):
            vals=[x['returns'][i] for i in ids];eq=CAPITAL*np.cumprod(1+np.array(vals));return metrics(vals,eq)
        own,ref=one(sim),one(spy)
        result.append({'year':year,'partial':len(ids)<240,'sessions':len(ids),'strategy':own,'spy':ref,'excessReturn':own['totalReturn']-ref['totalReturn']})
    return result


def bootstrap(returns,spy_returns,draws=1000,block=5):
    x=np.array(returns);y=np.array(spy_returns);n=len(x);rng=np.random.default_rng(4511)
    starts=rng.integers(0,n,size=(draws,math.ceil(n/block)))
    ix=((starts[:,:,None]+np.arange(block))%n).reshape(draws,-1)[:,:n]
    sample=x[ix];ref=y[ix];sd=sample.std(axis=1,ddof=1)
    ratios=np.divide(sample.mean(axis=1)*math.sqrt(252),sd,out=np.full(draws,np.nan),where=sd>1e-12)
    good=ratios[np.isfinite(ratios)]
    excess=np.prod(1+sample,axis=1)-np.prod(1+ref,axis=1)
    return {'draws':draws,'blockSessions':block,'sharpe95':np.quantile(good,[.025,.975]).tolist() if len(good) else None,'excessReturn95':np.quantile(excess,[.025,.975]).tolist(),'definedSharpeDraws':len(good),'caveat':'Circular five-session block bootstrap, conditional on this selected six-stock model. Does not correct selection bias or establish an independent event sample.'}


def pick_half_life(results):
    eligible=[(h,s) for h,s in results.items() if s['metrics']['tradeCount']>=2 and s['metrics']['activeIntervals']>=5 and s['metrics']['sharpe'] is not None]
    if not eligible:return 0,'No candidate met minimum validation activity; predeclared fallback h=0, not evidence of an optimum.'
    h,_=max(eligible,key=lambda pair:(pair[1]['metrics']['sharpe'],pair[1]['metrics']['totalReturn'],-pair[0]))
    return h,'Selected on 2025 net Sharpe only; identical half-life applied to both attention settings.'


def prepare_inputs():
    legacy.END=END

    fullspy=legacy.price_data('SPY');dates=[r['date'] for r in fullspy]
    fullprices={t:legacy.price_data(t) for t in TICKERS}
    for t,rows in fullprices.items():
        bydate={r['date']:r for r in rows};fullprices[t]=[bydate[d] for d in dates]
        residuals=[]
        for i,r in enumerate(fullprices[t]):
            if not i:r.update(dailyReturn=0.,shockZ=None);continue
            r['dailyReturn']=r['adjClose']/fullprices[t][i-1]['adjClose']-1
            residual=r['dailyReturn']-(fullspy[i]['adjClose']/fullspy[i-1]['adjClose']-1)
            hist=residuals[-60:];sd=statistics.stdev(hist) if len(hist)==60 else 0
            r['shockZ']=(residual-statistics.mean(hist))/sd if sd else None;residuals.append(residual)
    articles,audit=read_articles();features={};reruns={}
    for t in TICKERS:
        daily,reruns[t]=assign_articles(articles[t],dates)
        features[t]=features_from_articles(daily,dates,fullprices[t])
    for i,date in enumerate(dates):
        if date>='2023-08-02' and all(features[t][i]['noNews'] for t in TICKERS):
            for t in TICKERS:features[t][i]['feedState']='suspected_gap'
    # Optional independently documented feed outages. Unknown telemetry stays
    # unverified; an empty company news day is not called a proven outage.
    outages=PRIVATE/'data/feed_outages.csv'
    if outages.exists():
        with outages.open() as f:
            for row in csv.DictReader(f):
                a,z=receipt(row['start_utc']),receipt(row['end_utc'])
                for t in TICKERS:
                    for feat in features[t]:
                        if a<=receipt(feat['cutoff'])<z:feat['feedState']='suspected_gap'
    return dates, fullspy, fullprices, features, audit, reruns


def build(prepared=None):
    dates,fullspy,fullprices,features,audit,reruns=prepared if prepared is not None else prepare_inputs()
    period_ix={k:[i for i,d in enumerate(dates) if a<=d<=z] for k,(a,z) in PERIODS.items()}
    target_cache={};sim_cache={}
    def targets(h,att,variant='material',directional=False,delay=0):
        key=(h,att,variant,directional,delay)
        if key not in target_cache:
            target_cache[key]={t:raw_targets(features[t],h,att,variant,directional,delay) for t in TICKERS}
        return target_cache[key]
    def run(h,att,period='full',cost='ordinary',delay=0,variant='material',directional=False):
        key=(h,att,period,cost,delay,variant,directional)
        if key not in sim_cache:
            ix=period_ix[period];d=[dates[i] for i in ix];p=[[fullprices[t][i] for i in ix] for t in TICKERS];tar=targets(h,att,variant,directional,delay)
            w=[[tar[t][0][i] for t in TICKERS] for i in ix]
            sim_cache[key]=simulate(p,w,d,cost)
        return sim_cache[key]
    validation={h:run(h,False,'validation') for h in HALVES}
    chosen,selection_reason=pick_half_life(validation)
    print(json.dumps({'stage':'validation selection complete','selectedHalfLife':chosen,'reason':selection_reason}),flush=True)
    spy_sims={}
    for period,ix in period_ix.items():
        spy_sims[period]=simulate([[fullspy[i] for i in ix]],np.ones((len(ix),1)),[dates[i] for i in ix])
    results=[]
    for h in HALVES:
        for att in [False,True]:
            for delay in [0,1]:
                for cost in COSTS:
                    for recap in [False,True]:
                        variant='withRecaps' if recap else 'material'
                        row={'id':f'h{h}-a{int(att)}-d{delay}-{cost}-r{int(recap)}','halfLife':h,'attention':att,'delay':delay,'cost':cost,'recaps':recap,'fresh':True,'strategy':'reversal','selected':h==chosen and delay==0 and cost=='ordinary' and not recap,'periods':{}}
                        for period in PERIODS:
                            sim=run(h,att,period,cost,delay,variant)
                            row['periods'][period]={'net':sim['metrics'],'gross':sim['grossMetrics'],'excessReturn':sim['metrics']['totalReturn']-spy_sims[period]['metrics']['totalReturn']}
                        results.append(row)
    # Two direct checks of freshness, plus professor's directional baseline.
    diagnostics=[]
    for att in [False,True]:
        for label,variant,directional in [('Freshness off','staleAllowed',False),('Directional sentiment; shorts blocked without borrow data','allNoRecaps',True)]:
            diag={'label':label,'attention':att,'halfLife':chosen,'periods':{}}
            for period in PERIODS:
                sim=run(chosen,att,period,variant=variant,directional=directional)
                diag['periods'][period]={'net':sim['metrics'],'gross':sim['grossMetrics'],'excessReturn':sim['metrics']['totalReturn']-spy_sims[period]['metrics']['totalReturn']}
            diagnostics.append(diag)
    primary={};alltrades=[];local_daily=[];hosted_daily=[];stockdata={}
    fullix=period_ix['full'];fulldates=[dates[i] for i in fullix]
    for mode,att in [('major',False),('corroborated',True)]:
        primary[mode]={}
        for period in PERIODS:
            sim=run(chosen,att,period)
            ref=spy_sims[period]
            vals=np.asarray(sim['returns']);refvals=np.asarray(ref['returns']);den=float(np.var(refvals,ddof=1))
            sim['metrics']['marketBeta']=float(np.cov(vals,refvals,ddof=1)[0,1]/den) if den else None
            entry={'metrics':sim['metrics'],'grossMetrics':sim['grossMetrics'],'equity':sim['equity'],'returns':sim['returns'],'grossReturns':sim['grossReturns'],'spy':{'metrics':ref['metrics'],'equity':ref['equity'],'returns':ref['returns']},'annual':annual([dates[i] for i in period_ix[period]],sim,ref)}
            if period=='test':entry['uncertainty']=bootstrap(sim['returns'],ref['returns'])
            primary[mode][period]=entry
    # Generic annotations, not licensed headlines or vendor category codes.
    for t in TICKERS:
        rows=[fullprices[t][i] for i in fullix];fs=[features[t][i] for i in fullix]
        events=[]
        for i,f in enumerate(fs):
            if f['variants']['material']['qualifyingArticles'] and f['shockReturn']<=-.03:
                label=f['category'] or 'Material company event'
                note={'id':f'{t}-{f["date"]}','title':f'{legacy.NAMES[t][0]}: {label.lower()} available before entry','date':f['date'],'majorCategory':label,'companyFocus':True,'sourceKind':'Our strategy annotation','source':'Locally processed RavenPack','url':''}
                events.append({'date':f['date'],'reactionDate':f['shockDate'],'return':f['shockReturn'],'z':f['shockZ'] or 0.,'news':[note],'signal':f['shockZ'] is not None and f['shockZ']<=-2 and f['variants']['material']['D']<0,'publisherCount':len(f['sources'])})
        strategies={}
        for mode,att in [('major',False),('corroborated',True)]:
            tar,scores=targets(chosen,att)[t]
            sim=simulate([rows],[[tar[i]] for i in fullix],fulldates,record=True)
            for ep in sim['trades']:
                j=fulldates.index(ep['entryDate']);f=fs[j]
                previous=[e for e in events if e['date']<=ep['entryDate'] and e['signal']]
                event=previous[-1] if previous else None
                ep.update(signalDate=event['date'] if event else ep['entryDate'],shockDate=event['reactionDate'] if event else f['shockDate'],decisionAt=f['cutoff'],shockZ=event['z'] if event else f['shockZ'],priceDrop=event['return'] if event else f['shockReturn'],news=event['news'][0] if event else {'title':'Persisting material-news reversal signal','majorCategory':'Material company event'},category=event['news'][0]['majorCategory'] if event else 'Material company event',publisherCount=event['publisherCount'] if event else len(f['sources']),importanceReason='Fresh material news and an unusual prior sell-off start the reversal position; its size then follows the decaying signal.',supportingNews=[],reason='9am news cutoff; 9:30am execution; daily signal-based position sizing')
                alltrades.append({'ticker':t,'mode':mode,**ep})
            sim['annual']=annual(fulldates,sim,spy_sims['full']);sim['halfLife']=chosen
            strategies[mode]=sim
            for j,i in enumerate(fullix):
                f=features[t][i]
                local_daily.append({'ticker':t,'mode':mode,'date':f['date'],'cutoff':f['cutoff'],'D':f['variants']['material']['D'],'S':scores[i],'targetWeight':tar[i],'attentionZ':f['attentionZ'],'relevantArticles':f['relevantArticles'],'missingSentiment':f['missingSentiment'],'noNews':f['noNews'],'noQualifyingEvents':f['noQualifyingEvents'],'feedState':f['feedState'],'supportingStoryIds':'|'.join(f['qualifyingStoryIds']),'attentionStoryIds':'|'.join(f['storyIds'])})
                hosted_daily.append({'ticker':t,'mode':mode,'date':f['date'],'targetWeight':tar[i],'newsDirection':'negative' if f['variants']['material']['D']<0 else 'positive' if f['variants']['material']['D']>0 else 'no qualifying score','relevantArticles':f['relevantArticles'],'attentionZ':f['attentionZ'],'missingSentiment':f['missingSentiment'],'noNews':f['noNews'],'noQualifyingEvents':f['noQualifyingEvents'],'feedState':f['feedState']})
        stockhold=simulate([rows],np.ones((len(rows),1)),fulldates)
        stockdata[t]={'name':legacy.NAMES[t][0],'sector':legacy.NAMES[t][1],'cik':legacy.CIKS[t],'prices':[{k:v for k,v in r.items() if k not in {'adjClose','adjOpen'}} for r in rows],'news':[e['news'][0] for e in events],'events':events,'strategies':strategies,'stock':{'metrics':stockhold['metrics'],'equity':stockhold['equity']},'spy':{'metrics':spy_sims['full']['metrics'],'equity':spy_sims['full']['equity']},'coverage':{'focusedRows':sum(len(a['events']) or 1 for a in articles[t]),'negativeMaterialStories':sum(f['variants']['material']['qualifyingArticles'] for f in fs),'majorMoves':len(events),'candidateSignals':sum(e['signal'] for e in events),'articles':len(events)},'lastPrice':rows[-1]['close'],'lastChange':rows[-1]['dailyReturn']}
    # Event-age diagnostics use future returns/attention ONLY after anchors are
    # fixed by pre-entry information. Nothing here feeds targets or selection.
    train_sources=collections.Counter(s for t in TICKERS for i in period_ix['training'] for s in features[t][i]['sources'])
    source_labels={s:f'Source group {j+1}' for j,(s,_) in enumerate(train_sources.most_common(5))}
    train_liquidity=[features[t][i]['dollarVolume60'] for t in TICKERS for i in period_ix['training'] if features[t][i]['dollarVolume60']]
    cuts=np.quantile(train_liquidity,[1/3,2/3]).tolist()
    anchors=[]
    for t in TICKERS:
        for i in period_ix['test']:
            f=features[t][i]
            if f['shockReturn']<=-.03 and f['shockZ'] is not None and f['shockZ']<=-2 and f['variants']['material']['D']<0 and f['variants']['material']['qualifyingArticles']:
                anchors.append((t,i))
    age_results=[]
    for age in [0,1,2,3,5,10]:
        observations=[]
        for t,i in anchors:
            end=i+age+1
            if end>=len(dates) or dates[end]>PERIODS['test'][1]:continue
            ret=fullprices[t][end]['adjOpen']/fullprices[t][i]['adjOpen']-1
            spyret=fullspy[end]['adjOpen']/fullspy[i]['adjOpen']-1
            observations.append((ret,ret-spyret,features[t][i+age]['relevantArticles']))
        age_results.append({'age':age,'n':len(observations),'meanReturn':statistics.mean(x[0] for x in observations) if observations else None,'meanExcess':statistics.mean(x[1] for x in observations) if observations else None,'meanAttention':statistics.mean(x[2] for x in observations) if observations else None})
    grouped=collections.defaultdict(list)
    for t,i in anchors:
        if i+5>=len(dates) or dates[i+5]>END:continue
        f=features[t][i];ret=fullprices[t][i+5]['adjOpen']/fullprices[t][i]['adjOpen']-1;ref=fullspy[i+5]['adjOpen']/fullspy[i]['adjOpen']-1
        liq=f['dollarVolume60'];bucket='Lower within panel' if liq<cuts[0] else 'Middle within panel' if liq<cuts[1] else 'Higher within panel'
        dimensions={'event type':[f['category'] or 'Material event'],'company':[t],'liquidity':[bucket],'source':[source_labels.get(s,'Other sources') for s in f['sources']]}
        for dimension,groups in dimensions.items():
            for group in set(groups):grouped[(dimension,group)].append((ret,ret-ref))
    groups=[{'dimension':d,'group':g,'n':len(vals),'meanFiveSessionReturn':statistics.mean(v[0] for v in vals),'meanFiveSessionExcess':statistics.mean(v[1] for v in vals)} for (d,g),vals in sorted(grouped.items())]
    audit.update(exactRerunsRemoved=reruns,mappingPolicy='Historical ticker validity dates; explicit US Yahoo listings for the verified issuers',feedTelemetry='No independent feed-health log; global empty windows flagged as suspected gaps, company no-news distinct from missing sentiment',newsVersionHash=audit['inputSha256'])
    protocol_path=ROOT/'professor_protocol.json'
    canonical=json.dumps(PROTOCOL,sort_keys=True,separators=(',',':'))
    protocol_hash=hashlib.sha256(canonical.encode()).hexdigest()
    if protocol_path.exists():
        frozen=json.loads(protocol_path.read_text())
        if frozen['hash']!=protocol_hash:raise ValueError('Protocol differs from frozen specification; explicitly version protocol before rebuilding')
    else:
        frozen={'hash':protocol_hash,'frozenAt':dt.datetime.now(dt.timezone.utc).isoformat(),'specification':PROTOCOL};protocol_path.write_text(json.dumps(frozen,indent=2))
    selected_path=ROOT/'selected_model.json'
    selected={'protocolHash':protocol_hash,'inputSha256':audit['inputSha256'],'halfLife':chosen,'selectionPeriod':'validation','selectionEnd':'2025-12-31','attentionComparison':'Same half-life as sentiment-only','reason':selection_reason}
    if selected_path.exists() and json.loads(selected_path.read_text())!=selected:raise ValueError('Selected model changed after freeze; explicitly version the study')
    selected_path.write_text(json.dumps(selected,indent=2))
    obligations=[
        {'requirement':'RavenPack history, issuer mapping and validity dates','status':'implemented','detail':'Six verified issuers, identifiers kept as text, historical ticker validity enforced; explicit US price listings.'},
        {'requirement':'9am cutoff, weekend news and receipt timestamps','status':'implemented','detail':'Consecutive trading-day 09:00 New York windows; timestamps at the cutoff are conservatively assigned to the following decision.'},
        {'requirement':'Relevance, event relevance and freshness','status':'implemented','detail':'90 / 70 / similarity days ≥1. Missing sentiment is not neutral. Freshness-off diagnostic included.'},
        {'requirement':'Article/event deduplication and follow-ups','status':'implemented','detail':'Event dedup within timestamped versions; provider story IDs; exact source/text reruns within 72h removed. Changed follow-ups retained.'},
        {'requirement':'Daily sentiment and 60-day attention','status':'implemented','detail':'Events averaged inside articles, then articles equally averaged daily. Attention counts all distinct relevant articles, including unscored follow-ups; previous 60 sessions only.'},
        {'requirement':'Signal half-lives and validation selection','status':'implemented','detail':selection_reason},
        {'requirement':'Feasible execution and declining position sizes','status':'implemented','detail':'Open-to-open accounting; 2% × signal, attention factor up to 3; shared gross cap 100%; no daily normalization to full exposure.'},
        {'requirement':'Attention, delay, cost, recap and event-age comparisons','status':'implemented','detail':'64 reversal configurations; immediate / one-session delayed entry; ordinary / higher component costs; with / without generic recaps; future attention restricted to diagnostic event study.'},
        {'requirement':'Training / validation / truly untouched test','status':'partial','detail':'Chronological 2023–24 / 2025 / 2026 split; selection only on 2025. 2026 had been inspected in v3, so this is retrospective. The predeclared forward window starts Nov 17, 2026; no post-freeze data have been loaded and no forward results are claimed.'},
        {'requirement':'Historical liquid universe with delistings','status':'data required','detail':'Six-company recent panel. WRDS CRSP access was checked: daily prices and delisting tables end Dec 31, 2024. A broader 2025–26 universe cannot be evaluated from this vintage.'},
        {'requirement':'Historical short availability and borrow costs','status':'partial','detail':'Short-capable engine and financing/borrow deductions implemented. Unknown borrow availability blocks all shorts in current results. Directional comparison is therefore long-only.'},
        {'requirement':'Feed outages and exact archive release version','status':'partial','detail':'Explicit outage-file support and suspected-gap flags. No independent feed log or vendor release ID was supplied; exact input files are hash-versioned.'},
        {'requirement':'Gross/net, turnover, exposures and uncertainty','status':'implemented','detail':'Before/after-cost returns, costs by component, one-way traded-notional turnover, long/short contributions, exposure, market beta and five-session block-bootstrap intervals.'},
        {'requirement':'Event/source/company-size/liquidity comparisons','status':'partial','detail':'Event type, anonymized source groups, company and trailing-dollar-volume buckets implemented. Historical shares outstanding / market capitalization absent; company-size comparison awaits data.'},
        {'requirement':'Measured execution costs','status':'partial','detail':'Ordinary and higher fixed-cost assumptions are tested. Historical quotes, actual fills and stock-lending fee records are absent, so economic tradability is not established.'},
        {'requirement':'Daily signals and supporting story IDs','status':'implemented locally','detail':'Complete daily D, S, weights, flags and story IDs in licensed local audit. Hosted export contains weights and aggregate flags; no licensed source records.'},
    ]
    research={'protocol':frozen,'selectedHalfLife':chosen,'selectionReason':selection_reason,'periods':{k:{'start':dates[ix[0]],'end':dates[ix[-1]],'sessions':len(ix)} for k,ix in period_ix.items()},'primary':primary,'experiments':results,'diagnostics':diagnostics,'eventAge':age_results,'groups':groups,'liquidityThresholds':cuts,'requirements':obligations,'audit':{k:v for k,v in audit.items() if k not in {'newsVersionHash'}},'limitations':['Six current issuers; no broad historical universe or delisted stock coverage.','2026 is a retrospective holdout; prior inspection prevents calling it truly untouched.','Historical short availability unknown: shorts blocked.','Cost inputs are assumptions, not historical quotes or measured fills.','Archived receipt times do not prove live score/text versions.','Event-study anchors and source groups can overlap; descriptive, not independent causal evidence.','Corporate-event classification is automatic and can miss important news.']}
    meta={'title':'Zanista · Professor Framework / News Reversal','schemaVersion':4,'source':'RavenPack via WRDS, local processing','start':START,'end':END,'builtAt':dt.datetime.now(dt.timezone.utc).isoformat(),'initialCapital':CAPITAL,'costPerSide':.0005,'halfLife':chosen,'holdSessions':None,'lookback':60,'entryZ':-2,'minimumDailyDrop':.03,'riskFreeAnnual':0,'companyRelevanceMinimum':90,'eventRelevanceMinimum':70,'freshnessDaysMinimum':1,'newsCoverageEnd':'2026-10-31','decisionTime':'09:00 New York, receipt before cutoff; execution at 09:30 open','strategyDescription':'Material news daily sentiment plus unusual prior sell-off starts a long reversal position; daily sizing 2% × negative smoothed signal. Half-life chosen on 2025 validation. Attention lens multiplies by 1 to 3 based on prior-60-day news-count Z. Shared portfolio gross cap 100%. Daily open-to-open rebalancing, with period-end close liquidation.','testStatus':PROTOCOL['testStatus'],'publication':'Only computed strategy outputs, generic event annotations and aggregate counts hosted. Licensed daily D/S and story IDs are local.'}
    data={'meta':meta,'stocks':stockdata}
    for name,value in [('data.json',data),('methodology.json',meta),('professor.json',research),('trades.json',alltrades),('daily-signals.json',hosted_daily)]:
        (ASSETS/name).write_text(json.dumps(value,separators=(',',':'),allow_nan=False))
    provenance={'source':'RavenPack via WRDS; licensed input retained locally','inputSha256':audit['inputSha256'],'protocolHash':protocol_hash,'archiveReleaseVersion':audit['archiveReleaseVersion'],'priceFiles':{t:hashlib.sha256((ROOT/(t+'.json')).read_bytes()).hexdigest() for t in [*TICKERS,'SPY']},'scope':PROTOCOL['universe'],'priceReturnMethod':'Yahoo adjusted open and close; proxy total returns, dividend adjustment implicit in adjustment factor'}
    (ASSETS/'provenance.json').write_text(json.dumps(provenance,indent=2))
    (ASSETS/'protocol.json').write_text(json.dumps(frozen,indent=2))
    def write_csv(path,rows,fields):
        with path.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    write_csv(ASSETS/'trades.csv',alltrades,['ticker','mode','entryDate','exitDate','entryPrice','exitPrice','signalDate','decisionAt','shockZ','priceDrop','category','profit','return','sessions','exitReason'])
    write_csv(ASSETS/'daily-signals.csv',hosted_daily,list(hosted_daily[0]))
    write_csv(PRIVATE/'output/professor_daily_signals.csv',local_daily,list(local_daily[0]))
    (PRIVATE/'output/professor_input_audit.json').write_text(json.dumps(audit,indent=2))
    (PRIVATE/'output/professor_results.json').write_text(json.dumps(research,indent=2))
    print(json.dumps({'stage':'complete','selectedHalfLife':chosen,'experiments':len(results),'test':{mode:primary[mode]['test']['metrics'] for mode in primary},'inputAudit':{k:v for k,v in audit.items() if k in ['inputRows','mappingRejectedRows','missingSentimentRows','articleVersions','exactRerunsRemoved']}},indent=2),flush=True)
    return data,research

if __name__=='__main__':build()
