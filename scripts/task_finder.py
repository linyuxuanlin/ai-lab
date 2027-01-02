"""Hand-edited first tasks, joined to the validated public catalog at build time."""
from html import escape
from typing import NamedTuple

from tool_catalog import BROWSER, BROWSER_ONLY, LOCAL, href

Pair = tuple[str, str]


class BrowserStart(NamedTuple):
    label: Pair
    title: Pair
    browser: Pair
    limit: Pair
    icon: str


class Start(NamedTuple):
    label: Pair
    title: Pair
    browser: Pair
    limit: Pair
    cli: str
    server: str
    operation: str
    local: Pair
    icon: str


# One representative workflow per tool. CLI examples are inert text from the
# public READMEs, with example filenames. Keep commands out of machine feeds.
STARTS = {
    'inkbook': Start(
        ('PDF 转 EPUB', 'PDF to EPUB'), ('把 PDF 转成可重排的电子书', 'Reflow a PDF for an e-reader'),
        ('选一份有文字层的 PDF，预览段落后下载 EPUB 3。',
         'Choose a text PDF, check the paragraph flow and download an EPUB 3 book.'),
        ('扫描页只能保留为图片。要重排请先做 OCR，多栏需核对阅读顺序。',
         'Scans stay as images. Run OCR first for reflow. Check the reading order of columns.'),
        'inkbook paper.pdf paper.epub',
        'inkbook-mcp', 'convert_pdf_to_epub',
        ('离线转换文字版 PDF。在稳定的私有 POSIX 目录写入新文件。MCP 需绝对路径。',
         'Offline. Use a text PDF and a new output file in a stable private POSIX directory. MCP needs absolute paths.'),
        'M3 5q5-2 9 1 4-3 9-1v14q-5-2-9 1-4-3-9-1z M12 6v14'),
    'photo-workbench': Start(
        ('批量修图', 'Photo batch'), ('给一组照片统一调色', 'Apply one recipe to a photo batch'),
        ('选 JPEG、PNG 或 WebP，对照原图调整曝光和色温，下载 ZIP。',
         'Select JPEG, PNG or WebP files. Compare exposure and warmth against the originals, then download a ZIP.'),
        ('不支持 RAW 显影或自动校色。导出后核对清单中的失败项。',
         'No RAW development or automatic calibration. Check the manifest for failed items.'),
        'node bin/cli.mjs batch "$OUT" "$PWD/public/demo/recipe.json" "$PWD/public/demo/scene-1.jpg"',
        'node "/absolute/path/to/photo-workbench/bin/mcp.mjs"', 'finish_batch',
        ('在源码根目录试用示例配方和照片。先将 OUT 设为新私有目录的绝对路径，用于写入副本和清单。输入不上传。',
         'From the source root, try the sample recipe and photo. Set OUT to the absolute path of a fresh private directory first. Copies and the manifest go there. No input upload.'),
        'M3 4h18v16H3z M3 16l5-5 4 4 3-3 6 6 M15 8a1.5 1.5 0 1 0 3 0 1.5 1.5 0 1 0-3 0'),
    'resale-kit': Start(
        ('二手文案', 'Resale listing'), ('写中英双语二手数码文案', 'Draft a bilingual electronics listing'),
        ('填入已核实的型号、功能、成色和瑕疵，审核草稿后导出。',
         'Enter the verified model, functions, condition and defects. Review and export a Chinese and English draft.'),
        ('刷新会丢失网页草稿。需自行定价和发布。',
         'Reloading clears the draft. Set the price and publish it yourself.'),
        'node bin/resale-kit.mjs draft public/demo-facts.json',
        'node "/absolute/path/to/resale-kit/bin/mcp.mjs"', 'create_listing_draft',
        ('在源码根目录试用合成样例，再换成卖家确认的事实 JSON。草稿不写入文件，联网范围请查文档。',
         'Try the synthetic example from the source root, then use seller-confirmed facts JSON. No draft file is written. Check network permissions in the docs.'),
        'M3 3h9l10 10-9 9L3 12z M7 8a1 1 0 1 0 2 0 1 1 0 1 0-2 0'),
    'pcbart-reference': Start(
        ('PCB 图稿', 'PCB stencil'), ('把位图转成 PCB 用的 SVG', 'Trace a bitmap for PCB artwork'),
        ('用 PNG、JPEG 或 WebP，在 Stencil Studio 调阈值和画布尺寸，导出 SVG。',
         'Open a PNG, JPEG or WebP in Stencil Studio. Set the threshold and canvas size, then export SVG.'),
        ('预筛可能漏掉斜向间隙。投产前在 CAD 中做 DRC。',
         'Screening can miss diagonal gaps. Run CAD DRC before fabrication.'),
        'pcbart stencil stencil.json svg',
        'pcbart-mcp', 'trace_stencil',
        ('离线只读。提供宽、高和按行排列的 8 位灰度矩阵 JSON，不能直接传图片。CLI 将 SVG 输出到终端。',
         'Offline, read-only. Supply JSON with width, height and a row-major 8-bit grayscale matrix instead of an image file. The CLI prints SVG.'),
        'M3 3h18v18H3z M3 14h5l4-4V3 M21 10h-3l-5 5v6 M6 7h1 M17 17h1'),
    'cyberegg': Start(
        ('样品与打样', 'Maker offers'), ('查样品和硬件打样优惠', 'Find samples and prototyping offers'),
        ('按身份、工艺和费用筛选，打开来源核对条款。关注项保存在本机。',
         'Filter by eligibility, process and cost, then check the source terms. Saved offers stay on this device.'),
        ('资格、运费和库存以提供方为准，需自行申请。',
         'Confirm eligibility, shipping and stock with the provider. Apply separately.'),
        """cyberegg search '{"category":"PCB","status":"all"}'""",
        'cyberegg-mcp', 'search_maker_benefits',
        ('离线只读查询内置快照。示例也会匹配过期记录，比较变化需另备旧快照。',
         'Read-only offline search of the bundled snapshot. This filter also matches expired offers. Comparisons need a previous snapshot.'),
        'M3 7l9-4 9 4v10l-9 4-9-4z M3 7l9 4 9-4 M12 11v10 M8 5l9 4v4'),
    'testtrace': Start(
        ('测试日志', 'Test logs'), ('从 ATE 失效回查原始记录', 'Trace ATE failures to source records'),
        ('选未压缩 STDF V4、结构化 CSV 或串口日志。按测试项定位字节或行，导出报告。',
         'Select uncompressed STDF V4, structured CSV or a serial log. Trace a test to its byte or line and export a report.'),
        ('只支持部分 STDF 记录。结果不能判定根因或生产良率。',
         'Only a subset of STDF records is supported. Results cannot establish root cause or production yield.'),
        'testtrace analyze run.stdf --format context',
        'testtrace-mcp', 'analyze_test_log',
        ('本机读取日志，不上传或写文件。分享上下文前检查原始证据。',
         'Reads logs locally without uploading or writing files. Review raw evidence before sharing the context.'),
        'M2 12h5l3-9 4 18 3-9h5'),
    'geo-inspector': Start(
        ('网页检查', 'Site checks'), ('检查网页的收录设置', 'Check a page for indexing barriers'),
        ('填网址并粘贴 HTML，可补充 robots.txt、sitemap.xml 和 llms.txt。网页只检查所给材料。',
         'Supply a URL and HTML. Optionally add robots.txt, sitemap.xml and llms.txt. The browser only checks supplied evidence.'),
        ('不运行页面脚本。技术检查无法证明收录、排名或 AI 引用。',
         'No page scripts run. Checks cannot establish indexing, ranking or AI citations.'),
        'geo-inspector https://example.com/ --html page.html',
        'geo-inspector-mcp', 'audit_offline_artifacts',
        ('离线检查 HTML；CLI 可另存报告，MCP 接收 HTML 文本而不是文件路径。仅在获准时另选 --live 或 audit_public_https，会向公开 HTTPS 目标发送请求。',
         'Offline with HTML. CLI can save a report; MCP takes HTML text, not file paths. Only with permission, use --live or audit_public_https separately to contact a public HTTPS target.'),
        'M3 4h18v16H3z M3 8h18 M9 12l-2 2 2 2 M15 12l2 2-2 2'),
    'job-radar': Start(
        ('职位筛选', 'Job search'), ('按岗位和地点筛选职位', 'Shortlist jobs by role and location'),
        ('用职位关键词和地点筛选雇主招聘板，核对原始链接。收藏保存在本机。',
         'Filter employer listings by title and location. Check the original posting and save a shortlist on this device.'),
        ('只覆盖部分雇主，职位可能已过期。需自行确认和投递。',
         'Limited employer coverage. Listings can expire. Confirm and apply directly with the employer.'),
        'job-radar search --q ATE --limit 10',
        'job-radar-mcp', 'search',
        ('用离线包只读搜索固定快照。手动刷新会访问公开招聘板，CLI 写入私有安装目录，MCP 仅更新内存。',
         'Offline package search reads the bundled snapshot. Explicit refresh contacts public boards. CLI writes to the private installation, MCP updates memory only.'),
        'M3 7h18v13H3z M8 7V4h8v3 M3 12h18 M10 12v2h4v-2'),
    'creator-brief': BrowserStart(
        ('合作核对', 'Deal review'), ('核对一笔赞助合作的条款', 'Review one sponsorship brief'),
        ('在中英文清单里为提案逐项附上原文引句，核对后确认。检查缺失项和版本变化，导出 JSON 或 Markdown。',
         'Attach exact quotes to proposed terms and confirm each after review. Check missing facts and changes, then export JSON or Markdown. Available in Chinese and English.'),
        ('先脱敏，导出含原文。确认仅记录人工核对，不代表双方同意。无法律建议、付款或对外联络功能。',
         'Redact first. Exports include source text. Review does not imply agreement. No legal advice, payments or outreach.'),
        'M5 3h14v18H5z M8 9l2 2 5-5 M8 15h8 M8 18h5'),
}

# Relative to each product origin.
ZH_ROUTES = {'inkbook': 'zh', 'job-radar': 'zh/', 'geo-inspector': 'zh', 'testtrace': 'zh',
             'creator-brief': 'zh/'}
BROWSER_EFFECTS = {
    'none': ('浏览器本地处理', 'Local in browser'),
    'no-upload': ('本机处理，输入不上传', 'Local, no input upload'),
    'unknown': ('本地预览，联网范围待确认', 'Local preview, network unknown'),
    'public-snapshot': ('联网读取公开快照', 'Public snapshot via web'),
}


def bilingual(zh, en):
    return f'<span lang="zh-CN">{escape(zh)}</span><span lang="en">{escape(en)}</span>'


def browser_link(tool):
    key = tool['id']
    site = tool['site'] + ('stencilpro/' if key == 'pcbart-reference' else '')
    name = 'Stencil Studio' if key == 'pcbart-reference' else tool['name']
    if key == 'pcbart-reference':
        action = (f'<a lang="zh-CN" href="{escape(site)}">打开 {escape(name)}</a>'
                  f'<a lang="en" href="{escape(tool["site"] + "en/stencilpro/")}">Open {escape(name)}</a>')
    elif key in {'photo-workbench', 'resale-kit', 'cyberegg'}:
        action = (f'<a lang="zh-CN" href="{escape(site)}">打开 {escape(name)}</a>'
                  f'<a lang="en" href="{escape(site + "en/")}">Open {escape(name)}</a>')
    elif key in ZH_ROUTES:
        action = (f'<a lang="zh-CN" href="{escape(site + ZH_ROUTES[key])}">打开 {escape(name)}</a>'
                  f'<a lang="en" href="{escape(site)}">Open {escape(name)}</a>')
    else:
        label = bilingual('打开 ' + name, 'Open ' + name)
        action = f'<a href="{escape(site)}">{label}</a>'
    return f'<div class="start-link">{action}</div>'


def local_setup(tool, start, artifact):
    key = tool['id']
    if key in BROWSER_ONLY:
        if (not isinstance(start, BrowserStart) or artifact is not None or tool['mcpTransport'] is not None
                or len(tool['tasks']) != 1 or tool['tasks'][0]['mcpTools'] is not None):
            raise ValueError(f'Unexpected local setup for {key}')
        return ''
    if (not isinstance(start, Start) or tool['mcpTransport'] != 'stdio'
            or not any(task['interfaces'] == LOCAL and start.operation in (task['mcpTools'] or ())
                       for task in tool['tasks'])):
        raise ValueError(f'Unverified local task for {key}')
    package = ''
    if artifact:
        package = (f'<a href="{href(tool)}#offline">{bilingual("离线包与校验", "Archive and checksums")}'
                   f' {escape(artifact["tag"])} →</a>')
    return f'''<details>
        <summary>{bilingual("本地 CLI / MCP", "Local CLI / MCP")}<span class="sr-only"> · {escape(tool['name'])}</span></summary>
        <div class="local-start">
          <p>{bilingual(*start.local)}</p>
          <dl>
            <div><dt>CLI</dt><dd><code>{escape(start.cli)}</code></dd></div>
            <div><dt>MCP · {escape(tool['mcpTransport'])}</dt><dd><code>{escape(start.server)}</code></dd></div>
            <div><dt>{bilingual("MCP 工具", "MCP tool")}</dt><dd><code>{escape(start.operation)}</code></dd></div>
          </dl>
          <p>{bilingual("按文档手动配置，示例路径需替换。MCP 服务启动请使用绝对路径；客户端可见输入和结果。", "Set up manually and replace sample paths. Use absolute server launch paths for MCP. Clients can see inputs and results.")}</p>
          <div class="links">
            <a href="{escape(tool['documentation'])}">{bilingual("使用文档", "Tool guide")} ↗</a>
            {package}
          </div>
        </div>
      </details>'''


def task_row(tool, start, artifact):
    key = tool['id']
    browser, = [task for task in tool['tasks'] if task['interfaces'] == BROWSER]
    effect = BROWSER_EFFECTS[browser['network']]
    return f'''<article id="{key}" class="task" tabindex="-1" aria-labelledby="{key}-title">
      <div class="task-meta"><strong lang="en">{escape(tool['name'])}</strong>{bilingual(*effect)}</div>
      <h2 id="{key}-title">{bilingual(*start.title)}</h2>
      <p>{bilingual(*start.browser)}</p>
      <p class="task-limit">{bilingual(*start.limit)}</p>
      {browser_link(tool)}
      {local_setup(tool, start, artifact)}
      <a class="back-index" href="#tasks">{bilingual("任务", "Index")} ↑</a>
    </article>'''


def finder(tools, artifacts):
    if tools.keys() != STARTS.keys():
        raise ValueError('Expected one reviewed start per tool')
    jumps, rows = [], []
    for key, start in STARTS.items():
        jumps.append(f'''<a href="#{key}">
          <svg aria-hidden="true" viewBox="0 0 24 24" width="22" height="22" fill="none"
               stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round">
            <path d="{start.icon}"/></svg>{bilingual(*start.label)}</a>''')
        rows.append(task_row(tools[key], start, artifacts[key]))
    return f'''<div class="finder">
      <div class="finder-title">
        <h1>{bilingual("按任务找工具", "Find a tool")}</h1>
        <div class="languages" role="radiogroup" aria-label="语言 / Language">
          <label lang="zh-CN"><input type="radio" name="language" value="zh" checked>中文</label>
          <label lang="en"><input type="radio" name="language" value="en">English</label>
        </div>
      </div>
      <div class="task-layout">
        <aside id="tasks" tabindex="-1">
          <nav aria-label="选择任务 / Choose a task">{''.join(jumps)}</nav>
          <p>{bilingual("本页不接收文件，不安装或运行工具。联网说明适用于工具加载后。",
                         "This page takes no files and never installs or runs tools. Processing notes apply after the tool loads.")}</p>
        </aside>
        <div>{''.join(rows)}</div>
      </div>
    </div>'''
