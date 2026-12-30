#!/usr/bin/env python3
"""Read Cloudflare RUM aggregate browser measurements for allowlisted project hosts.
Never store raw referrer hosts, visitors, credentials, URLs, or IPs in public data.
"""
import argparse, json, os, re
from cloudflare_read import AnalyticsReader, ReadFailure, diagnose
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from refresh import atomic_write, validate_projects, timestamp
from traffic_snapshot import (CATEGORIES, HISTORY_DAYS, RUM, check_counts, check_sample,
                              previous_success, rum_day, rum_start, unavailable, utc_window)
ROOT=Path(__file__).resolve().parents[1]
SOURCE, SCOPE = RUM['source'], RUM['scope']
QUERY='''query($account: string!, $filter: AccountRumPageloadEventsAdaptiveGroupsFilter_InputObject!) {viewer {accounts(filter:{accountTag:$account}) {rumPageloadEventsAdaptiveGroups(limit:5000,filter:$filter,orderBy:[count_DESC]) { count avg { sampleInterval } sum { visits } dimensions {requestHost refererHost date} }}}}'''

def bucket(ref, host):
    ref=ref.lower().strip('.')
    if not ref:return 'direct'
    if ref==host or ref.endswith('.wiki-power.com') or ref=='wiki-power.com':return 'internal'
    if any(ref==x or ref.endswith('.'+x) for x in ('chatgpt.com','claude.ai','perplexity.ai','gemini.google.com','copilot.microsoft.com','poe.com','deepseek.com')):return 'ai'
    if re.search(r'(^|\.)google\.[a-z.]+$',ref) or any(ref==x or ref.endswith('.'+x) for x in ('bing.com','baidu.com','duckduckgo.com','yahoo.com','sogou.com','yandex.com')):return 'search'
    if any(ref==x or ref.endswith('.'+x) for x in ('x.com','twitter.com','reddit.com','facebook.com','linkedin.com','xiaohongshu.com','bilibili.com','weibo.com','t.co','weixin.qq.com')):return 'social'
    return 'other'

def sample_interval(row):
    value=row.get('avg',{}).get('sampleInterval')
    if value is None:return None
    check_sample(value)
    return value

def normalize(rows, hosts, start, end, observed_at):
    if not isinstance(rows,list) or len(rows)>=5000:raise ValueError('incomplete or invalid aggregation')
    begin,finish=utc_window(start,end)
    seen=set()
    result={host:{'status':'no-observations','pageviews':None,'visits':None,'referrals':None,'daily':[]} for host in hosts}
    for row in rows:
        d=row['dimensions']; h=d['requestHost']; date=d['date']; count=row['count']; visits=row['sum']['visits']
        rum_day(date,begin,finish)
        ref=d['refererHost']
        if ref is not None and not isinstance(ref,str):raise ValueError('invalid referrer')
        # Check the query dimensions before collapsing distinct referrers into buckets.
        group=(h,ref or '',date)
        check_counts(visits,count)
        if h not in result or group in seen:
            raise ValueError('invalid or repeated measurement')
        seen.add(group)
        r=result[h]
        interval=sample_interval(row)
        if r['status']=='no-observations':r.update(status='observed',pageviews=0,visits=0,referrals={c:0 for c in CATEGORIES},daily=[])
        if interval is not None:r['sampleIntervalMax']=max(r.get('sampleIntervalMax',1),interval)
        r['pageviews']+=count;r['visits']+=visits;r['referrals'][bucket(ref or '',h)]+=visits
        point=next((x for x in r['daily'] if x['date']==date),None)
        if point is None:point={'date':date,'pageviews':0,'visits':0};r['daily'].append(point)
        if interval is not None:point['sampleIntervalMax']=max(point.get('sampleIntervalMax',1),interval)
        point['pageviews']+=count;point['visits']+=visits
    for r in result.values():r['daily'].sort(key=lambda x:x['date'])
    return dict(RUM,schemaVersion=1,observedAt=observed_at,windowStart=start,windowEnd=end,hosts=result)

def fetch(account,reader,hosts,start,end):
    payload={'query':QUERY,'variables':{'account':account,'filter':{'datetime_geq':start,'datetime_lt':end,'requestHost_in':hosts,'bot':0}}}
    data=reader.read('graphql',payload)
    accounts=data['data']['viewer']['accounts']
    if not isinstance(accounts,list):raise ReadFailure('invalid-data')
    if len(accounts)!=1:raise ReadFailure('account-unavailable')
    rows=accounts[0]['rumPageloadEventsAdaptiveGroups']
    # Validate before requesting any further windows, including a sampled response.
    normalize(rows,hosts,start,end,end)
    return rows

def fetch_with_precision(account,token,hosts,start,end):
    reader=AnalyticsReader('RUM',token)
    rows=fetch(account,reader,hosts,start,end)
    if not any((sample_interval(row) or 1)>1 for row in rows):return rows
    # Adaptive sampling can miss very small sites. Shorter windows typically
    # reduce it; keep exact time bounds and report any residual sampling.
    begin,finish=utc_window(start,end)
    # Sequential reads stop on the first failure and share the initial retry budget.
    daily=[]
    while begin<finish:
        stop=min(finish,(begin+timedelta(days=1)).replace(hour=0,minute=0,second=0,microsecond=0))
        daily.extend(fetch(account,reader,hosts,begin.isoformat().replace('+00:00','Z'),stop.isoformat().replace('+00:00','Z')))
        if len(daily)>=5000:raise ValueError('incomplete aggregation')
        begin=stop
    return daily

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--account-id',default=os.environ.get('CLOUDFLARE_ACCOUNT_ID'));ap.add_argument('--wrangler-oauth',action='store_true',help='Use existing local Wrangler login without copying credentials');args=ap.parse_args()
    token=os.environ.get('CLOUDFLARE_API_TOKEN')
    if args.wrangler_oauth and not token:
        config=Path.home()/'Library/Preferences/.wrangler/config/default.toml'
        match=re.search(r'^oauth_token\s*=\s*"([^"\n]+)"',config.read_text(),re.M);token=match.group(1) if match else None
    if not token or not args.account_id:raise SystemExit('Cloudflare read authentication required')
    projects=validate_projects(json.loads((ROOT/'data/projects.json').read_text()))
    hosts=sorted(set([urlsplit(p['site']).hostname for p in projects]+['ai-lab.wiki-power.com','opportunity.wiki-power.com']))
    if any(not re.fullmatch(r'[a-z0-9-]+\.wiki-power\.com',h) for h in hosts):raise SystemExit('Unexpected hostname')
    now=datetime.now(timezone.utc).replace(second=0,microsecond=0);start=rum_start(now)
    # Retain chronological observations as returned; no extrapolation or fabricated zero for missing hosts.
    ts=lambda x:x.isoformat(timespec='seconds').replace('+00:00','Z')
    path=ROOT/'data/traffic.json'
    try:
        result=normalize(fetch_with_precision(args.account_id,token,hosts,ts(start),ts(now)),hosts,ts(start),ts(now),timestamp());result['status']='ok'
        old=previous_success(path,'rum',hosts,result['observedAt']) or {}
        today=now.date().isoformat(); cutoff=(now.date()-timedelta(days=HISTORY_DAYS)).isoformat()
        for h,r in result['hosts'].items():
            previous=old.get('hosts',{}).get(h,{})
            history={x['date']:x for x in previous.get('history',[]) if cutoff<=x['date']<today}
            # The current query starts at UTC midnight; exclude its current partial day from history.
            history.update({x['date']:x for x in r['daily'] if x['date']<today})
            r['history']=sorted(history.values(),key=lambda x:x['date'])
    except (ReadFailure,ValueError,KeyError,TypeError,AttributeError,OverflowError) as exc:
        diagnose('RUM',exc)
        result=unavailable('rum',hosts,timestamp())
        old=previous_success(path,'rum',hosts,result['observedAt'])
        if old:result['lastSuccessfulObservation']=old
    atomic_write(path,result)
    for h,r in result['hosts'].items(): print(h,r['status'],r['visits'],r['pageviews'])
    return 0 if result['status']=='ok' else 1
if __name__=='__main__':raise SystemExit(main())
