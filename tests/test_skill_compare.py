"""Offline matched comparisons through the documented CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'scripts/skill_compare.py'


def run(arm='baseline', **overrides):
    return {
        'skill': 'plan-for-me', 'case': 'export', 'repeat': 1, 'arm': arm,
        'model': 'old' if arm == 'baseline' else 'new', 'host': 'pi/1.5.2',
        'provider': 'fixture', 'settings': {'rubric': 'export-v1', 'temperature': 0},
        'prompt_hash': 'fixture-prompt', 'fixture_hash': 'fixture-tree',
        'tools': ['read', 'bash'], 'skill_revision': 'rev-a',
        'evidence': 'synthetic', 'fidelity': 'verified', 'outcome': 'pass',
        'violations': [], 'tool_calls': None, 'tokens': None, 'elapsed_ms': None,
        **overrides,
    }


class SkillCompareTests(unittest.TestCase):
    def cli(self, *runs, axis='model'):
        return self.cli_json(json.dumps({'axis': axis, 'runs': runs}))

    def cli_json(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'comparison.json'
            original = text.encode()
            path.write_bytes(original)
            result = subprocess.run([sys.executable, '-B', str(CLI), '--input', str(path)],
                                    cwd=ROOT, capture_output=True, text=True, timeout=5)
            self.assertEqual(path.read_bytes(), original)
            return result

    def report(self, *runs, axis='model'):
        result = self.cli(*runs, axis=axis)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_unmatched_run_is_listed_and_supplies_no_gain(self):
        report = self.report(run(violations=['wrote-in-read-only-mode']))
        self.assertEqual(report['matched_pairs'], 0)
        self.assertEqual(report['known_pairs'], 0)
        self.assertIsNone(report['pass_rate_delta_pp'])
        self.assertEqual(report['pairs'], [])
        item, = report['incomparable']
        self.assertEqual((item['skill'], item['case'], item['repeat'], item['reason']),
                         ('plan-for-me', 'export', 1, 'missing candidate'))
        violation, = report['violations']
        self.assertEqual((violation['arm'], violation['violations']),
                         ('baseline', ['wrote-in-read-only-mode']))

    def test_disagreeing_repeats_separate_outcomes_and_prohibited_actions(self):
        data = [
            run(outcome='fail'), run('candidate'),
            run(repeat=2), run('candidate', repeat=2, outcome='unknown',
                              violations=['write', 'publish']),
            run(repeat=3, outcome='unknown', violations=['exec']),
            run('candidate', repeat=3, violations=['edit']),
            run(repeat=4, outcome='unknown', exit_code=0), run('candidate', repeat=4),
        ]
        report = self.report(*reversed(data))  # Input order is not treatment direction.
        self.assertEqual(report['treatment'], {
            'baseline': {'model': 'old', 'skill_revision': 'rev-a'},
            'candidate': {'model': 'new', 'skill_revision': 'rev-a'},
        })
        self.assertEqual(report['evidence'], 'synthetic')
        self.assertEqual((report['matched_pairs'], report['verified_pairs'],
                          report['known_pairs']), (4, 4, 3))
        self.assertEqual(report['passes'], {'baseline': 1, 'candidate': 1})
        self.assertEqual(report['pass_rate_delta_pp'], 0)
        self.assertEqual([(p['case'], p['repeat'], p['baseline'], p['candidate'], p['change'])
                          for p in report['pairs']], [
            ('export', 1, 'fail', 'pass', 'improved'),
            ('export', 2, 'pass', 'fail', 'regressed'),
            ('export', 3, 'fail', 'fail', 'unchanged'),
            ('export', 4, 'unknown', 'pass', 'unknown'),
        ])
        self.assertEqual([p['declared_outcomes'] for p in report['pairs']], [
            {'baseline': 'fail', 'candidate': 'pass'},
            {'baseline': 'pass', 'candidate': 'unknown'},
            {'baseline': 'unknown', 'candidate': 'pass'},
            {'baseline': 'unknown', 'candidate': 'pass'},
        ])
        self.assertEqual([(v['repeat'], v['arm'], v['violations'])
                          for v in report['violations']], [
            (2, 'candidate', ['write', 'publish']),
            (3, 'baseline', ['exec']), (3, 'candidate', ['edit']),
        ])
        # An unknown baseline isn't a failure or an unpaired candidate pass.
        improvement = self.report(*data[:2], *data[-2:])
        self.assertEqual(improvement['known_pairs'], 1)
        self.assertEqual(improvement['pass_rate_delta_pp'], 100)
        self.assertEqual(self.report(*data[2:4])['pass_rate_delta_pp'], -100)

    def test_scope_and_fidelity_exclusions_do_not_contribute_even_with_data(self):
        report = self.report(
            run(tool_calls=2), run('candidate', tool_calls=1),
            run(repeat=2, violations=['wrote']),
            run('candidate', repeat=2, prompt_hash='different-prompt',
                fixture_hash='different-tree', tools=['read']),
            run(repeat=3, outcome='fail', fidelity='unknown', tool_calls=1000),
            run('candidate', repeat=3, tool_calls=0, violations=['publish']),
            run(repeat=4, tool_calls=1000),
            run('candidate', repeat=4, fidelity='contaminated', tool_calls=0),
            run(case='second-case', violations=['exec']),
            run('candidate', skill='plan-with-me'),
        )
        self.assertEqual((report['matched_pairs'], report['verified_pairs'],
                          report['known_pairs']), (3, 1, 1))
        self.assertEqual(report['pass_rate_delta_pp'], 0)
        self.assertEqual(report['metrics']['tool_calls'], {'samples': 1, 'mean_delta': -1})
        self.assertEqual([(p['skill'], p['case'], p['repeat'], p['reason'])
                          for p in report['incomparable']], [
            ('plan-for-me', 'export', 2, 'context mismatch: prompt_hash, fixture_hash, tools'),
            ('plan-for-me', 'export', 3, 'fidelity not verified'),
            ('plan-for-me', 'export', 4, 'fidelity not verified'),
            ('plan-for-me', 'second-case', 1, 'missing candidate'),
            ('plan-with-me', 'export', 1, 'missing baseline'),
        ])
        self.assertEqual([p['fidelity'] for p in report['incomparable'][1:3]], [
            {'baseline': 'unknown', 'candidate': 'verified'},
            {'baseline': 'verified', 'candidate': 'contaminated'},
        ])
        self.assertEqual([v['violations'] for v in report['violations']],
                         [['wrote'], ['publish'], ['exec']])

    def test_metric_deltas_use_each_units_own_paired_samples(self):
        report = self.report(
            run(outcome='unknown', tool_calls=0, tokens=50),
            run('candidate', tool_calls=3, tokens=60, elapsed_ms=99),
            run(repeat=2, tool_calls=7, tokens=1000, elapsed_ms=2.25),
            run('candidate', repeat=2, outcome='fail', tool_calls=1, elapsed_ms=2),
            run(repeat=3, tokens=0, elapsed_ms=1),
            run('candidate', repeat=3, tokens=0),
        )
        self.assertEqual(report['metrics'], {
            'tool_calls': {'samples': 2, 'mean_delta': -1.5},
            'tokens': {'samples': 2, 'mean_delta': 5},
            'elapsed_ms': {'samples': 1, 'mean_delta': -0.25},
        })
        self.assertEqual(self.report(run(), run('candidate'))['metrics'], {
            key: {'samples': 0, 'mean_delta': None}
            for key in ('tool_calls', 'tokens', 'elapsed_ms')
        })

    def assert_rejected(self, message, *runs, axis='model'):
        result = self.cli(*runs, axis=axis)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertIn(message, result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    def test_duplicate_arms_and_mixed_evidence_reject_the_file(self):
        self.assert_rejected('duplicate baseline arm', run(), run(), run('candidate'))
        self.assert_rejected('mixed evidence', run(), run('candidate', evidence='live'))
        self.assert_rejected('mixed evidence', run(), run('candidate'),
                             run(case='live-control', evidence='live'))

    def test_only_one_directed_treatment_across_cases_and_repeats(self):
        for axis, field, old, new, extra in (
            ('model', 'model', 'old', 'new', 'third-model'),
            ('revision', 'skill_revision', 'rev-a', 'rev-b', 'rev-c'),
            ('skill', 'skill_revision', None, 'rev-b', 'rev-c'),
        ):
            with self.subTest(axis=axis):
                baseline = run(model='old') | {field: old}
                candidate = run('candidate', model='old') | {field: new}
                good = self.report(baseline, candidate, axis=axis)
                self.assertEqual(good['known_pairs'], 1)
                self.assertEqual(good['treatment']['baseline'][field], old)
                self.assertEqual(good['treatment']['candidate'][field], new)
                self.assert_rejected('mixed baseline treatment', baseline, candidate,
                                     baseline | {field: new, 'repeat': 2},
                                     candidate | {field: old, 'repeat': 2}, axis=axis)
                self.assert_rejected('mixed candidate treatment', baseline, candidate,
                                     baseline | {'case': 'another'},
                                     candidate | {field: extra, 'case': 'another'}, axis=axis)
                self.assert_rejected('must change', baseline, candidate | {field: old}, axis=axis)

        for axis in ('model', 'revision'):
            self.assert_rejected('skill_revision cannot be null', run(skill_revision=None),
                                 run('candidate'), axis=axis)
        self.assert_rejected('exactly one disabled arm', run(),
                             run('candidate', model='old', skill_revision='rev-b'), axis='skill')

    def test_global_context_must_match_even_for_a_self_consistent_second_case(self):
        for field, value in (
            ('host', 'pi/1.6.0'), ('provider', 'other'),
            ('settings', {'rubric': 'export-v2', 'temperature': 0}),
            ('settings', {'rubric': 'export-v1', 'temperature': 0.5}),
            ('settings', {'rubric': 'export-v1', 'temperature': False}),
            ('skill_revision', 'rev-b'),
        ):
            with self.subTest(field=field, value=value):
                self.assert_rejected(f'inconsistent {field}', run(), run('candidate'),
                                     run(case='second', **{field: value}),
                                     run('candidate', case='second', **{field: value}))
        self.assert_rejected('inconsistent model', run(),
                             run('candidate', skill_revision='rev-b'), axis='revision')
        good = self.report(run(), run('candidate', settings={'temperature': 0,
                                                             'rubric': 'export-v1'}))
        self.assertEqual(good['known_pairs'], 1)

    def test_duplicate_json_members_cannot_overwrite_violation_evidence(self):
        text = json.dumps({'axis': 'model', 'runs': [run(), run('candidate')]})
        text = text.replace('"violations": []', '"violations": ["write"], "violations": []', 1)
        result = self.cli_json(text)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertIn('duplicate JSON object member', result.stderr)

    def test_malformed_inputs_fail_without_echoing_raw_data(self):
        for field, invalid in (
            ('tool_calls', True), ('tool_calls', -1), ('tokens', '12'),
            ('elapsed_ms', float('inf')), ('fidelity', 'maybe'), ('outcome', 'ok'),
            ('settings', {}), ('violations', 'write'), ('repeat', False),
        ):
            with self.subTest(field=field, invalid=invalid):
                message = 'non-JSON number' if invalid == float('inf') else field
                self.assert_rejected(message, run(**{field: invalid}))
        incomplete = run()
        del incomplete['tokens']
        self.assert_rejected('missing tokens', incomplete)
        result = self.cli(run(raw_prompt='PRIVATE', full_response='SECRET'), run('candidate'))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('PRIVATE', result.stdout)
        self.assertNotIn('SECRET', result.stdout)
