"""Separate formation-time CRSP/RavenPack robustness study; no licensed rows hosted."""
import collections,csv,datetime as dt,io,json,math,pathlib,statistics,zipfile,re
import numpy as np
import professor_framework as p

LOCAL=p.PRIVATE/'data/historical_top25'


def read_csv(name):
    file=LOCAL/name
    if file.suffix=='.zip':
        with zipfile.ZipFile(file) as z:
            with z.open(next(x for x in z.namelist() if x.endswith('.csv'))) as raw:
                return list(csv.DictReader(io.TextIOWrapper(raw,encoding='utf-8-sig')))
    with file.open() as f:return list(csv.DictReader(f))


def security_key(value):
    """Keep security identifiers textual; never round them through float."""
    text=str(value).strip()
    if text.endswith('.0'):text=text[:-2]
    if not re.fullmatch(r'[0-9]+',text):raise ValueError('Invalid permanent security identifier')
    return text


def genuine_delisting(code):
    value=p.number(code)
    if value==100:return False
    if value is not None and 200<=value<700:return True
    raise ValueError('Unsupported delisting status; verify source code before evaluating')


def terminal_payoff(last_total_return_price,delisting_return):
    value=p.number(delisting_return)
    if value is None or value < -1:raise ValueError('Missing/invalid actual delisting payoff; never replace with zero')
    return last_total_return_price*(1+value)


def build():
    manifest=json.loads((LOCAL/'manifest.json').read_text())
    members=read_csv('formation_members.csv.zip');raw=read_csv('crsp_daily.csv.zip');deletions=read_csv('delistings.csv.zip')
    links=read_csv('historical_news_links.csv.zip')
    ids=[security_key(r['permno']) for r in members]
    names={security_key(r['permno']):r['formation_ticker'] for r in members}
    start=manifest['strategy_start'];end=manifest['actual_end']
    spy=[r for r in p.legacy.price_data('SPY') if manifest['price_warmup_start']<=r['date']<=end]
    dates=[r['date'] for r in spy];idx=[i for i,d in enumerate(dates) if start<=d<=end];evaldates=[dates[i] for i in idx]
    byid=collections.defaultdict(dict)
    for row in raw:byid[security_key(row['permno'])][row['date'][:10]]=row
    actual=[r for r in deletions if genuine_delisting(r.get('dlstcd')) and start<=r['dlstdt'][:10]<=end]
    terminal={security_key(r['permno']):r for r in actual}
    prices={};terminal_days={};missing_opens=missing_returns=0
    for key in ids:
        rows=[];unit=100.;previous=None;residuals=[]
        last_observation=max(byid[key]);stop=terminal.get(key)
        terminal_date=next((d for d in dates if stop and d>last_observation),None)
        terminal_days[key]=terminal_date
        if stop and p.number(stop.get('dlret')) is None:raise ValueError('Actual delisting return missing; wider backtest blocked')
        for i,date in enumerate(dates):
            src=byid[key].get(date);is_real=src is not None
            if src:
                close=abs(p.number(src['prc']) or 0.);opening=abs(p.number(src['openprc']) or 0.)
                ret=p.number(src['ret'])
                if previous is not None and ret is None:missing_returns+=int(date>=start)
                if ret is not None and ret < -1:raise ValueError('Invalid CRSP total return below -100%')
                if ret is not None:unit*=1+ret
                if opening<=0 or close<=0:missing_opens+=int(date>=start)
                row={'date':date,'open':opening,'close':close,'volume':p.number(src['vol']) or 0.,'adjOpen':unit*opening/close if close and opening else unit,'adjClose':unit,'real':True,'marketCap':close*(p.number(src['shrout']) or 0.)*1000}
            else:
                if date==terminal_date:unit=terminal_payoff(unit,stop['dlret'])
                row={'date':date,'open':0.,'close':0.,'volume':0.,'adjOpen':unit,'adjClose':unit,'real':False,'marketCap':None}
                if previous is not None and date<=last_observation and date>=start:missing_opens+=1
            if is_real and previous is not None:
                prior=rows[-1];row['dailyReturn']=row['adjClose']/prior['adjClose']-1
                residual=row['dailyReturn']-(spy[i]['adjClose']/spy[i-1]['adjClose']-1)
                hist=residuals[-60:];sd=statistics.stdev(hist) if len(hist)==60 else 0.
                row['shockZ']=(residual-statistics.mean(hist))/sd if sd else None
                residuals.append(residual)
            else:row.update(dailyReturn=0.,shockZ=None)
            if is_real:previous=row
            rows.append(row)
        prices[key]=rows
    if missing_opens or missing_returns:raise ValueError(f'Historical execution inputs incomplete: {missing_opens} missing opens, {missing_returns} missing total returns')
    ranges=collections.defaultdict(list)
    for row in links:
        key=security_key(row['permno'])
        ranges[(key,row['rp_entity_id'])].append((p.day(row['start'],dt.date.min),p.day(row['end'],dt.date.max)))
    previous_ids=p.TICKERS;p.TICKERS=ids
    try:
        with zipfile.ZipFile(LOCAL/'news_relevance90.csv.zip') as z:
            with z.open(next(n for n in z.namelist() if n.endswith('.csv'))) as rawfile:
                def transformed():
                    reader=csv.DictReader(io.TextIOWrapper(rawfile,encoding='utf-8-sig'))
                    for row in reader:
                        row['research_ticker']=security_key(row['research_permno'])
                        yield row
                articles,audit=p.collapse_rows(transformed(),ranges)
    finally:p.TICKERS=previous_ids
    feats={};reruns={}
    for key in ids:
        daily,reruns[key]=p.assign_articles(articles[key],dates)
        feats[key]=p.features_from_articles(daily,dates,prices[key])
    selected=json.loads((p.ROOT/'selected_model.json').read_text())['halfLife']
    reference=p.simulate([[spy[i] for i in idx]],np.ones((len(idx),1)),evaldates)
    simulations=[]
    local_signals=[]
    for half in p.HALVES:
        for attention in [False,True]:
            generated={key:p.raw_targets(feats[key],half,attention) for key in ids}
            raw_weights={key:generated[key][0] for key in ids}
            if half==selected:
                for key in ids:
                    for i in idx:
                        f=feats[key][i]
                        local_signals.append({'security_id':key,'ticker':names[key],'date':dates[i],'attention':attention,'cutoff':f['cutoff'],'D':f['variants']['material']['D'],'S':generated[key][1][i],'targetWeight':raw_weights[key][i] if prices[key][i]['real'] else 0.,'relevantArticles':f['relevantArticles'],'supportingStoryIds':'|'.join(f['qualifyingStoryIds'])})
            weights=[]
            for i in idx:
                weights.append([raw_weights[key][i] if prices[key][i]['real'] and (not terminal_days[key] or dates[i]<terminal_days[key]) else 0. for key in ids])
            for cost in p.COSTS:
                sim=p.simulate([[prices[key][i] for i in idx] for key in ids],weights,evaldates,cost)
                simulations.append({'halfLife':half,'attention':attention,'cost':cost,'primary':half==selected and cost=='ordinary','net':sim['metrics'],'gross':sim['grossMetrics'],'excessReturn':sim['metrics']['totalReturn']-reference['metrics']['totalReturn'],'equity':sim['equity'] if half==selected and cost=='ordinary' else None})
    formation_cap=[];formation_liquidity=[]
    for key in ids:
        formation_row=byid[key].get('2023-10-31')
        if formation_row:formation_cap.append(abs(p.number(formation_row['prc']))*(p.number(formation_row['shrout']) or 0.)*1000)
    cap_cuts=np.quantile(formation_cap,[1/3,2/3]).tolist()
    formation_adv={security_key(r['permno']):float(r['formation_adv']) for r in members}
    liq_cuts=np.quantile(list(formation_adv.values()),[1/3,2/3]).tolist()
    groups=collections.defaultdict(list);anchor_count=0
    for key in ids:
        for i in idx:
            f=feats[key][i]
            if not (f['shockReturn']<=-.03 and f['shockZ'] is not None and f['shockZ']<=-2 and f['variants']['material']['D']<0 and f['variants']['material']['qualifyingArticles']):continue
            anchor_count+=1
            if i+5>=len(dates) or dates[i+5]>end:continue
            ret=prices[key][i+5]['adjOpen']/prices[key][i]['adjOpen']-1
            excess=ret-(spy[i+5]['adjOpen']/spy[i]['adjOpen']-1)
            cap=prices[key][i-1]['marketCap'];adv=formation_adv[key]
            cap_group='Lower within sample' if cap<cap_cuts[0] else 'Middle within sample' if cap<cap_cuts[1] else 'Higher within sample'
            liq_group='Lower within sample' if adv<liq_cuts[0] else 'Middle within sample' if adv<liq_cuts[1] else 'Higher within sample'
            for dim,value in [('Company size',cap_group),('Formation liquidity',liq_group),('Event type',f['category'] or 'Material event')]:groups[(dim,value)].append((ret,excess))
    report={'status':'evaluated','inputHashes':manifest.get('file_sha256',{}),'configurationSource':'Preexisting pilot setting used for an earlier-period descriptive comparison, not an out-of-sample selection','start':start,'end':end,'formationDate':'2023-10-31','universeCount':len(ids),'universeTickers':sorted(names.values()),'selection':manifest['selection'],'newsEventRows':manifest['news_event_rows'],'priceRows':manifest['price_rows'],'mappingRejectedRows':audit.get('mappingRejectedRows',0),'delistingTableRows':len(deletions),'actualDelistings':len(actual),'delistingCodes':dict(collections.Counter(r.get('dlstcd','') for r in deletions)),'setups':anchor_count,'halfLifeUsed':selected,'simulations':simulations,'spy':{'metrics':reference['metrics'],'equity':reference['equity']},'groups':[{'dimension':d,'group':g,'n':len(vals),'meanFiveSessionReturn':statistics.mean(v[0] for v in vals),'meanFiveSessionExcess':statistics.mean(v[1] for v in vals)} for (d,g),vals in sorted(groups.items())],'notes':['Separate early-period robustness check, not a 2025–26 holdout. The account CRSP vintage ends Dec 31, 2024.','Universe formed before strategy start, with one primary share class per company; no subsequent survival filter.','Code 100 is active/end-of-vintage, not an actual delisting. Terminal payoff timing uses the next market session after the last observed price, a disclosed accounting approximation rather than a verified settlement date; missing actual payoff blocks the study.','CRSP total-return closes and same-day open/close ratio produce synthetic dividend-adjusted opens. This is an adjusted-price proxy, not verified dividend reinvestment execution.','Company-size buckets use prior-session price × shares outstanding. Cutpoints are fixed using October 31 formation capitalization; all labels are relative within this liquid sample.','Unknown historical short availability means shorts remain disabled.'],'delistingCodeReference':'https://www.crsp.org/wp-content/uploads/2023/08/CRSP10-User-Guide.pdf'}
    (p.ASSETS/'historical-study.json').write_text(json.dumps(report,separators=(',',':'),allow_nan=False))
    with (p.PRIVATE/'output/historical_daily_signals.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(local_signals[0]));writer.writeheader();writer.writerows(local_signals)
    (p.PRIVATE/'output/historical_robustness_results.json').write_text(json.dumps(report,indent=2))
    print(json.dumps({k:report[k] for k in ['status','start','end','universeCount','newsEventRows','actualDelistings','setups']}))
    return report

if __name__=='__main__':build()
