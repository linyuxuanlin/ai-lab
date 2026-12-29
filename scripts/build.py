#!/usr/bin/env python3
"""Prerender a public static site solely from curated facts and public observations."""
from pathlib import Path
import json, shutil, html
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from refresh import validate_projects, COUNTERS, SH
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'public'; DOMAIN='https://ai-lab.wiki-power.com'
E=lambda s:html.escape(str(s),quote=True)
# Newest first, preserving stable project numbers as the same-day launch sequence.
# Do not use source push time: maintenance of an existing project must not reorder it.
projects=sorted(
    validate_projects(json.loads((ROOT/'data/projects.json').read_text())),
    key=lambda p: (datetime.fromisoformat(p['launch']), int(p['index'])),
    reverse=True,
)
metrics=json.loads((ROOT/'data/metrics.json').read_text())
assert metrics["schemaVersion"]==1 and set(metrics['projects'])=={p['id'] for p in projects}
directories=json.loads((ROOT/'data/directories.json').read_text())
assert len({d['id'] for d in directories})==len(directories)
for d in directories:
    assert d['type']=='research-directory' and d['status']=='live'
    assert d['siteIndexing']=='noindex'
    assert d['id']=='opportunity' and d['site']=='https://opportunity.wiki-power.com/' and d['source']==d['site']+'data.json'
    assert d['adoption']=={'status':'not-collected','visits':None,'users':None,'revenue':None}
    assert d['coverage']['status'] in ('ok','unavailable')
    if d['coverage']['status']=='ok': assert type(d['coverage']['recordCount']) is int and d['coverage']['recordCount']>=0
def check():
    for p in projects:
        m=metrics['projects'][p['id']]
        assert m['source']=='https://api.github.com/repos/'+p['repo']
        assert m['latestAttempt']['status'] in ('ok','unavailable')
        assert m['adoption']=={"status":"not-collected","visits":None,"users":None,"revenue":None}
        dates=[]
        for o in m['observations']:
            assert all(type(o[k]) is int and o[k]>=0 for k in COUNTERS)
            dates.append(o['date'])
        assert len(dates)==len(set(dates)) and dates==sorted(dates)
        if m['latestAttempt']['status']=='ok':
            assert dates and m['observations'][-1]['observedAt']==m['latestAttempt']['observedAt']
check()
traffic=json.loads((ROOT/'data/traffic.json').read_text()) if (ROOT/'data/traffic.json').exists() else {'status':'unavailable','hosts':{}}
assert traffic['status'] in ('ok','unavailable')
for h,r in traffic['hosts'].items():
    assert h.endswith('.wiki-power.com') and r['status'] in ('observed','no-observations','unavailable')
    if r['status']=='observed':
        assert all(type(r[k]) is int and r[k]>=0 for k in ('visits','pageviews'))
        assert sum(r['referrals'].values())==r['visits']
    else: assert r['visits'] is None and r['pageviews'] is None

search=json.loads((ROOT/'data/search.json').read_text()) if (ROOT/'data/search.json').exists() else {'schemaVersion':1,'observations':[]}
assert search['schemaVersion']==1 and isinstance(search['observations'],list)
allowed_hosts={urlsplit(p['site']).hostname for p in projects}|{'ai-lab.wiki-power.com'}
for obs in search['observations']:
    assert obs['status'] in ('reported','unavailable') and set(obs['scope'])<=allowed_hosts
    assert len(obs['scope'])==len(set(obs['scope'])) and obs['scope']
    for r in obs['reports']:
        assert r['kind'] in ('web','ai') and r['window'] in ('7d','24h')
        assert all(type(r[k]) is int and r[k]>=0 for k in ('clicks','impressions'))
        assert r['startDate']<=r['endDate']
    assert len({(r['kind'],r['window']) for r in obs['reports']})==len(obs['reports'])
def search_section():
    head='<div class="heading history-title"><h2>Google 搜索表现</h2><a class="text-link" href="/methodology/">指标口径 →</a></div>'
    if not search['observations']:return head+'<p class="quiet">尚未采集。</p>'
    obs=search['observations'][-1]
    scope='、'.join(h.removesuffix('.wiki-power.com') for h in obs['scope'])
    note=f'<p class="quiet">仅对 {E(scope)} 共 {len(obs["scope"])} 个公开域名汇总，不代表整个网站域或单个项目。Google 数据延迟，过滤后结果可能不完整；最近24小时可能含尚未结算时段，七天基线也可能早于上线。0 是当次报告显示值，不等于实时没有使用。</p>'
    if obs['status']!='reported':return head+f'<p class="quiet">最近检查 {stamp(obs["observedAt"])}：不可用；历史记录见 JSON。</p>'+note
    rows=''.join(f'<tr role="row"><th role="rowheader" scope="row">{E("网页搜索" if r["kind"]=="web" else "生成式 AI（Beta）")} · {E("7天" if r["window"]=="7d" else "24小时")}</th><td role="cell"><span aria-hidden="true">报告日期</span>{E(r["startDate"])} 至 {E(r["endDate"])}</td><td role="cell"><span aria-hidden="true">展示</span>{r["impressions"]}</td><td role="cell"><span aria-hidden="true">点击</span>{r["clicks"]}</td></tr>' for r in obs['reports'])
    return head+f'<div class="observation"><p>最近核查 {stamp(obs["observedAt"])}（北京时间）</p><small>Google Search Console</small></div><table class="ledger traffic-ledger" role="table" aria-label="Google 搜索组合域名报告"><thead role="rowgroup"><tr role="row"><th scope="col">报告</th><th scope="col">报告日期</th><th scope="col">展示</th><th scope="col">点击</th></tr></thead><tbody role="rowgroup">{rows}</tbody></table>'+note

def current(p):
    hist=metrics['projects'][p['id']]['observations'];return hist[-1] if hist else None
def status(p):
    return metrics['projects'][p['id']]['latestAttempt']['status']
def fmt_time(at):
    return datetime.fromisoformat(at.replace('Z','+00:00')).astimezone(SH).strftime('%Y.%m.%d %H:%M')
def stamp(at):
    return f'<time datetime="{E(at)}">{fmt_time(at)}</time>'
def pushed(p):
    return stamp(current(p)['pushedAt']) if status(p)=='ok' else '不可用'
def last_success(p):
    o=current(p)
    return '上次成功 '+stamp(o['observedAt']) if o else '暂无成功观测'
def date_label(date):return date.replace('-','.')
def delta(p,k,days):
    hist=metrics['projects'][p['id']]['observations']
    if not hist or status(p)!='ok':return '不可用'
    last=hist[-1]; target=datetime.fromisoformat(last['date'])-timedelta(days=days)
    # Exact interval only: do not substitute incomparable shorter periods.
    prior=next((o for o in hist if o['date']==target.date().isoformat()),None)
    if not prior:
        return '基线不足'
    change=last[k]-prior[k]
    return f"{change:+d}" if change else '0'
def href(p):return '/projects/'+p['id']+'/'
def icon():
    return '''<svg aria-hidden="true" viewBox="0 0 32 32" width="26" height="26"><path fill="currentColor" d="M4 4h9v9H4zM19 4h9v9h-9zM4 19h9v9H4z"/><path fill="currentColor" d="M19 19h9v9h-9z" opacity=".32"/><path stroke="currentColor" stroke-width="1.8" d="M16 8v16M8 16h16"/></svg>'''
def layout(title,desc,path,body,schema=None):
    canonical=DOMAIN+path
    graph={"@context":"https://schema.org","@type":"WebSite","name":"Power AI Lab","url":DOMAIN+"/","inLanguage":"zh-CN","description":"公开 AI 辅助产品实验、研究目录及可验证指标。"}
    if schema: graph={"@context":"https://schema.org","@graph":[{k:v for k,v in graph.items() if k!="@context"},schema]}
    schema_json=json.dumps(graph,ensure_ascii=False).replace(chr(60),chr(92)+"u003c")
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>{E(title)} | AI Lab</title><meta name="description" content="{E(desc)}"><link rel="canonical" href="{canonical}"><meta property="og:type" content="website"><meta property="og:title" content="{E(title)} | AI Lab"><meta property="og:description" content="{E(desc)}"><meta property="og:url" content="{canonical}"><link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="stylesheet" href="/style.css"><script type="application/ld+json">{schema_json}</script></head><body>
<a class="skip" href="#main">跳到主要内容</a>
<header class="top"><div class="nav shell">
  <a class="brand" href="/" aria-label="Power AI Lab 首页">{icon()}<span lang="en"><span class="brand-sub">Power </span>AI Lab</span></a>
  <nav aria-label="主导航"><a href="/#experiments">实验</a><a href="/#growth">增长</a><a href="/#research">研究</a><a href="/methodology/"{' aria-current="page"' if path=='/methodology/' else ''}>数据说明</a></nav>
</div></header>
<main id="main" class="shell" tabindex="-1">{body}</main>
<footer class="shell footer"><a class="brand" href="/">{icon()}Power AI Lab</a><div class="footlinks"><a href="/methodology/">数据说明</a><a href="/data.json">公开 JSON</a></div></footer></body></html>'''

def preview(image,alt,caption,width,height,category=''):
    src='/assets/'+E(image)
    return f'''<a class="preview" href="{src}"><figure>
      <span class="art"><img src="{src}" width="{int(width)}" height="{int(height)}" alt="{E(alt)}"></span>
      <figcaption class="caption">{category}<span>{E(caption)} <svg role="img" aria-label="查看原图" width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="8" cy="8" r="6"/><path d="M8 5v6M5 8h6m1.5 4.5L18 18"/></svg></span></figcaption>
    </figure></a>'''

def project_example(p):
    if p['id']=='inkbook':
        return f'''<section class="section example">
          <div class="heading"><h2>转换效果</h2><small>样例 PDF 共 2 页，转换后有 2 个章节、926 个字符</small></div>
          <div class="comparison">
            {preview('inkbook-original.webp','样例 PDF 第一章，原页上的段落、代码和参数表','样例 PDF 原页',502,321)}
            {preview('inkbook-preview.webp','Inkbook 第一章文本预览，段落按窄栏换行，代码保留缩进，参数表显示边框','重排后的 EPUB 文本预览',402,480)}
          </div>
          <p class="quiet">图中为首轮实际样例转换的第一章；新版工作台已重新核验相同样例。转换报告提示，第二页的双栏阅读顺序由程序推断，需要人工核对。</p>
        </section>'''
    if p['id']=='pcbart-reference':
        return f'''<section class="section example">
          <div class="heading"><h2>图稿转 SVG</h2><a class="text-link" href="https://pcbart.wiki-power.com/stencilpro/">打开 PCB Stencil Studio →</a></div>
          {preview('pcbart-stencil.webp','本地工具实际示例，原图与 SVG 轮廓并列，左侧可调尺寸、阈值和参考下限','实际网页示例 · 本地轮廓预览与近似筛查',1168,739)}
        </section>'''
    if p['id']=='cyberegg':
        return f'''<section class="section example">
          <div class="heading"><h2>硬件资源索引</h2><small>2026.12.29 首次上线：20 条资源，16 条规则可查</small></div>
          {preview(p['image'],p['imageAlt'],'真实目录与筛选视图',p['imageWidth'],p['imageHeight'])}
          <p class="quiet">3 条待核实、1 条已结束；数据是当前目录的初始收录量，不是产品用户数或领取成功率。实时状态以 <a href="https://cyberegg.wiki-power.com/">Cyber Egg</a> 为准。</p>
        </section>'''
    return ''

def project_card(p):
    category=f'<span>{E(p["index"])} / {E(p["category"])}</span>'
    return f'''<article class="project" data-project="{E(p['id'])}">
    {preview(p['image'],p['imageAlt'],p['imageCaption'],p['imageWidth'],p['imageHeight'],category)}
    <div class="project-title">
      <h3 lang="en"><a href="{href(p)}">{E(p['name'])}</a></h3><span class="state">已上线</span>
    </div>
    <p class="description">{E(p['description'])}</p>
    <div class="dates"><span>首次上线 <time datetime="{p['launch']}">{date_label(p['launch'])}</time></span>
      <span>源码最近推送 {pushed(p)}</span></div>
    <div class="links">
      <a class="button ink" href="{E(p['site'])}" aria-label="打开工具 {E(p['name'])}">打开工具 <span aria-hidden="true">↗</span></a>
      <a class="text-link" href="{E(p['repository'])}" aria-label="{E(p['name'])} GitHub 源码">GitHub <span aria-hidden="true">↗</span></a>
      <a class="text-link record" href="{href(p)}" aria-label="{E(p['name'])} 项目详情">项目详情 <span aria-hidden="true">→</span></a>
    </div>
    </article>'''

def directory_card(d):
    coverage=d['coverage']
    ok=coverage['status']=='ok'
    observed=coverage.get('observedAt')
    if ok:
        when='截至 '+stamp(observed)
    else:
        when='收录数不可用'+('<br>上次成功 '+stamp(observed) if observed else '')
    return f'''<article class="directory-card">
      <div>
        <div class="project-title"><h3 lang="en">{E(d['name'])}</h3><span class="state">已上线</span></div>
        <p class="lead">{E(d['subtitle'])}</p><p class="description">{E(d['description'])}</p>
      </div>
      <div class="directory-metric">
        <div><strong>{coverage['recordCount'] if ok else '&#8212;'}</strong> 条公开档案</div>
        <small>{when}</small>
      </div>
      <a class="button" href="{E(d['site'])}" rel="nofollow">打开档案 <span aria-hidden="true">↗</span></a>
    </article>'''

COUNTS={'stars':'Stars', 'forks':'Forks', 'openIssuesAndPullRequests':'Issues+PR 合计', 'releases':'Releases', 'watchers':'Watchers'}
PERIODS=(7,30)
observed_days={o['date'] for m in metrics['projects'].values() for o in m['observations']}
first_day=len(observed_days)==1 and all(status(p)=='ok' for p in projects)

def observation_table(history=None):
    # Keep a single set of values and column headers. Repeat just labels visually on narrow screens.
    daily=history is not None
    title='每日成功观测' if daily else 'GitHub 公开指标'
    labels=list(COUNTS.values())
    # A single shared baseline notice replaces identical first-day cells.
    periods=() if daily or first_day else PERIODS
    labels.extend(f'{n} 日 Stars 净变化' for n in periods)
    headers=['日期' if daily else '实验', *labels]
    columns=''.join(f'<th scope="col" role="columnheader">{label}</th>' for label in headers)
    rows=[]
    for item in (reversed(history) if daily else projects):
        if daily:
            heading=f'<time datetime="{item["date"]}">{date_label(item["date"])}</time>'
            values=[item[key] for key in COUNTS]
        else:
            heading=f'<a href="{href(item)}">{E(item["name"])}</a>'
            if status(item)=='ok':
                values=[current(item)[key] for key in COUNTS]+[delta(item,'stars',n) for n in periods]
            else:
                heading+=f'<small>{last_success(item)}</small>'
                values=['不可用']*len(labels)
        cells=''.join(f'<td role="cell"><span aria-hidden="true">{label}</span>{value}</td>'
                      for label,value in zip(labels,values))
        rows.append(f'<tr role="row"><th scope="row" role="rowheader">{heading}</th>{cells}</tr>')
    if not rows:
        return '<p class="quiet">暂无成功观测</p>'
    return f'''<table class="{'history' if daily else 'ledger'}" role="table" aria-label="{title}">
      <thead role="rowgroup"><tr role="row">{columns}</tr></thead>
      <tbody role="rowgroup">{''.join(rows)}</tbody></table>'''

def traffic_window():
    if traffic['status']!='ok':return '当前读取不可用，不显示旧数据为新增长。'
    return '统计时段 '+fmt_time(traffic['windowStart'])+' 至 '+fmt_time(traffic['windowEnd'])+'（北京时间）。'
def traffic_rows(items, daily=False):
    labels=['访问次数','页面浏览','搜索引荐','AI 引荐'] if not daily else ['访问次数','页面浏览']
    rows=[]
    for label,host in items:
        r=traffic['hosts'].get(host,{'status':'unavailable'})
        if daily:
            points={x['date']:x for x in r.get('history',[])};points.update({x['date']:x for x in r.get('daily',[])})
            entries=[(x['date'],[('≈'+str(x[k])) if x.get('sampleIntervalMax',1)>1 else x[k] for k in ('visits','pageviews')]) for x in sorted(points.values(),key=lambda x:x['date'],reverse=True)]
        else:
            values=[r['visits'],r['pageviews'],r['referrals']['search'],r['referrals']['ai']] if r['status']=='observed' else ['暂无观测' if r['status']=='no-observations' else '不可用']*4
            if r.get('sampleIntervalMax',1)>1:values=['≈'+str(v) if type(v) is int else v for v in values]
            entries=[(label,values)]
        for heading,values in entries:
            cells=''.join(f'<td role="cell"><span aria-hidden="true">{E(k)}</span>{E(v)}</td>' for k,v in zip(labels,values))
            rows.append(f'<tr role="row"><th scope="row" role="rowheader">{E(heading)}</th>{cells}</tr>')
    if not rows:return '<p class="quiet">暂无成功观测。</p>'
    headers=''.join(f'<th scope="col" role="columnheader">{E(k)}</th>' for k in (['日期 (UTC)' if daily else '站点']+labels))
    return f'<table class="{"history traffic-daily" if daily else "ledger traffic-ledger"}" role="table" aria-label="网站流量"><thead role="rowgroup"><tr role="row">{headers}</tr></thead><tbody role="rowgroup">{"".join(rows)}</tbody></table>'
def referral_detail(host):
    r=traffic['hosts'].get(host,{})
    if r.get('status')!='observed':return ''
    labels={'direct':'无可见引荐','search':'搜索','ai':'AI','social':'社交','internal':'站群内部','other':'其他'}
    prefix="≈" if r.get("sampleIntervalMax",1)>1 else ""
    return '<dl class="summary">'+''.join(f'<div><dt>{E(k)}</dt><dd>{E(prefix+str(r["referrals"][v]))}</dd></div>' for v,k in labels.items())+'</dl>'
def traffic_note():
    return '<p class="quiet">Cloudflare RUM 的非标记机器人浏览器访问量；≈ 为自适应采样估计，低流量可能漏测或波动；可能包含维护者、测试及未识别自动流量，不是独立用户数或工具完成次数。Google 搜索展示见下方组合域名报告；实际完成使用与收入暂未采集。</p>'
def traffic_section():
    return f'<div class="heading"><h2>网站流量观测</h2><a class="text-link" href="/methodology/">指标口径 <span aria-hidden="true">→</span></a></div><div class="observation"><p>{traffic_window()}</p><small>Cloudflare Web Analytics</small></div>{traffic_rows([(p["name"],urlsplit(p["site"]).hostname) for p in projects]+[("AI Lab","ai-lab.wiki-power.com"),("机会库","opportunity.wiki-power.com")])}{traffic_note()}'

def total(key):
    if not all(status(p)=='ok' for p in projects):
        return '不可用'
    return str(sum(current(p)[key] for p in projects))

def baseline():
    failed=sum(status(p)!='ok' for p in projects)
    if failed:
        return f'{failed} 个仓库读取失败，合计不可用。可在项目页查看历史记录。'
    if first_day:
        return '只有首日记录，基线不足，暂无法计算 7 日和 30 日 Stars 净变化。'
    return f'共记录 {len(observed_days)} 个观测日。缺少对应日期的记录时，净变化显示为“基线不足”。'

def write(path,content):
    full=OUT/path; full.parent.mkdir(parents=True,exist_ok=True);full.write_text(content,encoding='utf-8')

homepage=f'''<section class="intro">
  <h1 lang="en">AI Lab</h1>
  <p>用 AI 开发独立工具，公开源码与增长记录。</p>
  <a class="button primary" href="#experiments">浏览实验 <span aria-hidden="true">↓</span></a>
</section>
<section id="experiments" class="section">
  <div class="heading"><h2>实验目录 <span class="count">{len(projects)} 款工具</span></h2><small>最新上线优先 · 北京时间</small></div>
  <div class="projects">{''.join(project_card(p) for p in projects)}</div>
</section>
<section id="growth" class="section">
  {traffic_section()}
  {search_section()}
  <div class="heading history-title"><h2>GitHub 增长观测</h2><a class="text-link" href="/methodology/">数据说明 <span aria-hidden="true">→</span></a></div>
  <div class="observation"><p>{baseline()}</p><small>最近检查 {stamp(metrics['lastAttemptAt'])}</small></div>
  {observation_table()}
  <dl class="summary">
    <div><dt>Stars 合计</dt><dd>{total('stars')}</dd></div>
    <div><dt>Forks 合计</dt><dd>{total('forks')}</dd></div>
    <div><dt>独立用户数与实际转化</dt><dd>未采集</dd></div>
    <div><dt>收入</dt><dd>未采集</dd></div>
  </dl>
</section>
<section id="research" class="section">
  <div class="heading"><h2>研究目录</h2><small>独立收录，不计入实验统计</small></div>
  {''.join(directory_card(d) for d in directories)}
</section>'''
itemlist={'@type':'ItemList','itemListElement':[{'@type':'ListItem','position':i+1,'item':{'@type':'SoftwareApplication','name':p['name'],'url':p['site'],'description':p['english'],'applicationCategory':'UtilitiesApplication'}} for i,p in enumerate(projects)]}
write(Path('index.html'),layout('AI 辅助产品实验','Power 的公开 AI Lab，汇总真实可用的独立工具、项目源码及可验证的 GitHub 增长指标。','/',homepage,itemlist))
for p in projects:
    m=metrics['projects'][p['id']]
    attempt=m['latestAttempt']
    history=m['observations']
    checked=stamp(attempt['observedAt'])
    if status(p)!='ok':
        checked+=' · 读取失败'
    trend=''.join(f'<div><dt>{n} 日 Stars 净变化</dt><dd>{delta(p,"stars",n)}</dd></div>' for n in PERIODS)
    details=f'''<a class="breadcrumb" href="/#experiments">← 返回实验目录</a>
    <section class="detail-hero">
      <div>
        <div class="detail-index">{E(p['index'])} / {E(p['category'])}<span class="state">已上线</span></div>
        <h1 lang="en">{E(p['name'])}</h1>
        <p class="lead">{E(p['subtitle'])}</p>
      </div>
      <div>
        <p class="description">{E(p['description'])}</p>
        <div class="links">
          <a class="button primary" href="{E(p['site'])}">打开工具 <span aria-hidden="true">↗</span></a>
          <a class="text-link" href="{E(p['repository'])}">GitHub 源码 <span aria-hidden="true">↗</span></a>
        </div>
      </div>
    </section>
    <dl class="timeline">
      <div><dt>网站访问次数</dt><dd>Cloudflare Web Analytics 的 Visits，来自外部站点或直接入口的页面浏览；同一人可产生多次访问。</dd></div>
      <div><dt>页面浏览</dt><dd>通过已有 RUM 页面加载事件聚合，按站点过滤标记为机器人的流量；≈ 为 Cloudflare 采样估计，实际采样率可能变化；可能包含维护者、测试以及未识别自动流量。</dd></div>
      <div><dt>流量来源</dt><dd>仅将来源聚合成类别；搜索和 AI 引荐仅依据来源域，不代表所有搜索或 AI 推荐。没有引荐信息的流量不能断定为真实独立用户。</dd></div>
      <div><dt>Google 搜索展示与点击</dt><dd>Search Console 网页搜索及生成式 AI 功能报告，按实际公开产品域名过滤。组合汇总不代表各单站的完整数据，数据存在延迟，过滤可能不完整；报告日期早于上线的零值只作为历史基线。</dd></div>
      <div><dt>首次上线</dt><dd><time datetime="{p['launch']}">{date_label(p['launch'])}</time></dd></div>
      <div><dt>源码最近推送（北京时间）</dt><dd>{pushed(p)}</dd></div>
      <div><dt>GitHub 检查（北京时间）</dt><dd>{checked}</dd></div>
    </dl>
    <section class="detail-info">
      <div><h2>主要功能</h2>
        <ul>{''.join('<li>'+E(c)+'</li>' for c in p['capabilities'])}</ul>
        <div class="links">{''.join('<a class="text-link" href="'+E(l['url'])+'">'+E(l['label'])+' <span aria-hidden="true">↗</span></a>' for l in p['links'])}</div>
      </div>
      <div><h2>使用限制</h2><ul>{''.join('<li>'+E(c)+'</li>' for c in p['limits'])}</ul></div>
    </section>
    {project_example(p)}
    <section class="section">
      <div class="heading"><h2>GitHub 增长观测</h2><a href="{E(m['source'])}" class="text-link">GitHub API <span aria-hidden="true">↗</span></a></div>
      {f'<p class="quiet">当前指标不可用。{last_success(p)}。</p>' if status(p)!='ok' else ''}
      <dl class="summary">{trend}</dl>
      <div class="heading history-title"><h3>每日观测</h3><small>{len(history)} 个观测日</small></div>
      {observation_table(history)}
      <p class="quiet">本表仅记录公开仓库数据。</p>
    </section>
    <section class="section">
      <div class="heading"><h2>网站流量观测</h2><a class="text-link" href="{E(traffic.get('source','https://developers.cloudflare.com/web-analytics/'))}">Cloudflare 指标说明 ↗</a></div>
      <p>{traffic_window()}</p>
      {traffic_rows([(p['name'],urlsplit(p['site']).hostname)])}
      {referral_detail(urlsplit(p['site']).hostname)}
      <div class="heading history-title"><h3>每日已观测流量</h3><small>UTC 日期</small></div>
      {traffic_rows([(p['name'],urlsplit(p['site']).hostname)],daily=True)}
      {traffic_note()}
    </section>'''
    write(Path('projects')/p['id']/'index.html',layout(p['name'],p['description'],href(p),details,{'@type':'SoftwareApplication','name':p['name'],'url':p['site'],'description':p['english'],'applicationCategory':'UtilitiesApplication','datePublished':p['launch'],'codeRepository':p['repository']}))

method=f'''<a class="breadcrumb" href="/#growth">← 返回增长观测</a>
<article class="method">
  <h1>数据说明</h1>
  <p class="description">增长观测追踪 GitHub 公开仓库、网站聚合浏览数据及 Google 搜索报告。访问、独立用户、实际工具使用和付费是不同指标。</p>
  <section class="method-block">
    <h2>指标含义</h2>
    <dl class="definition">
      <div><dt>Stars</dt><dd>仓库当前的收藏数，取消收藏后会减少。</dd></div>
      <div><dt>Forks</dt><dd>从该仓库派生出的仓库数。</dd></div>
      <div><dt>Issues+PR 合计</dt><dd>GitHub 的 <code>open_issues_count</code> 同时计入尚未关闭的议题和拉取请求。</dd></div>
      <div><dt>Releases</dt><dd>已发布的版本数，包含预发布版本，排除草稿。</dd></div>
      <div><dt>Watchers</dt><dd>订阅仓库通知的人数，取自 GitHub 的 <code>subscribers_count</code>。</dd></div>
      <div><dt>网站访问次数</dt><dd>Cloudflare Web Analytics 的 Visits，来自外部站点或直接入口的页面浏览；同一人可产生多次访问。</dd></div>
      <div><dt>页面浏览</dt><dd>通过已有 RUM 页面加载事件聚合，按站点过滤标记为机器人的流量；≈ 为 Cloudflare 采样估计，实际采样率可能变化；可能包含维护者、测试以及未识别自动流量。</dd></div>
      <div><dt>流量来源</dt><dd>仅将来源聚合成类别；搜索和 AI 引荐仅依据来源域，不代表所有搜索或 AI 推荐。没有引荐信息的流量不能断定为真实独立用户。</dd></div>
      <div><dt>Google 搜索展示与点击</dt><dd>Search Console 网页搜索及生成式 AI 功能报告，按实际公开产品域名过滤。组合汇总不代表各单站的完整数据，数据存在延迟，过滤可能不完整；报告日期早于上线的零值只作为历史基线。</dd></div>
      <div><dt>首次上线</dt><dd>工具首次公开可用的日期，可能与仓库创建日期不同。</dd></div>
      <div><dt>源码最近推送</dt><dd>GitHub 的 <code>pushed_at</code> 记录推送时间，网站部署时间可能不同。</dd></div>
    </dl>
  </section>
  <section class="method-block">
    <h2>如何计算变化</h2>
    <div>
      <p>每个仓库按北京时间保留每天最后一次成功观测。Stars 净变化等于最新数值减去 7 天或 30 天前的数值，缺少对应日期的记录时显示“基线不足”。</p>
      <p>0 表示实际计数为零或净变化为零。“未采集”表示本站没有收集该项数据。</p>
      <p>只有仓库计数完整时才显示合计。读取失败时，该仓库的当前指标和合计显示“不可用”，历史记录保留原日期。</p>
    </div>
  </section>
  <section class="method-block">
    <h2>什么不被记录</h2>
    <div>
      <p>本目录使用托管层已有的 Cloudflare Web Analytics 聚合数据，不记录访客个人信息、用户文档、原始来源地址或标识符。统计窗口为实际查询时段；每日分组采用 UTC，未返回记录的日期不补假零。Cloudflare 自适应采样可能造成低流量漏测或波动；检测到采样时缩短查询窗口，仍需估计时显示 ≈，不把变化当作真实增长。访问次数、页面浏览不是独立用户数，可能包含维护者与测试，不据此宣称外部采用；实际工具完成次数、独立用户数及收入尚未采集；Google 搜索组合报告不保存原始搜索词或个人信息。</p>
      <p>研究目录单独记录公开档案条数和检查时间。条数仅表示收录规模，不计入产品数或增长统计。</p>
    </div>
  </section>
  <section class="method-block">
    <h2>数据来源</h2>
    <div>
      <p>每次从 GitHub API 读取数据时都会核对仓库的公开状态。最近检查时间为 {stamp(metrics['lastAttemptAt'])}（北京时间）。</p>
      <div class="links"><a class="button primary" href="/data.json">公开数据 JSON</a><a class="text-link" href="https://docs.github.com/en/rest/repos/repos#get-a-repository">GitHub API 文档 <span aria-hidden="true">↗</span></a></div>
    </div>
  </section>
</article>'''
write(Path('methodology/index.html'),layout('增长数据口径','查看 AI Lab 的公开指标来源、定义、观测日期及缺失值规则。','/methodology/',method))
paths=['/']+[href(p) for p in projects]+['/methodology/']
write(Path('sitemap.xml'),'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>'+DOMAIN+x+'</loc></url>' for x in paths)+'</urlset>')
write(Path('robots.txt'),'User-agent: *\nAllow: /\nSitemap: '+DOMAIN+'/sitemap.xml\n')
write(Path('llms.txt'),'# Power AI Lab\n\nPublic AI-assisted product experiments. Verified repository metrics are distinct from adoption.\n\n## Experiments\n'+''.join(f'- [{p["name"]}]({DOMAIN+href(p)}): {p["english"]} [Live tool]({p["site"]}), [source]({p["repository"]}).\n' for p in projects)+'\n## Research directories\n'+''.join(f'- [{d["name"]}]({d["site"]}): public research archive, distinct from product experiments.\n' for d in directories)+'\n## Data\n- [Methodology]('+DOMAIN+'/methodology/)\n- [Raw snapshots]('+DOMAIN+'/data.json)\nTraffic snapshots contain aggregate Cloudflare RUM visits and page loads (adaptive sampling may estimate totals and miss rare traffic; not unique users, may include owner/QA); verified usage completions and revenue are not collected.\n')
write(Path('data.json'),json.dumps({'projects':projects,'directories':directories,'metrics':metrics,'traffic':traffic,'search':search},ensure_ascii=False,indent=2)+'\n')
write(Path('icon.svg'),'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" rx="10" fill="#ffcc00"/><g transform="translate(4 4)">'+icon().split('>')[1].split('</svg')[0]+'</g></svg>' if False else '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" rx="10" fill="#fc0"/><path fill="#201c18" d="M8 8h9v9H8zm15 0h9v9h-9zM8 23h9v9H8zm15 0h9v9h-9z"/><path stroke="#201c18" stroke-width="2" d="M20 12v16M12 20h16"/></svg>')
shutil.copyfile(ROOT/'src/style.css',OUT/'style.css')
shutil.copytree(ROOT/'src/assets',OUT/'assets',dirs_exist_ok=True)
print(f'Built {len(paths)} public pages, {len(projects)} validated projects.')
