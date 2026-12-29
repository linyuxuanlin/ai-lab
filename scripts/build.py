#!/usr/bin/env python3
"""Prerender a public static site solely from curated facts and public observations."""
from pathlib import Path
import json, shutil, html
from datetime import datetime, timedelta
from refresh import validate_projects, COUNTERS
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'public'; DOMAIN='https://ai-lab.wiki-power.com'
E=lambda s:html.escape(str(s),quote=True)
projects=validate_projects(json.loads((ROOT/'data/projects.json').read_text()))
metrics=json.loads((ROOT/'data/metrics.json').read_text())
assert metrics["schemaVersion"]==1 and set(metrics['projects'])=={p['id'] for p in projects}
P={p['id']:p for p in projects}
directories=json.loads((ROOT/'data/directories.json').read_text())
assert len({d['id'] for d in directories})==len(directories)
for d in directories:
    assert d['type']=='research-directory' and d['status']=='live'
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
check()
def current(p):
    hist=metrics['projects'][p['id']]['observations'];return hist[-1] if hist else None
def status(p):
    return metrics['projects'][p['id']]['latestAttempt']['status']
def fmt_time(at):
    return datetime.fromisoformat(at.replace('Z','+00:00')).__add__(timedelta(hours=8)).strftime('%Y.%m.%d %H:%M')
def val(p,k):
    o=current(p);return str(o[k]) if o and status(p)=='ok' else '—'
def stale(p):
    o=current(p);return f'最近成功：{E(fmt_time(o["observedAt"]))}' if o and status(p)!='ok' else ''
def date_label(date):return date.replace('-','.')
def delta(p,k,days):
    hist=metrics['projects'][p['id']]['observations']
    if not hist or status(p)!='ok':return '不可用'
    last=hist[-1]; target=datetime.fromisoformat(last['date'])-timedelta(days=days)
    # Exact interval only: do not substitute incomparable shorter periods.
    prior=next((o for o in hist if o['date']==target.date().isoformat()),None)
    return f"{last[k]-prior[k]:+d}" if prior else '待积累'
def href(p):return '/projects/'+p['id']+'/'
def icon():
    return '''<svg aria-hidden="true" viewBox="0 0 32 32" width="26" height="26"><path fill="currentColor" d="M4 4h9v9H4zM19 4h9v9h-9zM4 19h9v9H4z"/><path fill="currentColor" d="M19 19h9v9h-9z" opacity=".32"/><path stroke="currentColor" stroke-width="1.8" d="M16 8v16M8 16h16"/></svg>'''
def layout(title,desc,path,body,schema=None):
    canonical=DOMAIN+path
    graph={"@context":"https://schema.org","@type":"WebSite","name":"Power AI Lab","url":DOMAIN+"/","inLanguage":"zh-CN","description":"公开 AI 辅助产品实验、研究目录及可验证指标。"}
    if schema: graph={"@context":"https://schema.org","@graph":[{k:v for k,v in graph.items() if k!="@context"},schema]}
    schema_json=json.dumps(graph,ensure_ascii=False).replace(chr(60),chr(92)+"u003c")
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>{E(title)} | AI Lab</title><meta name="description" content="{E(desc)}"><link rel="canonical" href="{canonical}"><meta property="og:type" content="website"><meta property="og:title" content="{E(title)} | AI Lab"><meta property="og:description" content="{E(desc)}"><meta property="og:url" content="{canonical}"><link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="stylesheet" href="/style.css"><script type="application/ld+json">{schema_json}</script></head><body>
<a class="skip" href="#main">跳到主要内容</a><header class="top"><div class="nav shell"><a class="brand" href="/" aria-label="Power AI Lab 首页">{icon()}<span>AI Lab<span class="brand-sub"> / Power</span></span></a><nav aria-label="主导航"><a href="/#experiments">实验</a><a href="/#growth">增长</a><a href="/methodology/">数据说明</a></nav></div></header>
<main id="main" class="shell">{body}</main><footer class="shell footer"><div class="footbrand">{icon()}<span>Power AI Lab</span></div><div>独立探索 · 公开记录 · 开源工具</div><div class="footlinks"><a href="/methodology/">数据口径</a><a href="/data.json">公开 JSON</a></div></footer></body></html>'''
def project_card(p):
    o=current(p);cat=' · '.join(p['themes'])
    return f'''<article class="project"><div class="project-visual"><img src="/assets/{E(p['image'])}" alt="{E(p['imageAlt'])}" width="800" height="450"><span class="plate-no">{p['index']} <span>/</span> {E(p['category'])}</span></div><div class="project-copy"><div class="project-title"><h3><a href="{href(p)}">{E(p['name'])}</a></h3><span class="state"><span class="status-dot"></span> 已上线</span></div><p class="lead">{E(p['subtitle'])}</p><p class="description">{E(p['description'])}</p><div class="themes">{E(cat)}</div><div class="links"><a class="button" href="{E(p['site'])}">打开工具 <span aria-hidden="true">↗</span></a><a class="text-link" href="{href(p)}">项目记录 <span aria-hidden="true">→</span></a><a class="text-link muted" href="{E(p['repository'])}">GitHub ↗</a></div></div></article>'''
def directory_card(d):
    coverage=d['coverage']
    count=coverage.get('recordCount')
    ok=coverage['status']=='ok'
    observed=coverage.get('observedAt')
    label=('最近成功检查' if not ok else '检查时间')
    return f'''<article class="directory-card"><div><div class="directory-type">RESEARCH / 研究目录</div><h3>{E(d['name'])} <span class="state"><span class="status-dot"></span> 已上线</span></h3><p class="lead">{E(d['subtitle'])}</p><p class="directory-desc">{E(d['description'])}</p><a class="button" href="{E(d['site'])}" rel="nofollow">打开档案 ↗</a></div><div class="directory-metric"><small>公开收录记录</small><strong>{count if ok else '—'}</strong><span>{label}：{fmt_time(observed) if observed else '未验证'} CST</span><span>档案规模，不是付费产品数量</span><span>使用量、收入未采集</span></div></article>'''
def metric_table(items,legend=True):
    rows=[]
    for p in items:
        rows.append(f'''<tr><th scope="row"><a href="{href(p)}">{E(p['name'])}</a><small>{E(stale(p)) or E(date_label(current(p)['date'])) if current(p) else '无成功观测'}</small></th><td>{val(p,'stars')}</td><td>{val(p,'forks')}</td><td>{val(p,'openIssuesAndPullRequests')}</td><td>{val(p,'releases')}</td><td>{delta(p,'stars',7)}</td></tr>''')
    return '<div class="table-wrap" tabindex="0" role="region" aria-label="GitHub 公开指标表"><table><thead><tr><th scope="col">实验</th><th scope="col">Stars</th><th scope="col">Forks</th><th scope="col">开放议题/PR</th><th scope="col">Releases</th><th scope="col">7 日 Stars 变化</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'
def write(path,content):
    full=OUT/path; full.parent.mkdir(parents=True,exist_ok=True);full.write_text(content,encoding='utf-8')
def total(k):
    return str(sum(current(p)[k] for p in projects)) if all(current(p) and status(p)=='ok' for p in projects) else '—'
days=sorted({o['date'] for m in metrics['projects'].values() for o in m['observations']})
homepage=f'''<section class="intro"><div><h1>AI Lab<span class="period">.</span></h1><p class="intro-title">从想法到可用的产品实验。</p><p class="intro-desc">在这里记录 AI 辅助打造的独立工具与研究目录。每个实验开放使用，并以可验证的数据记录迭代与增长。</p><a class="button primary" href="#experiments">浏览实验 <span aria-hidden="true">↓</span></a></div><aside class="register"><p class="register-heading">当前实验档案<span> / LIVE</span></p><div class="register-big"><strong>{len(projects):02d}</strong><span>公开实验<br>另有 {len(directories)} 个研究目录</span></div><div class="register-meta"><span>开始记录</span><strong>{E(date_label(min(p["launch"] for p in projects)))}</strong><span>最近数据检查</span><strong>{E(fmt_time(metrics['lastAttemptAt']))} CST</strong></div></aside></section>
<section id="experiments" class="section"><div class="heading"><h2>实验目录 <span class="count">{len(projects):02d}</span></h2><span>从真实需求出发，发布可独立使用的工具。</span></div><div class="projects">{''.join(project_card(p) for p in projects)}</div></section>
<section id="research" class="section"><div class="heading"><h2>研究目录 <span class="count">{len(directories):02d}</span></h2><span>与实验分开记录；档案条数不是营收或产品数量。</span></div>{''.join(directory_card(d) for d in directories)}</section>
<section id="growth" class="section growth"><div class="heading"><h2>增长观测</h2><a class="text-link" href="/methodology/">如何定义增长 →</a></div><div class="growth-overview"><div><small>GitHub Stars 合计</small><strong>{total('stars')}</strong><span>公开收藏信号</span></div><div><small>Forks 合计</small><strong>{total('forks')}</strong><span>公开派生仓库</span></div><div><small>独立用户 / 实际使用</small><strong class="unknown">未采集</strong><span>测试行为不算用户</span></div><div><small>收入</small><strong class="unknown">未采集</strong><span>不以缺失值推断零</span></div></div>{metric_table(projects)}<div class="data-note"><span class="note-icon" aria-hidden="true">i</span><div><strong>{'已建立首个数据基线' if len(days)==1 else f'已记录 {len(days)} 个观测日'}</strong><p>{'目前只有首日观测，尚无法计算真实趋势。后续每日积累后比较同长度周期。' if len(days)==1 else '变化按实际相同周期公开计数计算；缺少对应日期则显示待积累。'} GitHub 指标不是产品用户量，网页访问、转化和收入未采集。</p></div><a href="/methodology/" class="text-link">查看数据说明 →</a></div></section>'''
itemlist={'@type':'ItemList','itemListElement':[{'@type':'ListItem','position':i+1,'item':{'@type':'SoftwareApplication','name':p['name'],'url':p['site'],'description':p['english'],'applicationCategory':'UtilitiesApplication'}} for i,p in enumerate(projects)]}
write(Path('index.html'),layout('AI 辅助产品实验','Power 的公开 AI Lab，汇总真实可用的独立工具、项目源码及可验证的 GitHub 增长指标。','/',homepage,itemlist))
for p in projects:
    o=current(p);m=metrics['projects'][p['id']];rows=''.join(f'<tr><th scope="row">{date_label(q["date"])}</th><td>{q["stars"]}</td><td>{q["forks"]}</td><td>{q["openIssuesAndPullRequests"]}</td><td>{q["releases"]}</td></tr>' for q in reversed(m['observations']))
    details=f'''<a class="breadcrumb" href="/#experiments">← 返回实验目录</a><section class="detail-hero"><div><div class="detail-index">{p['index']} / {E(p['category'])} <span class="state"><span class="status-dot"></span>已上线</span></div><h1>{E(p['name'])}<span class="period">.</span></h1><p class="intro-title">{E(p['subtitle'])}</p><p class="intro-desc">{E(p['description'])}</p><div class="links"><a class="button primary" href="{E(p['site'])}">打开工具 ↗</a><a class="button" href="{E(p['repository'])}">GitHub 源码 ↗</a></div></div><div class="detail-visual"><img src="/assets/{p['image']}" alt="{E(p['imageAlt'])}"><small>产品实际网页截图局部 · 2026.12.29</small></div></section>
<div class="timeline"><div><small>上线日期</small><strong>{date_label(p['launch'])}</strong></div><div><small>源码最近推送（CST）</small><strong>{fmt_time(o['pushedAt']) if o else '未验证'}</strong></div><div><small>公开观测日期（CST）</small><strong>{fmt_time(o['observedAt']) if o else '未验证'}</strong></div></div>
<section class="section detail-info"><div><h2>能力与用途</h2><ul class="plain-list">{''.join('<li>'+E(c)+'</li>' for c in p['capabilities'])}</ul><div class="links">{''.join('<a class="text-link" href="'+E(l['url'])+'">'+E(l['label'])+' ↗</a>' for l in p['links'])}</div></div><div><h2>使用边界</h2><ul class="plain-list">{''.join('<li>'+E(c)+'</li>' for c in p['limits'])}</ul></div></section>
<section class="section"><div class="heading"><h2>项目增长记录</h2><a href="{E(m['source'])}" class="text-link">原始 GitHub API ↗</a></div>{metric_table([p])}<div class="history-header"><h3>每日观测</h3><span>{len(m['observations'])} 个观测日 · 30 日 Stars 变化：{delta(p,'stars',30)}</span></div><div class="table-wrap" tabindex="0" role="region" aria-label="项目每日观测"><table><thead><tr><th>日期</th><th>Stars</th><th>Forks</th><th>开放议题/PR</th><th>Releases</th></tr></thead><tbody>{rows or '<tr><td colspan="5">暂无成功观测</td></tr>'}</tbody></table></div><p class="quiet">实际网站访问、独立用户、转化及收入未采集。公开源码数据不代表使用量。</p></section>'''
    write(Path('projects')/p['id']/'index.html',layout(p['name'],p['english'],href(p),details,{'@type':'SoftwareApplication','name':p['name'],'url':p['site'],'description':p['english'],'applicationCategory':'UtilitiesApplication','datePublished':p['launch'],'codeRepository':p['repository']}))
method=f'''<a class="breadcrumb" href="/#growth">← 返回增长观测</a><section class="method"><h1>数据说明<span class="period">.</span></h1><p class="intro-desc">只记录可核实的公开数据。实验已经上线，不代表已经有独立使用、收入或增长。</p><div class="method-block"><h2>什么被记录</h2><p>产品实验每次刷新从 GitHub REST API 读取明确允许公开的项目仓库，并核对仓库公开状态。研究目录单独收录其公开档案的记录数及观测时间，记录数并不代表付费产品、购买行为或收入。每天每个项目最多保留一条成功观测；同日刷新更新观测时间，不创建虚假趋势点。</p><dl class="definition"><dt>Stars</dt><dd>当前 GitHub 收藏数，可增也可减。</dd><dt>Forks</dt><dd>公开派生仓库计数，不代表实际活跃用户。</dd><dt>开放议题 / PR</dt><dd>GitHub open_issues_count 包含开放 Issue 和 Pull Request。</dd><dt>Releases</dt><dd>已发布的 release 数量，排除 draft，不等于 commit 数量。</dd><dt>源码最近推送</dt><dd>GitHub pushed_at，表示源码推送时间，不等于部署时间。</dd><dt>7 / 30 日变化</dt><dd>只有存在对应日期的成功观测才计算差值；否则显示待积累。不会补造缺失日期。</dd></dl></div><div class="method-block"><h2>什么不被记录</h2><p>当前未采集网站访问、独立用户、转化、收入或个人数据。部署检查、自动化测试和机器人流量不算真实用户。GitHub 接口失败时显示不可用，不将失败视为零；历史成功观测仍保留。</p></div><div class="method-block"><h2>原始数据</h2><p>最近检查：{fmt_time(metrics['lastAttemptAt'])}（北京时间）。日序列按北京时间分组。</p><div class="links"><a class="button primary" href="/data.json">公开数据 JSON ↗</a><a class="text-link" href="https://docs.github.com/en/rest/repos/repos#get-a-repository">GitHub API 文档 ↗</a></div></div></section>'''
write(Path('methodology/index.html'),layout('增长数据口径','查看 AI Lab 的公开指标来源、定义、观测日期及缺失值规则。','/methodology/',method))
paths=['/']+[href(p) for p in projects]+['/methodology/']
write(Path('sitemap.xml'),'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>'+DOMAIN+x+'</loc></url>' for x in paths)+'</urlset>')
write(Path('robots.txt'),'User-agent: *\nAllow: /\nSitemap: '+DOMAIN+'/sitemap.xml\n')
write(Path('llms.txt'),'# Power AI Lab\n\nPublic AI-assisted product experiments. Verified repository metrics are distinct from adoption.\n\n## Experiments\n'+''.join(f'- [{p["name"]}]({DOMAIN+href(p)}): {p["english"]} [Live tool]({p["site"]}), [source]({p["repository"]}).\n' for p in projects)+'\n## Research directories\n'+''.join(f'- [{d["name"]}]({d["site"]}): public research archive, distinct from product experiments.\n' for d in directories)+'\n## Data\n- [Methodology]('+DOMAIN+'/methodology/)\n- [Raw snapshots]('+DOMAIN+'/data.json)\nWebsite adoption and revenue are not collected.\n')
write(Path('data.json'),json.dumps({'projects':projects,'directories':directories,'metrics':metrics},ensure_ascii=False,indent=2)+'\n')
write(Path('icon.svg'),'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" rx="10" fill="#ffcc00"/><g transform="translate(4 4)">'+icon().split('>')[1].split('</svg')[0]+'</g></svg>' if False else '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><rect width="40" height="40" rx="10" fill="#fc0"/><path fill="#201c18" d="M8 8h9v9H8zm15 0h9v9h-9zM8 23h9v9H8zm15 0h9v9h-9z"/><path stroke="#201c18" stroke-width="2" d="M20 12v16M12 20h16"/></svg>')
shutil.copyfile(ROOT/'src/style.css',OUT/'style.css')
shutil.copytree(ROOT/'src/assets',OUT/'assets',dirs_exist_ok=True)
print(f'Built {len(paths)} public pages, {len(projects)} validated projects.')
