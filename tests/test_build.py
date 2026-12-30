"""Offline checks of prerendered pages. Build fixtures only in a temporary repo subdirectory."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
DOMAIN = 'https://ai-lab.wiki-power.com'


class BuildTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for name in ('data', 'src', 'scripts'):
            shutil.copytree(ROOT / name, self.root / name, ignore=shutil.ignore_patterns('__pycache__'))
        self.public = self.root / 'public'
        self.metrics = json.loads((self.root / 'data/metrics.json').read_text())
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
        paths = ['/', '/methodology/'] + [f'/projects/{p["id"]}/' for p in data['projects']]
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
            self.assertIn(f'href="{p["site"]}"', home)
            self.assertIn(f'href="{p["repository"]}"', home)
        archive = data['directories'][0]
        self.assertEqual(archive['siteIndexing'], 'noindex')
        self.assertIn(f'href="{archive["site"]}" rel="nofollow"', home)
        self.assertNotIn(archive['site'], home.split('id="research"')[0])
        if archive['coverage']['status'] == 'ok':
            self.assertIn(f'<strong>{archive["coverage"]["recordCount"]}</strong>', home)

    def test_newest_projects_first(self):
        path=self.root/'data/projects.json'
        items=json.loads(path.read_text())
        # Deliberately rotate the manifest so display order does not rely on append order.
        path.write_text(json.dumps(items[1:]+items[:1]))
        home=self.build()
        expected=[p['id'] for p in sorted(items,key=lambda p:(p['launch'],int(p['index'])),reverse=True)]
        self.assertEqual(re.findall(r'data-project="([^"]+)"',home),expected)
        self.assertEqual([p['id'] for p in json.loads((self.public/'data.json').read_text())['projects']],expected)
        self.assertIn('最新上线优先',home)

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
            point = project['observations'][0]
            point.update(stars=0, forks=0, openIssuesAndPullRequests=3, releases=4, watchers=5)
            project['observations'] = [point]
            project['latestAttempt'] = {'status': 'ok', 'observedAt': point['observedAt']}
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

    def test_unavailable_never_displays_stale_counts_as_current(self):
        self.first['observations'][-1]['stars'] = 719
        self.first['latestAttempt'] = {'status': 'unavailable', 'observedAt': '2026-12-30T00:00:00Z'}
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
        self.assertEqual(len(obs['reports']),4)
        self.assertTrue(all(r['impressions'] >= 0 and r['clicks'] >= 0 for r in obs['reports']))

    def test_differences_use_only_exact_dates(self):
        def observation(day, stars):
            return dict(self.first['observations'][0], date=day, observedAt=day+'T01:00:00Z', stars=stars)
        history = [observation('2027-01-01', 2), observation('2027-01-24', 6),
                   observation('2027-01-25', 10), observation('2027-01-31', 4)]
        self.first['observations'] = history
        self.first['latestAttempt'] = {'status': 'ok', 'observedAt': history[-1]['observedAt']}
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
        rows = [data['traffic']['hosts'][h] for h in hosts if data['traffic']['hosts'][h]['status']=='observed']
        if rows:
            prefix = '≈' if any(r.get('sampleIntervalMax', 1)>1 for r in rows) else ''
            for label,key in [('访问次数','visits'),('页面浏览','pageviews')]:
                self.assertIn(f'{label}</dt><dd>{prefix}{sum(r[key] for r in rows)}</dd>', home)
        for project,host in zip(data['projects'],hosts):
            detail = (self.public/f'projects/{project["id"]}/index.html').read_text()
            self.assertNotIn('Cloudflare Web Analytics 的 Visits', detail)
            row = edge['hosts'][host]
            if row['status']=='observed':
                prefix = '≈' if row['sampleIntervalMax']>1 else ''
                self.assertIn(f'<td>{prefix}{row["edgeVisits"]}</td><td>{prefix}{row["htmlResponses"]}</td>', detail)

    def edge_success_fixture(self, path):
        # Exercise success and malformed-success cases even when the real collector
        # is temporarily unavailable. Keep the real snapshot in other tests.
        data = json.loads(path.read_text())
        data.pop('lastSuccessfulObservation', None)
        data.update(status='ok', observedAt='2026-12-29T16:54:00Z',
                    windowStart='2026-12-28T16:53:00Z', windowEnd='2026-12-29T16:53:00Z')
        data['hosts'] = {h: dict(status='observed', edgeVisits=2, htmlResponses=3,
                                sampleIntervalMax=1) for h in data['hosts']}
        return data

    def test_rum_stale_snapshot_only_displays_in_labeled_fallback(self):
        path=self.root/'data/traffic.json';prev=json.loads(path.read_text())
        prev=prev if prev['status']=='ok' else prev['lastSuccessfulObservation']
        prev['hosts']['inkbook.wiki-power.com'].update(status='observed',visits=23456,pageviews=34567,
            referrals={'direct':23456,'search':0,'ai':0,'social':0,'internal':0,'other':0},sampleIntervalMax=1)
        failed=dict(prev,status='unavailable',windowStart=None,windowEnd=None,lastSuccessfulObservation=prev,
            hosts={h:dict(status='unavailable',visits=None,pageviews=None,referrals=None,daily=[]) for h in prev['hosts']})
        path.write_text(json.dumps(failed));home=self.build()
        self.assertIn('历史数据 · 非当前',home)
        self.assertNotIn('34567',home.split('class="stale-observation"',1)[0])
        self.assertIn('34567',home.split('class="stale-observation"',1)[1])
        detail=(self.public/'projects/inkbook/index.html').read_text()
        self.assertIn('34567',detail.split('class="stale-observation"',1)[1])
        failed.pop('lastSuccessfulObservation')
        path.write_text(json.dumps(failed))
        home=self.build();self.assertNotIn('34567',home)
        self.assertNotIn('class="stale-observation"',home)

    def test_edge_missing_sampled_zero_and_stale(self):
        path = self.root/'data/edge-traffic.json'
        data = self.edge_success_fixture(path)
        data['hosts']['job-radar.wiki-power.com'].update(status='no-observations', edgeVisits=None, htmlResponses=None, sampleIntervalMax=None)
        data['hosts']['inkbook.wiki-power.com'].update(status='observed', edgeVisits=0, htmlResponses=98765, sampleIntervalMax=1.01)
        path.write_text(json.dumps(data))
        home = self.build()
        table = home.split('class="compact edge-table"', 1)[1].split('</table>', 1)[0]
        self.assertIn('colspan="2">暂无观测', table)
        self.assertIn('<td>≈0</td><td>≈98765</td>', table)
        failed = dict(data, status='unavailable', windowStart=None, windowEnd=None, lastSuccessfulObservation=data,
                      hosts={h:dict(status='unavailable',edgeVisits=None,htmlResponses=None,sampleIntervalMax=None) for h in data['hosts']})
        path.write_text(json.dumps(failed))
        home = self.build()
        self.assertIn('读取不可用，上次成功', home)
        self.assertIn('colspan="2">不可用', home)
        self.assertNotIn('98765', home.split('class="stale-observation"',1)[0])
        self.assertIn('98765', home.split('class="stale-observation"',1)[1])
        detail=(self.public/'projects/inkbook/index.html').read_text()
        self.assertIn('历史数据 · 非当前', detail)
        self.assertIn('98765', detail.split('class="stale-observation"',1)[1])

    def test_edge_rejects_unexpected_exports_before_build(self):
        path = self.root/'data/edge-traffic.json'
        data = self.edge_success_fixture(path)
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
        data = json.loads(path.read_text())
        data.update(status='ok', windowStart='2026-12-22T00:00:00Z',windowEnd='2026-12-29T16:53:00Z')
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
        obs = data['observations'][-1]
        host = 'job-radar.wiki-power.com'
        obs['scope'] = [h for h in obs['scope'] if h!=host]
        path.write_text(json.dumps(data))
        home = self.build()
        self.assertIn('未含 Job Radar',home)
        for report in obs['reports']:
            for key in ('startDate','endDate'):
                self.assertIn(f'<time datetime="{report[key]}">',home)
        obs['scope'].append(host)
        path.write_text(json.dumps(data))
        self.assertNotIn('未含 Job Radar',self.build())
