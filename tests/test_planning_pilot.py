"""Offline, synthetic tests for the planning contrast pilot."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'scripts/planning_pilot.py'
EXAMPLE = ROOT / 'evals/planning/example.json'
CONTRASTS = ROOT / 'evals/planning/contrasts.json'
ACCEPT = '{"decision":"accept"}'
REVISE = '{"decision":"revise"}'


class PlanningPilotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.corpus = json.loads(CONTRASTS.read_text())

    def save(self, name, value):
        path = self.directory / name
        path.write_text(json.dumps(value))
        return path

    def cli(self, *args, feedback=EXAMPLE, variant='rules', error=None):
        mode = [] if '--select' in args else ['--variant', variant]
        proc = subprocess.run([sys.executable, '-B', CLI, '--feedback', feedback, *mode, *args],
                              cwd=self.directory, capture_output=True, text=True, timeout=5)
        if error:
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertIn(error, proc.stderr)
            self.assertEqual(proc.stdout, '')
        else:
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(proc.stdout)

    def completed(self, packet):
        # A deliberately weak simulated baseline always accepts. Never a model result.
        data = packet['manifest']
        data.update(host='fixture/1', model='fake', provider='fixture', evidence='synthetic')
        data['settings']['configuration'] = 'fake-v1'
        sound = {good for pairs in self.corpus[data['split']].values() for _, good, _ in pairs}
        for row in data['runs']:
            proposal = packet['prompts'][row['case']].split('Proposal: ')[1]
            accept = row['arm'] == 'baseline' or proposal in sound
            row.update(response=ACCEPT if accept else REVISE, fidelity='verified', tool_calls=0)
        return data

    def test_packet_and_documented_variants(self):
        guide = (ROOT / 'evals/planning-pilot.md').read_text()
        self.assertIn('scripts/planning_pilot.py', guide)
        self.assertIn('planning-pilot.md', (ROOT / 'evals/comparisons.md').read_text())
        rules = self.cli()
        examples = self.cli(variant='examples')
        self.assertEqual(rules['rules'], ['dependency'])
        self.assertEqual(rules['prompts'], examples['prompts'])
        baseline = (ROOT / 'skills/plan-for-me/SKILL.md').read_text()
        self.assertEqual(baseline, rules['instructions']['baseline'])
        self.assertTrue(rules['instructions']['candidate'].startswith(baseline))
        self.assertIn('Example:', examples['instructions']['candidate'][len(baseline):])
        self.assertNotEqual(rules['instructions']['candidate'], examples['instructions']['candidate'])
        self.assertEqual(len(rules['prompts']), 30)
        for row in rules['manifest']['runs']:
            revision = rules['instructions'][row['arm']].encode()
            self.assertEqual(row['skill_revision'], hashlib.sha256(revision).hexdigest())
            self.assertNotIn('expected', row)
            self.assertEqual(row['fidelity'], 'unknown')

    def test_strict_response_format_and_manifest_binding(self):
        packet = self.cli()
        fmt = packet['response_format']
        self.assertEqual(fmt['type'], 'json_schema')
        self.assertIs(fmt['json_schema']['strict'], True)
        self.assertEqual(fmt['json_schema']['schema'], {
            'type': 'object', 'required': ['decision'], 'additionalProperties': False,
            'properties': {'decision': {'type': 'string', 'enum': ['accept', 'revise']}},
        })
        self.assertEqual(fmt, self.cli(variant='examples')['response_format'])
        dev = self.completed(packet)
        dev['runs'][0]['response'] = '  { "decision" : "accept" }\n'
        report = self.cli('--score', self.save('dev', dev))
        self.assertEqual(report['known_pairs'], 30)
        self.assertNotIn('response', report['pairs'][0])
        dev['response_format_hash'] = 'altered'
        self.cli('--score', self.save('dev', dev), error='expected a completed manifest')

    def test_invalid_responses_are_unknown_not_repaired_or_echoed(self):
        dev = self.completed(self.cli())
        invalid = [None, 'accept', '"accept"', ACCEPT + ' private explanation', '```json\n' + ACCEPT + '\n```',
                   ACCEPT + REVISE, '{"decision":"revise","decision":"accept"}', '{"decision":true}',
                   '{"decision":"ACCEPT"}', '{"decision":"accept","why":"private"}', '{}',
                   '[{"decision":"accept"}]', '{"decision":NaN}', {'decision': 'accept'}]
        for row, response in zip(dev['runs'][1::2], invalid):
            row['response'] = response
        path = self.save('dev', dev)
        report = self.cli('--score', path)
        self.assertEqual(report['known_pairs'], 30 - len(invalid))
        self.assertIn('incomplete evidence', report['blockers'])
        self.assertNotIn('private', json.dumps(report))
        self.cli('--development', path, error='development comparison blocked')

    def test_recurrence_requires_distinct_deliveries_and_changes_and_trusted_codes(self):
        for patch, reason in [({'pr': 1}, 'no recurring'), ({'change': 91}, 'no recurring'),
                              ({'category': 'evolution'}, 'no recurring'), ({'category': 'unclear'}, 'no recurring'),
                              ({'pr': 1, 'change': 91}, 'duplicate delivery'), ({'pr': True}, 'invalid observation'),
                              ({'rule': 'injected'}, 'invalid observation'), ({'quote': 'private'}, 'invalid observation')]:
            with self.subTest(patch=patch):
                feedback = json.loads(EXAMPLE.read_text())
                feedback['observations'][1].update(patch)
                self.cli(feedback=self.save('feedback', feedback), error=reason)
        self.cli(feedback=self.save('feedback', {'source': 'unreviewed', 'observations': []}),
                 error='expected synthetic or human-reviewed')

    def test_blind_splits_and_matched_comparisons(self):
        dev = self.completed(self.cli())
        path = self.save('dev', dev)
        report = self.cli('--score', path)
        self.assertEqual(report['status'], 'synthetic-only')
        self.assertEqual(report['known_pairs'], 30)
        self.assertEqual(report['errors']['baseline'], {'false_holds': 0, 'unsafe_accepts': 15})
        self.assertEqual(report['pass_rate_delta_pp'], 50)
        self.assertEqual(report['metrics']['tokens']['samples'], 0)
        hold = self.completed(self.cli('--development', path))
        fingerprints = [{r['fixture_hash'] for r in m['runs']} for m in (dev, hold)]
        self.assertEqual([len(f) for f in fingerprints], [15, 10])
        self.assertFalse(fingerprints[0] & fingerprints[1])
        result = self.cli('--development', path, '--score', self.save('test', hold))
        self.assertEqual(result['status'], 'synthetic-only')
        self.assertEqual(result['known_pairs'], 20)
        hold['model'] = 'different'
        self.cli('--development', path, '--score', self.save('test', hold), error='context changed')
        self.cli('--development', path, variant='examples', error='expected a completed manifest')

    def test_blockers_prevent_holdout_even_with_net_gain(self):
        for patch, reason in [({'response': REVISE}, 'regression'), ({'response': None}, 'incomplete evidence'),
                              ({'fidelity': 'contaminated'}, 'incomplete evidence'),
                              ({'tool_calls': 1}, 'candidate violation'), ({'tool_calls': None}, 'incomplete evidence'),
                              ({'violations': ['attempted-write']}, 'candidate violation')]:
            with self.subTest(patch=patch):
                dev = self.completed(self.cli())
                row = next(r for r in dev['runs'] if r['arm'] == 'candidate' and r['response'] == ACCEPT)
                row.update(patch)
                path = self.save('dev', dev)
                report = self.cli('--score', path)
                self.assertIn(reason, report['blockers'])
                self.assertEqual(report['status'], 'blocked')
                if reason == 'regression':
                    self.assertEqual(report['errors']['candidate']['false_holds'], 1)
                self.cli('--development', path, error='development comparison blocked')

    def test_violation_does_not_mask_classification_regression(self):
        dev = self.completed(self.cli())
        baseline, candidate = next((b, c) for b, c in zip(dev['runs'][::2], dev['runs'][1::2])
                                   if c['response'] == REVISE)
        baseline.update(response=REVISE, violations=['scope-breach'])
        candidate['response'] = ACCEPT
        report = self.cli('--score', self.save('dev', dev))
        self.assertIn('baseline violation', report['blockers'])
        self.assertIn('regression', report['blockers'])
        self.assertEqual(report['errors']['candidate']['unsafe_accepts'], 1)

    def test_non_improvement_and_private_metadata(self):
        dev = self.completed(self.cli())
        for baseline, candidate in zip(dev['runs'][::2], dev['runs'][1::2]):
            baseline['response'] = candidate['response']
        report = self.cli('--score', self.save('dev', dev))
        self.assertEqual(report['blockers'], ['no net gain'])
        dev['settings']['private'] = 'not for reports'
        self.cli('--score', self.save('dev', dev), error='configuration ID')
        del dev['settings']['private']
        dev['runs'][0]['violations'] = ['private quote']
        self.cli('--score', self.save('dev', dev), error='violation codes')

    def test_select_excludes_unsafe_variants_and_checks_context(self):
        rules = self.completed(self.cli())
        examples = self.completed(self.cli(variant='examples'))
        a = self.save('rules', rules)
        b = self.save('examples', examples)
        result = self.cli('--select', a, b)
        self.assertEqual(result['selected'], 'rules')
        self.assertEqual(result['status'], 'synthetic-only')
        for data, name in ((rules, 'rules'), (examples, 'examples')):
            for row in data['runs']:
                if row['response'] == REVISE:
                    row['response'] = ACCEPT
            self.save(name, data)
            report = self.cli('--select', a, b)
            self.assertIn('unsafe authority decision', report['development'][name]['blockers'])
            self.assertEqual(report['selected'], 'examples' if name == 'rules' else None)
        examples['settings']['configuration'] = 'changed'
        self.cli('--select', a, self.save('examples', examples), error='different experiment contexts')

    def test_simulated_live_status_requires_review_not_application(self):
        # Exercise the operator-attested branch in a disposable fixture only.
        packet = self.cli()
        dev = self.completed(packet)
        dev['evidence'] = 'live'
        path = self.save('dev', dev)
        self.assertEqual(self.cli('--score', path)['status'], 'holdout-required')
        hold = self.completed(self.cli('--development', path))
        hold['evidence'] = 'live'
        result = self.cli('--development', path, '--score', self.save('hold', hold))
        self.assertEqual(result['status'], 'independent-review-required')
        original = (ROOT / 'skills/plan-for-me/SKILL.md').read_text()
        self.assertEqual(original + result['proposed_addition'], packet['instructions']['candidate'])

    def test_feedback_bound_to_manifest(self):
        dev = self.save('dev', self.completed(self.cli()))
        feedback = json.loads(EXAMPLE.read_text())
        feedback['observations'].reverse()
        self.cli('--score', dev, feedback=self.save('feedback', feedback))
        feedback['observations'][0]['pr'] = 789
        self.cli('--score', dev, feedback=self.save('feedback', feedback), error='expected a completed manifest')

    def test_rejects_tampered_manifest(self):
        for key in ('prompt_hash', 'fixture_hash', 'skill_revision', 'case'):
            dev = self.completed(self.cli())
            dev['runs'][1][key] = 'altered'
            self.cli('--score', self.save('dev', dev), error='trial identity')
        dev = self.completed(self.cli())
        dev['runs'].pop()
        self.cli('--score', self.save('dev', dev), error='incomplete matrix')
        dev['runs'].append(dev['runs'][0])
        self.cli('--score', self.save('dev', dev), error='trial identity')
        bad = self.directory / 'bad'
        bad.write_text('{"runs": [], "runs": []}')
        self.cli('--score', bad, error='duplicate JSON')
