import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from refresh_edge import normalize
class EdgeTest(unittest.TestCase):
 def test_scope_and_missing(self):
  h='job-radar.wiki-power.com'; other='inkbook.wiki-power.com';row={'count':4,'sum':{'visits':3},'avg':{'sampleInterval':1.2},'dimensions':{'clientRequestHTTPHost':h,'edgeResponseContentTypeName':'html'}}
  x=normalize([row],[h,other],'start','end','now');self.assertEqual(x['hosts'][h]['htmlResponses'],4);self.assertEqual(x['hosts'][h]['edgeVisits'],3);self.assertIsNone(x['hosts'][other]['htmlResponses']);self.assertEqual(x['hosts'][h]['sampleIntervalMax'],1.2)
  for bad in [[row,row],[{**row,'sum':{'visits':5}}],[{**row,'dimensions':{'clientRequestHTTPHost':'private.example.org','edgeResponseContentTypeName':'html'}}],[{**row,'avg':{'sampleInterval':0}}]]:
   with self.assertRaises(ValueError):normalize(bad,[h,other],'s','e','n')
