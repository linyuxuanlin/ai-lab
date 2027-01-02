#!/usr/bin/env python3
"""Prerender a public static site solely from curated facts and public observations."""
from pathlib import Path
import json, shutil, html, re
from traffic_snapshot import EDGE, load_snapshot, unavailable
from datetime import datetime, timedelta
from urllib.parse import urlsplit
from refresh import load_metrics, SH
from build_inputs import load_projects, load_directories, load_search
from task_finder import finder
from english_home import archive, discovery
from tool_catalog import BROWSER_ONLY, DOMAIN, GUIDES, build_catalog, href
from release_catalog import build_release_catalog, load_release_evidence
from legacy_catalog import load_legacy, repo_projects
from editorial_catalog import load_editorial, editorial_card, editorial_detail, growth_panel, ROUTE, ROUTE_EN
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'public'
E=lambda s:html.escape(str(s),quote=True)
# Newest first, preserving stable project numbers as the same-day launch sequence.
# Do not use source push time: maintenance of an existing project must not reorder it.
projects=sorted(
    load_projects(ROOT/'data/projects.json'),
    key=lambda p: (datetime.fromisoformat(p['launch']), int(p['index'])),
    reverse=True,
)
catalog=build_catalog(projects)
tools={t['id']:t for t in catalog['tools']}
releases=build_release_catalog(projects,load_release_evidence((ROOT/'data/release-evidence.json').read_text()))
artifacts={t['id']:t['artifact'] for t in releases['tools']}
task_page=finder(tools,artifacts)
metrics=load_metrics(ROOT/'data/metrics.json',projects)
directories=load_directories(ROOT/'data/directories.json')
editorial=load_editorial(ROOT/'data/editorial-projects.json')
editorial_project=editorial['projects'][0]
product_hosts={urlsplit(p['site']).hostname for p in projects}
search=load_search(ROOT/'data/search.json',product_hosts|{'ai-lab.wiki-power.com'})
other_sites=[('AI Lab','ai-lab.wiki-power.com'),('机会库','opportunity.wiki-power.com')]
legacy=load_legacy()
legacy_hosts={urlsplit(r['site']).hostname for r in legacy if r['site']}
if (legacy_hosts.intersection(product_hosts | {h for _,h in other_sites})
        or {r['id'] for r in legacy}.intersection(p['id'] for p in projects)
        or {r['repository'].lower() for r in legacy if r['repository']}.intersection(
            p['repository'].lower() for p in projects)):
    raise ValueError('Historical and experiment identities overlap')
legacy_metrics=load_metrics(ROOT/'data/legacy-metrics.json',repo_projects(ROOT))
public_hosts=product_hosts | {h for _,h in other_sites}
legacy_traffic=load_snapshot(ROOT/'data/legacy-traffic.json','rum',legacy_hosts)
legacy_edge=load_snapshot(ROOT/'data/legacy-edge-traffic.json','edge',legacy_hosts)
traffic_path=ROOT/'data/traffic.json'
traffic=load_snapshot(traffic_path,'rum',public_hosts) if traffic_path.exists() else unavailable('rum',public_hosts,None)
edge=load_snapshot(ROOT/'data/edge-traffic.json','edge',public_hosts)

def search_section():
    title='<h2>Google 搜索表现</h2>'
    if not search['observations']:return title+'<p class="quiet">尚未采集。</p>'
    obs=search['observations'][-1]
    scope=obs['scope']
    missing='、'.join(E(p['name']) for p in projects if urlsplit(p['site']).hostname not in scope)
    label='合并报告' if obs['status']=='reported' else '拟统计范围'
    coverage=f'{label}共 {len(scope)} 个域名，含 {len(product_hosts.intersection(scope))} 款工具'
    if 'ai-lab.wiki-power.com' in scope:coverage+='和 AI Lab'
    if missing:coverage+='。未含 '+missing
    hosts='、'.join(E(h.removesuffix('.wiki-power.com')) for h in scope)
    lag=re.search(r'last updated ([0-9.]+) hours earlier',obs.get('reportLag',''))
    delay=f'核查时数据已滞后 {lag[1]} 小时' if lag else '报告存在延迟'
    info=f'''<div>{title}<p>{coverage}。</p>
      <small>Google Search Console · 记录于 {stamp(obs["observedAt"])}（北京时间）</small>
      <details><summary>域名与报告限制</summary><p class="quiet">{hosts}。此范围不代表整个网站域或单个项目。按页面过滤可能遗漏结果，报告日期可能早于上线。</p></details></div>'''
    if obs['status']!='reported' or not obs['reports']:
        return info+'<p>报告不可用。历史记录见公开 JSON。</p>'
    rows=[]
    for r in obs['reports']:
        kind='网页搜索' if r['kind']=='web' else '生成式 AI'
        zone={'Google report day':'Google 报告日','Asia/Shanghai':'北京时间'}.get(r.get('timezone'),'报告日期')
        window='7 天' if r['window']=='7d' else '24 小时'
        start,end=r['startDate'],r['endDate']
        same_year=start[:4]==end[:4]
        end_label=end[5:] if same_year else end
        rows.append(f'''<tr><th scope="row">{kind}<small>{window}{" · Beta" if r["kind"]=="ai" else ""}</small></th>
          <td class="{"same-year" if same_year else "cross-year"}"><time datetime="{E(start)}">{E(date_label(start))}</time> 至 <time datetime="{E(end)}">{E(date_label(end_label))}</time><small>{zone}</small></td>
          <td>{r["impressions"]}</td><td>{r["clicks"]}</td></tr>''')
    return info+f'''<div><table class="compact search-report" aria-label="Google 搜索组合域名报告">
      <thead><tr><th scope="col">报告</th><th scope="col">报告日期</th><th scope="col">展示</th><th scope="col">点击</th></tr></thead>
      <tbody>{''.join(rows)}</tbody></table>
      <p class="quiet">{delay}，24 小时数据可能尚未结算。0 仅表示报告值为零。生成式 AI 展示和 AI 引荐均不能证实引用。</p></div>'''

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
def delta(p,k,days,english=False):
    hist=metrics['projects'][p['id']]['observations']
    if not hist or status(p)!='ok':return 'Unavailable' if english else '不可用'
    last=hist[-1]; target=datetime.fromisoformat(last['date'])-timedelta(days=days)
    # Exact interval only: do not substitute incomparable shorter periods.
    prior=next((o for o in hist if o['date']==target.date().isoformat()),None)
    if not prior:
        return 'No baseline' if english else '基线不足'
    change=last[k]-prior[k]
    return f"{change:+d}" if change else '0'
def project_links(p):
    tool=tools[p['id']]
    links={link['url']:link['label'] for link in p['links']}
    if artifacts[p['id']]:
        links.pop(artifacts[p['id']]['releaseUrl'], None)
    if tool['documentation'] != tool['projectPage']:
        links.setdefault(tool['documentation'], '开发者文档' if not tool['descriptor'] else '使用指南')
    if tool['descriptor']:
        links.setdefault(tool['descriptor'], 'AI 工具描述 JSON')
    return ''.join(f'<a class="text-link" href="{E(url)}">{E(label)} <span aria-hidden="true">↗</span></a>'
                   for url,label in links.items())

catalog_link='<a class="text-link" href="/tool-catalog.json" type="application/json">AI 工具目录 JSON</a>'
release_link='<a class="text-link" href="/release-catalog.json" type="application/json">离线发布目录 JSON</a>'

def release_section(key):
    asset=artifacts[key]
    if not asset:
        return ''
    snapshot=''
    if key=='cyberegg':
        date=asset['snapshotDate']
        snapshot=f'''<p>内含 <time datetime="{date}">{date_label(date)}</time> 固定快照（{asset['snapshotRecords']} 条）。仅供只读查询，比较需另备旧快照。资格与库存请向提供方确认。</p>'''
    elif key=='job-radar':
        date=asset['snapshotDate']
        snapshot=f'''<p>职位快照 · <time datetime="{date}">{date_label(date)}</time> UTC · {asset['snapshotBoards']} 个招聘板，共 {asset['snapshotRecords']} 条记录。包内数据固定，职位可能已过期，请向雇主核实。</p>
        <p>离线包不会自动联网或投递。手动刷新时，CLI 将数据写入私有安装目录，MCP 仅更新内存。</p>'''
    verified=asset['verifiedDate']
    return f'''<section class="offline" id="offline" aria-labelledby="offline-title">
      <div>
        <h2 id="offline-title">离线安装包 <code>{E(asset['tag'])}</code></h2>
        <p class="quiet"><code>{E(asset['archive'])}</code> · {asset['bytes']:,} 字节</p>
        <div class="links">
          <a class="button" href="{E(asset['archiveUrl'])}" aria-label="下载离线包 {E(asset['archive'])}">下载离线包 <span aria-hidden="true">↓</span></a>
          <a class="text-link" href="{E(asset['checksumUrl'])}" aria-label="校验文件 {E(asset['checksum'])}">校验文件</a>
          <a class="text-link" href="{E(asset['releaseUrl'])}" aria-label="发布页（GitHub）">发布页 <span aria-hidden="true">↗</span></a>
        </div>
      </div>
      <div>
        <p class="digest">SHA-256 · <time datetime="{verified}">{date_label(verified)}</time> 已核验<code>{asset['sha256']}</code></p>
        <p>校验值仅用于核对文件完整性，无法证明发布者身份。GitHub 发布版本可能与线上版本不同。请确认权限后手动安装，AI Lab 不会自动调用工具。</p>
        {snapshot}
      </div>
    </section>'''

def icon():
    return '''<svg aria-hidden="true" viewBox="0 0 32 32" width="26" height="26"><path fill="currentColor" d="M4 4h9v9H4zM19 4h9v9h-9zM4 19h9v9H4z"/><path fill="currentColor" d="M19 19h9v9h-9z" opacity=".32"/><path stroke="currentColor" stroke-width="1.8" d="M16 8v16M8 16h16"/></svg>'''
def layout(title,desc,path,body,schema=None):
    canonical=DOMAIN+path
    homes={'zh-CN':'/', 'en':'/en/'}
    english=path in (homes['en'], ROUTE_EN)
    lang='en' if english else 'zh-CN'
    alternates=''
    graph={"@context":"https://schema.org","@type":"WebSite","name":"Power AI Lab","url":DOMAIN+"/","inLanguage":"zh-CN","description":"公开 AI 辅助产品实验、研究目录及可验证指标。"}
    if path in homes.values():
        alternates=''.join(f'<link rel="alternate" hreflang="{code}" href="{DOMAIN}{route}">' for code,route in homes.items())
        graph.update(url=canonical,inLanguage=lang,description=desc,headline=title+' | AI Lab')
    elif path in (ROUTE, ROUTE_EN):
        languages={'zh-CN':ROUTE,'en':ROUTE_EN}
        alternates=''.join(f'<link rel="alternate" hreflang="{code}" href="{DOMAIN}{route}">' for code,route in languages.items())
        graph.update(url=canonical,inLanguage=lang,description=desc,headline=title+' | AI Lab')
    if english:
        if path==ROUTE_EN:
            nav=f'''<a href="/en/#experiments">Tools</a><a href="/en/#growth">Metrics</a><a href="/en/#more">More</a><a class="switch" href="{ROUTE}" lang="zh-CN">中文</a>'''
        else:
            nav='''<a href="#experiments">Tools</a><a href="#growth">Metrics</a><a href="#more">More</a><a class="switch" href="/" lang="zh-CN">中文</a>'''
    else:
        nav=f'''<a href="/#experiments">实验</a><a href="/#growth">增长</a><a href="/#legacy">历史</a><a href="/#research">研究</a><a href="/methodology/"{' aria-current="page"' if path=='/methodology/' else ''}>数据说明</a>'''
        if path in ('/', ROUTE):
            nav+=f'<a class="switch" href="{ROUTE_EN if path==ROUTE else homes["en"]}" lang="en" aria-label="English">En<span>glish</span></a>'
    if schema: graph={"@context":"https://schema.org","@graph":[{k:v for k,v in graph.items() if k!="@context"},schema]}
    schema_json=json.dumps(graph,ensure_ascii=False).replace(chr(60),chr(92)+"u003c")
    return f'''<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>{E(title)} | AI Lab</title><meta name="description" content="{E(desc)}"><link rel="canonical" href="{canonical}">{alternates}<meta property="og:type" content="website"><meta property="og:title" content="{E(title)} | AI Lab"><meta property="og:description" content="{E(desc)}"><meta property="og:url" content="{canonical}"><link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="stylesheet" href="/style.css"><script type="application/ld+json">{schema_json}</script></head><body>
<a class="skip" href="#main">{"Skip to content" if english else "跳到主要内容"}</a>
<header class="top"><div class="nav shell">
  <a class="brand" href="{homes[lang]}" aria-label="Power AI Lab {'home' if english else '首页'}">{icon()}<span lang="en"><span class="brand-sub">Power </span>AI Lab</span></a>
  <nav aria-label="{'Main' if english else '主导航'}">{nav}</nav>
</div></header>
<main id="main" class="shell" tabindex="-1">{body}</main>
<footer class="shell footer"><a class="brand" href="{homes[lang]}">{icon()}Power AI Lab</a><div class="footlinks"><a href="/methodology/">{"Methodology (Chinese)" if english else "数据说明"}</a><a href="/data.json">{"Public JSON" if english else "公开 JSON"}</a></div></footer></body></html>'''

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
    if p['id'] in BROWSER_ONLY:
        return f'''<section class="section example">
          <h2>本地演示</h2>
          {preview(p['image'],p['imageAlt'],p['imageCaption'],p['imageWidth'],p['imageHeight'])}
        </section>'''
    return ''

def project_card(p):
    category=f'<span>{E(p["index"])} / {E(p["category"])}</span>'
    asset=artifacts[p['id']]
    offline=(f'<a href="{href(p)}#offline" aria-label="{E(p["name"])} 离线包 {asset["tag"]}">离线包 {asset["tag"]}</a>'
             if asset else '')
    return f'''<article class="project" data-project="{E(p['id'])}">
    {preview(p['image'],p['imageAlt'],p['imageCaption'],p['imageWidth'],p['imageHeight'],category)}
    <div class="project-title">
      <h3 lang="en"><a href="{href(p)}">{E(p['name'])}</a></h3><span class="state">已上线</span>
    </div>
    <p class="description">{E(p['description'])}</p>
    <div class="dates"><span>首次上线 <time datetime="{p['launch']}">{date_label(p['launch'])}</time></span>
      <span>源码最近推送 {pushed(p)}</span>{offline}</div>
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
EN_COUNTS=dict(COUNTS,openIssuesAndPullRequests='Open issues + PRs')
PERIODS=(7,30)
observed_days={o['date'] for m in metrics['projects'].values() for o in m['observations']}
first_day=len(observed_days)==1 and all(status(p)=='ok' for p in projects)

available_periods=[n for n in PERIODS if any(delta(p,'stars',n) not in ('基线不足','不可用') for p in projects)]

def observation_table(history=None,english=False):
    # Keep a single set of values and column headers. Repeat just labels visually on narrow screens.
    daily=history is not None
    # Keep both period columns once any exact comparison becomes possible.
    periods=PERIODS if not daily and available_periods else ()
    if english:
        title='GitHub repository metrics'
        labels=list(EN_COUNTS.values())
        labels.extend(f'{n}d star change' for n in periods)
        headers=['Tool', *labels]
    else:
        title='每日成功观测' if daily else 'GitHub 公开指标'
        labels=list(COUNTS.values())
        labels.extend(f'{n} 日 Stars 净变化' for n in periods)
        headers=['日期' if daily else '实验', *labels]
    columns=''.join(f'<th scope="col" role="columnheader">{label}</th>' for label in headers)
    rows=[]
    for item in (reversed(history) if daily else projects):
        if daily:
            heading=f'<time datetime="{item["date"]}">{date_label(item["date"])}</time>'
            values=[item[key] for key in COUNTS]
        else:
            link=item['repository'] if english else href(item)
            heading=f'<a href="{E(link)}">{E(item["name"])}</a>'
            if status(item)=='ok':
                if english:
                    heading+=f'<small>Last push {stamp(current(item)["pushedAt"])}</small>'
                values=[current(item)[key] for key in COUNTS]+[delta(item,'stars',n,english) for n in periods]
            else:
                if english:
                    previous='Last success '+stamp(current(item)['observedAt']) if current(item) else 'No prior reading'
                else:
                    previous=last_success(item)
                heading+=f'<small>{previous}</small>'
                values=['Unavailable' if english else '不可用']*len(labels)
        cells=''.join(f'<td role="cell"><span aria-hidden="true">{label}</span>{value}</td>'
                      for label,value in zip(labels,values))
        rows.append(f'<tr role="row"><th scope="row" role="rowheader">{heading}</th>{cells}</tr>')
    if not rows:
        return '<p class="quiet">暂无成功观测</p>'
    return f'''<table class="{'history' if daily else 'ledger'}" role="table" aria-label="{title}">
      <thead role="rowgroup"><tr role="row">{columns}</tr></thead>
      <tbody role="rowgroup">{''.join(rows)}</tbody></table>'''

product_sites=[(p['name'],urlsplit(p['site']).hostname) for p in projects]
site_links={urlsplit(p['site']).hostname:href(p) for p in projects}
csp_hosts={'pcbart.wiki-power.com','creator-brief.wiki-power.com','job-radar.wiki-power.com','photo-workbench.wiki-power.com','resale-kit.wiki-power.com'}
restricted_names=[E(name) for name,host in product_sites if host in csp_hosts]
rum_columns=['访问','浏览','搜索','AI']
edge_columns=['边缘访问','HTML 响应']

def reading(source,host):
    if source['status']!='ok':return {'status':'unavailable'}
    return source['hosts'].get(host,{'status':'unavailable'})

def observed(source):
    return [r for _,host in product_sites if (r:=reading(source,host))['status']=='observed']

def window_label(source):
    if source['status']!='ok':
        old=source.get('lastSuccessfulObservation')
        return '读取不可用'+('，上次成功 '+stamp(old['observedAt']) if old else '')
    return f'<span class="range">{stamp(source["windowStart"])} 至 {stamp(source["windowEnd"])}</span>'

def measured(row,value):
    return ('≈' if row.get('sampleIntervalMax',1)>1 else '')+str(value)

def rum_total(key,english=False):
    rows=observed(traffic)
    if not rows:
        empty=all(reading(traffic,h)['status']=='no-observations' for h in product_hosts)
        if english:return 'No observations' if empty else 'Unavailable'
        return '暂无观测' if empty else '不可用'
    return ('≈' if any(r.get('sampleIntervalMax',1)>1 for r in rows) else '')+str(sum(r[key] for r in rows))

def coverage(source,english=False):
    if source['status']!='ok':return 'Unavailable' if english else '不可用'
    return f'{len(observed(source))} / {len(projects)}'

def search_summary():
    if not search['observations']:return '尚无报告'
    obs=search['observations'][-1]
    if obs['status']!='reported':return '报告不可用'
    week={r['kind']:r for r in obs['reports'] if r['window']=='7d'}
    if set(week)!={'web','ai'} or len({(r['startDate'],r['endDate'],r.get('timezone')) for r in week.values()})!=1:
        return '查看分项报告'
    return f'7 天展示 · 网页 {week["web"]["impressions"]} / AI {week["ai"]["impressions"]}'

def growth_intro():
    ticks=''.join(f'<i class="{reading(traffic,h)["status"]}"></i>' for _,h in product_sites)
    return f'''<div class="heading growth-title"><h2>增长观测</h2>
      <div class="links"><a href="/data.json" class="text-link">公开 JSON</a><a href="/methodology/" class="text-link">指标口径 →</a></div></div>
    <div class="observation"><p>仅汇总有浏览器记录的新实验工具，不含历史项目、AI Lab 和机会库</p><small>RUM · 北京时间 {window_label(traffic)}</small></div>
    <dl class="score">
      <div><dt>RUM 覆盖</dt><dd>{coverage(traffic)}<span aria-hidden="true" class="ticks">{ticks}</span></dd></div>
      <div><dt>访问次数</dt><dd>{rum_total('visits')}</dd></div>
      <div><dt>页面浏览</dt><dd>{rum_total('pageviews')}</dd></div>
      <div class="unknown"><dt>工具完成次数</dt><dd>未采集</dd></div>
      <div class="unknown"><dt>收入</dt><dd>未采集</dd></div>
    </dl>
    <p class="quiet">≈ 为采样估计，低流量可能漏测。访问和浏览可能包含维护者、测试和未识别的自动流量，不是独立用户数或工具完成次数，无法据此确认外部采用。</p>
    <div class="growth-index">
      <a href="#edge">边缘请求 <small>24 小时覆盖 {coverage(edge)}</small><span aria-hidden="true">↓</span></a>
      <a href="#search">Google 组合报告 <small>{search_summary()}</small><span aria-hidden="true">↓</span></a>
      <a href="#github">GitHub <small>Stars {total("stars")} / Forks {total("forks")}</small><span aria-hidden="true">↓</span></a>
    </div>'''

def volume_cell(row,key,maximum):
    value=row[key]
    # Bars compare absolute magnitudes within one RUM window, never across sources.
    bar=''
    if maximum and value:
        bar=f'<i aria-hidden="true" class="volume" style="--amount:{100*value/maximum:.2f}%"></i>'
    return f'<td>{bar}{measured(row,value)}</td>'

def site_table(source,items,caption,compare=False,kind=None,english=False):
    rum=kind=="rum" if kind is not None else source is traffic
    labels=rum_columns if rum else edge_columns
    if english:
        labels=['Visits','Views','Search','AI'] if rum else ['Edge visits','HTML']
    headers=''.join(f'<th scope="col">{label}</th>' for label in labels)
    maximum=max((r['pageviews'] for r in observed(traffic)),default=0) if rum and compare else 0
    rows=[]
    for label,host in items:
        row=reading(source,host)
        name=f'<a href="{site_links[host]}">{E(label)}</a>' if compare else E(label)
        if row['status']!='observed':
            state='暂无观测' if row['status']=='no-observations' else '不可用'
            if english:
                state='No observations' if row['status']=='no-observations' else 'Unavailable'
            cells=f'<td class="missing" colspan="{len(labels)}">{state}</td>'
        elif rum:
            cells=''.join(volume_cell(row,k,maximum) for k in ('visits','pageviews'))
            cells+=''.join(f'<td>{measured(row,row["referrals"][k])}</td>' for k in ('search','ai'))
        else:
            cells=''.join(f'<td>{measured(row,row[k])}</td>' for k in ('edgeVisits','htmlResponses'))
        rows.append(f'<tr><th scope="row">{name}</th>{cells}</tr>')
    return f'''<table class="compact {"rum-table" if rum else "edge-table"}" aria-label="{E(caption)}">
      <thead><tr><th scope="col">{"Site" if english else "站点"}</th>{headers}</tr></thead><tbody>{"".join(rows)}</tbody></table>'''

def stale_table(source,items,kind):
    # Last successful numbers are never used in current totals or current tables.
    if source.get('status')=='ok':return ''
    old=source.get('lastSuccessfulObservation')
    if not old:return ''
    start=stamp(old['windowStart']);end=stamp(old['windowEnd']);at=stamp(old['observedAt'])
    table=site_table(old,items,'上次成功快照（非当前数据）',kind=kind)
    return f"""<aside class="stale-observation" aria-label="上次成功快照">
      <div class="heading"><h4>上次成功快照</h4><small>历史数据 · 非当前</small></div>
      <p class="window">北京时间 {at} 读取 · 区间 {start} 至 {end}</p>
      {table}<p class="quiet">当前读取失败；以上仅对应上次成功的观测窗口，不计入当前统计或增长变化。</p>
    </aside>"""

def daily_traffic(host):
    row=reading(traffic,host)
    points={x['date']:x for x in row.get('history',[])}
    points.update({x['date']:x for x in row.get('daily',[])})
    if not points:
        state='读取不可用' if row['status']=='unavailable' else '暂无观测'
        return f'<p class="quiet">{state}。</p>'
    # The collector starts at UTC midnight. Its end is exclusive and may be mid-day.
    end=datetime.fromisoformat(traffic['windowEnd'].replace('Z','+00:00'))
    complete=[p for date,p in points.items() if date<end.date().isoformat()]
    maximum=max(p['pageviews'] for p in complete) if len(complete)>=2 else 0
    rows=[]
    previous=None
    for date,point in sorted(points.items(),reverse=True):
        day=datetime.fromisoformat(date)
        if previous and (previous-day).days>1:
            rows.append(f'<tr><td colspan="3" class="missing">中间 {(previous-day).days-1} 天缺少观测</td></tr>')
        previous=day
        partial=date==end.date().isoformat()
        cells=''.join(volume_cell(point,k,0 if partial else maximum) for k in ('visits','pageviews'))
        rows.append(f'<tr><th scope="row">{date_label(date)}{" · 未完" if partial else ""}</th>{cells}</tr>')
    note='完整观测日不足两天，暂不比较趋势。' if len(complete)<2 else '柱长仅比较完整观测日，缺失日期不补零。'
    return f'''<table class="compact daily" aria-label="每日浏览器观测">
      <thead><tr><th scope="col">日期 (UTC)</th><th scope="col">访问</th><th scope="col">浏览</th></tr></thead>
      <tbody>{"".join(rows)}</tbody></table><p class="quiet">{note}</p>'''

def referral_detail(host):
    r=reading(traffic,host)
    if r['status']!='observed':return ''
    labels={'direct':'无可见引荐','search':'搜索','ai':'AI','social':'社交','internal':'站群内部','other':'其他'}
    return '<dl class="summary">'+''.join(f'<div><dt>{k}</dt><dd>{measured(r,r["referrals"][v])}</dd></div>' for v,k in labels.items())+'</dl>'

def rum_baseline(english=False):
    if traffic['status']!='ok':return ''
    days={point['date'] for row in observed(traffic) for point in row.get('daily',[])}
    end=datetime.fromisoformat(traffic['windowEnd'].replace('Z','+00:00'))
    partial=end.time()!=datetime.min.time() and end.date().isoformat() in days
    if english:
        if not days:return 'No tool has daily records in this window.'
        count='1 UTC day' if len(days)==1 else f'{len(days)} UTC days'
        return f'Tool records span {count}.'+(' The final day is incomplete.' if partial else '')
    if not days:return '窗口内暂无产品日记录。'
    if len(days)==1:
        date=date_label(next(iter(days)))
        return f'仅有 {date}（UTC）{"部分时段的" if partial else "的"}记录，作为基线。'
    return f'窗口内有 {len(days)} 个 UTC 观测日。'+(f'{end:%m.%d} 数据不满一天。' if partial else '')

def edge_section(project=None):
    if project:
        items=[(project['name'],urlsplit(project['site']).hostname)]
        scope='Cloudflare'
    else:
        items=product_sites
        scope=f'覆盖 {coverage(edge)} 款' if edge['status']=='ok' else '不可用'
    return f'''<section class="edge-panel" id="edge">
      <div class="heading"><h3>边缘请求 · 24 小时</h3><small>{scope}</small></div>
      <p class="window">北京时间 {window_label(edge)}</p>
      <p class="quiet">Cloudflare 按 HTTP 来源判断访问，响应仅计 HTTP 200 HTML。未过滤机器人，可能包含大量爬虫、维护者和测试请求。≈ 为采样估计。</p>
      {site_table(edge,items,"Cloudflare 边缘请求",not project)}
      {stale_table(edge,items if project else items+other_sites,"edge")}
      <p class="quiet">响应不代表页面已加载。此窗口独立，与 RUM 不相加、不作对比。</p>
      {'' if project else other_table(edge)}
    </section>'''

def other_table(source):
    caption='非产品站点 · '+('RUM' if source is traffic else '边缘请求')
    return f'<details><summary>AI Lab 与机会库 · {"RUM" if source is traffic else "边缘请求"}</summary>{site_table(source,other_sites,caption)}</details>'

def traffic_section():
    return f'''<div class="traffic-grid">
      <section class="browser-panel">
        <div class="heading"><h3>网站流量观测</h3><small>Cloudflare Web Analytics · RUM</small></div>
        <p class="window">搜索与 AI 仅计来源引荐。{rum_baseline()}</p>
        {site_table(traffic,product_sites,"产品浏览器流量，搜索与 AI 列为引荐访问",True)}
        {stale_table(traffic,product_sites+other_sites,"rum")}
        <p class="quiet">金色条按同一刻度显示访问和浏览。{"、".join(restricted_names[:-1])} 和 {restricted_names[-1]} 的内容安全策略（CSP）限制 RUM 加载。边缘统计无需放宽策略，暂无观测不等于零。</p>
        {other_table(traffic)}
      </section>
      {edge_section()}
    </div>'''

def total(key,english=False):
    if not all(status(p)=='ok' for p in projects):
        return 'Unavailable' if english else '不可用'
    return str(sum(current(p)[key] for p in projects))

def baseline():
    waiting=sum(m['latestAttempt']['observedAt'] is None for m in metrics['projects'].values())
    failed=sum(status(p)!='ok' for p in projects) - waiting
    if waiting:
        errors=f'，{failed} 个仓库读取失败' if failed else ''
        return f'{waiting} 个仓库待首次采集{errors}，合计不可用。'
    if failed:
        return f'{failed} 个仓库读取失败，合计不可用。可在项目页查看历史记录。'
    if first_day:
        return '只有首日记录，基线不足，暂无法计算 7 日和 30 日 Stars 净变化。'
    missing='、'.join(f'{n} 日' for n in PERIODS if n not in available_periods)
    return f'共 {len(observed_days)} 个观测日。'+(f'{missing} Stars 净变化基线不足。' if missing else '净变化仅按对应日期计算。')

def github_section():
    totals=''.join(f'<div><dt>{name}{" 合计" if key in ("stars","forks") else ""}</dt><dd>{total(key)}</dd></div>' for key,name in COUNTS.items())
    return f'''<section class="repo-panel" id="github">
      <div class="heading"><h2>GitHub 增长观测</h2><small>{sum(status(p)=="ok" for p in projects)} / {len(projects)} 个仓库 · 北京时间 {stamp(metrics['lastAttemptAt'])}</small></div>
      <p class="window">{baseline()} 当日为截至检查时的快照，Issues 与 PR 只计未关闭项。</p>
      <dl class="repo-totals">{totals}</dl>
      <details><summary>查看各项目的仓库指标</summary>{observation_table()}</details>
    </section>'''

def english_window(source):
    if source['status']!='ok':return 'Window unavailable'
    return f'{stamp(source["windowStart"])} to {stamp(source["windowEnd"])} (UTC+8)'


def english_traffic(source,kind):
    rum=kind=='rum'
    title='Browser traffic (RUM)' if rum else 'Edge requests (24 hours)'
    extra=[other_sites[0],('Opportunity',other_sites[1][1])]
    scope=coverage(source)+' tools' if source['status']=='ok' else 'Coverage unavailable'
    stale=''
    if source['status']!='ok' and (old:=source.get('lastSuccessfulObservation')):
        stale=f'''<details><summary>Last successful snapshot (historical only)</summary>
          <p>Read {stamp(old["observedAt"])} for {english_window(old)}. Excluded from current totals.</p>
          {site_table(old,product_sites+extra,'Historical '+title,kind=kind,english=True)}</details>'''
    if rum:
        restricted=', '.join(restricted_names)
        note=f'Cloudflare Web Analytics measures browser page loads. Search and AI count referral visits only. {rum_baseline(english=True)} Content security policies restrict RUM on {restricted}.'
    else:
        note='Cloudflare infers entries from HTTP referrers. HTML counts successful HTTP 200 HTML responses. Crawlers are included. A response cannot confirm a page loaded. Keep these counts separate from RUM.'
    return f'''<section class="{'browser-panel' if rum else 'edge-panel'}" id="{kind}">
      <div class="heading"><h3>{title}</h3><small>{scope}</small></div>
      <p class="window">{english_window(source)}</p>
      {site_table(source,product_sites,title,english=True)}
      <p class="quiet">{note}</p>{stale}
      <details><summary>AI Lab and Opportunity</summary>
        {site_table(source,extra,'Other sites · '+title,english=True)}</details>
    </section>'''


def english_search():
    observations=search['observations']
    title='<h3>Google Search Console</h3>'
    if not observations:
        return title+'<p>No report collected.</p>'
    latest=observations[-1]
    def scope(obs):
        hosts=obs['scope']
        group=f'{len(product_hosts.intersection(hosts))} tools'
        if 'ai-lab.wiki-power.com' in hosts:
            group+=' and AI Lab'
        return f'{group} · {stamp(obs["observedAt"])}'
    heading=''
    if latest['status']!='reported':
        heading=f'<p>Current report unavailable. Recorded scope only, {scope(latest)}.</p>'
    report=next((o for o in reversed(observations) if o['status']=='reported'),None)
    if not report:
        return title+heading
    label='Historical report' if report is not latest else 'Latest report'
    rows=[]
    for r in report['reports']:
        kind='Web' if r['kind']=='web' else 'AI (beta)'
        rows.append(f'''<tr><th scope="row">{kind}<small>{r["window"]}</small></th>
          <td><time>{r["startDate"]}</time> to <time>{r["endDate"]}</time><small>{E(r["timezone"])}</small></td>
          <td>{r["impressions"]}</td><td>{r["clicks"]}</td></tr>''')
    return f'''<div>{title}{heading}<p>{label}, {scope(report)}.</p>
      <p class="quiet">Combined figures only. Page filters can miss results and dates can precede launch. Reports lag and 24-hour counts may change. AI impressions and referrals cannot confirm citations.</p>
      <details><summary>Domains in this report</summary>{', '.join(map(E,report['scope']))}</details></div>
      <table class="compact search-report" aria-label="{label} from Google">
        <thead><tr><th scope="col">Type</th><th scope="col">Report dates</th><th scope="col">Impressions</th><th scope="col">Clicks</th></tr></thead>
        <tbody>{''.join(rows)}</tbody></table>'''


def english_growth():
    stats=[('RUM coverage',coverage(traffic,english=True)),('Visits',rum_total('visits',english=True)),
           ('Page views',rum_total('pageviews',english=True)),('Completions','Unmeasured'),('Revenue','Unmeasured')]
    score=''.join(f'<div><dt>{label}</dt><dd>{value}</dd></div>' for label,value in stats)
    totals=''.join(f'<div><dt>{label}</dt><dd>{total(key,english=True)}</dd></div>' for key,label in EN_COUNTS.items())
    missing=' or '.join(f'{n}-day' for n in PERIODS if n not in available_periods)
    baseline_note=f' No {missing} comparison is available yet.' if missing else ''
    return f'''<section id="growth" class="section">
      <div class="heading growth-title"><h2>Public metrics</h2>
        <div class="links"><a class="text-link" href="/data.json">Raw data (JSON)</a>
          <a class="text-link" href="/#growth" hreflang="zh-CN">Full dashboard (Chinese)</a></div></div>
      <p>Browser totals include only tools with observations, across all languages. Filters above do not change the totals.</p>
      <p class="window">Cloudflare RUM · {english_window(traffic)}</p>
      <dl class="score">{score}</dl>
      <p class="quiet">Cloudflare visits may include repeat visits, owner checks, tests and automation. Unique users, completed tasks and revenue are unmeasured. These figures cannot establish external adoption.</p>
      <p class="quiet">≈ indicates sampling. Rare visits can be missed. No observations means the query returned no records. Unavailable means missing coverage or a failed read. Only a reported zero appears as 0. Times are UTC+8 unless specified. Windows exclude the end time.</p>
      <div class="traffic-grid">{english_traffic(traffic,'rum')}{english_traffic(edge,'edge')}</div>
      <section class="search-panel" id="search">{english_search()}</section>
      <section class="repo-panel" id="github">
        <div class="heading"><h3>GitHub</h3><small>{sum(status(p)=="ok" for p in projects)} / {len(projects)} repositories · {stamp(metrics["lastAttemptAt"])}</small></div>
        <p class="window">Totals require a successful read for every repository. Star changes require a reading exactly 7 or 30 days earlier.{baseline_note} Releases include prereleases and exclude drafts. A source push can precede deployment.</p>
        <dl class="repo-totals">{totals}</dl>
        <details><summary>View repository metrics</summary>{observation_table(english=True)}</details>
      </section>
      {growth_panel(editorial_project,True)}
    </section>'''

def project_traffic(p):
    host=urlsplit(p['site']).hostname
    policy='该工具的内容安全策略限制 RUM 加载，边缘统计无需放宽策略。' if host in csp_hosts else ''
    return f'''<section class="section">
      <div class="heading"><h2>网站流量观测</h2><a class="text-link" href="/methodology/">指标口径 →</a></div>
      <div class="traffic-grid">
        <div class="browser-panel">
          <h3>浏览器 · RUM</h3><p class="window">北京时间 {window_label(traffic)}</p>
          {site_table(traffic,[(p['name'],host)],'浏览器流量，搜索与 AI 列为引荐访问')}
          {stale_table(traffic,[(p['name'],host)],'rum')}
          {referral_detail(host)}
          <p class="quiet">{policy}搜索与 AI 仅计来源引荐。≈ 为采样估计，暂无观测不等于零。</p>
          <div class="heading history-title"><h3>每日已观测流量</h3><small>UTC 日期</small></div>
          {daily_traffic(host)}
        </div>
        {edge_section(p)}
      </div>
      <p class="quiet">浏览可能包含维护者和测试。独立用户数、工具完成次数与收入均未采集。<a href="/#growth">查看组合报告 →</a></p>
    </section>'''

def write(path,content):
    full=OUT/path; full.parent.mkdir(parents=True,exist_ok=True);full.write_text(content,encoding='utf-8')

def legacy_link(name, url, label, primary=False):
    style = ' class="legacy-primary"' if primary else ''
    return (f'<a{style} href="{E(url)}" aria-label="{E(label)} · {E(name)}">'
            f'{E(label)} <span aria-hidden="true">↗</span></a>')


def legacy_reading(source, host, label, visits, total, unit):
    if source['status'] == 'ok' and host not in source['hosts']:
        return f'<span>{label} 未知</span>'
    row = reading(source, host)
    if row['status'] != 'observed':
        state = '暂无观测' if row['status'] == 'no-observations' else '不可用'
        return f'<span>{label} {state}</span>'
    return (f'<span>{label} 访问 <strong>{measured(row, row[visits])}</strong> '
            f'{unit} <strong>{measured(row, row[total])}</strong></span>')


def legacy_search_scope():
    latest = next((o for o in reversed(search['observations']) if o['status']=='reported'), None)
    if not latest:
        return '暂无 Google 组合报告。'
    scope = set(latest['scope'])
    parts = []
    if scope & product_hosts:
        parts.append(f'{len(scope & product_hosts)} 个新实验域名')
    if 'ai-lab.wiki-power.com' in scope:
        parts.append('AI Lab')
    return '最近一次有数据的 Google 组合报告覆盖 ' + '和 '.join(parts) + '，不含历史应用。'


def legacy_section():
    statuses={'public-entry':'公开入口已核验','early-access':'早期访问 · API 尚未上线','source-only':'公开源码 · 部署未核验'}
    cards=[]
    for p in legacy:
        links=[]
        if p['site']:
            links.append(legacy_link(p['name'], p['site'], '打开项目', primary=True))
        if p['repository']:
            links.append(legacy_link(p['name'], p['repository'], 'GitHub'))
        links.extend(legacy_link(p['name'], r['url'], r['label']) for r in p['links'])
        site_metrics = ''
        if p['site']:
            host = urlsplit(p['site']).hostname
            site_metrics += legacy_reading(legacy_traffic, host, 'RUM', 'visits', 'pageviews', '浏览')
            site_metrics += legacy_reading(legacy_edge, host, '24h Edge', 'edgeVisits', 'htmlResponses', 'HTML')
        if p['repository']:
            m = legacy_metrics['projects'][p['id']]
            if m['latestAttempt']['status'] == 'ok':
                last = m['observations'][-1]
                site_metrics += (f'<span>Stars <strong>{last["stars"]}</strong> '
                                 f'Forks <strong>{last["forks"]}</strong></span>')
            else:
                site_metrics += '<span>GitHub 不可用</span>'
        cards.append(f"""<article class="legacy-card" data-legacy="{E(p['id'])}">
          <div class="legacy-copy"><div class="legacy-meta"><small>{p['year']} · {E(p['category'])}</small><span class="legacy-state {E(p['status'])}">{statuses[p['status']]}</span></div>
          <h3>{E(p['name'])}</h3><p>{E(p['summary'])}</p><p class="quiet">{E(p['limitations'])}</p></div>
          <div class="legacy-links">{''.join(links)}</div><div class="legacy-metrics" role="group" aria-label="{E(p['name'])} 公开观测">{site_metrics}</div>
        </article>""")
    return f"""<section id="legacy" class="section">
      <div class="heading"><h2>历史应用 <span class="count">{len(legacy)} 个项目</span></h2><small>已公开作品 · 独立基线</small></div>
      <p class="legacy-intro">此前开发的工具、实验与公开作品。仅收录已核验的公开入口或源码，按年代展示，不计入上方的新实验及发行目录。早期访问不代表产品已可用。</p>
      <div class="legacy-grid">{''.join(cards)}</div>
      <div class="legacy-observation quiet">
        <p>浏览器 RUM · {window_label(legacy_traffic)}</p>
        <p>边缘 Edge · {window_label(legacy_edge)}</p>
        <p>GitHub 核查于 {stamp(legacy_metrics['lastAttemptAt'])}，以上均为北京时间。累计值仅作历史基线。访问可能包含维护者和机器人，不能据此判断独立用户数。{legacy_search_scope()} <a class="text-link" href="/methodology/">指标口径 →</a></p>
      </div>
    </section>"""

homepage=f'''<section class="intro">
  <h1 lang="en">AI Lab</h1>
  <p>用 AI 开发独立工具、运营内容实验，公开可核验的增长记录。</p>
  <div class="links">
    <a class="button primary" href="#experiments">浏览实验 <span aria-hidden="true">↓</span></a>
    <a class="button ink" href="/tools/">按任务找工具 <span aria-hidden="true">→</span></a>
    <a class="button" href="#growth">查看增长 <span aria-hidden="true">↓</span></a>
    <a class="button" href="#legacy">历史应用 <span aria-hidden="true">↓</span></a>
  </div>
</section>
<section id="experiments" class="section">
  <div class="heading"><h2>实验目录 <span class="count">{len(projects)} 款工具 · 1 个内容实验</span></h2>
    <div class="links"><small>内容实验独立展示 · 工具最新上线优先</small>{catalog_link}{release_link}</div></div>
  <section id="editorial" aria-label="内容运营实验">{editorial_card(editorial_project)}</section>
  <div class="projects">{''.join(project_card(p) for p in projects)}</div>
</section>
<section id="growth" class="section">
  {growth_intro()}
  {traffic_section()}
  <section class="search-panel" id="search">{search_section()}</section>
  {github_section()}
  {growth_panel(editorial_project)}
</section>
{legacy_section()}
<section id="research" class="section">
  <div class="heading"><h2>研究目录</h2><small>独立收录，不计入实验统计</small></div>
  {''.join(directory_card(d) for d in directories)}
</section>'''
itemlist={'@type':'ItemList','itemListElement':[{'@type':'ListItem','position':i+1,'item':{'@type':'SoftwareApplication','name':p['name'],'url':p['site'],'description':p['english'],'applicationCategory':'UtilitiesApplication'}} for i,p in enumerate(projects)]}
write(Path('index.html'),layout('AI 辅助产品实验','Power 的公开 AI Lab，汇总真实可用的独立工具、内容运营实验与可核验增长记录。','/',homepage,itemlist))
write(Path('en/index.html'),layout('Independent tools by Power',
    'Find independent tools, browse editorial experiments and inspect separately recorded, verifiable public metrics.',
    '/en/',discovery(projects,editorial_card(editorial_project,True))+english_growth()+archive(legacy,directories),itemlist))
write(Path('tools/index.html'), layout('按任务找工具 · Find a tool',
    '按任务选择工具，核对需要的文件、联网范围和限制，直接打开网页或查看本地 CLI 与 MCP 用法。',
    '/tools/', task_page))
for p in projects:
    m=metrics['projects'][p['id']]
    attempt=m['latestAttempt']
    asset=artifacts[p['id']]
    availability='' if asset else '<span id="offline">暂无已核验的离线安装包。</span>'
    history=m['observations']
    checked=stamp(attempt['observedAt']) if attempt['observedAt'] else '待首次采集'
    if attempt['observedAt'] and status(p)!='ok':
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
      <div><dt>首次上线</dt><dd><time datetime="{p['launch']}">{date_label(p['launch'])}</time></dd></div>
      <div><dt>源码最近推送（北京时间）</dt><dd>{pushed(p)}</dd></div>
      <div><dt>GitHub 检查（北京时间）</dt><dd>{checked}</dd></div>
    </dl>
    <section class="detail-info">
      <div><h2>主要功能</h2>
        <ul>{''.join('<li>'+E(c)+'</li>' for c in p['capabilities'])}</ul>
        <div class="links">{project_links(p)}</div>
      </div>
      <div><h2>使用限制</h2><ul>{''.join('<li>'+E(c)+'</li>' for c in p['limits'])}</ul>
        <p class="quiet">{E(GUIDES[p['id']].note)}{availability}</p>
        <div class="links">{catalog_link}{release_link}</div>
      </div>
    </section>
    {release_section(p['id'])}
    {project_example(p)}
    {project_traffic(p)}
    <section class="section">
      <div class="heading"><h2>GitHub 增长观测</h2><a href="{E(m['source'])}" class="text-link">GitHub API <span aria-hidden="true">↗</span></a></div>
      {f'<p class="quiet">当前指标不可用。{last_success(p)}。</p>' if status(p)!='ok' else ''}
      <dl class="summary">{trend}</dl>
      <div class="heading history-title"><h3>每日观测</h3><small>{len(history)} 个观测日</small></div>
      {observation_table(history)}
      <p class="quiet">北京时间每日最后一次成功快照，当日数据截至检查时。</p>
    </section>'''
    write(Path('projects')/p['id']/'index.html',layout(p['name'],p['description'],href(p),details,{'@type':'SoftwareApplication','name':p['name'],'url':p['site'],'description':p['english'],'applicationCategory':'UtilitiesApplication','datePublished':p['launch'],'codeRepository':p['repository']}))

# Editorial experiments have independent pages, not SoftwareApplication entries.
for language, route in (('zh-CN', ROUTE), ('en', ROUTE_EN)):
    english=language=='en'
    title=editorial_project['englishName'] if english else editorial_project['name']
    desc=('Daily maker digest and clearly sourced editorial and audience observations.' if english else '每日创客精选栏目，独立记录内容进度与可核验的受众观测。')
    write(Path(route.lstrip('/'))/'index.html',layout(title,desc,route,editorial_detail(editorial_project,english),{
      '@type':'CreativeWorkSeries','name':title,'url':DOMAIN+route,'description':desc,'inLanguage':'zh-CN'}))

method=f'''<a class="breadcrumb" href="/#growth">← 返回增长观测</a>
<article class="method">
  <h1>数据说明</h1>
  <p class="description">增长观测分别列出浏览器流量、边缘请求、Google 搜索表现和 GitHub 公开仓库数据。访问、独立用户、实际工具使用和付费是不同指标。</p>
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
      <div><dt>边缘访问</dt><dd>Cloudflare <code>httpRequestsAdaptiveGroups</code> 的 <code>sum.visits</code> 按 HTTP Referer 与请求主机的关系判断入口。未过滤机器人，可能包含大量爬虫、维护者和测试请求。与浏览器访问的时间窗口及计数方法不同，不相加或互作转化率。</dd></div>
      <div><dt>HTML 响应</dt><dd>边缘查询仅覆盖公开名单中的主机，取连续 24 小时内 <code>requestSource=eyeball</code>、HTTP 200 且内容类型为 HTML 的响应数。无需浏览器执行脚本，也可覆盖 CSP 限制 RUM 的站点。无法据此判断页面是否呈现或工具是否使用成功。</dd></div>
      <div><dt>流量来源</dt><dd>仅将来源聚合成类别；搜索和 AI 引荐仅依据来源域，不代表所有搜索或 AI 推荐。没有引荐信息的流量不能断定为真实独立用户。</dd></div>
      <div><dt>Google 搜索展示与点击</dt><dd>Search Console 网页搜索及生成式 AI 功能报告，按当次报告列明的公开域名过滤。生成式 AI 展示和 AI 引荐均不能证实引用。组合汇总不代表各单站的完整数据，数据存在延迟，过滤可能不完整；报告日期早于上线的零值只作为历史基线。</dd></div>
      <div><dt>首次上线</dt><dd>工具首次公开可用的日期，可能与仓库创建日期不同。</dd></div>
      <div><dt>源码最近推送</dt><dd>GitHub 的 <code>pushed_at</code> 记录推送时间，网站部署时间可能不同。</dd></div>
    </dl>
  </section>
  <section class="method-block">
    <h2>如何计算变化</h2>
    <div>
      <p>每个仓库按北京时间保留每天最后一次成功观测。Stars 净变化等于最新数值减去 7 天或 30 天前的数值，缺少对应日期的记录时显示“基线不足”。</p>
      <p>0 为观测值或净变化为零。≈ 表示检测到采样，包括估计为零的情况。RUM 只加总有记录的工具，任一项有采样时合计也标 ≈。AI Lab 和机会库单列。Cloudflare 窗口用北京时间，含起点、不含终点。Google 报告日期按表中时区。</p>
      <p>“暂无观测”表示查询成功但没有返回记录。“不可用”表示读取失败或不在本次数据范围，历史快照独立标注时间展示，不视为当前值，不计入新增。“未采集”表示没有测量该项。所有数字均为标注时间的快照。</p>
      <p>只有仓库计数完整时才显示合计。待首次采集或读取失败时，该仓库的当前指标和合计显示“不可用”，历史记录保留原日期。</p>
    </div>
  </section>
  <section class="method-block">
    <h2>什么不被记录</h2>
    <div>
      <p>网站流量与搜索部分只使用现有的 Cloudflare 聚合数据和 Google 组合报告，不保存访客身份、IP、原始引荐地址、请求路径、用户文档或搜索词。独立用户数、实际工具完成次数和收入尚未采集。</p>
      <p>RUM 每日按 UTC 分组，未结束的日期标记为“未完”，缺少记录的日期不补零。自适应采样可能漏掉少量访问，RUM 查询检测到采样时会缩短查询窗口重试。边缘查询使用独立的 24 小时窗口。</p>
      <p>研究目录单独记录公开档案条数和检查时间。条数仅表示收录规模，不计入产品数或增长统计。</p>
      <p><a class="text-link" href="{ROUTE}">内容运营实验 →</a> 独立记录作者确认的最新发表期号、官方草稿列表的待发快照、授权官方报告的栏目受众汇总（关注人数为账号级数据）。期号不是累计发表数；未发表草稿不算文章。数据不可用保持不可用，不混入工具流量、GitHub 或收入。</p>
    </div>
  </section>
  <section class="method-block">
    <h2>数据来源</h2>
    <div>
      <p>每次从 GitHub API 读取数据时都会核对仓库的公开状态。最近检查时间为 {stamp(metrics['lastAttemptAt'])}（北京时间）。</p>
      <div class="links"><a class="text-link" href="https://developers.cloudflare.com/web-analytics/data-metrics/high-level-metrics/">Cloudflare RUM ↗</a>
        <a class="text-link" href="{EDGE["source"]}">Cloudflare 边缘统计 ↗</a>
        <a class="text-link" href="https://developers.cloudflare.com/analytics/faq/graphql-api-inconsistent-results/">自适应采样 ↗</a>
        <a class="text-link" href="https://support.google.com/webmasters/answer/7576553">Search Console ↗</a></div>
      <div class="links"><a class="button primary" href="/data.json">公开数据 JSON</a><a class="text-link" href="https://docs.github.com/en/rest/repos/repos#get-a-repository">GitHub API 文档 <span aria-hidden="true">↗</span></a></div>
    </div>
  </section>
</article>'''
write(Path('methodology/index.html'),layout('增长数据口径','查看 AI Lab 的公开指标来源、定义、观测日期及缺失值规则。','/methodology/',method))
paths=['/','/en/','/tools/']+[href(p) for p in projects]+[ROUTE, ROUTE_EN, '/methodology/']
write(Path('sitemap.xml'),'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>'+DOMAIN+x+'</loc></url>' for x in paths)+'</urlset>')
write(Path('robots.txt'),'User-agent: *\nAllow: /\nSitemap: '+DOMAIN+'/sitemap.xml\n')
write(Path('tool-catalog.json'),json.dumps(catalog,ensure_ascii=False,indent=2)+'\n')
write(Path('release-catalog.json'),json.dumps(releases,ensure_ascii=False,indent=2)+'\n')

def experiment_link(p):
    tool=tools[p['id']]
    asset=artifacts[p['id']]
    release=f'[Offline release {asset["tag"]}]({asset["releaseUrl"]})' if asset else 'No verified offline artifact'
    if p['id']=='job-radar':
        release+=(f'. Fixed job snapshot ({asset["snapshotDate"]} UTC), {asset["snapshotRecords"]} records '
                  f'from {asset["snapshotBoards"]} boards. Verify openings with employers')
    descriptor=f'[Tool descriptor]({tool["descriptor"]})' if tool['descriptor'] else 'Documentation only, no verified descriptor'
    if p['id'] in BROWSER_ONLY:
        return (f'- [{p["name"]}]({tool["projectPage"]}): {p["english"]} {tool["limitations"]} '
                f'[Live tool]({tool["site"]}), [source]({tool["repository"]}). {descriptor}. {release}.\n')
    return (f'- [{p["name"]}]({tool["projectPage"]}): {p["english"]} '
            f'[Live tool]({tool["site"]}), [source]({tool["repository"]}), '
            f'[documentation]({tool["documentation"]}). {descriptor}. {release}.\n')

legacy_llms=''.join(f'- [{p["name"]}]({p["site"] or p["repository"]}): {p["summary"]} Status: {p["status"]}; {p["limitations"]}'+chr(10) for p in legacy)
write(Path('llms.txt'),f'''# Power AI Lab

Public AI-assisted product experiments. Verified repository metrics are distinct from adoption.

## Tool discovery
- [English home]({DOMAIN}/en/): Browse tools by task and entry language, newest first. [Public metrics and limitations in English]({DOMAIN}/en/#growth).
- [Find a tool by task]({DOMAIN}/tools/): Human-readable Chinese and English starting points, input requirements, limitations and local setup examples.
- [Task and tool catalog (JSON)]({DOMAIN}/tool-catalog.json): Match tasks to browser, local CLI or local MCP workflows. Check network access, writes and limitations before use.
- [Offline release catalog (JSON)]({DOMAIN}/release-catalog.json): GitHub source releases, archives, checksums and verification dates. SHA-256 checks integrity only. Review permissions before manual installation. No automatic dispatch.
- Discovery only. AI Lab does not host remote MCP, install tools or run them. Confirm details with each product's documentation and published descriptor where available. Source changes may precede deployment.

## Experiments
{''.join(experiment_link(p) for p in projects)}
## Editorial experiments (separate from software tool discovery and adoption)
- [Today Tinker]({DOMAIN}{ROUTE_EN}): Chinese-language daily maker digest, publisher-confirmed issue ordinal, official draft-queue snapshot and separate audience observations. Missing official analytics are unavailable, not zero. This is not an installable tool.

## Historical public projects (separate from verified experiments)
{legacy_llms}
## Research directories
{''.join(f'- [{d["name"]}]({d["site"]}): public research archive, distinct from product experiments.' for d in directories)}

## Data
- [Growth observations]({DOMAIN}/#growth)
- [Methodology]({DOMAIN}/methodology/)
- [Raw snapshots]({DOMAIN}/data.json)
Independent 24-hour edge visits and HTTP 200 HTML responses may include crawlers. Do not combine with browser counts. Google reports cover only the listed host group and do not establish AI citations. Traffic snapshots contain aggregate Cloudflare RUM visits and page loads (adaptive sampling may estimate totals and miss rare traffic; not unique users, may include owner/QA). Verified tool completions and revenue are unmeasured.
''')
write(Path('data.json'),json.dumps({'projects':projects,'editorialProjects':editorial['projects'],'directories':directories,'metrics':metrics,'traffic':traffic,'edgeTraffic':edge,'search':search,'legacyProjects':legacy,'legacyMetrics':legacy_metrics,'legacyTraffic':legacy_traffic,'legacyEdgeTraffic':legacy_edge},ensure_ascii=False,indent=2)+'\n')
write(Path('icon.svg'),'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" rx="10" fill="#ffcc00"/><g transform="translate(4 4)">'+icon().split('>')[1].split('</svg')[0]+'</g></svg>' if False else '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" rx="10" fill="#fc0"/><path fill="#201c18" d="M8 8h9v9H8zm15 0h9v9h-9zM8 23h9v9H8zm15 0h9v9h-9z"/><path stroke="#201c18" stroke-width="2" d="M20 12v16M12 20h16"/></svg>')
shutil.copyfile(ROOT/'src/style.css',OUT/'style.css')
shutil.copytree(ROOT/'src/assets',OUT/'assets',dirs_exist_ok=True)
print(f'Built {len(paths)} public pages, {len(projects)} validated projects.')
