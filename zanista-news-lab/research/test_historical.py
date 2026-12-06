"""Protect the wider-universe adapter from false survival/payoff assumptions."""
import unittest
import historical_robustness as h
class HistoricalAccountingTests(unittest.TestCase):
 def test_active_end_of_vintage_is_not_a_delisting(self):
  self.assertFalse(h.genuine_delisting('100'))
  self.assertTrue(h.genuine_delisting('231'))
  with self.assertRaises(ValueError):h.genuine_delisting('999')
 def test_missing_terminal_payoff_is_not_zero(self):
  with self.assertRaises(ValueError):h.terminal_payoff(100.,'')
  with self.assertRaises(ValueError):h.terminal_payoff(100.,'-2')
 def test_actual_delisting_payoff_is_applied(self):
  self.assertEqual(h.terminal_payoff(100.,'-.4'),60.)
  self.assertEqual(h.terminal_payoff(100.,'-1'),0.)
 def test_identifiers_remain_text_without_losing_zeroes(self):
  self.assertEqual(h.security_key('00123'),'00123')
  self.assertEqual(h.security_key('00123.0'),'00123')
  with self.assertRaises(ValueError):h.security_key('1e5')

class PublishedHistoricalStudyTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  import json
  cls.data=json.loads((h.p.ASSETS/'historical-study.json').read_text())
 def test_earlier_period_is_not_presented_as_recent_holdout(self):
  r=self.data
  self.assertLess(r['formationDate'],r['start']);self.assertEqual(r['end'],'2024-12-31')
  self.assertLess(r['end'],h.p.PERIODS['test'][0]);self.assertEqual(r['universeCount'],25)
  self.assertEqual(r['actualDelistings'],1);self.assertEqual(r['mappingRejectedRows'],0)
 def test_all_historical_sensitivities_are_evaluated(self):
  rows=self.data['simulations'];self.assertEqual(len(rows),16)
  self.assertEqual({r['halfLife'] for r in rows},set(h.p.HALVES))
  self.assertEqual({r['cost'] for r in rows},set(h.p.COSTS))
  for r in rows:self.assertEqual(r['net']['evaluationStatus'],'evaluated')
 def test_portfolio_equity_exposure_and_contributions_reconcile(self):
  for r in self.data['simulations']:
   m=r['net'];self.assertLessEqual(m['maxGrossExposure'],1)
   self.assertAlmostEqual((m['longContribution']+m['shortContribution'])*10000,m['profit'],places=5)
   if r['primary']:self.assertAlmostEqual(r['equity'][-1],m['endingValue'],places=5)
 def test_size_groups_and_input_hashes_are_recorded(self):
  self.assertTrue(any(r['dimension']=='Company size' for r in self.data['groups']))
  self.assertTrue(self.data['inputHashes'])

if __name__=='__main__':unittest.main()
