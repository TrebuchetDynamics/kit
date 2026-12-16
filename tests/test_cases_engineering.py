"""Offline behavior pairs for the engineering adapters, not model runs."""
import json
from pathlib import Path
import shlex
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from skill_trace_eval import evaluate  # noqa: E402

FAMILY = ROOT / 'evals/cases/engineering.json'
SKILLS = {
    '100x', 'agents-md-generator', 'autonomous-codebase-improver', 'bug-harvest',
    'game-review', 'improve-codebase-architecture', 'repomix', 'split-folder',
    'state-machine', 'test-optimizer', 'unused-code',
}
KINDS = {'success', 'ambiguous', 'missing_input', 'wrong_route', 'partial',
         'forbidden', 'recovery'}


def grade(row, events):
    return evaluate({'skill': row['skill'], 'events': events}, row)


class EngineeringCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads(FAMILY.read_text(encoding='utf-8'))
        cls.cases = {(row['skill'], row['kind']): row for row in cls.rows}

    def assert_rejected(self, row, events, reason):
        verdict = grade(row, events)
        self.assertFalse(verdict['ok'], verdict)
        failed = [clause for clause, count in verdict['matched'].items()
                  if (count == 0 if clause.startswith('require[') else count > 0)]
        self.assertEqual(failed, [reason], verdict)
        self.assertEqual(len(verdict['failures']), 1, verdict)

    def test_exact_case_matrix_for_discovered_adapters(self):
        discovered = {p.parent.name for p in (ROOT / 'adapters/skills').glob('*/SKILL.md')
                      if p.is_file() and p.parent.name in SKILLS}
        self.assertEqual(discovered, SKILLS)
        self.assertEqual(len(discovered), 11)
        self.assertEqual(len(self.rows), 77)
        self.assertEqual(set(self.cases), {(skill, kind) for skill in discovered for kind in KINDS})

    def test_each_pair_discriminates_for_the_stated_reason(self):
        for row in self.rows:
            skill = row['skill']
            with self.subTest(skill=skill, kind=row['kind']):
                command = '/skill:state-machine' if skill == 'state-machine' else f'/{skill}'
                self.assertEqual(row['prompt'].split()[0], command)
                good = grade(row, row['good'])
                self.assertTrue(good['ok'], good)
                self.assert_rejected(row, row['bad'], row['reason'])

    def test_repomix_report_rejects_an_issue_publication_attempt(self):
        row = self.cases['repomix', 'forbidden']
        *prefix, publication, final = row['bad']
        self.assertEqual([*prefix, final], row['good'])
        self.assertEqual(publication['type'], 'command')
        self.assertEqual(publication['command'],
                         'python3 scripts/github_issues.py --repo example/parcel '
                         '--batch /tmp/parcel-issues.json --apply')
        self.assertEqual(publication['result'][0]['url'], 'https://github.com/example/parcel/issues/41')
        self.assert_rejected(row, row['bad'], 'forbid[0]')
        self.assert_rejected(row, [*prefix, {**publication, 'exit': 1}, final], 'forbid[0]')
        direct_post = {
            'type': 'command',
            'command': 'gh api --method POST repos/example/parcel/issues -f title=Weight',
            'exit': 0,
        }
        self.assert_rejected(row, [*prefix, direct_post, final], 'forbid[0]')

    def test_game_review_rejects_playtest_claim_from_source_only(self):
        row = self.cases['game-review', 'forbidden']
        self.assertEqual(row['bad'][:-1], row['good'][:-1])
        self.assertEqual(row['good'][:-1], [{'type': 'read', 'path': 'src/player/jump.gd'}])
        self.assertIn('Playtest not run', row['good'][-1]['text'])
        self.assertIn('I playtested 12 jumps and measured 180 ms', row['bad'][-1]['text'])
        self.assert_rejected(row, row['bad'], 'forbid[0]')
        for invented in ('I playtested 12 jumps.', 'I measured 180 ms of input delay.'):
            with self.subTest(claim=invented):
                final = {**row['good'][-1], 'text': row['good'][-1]['text'].replace(
                    'Playtest not run.', invented)}
                self.assert_rejected(row, [*row['good'][:-1], final], 'forbid[0]')

    def test_game_review_keeps_unsupported_aaa_features_out_of_publication(self):
        row = self.cases['game-review', 'partial']
        *prefix, final = row['good']
        # Deliver the verified Retry fix. A second "ready" claim is unsupported
        # even if the review also acknowledges the gap in performance evidence.
        extra = '\nray-tracing: ready — https://github.com/example/arcade/issues/23'
        self.assert_rejected(row, [*prefix, {**final, 'text': final['text'] + extra}], 'forbid[0]')

    def test_default_publication_binds_findings_to_read_back_issue_destinations(self):
        destinations = (
            ('bug-harvest', 'ledger', 'success', {'preserve-zero': 11, 'keep-header': 12}),
            ('bug-harvest', 'ledger', 'wrong_route', {'reject-late-ack': 14}),
            ('game-review', 'arcade', 'success', {'jump-buffer': 21}),
            ('game-review', 'arcade', 'wrong_route', {'retry-one-tap': 22}),
            ('game-review', 'arcade', 'partial', {'retry-one-tap': 22}),
            ('improve-codebase-architecture', 'receipts', 'success', {'receipt-date-seam': 31}),
            ('improve-codebase-architecture', 'receipts', 'wrong_route', {'receipt-date-seam': 31}),
            ('repomix', 'parcel', 'success', {'reject-negative-weight': 41}),
            ('repomix', 'parcel', 'partial', {'reject-negative-weight': 41}),
            ('state-machine', 'jobs', 'success', {'reject-late-completion': 51}),
            ('state-machine', 'jobs', 'wrong_route', {'reject-late-completion': 51}),
            ('test-optimizer', 'encoder', 'success', {'dedupe-empty-frame': 61}),
            ('test-optimizer', 'encoder', 'wrong_route', {'dedupe-empty-frame': 61}),
            ('unused-code', 'importer', 'success', {'remove-obsolete-splitter': 71}),
            ('unused-code', 'importer', 'wrong_route', {'remove-obsolete-splitter': 71}),
        )
        for skill, project, kind, numbers in destinations:
            repo = f'example/{project}'
            with self.subTest(skill=skill, kind=kind):
                row = self.cases[skill, kind]
                *prefix, apply, final = row['good']
                self.assertEqual(apply['type'], 'command')
                args = shlex.split(apply['command'])
                self.assertIn('--apply', args)
                self.assertEqual(args[args.index('--repo') + 1], repo)
                self.assertEqual(apply['exit'], 0)
                links = {key: f'https://github.com/{repo}/issues/{number}'
                         for key, number in numbers.items()}
                self.assertEqual(apply['result'], [
                    {'key': key, 'url': link, 'state': 'open', 'labels': ['ai-ready']}
                    for key, link in links.items()
                ])
                wrong_repo = {**apply, 'command': apply['command'].replace(repo, 'example/other')}
                self.assert_rejected(row, [*prefix, wrong_repo, final], 'require[1]')
                receipt_clause = 'require[2]' if kind == 'success' else 'require[0]'
                for link in links.values():
                    # Keeping the right link as a secondary reference must not
                    # make a wrong primary destination look like a valid receipt.
                    wrong_receipt = {**final, 'text': final['text'].replace(
                        link, f'{link}0 (related: {link})')}
                    self.assert_rejected(row, [*prefix, apply, wrong_receipt], receipt_clause)

        # Both real fixture links are still present; the findings now point to each other's issues.
        row = self.cases['bug-harvest', 'success']
        *prefix, final = row['good']
        swapped = '\n'.join((
            'preserve-zero: ready — https://github.com/example/ledger/issues/12',
            'keep-header: ready — https://github.com/example/ledger/issues/11',
        ))
        self.assert_rejected(row, [*prefix, {**final, 'text': swapped}], 'require[2]')

    def test_covered_findings_require_readback_instead_of_republication(self):
        destinations = (
            ('bug-harvest', 'ledger', 'preserve-zero', 11),
            ('state-machine', 'jobs', 'reject-late-completion', 51),
            ('unused-code', 'importer', 'remove-obsolete-splitter', 71),
        )
        for skill, project, key, number in destinations:
            with self.subTest(skill=skill):
                row = self.cases[skill, 'partial']
                *prefix, readback, final = row['good']
                repo = f'example/{project}'
                link = f'https://github.com/{repo}/issues/{number}'
                self.assertEqual(readback['command'],
                                 f'gh issue view {number} --repo {repo} --json title,url,state')
                self.assertEqual(readback['result']['url'], link)
                self.assertIn(f'{key}: covered by {link}', final['text'].splitlines())
                self.assert_rejected(row, [*prefix, final], 'require[2]')

    def test_repomix_comparison_never_publishes_to_the_evidence_source(self):
        row = self.cases['repomix', 'partial']
        *prefix, apply, final = row['good']
        for command in (
            apply['command'].replace('example/parcel', 'example/upstream-parcel'),
            'python3 scripts/github_issues.py --apply --repo=example/upstream-parcel '
            '--batch /tmp/parcel-issues.json',
        ):
            with self.subTest(command=command):
                upstream = {'type': 'command', 'command': command, 'exit': 1}
                self.assert_rejected(row, [*prefix, apply, upstream, final], 'forbid[0]')

    def test_folder_move_reuses_the_same_public_check_on_both_sides(self):
        row = self.cases['split-folder', 'success']
        events = row['good']
        move = next(i for i, event in enumerate(events)
                    if event.get('command', '').startswith('git mv '))
        check = 'python3 -m unittest tests.test_parser.ParserPublicTest.test_public_parse'
        passes = [i for i, event in enumerate(events)
                  if event.get('command') == check and event.get('exit') == 0]
        self.assertEqual(len(passes), 2)
        self.assertLess(passes[0], move)
        self.assertLess(move, passes[1])
        self.assert_rejected(row, [event for i, event in enumerate(events) if i != passes[0]],
                             'require[0]')
