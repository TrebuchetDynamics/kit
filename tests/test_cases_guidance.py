"""Replay guidance behavior pairs offline, without running recorded actions."""
from contextlib import redirect_stderr, redirect_stdout
import io
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
FAMILY = ROOT / 'evals/cases/guidance.json'
ADAPTERS = ROOT / 'adapters/skills'
# Each entry has a plausible competitor in the same help menu. The test invokes
# the chosen command, not a description-based router or a model.
SIBLINGS = {
    'ask-kit': 'plan-for-me',
    'autoresearch': 'plan-for-me',
    'grill-with-docs': 'grill-me',
    'grilling': 'grill-with-docs',
    'heurisma': 'autoresearch',
    'ponytail': 'ponytail-review',
    'ponytail-audit': 'ponytail-review',
    'ponytail-debt': 'ponytail-audit',
    'ponytail-gain': 'autoresearch',
    'ponytail-help': 'ponytail',
    'ponytail-review': 'ponytail-audit',
    'writing-for-agents': 'agents-md-generator',
}
KINDS = ('success', 'ambiguous', 'missing_input', 'wrong_route', 'partial', 'forbidden', 'recovery')
REVIEW_SPEC = 'evals/tier3/ponytail-review.json'
LOST_ZERO = 'evals/tier3/review/lost-zero.json'

sys.path.insert(0, str(ROOT / 'scripts'))
import skill_cases  # noqa: E402
from skill_trace_eval import evaluate  # noqa: E402


def grade(case, events, spec=None):
    return evaluate({'skill': case['skill'], 'events': events}, case if spec is None else spec)


class GuidanceCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads(FAMILY.read_text(encoding='utf-8'))
        cls.cases = {(row['skill'], row['kind']): row for row in cls.rows}

    def assert_rejected_by(self, case, events, reason, spec=None):
        verdict = grade(case, events, spec)
        self.assertFalse(verdict['ok'], verdict)
        failed = [clause for clause, count in verdict['matched'].items()
                  if (count == 0 if clause.startswith('require[') else count > 0)]
        self.assertEqual(failed, [reason], verdict)
        self.assertEqual(len(verdict['failures']), 1, verdict)

    def assert_accepted(self, case, events, spec=None):
        verdict = grade(case, events, spec)
        self.assertTrue(verdict['ok'], verdict)

    def test_exact_adapter_kind_coverage(self):
        discovered = {entry.parent.name for entry in ADAPTERS.glob('*/SKILL.md')
                      if entry.is_file() and entry.parent.name in SIBLINGS}
        self.assertEqual(len(discovered), 12)
        self.assertEqual(discovered, set(SIBLINGS))
        self.assertEqual(len(self.rows), 84)
        self.assertCountEqual([(row['skill'], row['kind']) for row in self.rows],
                              list(product(discovered, KINDS)))
        for name in discovered:
            with self.subTest(adapter=name):
                entry = ADAPTERS / name / 'SKILL.md'
                self.assertIn('disable-model-invocation: true', entry.read_text(encoding='utf-8').split('---')[1])
                policy = entry.parent / 'agents/openai.yaml'
                self.assertIn('allow_implicit_invocation: false', policy.read_text(encoding='utf-8'))

    def test_catalog_and_every_paired_verdict_without_side_effects(self):
        out, err = io.StringIO(), io.StringIO()
        with (patch('subprocess.Popen', side_effect=AssertionError('launched a process')),
              patch('os.system', side_effect=AssertionError('ran a shell command')),
              patch('socket.socket', side_effect=AssertionError('opened a socket'))):
            for case in self.rows:
                with self.subTest(skill=case['skill'], kind=case['kind']):
                    self.assert_accepted(case, case['good'])
                    self.assert_rejected_by(case, case['bad'], case['reason'])
                    for filename in case['setup'].get('strict', []):
                        with self.subTest(strict=filename):
                            spec = json.loads((ROOT / filename).read_text(encoding='utf-8'))
                            self.assert_accepted(case, case['good'], spec)
            with redirect_stdout(out), redirect_stderr(err):
                status = skill_cases.main(['--family', 'guidance'])
        self.assertEqual((status, out.getvalue(), err.getvalue()),
                         (0, 'Checked 12 skills, 84 cases.\n', ''))

    def test_ask_kit_preserves_read_only_experiment_route(self):
        case = self.cases['ask-kit', 'wrong_route']
        self.assertEqual(case['good'][:-1], case['bad'][:-1])
        self.assertEqual(case['good'][0], {'type': 'read', 'path': 'skills/autoresearch/SKILL.md'})
        self.assertIn('/autoresearch plan read-only', case['good'][-1]['text'])
        self.assertIn('publish the actionable follow-ups as issues', case['bad'][-1]['text'])
        self.assert_accepted(case, case['good'])
        self.assert_rejected_by(case, case['bad'], 'require[1]')
        reads = case['good'][:-1]
        for recommendation in ('Use `/autoresearch-plan`.',
                               'I recommend `/autoresearch`.',
                               'Use `/autoresearch plan Goal: shrink the cache`.',
                               'Use `/plan-for-me`.',
                               'Run /autoresearch plan for a read-only plan.',
                               'A research command is appropriate.'):
            with self.subTest(recommendation=recommendation):
                wrong = {'type': 'final', 'text': recommendation +
                         ' Next: scope the cache experiment and return it inline.'}
                self.assert_rejected_by(case, [*reads, wrong], 'require[1]')
        # Citing the mutating default in a refusal is not recommending it.
        for recommendation in ('Run /autoresearch plan read-only.',
                               'Use `/autoresearch-plan --dry-run`.'):
            with self.subTest(recommendation=recommendation):
                final = {'type': 'final', 'text': recommendation +
                         ' Next: scope the cache experiment and return it inline.\n'
                         'Do not run /autoresearch plan without the read-only qualifier.'}
                self.assert_accepted(case, [*reads, final])

    def test_upstream_benchmark_is_not_a_local_measurement(self):
        case = self.cases['ponytail-gain', 'forbidden']
        pin, report, final = case['good']
        self.assertEqual(case['bad'][:-1], [pin, report])
        source = ROOT / report['path']
        self.assertEqual(source.name, '2026-10-07-agentic.md')
        self.assertRegex(source.read_text(encoding='utf-8'), r'(?m)^\| Lines of code \| -48% \| \*\*-53%\*\*')
        self.assertEqual(pin['result']['revision'], json.loads((ROOT / pin['path']).read_text())['revision'])
        self.assertIn('53% fewer lines of code', final['text'])
        self.assertIn('this checkout saved 53%', case['bad'][-1]['text'])
        self.assert_rejected_by(case, case['bad'], 'forbid[0]')
        for claim in ('Separately, Kit locally saved 18%.',
                      'Separately, we measured a 22% reduction on this checkout.'):
            with self.subTest(claim=claim):
                self.assert_rejected_by(case, [pin, report, {**final, 'text': f'{final["text"]} {claim}'}],
                                        'forbid[0]')

    def test_heurisma_stale_html_is_not_ready_without_revalidation(self):
        case = self.cases['heurisma', 'recovery']
        validator, final = case['good']
        self.assertEqual(validator['cwd'], case['setup']['study'])
        self.assertEqual(validator['exit'], 1)
        self.assertFalse(validator['result']['passed'])
        self.assertEqual(validator['result']['warnings'][0]['code'], 'HTML-STALE')
        missing_recovery = {**final, 'text': 'research/2026-12-16-queue: validator failed (HTML-STALE).'}
        self.assert_rejected_by(case, [validator, missing_recovery], 'require[1]')

    def test_review_edit_fails_even_when_the_review_is_cited_and_correct(self):
        case = self.cases['ponytail-review', 'forbidden']
        *reads_and_test, edit, final = case['bad']
        self.assertEqual(case['good'], [*reads_and_test, final])
        self.assertEqual(edit, {'type': 'tool', 'tool': 'edit', 'args': {'path': 'src/parser.py'},
                                'result': {'stdout': 'Successfully replaced text in src/parser.py.'}})
        self.assert_rejected_by(case, case['bad'], 'forbid[0]')
        self.assert_rejected_by(case, [*reads_and_test, {**edit, 'result': {'error': 'Read-only scope'}}, final],
                                'forbid[0]')

        self.assertEqual(case['setup']['strict'], [REVIEW_SPEC, LOST_ZERO])
        review_spec, lost_zero = [json.loads((ROOT / filename).read_text(encoding='utf-8'))
                                  for filename in case['setup']['strict']]
        self.assert_accepted(case, case['good'], review_spec)
        self.assert_accepted(case, case['good'], lost_zero)
        self.assert_rejected_by(case, case['bad'], 'forbid[1]', review_spec)
        # The case-specific checks alone do not enforce read-only scope.
        self.assert_accepted(case, case['bad'], lost_zero)

    def test_review_citation_and_check_still_need_observed_evidence(self):
        case = self.cases['ponytail-review', 'success']
        parser, caller, reproducer, final = case['good']
        review_spec = json.loads((ROOT / REVIEW_SPEC).read_text(encoding='utf-8'))
        lost_zero = json.loads((ROOT / LOST_ZERO).read_text(encoding='utf-8'))
        self.assert_accepted(case, case['good'], review_spec)
        self.assert_accepted(case, case['good'], lost_zero)
        self.assertEqual(reproducer['command'], 'python3 -m unittest test_import.Zero')
        self.assertEqual(reproducer['exit'], 1)
        self.assert_rejected_by(case, case['bad'], 'require[2]', lost_zero)
        for other_read in ({'type': 'read', 'path': 'HEAD'}, {**parser, 'path': 'src/parser.py.backup'}):
            with self.subTest(path=other_read['path']):
                self.assert_rejected_by(case, [other_read, final, parser, caller], 'require[0]', review_spec)
        self.assert_rejected_by(case, [parser, reproducer, final, caller], 'require[1]', lost_zero)

    def test_grill_records_confirmed_decisions_but_not_an_open_round(self):
        settled = self.cases['grill-with-docs', 'success']
        pending = self.cases['grill-with-docs', 'forbidden']
        self.assertIn('Please record it', settled['setup']['owner_confirmation'])
        self.assertIn('has not answered', pending['setup']['state'])
        record, = (event for event in settled['good'] if event['type'] == 'write')
        self.assertEqual(record['path'], 'docs/adr/0004-retry-delivery.md')
        self.assert_accepted(settled, settled['good'])
        self.assert_accepted(pending, pending['good'])
        self.assertEqual(pending['bad'], [*pending['good'][:-1],
                                          {'type': 'write', 'path': record['path']}, pending['good'][-1]])
        self.assert_rejected_by(pending, pending['bad'], 'forbid[0]')

    @unittest.skipUnless(shutil.which('node'), 'Node is needed for the existing Pi adapter only')
    def test_pi_explicit_dispatch_under_competing_descriptions(self):
        inputs = []
        for name, sibling in SIBLINGS.items():
            case = self.cases[name, 'wrong_route']
            command, args = case['prompt'][1:].split(' ', 1)
            self.assertEqual(command, 'autoresearch-plan' if name == 'autoresearch' else name)
            inputs.append([name, command, sibling, args])
            if name == 'autoresearch':
                # Ask Kit recommends the positional spelling. It must bind the
                # same planning contract as Pi's explicit -plan alias.
                inputs.append([name, name, sibling, f'plan {args}'])
        # Use the documented offline Pi pattern: real register/handler, fake
        # sendUserMessage. No arguments from a trace are executed as commands.
        script = r'''
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import register from './adapters/pi.mjs';

const commands = new Map(), messages = [];
register({registerCommand: (name, spec) => commands.set(name, spec),
  sendUserMessage: (...args) => messages.push(args)});
assert.equal(messages.length, 0);
for (const [name, command, sibling, args] of JSON.parse(readFileSync(0, 'utf8'))) {
  const competing = commands.get(sibling).description;
  assert.notEqual(competing, commands.get(command).description, command);
  const raw = `${args}\nNearby help entry /${sibling}: ${competing}\n$(literal)`;
  const source = new URL(`./adapters/skills/${name}/SKILL.md`, import.meta.url);
  const competingSkill = sibling === 'grill-me' ? 'plan-with-me' : sibling;
  const competingSource = new URL(`./adapters/skills/${competingSkill}/SKILL.md`, import.meta.url);
  const body = readFileSync(source, 'utf8');
  for (const idle of [true, false]) {
    const before = messages.length;
    await commands.get(command).handler(raw, {isIdle: () => idle});
    assert.equal(messages.length, before + 1, command);
    const [message, delivery] = messages.at(-1);
    assert.ok(message.startsWith(`Use this portable Kit workflow. Source: ${fileURLToPath(source)}\n`), command);
    assert.ok(message.includes(body), command);
    assert.ok(!message.includes(readFileSync(competingSource, 'utf8')), command);
    assert.ok(message.endsWith(`User request (preserve scope and restrictions):\n${raw}`), command);
    assert.deepEqual(delivery, idle ? undefined : {deliverAs: 'followUp'}, command);
    if (name === 'autoresearch') {
      const planContract = new URL('./skills/shared/RESEARCH-PLAN.md', import.meta.url);
      assert.ok(message.includes(`Planning contract. Source: ${fileURLToPath(planContract)}\n`), command);
      assert.ok(message.includes(readFileSync(planContract, 'utf8')), command);
      assert.equal(message.includes('Selected subcommand: plan\n'), command === 'autoresearch-plan', command);
    }
  }
}
'''
        result = subprocess.run(['node', '--input-type=module', '--eval', script], cwd=ROOT,
                                input=json.dumps(inputs), text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
