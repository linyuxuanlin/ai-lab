"""Curated already-public historical projects, isolated from new experiment counts."""
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from public_data import instant, strict_json

ROOT = Path(__file__).resolve().parents[1]
FIELDS = {'id', 'name', 'category', 'year', 'status', 'site', 'repository',
          'summary', 'limitations', 'verifiedAt', 'links'}

# Reviewed public identity, including case-sensitive repo spelling. Only the
# primary subdomain can enter a traffic query. Supplemental links never do.
# id: (name, status, primary subdomain, repository under linyuxuanlin)
APPROVED = {
    'trend-radar': ('趋势雷达 · Trend Radar', 'public-entry', 'trends', 'trend-radar'),
    'zhifou': ('知否', 'public-entry', 'zhifou', None),
    'flashapi': ('FlashAPI', 'early-access', 'flashapi', None),
    'eyewear-guide': ('配镜有方', 'public-entry', 'eyewear-guide', None),
    'curio': ('Curio · 趣闻', 'public-entry', 'curio', 'curio'),
    'traffic-cameras': ('交通探头地图', 'public-entry', 'traffic-cameras', None),
    'sparklog': ('SparkLog', 'public-entry', 'sparklog', 'sparklog'),
    'flowminder': ('FlowMinder', 'source-only', None, 'FlowMinder'),
    'gallery-portfolio': ('Gallery Portfolio', 'public-entry', 'gallery', 'Gallery-Portfolio'),
    'md-taskboard': ('Markdown Taskboard', 'source-only', None, 'vscode-md-taskboard'),
    'tinypng-docker': ('TinyPNG Docker', 'source-only', None, 'tinypng-docker'),
    'auto-i18n': ('Auto-i18n', 'source-only', None, 'Auto-i18n'),
    'abstract-time': ('Abstract Painting About Time', 'public-entry', 'time', 'abstract-painting-about-time'),
    'serial-web': ('Serial on Web', 'public-entry', 'serial', 'Serial_on_Web'),
    'hardware-viewer': ('硬件项目在线查看器', 'public-entry', 'viewer', 'Online_Viewer_for_Hardware_Project'),
}
SUPPLEMENTS = {
    'trend-radar': [{'label': '早期版本', 'url': 'https://radar.wiki-power.com/'}],
    'flashapi': [
        {'label': '成本计算器', 'url': 'https://flashapi.wiki-power.com/calculator/'},
        {'label': '选型指南', 'url': 'https://flashapi.wiki-power.com/guides/low-cost-ai-models-southeast-asia/'},
    ],
}


def load_legacy(root=ROOT):
    rows = strict_json((root / 'data/legacy-projects.json').read_text())
    if not isinstance(rows, list) or len(rows) != len(APPROVED):
        raise ValueError('Incomplete or extended legacy registry')
    ids, hosts, repos = set(), set(), set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != FIELDS:
            raise ValueError('Unexpected legacy fields')
        key = row['id']
        if not isinstance(key, str) or key not in APPROVED or key in ids:
            raise ValueError('Unexpected or duplicate legacy ID')
        ids.add(key)
        name, status, subdomain, slug = APPROVED[key]
        site = f'https://{subdomain}.wiki-power.com/' if subdomain else None
        repo = f'https://github.com/linyuxuanlin/{slug}' if slug else None
        if (row['name'] != name or row['status'] != status or row['site'] != site
                or row['repository'] != repo or row['links'] != SUPPLEMENTS.get(key, [])):
            raise ValueError('Unapproved legacy identity or link')
        if site:
            host = urlsplit(site).hostname
            if host in hosts:
                raise ValueError('Duplicate legacy host')
            hosts.add(host)
        if repo:
            if repo.lower() in repos:
                raise ValueError('Duplicate legacy repository')
            repos.add(repo.lower())
        if type(row['year']) is not int or not 2000 <= row['year'] <= datetime.now().year:
            raise ValueError('Invalid legacy year')
        # These fields also appear as plain copy in llms.txt.
        for field in ('category', 'summary', 'limitations'):
            text = row[field]
            if (not isinstance(text, str) or not 0 < len(text) <= 500
                    or re.search(r'[\x00-\x1f]|://|//|\]\(|<|>', text)):
                raise ValueError('Invalid legacy text')
        instant(row['verifiedAt'])
    return rows


def site_hosts(root=ROOT):
    return {urlsplit(r['site']).hostname for r in load_legacy(root) if r['site']}


def repo_projects(root=ROOT):
    return [{'id': r['id'], 'repo': r['repository'].removeprefix('https://github.com/'),
             'repository': r['repository']} for r in load_legacy(root) if r['repository']]
