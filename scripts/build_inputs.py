"""Closed schemas for curated records copied into the offline public build."""
from datetime import date
from urllib.parse import urlsplit

from public_data import instant, strict_json
from refresh import ADOPTION, validate_projects
from refresh_directories import ALLOWED as DIRECTORY_SOURCES
from traffic_snapshot import counter


def fields(row, required, optional=frozenset()):
    if not isinstance(row, dict) or not required <= row.keys() <= required | optional:
        raise ValueError('Unexpected or missing public fields')


def array(value):
    if not isinstance(value, list):
        raise ValueError('Expected public array')
    return value


def strings(values):
    if not all(isinstance(value, str) for value in values):
        raise ValueError('Expected public text')


def day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError('Invalid public date')
    return value


def load_projects(path):
    projects = strict_json(path.read_text())
    text = {'id', 'index', 'name', 'subtitle', 'category', 'site', 'repository', 'repo', 'launch',
            'status', 'image', 'imageCaption', 'imageAlt', 'description', 'english'}
    lists = {'capabilities', 'limits', 'themes'}
    for project in array(projects):
        fields(project, text | lists | {'imageWidth', 'imageHeight', 'links'})
        strings(project[key] for key in text)
        day(project['launch'])
        if any(type(project[key]) is not int or project[key] <= 0 for key in ('imageWidth', 'imageHeight')):
            raise ValueError('Invalid image dimensions')
        for key in lists:
            strings(array(project[key]))
        for link in array(project['links']):
            fields(link, {'label', 'url'})
            strings(link.values())
    return validate_projects(projects)


def check_coverage(row):
    fields(row, {'status'}, {'recordCount', 'observedAt', 'lastAttemptAt'})
    if row['status'] == 'ok':
        if 'recordCount' not in row or 'lastAttemptAt' in row:
            raise ValueError('Invalid successful coverage')
    elif row['status'] != 'unavailable':
        raise ValueError('Invalid coverage status')
    # A failed refresh can retain the previous observation or have no baseline.
    if ('recordCount' in row) != ('observedAt' in row):
        raise ValueError('Incomplete directory observation')
    if 'recordCount' in row:
        if not counter(row['recordCount']):
            raise ValueError('Invalid directory count')
        instant(row['observedAt'])
    if 'lastAttemptAt' in row:
        instant(row['lastAttemptAt'])


def load_directories(path):
    directories = strict_json(path.read_text())
    seen = set()
    text = {'id', 'name', 'type', 'subtitle', 'description', 'site', 'source', 'siteIndexing', 'status'}
    for row in array(directories):
        fields(row, text | {'coverage', 'adoption'})
        strings(row[key] for key in text)
        if (row['id'] in seen or DIRECTORY_SOURCES.get(row['id']) != row['source']
                or row['source'] != row['site'] + 'data.json' or row['type'] != 'research-directory'
                or row['status'] != 'live' or row['siteIndexing'] != 'noindex' or row['adoption'] != ADOPTION):
            raise ValueError('Invalid public directory')
        seen.add(row['id'])
        check_coverage(row['coverage'])
    return directories


def check_counts(row):
    if not counter(row['clicks']) or not counter(row['impressions']):
        raise ValueError('Invalid search counters')


def check_report(report, scope):
    fields(report, {'kind', 'window', 'startDate', 'endDate', 'clicks', 'impressions', 'pageRows', 'timezone'},
           {'publicPageRows', 'averagePosition'})
    if (report['kind'] not in ('web', 'ai') or report['window'] not in ('7d', '24h')
            or report['timezone'] not in ('Google report day', 'Asia/Shanghai')
            or report['pageRows'] not in ('none', 'not-available', 'one')
            or day(report['startDate']) > day(report['endDate'])):
        raise ValueError('Invalid search report')
    check_counts(report)
    if 'averagePosition' in report:
        position = report['averagePosition']
        if type(position) not in (int, float) or position <= 0:
            raise ValueError('Invalid search position')
    for page in array(report.get('publicPageRows', [])):
        fields(page, {'url', 'clicks', 'impressions'})
        check_counts(page)
        url = page['url']
        if not isinstance(url, str):
            raise ValueError('Invalid search page URL')
        parts = urlsplit(url)
        # Match the observation's own HTTPS authority and path, without credentials or query data.
        if parts.netloc not in scope or url != f'https://{parts.netloc}{parts.path}':
            raise ValueError('Unexpected search page URL')


def load_search(path, allowed_hosts):
    if not path.exists():
        return {'schemaVersion': 1, 'observations': []}
    search = strict_json(path.read_text())
    fields(search, {'schemaVersion', 'observations'}, {'source'})
    if type(search['schemaVersion']) is not int or search['schemaVersion'] != 1:
        raise ValueError('Invalid search version')
    if search['observations'] or 'source' in search:
        if search.get('source') != 'https://support.google.com/webmasters/answer/7576553':
            raise ValueError('Invalid search source')
    for obs in array(search['observations']):
        fields(obs, {'observedAt', 'scope', 'status', 'reports'}, {'reportLag', 'collection'})
        instant(obs['observedAt'])
        strings(obs[key] for key in ('reportLag', 'collection') if key in obs)
        scope = array(obs['scope'])
        strings(scope)
        if (obs['status'] not in ('reported', 'unavailable') or not scope
                or len(scope) != len(set(scope)) or not set(scope) <= allowed_hosts):
            raise ValueError('Invalid search observation')
        if obs['status'] == 'unavailable':
            if obs['reports'] != []:
                raise ValueError('Unavailable search attempt cannot have measurements')
        elif not obs['reports']:
            raise ValueError('Search report requires measurements')
        seen = set()
        for report in array(obs['reports']):
            check_report(report, scope)
            key = report['kind'], report['window']
            if key in seen:
                raise ValueError('Duplicate search report')
            seen.add(key)
    return search
