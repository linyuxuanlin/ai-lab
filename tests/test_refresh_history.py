"""Offline GitHub collector replays. Only temporary copies are writable."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import refresh


def committed(rev, name='metrics'):
    if not shutil.which('git'):
        raise unittest.SkipTest('Requires local Git history')
    result = subprocess.run(['git', 'show', f'{rev}:data/{name}.json'], cwd=ROOT,
                            env=dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL=''),
                            capture_output=True)
    if result.returncode:
        raise unittest.SkipTest(f'{rev} unavailable in local history')
    return result.stdout


def info(slug, pushed='2026-12-29T12:00:00Z'):
    return dict(private=False, full_name=slug, html_url='https://github.com/' + slug,
                created_at='2026-12-01T00:00:00Z', pushed_at=pushed,
                stargazers_count=4, forks_count=1, open_issues_count=0, subscribers_count=2)


class CollectorHistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        data = self.root / 'data'
        data.mkdir()
        for name in ('projects.json', 'legacy-projects.json'):
            shutil.copyfile(ROOT / 'data' / name, data / name)
        self.projects = refresh.validate_projects(json.loads((data / 'projects.json').read_text()))
        self.legacy = refresh.repo_projects(self.root)
        self.path = data / 'metrics.json'
        self.legacy_path = data / 'legacy-metrics.json'
        for key, value in [('ROOT', self.root), ('PROJECTS', data / 'projects.json'), ('METRICS', self.path)]:
            self.enter_patch(patch.object(refresh, key, value))
        self.enter_patch(patch.object(sys, 'argv', ['refresh']))
        self.request = self.enter_patch(patch.object(refresh, 'request'))
        self.clock = self.enter_patch(patch.object(refresh, 'timestamp', return_value='2027-01-01T01:00:00Z'))

    def enter_patch(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()

    def test_completed_reads_span_shanghai_midnight(self):
        first, second, third = self.projects[:3]
        start = '2026-12-31T15:59:50Z'
        pushed = '2026-12-31T16:00:01Z'
        self.clock.return_value = start

        def fetch(path):
            if path == 'repos/' + third['repo']:
                self.clock.return_value = '2026-12-31T16:00:04Z'
                raise refresh.Unavailable('GitHub API HTTP 403')
            if '/releases?' in path:
                if path.startswith('repos/' + first['repo'] + '/'):
                    self.clock.return_value = '2026-12-31T15:59:59Z'
                elif path.endswith('page=1'):
                    return [dict(draft=False)] * 100
                else:
                    self.clock.return_value = '2026-12-31T16:00:03Z'
                return []
            if path == 'repos/' + second['repo']:
                self.clock.return_value = pushed
                return info(second['repo'], pushed)
            return info(first['repo'])

        projects = [first, second, third]
        result, failures = refresh.update(projects, {}, fetch)
        self.assertEqual(failures, [third['id']])
        self.assertEqual(refresh.public_metrics(result, projects), result)
        rows = result['projects']
        self.assertEqual(result['lastAttemptAt'], '2026-12-31T16:00:04Z')
        for p, day, at in [(first, '2026-12-31', '2026-12-31T15:59:59Z'),
                           (second, '2027-01-01', '2026-12-31T16:00:03Z')]:
            point, = rows[p['id']]['observations']
            self.assertEqual((point['date'], point['observedAt']), (day, at))
            self.assertEqual(rows[p['id']]['latestAttempt']['observedAt'], at)
        self.assertEqual(rows[second['id']]['observations'][0]['releases'], 100)
        self.assertEqual(rows[third['id']]['observations'], [])
        result['lastAttemptAt'] = '2026-12-31T16:00:03Z'
        with self.assertRaises(ValueError):
            refresh.public_metrics(result, projects)

    def test_live_temporal_validation_has_no_grace_period(self):
        p = self.projects[0]
        for pushed in ('2027-01-01T01:00:01Z', '2026-11-30T23:59:59Z',
                       '2026-12-32T00:00:00Z', '2026-12-30T00:00:00+00:00'):
            with self.subTest(pushed=pushed):
                result, errors = refresh.update([p], {}, lambda path: [] if '/releases?' in path
                                                else info(p['repo'], pushed))
                self.assertEqual(errors, [p['id']])
                row = result['projects'][p['id']]
                self.assertEqual(row['latestAttempt']['reason'], 'Invalid GitHub date')
                self.assertEqual(row['observations'], [])

    def test_approved_expansion_and_bad_prior_files(self):
        subset = self.projects[:-1]
        old, _ = refresh.update(subset, {}, lambda path: [] if '/releases?' in path else info(path[6:]),
                                '2026-12-31T01:00:00Z')
        raw = json.dumps(old)
        self.path.write_text(raw)
        self.assertEqual(refresh.load_prior_metrics(self.path, self.projects), old)
        with self.assertRaises(ValueError):
            refresh.load_metrics(self.path, self.projects)
        with self.assertRaises(ValueError):
            refresh.load_prior_metrics(self.path, subset[:-1])
        cases = ['{', 'null', '{}', json.dumps(dict(old, projects=None)),
                 raw.replace('"stars":', r'"st\u0061rs":-1,"stars":', 1)]
        for change in ('unknown', 'source', 'nested', 'attempt', 'null'):
            bad = json.loads(raw)
            rows = bad['projects']
            key = subset[0]['id']
            if change == 'unknown':
                rows['removed'] = rows.pop(key)
            elif change == 'source':
                rows[key]['source'] = 'https://api.github.com/repos/other/private'
            elif change == 'nested':
                rows[key]['observations'][0]['visitorId'] = 'private'
            elif change == 'attempt':
                rows[key]['latestAttempt']['observedAt'] = '2026-12-30T01:00:00Z'
            else:
                rows[key] = None
            cases.append(json.dumps(bad))
        for i, case in enumerate(cases):
            with self.subTest(case=i):
                original = (case + '\n').encode()
                self.path.write_bytes(original)
                with self.assertRaises(ValueError):
                    refresh.main()
                self.request.assert_not_called()
                self.assertEqual(self.path.read_bytes(), original)
                self.assertFalse(self.legacy_path.exists())

    def test_committed_seven_to_nine_with_independent_legacy_times(self):
        seven = committed('ebca682^')
        legacy = committed('b265a6f', 'legacy-metrics')
        before = json.loads(seven)['projects']
        self.assertEqual(set(before), refresh.SOURCES.keys() - {'job-radar', 'creator-brief'})
        times = {row['latestAttempt']['observedAt'] for row in json.loads(legacy)['projects'].values()}
        self.assertGreater(len(times), 1)
        for failure in (True, False):
            self.path.write_bytes(seven)
            self.legacy_path.write_bytes(legacy)
            self.request.reset_mock()

            def request(path, transport):
                if failure:
                    raise refresh.Unavailable('GitHub API HTTP 403')
                return [] if '/releases?' in path else info(path[6:])

            self.request.side_effect = request
            with redirect_stdout(io.StringIO()):
                self.assertEqual(refresh.main(), int(failure))
            live = len(self.projects) + len(self.legacy)
            self.assertEqual(self.request.call_count, live if failure else live * 2)
            for path, projects, prior in [(self.path, self.projects, seven),
                                          (self.legacy_path, self.legacy, legacy)]:
                result = refresh.load_metrics(path, projects)
                self.assertEqual(set(result['projects']), {p['id'] for p in projects})
                for key, row in result['projects'].items():
                    points = json.loads(prior)['projects'].get(key, {}).get('observations', [])
                    self.assertEqual(row['observations'][:len(points)], points)
                    self.assertEqual(len(row['observations']), len(points) + int(not failure))
                    self.assertEqual(row['latestAttempt']['status'], 'unavailable' if failure else 'ok')

    def test_committed_batch_start_preserved_and_live_replay(self):
        raw = committed('21a6fe9')
        self.path.write_bytes(raw)
        old = refresh.load_prior_metrics(self.path, self.projects)
        original = [p for p in self.projects if p['id'] in old['projects']]
        self.assertEqual(len(original), 8)
        self.assertEqual(refresh.load_metrics(self.path, original), json.loads(raw))
        job = next(p for p in self.projects if p['id'] == 'job-radar')
        point = old['projects']['job-radar']['observations'][-1]
        self.assertEqual(point['observedAt'], '2026-12-30T00:54:50Z')
        self.assertEqual(point['pushedAt'], '2026-12-30T00:55:01Z')
        self.clock.return_value = point['observedAt']

        def fetch(path, transport):
            if '/releases?' in path:
                if path.startswith('repos/' + job['repo'] + '/'):
                    self.clock.return_value = '2026-12-30T00:55:02Z'
                return []
            if path == 'repos/' + job['repo']:
                return dict(info(job['repo'], point['pushedAt']), created_at=point['repoCreatedAt'])
            return info(path[6:])

        self.request.side_effect = fetch
        with redirect_stdout(io.StringIO()):
            self.assertEqual(refresh.main(), 0)
        result = refresh.load_metrics(self.path, self.projects)
        new = result['projects']['job-radar']['observations'][-1]
        self.assertEqual(new['observedAt'], '2026-12-30T00:55:02Z')
        self.assertEqual(new['pushedAt'], point['pushedAt'])
        self.assertEqual(result['lastAttemptAt'], new['observedAt'])
        # Replaying a failure from the original bytes must retain the old batch start.
        self.path.write_bytes(raw)
        self.request.side_effect = refresh.Unavailable('GitHub API HTTP 403')
        self.clock.return_value = '2026-12-31T00:00:00Z'
        with redirect_stdout(io.StringIO()):
            self.assertEqual(refresh.main(), 1)
        retained = refresh.load_metrics(self.path, self.projects)['projects']['job-radar']
        self.assertEqual(retained['observations'], old['projects']['job-radar']['observations'])
        point['pushedAt'] = '2026-12-30T00:55:02Z'
        with self.assertRaises(ValueError):
            refresh.public_metrics(old, original)

    def test_first_refresh_replaces_unmeasured_placeholder(self):
        p = next(p for p in self.projects if p['id'] == 'creator-brief')
        old = dict(schemaVersion=1, timeZone='Asia/Shanghai', lastAttemptAt='2026-12-31T12:00:00Z',
                   projects={p['id']: dict(source='https://api.github.com/repos/' + p['repo'],
                             latestAttempt=refresh.AWAITING_REFRESH.copy(), observations=[],
                             adoption=refresh.ADOPTION.copy())})
        self.assertEqual(refresh.public_metrics(old, [p]), old)
        self.request.side_effect = refresh.Unavailable('GitHub API unavailable')
        failed, errors = refresh.update([p], old, self.request)
        self.request.assert_called_once_with('repos/' + p['repo'])
        self.assertEqual(errors, [p['id']])
        row = refresh.public_metrics(failed, [p])['projects'][p['id']]
        self.assertEqual(row['observations'], [])
        self.assertEqual(row['latestAttempt']['observedAt'], self.clock.return_value)
        self.assertEqual(row['latestAttempt']['reason'], 'GitHub API unavailable')
        result, errors = refresh.update([p], old, lambda path: [] if '/releases?' in path else info(p['repo']))
        self.assertFalse(errors)
        new = refresh.public_metrics(result, [p])['projects'][p['id']]
        self.assertEqual(new['latestAttempt']['status'], 'ok')
        self.assertEqual(len(new['observations']), 1)
        row = old['projects'][p['id']]
        for change in (dict(observations=new['observations']),
                       dict(latestAttempt=dict(refresh.AWAITING_REFRESH, observedAt=self.clock.return_value)),
                       dict(latestAttempt=dict(refresh.AWAITING_REFRESH, reason='GitHub API unavailable'))):
            with self.assertRaises(ValueError):
                refresh.public_metrics(dict(old, projects={p['id']: dict(row, **change)}), [p])
