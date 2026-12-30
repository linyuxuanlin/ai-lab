#!/usr/bin/env python3
"""Read Cloudflare RUM aggregate browser measurements for allowlisted project hosts.
Never store raw referrer hosts, visitors, credentials, URLs, or IPs in public data.
"""
import argparse, json, os, re, math
from cloudflare_read import AnalyticsReader, ReadFailure, diagnose
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from refresh import atomic_write, validate_projects, SH, timestamp
ROOT=Path(__file__).resolve().parents[1]
SOURCE='https://developers.cloudflare.com/web-analytics/data-metrics/high-level-metrics/'
SCOPE='RUM page loads and visits; adaptive sampling may estimate counts and miss rare observations. Not unique humans; owner and QA may be included'
CATEGORIES=('direct','search','ai','social','internal','other')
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
    if type(value) not in (int,float) or not math.isfinite(value) or value<1:raise ValueError('invalid sample interval')
    return value

def normalize(rows, hosts, start, end, observed_at):
    if not isinstance(rows,list) or len(rows)>=5000:raise ValueError('incomplete or invalid aggregation')
    result={host:{'status':'no-observations','pageviews':None,'visits':None,'referrals':None,'daily':[]} for host in hosts}
    for row in rows:
        d=row['dimensions']; h=d['requestHost']; date=d['date']; count=row['count']; visits=row['sum']['visits']
        if h not in result or type(count) is not int or count<0 or type(visits) is not int or visits<0 or visits>count or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date):raise ValueError('invalid measurement')
        r=result[h]
        interval=sample_interval(row)
        if r['status']=='no-observations':r.update(status='observed',pageviews=0,visits=0,referrals={c:0 for c in CATEGORIES},daily=[])
        if interval is not None:r['sampleIntervalMax']=max(r.get('sampleIntervalMax',1),interval)
        r['pageviews']+=count;r['visits']+=visits;r['referrals'][bucket(d['refererHost'] or '',h)]+=visits
        point=next((x for x in r['daily'] if x['date']==date),None)
        if point is None:point={'date':date,'pageviews':0,'visits':0};r['daily'].append(point)
        if interval is not None:point['sampleIntervalMax']=max(point.get('sampleIntervalMax',1),interval)
        point['pageviews']+=count;point['visits']+=visits
    for r in result.values():r['daily'].sort(key=lambda x:x['date'])
    return {'schemaVersion':1,'source':SOURCE,'observedAt':observed_at,'windowStart':start,'windowEnd':end,'dailyTimeZone':'UTC','botFilter':'Cloudflare bot=0','scope':SCOPE,'hosts':result}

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
    begin=datetime.fromisoformat(start.replace('Z','+00:00'));finish=datetime.fromisoformat(end.replace('Z','+00:00'))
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
    now=datetime.now(timezone.utc).replace(second=0,microsecond=0);start=(now-timedelta(days=7)).replace(hour=0,minute=0)
    # Retain chronological observations as returned; no extrapolation or fabricated zero for missing hosts.
    ts=lambda x:x.isoformat(timespec='seconds').replace('+00:00','Z')
    path=ROOT/'data/traffic.json'
    try:
        result=normalize(fetch_with_precision(args.account_id,token,hosts,ts(start),ts(now)),hosts,ts(start),ts(now),timestamp());result['status']='ok'
        old=json.loads(path.read_text()) if path.exists() else {}
        old=old if old.get('status')=='ok' else old.get('lastSuccessfulObservation',{})
        today=now.date().isoformat(); cutoff=(now.date()-timedelta(days=90)).isoformat()
        for h,r in result['hosts'].items():
            previous=old.get('hosts',{}).get(h,{})
            history={x['date']:x for x in previous.get('history',[]) if cutoff<=x['date']<today}
            # The current query starts at UTC midnight; exclude its current partial day from history.
            history.update({x['date']:x for x in r['daily'] if x['date']<today})
            r['history']=sorted(history.values(),key=lambda x:x['date'])
    except (ReadFailure,ValueError,KeyError,TypeError,AttributeError,OverflowError) as exc:
        diagnose('RUM',exc)
        old=json.loads(path.read_text()) if path.exists() else {}
        result={'schemaVersion':1,'source':SOURCE,'status':'unavailable','observedAt':timestamp(),'windowStart':None,'windowEnd':None,'dailyTimeZone':'UTC','botFilter':'Cloudflare bot=0','scope':SCOPE,'hosts':{h:{'status':'unavailable','pageviews':None,'visits':None,'referrals':None,'daily':[]} for h in hosts}}
        if old.get('status')=='ok':result['lastSuccessfulObservation']=old
        elif old.get('lastSuccessfulObservation'):result['lastSuccessfulObservation']=old['lastSuccessfulObservation']
    atomic_write(path,result)
    for h,r in result['hosts'].items(): print(h,r['status'],r['visits'],r['pageviews'])
    return 0 if result['status']=='ok' else 1
if __name__=='__main__':raise SystemExit(main())
