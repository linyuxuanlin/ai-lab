"""Bounded retry and diagnostics; fake transport, no network or credentials."""
import io
import json
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from cloudflare_read import AnalyticsReader, ReadFailure, diagnose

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
        r=self.reader(io.BytesIO(b'not json'))
        with self.assertRaisesRegex(ReadFailure,'invalid-data'):r.read('graphql')
        self.assertEqual(r.opener.open.call_count,1)
