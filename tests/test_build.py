"""Offline checks of prerendered pages. Build fixtures only in a temporary repo subdirectory."""
import json
import html
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'https://ai-lab.wiki-power.com'
sys.path.insert(0, str(ROOT / 'scripts'))
from traffic_snapshot import RUM, EDGE, unavailable
from legacy_catalog import repo_projects
from editorial_catalog import ROUTE, ROUTE_EN, METRICS

HOST = 'inkbook.wiki-power.com'
FAILED_AT = '2026-12-30T02:00:00Z'
FILES = {'rum': 'traffic', 'edge': 'edge-traffic'}


def shanghai_day(at):
    return datetime.fromisoformat(at.replace('Z', '+00:00')).astimezone(
        timezone(timedelta(hours=8))).date().isoformat()


def github_success(projects, at):
    return dict(schemaVersion=1, lastAttemptAt=at, timeZone='Asia/Shanghai',
                projects={p['id']: dict(
                    source='https://api.github.com/repos/' + p['repo'],
                    latestAttempt=dict(status='ok', observedAt=at),
                    observations=[dict(date=shanghai_day(at), observedAt=at, stars=2, forks=1,
                                       openIssuesAndPullRequests=0, watchers=1, releases=0,
                                       repoCreatedAt='2026-10-01T12:00:00Z', pushedAt='2026-12-29T00:00:00Z')],
                    adoption=dict(status='not-collected', users=None, revenue=None, visits=None))
                    for p in projects})


def success(kind):
    if kind == 'rum':
        row = dict(status='observed', visits=23456, pageviews=34567, sampleIntervalMax=1,
                   referrals=dict(direct=23450, search=5, ai=1, social=0, internal=0, other=0),
                   daily=[dict(date='2026-12-29', visits=23456, pageviews=34567, sampleIntervalMax=1)],
                   history=[])
        return dict(RUM, schemaVersion=1, status='ok', observedAt='2026-12-29T16:55:00Z',
                    windowStart='2026-12-22T00:00:00Z', windowEnd='2026-12-29T16:53:00Z',
                    hosts={HOST: row})
    return dict(EDGE, schemaVersion=1, status='ok', observedAt='2026-12-29T16:54:00Z',
                windowStart='2026-12-28T16:53:00Z', windowEnd='2026-12-29T16:53:00Z',
                hosts={HOST: dict(status='observed', edgeVisits=0, htmlResponses=98765, sampleIntervalMax=1.01),
                       'job-radar.wiki-power.com': dict(status='no-observations', edgeVisits=None,
                                                       htmlResponses=None, sampleIntervalMax=None)})


class BuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ('data', 'src', 'scripts'):
            shutil.copytree(ROOT / name, self.root / name,
                            ignore=shutil.ignore_patterns('__pycache__', 'metrics.json', 'legacy-metrics.json'))
        self.public = self.root / 'public'
        projects = json.loads((self.root / 'data/projects.json').read_text())
        self.metrics = github_success(projects, '2026-12-30T16:00:00Z')
        legacy = github_success(repo_projects(self.root), '2026-12-30T16:02:00Z')
        (self.root / 'data/metrics.json').write_text(json.dumps(self.metrics))
        (self.root / 'data/legacy-metrics.json').write_text(json.dumps(legacy))
        self.directories = json.loads((self.root / 'data/directories.json').read_text())
        self.first = self.metrics['projects']['inkbook']

    def build(self):
        for name, data in [('metrics', self.metrics), ('directories', self.directories)]:
            (self.root / f'data/{name}.json').write_text(json.dumps(data))
        subprocess.run([sys.executable, 'scripts/build.py'], cwd=self.root, check=True, stdout=subprocess.PIPE)
        return (self.public / 'index.html').read_text()

    def test_routes_and_public_metadata(self):
        home = self.build()
        data = json.loads((self.public / 'data.json').read_text())
        paths = ['/', '/en/', '/tools/', '/methodology/', ROUTE, ROUTE_EN] + [f'/projects/{p["id"]}/' for p in data['projects']]
        sitemap = ElementTree.parse(self.public / 'sitemap.xml')
        self.assertCountEqual([loc.text for loc in sitemap.findall('.//{*}loc')], [DOMAIN + path for path in paths])
        for path in paths:
            page = (self.public / path.lstrip('/') / 'index.html').read_text()
            self.assertEqual(page.count('<h1'), 1)
            self.assertIn(f'rel="canonical" href="{DOMAIN}{path}"', page)
            self.assertIn(f'property="og:url" content="{DOMAIN}{path}"', page)
            self.assertEqual(page.count('<script'), 1)
            schema = json.loads(page.split('<script type="application/ld+json">')[1].split('</script>')[0])
            self.assertIn('@context', schema)
            homes = {'zh-CN': '/', 'en': '/en/'}
            self.assertEqual(page.count('rel="canonical"'), 1)
            self.assertEqual(page.count('rel="alternate"'), 2 if path in (*homes.values(), ROUTE, ROUTE_EN) else 0)
            if path in homes.values():
                lang = 'en' if path == '/en/' else 'zh-CN'
                self.assertIn(f'<html lang="{lang}">', page)
                for code, route in homes.items():
                    self.assertIn(f'rel="alternate" hreflang="{code}" href="{DOMAIN}{route}"', page)
                    if code != lang:
                        self.assertIn(f'class="switch" href="{route}" lang="{code}"', page)
                website, listing = schema['@graph']
                self.assertEqual(website['url'], DOMAIN + path)
                self.assertEqual(website['inLanguage'], lang)
                self.assertIn(f'<title>{html.escape(website["headline"])}</title>', page)
                self.assertEqual([row['item']['url'] for row in listing['itemListElement']],
                                 [p['site'] for p in data['projects']])
            if path in (ROUTE, ROUTE_EN):
                self.assertIn(f'<html lang="{"en" if path == ROUTE_EN else "zh-CN"}">', page)
                self.assertEqual(schema['@graph'][1]['@type'], 'CreativeWorkSeries')
                self.assertNotIn('SoftwareApplication', page)
                for code, route in (('zh-CN', ROUTE), ('en', ROUTE_EN)):
                    self.assertIn(f'rel="alternate" hreflang="{code}" href="{DOMAIN}{route}"', page)
            for ref in re.findall(r'(?:href|src)="([^"]+)"', page):
                url = urlsplit(urljoin(DOMAIN + path, ref))
                if url.netloc != urlsplit(DOMAIN).netloc:
                    continue
                target = self.public / url.path.lstrip('/')
                if target.is_dir():
                    target /= 'index.html'
                self.assertTrue(target.is_file(), ref)
                if url.fragment:
                    self.assertIn(f'id="{url.fragment}"', target.read_text())
        for p in data['projects']:
            self.assertEqual(p['status'], 'live')
            self.assertIn(f'href="{p["site"]}"', home)
            self.assertIn(f'href="{p["repository"]}"', home)
        archive = data['directories'][0]
        self.assertEqual(archive['siteIndexing'], 'noindex')
        self.assertIn(f'href="{archive["site"]}" rel="nofollow"', home)
        self.assertNotIn(archive['site'], home.split('id="research"')[0])
        if archive['coverage']['status'] == 'ok':
            self.assertIn(f'<strong>{archive["coverage"]["recordCount"]}</strong>', home)

    def test_editorial_experiment_separate_and_missing_values(self):
        home = self.build()
        data = json.loads((self.public/'data.json').read_text())
        editorial = data['editorialProjects'][0]
        self.assertEqual(editorial['id'], 'today-tinker')
        self.assertEqual(editorial['type'], 'editorial-experiment')
        self.assertIn('data-editorial="today-tinker"', home)
        self.assertLess(home.index('data-editorial='), home.index('data-project='))
        self.assertNotIn('today-tinker', data['metrics']['projects'])
        self.assertNotIn('today-tinker', [p['id'] for p in data['projects']])
        for catalog in ('tool-catalog.json','release-catalog.json'):
            self.assertNotIn('today-tinker',[t['id'] for t in json.loads((self.public/catalog).read_text())['tools']])
        for route, missing in ((ROUTE,'不可用'), (ROUTE_EN,'Unavailable')):
            page = (self.public/route.strip('/')/'index.html').read_text()
            historyless = page.split('class="editorial-history"',1)[0]
            from editorial_catalog import current_report
            current = current_report(editorial)
            self.assertEqual(historyless.count(f'<dd class="unmeasured">{missing}</dd>'),sum(not current or current['metrics'][k] is None for k in METRICS))
            self.assertIn(f'<strong>{editorial["publication"]["latestEditionOrdinal"]}</strong>',page)
            self.assertIn(f'<strong>{editorial["draftQueue"]["count"]}</strong>',page)
            self.assertIn('owner-confirmed', json.dumps(editorial))
            self.assertNotRegex(page,r'mp\.weixin|github\.com[/][^"/]+[/]today-tinker|464[0-9]|privateNote|api[_-]key')
        self.assertIn('非累计发文数',home)
        self.assertIn('Owner-confirmed; not total published',(self.public/'en/index.html').read_text())

    def test_editorial_zero_and_historical_outage(self):
        path = self.root/'data/editorial-projects.json'
        data = json.loads(path.read_text())
        audience = data['projects'][0]['audience']
        audience['observations'] = [dict(startDate='2027-01-01',endDate='2027-01-01',observedDate='2027-01-02',
              source='authorized-official-aggregate',scope='series-and-account-followers',
              metrics=dict(zip(METRICS,[10, None, 0, 1, 2, None, None])))]
        audience['latestAttempt'] = dict(status='reported',asOfDate='2027-01-02')
        path.write_text(json.dumps(data))
        self.build()
        detail=(self.public/ROUTE.strip('/')/'index.html').read_text()
        self.assertIn('<dt>点赞</dt><dd>0</dd>',detail)
        self.assertIn('<dt>收藏</dt><dd class="unmeasured">不可用</dd>',detail)
        audience['latestAttempt'] = dict(status='unavailable',asOfDate='2027-01-02',reason='official-report-unavailable')
        path.write_text(json.dumps(data))
        self.build()
        detail=(self.public/ROUTE.strip('/')/'index.html').read_text()
        before_history, history = detail.split('class="editorial-history"',1)
        self.assertIn('<dt>阅读次数</dt><dd class="unmeasured">不可用</dd>',before_history)
        self.assertNotIn('<dt>阅读次数</dt><dd>10</dd>',before_history)
        self.assertIn('<dt>阅读次数</dt><dd>10</dd>',history)
        self.assertIn('<dt>点赞</dt><dd>0</dd>',history)

    def test_editorial_private_fields_and_invalid_statuses_stop_build(self):
        path = self.root/'data/editorial-projects.json'
        data = json.loads(path.read_text())
        p = data['projects'][0]
        report = dict(startDate='2027-01-01',endDate='2027-01-01',observedDate='2027-01-02',
              source='authorized-official-aggregate',scope='series-and-account-followers',
              metrics=dict(zip(METRICS,[10, None, 0, 1, 2, None, None])))
        cases = [dict(p, repository='private'), dict(p, draftQueue=dict(p['draftQueue'], count=True)),
                 dict(p, publication=dict(p['publication'], latestEditionOrdinal=0)),
                 dict(p, name='private identity'), dict(p, status='live'),
                 dict(p, audience=dict(p['audience'], observations=[], latestAttempt=dict(status='reported',asOfDate='2027-01-02'))),
                 dict(p, audience=dict(p['audience'], latestAttempt=dict(p['audience']['latestAttempt'], detail='raw')))]
        for bad in [dict(report, metrics=dict(report['metrics'],readerIds=[])),dict(report,metrics=dict(report['metrics'],reads=False)),
                    dict(report,metrics=dict(report['metrics'],likes=-1)),dict(report,scope='unknown'),dict(report,source='unverified'),
                    dict(report,startDate='2027-01-03'),dict(report,sourceUrl='private')]:
            cases.append(dict(p,audience=dict(p['audience'],observations=[bad])))
        for bad in cases:
            with self.subTest(bad=bad):
                self.assert_rejected_before_output(path,json.dumps(dict(data,projects=[bad])))
        self.assert_rejected_before_output(path,path.read_text().replace(f'"count": {p["draftQueue"]["count"]}', r'"count": null,"count": 3'))

    def test_english_discovery_and_languages(self):
        home = self.build()
        page = (self.public / 'en/index.html').read_text()
        data = json.loads((self.public / 'data.json').read_text())
        english = {'creator-brief', 'job-radar', 'testtrace', 'geo-inspector', 'inkbook', 'photo-workbench', 'pcbart-reference', 'resale-kit', 'cyberegg'}
        chinese = set()
        self.assertEqual({p['id'] for p in data['projects']}, english | chinese)
        self.assertIn(DOMAIN + '/en/', (self.public / 'llms.txt').read_text())
        self.assertEqual(page.count('class="launch"'), 9)
        self.assertEqual(page.count('Opens in English'), 9)
        self.assertEqual(page.count('Opens in Chinese'), 0)
        self.assertIn('href="/#legacy" hreflang="zh-CN">15 historical projects (Chinese)', page)
        self.assertEqual(home.count('class="legacy-card"'), 15)
        directory = data['directories'][0]
        self.assertIn(f'href="{directory["site"]}" rel="nofollow" hreflang="zh-CN">Opportunity directory (Chinese)', page)
        for project in data['projects']:
            key = project['id']
            card = page.split(f'data-project="{key}"')[1].split('</article>')[0]
            code = 'en' if key in english else 'zh-CN'
            workspace = project['site'] + ('en/' if key in {'photo-workbench','pcbart-reference','resale-kit','cyberegg'} else '')
            self.assertIn(f'href="{workspace}" hreflang="{code}"', card)
            self.assertIn('Opens in English' if code == 'en' else 'Opens in Chinese', card)
            self.assertIn(f'href="{project["repository"]}"', card)
            self.assertIn(f'href="/projects/{key}/" hreflang="zh-CN"', card)
            self.assertIn(f'src="/assets/{project["image"]}"', card)
            self.assertIn(f'datetime="{project["launch"]}"', card)
        self.assertNotRegex(page, r'(?i)\bfree\b|<form|<iframe|<script src| style=')
        self.build()
        self.assertEqual(page, (self.public / 'en/index.html').read_text())

    def test_english_html_and_structured_data_escaping(self):
        path = self.root / 'data/projects.json'
        projects = json.loads(path.read_text())
        payload = '</script><script>alert("test")</script>'
        projects[0]['english'] = payload
        self.directories[0]['name'] = payload
        path.write_text(json.dumps(projects))
        self.build()
        page = (self.public / 'en/index.html').read_text()
        self.assertEqual(page.count('<script'), 1)
        self.assertIn(html.escape(payload), page)
        self.assertIn(r'\u003c/script>', page)
        self.assertNotIn(payload, page)

    def test_csp_explanation_on_restricted_details(self):
        home = self.build()
        self.assertIn('Creator Brief、Job Radar、Photo Workbench、Resale Kit 和 PCB Art Reference 的内容安全策略', home)
        self.assertEqual({p.parent.name for p in self.public.glob('projects/*/index.html')
                          if '该工具的内容安全策略限制 RUM 加载，边缘统计无需放宽策略。' in p.read_text()},
                         {'creator-brief', 'job-radar', 'photo-workbench', 'resale-kit', 'pcbart-reference'})

    def test_english_metric_scopes_and_missing_values(self):
        rum = success('rum')
        rum['hosts'][HOST]['sampleIntervalMax'] = 2
        rum['hosts'][HOST]['daily'][0]['sampleIntervalMax'] = 2
        rum['hosts']['ai-lab.wiki-power.com'] = rum['hosts'][HOST]
        (self.root / 'data/traffic.json').write_text(json.dumps(rum))
        (self.root / 'data/edge-traffic.json').write_text(json.dumps(success('edge')))
        self.build()
        page = (self.public / 'en/index.html').read_text()
        self.assertIn('RUM coverage</dt><dd>1 / 9', page)
        self.assertIn('Visits</dt><dd>≈23456', page)
        self.assertIn('Page views</dt><dd>≈34567', page)
        self.assertIn('<td>≈0</td><td>≈98765</td>', page)
        self.assertIn('colspan="2">No observations', page)
        self.assertIn('colspan="2">Unavailable', page)
        self.assertIn('Stars</dt><dd>18</dd>', page)
        self.assertEqual(page.count('<dd>Unmeasured</dd>'), 2)
        self.assertIn('Unique users', page)
        self.assertEqual(page.count('Last push <time'), 9)
        self.outage('rum', rum)
        self.advance_attempt('2027-01-01T00:00:00Z', failed=self.first)
        self.directories[0]['coverage'].update(status='unavailable', recordCount=4321)
        self.build()
        page = (self.public / 'en/index.html').read_text()
        for name in ('Visits', 'Page views', 'Stars'):
            self.assertIn(f'{name}</dt><dd>Unavailable</dd>', page)
        self.assertNotIn('4321 records', page)
        self.assertNotIn('34567', page.split('Last successful snapshot (historical only)')[0])
        self.assertIn('≈34567', page)

    def test_historical_projects_separate_from_experiment_count(self):
        home=self.build()
        data=json.loads((self.public/'data.json').read_text())
        historical=data['legacyProjects']
        self.assertIn('id="legacy"', home)
        self.assertEqual(home.count('class="legacy-card"'),len(historical))
        for row in historical:
            self.assertIn('data-legacy="'+row['id']+'"',home)
            self.assertIn('href="'+(row['site'] or row['repository'])+'"',home)
        self.assertIn('早期访问 · API 尚未上线',home)
        self.assertEqual(len(data['projects']),len(self.metrics['projects']))
        self.assertEqual(set(data['legacyMetrics']['projects']),{p['id'] for p in historical if p['repository']})
        self.assertEqual(len(json.loads((self.public/'tool-catalog.json').read_text())['tools']),len(data['projects']))
        self.assertEqual(len(json.loads((self.public/'release-catalog.json').read_text())['tools']),len(data['projects']))
        self.assertNotIn('flashapi.wiki-power.com',home.split('id="legacy"')[0])

    def test_newest_projects_first(self):
        path=self.root/'data/projects.json'
        items=json.loads(path.read_text())
        # Deliberately rotate the manifest so display order does not rely on append order.
        path.write_text(json.dumps(items[1:]+items[:1]))
        home=self.build()
        expected=[p['id'] for p in sorted(items,key=lambda p:(p['launch'],int(p['index'])),reverse=True)]
        self.assertEqual(re.findall(r'data-project="([^"]+)"',home),expected)
        self.assertEqual(re.findall(r'data-project="([^"]+)"',(self.public/'en/index.html').read_text()),expected)
        self.assertEqual([p['id'] for p in json.loads((self.public/'data.json').read_text())['projects']],expected)
        self.assertIn('最新上线优先',home)

    def test_task_finder_handoffs(self):
        home = self.build()
        self.assertIn('href="/tools/"', home.split('id="experiments"')[0])
        page = (self.public / 'tools/index.html').read_text()
        catalog = json.loads((self.public / 'tool-catalog.json').read_text())
        releases = json.loads((self.public / 'release-catalog.json').read_text())
        packages = {r['id'] for r in releases['tools'] if r['artifact']}
        self.assertNotRegex(page, r'<form|<iframe|<script src|on(click|change)=|javascript:|'
                                  r'file:|/Users/|npm (install|ci)|opportunity[.]|type="file"')
        self.assertIn('name="language" value="zh" checked', page)
        self.assertIn('name="language" value="en"', page)
        rows = re.findall(r'<article id="([^"]+)"(.*?)</article>', page, re.S)
        self.assertCountEqual([key for key, row in rows], [t['id'] for t in catalog['tools']])
        routes = {'cyberegg': ['', 'en/'], 'resale-kit': ['', 'en/'], 'photo-workbench': ['', 'en/'], 'inkbook': ['', 'zh'], 'pcbart-reference': ['stencilpro/', 'en/stencilpro/'], 'geo-inspector': ['', 'zh'],
                  'testtrace': ['', 'zh'], 'job-radar': ['', 'zh/'], 'creator-brief': ['', 'zh/']}
        examples = {
            'inkbook': ('inkbook paper.pdf paper.epub', 'inkbook-mcp', 'convert_pdf_to_epub'),
            'photo-workbench': ('node bin/cli.mjs batch "$OUT" "$PWD/public/demo/recipe.json" "$PWD/public/demo/scene-1.jpg"', 'node "/absolute/path/to/photo-workbench/bin/mcp.mjs"', 'finish_batch'),
            'resale-kit': ('node bin/resale-kit.mjs draft public/demo-facts.json', 'node "/absolute/path/to/resale-kit/bin/mcp.mjs"', 'create_listing_draft'),
            'pcbart-reference': ('pcbart stencil stencil.json svg', 'pcbart-mcp', 'trace_stencil'),
            'cyberegg': ('cyberegg search \'{"category":"PCB","status":"all"}\'', 'cyberegg-mcp', 'search_maker_benefits'),
            'testtrace': ('testtrace analyze run.stdf --format context', 'testtrace-mcp', 'analyze_test_log'),
            'geo-inspector': ('geo-inspector https://example.com/ --html page.html', 'geo-inspector-mcp', 'audit_offline_artifacts'),
            'job-radar': ('job-radar search --q ATE --limit 10', 'job-radar-mcp', 'search'),
        }
        self.assertIn(f'[Find a tool by task]({DOMAIN}/tools/)', (self.public / 'llms.txt').read_text())
        for t in catalog['tools']:
            key = t['id']
            row = dict(rows)[key]
            self.assertEqual(page.count(f'href="#{key}"'), 1)
            self.assertIn(t['name'], row)
            if key == 'creator-brief':
                self.assertNotRegex(row, r'<details|<code|MCP|CLI')
                self.assertIn('no input upload', row)
                expected = [t['site'] + path for path in routes[key]]
                self.assertCountEqual(re.findall(r'href="([^"]+)"', row), expected + ['#tasks'])
                continue
            self.assertIn('<details>', row)
            self.assertIn('MCP · stdio', row)
            self.assertIn('<h2', row)
            self.assertIn('class="task-limit"', row)
            self.assertIn('<span lang="en">', row)
            expected = [t['site'] + path for path in routes.get(key, [''])]
            expected.extend([t['documentation'], '#tasks'])
            if key in packages:
                expected.append(f'/projects/{key}/#offline')
            self.assertCountEqual(re.findall(r'href="([^"]+)"', row), expected)
            cli, server, operation = re.findall(r'<code>(.+?)</code>', row)
            self.assertEqual(tuple(map(html.unescape, (cli, server, operation))), examples[key])
            self.assertTrue(any(operation in (task['mcpTools'] or []) and 'local-cli' in task['interfaces']
                                for task in t['tasks']))
        for key, evidence in {
            'inkbook': ['OCR', 'POSIX', 'inkbook paper.pdf paper.epub'],
            'pcbart-reference': ['DRC', '8-bit grayscale', '联网范围待确认'],
            'photo-workbench': ['RAW', 'recipe.json', 'manifest'],
            'cyberegg': ['previous snapshot', 'eligibility'],
            'resale-kit': ['seller-confirmed', '刷新会丢失网页草稿'],
            'testtrace': ['uncompressed STDF V4', 'root cause'],
            'geo-inspector': ['--html', '--live', 'cannot establish indexing'],
            'job-radar': ['expire', 'MCP updates memory only'],
            'creator-brief': ['exact quotes', 'missing facts', 'JSON or Markdown', '人工核对'],
        }.items():
            for phrase in evidence:
                self.assertIn(phrase, dict(rows)[key])

    def test_catalog_routes_and_reproducible_output(self):
        home = self.build()
        path = self.public / 'tool-catalog.json'
        original = path.read_bytes()
        release_path = self.public / 'release-catalog.json'
        releases = release_path.read_bytes()
        catalog = json.loads(original)
        llms = (self.public / 'llms.txt').read_text()
        growth = json.loads((self.public / 'data.json').read_text())
        self.assertEqual(set(growth), {'projects', 'editorialProjects', 'directories', 'metrics', 'traffic', 'edgeTraffic', 'search', 'legacyProjects', 'legacyMetrics', 'legacyTraffic', 'legacyEdgeTraffic'})
        self.assertEqual(growth['metrics'], self.metrics)
        self.assertEqual([t['id'] for t in catalog['tools']], [p['id'] for p in growth['projects']])
        self.assertIn(f']({DOMAIN}/tool-catalog.json)', llms)
        self.assertIn(f']({DOMAIN}/release-catalog.json)', llms)
        self.assertIn('does not host remote MCP', llms)
        self.assertIn(f']({DOMAIN}/data.json)', llms)
        self.assertIn('pcbart.wiki-power.com/ai-tool.json', llms)
        link = 'href="/tool-catalog.json" type="application/json">AI 工具目录 JSON</a>'
        self.assertIn(link, home.split('id="experiments"')[1].split('class="projects"')[0])
        release_link = 'href="/release-catalog.json" type="application/json"'
        self.assertIn(release_link, home.split('id="experiments"')[1].split('class="projects"')[0])
        entries = json.loads(releases)['tools']
        self.assertEqual([t['id'] for t in entries], ['creator-brief', 'job-radar', 'photo-workbench', 'testtrace', 'geo-inspector',
                                                       'resale-kit', 'cyberegg', 'pcbart-reference', 'inkbook'])
        artifacts = {t['id']: t['artifact'] for t in entries}
        for tool in catalog['tools']:
            route = f'/projects/{tool["id"]}/'
            page = (self.public / route.lstrip('/') / 'index.html').read_text()
            self.assertEqual(tool['projectPage'], DOMAIN + route)
            self.assertIn(f'rel="canonical" href="{tool["projectPage"]}"', page)
            self.assertIn(link, page)
            entry = next(line for line in llms.splitlines() if f']({tool["projectPage"]})' in line)
            self.assertIn(release_link, page)
            artifact = artifacts[tool['id']]
            if artifact:
                self.assertIn(f'href="{route}#offline"', home)
                self.assertIn(f']({artifact["releaseUrl"]})', entry)
                for field in ('releaseUrl', 'archiveUrl', 'checksumUrl'):
                    self.assertEqual(page.count(f'href="{artifact[field]}"'), 1)
                for value in (artifact['sha256'], artifact['verifiedDate'], f"{artifact['bytes']:,} 字节",
                              '无法证明发布者身份', '手动安装', '不会自动调用'):
                    self.assertIn(value, page)
                if tool['id'] == 'cyberegg':
                    self.assertIn('datetime="2026-12-30">2026.12.30</time> 固定快照（23 条）', page)
            else:
                self.assertIn('暂无已核验的离线安装包', page)
                self.assertIn('No verified offline artifact', entry)
                self.assertNotIn('/releases/', page + entry)
                self.assertNotIn(f'href="{route}#offline"', home)
            for key in ('site', 'repository', 'documentation', 'descriptor'):
                url = tool[key]
                if tool['id'] == 'creator-brief' and key == 'documentation':
                    self.assertEqual(url, tool['projectPage'])
                    continue
                if url is None:
                    self.assertNotIn('ai-tool.json', page)
                    self.assertIn('暂无已核验的工具描述文件', page)
                    self.assertIn('Documentation only', entry)
                    continue
                self.assertIn(f']({url})', entry)
                self.assertIn(f'href="{url}"', page)
                if key in ('descriptor', 'documentation'):
                    self.assertEqual(page.count(f'href="{url}"'), 1)
        # Neither project input order nor changes to counters affect the catalog.
        projects = self.root / 'data/projects.json'
        projects.write_text(json.dumps(list(reversed(json.loads(projects.read_text())))))
        self.first['observations'][-1]['stars'] += 1
        path.unlink()
        self.build()
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(release_path.read_bytes(), releases)
        self.assertEqual((self.public / 'llms.txt').read_text(), llms)

    def test_job_radar_bundled_data_and_refresh_scope(self):
        home = self.build()
        self.assertIn('aria-label="Job Radar 离线包 v1.0.1"', home)
        page = (self.public / 'projects/job-radar/index.html').read_text()
        self.assertNotIn('暂无已核验的离线安装包', page)
        section = page.split('id="offline"')[1].split('</section>')[0]
        for phrase in ('datetime="2026-12-31">2026.12.31</time> 已核验',
                       '职位快照 · <time datetime="2026-12-30">2026.12.30</time> UTC',
                       '8 个招聘板，共 736 条记录', '职位可能已过期，请向雇主核实',
                       '不会自动联网或投递', '手动刷新', 'CLI 将数据写入私有安装目录',
                       'MCP 仅更新内存', 'GitHub 发布版本可能与线上版本不同'):
            self.assertIn(phrase, section)
        self.assertNotRegex(section, r'只读|库存|资格|旧快照|23 条')
        llms = (self.public / 'llms.txt').read_text()
        entry = next(line for line in llms.splitlines() if line.startswith('- [Job Radar]'))
        self.assertIn('Fixed job snapshot (2026-12-30 UTC), 736 records from 8 boards', entry)
        self.assertIn('Verify openings with employers', entry)

    def test_reject_unreviewed_release_before_prerendering(self):
        path = self.root / 'data/release-evidence.json'
        rows = json.loads(path.read_text())
        rows[0]['archive'] = 'https://example.invalid/unreviewed.tgz'
        path.write_text(json.dumps(rows))
        result = subprocess.run([sys.executable, 'scripts/build.py'], cwd=self.root, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'Unreviewed release evidence', result.stderr)
        self.assertFalse(self.public.exists())

    def test_reject_ambiguous_raw_release_before_prerendering(self):
        path = self.root / 'data/release-evidence.json'
        raw = path.read_text()
        # Earlier malicious key followed by the exact reviewed key must not be ignored.
        self.assertIn('"archive":', raw)
        path.write_text(raw.replace('"archive":', '"archive":"../file", "archive":', 1))
        result = subprocess.run([sys.executable, 'scripts/build.py'], cwd=self.root, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b'Duplicate release evidence key', result.stderr)
        self.assertFalse(self.public.exists())

    def test_experiment_navigation_and_real_previews(self):
        home = self.build()
        self.assertIn('class="button primary" href="#experiments">浏览实验', home)
        self.assertIn('<h2>GitHub 增长观测</h2>', home)
        for name in ('inkbook', 'pcbart', 'cyberegg'):
            self.assertIn(f'href="/assets/{name}.webp"', home)
            self.assertIn(f'src="/assets/{name}.webp"', home)
        self.assertIn('Inkbook 新版真实转换工作台', home)
        self.assertIn('新版 PCB 艺术图谱', home)
        inkbook = (self.public / 'projects/inkbook/index.html').read_text()
        self.assertIn('2 页，转换后有 2 个章节、926 个字符', inkbook)
        for name in ('inkbook-original', 'inkbook-preview'):
            self.assertIn(f'src="/assets/{name}.webp"', inkbook)
        pcbart = (self.public / 'projects/pcbart-reference/index.html').read_text()
        self.assertIn('src="/assets/pcbart-stencil.webp"', pcbart)
        self.assertIn('https://pcbart.wiki-power.com/stencilpro/', pcbart)
        cyber = (self.public / 'projects/cyberegg/index.html').read_text()
        self.assertIn('src="/assets/cyberegg.webp"', cyber)
        self.assertIn('20 条资源，16 条规则可查', cyber)

    def test_zero_counts_and_missing_comparisons(self):
        for project in self.metrics['projects'].values():
            point = project['observations'][-1]
            point.update(stars=0, forks=0, openIssuesAndPullRequests=3, releases=4, watchers=5)
        home = self.build()
        self.assertIn('Stars 合计</dt><dd>0</dd>', home)
        self.assertIn('Forks 合计</dt><dd>0</dd>', home)
        self.assertEqual(home.count('<dd>未采集</dd>'), 2)
        for label, value in [('Stars',0), ('Forks',0), ('Issues+PR 合计',3), ('Releases',4), ('Watchers',5)]:
            self.assertEqual(home.count(f'{label}</span>{value}</td>'), len(self.metrics['projects']))
        self.assertEqual(home.count('基线不足'), 1)
        self.assertIn('只有首日记录', home)
        self.assertIn('7 日和 30 日 Stars 净变化', home)
        detail = (self.public / 'projects/inkbook/index.html').read_text()
        for n in (7, 30):
            self.assertIn(f'{n} 日 Stars 净变化</dt><dd>基线不足</dd>', detail)
        self.assertIn('Watchers</span>5</td>', detail)

    def advance_attempt(self, at, failed=None):
        """Keep all synthetic project attempts in one collector run."""
        self.metrics['lastAttemptAt'] = at
        for project in self.metrics['projects'].values():
            if project is failed:
                project['latestAttempt'] = dict(status='unavailable', observedAt=at, reason='GitHub API unavailable')
                continue
            project['latestAttempt'] = dict(status='ok', observedAt=at)
            project['observations'][-1].update(date=shanghai_day(at), observedAt=at)

    def test_later_success_then_auth_failure_keeps_both_histories(self):
        path = self.root / 'data/legacy-metrics.json'
        legacy = json.loads(path.read_text())
        snapshots = {'metrics': self.metrics, 'legacyMetrics': legacy}
        for status, at in [('ok', '2027-01-01T01:00:00Z'), ('unavailable', '2027-01-01T16:00:00Z')]:
            for snapshot in snapshots.values():
                snapshot['lastAttemptAt'] = at
                for row in snapshot['projects'].values():
                    row['latestAttempt'] = dict(status=status, observedAt=at)
                    if status == 'ok':
                        row['observations'].append(dict(row['observations'][0], observedAt=at,
                                                       date=shanghai_day(at), stars=719))
                    else:
                        row['latestAttempt']['reason'] = 'GitHub API HTTP 403'
            path.write_text(json.dumps(legacy))
            home = self.build()
            data = json.loads((self.public / 'data.json').read_text())
            for key, snapshot in snapshots.items():
                self.assertEqual(data[key], snapshot)
            self.assertEqual('>719<' in home, status == 'ok')

    def test_unavailable_never_displays_stale_counts_as_current(self):
        self.first['observations'][-1]['stars'] = 719
        self.advance_attempt('2027-01-01T00:00:00Z', failed=self.first)
        self.directories[0]['coverage'].update(status='unavailable', recordCount=812)
        home = self.build()
        self.assertNotIn('>719<', home)
        self.assertNotIn('>812<', home)
        self.assertIn('收录数不可用', home)
        self.assertIn('Stars 合计</dt><dd>不可用</dd>', home)
        self.assertIn('Stars</span>不可用</td>', home)
        self.assertIn('上次成功', home)
        detail = (self.public / 'projects/inkbook/index.html').read_text()
        self.assertIn('读取失败', detail)
        self.assertIn('Stars</span>719</td>', detail)
        self.first['observations'] = []
        self.assertIn('暂无成功观测', self.build())

    def test_traffic_is_distinct_from_users(self):
        home=self.build()
        self.assertIn('网站流量观测',home)
        self.assertIn('不是独立用户数或工具完成次数',home)
        data=json.loads((self.public/'data.json').read_text())
        self.assertIn('traffic',data)
        self.assertIsNone(data['metrics']['projects']['inkbook']['adoption']['users'])

    def test_google_search_scope_and_baseline(self):
        home=self.build()
        data=json.loads((self.public/'data.json').read_text())
        obs=data['search']['observations'][-1]
        self.assertTrue(set(obs['scope']) <= ({urlsplit(p['site']).hostname for p in data['projects']}|{'ai-lab.wiki-power.com'}))
        self.assertNotIn('opportunity.wiki-power.com',obs['scope'])
        self.assertIn('Google 搜索表现',home)
        self.assertIn('不代表整个网站域或单个项目',home)
        if obs['status'] == 'unavailable':
            self.assertEqual(obs['reports'], [])
            self.assertIn('报告不可用', home)
        else:
            self.assertEqual(len(obs['reports']),4)
            self.assertTrue(all(r['impressions'] >= 0 and r['clicks'] >= 0 for r in obs['reports']))
        history = [o for o in data['search']['observations'] if o['status'] == 'reported']
        self.assertTrue(history)
        self.assertTrue(all(r['impressions'] >= 0 and r['clicks'] >= 0 for o in history for r in o['reports']))

    def test_differences_use_only_exact_dates(self):
        def observation(day, stars):
            return dict(self.first['observations'][0], date=day, observedAt=day+'T01:00:00Z', stars=stars)
        history = [observation('2027-01-01', 2), observation('2027-01-24', 6),
                   observation('2027-01-25', 10), observation('2027-01-31', 4)]
        self.advance_attempt(history[-1]['observedAt'])
        self.first['observations'] = history
        home = self.build()
        self.assertIn('7 日 Stars 净变化</span>-2</td>', home)
        self.assertIn('30 日 Stars 净变化</span>+2</td>', home)
        history[1]['stars'] = 4
        self.assertIn('7 日 Stars 净变化</span>0</td>', self.build())
        del history[1]
        detail = self.build().split('aria-label="GitHub 公开指标"')[1].split('<tbody')[1].split('href="/projects/inkbook/"')[1].split('</tr>')[0]
        self.assertIn('7 日 Stars 净变化</span>基线不足</td>', detail)
        self.assertIn('30 日 Stars 净变化</span>+2</td>', detail)

    def test_product_windows_and_scope(self):
        home = self.build()
        data = json.loads((self.public/'data.json').read_text())
        edge = json.loads((self.root/'data/edge-traffic.json').read_text())
        self.assertEqual(data['edgeTraffic'], edge)
        self.assertIn(edge['source'], (self.public/'methodology/index.html').read_text())
        self.assertIn('href="#growth">查看增长', home)
        for kind in ('rum', 'edge'):
            table = home.split(f'class="compact {kind}-table"', 1)[1].split('</table>', 1)[0]
            self.assertEqual(re.findall(r'href="/projects/([^/]+)/"', table), [p['id'] for p in data['projects']])
            self.assertNotIn('机会库', table)
            self.assertNotIn('AI Lab', table)
        hosts = [urlsplit(p['site']).hostname for p in data['projects']]
        rows = [data['traffic']['hosts'][h] for h in hosts if data['traffic']['hosts'].get(h, {}).get('status')=='observed']
        if rows:
            prefix = '≈' if any(r.get('sampleIntervalMax', 1)>1 for r in rows) else ''
            for label,key in [('访问次数','visits'),('页面浏览','pageviews')]:
                self.assertIn(f'{label}</dt><dd>{prefix}{sum(r[key] for r in rows)}</dd>', home)
        for project,host in zip(data['projects'],hosts):
            detail = (self.public/f'projects/{project["id"]}/index.html').read_text()
            self.assertNotIn('Cloudflare Web Analytics 的 Visits', detail)
            if host not in data['traffic']['hosts']:
                self.assertIn('colspan="4">不可用', detail)
            if host not in edge['hosts']:
                self.assertIn('colspan="2">不可用', detail)
                continue
            row = edge['hosts'][host]
            if row['status']=='observed':
                prefix = '≈' if row['sampleIntervalMax']>1 else ''
                self.assertIn(f'<td>{prefix}{row["edgeVisits"]}</td><td>{prefix}{row["htmlResponses"]}</td>', detail)

    def outage(self, kind, old, at=FAILED_AT):
        failed = unavailable(kind, [HOST], at)
        if old is not None:
            failed['lastSuccessfulObservation'] = old
        (self.root / f'data/{FILES[kind]}.json').write_text(json.dumps(failed))

    def assert_outages(self, expected):
        home = self.build()
        detail = (self.public / 'projects/inkbook/index.html').read_text()
        data = json.loads((self.public / 'data.json').read_text())
        self.assertIn('访问次数</dt><dd>不可用', home)
        self.assertIn('页面浏览</dt><dd>不可用', home)
        for kind, key, marker, columns in [('rum', 'traffic', '34567', 4), ('edge', 'edgeTraffic', '98765', 2)]:
            self.assertEqual(data[key]['status'], 'unavailable')
            if kind in expected:
                self.assertEqual(data[key]['lastSuccessfulObservation'], expected[kind])
            else:
                self.assertNotIn('lastSuccessfulObservation', data[key])
            for page in (home, detail):
                rum, edge = page.split('class="browser-panel"', 1)[1].split('class="edge-panel"', 1)
                panel = rum if kind == 'rum' else edge.split('</section>', 1)[0]
                current = panel.split(f'class="compact {kind}-table"', 1)[1].split('</table>', 1)[0]
                self.assertIn(f'colspan="{columns}">不可用', current)
                asides = re.findall(r'<aside class="stale-observation"[^>]*>.*?</aside>', panel, re.S)
                self.assertEqual(len(asides), int(kind in expected))
                if kind in expected:
                    aside = asides[0]
                    self.assertIn('历史数据 · 非当前', aside)
                    self.assertIn(f'class="compact {kind}-table"', aside)
                    for field in ('observedAt', 'windowStart', 'windowEnd'):
                        self.assertIn(f'datetime="{expected[kind][field]}"', aside)
                    cells = ('<td>23456</td><td>34567</td><td>5</td><td>1</td>' if kind == 'rum'
                             else '<td>≈0</td><td>≈98765</td>')
                    self.assertIn(cells, aside)
                    self.assertNotIn(marker, panel.replace(aside, ''))
                else:
                    self.assertNotIn(marker, panel)
                # The home RUM time is in the overview, outside its table panel.
                if kind == 'rum' and page is home:
                    label = home.split('RUM · 北京时间 ', 1)[1].split('</small>', 1)[0]
                else:
                    label = panel.split('北京时间 ', 1)[1].split('</p>', 1)[0]
                self.assertIn('读取不可用', label)
                if kind in expected:
                    self.assertIn(f'上次成功 <time datetime="{expected[kind]["observedAt"]}"', label)
                else:
                    self.assertEqual(label, '读取不可用')

    def test_simultaneous_outages_keep_each_history_independent(self):
        for kinds in [('rum', 'edge'), ('edge',), ('rum',), ()]:
            with self.subTest(histories=kinds):
                expected = {kind: success(kind) for kind in kinds}
                for kind in FILES:
                    self.outage(kind, expected.get(kind))
                self.assert_outages(expected)

    def test_one_source_current_while_other_source_has_history(self):
        for stale, current in [('rum', 'edge'), ('edge', 'rum')]:
            with self.subTest(stale=stale):
                old = success(stale)
                self.outage(stale, old)
                fresh = success(current)
                (self.root / f'data/{FILES[current]}.json').write_text(json.dumps(fresh))
                home = self.build()
                public = json.loads((self.public / 'data.json').read_text())
                keys = {'rum': 'traffic', 'edge': 'edgeTraffic'}
                self.assertEqual(public[keys[stale]]['lastSuccessfulObservation'], old)
                self.assertEqual(public[keys[current]], fresh)
                for page in (home, (self.public / 'projects/inkbook/index.html').read_text()):
                    rum, edge = page.split('class="browser-panel"', 1)[1].split('class="edge-panel"', 1)
                    self.assertEqual(rum.count('class="stale-observation"'), int(stale == 'rum'))
                    self.assertEqual(edge.count('class="stale-observation"'), int(stale == 'edge'))

    def test_invalid_history_never_labels_or_exports_a_success(self):
        for kind, other in [('rum', 'edge'), ('edge', 'rum')]:
            good = success(other)
            self.outage(other, good)
            old = success(kind)
            row = old['hosts'][HOST]
            invalid = [[], {'status': 'ok'}, dict(old, source='invalid'), dict(old, scope='invalid'),
                       dict(old, observedAt=FAILED_AT), dict(old, observedAt='2026-12-30T02:00:01Z'),
                       dict(old, observedAt='2026-12-29T16:52:59Z'), dict(old, observedAt='2026-02-30T16:54:00Z'),
                       dict(old, observedAt='2026-12-29'), dict(old, observedAt='2026-12-29T16:54:00+00:00'),
                       dict(old, windowStart='2026-12-29T16:53:01Z'), dict(old, observedAt=None),
                       dict(old, windowStart=old['windowEnd']), dict(old, windowEnd='2026-12-29T16:53Z'),
                       dict(old, hosts={'private.example.org': row}), dict(old, hosts={HOST: None}),
                       dict(old, hosts={HOST: dict(row, sampleIntervalMax=True)}),
                       dict(old, hosts={HOST: dict(row, sampleIntervalMax=float('inf'))})]
            if kind == 'rum':
                refs = row['referrals']
                invalid.extend([dict(old, dailyTimeZone='local'), dict(old, botFilter='none')])
                bad_rows = [dict(row, visits=True), dict(row, pageviews=False), dict(row, visits='23456'),
                            dict(row, pageviews=1, daily=[dict(row['daily'][0], pageviews=1)]),
                            dict(row, referrals=dict(refs, direct=0)), dict(row, referrals=dict(refs, ai=True)),
                            dict(row, referrals=dict(refs, social=-1, other=1)),
                            dict(row, referrals=dict(refs, extra=0)), dict(row, referrals=None),
                            dict(row, daily=[dict(row['daily'][0], visits=1)]),
                            dict(row, daily=[dict(row['daily'][0], date='2026-12-30')])]
            else:
                invalid.append(dict(old, windowStart='2026-12-28T16:54:00Z'))
                bad_rows = [dict(row, edgeVisits=False), dict(row, edgeVisits=98766), dict(row, htmlResponses='98765')]
            invalid.extend(dict(old, hosts={HOST: bad}) for bad in bad_rows)
            for bad in invalid:
                with self.subTest(kind=kind, invalid=bad):
                    self.outage(kind, bad)
                    self.assert_outages({other: good})
            self.outage(kind, old, at='bad-time')
            self.assert_outages({other: good})

    def test_edge_missing_and_sampled_zero(self):
        path = self.root/'data/edge-traffic.json'
        path.write_text(json.dumps(success('edge')))
        home = self.build()
        table = home.split('class="compact edge-table"', 1)[1].split('</table>', 1)[0]
        self.assertIn('colspan="2">暂无观测', table)
        self.assertIn('<td>≈0</td><td>≈98765</td>', table)

    def test_edge_rejects_unexpected_exports_before_build(self):
        path = self.root/'data/edge-traffic.json'
        data = success('edge')
        host = 'inkbook.wiki-power.com'
        row = data['hosts'][host]
        for invalid in [dict(data, windowStart=data['windowEnd']), dict(data, source='invalid'),
                        dict(data, hosts={'private.example.org':row}), dict(data, raw=[]),
                        dict(data, hosts={host:dict(row, path='/')}),
                        dict(data, hosts={host:dict(row, edgeVisits=True)}),
                        dict(data, hosts={host:dict(row, sampleIntervalMax=0)}),
                        dict(data, hosts={host:dict(row, htmlResponses=0, edgeVisits=1)})]:
            with self.subTest(fields=invalid.keys()):
                path.write_text(json.dumps(invalid))
                result = subprocess.run([sys.executable,'scripts/build.py'],cwd=self.root,capture_output=True)
                self.assertNotEqual(result.returncode,0)
                self.assertFalse((self.public/'data.json').exists())

    def test_rum_partial_days_and_gaps(self):
        path = self.root/'data/traffic.json'
        data = success('rum')
        row = data['hosts']['inkbook.wiki-power.com']
        row.update(status='observed',visits=3,pageviews=3,referrals=dict(direct=3,search=0,ai=0,social=0,internal=0,other=0),
                   daily=[dict(date='2026-12-29',visits=3,pageviews=3)],history=[])
        def render():
            path.write_text(json.dumps(data))
            self.build()
            return (self.public/'projects/inkbook/index.html').read_text()
        self.assertIn('2026.12.29 · 未完', render())
        row['history'].append(dict(date='2026-12-20',visits=2,pageviews=5))
        detail = render()
        self.assertNotIn('class="volume"', detail)
        self.assertIn('中间 8 天缺少观测', detail)
        row['history'].append(dict(date='2026-12-21',visits=4,pageviews=6,sampleIntervalMax=1.5))
        detail = render()
        self.assertEqual(detail.count('class="volume"'),4)
        self.assertIn('≈6</td>',detail)
        self.assertIn('中间 7 天缺少观测',detail)

    def test_search_scope_changes_only_with_report(self):
        path = self.root/'data/search.json'
        data = json.loads(path.read_text())
        # Replay the historical nine-host report independently of later attempts.
        data['observations'] = data['observations'][:3]
        obs = data['observations'][-1]
        host = 'job-radar.wiki-power.com'
        obs['scope'] = [h for h in obs['scope'] if h!=host]
        path.write_text(json.dumps(data))
        home = self.build()
        self.assertIn('未含 Creator Brief、Job Radar',home)
        self.assertIn('Latest report, 7 tools and AI Lab', (self.public/'en/index.html').read_text())
        self.assertIn('最近一次有数据的 Google 组合报告覆盖 7 个新实验域名和 AI Lab，不含历史应用。',home)
        for report in obs['reports']:
            for key in ('startDate','endDate'):
                self.assertIn(f'<time datetime="{report[key]}">',home)
        obs['scope'].append(host)
        path.write_text(json.dumps(data))
        self.assertIn('未含 Creator Brief。</p>',self.build())

    def assert_rejected_before_output(self, path, raw):
        original = path.read_bytes()
        try:
            path.write_text(raw)
            # The publication boundary must survive Python's assertion removal.
            result = subprocess.run([sys.executable, '-O', 'scripts/build.py'], cwd=self.root, capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertRegex(result.stderr, rb'(ValueError|DuplicateKey):')
            self.assertFalse(self.public.exists())
        finally:
            path.write_bytes(original)

    def test_experiment_fields_before_output(self):
        path = self.root / 'data/projects.json'
        project, *others = json.loads(path.read_text())
        extra = {'privateNote': 'synthetic'}
        link = project['links'][0]
        changes = [dict(visitorId='synthetic'), dict(description=extra), dict(english=[extra]),
                   dict(index=1), dict(imageWidth=True), dict(imageHeight='300'), dict(imageCaption=extra),
                   dict(links=extra), dict(links=[dict(link, unknownField=True)]),
                   dict(links=[dict(link, label=extra)]), dict(links=[dict(link, url=extra)])]
        for key in ('capabilities', 'limits', 'themes'):
            changes.extend([{key: 'text'}, {key: ['text', extra]}])
        for change in changes:
            with self.subTest(change=change):
                self.assert_rejected_before_output(path, json.dumps([dict(project, **change), *others]))

    def test_directory_fields_before_output(self):
        path = self.root / 'data/directories.json'
        row = self.directories[0]
        ok = dict(status='ok', observedAt=FAILED_AT, recordCount=0)
        failed = dict(ok, status='unavailable', lastAttemptAt='2027-01-01T00:00:00Z')
        invalid = [dict(ok, privateNote='synthetic'), dict(ok, recordCount=True), dict(ok, observedAt=[]),
                   dict(failed, recordCount=-1), dict(failed, visitorId='synthetic'), dict(failed, lastAttemptAt={}),
                   dict(status='ok'), dict(status='unavailable', recordCount=1), []]
        changes = [dict(unknownField=1), dict(description={'privateNote': 'synthetic'}), dict(siteIndexing='index'),
                   dict(adoption=dict(row['adoption'], visitorId='synthetic'))]
        for change in changes + [dict(coverage=value) for value in invalid]:
            with self.subTest(change=change):
                self.assert_rejected_before_output(path, json.dumps([dict(row, **change)]))
        self.assert_rejected_before_output(path, json.dumps([row, row]))

    def test_search_fields_and_page_scope_before_output(self):
        path = self.root / 'data/search.json'
        search = json.loads(path.read_text())
        first, *later = search['observations']
        page = dict(url=f'https://{HOST}/guide', clicks=0, impressions=1)
        report = dict(first['reports'][0], pageRows='one', publicPageRows=[page], impressions=1)
        obs = dict(first, reports=[report], scope=[HOST])
        extra = {'privateNote': 'synthetic'}
        # A globally approved host in a later observation is outside this report.
        urls = [DOMAIN + '/', f'http://{HOST}/', f'https://{HOST}.example/', f'https://user@{HOST}/',
                f'https://{HOST}:443/', f'https://{HOST}/?visitorId=synthetic', f'https://{HOST}/#x', extra]
        pages = [dict(page, url=url) for url in urls] + [
            dict(page, visitorId='synthetic'), dict(page, clicks=False), dict(page, impressions=-1)]
        reports = [dict(report, unknownField=True), dict(report, clicks=True), dict(report, impressions=0.5),
                   dict(report, startDate='2026-02-30'), dict(report, pageRows=extra), dict(report, timezone=[]),
                   dict(report, averagePosition=True), dict(report, averagePosition=extra),
                   dict(report, publicPageRows=page), dict(report, publicPageRows=[extra])]
        reports.extend(dict(report, publicPageRows=[bad]) for bad in pages)
        observations = [dict(obs, visitorId='synthetic'), dict(obs, reportLag=extra), dict(obs, collection=[extra]),
                        dict(obs, scope=[HOST, HOST]), dict(obs, scope=[extra]), dict(obs, scope=['example.org']),
                        dict(obs, reports={}), dict(obs, reports=[report, report]),
                        dict(obs, reports=[]), dict(obs, status='unavailable')]
        observations.extend(dict(obs, reports=[bad]) for bad in reports)
        cases = [dict(search, privateNote='synthetic'), dict(search, schemaVersion=True),
                 dict(search, observations={}), dict(search, source=extra)]
        cases.extend(dict(search, observations=[bad, *later]) for bad in observations)
        for index, case in enumerate(cases):
            with self.subTest(case=index):
                self.assert_rejected_before_output(path, json.dumps(case))

    def test_duplicate_curated_fields_before_output(self):
        for name, key, escaped in [('projects', 'label', r'l\u0061bel'),
                                   ('directories', 'status', r'st\u0061tus'),
                                   ('search', 'clicks', r'cl\u0069cks')]:
            with self.subTest(name=name):
                path = self.root / f'data/{name}.json'
                field = f'"{key}":'
                raw = path.read_text()
                self.assertIn(field, raw)
                self.assert_rejected_before_output(path, raw.replace(field, f'"{escaped}":null,' + field, 1))

    def test_scope_history_and_unavailable_round_trip(self):
        path = self.root / 'data/search.json'
        search = json.loads(path.read_text())
        first = search['observations'][0]
        page = dict(url=f'https://{HOST}/guide', clicks=0, impressions=2)
        report = dict(first['reports'][0], pageRows='one', publicPageRows=[page], impressions=2,
                      averagePosition=3.5)
        seven = dict(first, scope=first['scope'][:7], observedAt='2026-12-28T08:00:00Z', reports=[report])
        search['observations'].insert(0, seven)
        latest = search['observations'][-1]
        search['observations'].append(dict(observedAt='2027-01-01T00:00:00Z', status='unavailable',
                                           scope=latest['scope'], reports=[]))
        path.write_text(json.dumps(search))
        failure = dict(status='unavailable', lastAttemptAt='2027-01-01T00:00:00Z')
        for coverage in (failure, dict(failure, observedAt=FAILED_AT, recordCount=0)):
            self.directories[0]['coverage'] = coverage
            home = self.build()
            self.assertIn('报告不可用', home)
            self.assertIn('收录数不可用', home)
            exported = json.loads((self.public / 'data.json').read_text())
            self.assertEqual(exported['search'], search)
            self.assertEqual(exported['directories'], self.directories)
        empty = dict(schemaVersion=1, observations=[])
        for present in (True, False):
            if present:
                path.write_text(json.dumps(empty))
            else:
                path.unlink()
            self.build()
            self.assertEqual(json.loads((self.public / 'data.json').read_text())['search'], empty)

    def test_nested_legacy_injections_stop_before_public_output(self):
        path = self.root / 'data/legacy-metrics.json'
        raw = path.read_text()
        for field, extra in [('stars', '"visitorId":"injected"'), ('status', '"private":"injected"'),
                             ('stars', r'"st\u0061rs":-1'), ('latestAttempt', '"latestAttempt":null')]:
            key = f'"{field}":'
            with self.subTest(field=field, extra=extra):
                self.assert_rejected_before_output(path, raw.replace(key, extra + ',' + key, 1))
        bad = json.loads(raw)
        bad['projects']['trend-radar']['observations'][0]['pushedAt'] = '2026-04-31T00:00:00Z'
        self.assert_rejected_before_output(path, json.dumps(bad))
        current = self.root / 'data/metrics.json'
        self.assert_rejected_before_output(current, current.read_text().replace(
            '"stars":', '"visitorId":"injected","stars":', 1))
        registry = self.root / 'data/legacy-projects.json'
        self.assert_rejected_before_output(registry, registry.read_text().replace(
            '"site":', r'"s\u0069te":"https://unapproved.wiki-power.com/","site":', 1))

    def test_duplicate_hosts_stop_current_and_historical_traffic_exports(self):
        for prefix, host in [('', HOST), ('legacy-', 'trends.wiki-power.com')]:
            for kind, name in FILES.items():
                path = self.root / f'data/{prefix}{name}.json'
                current = success(kind)
                current['hosts'] = {host: current['hosts'][HOST]}
                failed = unavailable(kind, [host], FAILED_AT)
                failed['lastSuccessfulObservation'] = current
                for data in (current, failed):
                    with self.subTest(file=path.name, status=data['status']):
                        key = json.dumps(host) + ':'
                        escaped = key.replace('.', r'\u002e', 1)
                        # The valid second occurrence used to hide the malformed first one.
                        head, tail = json.dumps(data).rsplit(key, 1)
                        self.assert_rejected_before_output(path, head + escaped + 'null,' + key + tail)

    def test_legacy_actions_and_per_source_availability(self):
        host = 'trends.wiki-power.com'
        missing = 'zhifou.wiki-power.com'
        for kind, file in FILES.items():
            old = success(kind)
            old['hosts'] = {host: old['hosts'][HOST]}
            failed = unavailable(kind, [host], FAILED_AT)
            failed['lastSuccessfulObservation'] = old
            (self.root / f'data/legacy-{file}.json').write_text(json.dumps(failed))
        home = self.build()
        archive = home.split('id="legacy"', 1)[1].split('</section>', 1)[0]
        search = json.loads((self.root / 'data/search.json').read_text())
        latest = next(o for o in reversed(search['observations']) if o['status'] == 'reported')
        self.assertIn('ai-lab.wiki-power.com', latest['scope'])
        count = len(latest['scope']) - 1
        self.assertIn(f'最近一次有数据的 Google 组合报告覆盖 {count} 个新实验域名和 AI Lab，不含历史应用。', archive)
        self.assertNotIn('34567', archive)
        self.assertNotIn('98765', archive)
        self.assertEqual(archive.count('上次成功'), 2)
        for row in json.loads((self.public / 'data.json').read_text())['legacyProjects']:
            card = archive.split(f'data-legacy="{row["id"]}"', 1)[1].split('</article>', 1)[0]
            self.assertEqual(card.count('RUM 不可用'), int(bool(row['site'])))
            self.assertEqual(card.count('24h Edge 不可用'), int(bool(row['site'])))
            labels = [link['label'] for link in row['links']]
            if row['site']:
                labels.append('打开项目')
            if row['repository']:
                labels.append('GitHub')
                self.assertRegex(card, r'<span>Stars <strong>\d+</strong> Forks <strong>\d+</strong></span>')
            for label in labels:
                self.assertIn(f'aria-label="{label} · {row["name"]}"', card)

        # No group, an omitted host and a sampled zero have different meanings.
        fresh = success('edge')
        fresh['hosts'] = {host: fresh['hosts'][HOST], missing: fresh['hosts']['job-radar.wiki-power.com']}
        (self.root / 'data/legacy-edge-traffic.json').write_text(json.dumps(fresh))
        archive = self.build().split('id="legacy"', 1)[1].split('</section>', 1)[0]
        self.assertIn('24h Edge 访问 <strong>≈0</strong> HTML <strong>≈98765</strong>', archive)
        self.assertEqual(archive.count('24h Edge 暂无观测'), 1)
        self.assertEqual(archive.count('24h Edge 未知'), 9)
        self.assertEqual(archive.count('RUM 不可用'), 11)

    def test_expanded_scope_has_no_measurements(self):
        path = self.root / 'data/search.json'
        search = json.loads(path.read_text())
        host = 'creator-brief.wiki-power.com'
        first = next(i for i, o in enumerate(search['observations']) if host in o['scope'])
        search['observations'] = search['observations'][:first + 1]
        path.write_text(json.dumps(search))
        home = self.build()
        data = json.loads((self.public / 'data.json').read_text())
        *history, attempt = data['search']['observations']
        self.assertEqual([len(o['scope']) for o in history[:4]], [8, 9, 9, 9])
        self.assertTrue(all(host not in o['scope'] for o in history))
        self.assertEqual((attempt['status'], attempt['reports']), ('unavailable', []))
        self.assertEqual(set(attempt['scope']), {urlsplit(p['site']).hostname for p in data['projects']}
                         | {'ai-lab.wiki-power.com'})
        self.assertIn('拟统计范围共 10 个域名，含 9 款工具和 AI Lab', home)
        english = (self.public / 'en/index.html').read_text()
        self.assertIn('Current report unavailable. Recorded scope only, 9 tools and AI Lab', english)
        self.assertIn('Historical report, 8 tools and AI Lab', english)
        self.assertIn('最近一次有数据的 Google 组合报告覆盖 8 个新实验域名', home)
        self.assertNotIn('class="compact search-report"', home)
        self.assertEqual(len(data['legacyProjects']), 15)
        self.assertEqual(data['directories'], self.directories)

    def test_new_browser_project_before_first_refresh(self):
        row = self.metrics['projects']['creator-brief']
        row.update(latestAttempt=dict(status='unavailable', observedAt=None, reason='Awaiting first refresh'),
                   observations=[])
        for kind, name in FILES.items():
            (self.root / f'data/{name}.json').write_text(json.dumps(success(kind)))
        home = self.build()
        self.assertIn('8 / 9 个仓库', home)
        self.assertIn('1 个仓库待首次采集，合计不可用', home)
        self.assertIn('Stars 合计</dt><dd>不可用', home)
        detail = (self.public / 'projects/creator-brief/index.html').read_text()
        self.assertIn('待首次采集', detail)
        self.assertIn('当前指标不可用', detail)
        self.assertIn('colspan="4">不可用', detail)
        self.assertIn('colspan="2">不可用', detail)
        self.assertIn('src="/assets/creator-brief.webp"', detail)
        self.assertNotRegex(detail, r'读取失败|待核验|/releases/|本地 CLI|安装 MCP|下载')
        data = json.loads((self.public / 'data.json').read_text())
        self.assertEqual(data['metrics'], self.metrics)
        self.assertEqual(data['projects'][0]['index'], '09')
        self.assertEqual(data['projects'][0]['id'], 'creator-brief')
