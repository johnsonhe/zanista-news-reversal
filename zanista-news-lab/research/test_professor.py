"""Economic/timing invariants, independent synthetic examples, output boundary."""
import csv,datetime as dt,io,json,math,pathlib,unittest,zipfile
import numpy as np
import professor_framework as p
ROOT=pathlib.Path(__file__).resolve().parent

class SignalTests(unittest.TestCase):
 def test_historical_mapping_rejects_outside_validity_dates(self):
  ranges={('SYNTH','entity'):[(dt.date(2024,1,1),dt.date(2024,12,31))]}
  self.assertTrue(p.valid_mapping('SYNTH','entity',p.receipt('2024-06-01T12:00:00Z'),ranges))
  self.assertFalse(p.valid_mapping('SYNTH','entity',p.receipt('2025-01-01T12:00:00Z'),ranges))
  self.assertFalse(p.valid_mapping('OTHER','entity',p.receipt('2024-06-01T12:00:00Z'),ranges))
 def test_half_life_decays_after_new_news_stops(self):
  for h in [1,3,5]:
   x=p.smooth([-1.]+[0.]*h,h)
   self.assertAlmostEqual(x[-1],x[0]/2)
 def test_no_carry_and_missing_feed_are_distinct(self):
  self.assertEqual(p.smooth([-.4,0.,None],0),[-.4,0.,None])
 def test_sizing_does_not_fill_cash_to_full_exposure(self):
  w,blocked=p.cap_weights([.01,.02,-.02]);np.testing.assert_allclose(w,[.01,.02,0.]);self.assertEqual(blocked,1)
  w,_=p.cap_weights([.8,.7]);self.assertAlmostEqual(sum(w),1.)
 def test_short_available_is_explicit(self):
  w,_=p.cap_weights([-.1,.1],[True,False]);np.testing.assert_allclose(w,[-.1,.1])
 def test_weekend_and_dst_windows_use_receipt_before_cutoff(self):
  dates=['2026-03-06','2026-03-09','2026-03-10']
  def a(stamp,base,text):return {'when':p.receipt(stamp),'source':'synthetic','textHash':text,'base':base}
  items=[a('2026-03-07T18:00:00Z','sat','one'),a('2026-03-09T12:59:59Z','mon','two'),a('2026-03-09T13:00:00Z','exact','three')]
  windows,_=p.assign_articles(items,dates)
  self.assertEqual(len(windows[1]),2);self.assertEqual(len(windows[2]),1)
 def test_reruns_removed_changed_followups_retained(self):
  dates=['2026-01-02','2026-01-05','2026-01-06']
  base={'source':'test','textHash':'same','base':'one'}
  items=[{**base,'when':p.receipt('2026-01-03T12:00:00Z')},{**base,'base':'two','when':p.receipt('2026-01-04T12:00:00Z')},{**base,'base':'three','textHash':'changed','when':p.receipt('2026-01-04T18:00:00Z')}]
  windows,reruns=p.assign_articles(items,dates);self.assertEqual(reruns,1);self.assertEqual(len(windows[1]),2)
 def feature(self,d,z=-3,drop=-.04,att=0):
  return {'variants':{'material':{'D':d,'qualifyingArticles':int(d!=0)}},'feedState':'unverified','shockReturn':drop,'shockZ':z,'attentionWarmup':True,'attentionZ':att}
 def test_reversal_requires_shock_and_negative_daily_news(self):
  fs=[self.feature(-1,z=-1),self.feature(-1),self.feature(0,drop=0)]
  w,_=p.raw_targets(fs,0);self.assertEqual(w,[0.,.02,0.])
 def test_fading_exposure_and_attention_do_not_use_future_news(self):
  fs=[self.feature(-1),self.feature(0,drop=0),self.feature(0,drop=0)]
  a,_=p.raw_targets(fs,1);self.assertGreater(a[0],a[1]);self.assertGreater(a[1],a[2])
  changed=fs+[self.feature(-1,att=20)]
  b,_=p.raw_targets(changed,1);self.assertEqual(a,b[:3])
 def test_delay_is_one_session_shift(self):
  fs=[self.feature(-1),self.feature(0),self.feature(-1)]
  a,_=p.raw_targets(fs,0);b,_=p.raw_targets(fs,0,delay=1);self.assertEqual(b,[0.]+a[:-1])
 def test_articles_have_equal_weight_despite_event_count(self):
  many={'events':{str(i):{'score':1.,'fresh':True,'material':True} for i in range(10)}}
  one={'events':{'one':{'score':-1.,'fresh':True,'material':True}}}
  self.assertEqual((p.article_score(many,True)+p.article_score(one,True))/2,0.)
 def test_recap_ablation_keeps_existing_material_article_scores(self):
  article={'events':{'material':{'score':-1.,'fresh':True,'material':True},'unrelated':{'score':1.,'fresh':True,'material':False}},'category':'Material event','recap':False,'hasSentiment':True,'source':'synthetic','storyIds':{'synthetic'}}
  price=[{'date':'2026-01-02','close':100,'volume':1000}]
  f=p.features_from_articles([[article]],['2026-01-02'],price)[0]
  self.assertEqual(f['variants']['material']['D'],-1)
  self.assertEqual(f['variants']['withRecaps']['D'],-1)
 def test_freshness_and_missing_scores_are_not_neutral_records(self):
  a={'events':{'old':{'score':-1.,'fresh':False,'material':True}}}
  self.assertIsNone(p.article_score(a,True));self.assertEqual(p.article_score(a,True,False),-1)
 def test_half_life_selector_uses_eligible_validation_results(self):
  def result(sharpe,n=3):return {'metrics':{'sharpe':sharpe,'tradeCount':n,'activeIntervals':10,'totalReturn':.01}}
  h,_=p.pick_half_life({0:result(1),1:result(2),3:result(9,1),5:result(-1)});self.assertEqual(h,1)

class PortfolioTests(unittest.TestCase):
 def test_invalid_execution_open_is_not_silently_traded(self):
  rows=[{'adjOpen':0.,'adjClose':100.,'open':0.,'close':100.}]
  with self.assertRaises(ValueError):p.simulate([rows],[[.02]],['2026-01-02'])
 def rows(self):
  return [{'adjOpen':x,'adjClose':x,'open':x,'close':x} for x in [100.,110.,99.]]
 def test_open_to_open_execution_and_costs_reconcile(self):
  # Hold a fixed 10% weight then close. Entry fee solution is independent:
  # NAV_after=10000/(1+0.1*fee); buy 10% of NAV_after at 100.
  fee=.0005;after=10000/(1+.1*fee);shares=.1*after/100
  expected=10000-.1*after*fee+shares*10-shares*110*fee
  s=p.simulate([self.rows()],[[.1],[0.],[0.]],['2026-01-02','2026-01-05','2026-01-06'])
  self.assertAlmostEqual(s['equity'][-1],expected,places=6)
  self.assertEqual(s['trades'][0]['exitAt'],'open')
  self.assertAlmostEqual(sum(t['profit'] for t in s['trades']),s['metrics']['profit'],places=6)
  self.assertAlmostEqual(math.prod(1+x for x in s['returns'])*10000,s['equity'][-1],places=6)
 def test_higher_costs_reduce_same_signal_result(self):
  a=p.simulate([self.rows()],[[.02],[.01],[0]],['2026-01-02','2026-01-05','2026-01-06'])
  b=p.simulate([self.rows()],[[.02],[.01],[0]],['2026-01-02','2026-01-05','2026-01-06'],'higher')
  self.assertLess(b['metrics']['profit'],a['metrics']['profit'])
 def test_unknown_shorts_are_excluded(self):
  s=p.simulate([self.rows()],[[-.1],[-.1],[0]],['2026-01-02','2026-01-05','2026-01-06'])
  self.assertEqual(s['metrics']['profit'],0);self.assertEqual(s['metrics']['blockedShortOrders'],2)
 def test_short_borrow_weekend_cost_and_sign_flip(self):
  rows=self.rows();dates=['2026-01-02','2026-01-05','2026-01-06']
  s=p.simulate([rows],[[-.1],[.1],[0]],dates,borrow_available=np.ones((3,1),bool))
  self.assertGreater(s['metrics']['costs']['borrow'],0)
  self.assertEqual(len(s['trades']),2)
  self.assertAlmostEqual(sum(t['profit'] for t in s['trades']),s['metrics']['profit'],places=6)
  self.assertAlmostEqual((s['metrics']['longContribution']+s['metrics']['shortContribution'])*10000,s['metrics']['profit'],places=6)
 def test_period_final_liquidation_cost_is_included(self):
  rows=[{'adjOpen':100,'adjClose':100,'open':100,'close':100}]
  s=p.simulate([rows],[[1.]],['2026-01-02'])
  self.assertAlmostEqual(s['equity'][-1],10000*(1-.0005)/(1+.0005),places=6)
  self.assertEqual(s['trades'][0]['exitAt'],'close')
 def test_gross_cap_with_multiple_assets_and_fading_weights(self):
  s=p.simulate([self.rows(),self.rows()],[[.8,.8],[.01,.01],[0,0]],['2026-01-02','2026-01-05','2026-01-06'])
  self.assertLessEqual(s['metrics']['maxGrossExposure'],1)
  self.assertAlmostEqual(sum(s['weights'][1]),.02)

class PublishedStudyTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.data=json.loads((ROOT.parent/'dist/assets/data.json').read_text());cls.study=json.loads((ROOT.parent/'dist/assets/professor.json').read_text())
 def test_chronological_selection_and_test_disclosure(self):
  x=self.study['periods'];self.assertLess(x['training']['end'],x['validation']['start']);self.assertLess(x['validation']['end'],x['test']['start'])
  self.assertIn('retrospective',self.study['protocol']['specification']['testStatus'])
  vals={h:next(row for row in self.study['experiments'] if row['halfLife']==h and not row['attention'] and row['delay']==0 and row['cost']=='ordinary' and not row['recaps'])['periods']['validation']['net'] for h in p.HALVES}
  h,_=p.pick_half_life({k:{'metrics':v} for k,v in vals.items()});self.assertEqual(h,self.study['selectedHalfLife'])
 def test_required_experiments_and_shared_half_life(self):
  self.assertEqual(len(self.study['experiments']),64)
  selected=[r for r in self.study['experiments'] if r['selected']]
  self.assertEqual(len(selected),2);self.assertEqual(len({r['halfLife'] for r in selected}),1)
 def test_account_and_episode_reconciliation(self):
  for stock in self.data['stocks'].values():
   for sim in stock['strategies'].values():
    self.assertEqual(len(sim['returns']),len(stock['prices']))
    self.assertAlmostEqual(sum(t['profit'] for t in sim['trades']),sim['metrics']['profit'],places=5)
    self.assertAlmostEqual(math.prod(1+x for x in sim['returns'])*10000,sim['equity'][-1],places=5)
    self.assertLessEqual(sim['metrics']['maxGrossExposure'],1.)
 def test_cost_components_and_contributions_reconcile(self):
  for model in self.study['primary'].values():
   for result in model.values():
    m=result['metrics'];self.assertAlmostEqual((m['longContribution']+m['shortContribution'])*10000-m['costs'].get('financing',0),m['profit'],places=5)
    self.assertEqual(m['shortContribution'],0)
 def test_licensed_fields_and_text_do_not_leak(self):
  forbidden={'headline','event_text','rp_story_id','provider_story_id','rp_entity_id','rp_source_id','event_sentiment_score','event_similarity_key','supportingStoryIds','D','S'}
  def walk(v):
   if isinstance(v,dict):
    self.assertFalse(set(v)&forbidden)
    for x in v.values():walk(x)
   elif isinstance(v,list):
    for x in v:walk(x)
  for filename in ['data.json','professor.json','daily-signals.json','trades.json','provenance.json','historical-study.json']:
   walk(json.loads((ROOT.parent/'dist/assets'/filename).read_text()))
 @unittest.skipUnless((p.PRIVATE/'data/raw/news_relevance90.csv.zip').exists(), 'requires local licensed WRDS inputs')
 def test_licensed_headlines_not_relabelled_as_hosted_titles(self):
  strings=set()
  def collect(x):
   if isinstance(x,str):strings.add(x)
   elif isinstance(x,dict):
    for v in x.values():collect(v)
   elif isinstance(x,list):
    for v in x:collect(v)
  for filename in ['data.json','professor.json','daily-signals.json','trades.json']:
   collect(json.loads((ROOT.parent/'dist/assets'/filename).read_text()))
  leaks=0
  with zipfile.ZipFile(p.PRIVATE/'data/raw/news_relevance90.csv.zip') as z:
   with z.open(next(n for n in z.namelist() if n.endswith('.csv'))) as raw:
    reader=csv.DictReader(io.TextIOWrapper(raw,encoding='utf-8-sig'));reader.fieldnames=[n.lower() for n in reader.fieldnames]
    for row in reader:
     headline=row.get('headline','')
     leaks+=bool(len(headline)>30 and headline in strings)
  self.assertEqual(leaks,0,'Licensed headline content found in hosted text fields')
 @unittest.skipUnless((p.PRIVATE/'output/professor_daily_signals.csv').exists(), 'requires local licensed WRDS inputs')
 def test_local_daily_audit_has_support_for_active_primary_signals(self):
  with (p.PRIVATE/'output/professor_daily_signals.csv').open() as f:
   active=[r for r in csv.DictReader(f) if float(r['targetWeight'])>0 and r['mode']=='major']
  self.assertTrue(active)
  for row in active:
   self.assertTrue(row['supportingStoryIds'])
   self.assertLess(float(row['D']),0)
   self.assertEqual(p.receipt(row['cutoff']).astimezone(p.legacy.NY).hour,9)

if __name__=='__main__':unittest.main()
