import sys, unittest, tempfile, json, csv, zipfile
from pathlib import Path
from datetime import datetime, timedelta, timezone

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pipeline as p

def sample_map():
    sec={'fields':['cik','name','ticker','exchange'],'data':[
        [1,'Apple Inc.','AAPL','Nasdaq'],[2,'Microsoft Corp','MSFT','Nasdaq'],
        [3,'Alphabet Inc.','GOOG','Nasdaq'],[3,'Alphabet Inc.','GOOGL','Nasdaq'],
        [4,'Target Corp','TGT','NYSE'],[5,'Acme Corp','ACM','NYSE'],[6,'Acme Inc','ACME','NYSE']]}
    constituents=[{'Symbol':t,'Security':n,'CIK':str(c),'GICS Sector':'Technology'} for c,n,t,e in sec['data']]
    return p.build_map(sec,constituents,'2026-01-01T00:00:00+00:00')

def observation(gid='20260102000000-0',url='https://example.org/story?utm_source=x',orgs='Microsoft Corp',title='Company update'):
    fields=['']*27;fields[0]=gid;fields[1]=gid.split('-')[0];fields[3]='example.org';fields[4]=url
    fields[13]=orgs;fields[15]='-4,1,5,6,0,0,100';fields[26]='<PAGE_TITLE>'+title+'</PAGE_TITLE>'
    return p.parse_gkg(fields,'2026-01-02T01:00:00+00:00')

class MatchingTests(unittest.TestCase):
    def setUp(self):self.m=sample_map()
    def match(self,*names):return p.match_organizations(names,self.m)
    def test_legal_name_and_suffix_alias(self):
        r=self.match('MICROSOFT corporation')[0]
        # Aliases are exact after normalization, not guessed suffix substitutions.
        self.assertEqual(r['status'],'unmatched')
        self.assertEqual(self.match('Microsoft')[0]['ticker'],'MSFT')
        self.assertEqual(self.match('Apple Inc.')[0]['ticker'],'AAPL')
    def test_generic_name_abstention(self):
        self.assertEqual(self.match('Apple')[0]['status'],'ambiguous_name_review')
        self.assertEqual(self.match('Target')[0]['status'],'ambiguous_name_review')
    def test_corroboration_requires_same_company(self):
        rows=self.match('Apple','Microsoft Corp')
        self.assertEqual(next(r for r in rows if r['organization']=='Apple')['status'],'ambiguous_name_review')
        self.assertTrue(all(r['status']=='matched' for r in self.match('Apple','Apple Inc.')))
    def test_share_classes_not_arbitrarily_chosen(self):
        r=self.match('Alphabet Inc')[0]
        self.assertEqual(r['status'],'share_class_review');self.assertIsNone(r['ticker'])
        self.assertEqual(r['candidate_tickers'],['GOOG','GOOGL'])
    def test_alias_collision(self):
        self.assertEqual(self.match('Acme')[0]['status'],'alias_collision_review')
    def test_no_ticker_or_substring_guessing(self):
        for name in ('AAPL','MSFT','Microsoft Research Institute','Pineapple'):
            self.assertEqual(self.match(name)[0]['status'],'unmatched')
    def test_cik_mismatch_quarantined(self):
        s={'fields':['cik','name','ticker','exchange'],'data':[[1,'Apple Inc','AAPL','Nasdaq']]}
        m=p.build_map(s,[{'Symbol':'AAPL','Security':'Apple','CIK':'2','GICS Sector':'Tech'}],'2026-01-01T00:00:00Z')
        self.assertFalse(m['entities']);self.assertEqual(len(m['conflicts']),1)
    def test_dated_explicit_share_class_choice(self):
        p.apply_overrides(self.m,{'ticker_preferences':[{'cik':'0000000003','preferred_ticker':'GOOGL','valid_from':'2026-01-01','source_url':'https://example.org/choice'}]})
        self.assertEqual(self.match('Alphabet')[0]['ticker'],'GOOGL')
        with self.assertRaises(ValueError):p.apply_overrides(self.m,{'aliases':[{'cik':'0000000003','alias':'Google'}]})

class IngestTests(unittest.TestCase):
    def test_receipt_not_publication_timing(self):
        r=observation();self.assertEqual(r['available_at_utc'],'2026-01-02T01:00:00+00:00')
        self.assertIsNone(r['company_sentiment']);self.assertEqual(r['document_tone'],-4)
    def test_url_tracking_removed_identity_preserved(self):
        self.assertEqual(p.canonical_url('https://example.org/a?id=1&utm_medium=x#part'),'https://example.org/a?id=1')
        self.assertNotEqual(p.canonical_url('https://example.org/a?id=1'),p.canonical_url('https://example.org/a?id=2'))
    def test_bad_record_rejected(self):
        with self.assertRaises(ValueError):p.parse_gkg(['x'],'2026-01-01T00:00:00Z')
        with self.assertRaises(ValueError):observation('20270101000000-0')
    def test_duplicates_and_same_time_history(self):
        m=sample_map();a=observation();b=observation('20260102000000-1','https://example.org/story2')
        for o in (a,b):o['matches']=p.match_organizations(o['organizations'],m)
        rows=p.company_rows([a,a,b]);self.assertEqual(len(rows),2)
        self.assertTrue(all(r['prior_headlines']==0 for r in rows))
        b['available_at_utc']='2026-01-02T02:00:00Z'
        rows=p.company_rows([b,a]);self.assertEqual(rows[1]['max_prior_title_similarity'],1)
        self.assertEqual(rows[1]['prior_headlines'],1)

class ReversalTests(unittest.TestCase):
    def setUp(self):
        self.m=sample_map();self.cutoff=p.utc('2026-06-01T20:15:00Z');self.since=p.utc('2026-05-29T20:00:00Z')
        self.session='2026-06-01';self.prices=[]
        # Synthetic observations are only for checking the accounting and gate.
        spy=100.;stock=100.
        start=datetime(2026,6,1)-timedelta(days=61)
        for i in range(62):
            date=(start+timedelta(days=i)).date().isoformat()
            if i:
                spy*=1.001
                stock*=1.001+(-.08 if i==61 else (.002 if i%2 else -.002))
            for ticker,px in [('SPY',spy),('MSFT',stock)]:
                self.prices.append({'date':date,'ticker':ticker,'adj_close':px,'available_at_utc':date+'T20:00:00Z'})
        self.news=[{'ticker':'MSFT','cik':'0000000002','article_key':'story1','available_at_utc':'2026-06-01T19:00:00Z'},
            {'ticker':'MSFT','cik':'0000000002','article_key':'prior1','available_at_utc':'2026-05-28T19:00:00Z'}]
        self.tmp=tempfile.TemporaryDirectory(dir=p.ROOT);self.addCleanup(self.tmp.cleanup)
        f=Path(self.tmp.name)/'article.txt';f.write_text('The report repeats the old allegation. No new ruling is reported.')
        self.label={'article_key':'story1','cik':'0000000002','analysis_at_utc':'2026-06-01T20:10:00Z',
            'text_available_at_utc':'2026-06-01T19:00:00Z','text_path':str(f.relative_to(p.ROOT)),
            'text_sha256':p.digest(f.read_bytes()),'evidence_excerpt':'repeats the old allegation',
            'method':'human_review','company_relevant':True,'company_sentiment':'negative',
            'stale_information':True,'material_new_information':False,'prior_article_keys':['prior1']}
    def run_gate(self,labels=None):
        return p.screen(self.news,self.prices,[self.label] if labels is None else labels,self.session,self.cutoff,self.since,self.m)[0]
    def test_only_negative_shock_and_stale_negative_news_qualifies(self):
        r=self.run_gate();self.assertLess(r['price_shock_z'],-2);self.assertEqual(r['status'],'reversal_research_candidate')
    def test_positive_news_not_followed(self):
        self.label['company_sentiment']='positive';self.assertEqual(self.run_gate()['status'],'abstain')
    def test_new_material_information_vetoes_reversal(self):
        self.label['material_new_information']=True
        self.assertIn('new_or_unknown_material_information',self.run_gate()['reasons'])
    def test_unreviewed_news_blocks_signal(self):
        self.assertIn('unreviewed_company_news',self.run_gate([])['reasons'])
        self.news.append({**self.news[0],'article_key':'story2'})
        self.assertIn('unreviewed_company_news',self.run_gate()['reasons'])
    def test_future_annotation_blocked(self):
        self.label['analysis_at_utc']='2026-06-02T12:00:00Z'
        self.assertIn('annotation_or_text_unavailable_at_cutoff',self.run_gate()['reasons'])
    def test_future_prices_not_used(self):
        self.prices[-1]['available_at_utc']='2026-06-02T12:00:00Z'
        self.assertIn('insufficient_asof_price_history',self.run_gate()['reasons'])
    def test_model_training_after_event_blocked(self):
        self.label.update(method='model',model_id='test',model_training_cutoff_utc='2026-07-01T00:00:00Z')
        self.assertIn('model_time_leakage_not_resolved',self.run_gate()['reasons'])
    def test_bad_evidence_or_unknown_materiality_blocks(self):
        self.label['evidence_excerpt']='not in the evidence'
        self.assertIn('invalid_text_evidence',self.run_gate()['reasons'])
        self.label['evidence_excerpt']='repeats the old allegation';self.label['material_new_information']=None
        self.assertIn('new_or_unknown_material_information',self.run_gate()['reasons'])
    def test_no_price_shock_no_trade(self):
        self.prices[-1]['adj_close']=self.prices[-3]['adj_close']*1.001
        self.assertIn('no_extreme_negative_price_shock',self.run_gate()['reasons'])
    def test_future_map_rejected(self):
        self.m['snapshot_at_utc']='2026-07-01T00:00:00Z'
        with self.assertRaises(ValueError):self.run_gate()
    def test_staleness_requires_earlier_evidence(self):
        self.label['prior_article_keys']=['story1']
        self.assertIn('missing_or_future_prior_news_evidence',self.run_gate()['reasons'])
    def test_empty_annotation_template_abstains(self):
        self.label['text_path']=None
        self.assertIn('incomplete_annotation',self.run_gate()['reasons'])

if __name__=='__main__':unittest.main()
