"""Reviewed English handoffs for the registry's public home URLs."""
from html import escape
from typing import NamedTuple

from tool_catalog import href


class Entry(NamedTuple):
    language: str
    group: str
    action: str
    outcome: str
    preview: str


# Language describes the linked workspace, independent of output or README language.
ENTRIES = {
    'creator-brief': Entry('en', 'create', 'Review a brief',
        'Match fees and usage rights to exact quotes in a redacted sponsorship email. Flag missing terms and compare revisions locally without an account.',
        'Fictional sponsor email with highlighted quotes beside the review checklist'),
    'job-radar': Entry('en', 'research', 'Search jobs',
        'Filter selected employer boards by title and location. Save a shortlist locally without signing in. Verify openings with the employer.',
        'Employer listings alongside source dates and location evidence'),
    'photo-workbench': Entry('en', 'create', 'Edit a batch',
        'Apply the same exposure and color settings to a batch of JPEG, PNG or WebP photos. Compare the results and download copies in a ZIP.',
        'Split preview of a synthetic test image with a filmstrip and color controls'),
    'testtrace': Entry('en', 'build', 'Inspect test logs',
        'Trace failed chip tests to the original byte or line in a CSV, serial log or supported STDF V4 record. Compare results across two runs.',
        'Test failures with the corresponding bytes highlighted in the source record'),
    'geo-inspector': Entry('en', 'build', 'Check HTML',
        'Paste a page’s HTML and optional files like robots.txt to spot indexing barriers. The browser checks only what you supply.',
        'Page audit workspace with input fields and technical checks'),
    'resale-kit': Entry('en', 'create', 'Draft a listing',
        'Turn confirmed specs, defects and photos into a Chinese and English listing for used electronics. Review the draft before posting it yourself.',
        'Demo camera photo, condition fields and bilingual drafts in the resale editor'),
    'cyberegg': Entry('en', 'research', 'Browse offers',
        'Find component samples and prototyping offers by region, process and cost. Check eligibility, shipping and stock with each provider.',
        'Hardware offers with cost, eligibility and verification dates'),
    'pcbart-reference': Entry('en', 'build', 'Explore PCB art',
        'Browse original circuit board designs by material and layer. Trace a bitmap into an SVG stencil and check it in CAD before fabrication.',
        'Circuit board artwork gallery with material and process filters'),
    'inkbook': Entry('en', 'research', 'Convert a PDF',
        'Turn a text PDF into a reflowable EPUB 3 book for a small e-reader. Preview the reading order before downloading. Scans need OCR for reflow.',
        'Sample PDF conversion with a reflowed book preview and EPUB download'),
}

GROUPS = [('all', 'All tools'), ('create', 'Create & sell'),
          ('research', 'Find & read'), ('build', 'Build & test')]


def card(project):
    key = project['id']
    entry = ENTRIES[key]
    name = escape(project['name'])
    image = '/assets/' + escape(project['image'])
    language = 'English' if entry.language == 'en' else 'Chinese'
    workspace = project['site'] + ('en/' if key in {'photo-workbench','pcbart-reference','resale-kit','cyberegg'} else '')
    return f'''<article class="launch" data-project="{escape(key)}" data-group="{entry.group}">
      <a class="capture" href="{image}" aria-label="View full screenshot of {name}">
        <img src="{image}" alt="{escape(entry.preview)}" width="{project['imageWidth']}" height="{project['imageHeight']}">
      </a>
      <div class="launch-meta"><span>#{escape(project['index'])} · <time datetime="{project['launch']}">{project['launch']}</time></span>
        <span>Opens in {language}</span></div>
      <h2>{name}</h2>
      <p>{escape(entry.outcome)}</p>
      <div class="launch-actions">
        <a class="button primary" href="{escape(workspace)}" hreflang="{entry.language}" aria-label="{escape(entry.action)} in {name} ({language})">{escape(entry.action)} <span aria-hidden="true">↗</span></a>
        <a href="{escape(project['repository'])}" aria-label="{name} on GitHub">GitHub</a>
        <a href="{href(project)}" hreflang="zh-CN" aria-label="{name} details in Chinese">Details (中文)</a>
      </div>
    </article>'''


def discovery(projects, editorial_card_html):
    if {p['id'] for p in projects} != ENTRIES.keys():
        raise ValueError('Review the public entry language and task for every launch')
    filters = []
    for key, title in GROUPS:
        entries = [e for e in ENTRIES.values() if key == 'all' or e.group == key]
        count = sum(e.language == 'en' for e in entries)
        filters.append(f'''<label><input type="radio" name="task" value="{key}"{' checked' if key == 'all' else ''}>
            {escape(title)} <span class="all-count">{len(entries)}</span><span class="english-count">{count}</span></label>''')
    return f'''<section id="experiments" aria-labelledby="discover">
      <div class="discover-intro">
        <h1 id="discover">Explore experiments</h1>
        <p>Browse Power’s independent tools, newest first. The tools were built with AI and have public source code on GitHub. Editorial experiments are recorded separately.</p>
      </div>
      <section id="editorial" aria-label="Editorial experiment">{editorial_card_html}</section>
      <div class="filters">
        <div role="radiogroup" aria-label="Filter by task">{''.join(filters)}</div>
        <label><input type="checkbox" id="english-only"> English interfaces only</label>
      </div>
      <div class="launches">{''.join(card(p) for p in projects)}</div>
    </section>'''


def archive(legacy, directories):
    links = [f'''<div><h3><a href="/#legacy" hreflang="zh-CN">{len(legacy)} historical projects (Chinese) →</a></h3>
        <p>Explore earlier releases, source archives and their separate metrics.</p></div>''']
    for directory in directories:
        coverage = directory['coverage']
        size = 'Record count unavailable.'
        if coverage['status'] == 'ok':
            size = f'{coverage["recordCount"]} records as of {coverage["observedAt"][:10]} UTC.'
        links.append(f'''<div><h3><a href="{escape(directory["site"])}" rel="nofollow" hreflang="zh-CN">{escape(directory["name"])} directory (Chinese) ↗</a></h3>
          <p>Browse research on AI product opportunities. {size}</p></div>''')
    return f'''<section class="section" id="more"><h2>More from Power</h2>
      <div class="archive-links">{''.join(links)}</div>
      <div class="links"><a href="/tools/" class="text-link">Task guides (中文 / English)</a>
        <a href="/tool-catalog.json" class="text-link">Tool catalog (JSON)</a>
        <a href="/release-catalog.json" class="text-link">Offline releases (JSON)</a></div>
    </section>'''
