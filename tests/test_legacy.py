import json, sys, tempfile, unittest
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import refresh
from legacy_catalog import load_legacy, site_hosts, repo_projects

class LegacyCatalogTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory(dir=ROOT)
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
                with self.assertRaises(ValueError):self.save([dict(self.rows[0],**patch), *self.rows[1:]])

    def test_exact_identity_for_each_row_and_collector_scope(self):
        self.save(self.rows)
        self.assertEqual(len(self.rows), 15)
        self.assertEqual(len(site_hosts(self.root)), 11)
        self.assertNotIn('radar.wiki-power.com', site_hosts(self.root))
        self.assertEqual(len({p['repo'].lower() for p in repo_projects(self.root)}), 11)
        first = self.rows[0]
        for bad in (self.rows[1:], self.rows + [first], [first, first, *self.rows[2:]]):
            with self.assertRaises(ValueError):
                self.save(bad)
        for row in self.rows:
            changes = [
                dict(id='unapproved'), dict(name='another name'),
                dict(status='early-access' if row['id'] != 'flashapi' else 'public-entry'),
                dict(repository='https://github.com/linyuxuanlin/unapproved'),
                dict(site='https://other.wiki-power.com/'),
                dict(site=first['site'] + 'another/'),
                dict(links=row['links'] + [dict(label='extra', url=first['site'])]),
            ]
            if row != first:
                changes += [dict(site=first['site']), dict(repository=first['repository'])]
            if row['site']:
                changes.extend(dict(site=row['site'] + suffix)
                               for suffix in ('?', '#', 'a/../', '%2e%2e/', '%2f', '\t'))
            if row['links']:
                link, *rest = row['links']
                changes.extend(dict(links=[dict(link, **delta), *rest]) for delta in (
                    dict(url=link['url'] + '?q=x'), dict(url=first['site']),
                    dict(label='changed'), dict(visitorId='injected')))
            for change in changes:
                with self.subTest(key=row['id'], change=change), self.assertRaises(ValueError):
                    self.save([dict(r, **change) if r is row else r for r in self.rows])

    def test_escaped_key_in_registry_or_supplement(self):
        for name, escaped in [('site', r's\u0069te'), ('url', r'\u0075rl')]:
            raw = json.dumps(self.rows)
            self.path.write_text(raw.replace(f'"{name}":', f'"{escaped}":null,"{name}":', 1))
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                site_hosts(self.root)
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                repo_projects(self.root)


class LegacyMetricsTests(unittest.TestCase):
    def setUp(self):
        self.projects = repo_projects()
        self.key = self.projects[0]['id']
        # One synthetic Shanghai day, independent of future successful refreshes.
        at = '2026-12-30T16:00:00Z'
        self.raw = json.dumps(dict(schemaVersion=1, lastAttemptAt=at, timeZone='Asia/Shanghai',
            projects={p['id']: dict(
                source='https://api.github.com/repos/' + p['repo'],
                latestAttempt=dict(status='ok', observedAt=at),
                observations=[dict(date='2026-12-31', observedAt=at, stars=2, forks=0,
                                   openIssuesAndPullRequests=0, watchers=1, releases=0,
                                   repoCreatedAt='2026-10-01T12:00:00Z', pushedAt='2026-12-29T00:00:00Z')],
                adoption=dict(status='not-collected', users=None, revenue=None, visits=None))
                for p in self.projects}))

    def test_nested_schema_and_calendar(self):
        for target, changes in {
            'root': [dict(schemaVersion=True), dict(schemaVersion=1.0), dict(timeZone='UTC'),
                     dict(lastAttemptAt='2026-02-30T00:00:00Z'), dict(extra=True)],
            'project': [dict(source='https://api.github.com/repos/' + self.projects[1]['repo']),
                        dict(observations=[]), dict(observations={}), dict(private=True)],
            'attempt': [dict(status='unknown'), dict(observedAt='2026-12-30T00:00:00Z'),
                        dict(reason='private'), dict(visitorId='injected')],
            'point': [dict(visitorId='injected'), dict(stars=True), dict(forks=-1),
                      dict(watchers=0.0), dict(releases='0'), dict(openIssuesAndPullRequests=None),
                      dict(date='2026-12-30'), dict(date='2026-02-30'), dict(observedAt='invalid'),
                      dict(repoCreatedAt='2026-13-01T00:00:00Z'), dict(pushedAt='2026-02-30T12:00:00Z'),
                      dict(pushedAt='2026-12-30T12:00:00+00:00'), dict(pushedAt='2026-12-30T12:00:00.0Z'),
                      dict(pushedAt='2027-01-01T00:00:00Z'), dict(pushedAt='2000-01-01T00:00:00Z')],
            'adoption': [dict(users=0), dict(status='collected'), dict(visitorId='injected')],
        }.items():
            for change in changes:
                data = json.loads(self.raw)
                row = data['projects'][self.key]
                item = dict(root=data, project=row, attempt=row['latestAttempt'],
                            point=row['observations'][0], adoption=row['adoption'])[target]
                item.update(change)
                with self.subTest(target=target, change=change), self.assertRaises(ValueError):
                    refresh.public_metrics(data, self.projects)

    def test_collector_failure_round_trip_and_unsafe_reason(self):
        old = json.loads(self.raw)
        self.assertEqual(refresh.public_metrics(old, self.projects), old)
        def fail(path):
            raise refresh.Unavailable('GitHub API HTTP 403')
        failed, errors = refresh.update(self.projects, old, fail, '2027-01-01T00:00:00Z')
        self.assertEqual(len(errors), 11)
        public = refresh.public_metrics(failed, self.projects)
        row = failed['projects'][self.key]
        self.assertEqual(public['projects'][self.key]['observations'], old['projects'][self.key]['observations'])
        row['latestAttempt']['reason'] = 'GitHub API HTTP 403 private detail'
        with self.assertRaises(ValueError):
            refresh.public_metrics(failed, self.projects)
        row['latestAttempt']['reason'] = 'GitHub API unavailable'
        row['observations'] *= 2
        with self.assertRaises(ValueError):
            refresh.public_metrics(failed, self.projects)

    def test_ambiguous_prior_blocks_refresh_before_collection(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            (root / 'data').mkdir()
            (root / 'data/legacy-projects.json').write_bytes((ROOT / 'data/legacy-projects.json').read_bytes())
            path = root / 'data/legacy-metrics.json'
            raw = self.raw.replace('"stars":', r'"st\u0061rs":-1,"stars":', 1)
            path.write_text(raw)
            with (patch.object(refresh, 'ROOT', root), patch.object(refresh, 'METRICS', root / 'data/metrics.json'),
                  patch.object(sys, 'argv', ['refresh']), patch.object(refresh, 'request') as request,
                  patch.object(refresh, 'atomic_write') as write):
                with self.assertRaisesRegex(ValueError, 'Duplicate'):
                    refresh.main()
                request.assert_not_called()
                write.assert_not_called()
                self.assertEqual(path.read_text(), raw)
