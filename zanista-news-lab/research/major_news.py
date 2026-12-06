"""Conservative, auditable major-company-event screening; no return optimization."""
import datetime as dt
import re
import urllib.parse

EVENT_RULES = [
 ('Trade policy', r'\b(?:tariffs?|import duties|export controls?|export restrictions?|export (?:ban|bans|rules))\b'),
 ('Regulatory / legal action', r'\b(?:doj|ftc|faa|antitrust|lawsuit|settlement|regulator\w*|court ruling|criminal charges|fraud charges|board probe)\b'),
 ('Safety / production disruption', r'\b(?:grounded|grounding|recalls?|strikes?|panel blowout|door plug|production halt|halts? production|production expansion|factory shutdown|safety investigation)\b'),
 ('Earnings / guidance / deliveries', r'\b(?:earnings|guidance|quarterly results|quarterly loss|profit warning|post-earnings|production growth|(?:q[1-4]) results|reports? (?:hefty |a |an )?(?:loss|profit)|cfo.{0,55}profit|deliveries.{0,40}\d+(?:\.\d+)?%|sales.{0,30}\d+(?:\.\d+)?%)\b'),
 ('Major product / pricing event', r'\b(?:robotaxi (?:unveiling|unveil|launch)|(?:raises?|raising|hikes?) prices|price hikes|macbook and ipad price)\b'),
 ('Leadership / financing event', r'\b(?:names (?:a )?new ceo|ceo (?:resigns?|steps down|fired)|bankruptcy|debt default|capital raise|equity offering|mass layoffs)\b'),
]
COMMENTARY = re.compile(r"\b(?:opinion|how to trade|why .{0,50}(?:stocks?|shares)|is it time|should you|stocks to buy|departure odds|affair|price target|downgrades?|upgrades?|analysts?|wall street firm|sell.{0,3}call|buy.{0,3}call|buy the dip|some say|trade secrets|what to watch|what travelers need to know|winners and losers|our (?:tech )?stocks|here.{0,3}how|ahead of|upcoming|preview|faces .{0,20}test|since .{0,25}(?:blowout|grounding))\b", re.I)

def classify(title):
    if COMMENTARY.search(title):
        return {'majorCategory':None,'materialEvidence':None,'exclusionReason':'Commentary, analyst action, speculation or incidental discussion'}
    for category,pattern in EVENT_RULES:
        m=re.search(pattern,title,re.I)
        if m:
            return {'majorCategory':category,'materialEvidence':m.group(0),'exclusionReason':None}
    return {'majorCategory':None,'materialEvidence':None,'exclusionReason':'No specific major corporate event identified'}

def publisher(url):
    host=(urllib.parse.urlsplit(url).hostname or '').lower()
    if host.endswith('bbc.co.uk') or host.endswith('bbc.com'):return 'BBC'
    parts=host.split('.')
    return '.'.join(parts[-2:]) if len(parts)>1 else host

def topic_words(title,company_pattern):
    text=re.sub(company_pattern,' ',title,flags=re.I)
    ignored=set('a an the and or for to of in on at by with from as is are was were be this that its it says said stock stocks shares fall falls drops drop lower after before today news market markets'.split())
    return set(re.findall(r'[a-z0-9]+',text.lower()))-ignored

def select_event(window,cutoff,daily_return,z,company_pattern):
    """Uses only the pre-entry news window, price and preexisting rules.
    Multiple publishers must cover the same category with at least two shared
    non-generic headline words; publisher counts are not independent verification.
    """
    if z is None or z>-2 or daily_return>-.03:return None
    eligible=[n for n in window if n.get('majorCategory') and n.get('companyFocus') and
              dt.timedelta(0)<=cutoff-dt.datetime.fromisoformat(n['seenAt'])<=dt.timedelta(hours=36)]
    if not eligible:return None
    clusters=[]
    for n in eligible:
        words=topic_words(n['title'],company_pattern)
        related=[a for a in eligible if a['majorCategory']==n['majorCategory'] and
                 (a['id']==n['id'] or len(words&topic_words(a['title'],company_pattern))>=2)]
        publishers=sorted({publisher(a['url']) for a in related})
        clusters.append((len(publishers),dt.datetime.fromisoformat(n['seenAt']),n,related,publishers))
    _,_,chosen,support,publishers=max(clusters,key=lambda x:(x[0],x[1]))
    return {'news':chosen,'supportingNews':support,'publisherCount':len(publishers),'publishers':publishers,
            'category':chosen['majorCategory'],'priceDrop':daily_return,
            'importanceReason':f"{chosen['majorCategory']}; {abs(daily_return)*100:.1f}% daily decline; relative-return Z {z:.2f}; {len(publishers)} publisher group(s)"}
