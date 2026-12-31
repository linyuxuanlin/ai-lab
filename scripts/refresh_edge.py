#!/usr/bin/env python3
"""Read aggregate HTML request counts for the permitted public zone+hosts. No client IDs/paths."""
import argparse, json, os, re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit
from cloudflare_read import AnalyticsReader, ReadFailure, diagnose, read_token
from refresh import atomic_write, validate_projects, timestamp
from legacy_catalog import site_hosts
from traffic_snapshot import EDGE, check_counts, check_sample, previous_success, unavailable
ROOT=Path(__file__).resolve().parents[1]
SOURCE, SCOPE = EDGE['source'], EDGE['scope']
ZONE='wiki-power.com'
QUERY='''query($zone:string!, $filter: ZoneHttpRequestsAdaptiveGroupsFilter_InputObject!) {viewer {zones(filter:{zoneTag:$zone}) {httpRequestsAdaptiveGroups(limit:100,filter:$filter,orderBy:[count_DESC]) {count avg {sampleInterval} sum {visits} dimensions {clientRequestHTTPHost edgeResponseContentTypeName}}}}}'''
def normalize(rows,hosts,start,end,at):
    if not isinstance(rows,list) or len(rows)>=100:raise ValueError('incomplete edge aggregation')
    data={h:{'status':'no-observations','htmlResponses':None,'edgeVisits':None,'sampleIntervalMax':None} for h in hosts}
    seen=set()
    for row in rows:
        d=row['dimensions']; h=d['clientRequestHTTPHost'];count=row['count'];visits=row['sum']['visits'];sample=row.get('avg',{}).get('sampleInterval')
        if h not in data or h in seen or d['edgeResponseContentTypeName']!='html':raise ValueError('invalid edge aggregate')
        check_counts(visits,count)
        check_sample(sample)
        seen.add(h);data[h]={'status':'observed','htmlResponses':count,'edgeVisits':visits,'sampleIntervalMax':sample}
    return dict(EDGE,schemaVersion=1,status='ok',observedAt=at,windowStart=start,windowEnd=end,hosts=data)
def collect(token, account, hosts, start,end):
    reader=AnalyticsReader('Edge',token)
    z=reader.read('zones?name=wiki-power.com')
    if z.get('success') is not True or not isinstance(z.get('result'),list):
        raise ReadFailure('invalid-data')
    matching=[x for x in z['result'] if x.get('name')==ZONE and x.get('account',{}).get('id')==account]
    if len(matching)!=1:raise ReadFailure('zone-unavailable')
    if not isinstance(matching[0].get('id'),str) or not matching[0]['id']:raise ReadFailure('invalid-data')
    r=reader.read('graphql',{'query':QUERY,'variables':{'zone':matching[0]['id'],'filter':{'datetime_geq':start,'datetime_lt':end,'requestSource':'eyeball','clientRequestHTTPHost_in':hosts,'edgeResponseContentTypeName':'html','edgeResponseStatus':200}}})
    zones=r['data']['viewer']['zones']
    if not isinstance(zones,list):raise ReadFailure('invalid-data')
    if len(zones)!=1:raise ReadFailure('zone-unavailable')
    return zones[0]['httpRequestsAdaptiveGroups']
def main():
    p=argparse.ArgumentParser();p.add_argument('--account-id',default=os.environ.get('CLOUDFLARE_ACCOUNT_ID'));p.add_argument('--wrangler-oauth',action='store_true');p.add_argument('--legacy',action='store_true',help='Historical public sites only; separate sampling window');args=p.parse_args()
    if not args.account_id:raise SystemExit('Cloudflare account required')
    hosts=sorted(site_hosts(ROOT) if args.legacy else {urlsplit(x['site']).hostname for x in validate_projects(json.loads((ROOT/'data/projects.json').read_text()))}|{'ai-lab.wiki-power.com','opportunity.wiki-power.com'})
    if any(not re.fullmatch(r'[a-z0-9-]+\.wiki-power\.com',h) for h in hosts):raise SystemExit('Unexpected hostname')
    finish=datetime.now(timezone.utc).replace(second=0,microsecond=0);begin=finish-timedelta(days=1)
    ts=lambda x:x.isoformat(timespec='seconds').replace('+00:00','Z');path=ROOT/('data/legacy-edge-traffic.json' if args.legacy else 'data/edge-traffic.json')
    try:
        token=read_token(args.wrangler_oauth)
        result=normalize(collect(token,args.account_id,hosts,ts(begin),ts(finish)),hosts,ts(begin),ts(finish),timestamp())
    except (ReadFailure,ValueError,KeyError,TypeError,AttributeError,OverflowError) as exc:
        diagnose('Edge',exc)
        result=unavailable('edge',hosts,timestamp())
        old=previous_success(path,'edge',hosts,result['observedAt'])
        if old:result['lastSuccessfulObservation']=old
    atomic_write(path,result)
    for h,r in result['hosts'].items():print(h,r['status'],r['htmlResponses'],r['edgeVisits'],r['sampleIntervalMax'])
    return int(result['status']!='ok')
if __name__=='__main__':raise SystemExit(main())
