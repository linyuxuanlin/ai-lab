"""Separate offline registry, strict aggregate-only publication boundary for editorial experiments."""
from datetime import date, datetime
from zoneinfo import ZoneInfo
from html import escape
from public_data import strict_json

ROUTE = '/projects/today-tinker/'
ROUTE_EN = '/en/projects/today-tinker/'
IDENTITY = ('today-tinker', '今天折腾点啥', 'Today Tinker', 'editorial-experiment', 'active')
METRICS = ('reads', 'readers', 'likes', 'wows', 'shares', 'favorites', 'followers')
LABELS = dict(zip(METRICS, ('阅读次数', '阅读人数', '点赞', '在看', '分享', '收藏', '账号关注人数')))
EN_LABELS = dict(zip(METRICS, ('Reads', 'Readers', 'Likes', 'Wows', 'Shares', 'Saves', 'Account followers')))
REASONS = {
    'official-analytics-permission-unavailable': ('官方统计接口未授权，尚无经核验的受众数据。', 'Official analytics are not authorized; audience measures have not been verified.'),
    'official-report-unavailable': ('官方报告暂不可用。', 'Official report is currently unavailable.'),
    'no-authorized-report': ('尚未取得经授权的官方报告。', 'No authorized official report has been obtained.'),
}


def exact(row, *keys):
    if not isinstance(row, dict) or row.keys() != set(keys):
        raise ValueError('Unexpected editorial fields; only reviewed aggregate data may be exported')


def shanghai_today():
    return datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()


def day(value, today=None):
    try:
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError
        if value > (today or shanghai_today()):
            raise ValueError
    except (ValueError, TypeError):
        raise ValueError('Invalid or future editorial observation date') from None
    return value


def counter(value):
    return type(value) is int and 0 <= value <= 10 ** 15


def validate(data, today=None):
    exact(data, 'schemaVersion', 'projects')
    if type(data['schemaVersion']) is not int or data['schemaVersion'] != 1:
        raise ValueError('Invalid editorial schema version')
    projects = data['projects']
    if not isinstance(projects, list) or len(projects) != 1:
        raise ValueError('Unapproved editorial projects')
    p = projects[0]
    exact(p, 'id', 'name', 'englishName', 'type', 'status', 'addedDate', 'publication', 'draftQueue', 'audience')
    if tuple(p[k] for k in ('id', 'name', 'englishName', 'type', 'status')) != IDENTITY:
        raise ValueError('Unapproved editorial identity')
    day(p['addedDate'], today)
    publication, drafts = p['publication'], p['draftQueue']
    exact(publication, 'latestEditionOrdinal', 'asOfDate', 'source')
    if (not counter(publication['latestEditionOrdinal']) or publication['latestEditionOrdinal'] == 0
            or publication['source'] != 'owner-confirmed'):
        raise ValueError('Invalid editorial publication confirmation')
    day(publication['asOfDate'], today)
    exact(drafts, 'count', 'asOfDate', 'source')
    if not counter(drafts['count']) or drafts['source'] != 'official-draft-list':
        raise ValueError('Invalid editorial draft queue observation')
    day(drafts['asOfDate'], today)
    audience = p['audience']
    exact(audience, 'latestAttempt', 'observations')
    attempt = audience['latestAttempt']
    if not isinstance(attempt, dict):
        raise ValueError('Invalid editorial audience attempt')
    status = attempt.get('status')
    if status == 'unavailable':
        exact(attempt, 'status', 'asOfDate', 'reason')
        if not isinstance(attempt['reason'],str) or attempt['reason'] not in REASONS:
            raise ValueError('Unapproved audience failure reason')
    elif status == 'reported':
        exact(attempt, 'status', 'asOfDate')
    else:
        raise ValueError('Invalid audience status')
    day(attempt['asOfDate'], today)
    if not isinstance(audience['observations'], list):
        raise ValueError('Invalid audience history')
    seen = set()
    last = None
    for report in audience['observations']:
        exact(report, 'startDate', 'endDate', 'observedDate', 'source', 'scope', 'metrics')
        start, end, observed = (day(report[key], today) for key in ('startDate', 'endDate', 'observedDate'))
        if not start <= end <= observed <= attempt['asOfDate']:
            raise ValueError('Invalid audience report period')
        if report['source'] != 'authorized-official-aggregate' or report['scope'] != 'series-and-account-followers':
            raise ValueError('Unapproved editorial audience source/scope')
        exact(report['metrics'], *METRICS)
        values = list(report['metrics'].values())
        if not any(v is not None for v in values) or not all(v is None or counter(v) for v in values):
            raise ValueError('Invalid or empty editorial audience report')
        reads, readers = report['metrics']['reads'], report['metrics']['readers']
        if reads is not None and readers is not None and readers > reads:
            raise ValueError('Readers exceed reads in the same period')
        key = (start, end, observed)
        if key in seen or (last is not None and key[2] < last):
            raise ValueError('Duplicate or disordered editorial audience observations')
        seen.add(key)
        last = observed
    if status == 'reported' and (last is None or last != attempt['asOfDate']):
        raise ValueError('Reported audience status requires matching report date')
    return data


def load_editorial(path):
    return validate(strict_json(path.read_text()))


def date_html(d):
    return f'<time datetime="{d}">{d.replace("-", ".")}</time>'


def current_report(p):
    audience = p['audience']
    if audience['latestAttempt']['status'] != 'reported':
        return None
    return max(audience['observations'], key=lambda r: (r['endDate'],r['observedDate'],r['startDate']))


def metric_value(report, key, english=False):
    value = report['metrics'][key] if report else None
    if value is None:
        return '<dd class="unmeasured">'+('Unavailable' if english else '不可用')+'</dd>'
    return f'<dd>{value}</dd>'


def series_available(report):
    return bool(report and any(report['metrics'][k] is not None for k in METRICS if k != 'followers'))


def metrics_html(p, english=False):
    labels = EN_LABELS if english else LABELS
    report = current_report(p)
    return ''.join(f'<div><dt>{label}</dt>{metric_value(report, key, english)}</div>'
                   for key,label in labels.items())


def audience_status(p, english=False):
    attempt = p['audience']['latestAttempt']
    report = current_report(p)
    if report:
        period = f'{date_html(report["startDate"])} – {date_html(report["endDate"])}'
        prefix = '' if series_available(report) else ('Series metrics unavailable; ' if english else '栏目指标不可用；')
        return prefix + (f'Authorized official aggregate · report period {period} · observed {date_html(report["observedDate"])} · last checked {date_html(attempt["asOfDate"])}' if english else
                f'经授权的官方汇总 · 报告区间 {period} · 观测于 {date_html(report["observedDate"])} · 最后核查于 {date_html(attempt["asOfDate"])}')
    reason = REASONS[attempt['reason']][int(english)]
    return f'{reason} {"Checked" if english else "核查于"} {date_html(attempt["asOfDate"])}'


def operation_stats(p, english=False):
    publication, drafts = p['publication'], p['draftQueue']
    return f'''<dl class="editorial-operations">
      <div><dt>{'Latest published issue number' if english else '最新发表期号'}</dt><dd><strong>{publication['latestEditionOrdinal']}</strong><small>{'Owner-confirmed; not total published' if english else '作者确认；非累计发文数'} · {date_html(publication['asOfDate'])}</small></dd></div>
      <div><dt>{'Draft queue' if english else '官方草稿列表'}</dt><dd><strong>{drafts['count']}</strong><small>{'Official draft-list snapshot' if english else '官方草稿列表快照'} · {date_html(drafts['asOfDate'])}</small></dd></div>
    </dl>'''


def editorial_card(p, english=False):
    title = p['englishName'] if english else p['name']
    route = ROUTE_EN if english else ROUTE
    desc = ('A daily maker digest: practical hardware projects, playful experiments and useful software, with source links and human publication review.' if english else
            '每日精选可亲手体验的创客项目：硬件、好玩的体验与实用软件；核对来源、图片与关键限制，人工确认发表。')
    status = 'Audience observation available' if series_available(current_report(p)) else 'Audience metrics unavailable'
    if not english: status = '已有受众数据观测' if series_available(current_report(p)) else '受众数据暂不可用'
    return f'''<article class="editorial-card" data-editorial="{p['id']}">
      <div class="editorial-copy"><p class="editorial-kicker">{'Editorial experiment · added' if english else '内容运营实验 · 收录于'} {date_html(p['addedDate'])}</p>
        <h3><a href="{route}">{escape(title)}</a></h3><p>{desc}</p></div>
      <div class="editorial-data">{operation_stats(p, english)}<div class="editorial-action">
        <small>{status}</small><a class="button" href="{route}">{'Growth record' if english else '增长记录'} <span aria-hidden="true">→</span></a>
      </div></div>
    </article>'''


def editorial_detail(p, english=False):
    title = p['englishName'] if english else p['name']
    other = ROUTE if english else ROUTE_EN
    back = '/en/#editorial' if english else '/#editorial'
    brief = ('A daily digest of maker projects, from approachable hardware builds to playful experiments and practical software.' if english else
             '每日精选可亲手体验的创客项目，从易上手的硬件制作、好玩的实验，到实用软件。')
    history = p['audience']['observations']
    labels = EN_LABELS if english else LABELS
    if history:
        rows = []
        for report in reversed(history):
            # Keep historical observations visible, never reuse them as current after a failed collection.
            entries = ''.join(f'<div><dt>{label}</dt>{metric_value(report, key, english)}</div>' for key,label in labels.items())
            rows.append(f'''<details class="editorial-history"><summary>{date_html(report['startDate'])} – {date_html(report['endDate'])} · {'Observed' if english else '观测于'} {date_html(report['observedDate'])}</summary><dl class="editorial-metrics">{entries}</dl></details>''')
        records = ''.join(rows)
    else:
        records = '<p class="quiet">No verified historical audience observations yet.</p>' if english else '<p class="quiet">尚无经核验的历史受众观测。</p>'
    method = ('Issue number is the latest ordinal confirmed by the publisher, not a count of all publications. Drafts are a distinct queue snapshot; they are not published articles or readers. Reads, readers, likes, wows, shares and saves describe the series and the displayed report period only; account followers are a separate point-in-time account measure at the period end. These are not website visits or software users. Only authorized official aggregates are accepted. Missing fields and failed reads stay unavailable; previous observations remain historical.' if english else
              '期号是作者确认的最新编号，不代表累计发表数量。待发草稿独立记录，不属于已发表文章或阅读人数。阅读次数、阅读人数、点赞、在看、分享、收藏只统计栏目及所示报告区间；账号关注人数是报告期末独立的账号级指标。它们不是网站访问或软件用户。只接收经过授权的官方汇总，缺失项或读取失败保持不可用，保留原历史观测。')
    routine = ('A daily editorial workflow selects projects, verifies sources and images, reviews copy, and prepares drafts. A draft does not count as a publication until confirmed. No private drafts, individual reader data, account identifiers or internal links are included in this registry.' if english else
               '每日工作流包括选题、来源和配图核对、文案审校及备稿，最终发表由人工确认。公开目录不包含草稿正文、读者个人数据、账号标识或内部地址。')
    return f'''<a class="breadcrumb" href="{back}">{'← Editorial experiment' if english else '← 返回内容运营实验'}</a>
      <section class="detail-hero editorial-hero"><div><p class="editorial-kicker">{'Editorial experiment · ongoing' if english else '内容运营实验 · 持续进行'}</p><h1>{escape(title)}</h1><p class="lead">{brief}</p></div>
      <div><p class="description">{routine}</p><div class="links"><a class="text-link" href="{other}" hreflang="{'zh-CN' if english else 'en'}">{'中文' if english else 'English'}</a><a class="text-link" href="/data.json">{'Public JSON' if english else '公开 JSON'}</a></div></div></section>
      <section class="section" aria-labelledby="editorial-progress"><h2 id="editorial-progress">{'Editorial progress' if english else '内容进度'}</h2>{operation_stats(p, english)}</section>
      <section class="section" id="editorial-audience"><h2>{'Audience growth' if english else '受众增长观测'}</h2><p class="window">{audience_status(p, english)}</p><dl class="editorial-metrics">{metrics_html(p, english)}</dl>
      <p class="quiet">{method}</p><div class="heading history-title"><h3>{'Historical observations' if english else '历史观测'}</h3></div>{records}</section>'''


def growth_panel(p, english=False):
    route = ROUTE_EN if english else ROUTE
    return f'''<section class="editorial-growth" id="editorial-growth">
      <div class="heading"><h3>{'Content audience · Today Tinker' if english else '内容受众 · 今天折腾点啥'}</h3><a class="text-link" href="{route}#editorial-audience">{'Observation record' if english else '观测记录'} →</a></div>
      <p class="window">{audience_status(p, english)}</p>
      <dl class="editorial-metrics">{metrics_html(p, english)}</dl>
      <p class="quiet">{'Series aggregate; followers are account-level. Kept separate from website traffic and product adoption.' if english else '栏目汇总；关注人数是账号级指标。与网站流量、工具采用等独立统计。'}</p>
    </section>'''
