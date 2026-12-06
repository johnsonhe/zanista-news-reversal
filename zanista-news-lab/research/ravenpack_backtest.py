"""Local RavenPack processing; publish only our derived strategy observations.

Licensed files remain in a separate, ignored research directory. Never serialize
headlines, scores, vendor story/entity/source IDs or taxonomy into hosted assets.
Thresholds are specified in advance, not selected by return performance.
"""
import bisect, collections, csv, datetime as dt, hashlib, io, json, math, pathlib, re, statistics, zipfile
import build_data as b
from major_news import classify

ROOT = pathlib.Path(__file__).resolve().parent
PRIVATE = ROOT.parent.parent / 'ravenpack_research'
NEWS = PRIVATE / 'data/raw/news_relevance90.csv.zip'
START, END = '2023-11-01', '2026-10-30'
MIN_ESS, MIN_RELEVANCE, MIN_EVENT_RELEVANCE = -.3, 90, 70
b.END = END

def number(value):
    try: return float(value)
    except (ValueError, TypeError): return None

def stamp(value):
    return dt.datetime.fromisoformat(value.strip().replace('Z', '+00:00')).replace(tzinfo=dt.timezone.utc)

def clock(date, hour):
    return dt.datetime.fromisoformat(date).replace(hour=hour, tzinfo=b.NY).astimezone(dt.timezone.utc)

def material_category(row):
    """Our headline rules plus a matching material event in the scored row.
    A negative score on an unrelated event in the same article cannot qualify.
    The vendor taxonomy is read locally and never copied into the output.
    """
    category = classify(row.get('headline', ''))['majorCategory']
    if not category: return None
    event = re.sub(r'[^a-z0-9]+', ' ', ' '.join(row.get(k, '') for k in ['category','group','type','sub_type','topic']).lower())
    patterns = {
        'Trade policy': r'tariff|export|import|trade restriction|trade ban',
        'Regulatory / legal action': r'legal|lawsuit|litigation|regulat|antitrust|investigat|court|fine|settlement|criminal|fraud',
        'Safety / production disruption': r'safety|recall|strike|labor|production|accident|disaster|ground|shutdown|disrupt',
        'Earnings / guidance / deliveries': r'earning|profit|revenue|sales|guidance|outlook|forecast|deliver|production',
        'Major product / pricing event': r'product|price|pricing',
        'Leadership / financing event': r'executive|ceo|management|bankrupt|default|financ|capital|equity|layoff|workforce',
    }
    return category if re.search(patterns[category], event) else None

def read_stories():
    identities = json.loads((PRIVATE/'data/watchlist_entities.json').read_text())
    groups = {}
    counts = collections.Counter()
    with zipfile.ZipFile(NEWS) as archive:
        member = next(n for n in archive.namelist() if n.endswith('.csv'))
        with archive.open(member) as raw:
            rows = csv.DictReader(io.TextIOWrapper(raw, encoding='utf-8-sig'))
            rows.fieldnames = [f.lower() for f in rows.fieldnames]
            for r in rows:
                ticker = r.get('research_ticker')
                if ticker not in b.NAMES: continue
                if r['rp_entity_id'] not in identities[ticker]: raise ValueError('Issuer mapping mismatch')
                counts[ticker] += 1
                rel, er, ess = (number(r.get(k)) for k in ['relevance','event_relevance','event_sentiment_score'])
                category = material_category(r)
                if rel is None or rel < MIN_RELEVANCE or er is None or er < MIN_EVENT_RELEVANCE or ess is None or not category: continue
                # One article may contain multiple event rows. Deduplicate the event
                # then average within article/category, rather than overweighting it.
                # Keep separately timestamped versions separate. Never average a
                # later event revision into an article's earlier receipt time.
                key = (ticker, r['rp_story_id'], category, r['timestamp_utc'])
                g = groups.setdefault(key, {'ticker':ticker, 'category':category, 'when':stamp(r['timestamp_utc']), 'source':r['rp_source_id'], 'headline':r['headline'], 'events':{}})
                event_key = (r.get('rp_story_event_index'), r.get('event_similarity_key'), r.get('category'))
                g['events'].setdefault(event_key, ess)
    result = {t:[] for t in b.NAMES}
    for (_, story_id, _, _), g in groups.items():
        g['ess'] = statistics.mean(g.pop('events').values())
        g['story_id'] = story_id
        result[g['ticker']].append(g)
    for t in result: result[t].sort(key=lambda r:r['when'])
    return result, counts

def negative_window(stories):
    """Only the latest available version of each story/category can qualify."""
    latest={}
    for n in stories:
        key=(n['story_id'],n['category'])
        if key not in latest or n['when']>latest[key]['when']: latest[key]=n
    return [n for n in latest.values() if n['ess']<=MIN_ESS]

def simulate(rows, signals):
    cash, shares, entry = b.INITIAL, 0., None
    trades, wealth, returns = [], [], []
    for i, r in enumerate(rows):
        prior = cash + shares * (rows[i-1]['adjClose'] if i else r['adjOpen'])
        signal = signals.get(r['date'])
        if signal and not shares:
            capital = cash
            shares = cash * (1-b.COST) / r['adjOpen']; cash = 0.
            entry = {**signal, 'id':len(trades)+1, 'entryDate':r['date'], 'entryPrice':r['open'], 'entryIndex':i, 'capital':capital}
        if shares and (i-entry['entryIndex'] >= 4 or i == len(rows)-1):
            cash = shares * r['adjClose'] * (1-b.COST); shares = 0.
            trades.append({**{k:v for k,v in entry.items() if k!='entryIndex'}, 'exitDate':r['date'], 'exitPrice':r['close'], 'profit':cash-entry['capital'], 'return':cash/entry['capital']-1, 'sessions':i-entry['entryIndex']+1, 'exitReason':'Five-session exit' if i-entry['entryIndex']>=4 else 'End of data'})
            entry = None
        value = cash + shares*r['adjClose']
        returns.append(value/prior-1); wealth.append(value)
    metrics = b.stats(returns, wealth)
    metrics.update(tradeCount=len(trades),winRate=sum(t['profit']>0 for t in trades)/len(trades) if trades else None,evaluationStatus='evaluated')
    return {'metrics':metrics,'trades':trades,'equity':wealth,'returns':returns}

def benchmark(rows):
    returns, wealth = [], []
    value = b.INITIAL
    for i,r in enumerate(rows):
        ret = r['adjClose'] / (rows[i-1]['adjClose'] if i else r['adjOpen'])
        if i == 0: ret *= 1-b.COST
        if i == len(rows)-1: ret *= 1-b.COST
        value *= ret; returns.append(ret-1); wealth.append(value)
    return {'metrics':b.stats(returns,wealth),'equity':wealth,'returns':returns}

def annual(rows, sim, spy):
    out = []
    for year in sorted({r['date'][:4] for r in rows}):
        ix = [i for i,r in enumerate(rows) if r['date'].startswith(year)]
        def compute(series):
            vals = [series['returns'][i] for i in ix]; v=b.INITIAL; eq=[]
            for ret in vals: v*=1+ret; eq.append(v)
            return b.stats(vals,eq)
        own, ref = compute(sim), compute(spy)
        out.append({'year':year,'sessions':len(ix),'partial':len(ix)<240,'strategy':own,'spy':ref,'excessReturn':own['totalReturn']-ref['totalReturn']})
    return out

def build():
    stories, raw_counts = read_stories()
    spyd = {r['date']:r for r in b.price_data('SPY')}
    out, audit, alltrades = {}, {}, []
    for ticker,(name,sector) in b.NAMES.items():
        full = [r for r in b.price_data(ticker) if r['date'] in spyd]
        history, events, signals, broad, private_signals = [], [], {}, {}, []
        local = stories[ticker]; times = [s['when'] for s in local]
        for i,r in enumerate(full):
            if i == 0: continue
            prev = full[i-1]
            r['dailyReturn'] = r['adjClose']/prev['adjClose']-1
            residual = r['dailyReturn'] - (spyd[r['date']]['adjClose']/spyd[prev['date']]['adjClose']-1)
            sd = statistics.stdev(history[-60:]) if len(history)>=60 else 0
            z = (residual-statistics.mean(history[-60:]))/sd if sd else None
            history.append(residual); r['shockZ']=z
            if not START<=r['date']<=END or i+1==len(full): continue
            close = clock(r['date'],16); cutoff = clock(full[i+1]['date'],9)
            # Catalyst must precede the observed sell-off close. Overnight updates
            # cannot retroactively explain yesterday's decline.
            a=bisect.bisect_left(times,close-dt.timedelta(hours=36)); c=bisect.bisect_right(times,close)
            window=negative_window(local[a:c])
            if not window or z is None or r['dailyReturn']>-.03: continue
            grouped=collections.defaultdict(list)
            for n in window: grouped[n['category']].append(n)
            category, items = max(grouped.items(),key=lambda kv:(len({n['source'] for n in kv[1]}),len(kv[1]),kv[0]))
            source_count=len({n['source'] for n in items})
            # Hosted text is our own strategy annotation, never a vendor headline.
            note={'id':f'{ticker}-{r["date"]}','title':f'{name}: {category.lower()} during a sharp sell-off','date':r['date'],'majorCategory':category,'companyFocus':True,'sourceKind':'Derived strategy annotation','source':'RavenPack-based local screen','url':'','materialEvidence':'Material event, high company relevance and negative event sentiment passed the local screen.','exclusionReason':None}
            reason=f'{category}; {abs(r["dailyReturn"])*100:.1f}% decline; relative-return Z {z:.2f}; {source_count} distinct news source(s).'
            signal={'signalDate':r['date'],'decisionAt':cutoff.isoformat(),'z':z,'shockZ':z,'news':note,'supportingNews':[],'publisherCount':source_count,'category':category,'priceDrop':r['dailyReturn'],'reason':'Material negative company news + ≥3% decline + relative-return Z ≤ −2','importanceReason':reason}
            ev={'date':r['date'],'return':r['dailyReturn'],'z':z,'direction':'down','news':[note],'signal':z<=-2,'publisherCount':source_count,'importanceReason':reason}
            events.append(ev)
            if z<=-2:
                signals[full[i+1]['date']]=signal
                if source_count>=2: broad[full[i+1]['date']]=signal
                # Internal verification retains receipt timestamps and IDs locally.
                private_signals.append({'entryDate':full[i+1]['date'],'shockDate':r['date'],'decisionAt':cutoff.isoformat(),'shockCloseAt':close.isoformat(),'stories':[{'story_id':n['story_id'],'receivedAt':n['when'].isoformat(),'headline':n['headline'],'mean_event_sentiment':n['ess']} for n in items]})
        rows=[r for r in full if START<=r['date']<=END]
        spy=benchmark([spyd[r['date']] for r in rows]); hold=benchmark(rows)
        sims={'major':simulate(rows,signals),'corroborated':simulate(rows,broad)}
        for mode, sim in sims.items():
            sim['annual']=annual(rows,sim,spy)
            alltrades += [{'ticker':ticker,'mode':mode,**t} for t in sim['trades']]
        out[ticker]={'name':name,'cik':b.CIKS[ticker],'sector':sector,'prices':[{k:v for k,v in r.items() if k not in {'adjClose','adjOpen'}} for r in rows], 'events':events,'news':[e['news'][0] for e in events],'strategies':sims,'stock':hold,'spy':spy,'coverage':{'focusedRows':raw_counts[ticker],'negativeMaterialStories':len({(n['story_id'],n['category']) for n in local if n['ess']<=MIN_ESS}),'majorMoves':len(events),'candidateSignals':len(signals),'articles':len(events)},'lastPrice':rows[-1]['close'],'lastChange':rows[-1]['dailyReturn']}
        audit[ticker]=private_signals
    meta={'title':'Zanista · RavenPack News Reversal Lab','schemaVersion':3,'source':'RavenPack via WRDS, locally processed','start':START,'end':END,'builtAt':dt.datetime.now(dt.timezone.utc).isoformat(),'initialCapital':b.INITIAL,'costPerSide':b.COST,'holdSessions':5,'lookback':60,'entryZ':-2,'minimumDailyDrop':.03,'riskFreeAnnual':0,'companyRelevanceMinimum':MIN_RELEVANCE,'eventRelevanceMinimum':MIN_EVENT_RELEVANCE,'negativeEventSentimentMaximum':MIN_ESS,'newsWindowHours':36,'decisionTime':'09:00 America/New_York on entry day; catalyst receipt must precede prior session close','newsCoverageEnd':'2026-10-31','strategyDescription':'Buy after a ≥3% daily decline and stock-minus-SPY return Z ≤ −2 using the prior 60 sessions. Require high-relevance material negative company news in the 36h before that close. Decide by 9am New York next session, buy at its open, exit fifth held-session close. One full long position per independent ticker account; otherwise cash.','deduplication':'Deduplicate event rows within article/category and average their scores; qualify negative material articles, then count distinct source IDs within the same broad event category. Broad coverage is not independent verification of one exact story.','coverageVariant':'At least two distinct source IDs covering the same material event category before shock close. Syndication can inflate breadth.','limitations':'Retrospective archive, six selected current companies, one Dow Jones product. Not a point-in-time score reconstruction or out-of-sample study. No parameter optimization. Material association does not establish causality or overreaction. Cash and Sharpe reference 0%; no interest, tax or bid/ask model beyond 5bp per side.','publication':'Only our computed strategy results, generic annotations and aggregate counts are hosted. Licensed headlines, scores, taxonomy and identifiers stay local.'}
    data={'meta':meta,'stocks':out}
    assets=b.DIST/'assets'
    for path,value in [('data.json',data),('methodology.json',meta),('trades.json',alltrades)]:
        (assets/path).write_text(json.dumps(value,separators=(',',':'),allow_nan=False))
    provenance={'newsSource':'RavenPack via WRDS; licensed source files processed locally, not redistributed','focusedRows':sum(raw_counts.values()),'rawCompanyEventRows':975896,'coverageStart':'2023-08-01','coverageEnd':'2026-10-31','publishedContent':'Computed strategy outputs and aggregate counts only','priceFiles':{t:{'source':f'Yahoo Finance chart API, {t}, daily adjusted prices','sha256':hashlib.sha256((ROOT/(t+'.json')).read_bytes()).hexdigest()} for t in [*b.NAMES,'SPY']}}
    (assets/'provenance.json').write_text(json.dumps(provenance,indent=2))
    columns=['ticker','mode','entryDate','exitDate','entryPrice','exitPrice','signalDate','decisionAt','shockZ','priceDrop','category','publisherCount','profit','return','sessions','exitReason']
    with (assets/'trades.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore');w.writeheader();w.writerows(alltrades)
    (PRIVATE/'output/reversal_timing_audit.json').write_text(json.dumps(audit,indent=2))
    print(json.dumps({t:{m:{k:round(v,4) if isinstance(v,float) else v for k,v in sim['metrics'].items() if k in ['profit','sharpe','tradeCount','totalReturn']} for m,sim in s['strategies'].items()} for t,s in out.items()},indent=2))
    return data

if __name__=='__main__': build()
