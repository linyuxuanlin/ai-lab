"""Validate the reviewed editorial update without touching the real public snapshot."""
from pathlib import Path
import copy
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from editorial_catalog import METRICS, load_editorial, validate, current_report
from record_editorial import apply_update


class EditorialUpdateTests(unittest.TestCase):
    def setUp(self):
        self.data = {'schemaVersion':1,'projects':[{
            'id':'today-tinker','name':'今天折腾点啥','englishName':'Today Tinker','type':'editorial-experiment','status':'active',
            'addedDate':'2027-01-02','publication':{'latestEditionOrdinal':69,'asOfDate':'2027-01-02','source':'owner-confirmed'},
            'draftQueue':{'count':3,'asOfDate':'2027-01-02','source':'official-draft-list'},
            'audience':{'latestAttempt':{'status':'unavailable','asOfDate':'2027-01-02','reason':'official-analytics-permission-unavailable'},'observations':[]}
        }]}
        self.report = dict(startDate='2027-01-02', endDate='2027-01-02', observedDate='2027-01-03',
                           source='authorized-official-aggregate', scope='series-and-account-followers',
                           metrics=dict(zip(METRICS,[11,5,0,0,1,None,None])))

    def test_unknowns_remain_history_after_outage(self):
        p = apply_update(self.data,'2027-01-03',today='2027-01-04',publication_ordinal=70,draft_count=3,report=self.report)['projects'][0]
        self.assertEqual(p['publication']['latestEditionOrdinal'],70)
        self.assertEqual(p['audience']['latestAttempt']['status'],'reported')
        apply_update(self.data,'2027-01-03',today='2027-01-04',report=self.report)
        self.assertEqual(len(p['audience']['observations']),1)
        apply_update(self.data,'2027-01-04',today='2027-01-04',unavailable_reason='official-report-unavailable')
        self.assertEqual(p['audience']['latestAttempt']['status'],'unavailable')
        self.assertEqual(p['audience']['observations'],[self.report])
        self.assertEqual(p['publication']['asOfDate'],'2027-01-03')

    def test_reject_unreviewed_or_stale(self):
        for params in [dict(publication_ordinal=68), dict(draft_count=True), dict(unavailable_reason='invented'),
                       dict(report=dict(self.report,visitorIds=['private'])),
                       dict(report=self.report,unavailable_reason='official-report-unavailable')]:
            with self.subTest(params=params),self.assertRaises(ValueError):
                apply_update(copy.deepcopy(self.data),'2027-01-03',today='2027-01-04',**params)
        with self.assertRaises(ValueError):
            apply_update(copy.deepcopy(self.data),'2027-01-01',today='2027-01-04',draft_count=3)

    def test_current_report_and_validation(self):
        p = apply_update(self.data,'2027-01-03',today='2027-01-04',report=self.report)['projects'][0]
        historical = dict(self.report,startDate='2026-12-01',endDate='2026-12-01',metrics=dict(self.report['metrics'],reads=4,readers=3))
        apply_update(self.data,'2027-01-03',today='2027-01-04',report=historical)
        self.assertEqual(current_report(p),self.report)
        with self.assertRaises(ValueError):
            apply_update(copy.deepcopy(self.data),'2099-01-01',today='2027-01-04',draft_count=0)
        with self.assertRaises(ValueError):
            apply_update(copy.deepcopy(self.data),'2027-01-03',today='2027-01-04',report=dict(self.report,metrics=dict(self.report['metrics'],reads=0,readers=1)))
