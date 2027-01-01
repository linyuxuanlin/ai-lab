"""Independent expectations for the six public asset checks. No network or downloads."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from release_catalog import build_release_catalog, load_release_evidence

# Literal tag routes and file names, including the two different checksum conventions.
EXPECTED = {
    'inkbook': (
        'https://github.com/linyuxuanlin/inkbook/releases/tag/v0.2.1',
        'inkbook-reflow-0.2.1.tgz', 'SHA256SUMS', 19358, '2026-12-30',
        '9f69eb2c195f9f8e6d1c69e5f5256a9ca419fed3f3f8d2105f4ae1b3595e9548'),
    'pcbart-reference': (
        'https://github.com/linyuxuanlin/pcbart-reference/releases/tag/v0.1.1',
        'pcbart-reference-0.1.1.tgz', 'pcbart-reference-0.1.1.tgz.sha256', 76885, '2026-12-31',
        '8efd9b56c5164d8dc6f67be619c49982fa3287d5ecfdfe5c5afe3bd4b30a7923'),
    'cyberegg': (
        'https://github.com/linyuxuanlin/cyberegg-directory/releases/tag/v0.2.1',
        'cyberegg-directory-0.2.1.tgz', 'cyberegg-directory-0.2.1.tgz.sha256', 22255, '2026-12-31',
        '0df10987a2056cc85357f18dd8fc504055f7a89672aa2c03d339766abad82a45'),
    'geo-inspector': (
        'https://github.com/linyuxuanlin/geo-inspector/releases/tag/v0.1.1',
        'geo-inspector-0.1.1.tgz', 'geo-inspector-0.1.1.tgz.sha256', 750227, '2026-12-31',
        '0e00ddff51cbe0cc636ebed0ab9ac55cf7f5f64c5936173b61f0f41b20843236'),
    'testtrace': (
        'https://github.com/linyuxuanlin/testtrace/releases/tag/v0.2.0',
        'testtrace-0.2.0.tgz', 'testtrace-0.2.0.tgz.sha256', 28090, '2026-12-31',
        '91f76c323069c875a670fa20108fd1dcf9832cb03b28007ec4b3e4b41848b6ca'),
    'job-radar': (
        'https://github.com/linyuxuanlin/job-radar/releases/tag/v1.0.1',
        'job-radar-public-1.0.1.tgz', 'job-radar-public-1.0.1.tgz.sha256', 50543, '2026-12-31',
        'fcb6eeef7a43840e5d532903e2008c40bd2fe83759bc2b0028b0e65930b2785c'),
}


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.projects = json.loads((ROOT / 'data/projects.json').read_text())
        self.records = load_release_evidence((ROOT / 'data/release-evidence.json').read_text())

    def test_exact_assets_and_unverified_projects(self):
        result = build_release_catalog(self.projects, self.records)
        self.assertEqual(set(result), {'schemaVersion', 'purpose', 'toolCatalog', 'automaticInstallation',
                                       'automaticExecution', 'automaticDispatch', 'guidance', 'tools'})
        self.assertEqual(result['schemaVersion'], 1)
        self.assertEqual(result['purpose'], 'discovery-only')
        self.assertEqual(result['toolCatalog'], 'https://ai-lab.wiki-power.com/tool-catalog.json')
        for flag in ('automaticInstallation', 'automaticExecution', 'automaticDispatch'):
            self.assertIs(result[flag], False)
        for phrase in ('live site', 'integrity', 'cannot authenticate', 'permissions', 'manually'):
            self.assertIn(phrase, result['guidance'])
        tools = {tool['id']: tool for tool in result['tools']}
        missing = {'photo-workbench', 'resale-kit', 'creator-brief'}
        self.assertEqual(tools.keys(), missing | EXPECTED.keys())
        for key, tool in tools.items():
            self.assertEqual(set(tool), {'id', 'name', 'projectPage', 'status', 'artifact'})
            self.assertEqual(tool['projectPage'], f'https://ai-lab.wiki-power.com/projects/{key}/')
            if key in missing:
                self.assertIsNone(tool['artifact'])
                self.assertEqual(tool['status'], 'no-verified-artifact')
                continue
            self.assertEqual(tool['status'], 'verified')
            url, archive, checksum, size, date, digest = EXPECTED[key]
            repository, tag = url.split('/releases/tag/')
            base = url.replace('/tag/', '/download/') + '/'
            asset = tool['artifact'].copy()
            if key == 'cyberegg':
                self.assertEqual(asset.pop('snapshotDate'), '2026-12-30')
                self.assertEqual(asset.pop('snapshotRecords'), 23)
                limits = asset.pop('limitations')
                for phrase in ('Fixed', 'read-only', 'No live', 'eligibility', 'previous snapshot'):
                    self.assertIn(phrase, limits)
            elif key == 'job-radar':
                self.assertEqual(tool['name'], 'Job Radar')
                self.assertEqual(asset.pop('snapshotDate'), '2026-12-30')
                self.assertEqual(asset.pop('snapshotRecords'), 736)
                self.assertEqual(asset.pop('snapshotBoards'), 8)
                self.assertEqual(asset.pop('snapshotSha256'),
                                 'e201e0021fb9de4da9457c24ff10675814a4725c51e5df4db5945b0498326ad8')
                limits = asset.pop('limitations')
                for phrase in ('Fixed job snapshot (UTC)', 'stale', 'Verify openings with employers',
                               'No automatic network access or applications',
                               'Explicit CLI refresh writes to the private installation',
                               'MCP refresh updates memory only'):
                    self.assertIn(phrase, limits)
                self.assertNotRegex(limits, r'read-only|eligibility|inventory|redemption|previous snapshot')
            self.assertEqual(asset, dict(repository=repository, tag=tag, version=tag[1:], releaseUrl=url,
                                         archive=archive, archiveUrl=base + archive,
                                         checksum=checksum, checksumUrl=base + checksum,
                                         bytes=size, verifiedDate=date, sha256=digest))
        self.assertNotRegex(json.dumps(result).lower(),
                            r'(/users/|/home/|file:|localhost|@|mcpservers|npm |npx |node |command|token|'
                            r'credentials|stars|visits|revenue|traffic|metrics|ai-tool\.json)')
        for project in self.projects:
            project.update(command='example', contact='private@example.invalid', metrics={'releases': 12})
        self.assertEqual(build_release_catalog(self.projects, self.records[::-1]), result)

    def test_reject_incomplete_or_unreviewed_evidence(self):
        records = self.records
        for bad in (None, {}, records[:-1], records + [records[0]], records + [None]):
            with self.assertRaises(ValueError):
                build_release_catalog(self.projects, bad)
        ink = next(r for r in records if r['id'] == 'inkbook')
        others = [r for r in records if r != ink]
        for change in [
            dict(id='other'), dict(id='job-radar'), dict(repo='testtrace'),
            dict(repo='github.com@evil.invalid'), dict(version='0.2.2'), dict(version='0.2.1#x'),
            dict(archive='inkbook-0.2.1.tgz'), dict(archive='../inkbook-reflow-0.2.1.tgz'),
            dict(checksum='inkbook-reflow-0.2.1.tgz.sha256'), dict(checksum='%2e%2e/SHA256SUMS'),
            dict(archiveUrl='https://evil.invalid/x'), dict(checksum='SHA256SUMS?x'),
            dict(verifiedDate='2026-02-30'), dict(verifiedDate='2026-12-31'), dict(snapshotRecords=23),
            dict(command='private'), dict(sha256='g'*64), dict(sha256='a'*63), dict(sha256='a'*64),
            dict(sha256=None), dict(bytes=-1), dict(bytes=0), dict(bytes=True), dict(bytes=19358.0),
            dict(bytes='19358'), dict(bytes=19359), dict(bytes=2**64),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                build_release_catalog(self.projects, [dict(ink, **change), *others])
        for change in [dict(snapshotDate='2026-12-31'), dict(snapshotRecords=20), dict(snapshotRecords=23.0)]:
            bad = [dict(r, **change) if r['id'] == 'cyberegg' else r for r in records]
            with self.assertRaises(ValueError):
                build_release_catalog(self.projects, bad)

    def test_reject_job_radar_pin_and_snapshot_changes(self):
        job = next(r for r in self.records if r['id'] == 'job-radar')
        others = [r for r in self.records if r != job]
        for field in job:
            incomplete = job.copy()
            del incomplete[field]
            with self.subTest(missing=field), self.assertRaises(ValueError):
                build_release_catalog(self.projects, [*others, incomplete])
        for change in [
            dict(id='photo-workbench'), dict(repo='job-radar-public'), dict(version='1.0.0'),
            dict(archive='job-radar-1.0.1.tgz'), dict(checksum='SHA256SUMS'),
            dict(sha256=job['snapshotSha256']), dict(bytes=50544), dict(bytes=50543.0),
            dict(verifiedDate='2026-12-30'), dict(snapshotDate='2026-12-31'),
            dict(snapshotRecords=23), dict(snapshotRecords=736.0), dict(snapshotBoards=7),
            dict(snapshotBoards=8.0), dict(snapshotBoards='8'), dict(snapshotBoards=True),
            dict(snapshotSha256=job['sha256']), dict(snapshotSha256='a'*64),
            dict(snapshotDate='</time><script>'), dict(limitations='override'),
            dict(archiveUrl='https://example.invalid/archive'),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                build_release_catalog(self.projects, [*others, dict(job, **change)])

    def test_reject_duplicate_and_nonstandard_raw_json(self):
        row = next(r for r in self.records if r['id'] == 'job-radar')
        for key in row:
            pair = json.dumps(key) + ':' + json.dumps(row[key])
            good = json.dumps(row)
            # Both same-value and adversarial duplicates, in either order.
            for duplicate in (pair, json.dumps(key) + ':null'):
                for raw in (good[:-1] + ',' + duplicate + '}', '{' + duplicate + ',' + good[1:]):
                    with self.subTest(key=key, raw=raw), self.assertRaisesRegex(ValueError, 'Duplicate release evidence key'):
                        load_release_evidence('[' + raw + ']')
        for raw in (r'{"id":"wrong","\u0069d":"inkbook"}', '{"extra":{"x":1,"x":2}}'):
            with self.assertRaisesRegex(ValueError, 'Duplicate release evidence key'):
                load_release_evidence(raw)
        for raw in ('{"bytes":NaN}', '{"bytes":Infinity}', '{"bytes":-Infinity}'):
            with self.assertRaisesRegex(ValueError, 'Non-JSON release evidence constant'):
                load_release_evidence(raw)
        self.assertEqual(load_release_evidence(json.dumps(self.records)), self.records)

    def test_reject_misdirected_links(self):
        ink = next(p for p in self.projects if p['id'] == 'inkbook')
        links = ink['links']
        for url in ['javascript:alert(1)', 'https://github.com.evil.invalid/linyuxuanlin/inkbook',
                    EXPECTED['testtrace'][0], EXPECTED['inkbook'][0] + '?redirect=1']:
            ink['links'] = links + [{'url': url}]
            with self.subTest(url=url), self.assertRaises(ValueError):
                build_release_catalog(self.projects, self.records)
        ink.update(links=links, repository='https://github.com/other/inkbook', repo='other/inkbook')
        with self.assertRaises(ValueError):
            build_release_catalog(self.projects, self.records)
