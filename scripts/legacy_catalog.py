"""Curated already-public historical projects, isolated from new experiment counts."""
import json,re
from pathlib import Path
from datetime import datetime
from urllib.parse import urlsplit
ROOT=Path(__file__).resolve().parents[1]
FIELDS={'id','name','category','year','status','site','repository','summary','limitations','verifiedAt','links'}
def public_web(value):
    if not isinstance(value,str):return False
    x=urlsplit(value)
    return (x.scheme=='https' and re.fullmatch(r'[a-z0-9-]+\.wiki-power\.com',x.netloc)
            and not x.query and not x.fragment and x.path.startswith('/') and not any(p in ('.','..') for p in x.path.split('/')))
def load_legacy(root=ROOT):
    rows=json.loads((root/'data/legacy-projects.json').read_text())
    ids=set(); sites=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!=FIELDS:raise ValueError('legacy fields')
        if not re.fullmatch(r'[a-z0-9-]+',r['id']) or r['id'] in ids:raise ValueError('legacy id')
        ids.add(r['id'])
        if r['status'] not in ('public-entry','early-access','source-only'):raise ValueError('legacy status')
        if type(r['year']) is not int or not 2000<=r['year']<=datetime.now().year:raise ValueError('legacy year')
        if r['status']=='source-only':
            if r['site'] is not None or r['repository'] is None:raise ValueError('source-only link')
        elif not public_web(r['site']) or r['site'] in sites:raise ValueError('legacy public site')
        if r['site']:sites.add(r['site'])
        if r['repository'] is not None and not re.fullmatch(r'https://github\.com/linyuxuanlin/[\w.-]+',r['repository']):raise ValueError('legacy repository')
        if not all(isinstance(r[k],str) and 0<len(r[k])<=500 for k in ('name','category','summary','limitations')):raise ValueError('legacy text')
        if not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ',r['verifiedAt']):raise ValueError('legacy timestamp')
        datetime.fromisoformat(r["verifiedAt"].replace("Z","+00:00"))
        if not isinstance(r['links'],list) or any(not isinstance(x,dict) or set(x)!={'label','url'} or not isinstance(x['label'],str) or not public_web(x['url']) for x in r['links']):raise ValueError('legacy links')
    return rows
def site_hosts(root=ROOT):
    return {urlsplit(r['site']).hostname for r in load_legacy(root) if r['site']}
def repo_projects(root=ROOT):
    return [{'id':r['id'],'repo':r['repository'].removeprefix('https://github.com/'),'repository':r['repository']} for r in load_legacy(root) if r['repository']]
