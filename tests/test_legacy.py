import json, sys, tempfile, shutil, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from legacy_catalog import load_legacy, site_hosts, repo_projects

class LegacyCatalogTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        (self.root/'data').mkdir()
        self.rows=json.loads((ROOT/'data/legacy-projects.json').read_text())
        self.path=self.root/'data/legacy-projects.json'
    def save(self,rows):
        self.path.write_text(json.dumps(rows))
        return load_legacy(self.root)
    def test_stage_and_scope(self):
        rows=self.save(self.rows)
        flash=next(p for p in rows if p['id']=='flashapi')
        self.assertEqual(flash['status'],'early-access')
        self.assertIsNone(flash['repository'])
        self.assertIn('尚未', flash['limitations'])
        self.assertIn('flashapi.wiki-power.com',site_hosts(self.root))
        self.assertIn('eyewear-guide.wiki-power.com',site_hosts(self.root))
        self.assertNotIn('work.wiki-power.com',site_hosts(self.root))
        self.assertNotIn('api.flashapi.wiki-power.com',site_hosts(self.root))
        self.assertTrue(all(r['repository'].startswith('https://github.com/linyuxuanlin/') for r in repo_projects(self.root)))
    def test_bad_links_and_private_fields_rejected(self):
        for patch in ({'site':'https://other.example.org/'},{'site':'https://user:pass@wiki-power.com/'},{'site':'https://other.wiki-power.com/?secret=foo'},{'repository':'https://github.com/other/private'},{'privateSourcePath':'/Users/x'},{'status':'live'},{'links':[{'label':'bad','url':'javascript:evil'}]}):
            with self.subTest(patch=patch):
                with self.assertRaises(ValueError):self.save([dict(self.rows[0],**patch)])
    def test_duplicate_and_source_only(self):
        with self.assertRaises(ValueError):self.save([self.rows[0],self.rows[0]])
        with self.assertRaises(ValueError):self.save([dict(self.rows[0],status='source-only')])
        with self.assertRaises(ValueError):self.save([dict(self.rows[0],id='other',site=self.rows[0]['site']),self.rows[0]])
