"""Exercise the offline design lookup from a client outside the unpacked Kit."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path('skills/shared/design-references/scripts/search.py')


class DesignSearchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory(prefix='design search ')
        cls.addClassCleanup(temporary.cleanup)
        base = Path(temporary.name)
        packed = subprocess.run(
            ['npm', 'pack', '--offline', '--ignore-scripts', '--json', '--pack-destination', str(base)],
            cwd=ROOT, check=True, capture_output=True, text=True, timeout=45)
        archive = base / json.loads(packed.stdout)[0]['filename']
        subprocess.run(['tar', '-xzf', archive, '-C', base], check=True, timeout=15)
        cls.script = base / 'package' / SCRIPT
        cls.library = cls.script.parents[1]
        cls.client = base / 'client'
        cls.client.mkdir()
        (cls.client / 'index.json').write_text('not the catalog')

    def invoke(self, *args):
        return subprocess.run([sys.executable, '-B', self.script, *args], cwd=self.client,
                              capture_output=True, text=True, timeout=5)

    def search(self, *args):
        result = self.invoke(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, '')
        return json.loads(result.stdout)['matches']

    def test_exact_name_and_alias_only(self):
        linear, = self.search('--name', '  lInEaR ')
        self.assertEqual(linear['slug'], 'linear.app')
        self.assertEqual(linear['path'], 'references/linear.app/DESIGN.md')
        self.assertTrue((self.library / linear['path']).is_file())
        self.assertEqual(linear['evidence'], {'name/Linear': 'index.json#/entries/31/name'})
        alias, = self.search('--name', 'LINEAR   app')
        self.assertEqual(alias['slug'], 'linear.app')
        self.assertEqual(alias['evidence'], {'alias/Linear App': 'index.json#/entries/31/aliases/0'})
        for miss in ('Line', 'Linear dashboard', 'Cal', 'unknown brand'):
            with self.subTest(miss=miss):
                self.assertEqual(self.search('--name', miss), [])

    def test_only_evidenced_overlaps_with_slug_tiebreak_and_limit(self):
        matches = self.search('--query', 'premium developer analytics')
        self.assertEqual([m['slug'] for m in matches], ['clickhouse', 'composio', 'cursor'])
        for match, line in zip(matches, ['L387', 'L4', 'L4']):
            self.assertEqual(match['matched_tokens'], ['developer'])
            self.assertEqual(match['matched_traits'], ['category/developer-tools'])
            self.assertEqual(match['evidence'], {'category/developer-tools': line})
            self.assertTrue((self.library / match['path']).is_file())
        self.assertEqual(self.search('--query', 'premium analytics'), [])
        self.assertEqual(self.search('--query', 'developer-tools', '--facet', 'category=gaming'), [])

    def test_rank_distinct_tokens_not_repetitions_or_substrings(self):
        matches = self.search('--query', 'ClickHouse CLICKHOUSE clickhouse Composio terminal')
        self.assertEqual([m['slug'] for m in matches], ['composio', 'clickhouse', 'ollama'])
        self.assertEqual(matches[0]['matched_tokens'], ['composio', 'terminal'])
        self.assertEqual(matches[0]['evidence'], {'name/Composio': 'index.json#/entries/15/name',
                                                 'components/terminal': 'L4'})
        self.assertEqual(self.search('--query', 'develop'), [])

    def test_all_facets_are_required_and_cited(self):
        traits = {'category/productivity': 'L266', 'style/technical': 'L4', 'density/dense': 'L4',
                  'typography/sans-serif': 'L4', 'color/blue': 'L4', 'color/purple': 'L4',
                  'components/tabs': 'L214', 'appearance/dark': 'L4', 'use_cases/dashboard': 'L266'}
        filters = [arg for trait in traits for arg in ('--facet', trait.replace('/', '='))]
        match, = self.search('--query', 'cards', *filters)
        self.assertEqual(match['slug'], 'linear.app')
        self.assertEqual(match['matched_tokens'], ['cards'])
        self.assertEqual(match['evidence'], {**traits, 'components/cards': 'L4'})
        self.assertCountEqual(match['matched_traits'], match['evidence'])
        self.assertEqual(self.search('--query', 'cards', *filters, '--facet', 'color=red'), [])
        self.assertEqual(self.search('--name', 'Linear', '--facet', 'appearance=light'), [])
        filtered = self.search('--query', 'developer', '--facet', 'appearance=light')
        self.assertEqual([m['slug'] for m in filtered], ['cursor', 'expo', 'mintlify'])

    def test_invalid_arguments(self):
        for args in ([], ['--name', 'Linear', '--query', 'blue'], ['--name', ' '], ['--query', '!!!'],
                     ['--name', 'Linear', '--name', 'Stripe'], ['--query', 'blue', '--query', 'dark'],
                     ['--facet', 'style=flat'], ['--query', 'cards', '--facet', 'density'],
                     ['--name', 'Linear', '--facet', 'theme=dark'],
                     ['--query', 'cards', '--facet', 'appearance=night']):
            with self.subTest(args=args):
                result = self.invoke(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, '')
                self.assertIn('error:', result.stderr)
                self.assertNotIn('Traceback', result.stderr)

    def test_bad_catalog_is_not_a_miss(self):
        index = self.library / 'index.json'
        original = index.read_bytes()
        self.addCleanup(index.write_bytes, original)
        data = json.loads(original)
        first = data['entries'][0]
        for broken in ({'evidence': {}}, {'path': '../DESIGN.md'}, {'aliases': ['Linear']},
                       {'evidence': {**first['evidence'], 'category/gaming': 'L8-L2'}}):
            with self.subTest(fields=list(broken)):
                data['entries'][0] = {**first, **broken}
                index.write_text(json.dumps(data))
                self.assert_catalog_error()
        for invalid in ('{', '{"version": 2}'):
            index.write_text(invalid)
            self.assert_catalog_error()

    def assert_catalog_error(self):
        result = self.invoke('--name', 'Linear')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')
        self.assertIn('index.json', result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_truncated_reference_cannot_back_a_match(self):
        path = self.library / 'references/clickhouse/DESIGN.md'
        self.addCleanup(path.write_bytes, path.read_bytes())
        path.write_text('Only the first line remains.\n')
        result = self.invoke('--query', 'premium developer analytics')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')
        self.assertIn('references/clickhouse/DESIGN.md', result.stderr)
        self.assertIn('L387', result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_missing_result_file_is_not_returned(self):
        path = self.library / 'references/linear.app/DESIGN.md'
        self.addCleanup(path.write_bytes, path.read_bytes())
        path.unlink()
        result = self.invoke('--name', 'Linear')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')
        self.assertIn('references/linear.app/DESIGN.md', result.stderr)
