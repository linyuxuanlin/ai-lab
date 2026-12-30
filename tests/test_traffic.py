import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from refresh_traffic import normalize, bucket, fetch_with_precision

HOST = 'a.wiki-power.com'
START = '2024-02-28T00:00:00Z'
END = '2024-03-01T13:00:00Z'


def response(rows):
    account = {'rumPageloadEventsAdaptiveGroups': rows}
    return {'data': {'viewer': {'accounts': [account]}}}


class Traffic(unittest.TestCase):
    def row(self, ref='', host=HOST, count=2, visits=1, day='2024-02-29', sample=1):
        return {'count': count, 'sum': {'visits': visits}, 'avg': {'sampleInterval': sample},
                'dimensions': {'requestHost': host, 'refererHost': ref, 'date': day}}

    def test_classification(self):
        for ref, expected in [('gemini.google.com','ai'), ('www.google.co.uk','search'),
                              ('anything.wiki-power.com','internal'), ('notgoogle.com','other'),
                              ('reddit.com','social'), ('','direct')]:
            self.assertEqual(bucket(ref, HOST), expected)

    def test_aggregates_no_raw_referer_and_missing(self):
        d = normalize([self.row('sensitive-private-host.example'), self.row('chatgpt.com')],
                      [HOST, 'b.wiki-power.com'], START, END, END)
        a, b = d['hosts'][HOST], d['hosts']['b.wiki-power.com']
        self.assertEqual((a['pageviews'], a['visits'], a['referrals']['ai'], a['referrals']['other']), (4,2,1,1))
        self.assertNotIn('sensitive-private-host', str(d))
        self.assertIsNone(b['visits'])
        self.assertEqual(b['status'], 'no-observations')

    def test_reject_invalid_and_unexpected_hosts(self):
        for row in (self.row(host='bad.example'), self.row(count=1, visits=2), self.row(count=-1)):
            with self.assertRaises(ValueError):
                normalize([row], [HOST], START, END, END)

    def test_sampling_metadata(self):
        d = normalize([self.row(sample=10)], [HOST], START, END, END)
        self.assertEqual(d['hosts'][HOST]['sampleIntervalMax'], 10)
        self.assertEqual(d['hosts'][HOST]['daily'][0]['sampleIntervalMax'], 10)
        with self.assertRaises(ValueError):
            normalize([self.row(sample=0)], [HOST], START, END, END)

    def test_utc_day_intersection_and_group_identity(self):
        rows = [self.row(day='2024-02-28'), self.row('one.example'), self.row('two.example'),
                self.row(day='2024-03-01'), self.row(host='b.wiki-power.com')]
        data = normalize(rows, [HOST, 'b.wiki-power.com'], '2024-02-28T23:59:59Z', END, END)
        self.assertEqual([p['visits'] for p in data['hosts'][HOST]['daily']], [1, 2, 1])
        with self.assertRaises(ValueError):
            normalize([self.row(day='2024-03-01')], [HOST], START, '2024-03-01T00:00:00Z', END)

    def test_invalid_sampled_initial_group_stops_immediately(self):
        for bad in [self.row(day='2024-02-30'), self.row(day='2024-02-27'),
                    self.row(day='2024-03-02'), self.row(day='20240229'),
                    self.row(sample=10), self.row(count=7)]:
            with self.subTest(bad=bad), patch('refresh_traffic.AnalyticsReader') as reader:
                read = reader.return_value.read
                read.side_effect = [response([self.row(sample=10), bad]), response([])]
                with self.assertRaises(ValueError):
                    fetch_with_precision('a', 't', [HOST], START, END)
                self.assertEqual(read.call_count, 1)

    def test_invalid_daily_group_stops_before_next_read(self):
        first = self.row(day='2024-02-28')
        for bad in [[self.row()], [first, first], [self.row(day='2024-02-30')]]:
            with self.subTest(bad=bad), patch('refresh_traffic.AnalyticsReader') as reader:
                read = reader.return_value.read
                read.side_effect = [response([self.row(sample=10)]), response(bad), response([])]
                with self.assertRaises(ValueError):
                    fetch_with_precision('a', 't', [HOST], START, END)
                self.assertEqual(read.call_count, 2)

    def test_sampled_query_splits_without_overlap(self):
        with patch('refresh_traffic.AnalyticsReader') as reader:
            read = reader.return_value.read
            read.side_effect = [response([self.row(sample=10)]), response([]),
                                response([self.row()]), response([self.row(day='2024-03-01')])]
            rows = fetch_with_precision('a', 't', [HOST], START, END)
            self.assertEqual(rows, [self.row(), self.row(day='2024-03-01')])
            filters = [call.args[1]['variables']['filter'] for call in read.call_args_list]
            leap, march = '2024-02-29T00:00:00Z', '2024-03-01T00:00:00Z'
            self.assertEqual([(f['datetime_geq'], f['datetime_lt']) for f in filters],
                             [(START, END), (START, leap), (leap, march), (march, END)])
