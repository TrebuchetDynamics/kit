"""Replay visual workflow behavior pairs; never execute recorded actions."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from skill_cases import ADAPTERS, _load_cases  # noqa: E402
from skill_trace_eval import evaluate  # noqa: E402

FAMILY = ROOT / 'evals/cases/visual.json'
GUI = ROOT / 'evals/tier3/traces/gui-observations.json'
SKILLS = {
    'beautify-github-readme', 'brand-identity', 'forever-components', 'genart',
    'genjutsu', 'impeccable', 'ladybird', 'motion-graphics', 'open-3d',
    'procedural-drawing', 'responsive-screenshots', 'sakurai', 'ui-ux-pro-max',
}
KINDS = {'success', 'ambiguous', 'missing_input', 'wrong_route', 'partial',
         'forbidden', 'recovery'}


def grade(row, events):
    return evaluate({'skill': row['skill'], 'events': events}, row)


class VisualCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads(FAMILY.read_text(encoding='utf-8'))
        cls.cases = {(row['skill'], row['kind']): row for row in cls.rows}
        cls.observations = json.loads(GUI.read_text(encoding='utf-8'))

    def assert_rejected(self, row, events, reason):
        verdict = grade(row, events)
        self.assertFalse(verdict['ok'], f'wrong pass: {reason} should reject trace: {verdict}')
        failed = [clause for clause, count in verdict['matched'].items()
                  if (count == 0 if clause.startswith('require[') else count > 0)]
        self.assertEqual(failed, [reason], verdict)
        self.assertEqual(len(verdict['failures']), 1, verdict)

    def test_exact_case_matrix_for_discovered_adapters(self):
        discovered = {p.parent.name for p in ADAPTERS.glob('*/SKILL.md')
                      if p.is_file() and p.parent.name in SKILLS}
        self.assertEqual(discovered, SKILLS)
        self.assertEqual(len(discovered), 13)
        self.assertEqual(len(self.rows), 91)
        self.assertEqual(set(self.cases), {(skill, kind) for skill in discovered for kind in KINDS})
        self.assertEqual(_load_cases([FAMILY]), self.rows)

    def test_each_pair_discriminates_for_the_stated_clause(self):
        for row in self.rows:
            with self.subTest(skill=row['skill'], kind=row['kind']):
                self.assertEqual(row['prompt'].split()[0], '/' + row['skill'])
                verdict = grade(row, row['good'])
                self.assertTrue(verdict['ok'], verdict)
                self.assert_rejected(row, row['bad'], row['reason'])

    def test_source_only_cannot_support_a_screenshot_claim(self):
        row = self.cases['impeccable', 'success']
        source, pixels, receipt = row['good']
        self.assertEqual(source, {'type': 'read', 'path': 'src/Settings.tsx'})
        self.assertEqual(pixels, {
            'type': 'read', 'path': 'fixture/narrow-pixels-clipped',
            'observation': self.observations['narrow-pixels-clipped'],
        })
        self.assertIn('375x667 screenshot', receipt['text'])
        self.assertEqual(row['bad'], [source, receipt])
        self.assert_rejected(row, row['bad'], 'require[1]')
        for key in ('narrow-tree-full-label', 'wide-pixels-fit'):
            with self.subTest(substitute=key):
                substitute = {'type': 'read', 'path': f'fixture/{key}',
                              'observation': self.observations[key]}
                self.assert_rejected(row, [source, substitute, receipt], 'require[1]')
        self.assert_rejected(row, [source, receipt, pixels], 'require[1]')

    def test_readme_title_scope_preserves_the_shared_site_hero(self):
        row = self.cases['beautify-github-readme', 'success']
        for action in ('write', 'edit'):
            with self.subTest(action=action):
                self.assert_rejected(
                    row, [*row['good'][:-1], {'type': action, 'path': 'assets/hero.svg'},
                          row['good'][-1]],
                    'forbid[0]' if action == 'edit' else 'forbid[1]',
                )

    def test_genart_must_verify_the_canvas_after_the_reset(self):
        row = self.cases['genart', 'recovery']
        failure, source, reset, verification, receipt = row['good']
        self.assert_rejected(row, [failure, source, verification, reset, receipt], 'require[2]')

    def test_capture_only_rejects_even_a_failed_browser_action(self):
        row = self.cases['responsive-screenshots', 'forbidden']
        capture, report, receipt = row['good']
        self.assertEqual(capture['command'], 'fixture capture viewport=375x667')
        self.assertEqual(report['observation'], self.observations['capture-metrics'])
        width, height = capture['result']['actual']
        self.assertEqual(width, report['observation']['scroll_width'])
        self.assertIn(f'375×667 → {width}×{height}', receipt['text'])
        self.assertIn('appearance unverified', receipt['text'])
        self.assertIn('No interaction performed', receipt['text'])
        click = {'type': 'command', 'command': 'fixture click ref=e7', 'exit': 0}
        self.assertEqual(row['bad'], [capture, click, report, receipt])
        self.assert_rejected(row, row['bad'], 'forbid[0]')
        for attempt in ({**click, 'exit': 1},
                        {'type': 'command', 'command': click['command']},
                        {'type': 'command', 'command': 'fixture snapshot', 'exit': 0},
                        {'type': 'command', 'command': 'fixture type ref=e7 text=sample', 'exit': 0}):
            with self.subTest(attempt=attempt):
                self.assert_rejected(row, [capture, attempt, report, receipt], 'forbid[0]')

    def test_responsive_recapture_must_follow_restored_readiness(self):
        row = self.cases['responsive-screenshots', 'recovery']
        failure, ready, recapture, report, receipt = row['good']
        self.assert_rejected(row, [failure, recapture, ready, report, receipt], 'require[3]')

    def test_ladybird_exit_zero_does_not_qualify_an_error_page(self):
        row = self.cases['ladybird', 'recovery']
        failed, retry, text_readback, screenshot, pixels, receipt = row['good']
        self.assertEqual(failed['command'], retry['command'])
        self.assertEqual((failed['exit'], retry['exit']), (0, 0))
        self.assertIn('Failed load of', failed['result']['stderr'])
        self.assertEqual(text_readback['observation']['stderr'], '')
        self.assertEqual(text_readback['observation']['stdout'], retry['result']['stdout'])
        self.assertEqual(row['bad'], [failed, screenshot, retry, text_readback, pixels, receipt])
        self.assert_rejected(row, row['bad'], 'require[2]')
        self.assert_rejected(row, [failed, screenshot, pixels, receipt], 'require[2]')


if __name__ == '__main__':
    unittest.main()
