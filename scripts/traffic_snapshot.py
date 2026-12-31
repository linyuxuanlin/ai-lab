"""Shared contract for aggregate Cloudflare data retained and published by the site."""
import math
import re
from urllib.parse import urlsplit
from datetime import date, timedelta

from legacy_catalog import site_hosts
from public_data import DuplicateKey, instant, strict_json
from refresh import SH, validate_projects

RUM = {
    'source': 'https://developers.cloudflare.com/web-analytics/data-metrics/high-level-metrics/',
    'scope': 'RUM page loads and visits; adaptive sampling may estimate counts and miss rare observations. Not unique humans; owner and QA may be included',
    'dailyTimeZone': 'UTC',
    'botFilter': 'Cloudflare bot=0',
}
EDGE = {
    'source': 'https://developers.cloudflare.com/analytics/graphql-api/migration-guides/graphql-api-analytics/',
    'scope': 'HTTP 200 HTML edge responses and referer-based edge visits, requestSource=eyeball. May include bots, crawlers, owner and QA; adaptive sampling may estimate counts and omit rare events. Not unique people, tool usage, RUM, or revenue.',
}
HISTORY_DAYS = 90
CATEGORIES = ('direct', 'search', 'ai', 'social', 'internal', 'other')


def collector_hosts(root, legacy):
    """Both collectors use the same reviewed primary sites in each scope."""
    if legacy:
        hosts = site_hosts(root)
    else:
        projects = validate_projects(strict_json((root / 'data/projects.json').read_text()))
        hosts = {urlsplit(p['site']).hostname for p in projects}
        hosts.update(('ai-lab.wiki-power.com', 'opportunity.wiki-power.com'))
    if any(not re.fullmatch(r'[a-z0-9-]+\.wiki-power\.com', h) for h in hosts):
        raise ValueError('Unexpected hostname')
    return sorted(hosts)


def utc_window(start, end):
    begin, finish = instant(start), instant(end)
    if begin >= finish:
        raise ValueError('Empty or reversed window')
    return begin, finish


def rum_start(end):
    return (end - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)


def rum_day(value, begin, finish):
    if not isinstance(value, str):
        raise ValueError('Missing UTC day')
    day = date.fromisoformat(value)
    # A group may cover a partial UTC day. Midnight at the upper bound is excluded.
    last_day = (finish - timedelta(seconds=1)).date()
    if value != day.isoformat() or not begin.date() <= day <= last_day:
        raise ValueError('Invalid UTC day for window')
    return day


def counter(value):
    return type(value) is int and value >= 0


def check_counts(visits, total):
    if not counter(visits) or not counter(total) or visits > total:
        raise ValueError('Invalid traffic counters')


def check_sample(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 1:
        raise ValueError('Invalid sample interval')


def check_edge(row):
    if not isinstance(row, dict) or set(row) != {'status', 'edgeVisits', 'htmlResponses', 'sampleIntervalMax'}:
        raise ValueError('Unexpected edge fields')
    visits, count, sample = row['edgeVisits'], row['htmlResponses'], row['sampleIntervalMax']
    if row['status'] == 'observed':
        check_counts(visits, count)
        check_sample(sample)
    elif row['status'] != 'no-observations' or (visits, count, sample) != (None, None, None):
        raise ValueError('Invalid missing edge values')


def check_points(points, begin, end):
    if not isinstance(points, list):
        raise ValueError('Invalid RUM series')
    previous = None
    for point in points:
        if not isinstance(point, dict) or set(point) - {'date', 'visits', 'pageviews', 'sampleIntervalMax'}:
            raise ValueError('Unexpected RUM point')
        day = rum_day(point['date'], begin, end)
        if previous is not None and day <= previous:
            raise ValueError('Unordered or duplicate RUM days')
        previous = day
        check_counts(point['visits'], point['pageviews'])
        check_sample(point.get('sampleIntervalMax', 1))


def check_rum(row, start, end):
    fields = {'status', 'visits', 'pageviews', 'referrals', 'daily', 'history', 'sampleIntervalMax'}
    if not isinstance(row, dict) or set(row) - fields:
        raise ValueError('Unexpected RUM fields')
    # History includes completed days outside the current query and is not part of its totals.
    midnight = end.replace(hour=0, minute=0, second=0)
    history = row.get('history', [])
    check_points(history, midnight - timedelta(days=HISTORY_DAYS), midnight)
    daily = row['daily']
    check_points(daily, start, end)
    # A snapshot's finalized UTC days have one canonical observation.  If a
    # day is represented in both series they must agree before it can survive
    # a failed read and be carried into a later history-only observation.
    history_by_day = {point['date']: point for point in history}
    for point in daily:
        previous = history_by_day.get(point['date'])
        if previous is not None and (
                any(previous[k] != point[k] for k in ('visits', 'pageviews'))
                or previous.get('sampleIntervalMax', 1) != point.get('sampleIntervalMax', 1)):
            raise ValueError('Conflicting completed-day RUM history')
    visits, count, refs = row['visits'], row['pageviews'], row['referrals']
    if row['status'] == 'no-observations':
        if (visits, count, refs, daily, row.get('sampleIntervalMax')) != (None, None, None, [], None):
            raise ValueError('Invalid missing RUM values')
        return
    if row['status'] != 'observed' or not daily:
        raise ValueError('Missing RUM measurements')
    check_counts(visits, count)
    check_sample(row.get('sampleIntervalMax', 1))
    if (not isinstance(refs, dict) or set(refs) != set(CATEGORIES)
            or not all(counter(v) for v in refs.values()) or sum(refs.values()) != visits):
        raise ValueError('Invalid RUM referral visits')
    if max(p.get('sampleIntervalMax', 1) for p in daily) != row.get('sampleIntervalMax', 1):
        raise ValueError('Inconsistent RUM sampling')
    if any(sum(p[key] for p in daily) != row[key] for key in ('visits', 'pageviews')):
        raise ValueError('Inconsistent daily RUM totals')


def unavailable(kind, hosts, at):
    if kind == 'rum':
        rows = {h: dict(status='unavailable', pageviews=None, visits=None, referrals=None, daily=[]) for h in hosts}
    else:
        rows = {h: dict(status='unavailable', htmlResponses=None, edgeVisits=None, sampleIntervalMax=None) for h in hosts}
    return dict(RUM if kind == 'rum' else EDGE, schemaVersion=1, status='unavailable',
                observedAt=at, windowStart=None, windowEnd=None, hosts=rows)


def validate_success(data, kind, hosts):
    metadata = RUM if kind == 'rum' else EDGE
    fields = {'schemaVersion', 'status', 'observedAt', 'windowStart', 'windowEnd', 'hosts'}
    if (not isinstance(data, dict) or set(data) != fields | set(metadata)
            or type(data['schemaVersion']) is not int or data['schemaVersion'] != 1
            or data['status'] != 'ok' or any(data[k] != v for k, v in metadata.items())
            or not isinstance(data['hosts'], dict) or not data['hosts'] or not set(data['hosts']) <= set(hosts)):
        raise ValueError('Unexpected traffic snapshot')
    at = instant(data['observedAt'])
    start, end = utc_window(data['windowStart'], data['windowEnd'])
    if end > at:
        raise ValueError('Window ends after observation')
    at.astimezone(SH)  # The latest timestamp must also be representable in the page time zone.
    if kind == 'rum':
        if start != rum_start(end):
            raise ValueError('Invalid RUM window')
        for row in data['hosts'].values():
            check_rum(row, start, end)
    else:
        if end - start != timedelta(hours=24):
            raise ValueError('Invalid edge window')
        for row in data['hosts'].values():
            check_edge(row)
    return at


INVALID = (KeyError, TypeError, ValueError, OverflowError, RecursionError)


def load_snapshot(path, kind, hosts):
    """Reject invalid current successes. Discard invalid history before any export or time label."""
    try:
        data = strict_json(path.read_text())
    except DuplicateKey:
        # Ambiguous snapshots block a build. previous_success discards them on refresh.
        raise
    except (ValueError, RecursionError):
        # A damaged file may not even have a readable attempt time.
        return unavailable(kind, hosts, None)
    if not isinstance(data, dict) or data.get('status') != 'unavailable':
        validate_success(data, kind, hosts)
        return data

    old = data.pop('lastSuccessfulObservation', None)
    try:
        attempt = instant(data['observedAt'])
        if (type(data['schemaVersion']) is not int or not isinstance(data['hosts'], dict)
                or not set(data['hosts']) <= set(hosts) or data != unavailable(kind, data['hosts'], data['observedAt'])):
            raise ValueError('Invalid failed attempt')
    except INVALID:
        return unavailable(kind, hosts, None)
    if old is None:
        return data
    try:
        observed = validate_success(old, kind, hosts)
    except INVALID:
        return data
    if observed < attempt:
        data['lastSuccessfulObservation'] = old
    return data


def previous_success(path, kind, hosts, before):
    """Handle both the first failure and repeated failures without promoting an unverified file."""
    try:
        data = load_snapshot(path, kind, hosts)
        old = data if data['status'] == 'ok' else data.get('lastSuccessfulObservation')
        if old and instant(old['observedAt']) < instant(before):
            return old
    except (OSError, *INVALID):
        return None
    return None
