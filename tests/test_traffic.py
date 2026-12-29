import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from refresh_traffic import normalize,bucket,fetch_with_precision
from unittest.mock import patch
class Traffic(unittest.TestCase):
 def row(self,ref='',host='a.wiki-power.com',count=2,visits=1):
  return {'count':count,'sum':{'visits':visits},'dimensions':{'requestHost':host,'refererHost':ref,'date':'2026-12-29'}}
 def test_classification(self):
  for ref,expected in [('gemini.google.com','ai'),('www.google.co.uk','search'),('anything.wiki-power.com','internal'),('notgoogle.com','other'),('reddit.com','social'),('','direct')]:self.assertEqual(bucket(ref,'a.wiki-power.com'),expected)
 def test_aggregates_no_raw_referer_and_missing(self):
  d=normalize([self.row('sensitive-private-host.example'),self.row('chatgpt.com')],['a.wiki-power.com','b.wiki-power.com'],'start','end','now')
  a=d['hosts']['a.wiki-power.com'];b=d['hosts']['b.wiki-power.com']
  self.assertEqual((a['pageviews'],a['visits'],a['referrals']['ai'],a['referrals']['other']),(4,2,1,1))
  self.assertNotIn('sensitive-private-host',str(d));self.assertIsNone(b['visits']);self.assertEqual(b['status'],'no-observations')
 def test_reject_invalid_and_unexpected_hosts(self):
  for row in (self.row(host='bad.example'),self.row(count=1,visits=2),self.row(count=-1)):
   with self.assertRaises(ValueError):normalize([row],['a.wiki-power.com'],'start','end','now')

 def test_sampling_metadata(self):
  row=self.row();row["avg"]={"sampleInterval":10}
  d=normalize([row],["a.wiki-power.com"],"start","end","now")
  self.assertEqual(d["hosts"]["a.wiki-power.com"]["sampleIntervalMax"],10)
  self.assertEqual(d["hosts"]["a.wiki-power.com"]["daily"][0]["sampleIntervalMax"],10)
  row["avg"]={"sampleInterval":0}
  with self.assertRaises(ValueError):normalize([row],["a.wiki-power.com"],"start","end","now")
 def test_sampled_query_splits_without_overlap(self):
  row=self.row();row["avg"]={"sampleInterval":10}
  with patch("refresh_traffic.fetch",side_effect=lambda a,t,h,s,e:[row] if s=="2026-12-28T00:00:00Z" and e=="2026-12-29T13:00:00Z" else []) as fetch:
   self.assertEqual(fetch_with_precision("a","t",["a.wiki-power.com"],"2026-12-28T00:00:00Z","2026-12-29T13:00:00Z"),[])
   self.assertEqual(set(x.args[-2:] for x in fetch.call_args_list),{("2026-12-28T00:00:00Z","2026-12-29T13:00:00Z"),("2026-12-28T00:00:00Z","2026-12-29T00:00:00Z"),("2026-12-29T00:00:00Z","2026-12-29T13:00:00Z")})
