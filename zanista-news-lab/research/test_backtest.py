"""Accounting, signal timing, materiality and publication boundary checks."""
import datetime as dt, json, math, pathlib, statistics, unittest
import ravenpack_backtest as r
import build_data as b

ROOT=pathlib.Path(__file__).resolve().parent

class AccountingTests(unittest.TestCase):
 def rows(self,n=10):
  return [{'date':(dt.date(2026,1,1)+dt.timedelta(days=i)).isoformat(),'open':100+i,'close':101+i,'adjOpen':100+i,'adjClose':101+i} for i in range(n)]
 def signals(self,rows,index=1):
  return {rows[index]['date']:{'signalDate':rows[index-1]['date'],'news':{},'reason':'synthetic'}}
 def test_exact_entry_and_fifth_close(self):
  rows=self.rows(); s=r.simulate(rows,self.signals(rows)); t=s['trades'][0]
  self.assertEqual(t['entryDate'],rows[1]['date']);self.assertEqual(t['exitDate'],rows[5]['date']);self.assertEqual(t['sessions'],5)
  expected=10000*(1-b.COST)**2*rows[5]['adjClose']/rows[1]['adjOpen']
  self.assertAlmostEqual(s['equity'][-1],expected,places=7)
  self.assertEqual(s['equity'][0],10000)
 def test_overnight_gap_is_counted(self):
  rows=self.rows(); rows[3].update(adjOpen=80,adjClose=81)
  s=r.simulate(rows,self.signals(rows));self.assertLess(s['returns'][3],-.1)
 def test_no_overlapping_positions_and_reconciliation(self):
  rows=self.rows(20); signals={**self.signals(rows,1),**self.signals(rows,2),**self.signals(rows,11)}
  s=r.simulate(rows,signals);self.assertEqual(len(s['trades']),2)
  self.assertAlmostEqual(sum(t['profit'] for t in s['trades']),s['metrics']['profit'],places=2)
  self.assertAlmostEqual(math.prod(1+x for x in s['returns'])*10000,s['equity'][-1],places=7)
 def test_final_shortened_trade_exits_and_pays_cost(self):
  rows=self.rows(3); t=r.simulate(rows,self.signals(rows,2))['trades'][0]
  self.assertEqual(t['sessions'],1);self.assertEqual(t['exitReason'],'End of data')
  self.assertAlmostEqual(t['return'],(1-b.COST)**2*rows[2]['adjClose']/rows[2]['adjOpen']-1)
 def test_cash_only_is_evaluated_with_undefined_sharpe(self):
  s=r.simulate(self.rows(),{});self.assertEqual(s['metrics']['profit'],0);self.assertIsNone(s['metrics']['sharpe']);self.assertEqual(s['metrics']['evaluationStatus'],'evaluated')
 def test_benchmark_starts_at_first_open_and_includes_dividends(self):
  rows=self.rows(2); rows[1]['adjClose']=110
  s=r.benchmark(rows);self.assertAlmostEqual(s['equity'][-1],10000*(1-b.COST)**2*110/100)
 def test_sharpe_uses_cash_days_and_sample_deviation(self):
  rows=self.rows(20);s=r.simulate(rows,self.signals(rows))
  expected=statistics.mean(s['returns'])/statistics.stdev(s['returns'])*math.sqrt(252)
  self.assertAlmostEqual(s['metrics']['sharpe'],expected)

class MaterialityTests(unittest.TestCase):
 def row(self,headline,category): return {'headline':headline,'category':category}
 def test_specific_material_event_and_matching_score_required(self):
  self.assertTrue(r.material_category(self.row('Example earnings miss expectations','earnings down')))
  self.assertIsNone(r.material_category(self.row('Example earnings miss expectations','analyst rating')))
 def test_minor_commentary_ratings_and_recaps_excluded(self):
  for title in ['Example shares fall 8%','Why Example stock falls after earnings','Example analyst downgrade after earnings','Example earnings preview: what to watch']:
   self.assertIsNone(r.material_category(self.row(title,'earnings down')))
 def test_later_positive_revision_cannot_leave_earlier_negative_active(self):
  now=dt.datetime(2026,1,1,tzinfo=dt.timezone.utc)
  a={'story_id':'synthetic','category':'test','when':now,'ess':-.8}
  revised={**a,'when':now+dt.timedelta(hours=1),'ess':.2}
  self.assertEqual(len(r.negative_window([a])),1)
  self.assertEqual(r.negative_window([a,revised]),[])
 def test_missing_scores_stay_missing(self):
  self.assertIsNone(r.number(''));self.assertIsNone(r.number('NA'));self.assertEqual(r.number('0'),0)
 def test_new_york_cutoff_handles_dst(self):
  self.assertEqual(r.clock('2026-01-05',9).hour,14)
  self.assertEqual(r.clock('2026-07-06',9).hour,13)

if __name__=='__main__':unittest.main()
