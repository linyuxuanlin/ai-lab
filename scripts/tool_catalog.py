"""Offline discovery metadata. Never import executable fields from tool descriptors."""
import re
from typing import NamedTuple, Optional

DOMAIN = 'https://ai-lab.wiki-power.com'


def href(project):
    return '/projects/' + project['id'] + '/'


class Source(NamedTuple):
    name: str
    documentation: str
    descriptor: Optional[str]
    mcp_transport: Optional[str]


# Pin each browser-only workflow separately from tools with a local setup.
BROWSER_ONLY = {'creator-brief': ('09', '2027-01-01')}


# Reviewed public routes. A repository update alone does not verify a deployment.
SOURCES = {
    'inkbook': Source('Inkbook', 'https://inkbook.wiki-power.com/guide#batch',
                      'https://inkbook.wiki-power.com/ai-tool.json', 'stdio'),
    'pcbart-reference': Source('PCB Art Reference', 'https://pcbart.wiki-power.com/developers/', 'https://pcbart.wiki-power.com/ai-tool.json', 'stdio'),
    'cyberegg': Source('Cyber Egg', 'https://github.com/linyuxuanlin/cyberegg-directory#local-cli-and-mcp',
                       'https://cyberegg.wiki-power.com/ai-tool.json', 'stdio'),
    'resale-kit': Source('Resale Kit', 'https://resale-kit.wiki-power.com/guide/',
                         'https://resale-kit.wiki-power.com/ai-tool.json', 'stdio'),
    'geo-inspector': Source('GEO Inspector', 'https://geo-inspector.wiki-power.com/guide',
                            'https://geo-inspector.wiki-power.com/ai-tool.json', 'stdio'),
    'testtrace': Source('TestTrace', 'https://testtrace.wiki-power.com/guide',
                        'https://testtrace.wiki-power.com/ai-tool.json', 'stdio'),
    'photo-workbench': Source('Photo Workbench', 'https://photo-workbench.wiki-power.com/guide/',
                              'https://photo-workbench.wiki-power.com/ai-tool.json', 'stdio'),
    'job-radar': Source('Job Radar', 'https://job-radar.wiki-power.com/guide/',
                        'https://job-radar.wiki-power.com/ai-tool.json', 'stdio'),
    'creator-brief': Source('Creator Brief', DOMAIN + '/projects/creator-brief/',
                            'https://creator-brief.wiki-power.com/ai-tool.json', None),
}

BROWSER = ('browser',)
MCP = ('local-mcp',)
LOCAL = ('local-cli', 'local-mcp')


class Task(NamedTuple):
    interfaces: tuple[str, ...]
    fit: str
    network: str
    writes: str
    mcpTools: Optional[tuple[str, ...]] = None


class Guide(NamedTuple):
    note: str  # Short handoff on the Chinese product page.
    limitations: str
    tasks: tuple[Task, ...]


GUIDES = {
    'inkbook': Guide(
        '网页可下载电子书。本地 CLI 和 MCP 离线转换，只写入新文件。扫描件请先做 OCR。',
        'Local conversion needs extractable text and new output paths in a stable private POSIX directory. '
        'Check inferred reading order. Scanned pages need OCR for reflow.',
        (Task(BROWSER, 'Reflow a PDF for an e-reader or preserve scanned pages as images.', 'none', 'download'),
         Task(LOCAL, 'Convert one or more authorized text PDFs to reflowable EPUB 3 books.', 'none', 'new-files',
              ('convert_pdf_to_epub', 'convert_pdf_to_epub_batch')))),
    'pcbart-reference': Guide(
        '开发者文档明确提供本地只读 MCP 六个工具和 CLI。提供已核验的工具描述文件（JSON）；SVG 预筛必须另行做 DRC。',
        'The developer guide documents catalog.json and rules.json as data resources. '
        'SVG and approximate geometry checks require CAD review before fabrication.',
        (Task(BROWSER, 'Explore PCB artwork and convert a bitmap to an SVG stencil for screening.',
              'unknown', 'download'),
         Task(LOCAL, 'Search the original art library, inspect case layers and rules, and build a design brief.',
              'none', 'none', ('search_cases', 'get_case', 'get_rules', 'build_brief')),
         Task(LOCAL, 'Convert a small grayscale matrix to an SVG stencil or screen measured fabrication dimensions.',
              'none', 'optional-cli-report', ('trace_stencil', 'review_spec')))),
    'cyberegg': Guide(
        '网页可在本机保存关注项。本地 CLI 和 MCP 只读查询或比较已有快照，无需联网。',
        'Snapshot comparisons require a previous snapshot. Check current terms with the provider. '
        'Eligibility and redemption are outside the tool.',
        (Task(BROWSER, 'Filter public hardware prototyping offers and component samples.',
              'public-snapshot', 'optional-local-storage'),
         Task(LOCAL, 'Search maker benefits, inspect eligibility terms and compare local snapshots.',
              'none', 'none', ('search_maker_benefits', 'get_maker_benefit', 'get_snapshot_info',
                               'compare_maker_snapshots')))),
    'resale-kit': Guide(
        '网页可离线处理商品资料。本地工具可生成草稿和照片副本，发布前需卖家确认。',
        'Use seller-confirmed facts and disclose defects. No appraisal, defect masking or automatic publication.',
        (Task(BROWSER, 'Review bilingual resale drafts and export adjusted product photos.', 'none', 'download'),
         Task(LOCAL, 'Draft a bilingual second-hand electronics listing from confirmed facts.',
              'unknown', 'none', ('create_listing_draft',)),
         Task(LOCAL, 'Prepare a real listing photo with rotation, confirmed crop or brightness adjustment.',
              'unknown', 'local-files', ('prepare_listing_photo',)))),
    'geo-inspector': Guide(
        '网页只分析提供的材料。本地 CLI 和 MCP 仅在选择在线审计时访问目标网站，CLI 可另存报告。',
        'Technical checks cannot establish indexing or AI citations. No recursive crawl or JavaScript execution.',
        (Task(BROWSER, 'Inspect supplied HTML and site discovery files offline.', 'none', 'download'),
         Task(LOCAL, 'Audit local HTML, robots.txt, sitemap and llms.txt evidence for SEO and GEO.',
              'none', 'optional-cli-report', ('audit_offline_artifacts',)),
         Task(LOCAL, 'Explicitly request a live technical audit of a public HTTPS site.',
              'public-https', 'optional-cli-report', ('audit_public_https',)))),
    'testtrace': Guide(
        '浏览器和本地工具均在本机分析日志。导出或分享报告前请检查其中的原始证据。',
        'Only a subset of uncompressed STDF V4 is supported. Descriptive evidence cannot establish '
        'root cause or production yield.',
        (Task(BROWSER, 'Inspect ATE failures in selected STDF, CSV or serial logs.', 'no-upload', 'download'),
         Task(LOCAL, 'Analyze ATE failures, compare test runs and trace original records by byte or line.',
              'no-upload', 'none', ('analyze_test_log', 'compare_test_runs', 'read_original_evidence')))),
    'photo-workbench': Guide(
        '照片在本机处理。网页可下载交付包，本地批处理会写入副本和清单，部分失败时请逐项核对。',
        'Rendered JPEG, PNG and WebP only. No RAW development or automatic color calibration. '
        'Use a stable private output directory and inspect partial results.',
        (Task(BROWSER, 'Preview a shared photo recipe and export a batch delivery archive.', 'no-upload', 'download'),
         Task(MCP, 'Check photo recipe limits before processing images.', 'no-upload', 'none',
              ('get_recipe_limits',)),
         Task(LOCAL, 'Apply a batch photo recipe and save finished copies and a checksum manifest.',
              'no-upload', 'new-files', ('finish_batch',)))),
    'job-radar': Guide(
        '网页收藏保存在本机。刷新职位数据可能访问公开招聘板，请先确认网络访问和本地写入范围。',
        'Coverage is limited to selected public employer boards. Verify openings with employers. '
        'No automatic applications. Check the guide for refresh permissions and output locations.',
        (Task(BROWSER, 'Filter public job listings and save a shortlist on this device.',
              'public-snapshot', 'optional-local-storage'),
         Task(LOCAL, 'Search a local job metadata snapshot and review employer evidence.', 'unknown', 'unknown',
              ('search', 'boards', 'brief')),
         Task(LOCAL, 'Refresh public employer board data.', 'public-job-boards', 'unknown', ('refresh',)))),
    'creator-brief': Guide(
        '仅限浏览器手动操作，无需账号。已核验描述文件仅供发现，不是 API 或 MCP。',
        'Browser only, in Chinese or English. One source and one deliverable group. Imports reset confirmations. '
        'Confirmation records human review only. Exports include source text. No agreement, '
        'legal advice, outreach or payments. The prompt and template are manual references.',
        (Task(BROWSER, 'Review one sponsorship proposal against exact quotes, check missing facts '
              'and changes, and export a JSON or Markdown checklist or comparison.', 'no-upload', 'user-export'),)),
}


def validate_source(project, source):
    key = project['id']
    subdomain = 'pcbart' if key == 'pcbart-reference' else key
    site = f'https://{subdomain}.wiki-power.com/'
    repo = 'linyuxuanlin/' + ('cyberegg-directory' if key == 'cyberegg' else key)
    if (project['status'] != 'live' or project['name'] != source.name or project['site'] != site
            or project['repo'] != repo or project['repository'] != 'https://github.com/' + repo):
        raise ValueError(f'Unverified catalog identity for {key}')
    if key in BROWSER_ONLY:
        if ((project['index'], project['launch']) != BROWSER_ONLY[key]
                or project['image'] != key + '.webp' or project['links'] != []
                or source.documentation != DOMAIN + href(project)
                or source.descriptor != site + 'ai-tool.json' or source.mcp_transport is not None):
            raise ValueError(f'Unexpected browser-only source for {key}')
        return
    if source.descriptor != site + 'ai-tool.json':
        raise ValueError(f'Unexpected descriptor for {key}')

    if source.mcp_transport != 'stdio':
        raise ValueError(f'Unverified MCP transport for {key}')

    # Two official guides supplement the existing project links.
    links = {link['url'] for link in project['links']}
    supplemental = {'pcbart-reference': site + 'developers/', 'job-radar': site + 'guide/'}
    if key in supplemental:
        if source.documentation != supplemental[key]:
            raise ValueError(f'Unexpected documentation for {key}')
    elif source.documentation not in links:
        raise ValueError(f'Unlisted documentation for {key}')
    if any('ai-tool.json' in url and url != source.descriptor for url in links):
        raise ValueError(f'Unexpected product descriptor link for {key}')


def validated_tasks(key, guide, descriptor):
    modes = {t.interfaces for t in guide.tasks}
    if key in BROWSER_ONLY:
        valid = (len(guide.tasks) == 1 and modes == {BROWSER}
                 and guide.tasks[0].network == 'no-upload' and guide.tasks[0].writes == 'user-export')
    else:
        valid = {BROWSER, LOCAL} <= modes <= {BROWSER, LOCAL, MCP}
    if not guide.limitations.strip() or not valid:
        raise ValueError(f'Incomplete tool guidance for {key}')
    for task in guide.tasks:
        if (not task.fit.strip()
                or task.network not in ('none', 'no-upload', 'public-snapshot', 'public-https',
                                        'public-job-boards', 'unknown')
                or task.writes not in ('none', 'download', 'user-export', 'optional-local-storage', 'new-files',
                                       'local-files', 'optional-cli-report', 'unknown')):
            raise ValueError(f'Invalid task for {key}')
        if task.mcpTools is not None:
            if (not descriptor or 'local-mcp' not in task.interfaces or not task.mcpTools
                    or any(not re.fullmatch(r'[a-z][a-z0-9_]*', name) for name in task.mcpTools)):
                raise ValueError(f'Invalid local MCP tool names for {key}')
    return [task._asdict() for task in guide.tasks]


def build_catalog(projects):
    """Validate the public identity join before emitting any files. Keep site launch order."""
    ids = {p['id'] for p in projects}
    if len(ids) != len(projects) or ids != SOURCES.keys() or ids != GUIDES.keys():
        raise ValueError('Expected one catalog entry per reviewed public project')

    tools = []
    for project in projects:
        key = project['id']
        source, guide = SOURCES[key], GUIDES[key]
        validate_source(project, source)
        descriptor = source.descriptor
        tools.append({
            'id': key, 'name': source.name, 'projectPage': DOMAIN + href(project),
            'site': project['site'], 'repository': project['repository'], 'documentation': source.documentation,
            'descriptor': descriptor, 'descriptorStatus': 'verified' if descriptor else 'docs-only',
            'mcpTransport': source.mcp_transport,
            'tasks': validated_tasks(key, guide, descriptor), 'limitations': guide.limitations,
        })
    return {
        'schemaVersion': 1, 'purpose': 'discovery-only',
        'remoteMcp': False, 'automaticExecution': False, 'automaticInstallation': False,
        'guidance': 'Match task fit and interface, then check limitations and the linked public sources. '
                    'Repository changes may precede deployment. Confirm permissions before using a tool. '
                    'Effects cover processing after setup and page load. No-upload only covers input transfers. '
                    'An MCP client can see inputs and results. Unknown effects or missing operation names '
                    'require checking the documentation. Descriptor verification covers the URL at review time.',
        'tools': tools,
    }
