import json, sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import refresh
P={"id":"test","repo":"owner/repo","repository":"https://github.com/owner/repo","site":"https://test.example/","status":"live"}
def fixture(stars=0,private=False):
 return {"private":private,"full_name":"owner/repo","html_url":P["repository"],"created_at":"2026-12-28T00:00:00Z","pushed_at":"2026-12-28T00:00:00Z","stargazers_count":stars,"forks_count":0,"open_issues_count":0,"subscribers_count":0}
def fetch(f):
 return lambda path: f if "releases?" not in path else [{"draft":False},{"draft":True}]
class RefreshTests(unittest.TestCase):
 def test_real_zero_distinguishable_from_missing(self):
  data,errors=refresh.update([P],{},fetch(fixture()),"2026-12-29T02:00:00Z")
  m=data["projects"]["test"];self.assertFalse(errors);self.assertEqual(m["observations"][0]["stars"],0);self.assertEqual(m["observations"][0]["releases"],1)
  self.assertIsNone(m["adoption"]["users"])
 def test_private_and_wrong_identity_are_unavailable_not_zero(self):
  for f in [fixture(private=True),{**fixture(),"full_name":"elsewhere/repo"}]:
   d,e=refresh.update([P],{},fetch(f),"2026-12-29T02:00:00Z")
   self.assertEqual(e,["test"]);self.assertEqual(d["projects"]["test"]["observations"],[])
 def test_failure_retains_last_good_and_does_not_create_history_point(self):
  d,_=refresh.update([P],{},fetch(fixture(3)),"2026-12-29T02:00:00Z")
  def fail(path):raise refresh.Unavailable("GitHub API HTTP 503")
  u,e=refresh.update([P],d,fail,"2026-12-30T00:00:00Z")
  m=u["projects"]["test"];self.assertEqual(e,["test"]);self.assertEqual(len(m["observations"]),1);self.assertEqual(m["observations"][0]["stars"],3);self.assertEqual(m["latestAttempt"]["status"],"unavailable")
 def test_shanghai_day_and_upsert(self):
  d,_=refresh.update([P],{},fetch(fixture(3)),"2026-12-29T15:59:00Z")
  d,_=refresh.update([P],d,fetch(fixture(5)),"2026-12-29T15:59:30Z")
  d,_=refresh.update([P],d,fetch(fixture(6)),"2026-12-29T16:00:00Z")
  self.assertEqual([(o["date"],o["stars"]) for o in d["projects"]["test"]["observations"]],[("2026-12-29",5),("2026-12-30",6)])
 def test_negative_invalid_counter(self):
  for n in [-1,None,True,"0"]:
   with self.assertRaises(refresh.Unavailable):refresh.collect(P,"2026-12-29T02:00:00Z",fetch(fixture(n)))
 def test_release_pagination(self):
  def f(path):
   if "releases?" not in path:return fixture()
   return [{"draft":False}]*100 if path.endswith("page=1") else [{"draft":False},{"draft":True}]
  self.assertEqual(refresh.collect(P,"2026-12-29T02:00:00Z",f)["releases"],101)
 def test_removed_project_not_published(self):
  d,_=refresh.update([P],{},fetch(fixture(3)),"2026-12-29T02:00:00Z")
  d,_=refresh.update([],d,fetch(fixture()),"2026-12-30T02:00:00Z")
  self.assertEqual(d["projects"],{})
if __name__=="__main__":unittest.main()
