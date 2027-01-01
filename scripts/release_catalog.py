"""Reviewed GitHub assets only. Build from public evidence without fetching releases."""
import json
import re

from tool_catalog import BROWSER_ONLY, DOMAIN, SOURCES, href, validate_source

# Pin the reviewed version, size, verification date and digest for each project.
# Neither the live site nor a GitHub release counter can establish an artifact.
REVIEWED = {
    'inkbook': ('0.2.1', 19358, '2026-12-30',
                '9f69eb2c195f9f8e6d1c69e5f5256a9ca419fed3f3f8d2105f4ae1b3595e9548'),
    'pcbart-reference': ('0.1.1', 76885, '2026-12-31',
                         '8efd9b56c5164d8dc6f67be619c49982fa3287d5ecfdfe5c5afe3bd4b30a7923'),
    'cyberegg': ('0.2.1', 22255, '2026-12-31',
                 '0df10987a2056cc85357f18dd8fc504055f7a89672aa2c03d339766abad82a45'),
    'geo-inspector': ('0.1.1', 750227, '2026-12-31',
                      '0e00ddff51cbe0cc636ebed0ab9ac55cf7f5f64c5936173b61f0f41b20843236'),
    'testtrace': ('0.2.0', 28090, '2026-12-31',
                  '91f76c323069c875a670fa20108fd1dcf9832cb03b28007ec4b3e4b41848b6ca'),
    'job-radar': ('1.0.1', 50543, '2026-12-31',
                  'fcb6eeef7a43840e5d532903e2008c40bd2fe83759bc2b0028b0e65930b2785c'),
}
SNAPSHOTS = {
    'cyberegg': (
        {'snapshotDate': '2026-12-30', 'snapshotRecords': 23},
        'Fixed, read-only snapshot. No live availability checks or redemption. '
        'Confirm terms and eligibility with providers. Comparison requires a previous snapshot.'),
    'job-radar': (
        {'snapshotDate': '2026-12-30', 'snapshotRecords': 736, 'snapshotBoards': 8,
         'snapshotSha256': 'e201e0021fb9de4da9457c24ff10675814a4725c51e5df4db5945b0498326ad8'},
        'Fixed job snapshot (UTC). Listings may be stale. Verify openings with employers. '
        'No automatic network access or applications. Explicit CLI refresh writes to the private '
        'installation. MCP refresh updates memory only.'),
}


def load_release_evidence(text):
    """Reject ambiguous raw JSON keys before the curated identity check."""
    def unique_object(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError('Duplicate release evidence key')
            obj[key] = value
        return obj

    def reject_constant(_):
        raise ValueError('Non-JSON release evidence constant')

    return json.loads(text, object_pairs_hook=unique_object, parse_constant=reject_constant)


def reviewed_artifacts(records):
    artifacts = {}
    if not isinstance(records, list):
        raise ValueError('Expected a list of release records')
    for row in records:
        key = row.get('id') if isinstance(row, dict) else None
        if not isinstance(key, str) or key not in REVIEWED or key in artifacts:
            raise ValueError('Unexpected or duplicate release identity')
        snapshot, limitations = SNAPSHOTS.get(key, ({}, None))
        version, size, date, digest = REVIEWED[key]
        slug = 'cyberegg-directory' if key == 'cyberegg' else key
        package = {'inkbook': 'inkbook-reflow', 'job-radar': 'job-radar-public'}.get(key, slug)
        archive = f'{package}-{version}.tgz'
        checksum = 'SHA256SUMS' if key == 'inkbook' else archive + '.sha256'
        expected = dict(id=key, repo=slug, version=version, archive=archive, checksum=checksum,
                        bytes=size, verifiedDate=date, sha256=digest, **snapshot)
        # JSON floats and booleans can compare equal to integers in Python.
        if (row != expected or any(type(row[k]) is not type(v) for k, v in expected.items())
                or not re.fullmatch('[0-9a-f]{64}', row['sha256'])):
            raise ValueError(f'Unreviewed release evidence for {key}')

        repo = 'https://github.com/linyuxuanlin/' + row['repo']
        tag = 'v' + row['version']
        download = f'{repo}/releases/download/{tag}/'
        artifacts[key] = {
            'repository': repo, 'version': row['version'], 'tag': tag,
            'releaseUrl': f'{repo}/releases/tag/{tag}',
            'archive': row['archive'], 'archiveUrl': download + row['archive'],
            'checksum': row['checksum'], 'checksumUrl': download + row['checksum'],
            'sha256': row['sha256'], 'bytes': row['bytes'], 'verifiedDate': row['verifiedDate'],
        }
        if snapshot:
            artifacts[key].update(snapshot, limitations=limitations)
    if artifacts.keys() != REVIEWED.keys():
        raise ValueError('Missing reviewed release')
    return artifacts


def build_release_catalog(projects, records):
    artifacts = reviewed_artifacts(records)
    if len(projects) != len(SOURCES) or {p['id'] for p in projects} != SOURCES.keys():
        raise ValueError('Expected one entry per reviewed project')
    tools = []
    for project in projects:
        key = project['id']
        validate_source(project, SOURCES[key])
        artifact = artifacts.get(key)
        if key in BROWSER_ONLY and artifact is not None:
            raise ValueError(f'Browser-only project cannot publish an artifact for {key}')
        if artifact and artifact['repository'] != project['repository']:
            raise ValueError(f'Release repository mismatch for {key}')
        # Legacy tag links on project pages must agree with the reviewed asset.
        for link in project['links']:
            url = link['url']
            if url.startswith(project['site']) or url.startswith(project['repository'] + '#'):
                continue
            if not artifact or url != artifact['releaseUrl']:
                raise ValueError(f'Unexpected release link for {key}')
        tools.append({
            'id': key, 'name': project['name'], 'projectPage': DOMAIN + href(project),
            'status': 'verified' if artifact else 'no-verified-artifact', 'artifact': artifact,
        })
    return {
        'schemaVersion': 1, 'purpose': 'discovery-only', 'toolCatalog': DOMAIN + '/tool-catalog.json',
        'automaticInstallation': False, 'automaticExecution': False, 'automaticDispatch': False,
        'guidance': 'GitHub source releases are independent of live site deployments and descriptor status. '
                    'SHA-256 checks file integrity and cannot authenticate the publisher. '
                    'Review the source and permissions, then install manually with user approval.',
        'tools': tools,
    }
