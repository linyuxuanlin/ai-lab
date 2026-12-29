import copy,sys,unittest,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from refresh_directories import record_count,refresh,FILE
class DirectoryTests(unittest.TestCase):
    def setUp(self): self.data=json.loads(FILE.read_text())
    def test_record_count(self):
        self.assertEqual(record_count([{'id':'a'},{'id':'b'}]),2)
        self.assertEqual(record_count([]),0)
    def test_reject_bad_schema_and_duplicate(self):
        for bad in ({'records':[]},[{'id':'a'},{'id':'a'}],[{}]):
            with self.assertRaises(ValueError): record_count(bad)
    def test_refresh_aggregate_only(self):
        result=refresh(self.data,lambda url:[{'id':'a','extra':'DO NOT COPY'}],'2026-12-29T04:00:00Z')
        self.assertEqual(result[0]['coverage'],{'recordCount':1,'observedAt':'2026-12-29T04:00:00Z','status':'ok'})
        self.assertNotIn('DO NOT COPY',str(result))
        self.assertIsNone(result[0]['adoption']['revenue'])
    def test_fail_not_zero(self):
        count=self.data[0]['coverage']['recordCount']
        def fail(url): raise RuntimeError()
        result=refresh(self.data,fail,'2026-12-29T04:00:00Z')
        self.assertEqual(result[0]['coverage']['status'],'unavailable')
        self.assertEqual(result[0]['coverage']['recordCount'],count)
if __name__=='__main__': unittest.main()
