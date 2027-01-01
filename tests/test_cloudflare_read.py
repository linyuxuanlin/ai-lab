"""Bounded retry and diagnostics; fake transport, no network or credentials."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import refresh_edge
import refresh_traffic
from cloudflare_read import AnalyticsReader, ReadFailure, diagnose, read_token

def response(data):
    return io.BytesIO(json.dumps(data).encode())

def http_error(code):
    return HTTPError('https://example.invalid/private-query',code,'SECRET_BODY',{},io.BytesIO(b'SECRET_BODY'))

class ReadTests(unittest.TestCase):
    def reader(self, *outcomes):
        reader=AnalyticsReader('RUM','test-only-token')
        reader.opener=Mock()
        reader.opener.open.side_effect=list(outcomes)
        return reader

    def test_single_transient_retry_in_whole_invocation(self):
        reader=self.reader(TimeoutError('SECRET_BODY'),response({'data':{}}),TimeoutError('SECRET_BODY'))
        log=io.StringIO()
        with redirect_stderr(log),patch('cloudflare_read.time.sleep') as sleep:
            self.assertEqual(reader.read('graphql'),{'data':{}})
            with self.assertRaises(ReadFailure) as failure:reader.read('graphql')
            diagnose('RUM',failure.exception)
        self.assertEqual(reader.opener.open.call_count,3)
        sleep.assert_called_once()
        self.assertNotIn('SECRET_BODY',log.getvalue())
        self.assertNotIn('test-only-token',log.getvalue())
        self.assertIn('timeout; retry 1/1',log.getvalue())

    def test_no_retry_on_auth_quota_or_provider_error(self):
        for code in [401,403,429,302]:
            with self.subTest(code=code):
                r=self.reader(http_error(code))
                with self.assertRaisesRegex(ReadFailure,f'HTTP {code}'):r.read('graphql')
                self.assertEqual(r.opener.open.call_count,1)
        r=self.reader(response({'errors':[{'message':'SECRET_BODY'}]}))
        with self.assertRaisesRegex(ReadFailure,'provider-error'):r.read('graphql')
        self.assertEqual(r.opener.open.call_count,1)

    def test_http_503_then_success_and_invalid_json(self):
        r=self.reader(http_error(503),response({'data':{}}))
        with redirect_stderr(io.StringIO()),patch('cloudflare_read.time.sleep'):
            self.assertEqual(r.read('graphql'),{'data':{}})
        self.assertEqual(r.opener.open.call_count,2)
        for raw in (b'not json', br'{"d\u0061ta":null,"data":{}}', b'{"data":{"count":1e999}}'):
            r=self.reader(io.BytesIO(raw))
            with self.assertRaisesRegex(ReadFailure,'invalid-data'):r.read('graphql')
            self.assertEqual(r.opener.open.call_count,1)


class TokenTests(unittest.TestCase):
    def test_newest_unexpired_local_oauth_and_explicit_priority(self):
        now = datetime(2026, 12, 31, 0, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            current = home / '.wrangler/config/default.toml'
            legacy = home / 'Library/Preferences/.wrangler/config/default.toml'
            for p in (current, legacy): p.parent.mkdir(parents=True)
            def write(p, token, expiry):
                p.write_text(f'oauth_token = "{token}"\nexpiration_time = "{expiry}"\n')
            write(legacy, 'old-synthetic', '2026-12-30T23:59:00Z')
            write(current, 'new-synthetic', '2026-12-31T01:00:00Z')
            kw = {'home': home, 'now': now, 'env': {}}
            self.assertEqual(read_token(True, **kw), 'new-synthetic')
            write(legacy, 'legacy-synthetic', '2026-12-31T02:00:00+00:00')
            self.assertEqual(read_token(True, **kw), 'legacy-synthetic')
            self.assertEqual(read_token(True, home=home, now=now,
                                        env={'CLOUDFLARE_API_TOKEN':'explicit-synthetic'}), 'explicit-synthetic')
            with self.assertRaisesRegex(ReadFailure, '^authentication-unavailable$'):
                read_token(False, **kw)

    def test_invalid_missing_expired_and_ambiguous_config(self):
        now = datetime(2026, 12, 31, 0, 0, tzinfo=timezone.utc)
        with tempfile.TemporaryDirectory() as d:
            home = Path(d); path = home / '.wrangler/config/default.toml'
            path.parent.mkdir(parents=True)
            cases = ('', 'oauth_token = "secret"\n',
                     'oauth_token = "secret"\nexpiration_time = "invalid"\n',
                     'oauth_token = "secret"\nexpiration_time = "2026-12-31T00:00:00Z"\n',
                     'oauth_token = "secret"\nexpiration_time = "2026-12-31T01:00:00"\n',
                     'oauth_token = "a"\noauth_token = "b"\nexpiration_time = "2026-12-31T01:00:00Z"\n',
                     'oauth_token = "a b"\nexpiration_time = "2026-12-31T01:00:00Z"\n')
            for case in cases:
                path.write_text(case)
                with self.assertRaisesRegex(ReadFailure, '^authentication-unavailable$'):
                    read_token(True, env={}, home=home, now=now)
            path.unlink()
            with self.assertRaisesRegex(ReadFailure, '^authentication-unavailable$'):
                read_token(True, env={}, home=home, now=now)


class CollectorTests(unittest.TestCase):
    """Run collectors on temporary synthetic files with the provider boundary replaced."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'data').mkdir()
        source = Path(__file__).resolve().parents[1] / 'data'
        for name in ('projects.json', 'legacy-projects.json'):
            (self.root / 'data' / name).write_bytes((source / name).read_bytes())

    def collect(self, module, at, responses):
        with ExitStack() as stack:
            stack.enter_context(patch.object(module, 'ROOT', self.root))
            stack.enter_context(patch.object(sys, 'argv', ['refresh', '--account-id', 'test']))
            stack.enter_context(patch.dict(module.os.environ, CLOUDFLARE_API_TOKEN='test'))
            stack.enter_context(patch.object(module, 'timestamp', return_value=at))
            clock = stack.enter_context(patch.object(module, 'datetime'))
            clock.now.return_value = datetime.fromisoformat(at[:-1]).replace(tzinfo=timezone.utc)
            read = stack.enter_context(patch.object(module, 'AnalyticsReader')).return_value.read
            read.side_effect = responses
            stack.enter_context(redirect_stdout(io.StringIO()))
            stack.enter_context(redirect_stderr(io.StringIO()))
            code = module.main()
            self.assertEqual(read.call_count, len(responses))
            return code

    def test_conflicting_completed_day_history_never_survives_recovery(self):
        host = 'ai-lab.wiki-power.com'
        day = '2026-12-28'
        row = {'count': 8, 'sum': {'visits': 3}, 'avg': {'sampleInterval': 1},
               'dimensions': {'date': day, 'requestHost': host, 'refererHost': ''}}
        def reply(rows):
            return {'data': {'viewer': {'accounts': [{'rumPageloadEventsAdaptiveGroups': rows}]}}}
        path = self.root / 'data/traffic.json'
        observed = '2026-12-30T01:00:01Z'
        self.assertEqual(self.collect(refresh_traffic, observed, [reply([row])]), 0)
        valid = json.loads(path.read_text())
        self.assertEqual(valid['hosts'][host]['history'], valid['hosts'][host]['daily'])
        for key, value in [('visits', 7), ('pageviews', 42), ('sampleIntervalMax', 3)]:
            with self.subTest(key=key):
                bad = json.loads(json.dumps(valid))
                bad['hosts'][host]['history'][0][key] = value
                path.write_text(json.dumps(bad))
                self.assertEqual(self.collect(refresh_traffic, '2026-12-30T01:00:02Z',
                                              [ReadFailure('timeout')]), 1)
                failed = json.loads(path.read_text())
                self.assertNotIn('lastSuccessfulObservation', failed)
                self.assertEqual(self.collect(refresh_traffic, '2026-12-30T01:00:03Z',
                                              [reply([])]), 0)
                recovered = json.loads(path.read_text())
                self.assertEqual(recovered['hosts'][host]['history'], [])

    def test_repeat_failures_only_retain_verified_earlier_success(self):
        host = 'ai-lab.wiki-power.com'
        zone = {'id': 'z', 'name': 'wiki-power.com', 'account': {'id': 'test'}}
        edge = {'count': 5, 'sum': {'visits': 2}, 'avg': {'sampleInterval': 1.1},
                'dimensions': {'clientRequestHTTPHost': host, 'edgeResponseContentTypeName': 'html'}}
        edge_reads = [{'success': True, 'result': [zone]},
                      {'data': {'viewer': {'zones': [{'httpRequestsAdaptiveGroups': [edge]}]}}}]

        def rum_read(day, sample):
            row = {'count': 3, 'sum': {'visits': 1}, 'avg': {'sampleInterval': sample},
                   'dimensions': {'date': day, 'requestHost': host, 'refererHost': ''}}
            return {'data': {'viewer': {'accounts': [{'rumPageloadEventsAdaptiveGroups': [row]}]}}}

        for module, filename, reads, failure in [
            (refresh_edge, 'edge-traffic', edge_reads, ReadFailure('timeout')),
            (refresh_traffic, 'traffic', [rum_read('2026-02-27', 1)], rum_read('2026-02-30', 10)),
        ]:
            with self.subTest(source=filename):
                path = self.root / f'data/{filename}.json'
                success_at = '2026-03-01T01:00:01Z'
                self.assertEqual(self.collect(module, success_at, reads), 0)
                success = json.loads(path.read_text())
                for at in ['2026-03-01T01:00:02Z', '2026-03-01T01:00:03Z']:
                    self.assertEqual(self.collect(module, at, [failure]), 1)
                    failed = json.loads(path.read_text())
                    self.assertEqual(failed['status'], 'unavailable')
                    self.assertEqual(failed['lastSuccessfulObservation'], success)
                    self.assertEqual(failed['observedAt'], at)
                    self.assertIsNone(failed['windowEnd'])
                failed['lastSuccessfulObservation']['scope'] = 'wrong scope'
                for invalid in [json.dumps(failed), json.dumps(dict(success, source='wrong source')),
                                json.dumps(dict(success, observedAt=at)), '[]', 'not json']:
                    path.write_text(invalid)
                    self.assertEqual(self.collect(module, at, [failure]), 1)
                    result = json.loads(path.read_text())
                    self.assertEqual(result['status'], 'unavailable')
                    self.assertNotIn('lastSuccessfulObservation', result)
                    self.assertEqual(result['hosts'][host]['status'], 'unavailable')

    def test_invalid_experiment_registry_preserves_full_snapshot_before_auth(self):
        from traffic_snapshot import collector_hosts, load_snapshot, unavailable
        registry = self.root / 'data/projects.json'
        projects = json.loads(registry.read_text())
        hosts = collector_hosts(self.root, False)
        expected = {urlsplit(p['site']).hostname for p in projects}
        self.assertEqual(set(hosts), expected | {'ai-lab.wiki-power.com', 'opportunity.wiki-power.com'})
        self.assertEqual(len(hosts), 11)
        self.assertIn('creator-brief.wiki-power.com', hosts)
        self.assertTrue(set(hosts).isdisjoint(collector_hosts(self.root, True)))
        unknown = dict(projects[-1], id='unknown')
        bad_lists = [[], projects[:-1], projects + [unknown], projects[:-1] + [unknown],
                     projects[:-1] + [projects[0]], projects[:-1] + [dict(projects[-1], site=projects[0]['site'])]]
        end = '2026-12-31T01:00:00Z'
        for kind, module, filename, start in [
            ('rum', refresh_traffic, 'traffic.json', '2026-12-24T00:00:00Z'),
            ('edge', refresh_edge, 'edge-traffic.json', '2026-12-30T01:00:00Z'),
        ]:
            path = self.root / 'data' / filename
            success = dict(module.normalize([], hosts, start, end, end), status='ok')
            failed = unavailable(kind, hosts, '2026-12-31T02:00:00Z')
            failed['lastSuccessfulObservation'] = success
            for prior in (success, failed):
                raw = (json.dumps(prior, indent=3) + '\n').encode()
                path.write_bytes(raw)
                self.assertEqual(load_snapshot(path, kind, hosts), prior)
                for items in bad_lists:
                    registry.write_text(json.dumps(items))
                    for args in ([], ['--account-id', 'test', '--wrangler-oauth']):
                        with self.subTest(kind=kind, size=len(items), args=args), ExitStack() as stack:
                            stack.enter_context(patch.object(module, 'ROOT', self.root))
                            stack.enter_context(patch.dict(module.os.environ, {}, clear=True))
                            stack.enter_context(patch.object(sys, 'argv', ['refresh', *args]))
                            token = stack.enter_context(patch.object(module, 'read_token'))
                            reader = stack.enter_context(patch.object(module, 'AnalyticsReader'))
                            with self.assertRaises(ValueError):
                                module.main()
                            token.assert_not_called()
                            reader.assert_not_called()
                            self.assertEqual(path.read_bytes(), raw)

    def test_no_account_records_failure_without_auth_or_network_in_both_scopes(self):
        from traffic_snapshot import unavailable
        from legacy_catalog import site_hosts
        at = '2027-01-01T01:00:00Z'
        end = '2026-12-31T01:00:00Z'
        for legacy in (False, True):
            prefix = 'legacy-' if legacy else ''
            host = 'trends.wiki-power.com' if legacy else 'inkbook.wiki-power.com'
            for kind, module, file in [('edge', refresh_edge, 'edge-traffic'), ('rum', refresh_traffic, 'traffic')]:
                path = self.root / f'data/{prefix}{file}.json'
                if kind == 'edge':
                    row = dict(count=7, sum=dict(visits=2), avg=dict(sampleInterval=1.25),
                               dimensions=dict(clientRequestHTTPHost=host, edgeResponseContentTypeName='html'))
                    success = module.normalize([row], [host], '2026-12-30T01:00:00Z', end, end)
                else:
                    row = dict(count=7, sum=dict(visits=2), avg=dict(sampleInterval=1.25),
                               dimensions=dict(date='2026-12-30', requestHost=host, refererHost=''))
                    success = module.normalize([row], [host], '2026-12-24T00:00:00Z', end, end)
                    success['status'] = 'ok'
                failed = unavailable(kind, [host], '2026-12-31T02:00:00Z')
                failed['lastSuccessfulObservation'] = success
                duplicate = json.dumps(failed).replace('"sampleIntervalMax": 1.25',
                                                      r'"sampleInterval\u004dax":0,"sampleIntervalMax":1.25', 1)
                self.assertNotEqual(duplicate, json.dumps(failed))
                for case, prior, retain in [
                    ('missing', None, False), ('first failure', json.dumps(success), True),
                    ('repeated', json.dumps(failed), True), ('duplicate', duplicate, False),
                    ('damaged', '{', False), ('invalid', json.dumps(dict(success, visitorId='private')), False)
                ]:
                    with self.subTest(kind=kind, legacy=legacy, case=case), ExitStack() as stack:
                        if prior is not None:
                            path.write_text(prior)
                        args = ['refresh', '--wrangler-oauth'] + (['--legacy'] if legacy else [])
                        if case == 'repeated':
                            args.extend(['--account-id', '   '])
                        stack.enter_context(patch.object(module, 'ROOT', self.root))
                        stack.enter_context(patch.dict(module.os.environ, {}, clear=True))
                        stack.enter_context(patch.object(sys, 'argv', args))
                        stack.enter_context(patch.object(module, 'timestamp', return_value=at))
                        token = stack.enter_context(patch.object(module, 'read_token'))
                        reader = stack.enter_context(patch.object(module, 'AnalyticsReader'))
                        stack.enter_context(redirect_stdout(io.StringIO()))
                        log = stack.enter_context(redirect_stderr(io.StringIO()))
                        self.assertEqual(module.main(), 1)
                        token.assert_not_called()
                        reader.assert_not_called()
                        self.assertIn('account-unavailable', log.getvalue())
                        result = json.loads(path.read_text())
                        hosts = set(result['hosts'])
                        self.assertIn(host, hosts)
                        self.assertEqual(len(hosts), 11)
                        if legacy:
                            self.assertEqual(hosts, site_hosts(self.root))
                        expected = unavailable(kind, hosts, at)
                        if retain:
                            expected['lastSuccessfulObservation'] = success
                        self.assertEqual(result, expected)
