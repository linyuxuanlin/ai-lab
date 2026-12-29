#!/usr/bin/env python3
"""Read aggregate HTML request counts for the permitted public zone+hosts. No client IDs/paths."""
import argparse, json, math, os, re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, ProxyHandler
from refresh import atomic_write, validate_projects, timestamp
ROOT=Path(__file__).resolve().parents[1]
SOURCE='https://developers.cloudflare.com/analytics/graphql-api/migration-guides/graphql-api-analytics/'
SCOPE='HTTP 200 HTML edge responses and referer-based edge visits, requestSource=eyeball. May include bots, crawlers, owner and QA; adaptive sampling may estimate counts and omit rare events. Not unique people, tool usage, RUM, or revenue.'
ZONE='wiki-power.com'
QUERY='''query($zone:string!, $filter: ZoneHttpRequestsAdaptiveGroupsFilter_InputObject!) {viewer {zones(filter:{zoneTag:$zone}) {httpRequestsAdaptiveGroups(limit:100,filter:$filter,orderBy:[count_DESC]) {count avg {sampleInterval} sum {visits} dimensions {clientRequestHTTPHost edgeResponseContentTypeName}}}}}'''
def normalize(rows,hosts,start,end,at):
    if not isinstance(rows,list) or len(rows)>=100:raise ValueError('incomplete edge aggregation')
    data={h:{'status':'no-observations','htmlResponses':None,'edgeVisits':None,'sampleIntervalMax':None} for h in hosts}
    seen=set()
    for row in rows:
        d=row['dimensions']; h=d['clientRequestHTTPHost'];count=row['count'];visits=row['sum']['visits'];sample=row.get('avg',{}).get('sampleInterval')
        if h not in data or h in seen or d['edgeResponseContentTypeName']!='html' or type(count) is not int or type(visits) is not int or not 0<=visits<=count or type(sample) not in (int,float) or not math.isfinite(sample) or sample<1:raise ValueError('invalid edge aggregate')
        seen.add(h);data[h]={'status':'observed','htmlResponses':count,'edgeVisits':visits,'sampleIntervalMax':sample}
    return {'schemaVersion':1,'status':'ok','source':SOURCE,'scope':SCOPE,'observedAt':at,'windowStart':start,'windowEnd':end,'hosts':data}
def collect(token, account, hosts, start,end):
    proxy=os.environ.get('AI_LAB_HTTP_PROXY');opener=build_opener(ProxyHandler({'https':proxy})) if proxy else build_opener()
    headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'}
    def req(url, body=None):
        try:
            with opener.open(Request(url,data=json.dumps(body).encode() if body else None,headers=headers),timeout=25) as r:return json.load(r)
        except Exception:raise RuntimeError('Cloudflare edge request unavailable') from None
    z=req('https://api.cloudflare.com/client/v4/zones?name=wiki-power.com')
    matching=[x for x in z.get('result',[]) if x.get('name')==ZONE and x.get('account',{}).get('id')==account]
    if not z.get('success') or len(matching)!=1:raise RuntimeError('Public zone unavailable')
    r=req('https://api.cloudflare.com/client/v4/graphql',{'query':QUERY,'variables':{'zone':matching[0]['id'],'filter':{'datetime_geq':start,'datetime_lt':end,'requestSource':'eyeball','clientRequestHTTPHost_in':hosts,'edgeResponseContentTypeName':'html','edgeResponseStatus':200}}})
    if r.get('errors'):raise RuntimeError('Edge aggregate query unavailable')
    zones=r['data']['viewer']['zones']
    if len(zones)!=1:raise RuntimeError('Public zone unavailable')
    return zones[0]['httpRequestsAdaptiveGroups']
def main():
    p=argparse.ArgumentParser();p.add_argument('--account-id',default=os.environ.get('CLOUDFLARE_ACCOUNT_ID'));p.add_argument('--wrangler-oauth',action='store_true');args=p.parse_args()
    token=os.environ.get('CLOUDFLARE_API_TOKEN')
    if args.wrangler_oauth and not token:
        cfg=Path.home()/'Library/Preferences/.wrangler/config/default.toml';m=re.search(r'^oauth_token\s*=\s*"([^"\n]+)"',cfg.read_text(),re.M);token=m.group(1) if m else None
    if not token or not args.account_id:raise SystemExit('Cloudflare read authentication required')
    hosts=sorted({urlsplit(x['site']).hostname for x in validate_projects(json.loads((ROOT/'data/projects.json').read_text()))}|{'ai-lab.wiki-power.com','opportunity.wiki-power.com'})
    if any(not re.fullmatch(r'[a-z0-9-]+\.wiki-power\.com',h) for h in hosts):raise SystemExit('Unexpected hostname')
    finish=datetime.now(timezone.utc).replace(second=0,microsecond=0);begin=finish-timedelta(days=1)
    ts=lambda x:x.isoformat(timespec='seconds').replace('+00:00','Z');path=ROOT/'data/edge-traffic.json'
    try:result=normalize(collect(token,args.account_id,hosts,ts(begin),ts(finish)),hosts,ts(begin),ts(finish),timestamp())
    except (RuntimeError,ValueError,KeyError,TypeError):
        old=json.loads(path.read_text()) if path.exists() else {}
        result={'schemaVersion':1,'status':'unavailable','source':SOURCE,'scope':SCOPE,'observedAt':timestamp(),'windowStart':None,'windowEnd':None,'hosts':{h:{'status':'unavailable','htmlResponses':None,'edgeVisits':None,'sampleIntervalMax':None} for h in hosts}}
        if old.get('status')=='ok':result['lastSuccessfulObservation']=old
        elif old.get('lastSuccessfulObservation'):result['lastSuccessfulObservation']=old['lastSuccessfulObservation']
    atomic_write(path,result)
    for h,r in result['hosts'].items():print(h,r['status'],r['htmlResponses'],r['edgeVisits'],r['sampleIntervalMax'])
    return int(result['status']!='ok')
if __name__=='__main__':raise SystemExit(main())
