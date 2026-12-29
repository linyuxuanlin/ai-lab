#!/usr/bin/env python3
"""Collect aggregate counts from explicitly permitted public research feeds."""
import argparse, json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
ROOT=Path(__file__).resolve().parents[1]
FILE=ROOT/'data/directories.json'
ALLOWED={'opportunity':'https://opportunity.wiki-power.com/data.json'}

def record_count(data):
    if not isinstance(data,list) or any(not isinstance(x,dict) or not isinstance(x.get('id'),str) or not x['id'] for x in data):
        raise ValueError('Unexpected public directory schema')
    ids={x['id'] for x in data}
    if len(ids)!=len(data):
        raise ValueError('Duplicate public directory IDs')
    return len(ids)

def refresh(items, fetch, now):
    for item in items:
        try:
            if ALLOWED.get(item['id'])!=item['source']:
                raise ValueError('Directory not allowlisted')
            count=record_count(fetch(item['source']))
            item['coverage']={'recordCount':count,'observedAt':now,'status':'ok'}
        except Exception as exc:
            item['coverage']={**item.get('coverage',{}),'status':'unavailable','lastAttemptAt':now}
            print(item['id']+': unavailable ('+type(exc).__name__+')')
    return items

def fetch(url):
    with urlopen(Request(url,headers={'User-Agent':'AI-Lab-public-directory-collector/1.0','Cache-Control':'no-cache'}),timeout=20) as response:
        if response.geturl()!=url:
            raise ValueError('Unexpected redirect')
        return json.load(response)

def main():
    now=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
    items=refresh(json.loads(FILE.read_text()),fetch,now)
    tmp=FILE.with_suffix('.tmp')
    tmp.write_text(json.dumps(items,ensure_ascii=False,indent=2)+'\n')
    tmp.replace(FILE)
    return int(any(x['coverage']['status']!='ok' for x in items))

if __name__=='__main__':
    raise SystemExit(main())
