"""Offline contract tests for the reviewed public tool routes and task boundaries."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from tool_catalog import GUIDES, SOURCES, build_catalog

# Independent route checks, including intentional trailing slashes and fragments.
DOCS = {
    'inkbook': 'https://inkbook.wiki-power.com/guide#batch',
    'pcbart-reference': 'https://pcbart.wiki-power.com/developers/',
    'cyberegg': 'https://github.com/linyuxuanlin/cyberegg-directory#local-cli-and-mcp',
    'resale-kit': 'https://resale-kit.wiki-power.com/guide/',
    'geo-inspector': 'https://geo-inspector.wiki-power.com/guide',
    'testtrace': 'https://testtrace.wiki-power.com/guide',
    'photo-workbench': 'https://photo-workbench.wiki-power.com/guide/',
    'job-radar': 'https://job-radar.wiki-power.com/guide/',
}


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.projects = json.loads((ROOT / 'data/projects.json').read_text())
        self.catalog = build_catalog(self.projects)
        self.tools = {t['id']: t for t in self.catalog['tools']}

    def test_exact_public_routes(self):
        self.assertEqual(len(self.catalog['tools']), 8)
        self.assertEqual(self.tools.keys(), DOCS.keys())
        for key, tool in self.tools.items():
            pcb = key == 'pcbart-reference'
            host = 'pcbart' if pcb else key
            repo = 'cyberegg-directory' if key == 'cyberegg' else key
            self.assertEqual(tool['site'], f'https://{host}.wiki-power.com/')
            self.assertEqual(tool['repository'], f'https://github.com/linyuxuanlin/{repo}')
            self.assertEqual(tool['documentation'], DOCS[key])
            self.assertEqual(tool['descriptor'], None if pcb else tool['site'] + 'ai-tool.json')
            self.assertEqual(tool['descriptorStatus'], 'docs-only' if pcb else 'verified')
            self.assertEqual(tool['mcpTransport'], 'stdio')
        pcb = self.tools['pcbart-reference']
        self.assertNotIn('ai-tool.json', json.dumps(pcb))
        self.assertTrue(all(name in pcb['limitations'] for name in ('catalog.json', 'rules.json')))
        self.assertEqual({n for t in pcb['tasks'] for n in t['mcpTools'] or ()},
                         {'search_cases', 'get_case', 'get_rules', 'build_brief', 'trace_stencil', 'review_spec'})

    def test_discovery_only_and_closed_fields(self):
        self.assertEqual(set(self.catalog), {'schemaVersion', 'purpose', 'remoteMcp', 'automaticExecution',
                                             'automaticInstallation', 'guidance', 'tools'})
        self.assertEqual(self.catalog['purpose'], 'discovery-only')
        for flag in ('remoteMcp', 'automaticExecution', 'automaticInstallation'):
            self.assertIs(self.catalog[flag], False)
        for tool in self.tools.values():
            self.assertEqual(set(tool), {'id', 'name', 'site', 'repository', 'documentation', 'projectPage',
                                         'descriptor', 'descriptorStatus', 'mcpTransport', 'tasks', 'limitations'})
            self.assertTrue(tool['limitations'].strip())
            self.assertEqual({mode for task in tool['tasks'] for mode in task['interfaces']},
                             {'browser', 'local-cli', 'local-mcp'})
            for task in tool['tasks']:
                self.assertEqual(set(task), {'fit', 'interfaces', 'network', 'writes', 'mcpTools'})
                self.assertTrue(task['fit'] and task['network'] and task['writes'])
                if 'browser' in task['interfaces']:
                    self.assertIsNone(task['mcpTools'])
        self.assertNotRegex(json.dumps(self.catalog).lower(),
                            r'(/users/|/home/|file://|localhost|127\.0\.0\.1|@|mcpservers|npm |npx |node |'
                            r'remote mcp|hosted mcp|stars|visits|revenue|traffic|adoption|ranking|opportunity)')
        for project in self.projects:
            project.update(metrics={'stars': 42}, contact='hidden@example.invalid', command='do not copy',
                           english='private', version='pending', capabilities=['remote MCP'])
        self.assertEqual(build_catalog(self.projects), self.catalog)

    def test_complete_reviewed_operation_sets(self):
        expected = {
            'inkbook': {'convert_pdf_to_epub', 'convert_pdf_to_epub_batch'},
            'pcbart-reference': {'search_cases', 'get_case', 'get_rules', 'build_brief', 'trace_stencil', 'review_spec'},
            'cyberegg': {'search_maker_benefits', 'get_maker_benefit', 'get_snapshot_info', 'compare_maker_snapshots'},
            'resale-kit': {'create_listing_draft', 'prepare_listing_photo'},
            'geo-inspector': {'audit_offline_artifacts', 'audit_public_https'},
            'testtrace': {'analyze_test_log', 'compare_test_runs', 'read_original_evidence'},
            'photo-workbench': {'get_recipe_limits', 'finish_batch'},
            'job-radar': {'search', 'boards', 'brief', 'refresh'},
        }
        for key, tool in self.tools.items():
            actual = [n for task in tool['tasks'] for n in task['mcpTools'] or ()]
            self.assertEqual(len(actual), len(set(actual)), key)
            self.assertEqual(set(actual), expected[key], key)

    def test_effects_follow_the_selected_task(self):
        by_operation = {name: (t['network'], t['writes']) for tool in self.tools.values()
                        for t in tool['tasks'] for name in t['mcpTools'] or ()}
        self.assertEqual(by_operation['audit_offline_artifacts'], ('none', 'optional-cli-report'))
        self.assertEqual(by_operation['audit_public_https'], ('public-https', 'optional-cli-report'))
        self.assertEqual(by_operation['compare_maker_snapshots'], ('none', 'none'))
        self.assertEqual(by_operation['convert_pdf_to_epub_batch'], ('none', 'new-files'))
        self.assertEqual(by_operation['get_recipe_limits'], ('no-upload', 'none'))
        self.assertEqual(by_operation['finish_batch'], ('no-upload', 'new-files'))
        self.assertEqual(by_operation['read_original_evidence'], ('no-upload', 'none'))
        self.assertEqual(by_operation['prepare_listing_photo'], ('unknown', 'local-files'))
        self.assertEqual(by_operation['create_listing_draft'], ('unknown', 'none'))
        def local(key):
            return [t for t in self.tools[key]['tasks'] if 'local-cli' in t['interfaces']]

        self.assertEqual({t['network'] for t in local('job-radar')}, {'unknown', 'public-job-boards'})
        self.assertEqual({t['writes'] for t in local('pcbart-reference')}, {'none', 'optional-cli-report'})

    def test_reject_unreviewed_or_misdirected_projects(self):
        p, *rest = self.projects
        for bad in [rest, [p, p, *rest], [dict(p, id='other'), *rest]]:
            with self.assertRaises(ValueError):
                build_catalog(bad)
        for change in [dict(site=rest[0]['site']), dict(site=p['site'] + '?tracking'),
                       dict(repo=rest[0]['repo'], repository=rest[0]['repository']),
                       dict(name='other'), dict(status='pending'),
                       dict(links=p['links'] + [{'url': 'https://other.invalid/ai-tool.json'}])]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                build_catalog([dict(p, **change), *rest])

    def test_reject_invalid_sources_and_modes(self):
        for key, change in [('pcbart-reference', dict(descriptor='https://pcbart.wiki-power.com/ai-tool.json')),
                            ('inkbook', dict(descriptor=None)),
                            ('inkbook', dict(mcp_transport='https')),
                            ('inkbook', dict(descriptor=SOURCES['cyberegg'].descriptor)),
                            ('job-radar', dict(documentation=DOCS['job-radar'] + '?extra')),
                            ('testtrace', dict(documentation=DOCS['inkbook']))]:
            with patch.dict(SOURCES, {key: SOURCES[key]._replace(**change)}), self.assertRaises(ValueError):
                build_catalog(self.projects)
        guide = GUIDES['inkbook']
        browser, local = guide.tasks
        for change in [dict(interfaces=('remote-mcp',)), dict(network=''), dict(writes=None),
                       dict(fit=' '), dict(mcpTools=('run --install',))]:
            bad = guide._replace(tasks=(browser, local._replace(**change)))
            with patch.dict(GUIDES, inkbook=bad), self.assertRaises(ValueError):
                build_catalog(self.projects)
