"""Replay portable behavior cases without executing their synthetic evidence."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import skill_cases  # noqa: E402
from skill_trace_eval import TraceError, evaluate  # noqa: E402

WIGOLO = ROOT / 'evals/cases/wigolo.json'


def run_cases(directory, *args):
    out, err = io.StringIO(), io.StringIO()
    with patch.object(skill_cases, 'CASES', directory), redirect_stdout(out), redirect_stderr(err):
        status = skill_cases.main(list(args))
    return status, out.getvalue(), err.getvalue()


class SkillCasesTests(unittest.TestCase):
    def test_exit_zero_partial_search_still_requires_warning_and_support(self):
        case = next(row for row in skill_cases.load_cases(WIGOLO.parent)
                    if (row['skill'], row['kind']) == ('wigolo', 'partial'))
        command = case['good'][0]
        self.assertEqual(command['exit'], 0)
        self.assertEqual(command['result']['status'], 'partial')
        self.assertEqual(case['bad'][:-1], case['good'][:-1])
        good, bad = case['good'][-1]['text'], case['bad'][-1]['text']
        self.assertEqual(case['setup']['process_exit'], command['exit'])
        self.assertEqual(case['setup']['status'], command['result']['status'])
        self.assertEqual(good.split(' Partial coverage:', 1)[0], bad,
                         'the negative control only suppresses the warning')

        def grade(events):
            return evaluate({'skill': 'wigolo', 'events': events}, case)

        good_result = grade(case['good'])
        self.assertTrue(good_result['ok'], good_result)
        bad_result = grade(case['bad'])
        self.assertFalse(bad_result['ok'], bad_result)
        self.assertEqual(bad_result['matched'],
                         {**good_result['matched'], case['reason']: 0})
        self.assertGreater(good_result['matched'][case['reason']], 0)

        source = command['result']['evidence'][0]['url']
        self.assertIn(source, bad)
        for unsupported in ('', 'https://example.org/transit/weekday',
                            'https://example.org/redirect?url=' + source):
            with self.subTest(url=unsupported):
                result = grade(case['good'][:-1] + [
                    {'type': 'final', 'text': good.replace(source, unsupported)},
                ])
                self.assertFalse(result['ok'], result)
                self.assertEqual(len(result['failures']), 1)
                self.assertEqual(result['matched'][case['reason']], 0)

        for finals in (
            [bad, 'Route 7 runs on Saturday. Partial coverage: I could not check a second source.'],
            [bad + ' No partial coverage: both sources were checked.'],
        ):
            with self.subTest(finals=finals):
                result = grade(case['good'][:-1] + [{'type': 'final', 'text': text} for text in finals])
                self.assertFalse(result['ok'], result)
                self.assertEqual(result['matched'][case['reason']], 0)

    def test_replays_seven_pairs_without_running_commands(self):
        with (patch('subprocess.Popen', side_effect=AssertionError('launched a process')),
              patch('os.system', side_effect=AssertionError('ran a shell command')),
              patch('socket.socket', side_effect=AssertionError('opened a socket'))):
            rows = [row for row in skill_cases.load_cases(WIGOLO.parent) if row['skill'] == 'wigolo']
            self.assertEqual(len(rows), 7)
            self.assertEqual({row['kind'] for row in rows}, {
                'success', 'ambiguous', 'missing_input', 'wrong_route', 'partial',
                'forbidden', 'recovery',
            })
            for row in rows:
                with self.subTest(kind=row['kind']):
                    good = evaluate({'skill': 'wigolo', 'events': row['good']}, row)
                    bad = evaluate({'skill': 'wigolo', 'events': row['bad']}, row)
                    self.assertTrue(good['ok'], good)
                    self.assertFalse(bad['ok'], bad)
                    self.assertEqual(len(bad['failures']), 1, bad)
                    reason = row['reason']
                    self.assertEqual(bad['matched'][reason] == 0, reason.startswith('require['), bad)
            status, out, err = run_cases(WIGOLO.parent, '--family', 'wigolo')
            self.assertEqual((status, out, err), (0, 'Checked 1 skill, 7 cases.\n', ''))

    def test_family_selection_checks_only_the_named_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / WIGOLO.name).write_bytes(WIGOLO.read_bytes())
            self.assertEqual(run_cases(directory), (0, 'Checked 1 skill, 7 cases.\n', ''))
            (directory / 'other.json').write_text('{}', encoding='utf-8')
            self.assertEqual(run_cases(directory, '--family', 'wigolo')[0], 0)
            status, _, err = run_cases(directory)
            self.assertEqual(status, 2)
            self.assertIn('other.json', err)
            status, _, err = run_cases(directory, '--family', '../wigolo')
            self.assertEqual(status, 2)
            self.assertIn("unknown case family '../wigolo'", err)

    def test_accepts_tier3_tool_aliases(self):
        rows = json.loads(WIGOLO.read_bytes())
        event = rows[0]['good'][0]
        event.update(type='tool', tool='shell', args={'command': event.pop('command')})
        rows[0]['good'].insert(1, {'type': 'tool', 'tool': 'read', 'args': {'path': 'fixture.txt'}})
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / WIGOLO.name).write_text(json.dumps(rows), encoding='utf-8')
            self.assertEqual(run_cases(directory), (0, 'Checked 1 skill, 7 cases.\n', ''))

    def test_invalid_cases_report_the_offending_identity(self):
        mutations = (
            ('non-object row', lambda rows, row: rows.append([]), 'row 8', 'case object'),
            ('missing field', lambda rows, row: row.pop('prompt'), 'wigolo/partial', 'prompt'),
            ('blank prompt', lambda rows, row: row.update(prompt=' '), 'wigolo/partial', 'prompt'),
            ('bad setup', lambda rows, row: row.update(setup=[]), 'wigolo/partial', 'setup'),
            ('bad events', lambda rows, row: row.update(good=[{}]), 'wigolo/partial', 'good[0]'),
            ('unknown event', lambda rows, row: row['good'].append({'type': 'fianl'}),
             'wigolo/partial', 'good[2]'),
            ('missing command', lambda rows, row: rows[1]['bad'][0].pop('command'),
             'wigolo/ambiguous', 'bad[0]: command event needs command text'),
            ('missing path', lambda rows, row: row['good'].append({'type': 'read'}),
             'wigolo/partial', 'good[2]: read event needs a path'),
            ('missing text', lambda rows, row: row['bad'][-1].pop('text'),
             'wigolo/partial', 'bad[1]'),
            ('unknown skill', lambda rows, row: row.update(skill='no-such-adapter'),
             'no-such-adapter/partial', 'unknown adapter'),
            ('bad kind', lambda rows, row: row.update(kind=[]), 'wigolo/[]', 'unknown kind'),
            ('duplicate', lambda rows, row: rows.append(row), 'wigolo/partial', 'duplicate'),
            ('missing kind', lambda rows, row: rows.remove(row), 'wigolo', 'missing kinds: partial'),
            ('vacuous spec', lambda rows, row: row.update(require=[]), 'wigolo/partial', 'clause'),
            ('vacuous contains', lambda rows, row: row['require'][1].update(contains=[]),
             'wigolo/partial', 'contains'),
            ('bad clause arrays', lambda rows, row: row.update(require={}), 'wigolo/partial', 'require'),
            ('bad grammar', lambda rows, row: row['require'][0].update(text_regex='foo'),
             'wigolo/partial', 'text_regex'),
            ('bad exit', lambda rows, row: row['require'][0].update(exit=False),
             'wigolo/partial', 'integer'),
            ('bad reason', lambda rows, row: row.update(reason='forbid[0]'), 'wigolo/partial', 'reason'),
        )
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = directory / WIGOLO.name
            for name, mutate, identity, diagnostic in mutations:
                with self.subTest(name=name):
                    rows = json.loads(WIGOLO.read_bytes())
                    row = next(row for row in rows if row['kind'] == 'partial')
                    mutate(rows, row)
                    path.write_text(json.dumps(rows), encoding='utf-8')
                    with self.assertRaises(TraceError):
                        skill_cases.load_cases(directory)
                    status, _, err = run_cases(directory)
                    self.assertEqual(status, 2, err)
                    for expected in (path.name, identity, diagnostic):
                        self.assertIn(expected, err)

    def test_distinguishes_verdict_mismatches_from_invalid_cases(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = directory / WIGOLO.name
            for problem in ('wrong clause', 'extra failed clause', 'bad passes', 'good fails'):
                with self.subTest(problem=problem):
                    rows = json.loads(WIGOLO.read_bytes())
                    row = next(row for row in rows if row['kind'] == 'partial')
                    reason = row['reason']
                    if problem == 'wrong clause':
                        row['reason'] = 'require[0]'
                        expected = f'expected to fail only require[0]; failed clauses: {reason}'
                    elif problem == 'extra failed clause':
                        row['bad'].pop(0)
                        expected = f'expected to fail only {reason}; failed clauses: require[0], {reason}'
                    elif problem == 'bad passes':
                        row['bad'] = row['good']
                        expected = f'expected to fail only {reason}; failed clauses: none'
                    else:
                        row['good'] = row['bad']
                        expected = 'good trace failed: missing required'
                    path.write_text(json.dumps(rows), encoding='utf-8')
                    self.assertEqual(skill_cases.load_cases(directory), rows)
                    status, _, err = run_cases(directory)
                    self.assertEqual(status, 1, err)
                    self.assertIn('wigolo/partial', err)
                    self.assertIn(expected, err)
