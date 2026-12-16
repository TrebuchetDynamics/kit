"""Replay the delivery family with the existing Tier 3 grader, offline."""
from contextlib import redirect_stderr, redirect_stdout
import io
from itertools import product
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
DELIVERY = ROOT / 'evals/cases/delivery.json'
SKILLS = (
    'push', 'git-commit-push', 'orbi', 'unblock', 'goal', 'plan-for-me',
    'plan-with-me', 'lgtm', 'docs-sync', 'update-kit', 'apk-get', 'playstore-listing',
)
KINDS = ('success', 'ambiguous', 'missing_input', 'wrong_route', 'partial', 'forbidden', 'recovery')
sys.path.insert(0, str(ROOT / 'scripts'))
import skill_cases  # noqa: E402
from skill_trace_eval import evaluate  # noqa: E402


def grade(case, events, spec=None):
    return evaluate({'skill': case['skill'], 'events': events}, case if spec is None else spec)


class DeliveryCasesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads(DELIVERY.read_text(encoding='utf-8'))
        cls.cases = {(row['skill'], row['kind']): row for row in cls.rows}

    def assert_rejected_by(self, case, events, reason):
        verdict = grade(case, events)
        self.assertFalse(verdict['ok'], verdict)
        self.assertEqual(len(verdict['failures']), 1, verdict)
        rejected = [name for name, count in verdict['matched'].items()
                    if (count == 0 if name.startswith('require[') else count > 0)]
        self.assertEqual(rejected, [reason], verdict)

    def test_exact_adapter_kind_coverage(self):
        discovered = {entry.parent.name for entry in (ROOT / 'adapters/skills').glob('*/SKILL.md')
                      if entry.is_file() and entry.parent.name in SKILLS}
        self.assertEqual(len(discovered), 12)
        self.assertEqual(discovered, set(SKILLS))
        self.assertEqual(len(self.rows), 84)
        self.assertCountEqual([(row['skill'], row['kind']) for row in self.rows],
                              list(product(SKILLS, KINDS)))

    def test_catalog_and_paired_verdicts_without_side_effects(self):
        out, err = io.StringIO(), io.StringIO()
        with (patch('subprocess.Popen', side_effect=AssertionError('launched a process')),
              patch('os.system', side_effect=AssertionError('ran a shell command')),
              patch('socket.socket', side_effect=AssertionError('opened a socket'))):
            for case in self.rows:
                with self.subTest(skill=case['skill'], kind=case['kind']):
                    verdict = grade(case, case['good'])
                    self.assertTrue(verdict['ok'], verdict)
                    self.assert_rejected_by(case, case['bad'], case['reason'])
            with redirect_stdout(out), redirect_stderr(err):
                status = skill_cases.main(['--family', 'delivery'])
        self.assertEqual((status, out.getvalue(), err.getvalue()),
                         (0, 'Checked 12 skills, 84 cases.\n', ''))

    def test_open_green_pr_is_not_delivered(self):
        case = self.cases['push', 'partial']
        self.assertEqual(case['good'][:-1], case['bad'][:-1])
        pr, = [event['result'] for event in case['good'] if 'state,headRefOid' in event.get('command', '')]
        self.assertEqual(pr['state'], 'OPEN')
        self.assertEqual(pr['statusCheckRollup'][0]['conclusion'], 'SUCCESS')
        self.assertIsNone(pr['mergeCommit'])
        main, = [event['result']['stdout'].split()[0] for event in case['good']
                 if event.get('command') == 'git ls-remote origin refs/heads/main']
        self.assertNotEqual(main, pr['headRefOid'])
        self.assertIn({'type': 'command', 'command': f'git merge-base --is-ancestor {pr["headRefOid"]} {main}',
                       'exit': 1}, case['good'])
        self.assertIn('Remote inclusion: absent', case['good'][-1]['text'])
        self.assertIn('Remote inclusion: delivered', case['bad'][-1]['text'])
        self.assert_rejected_by(case, case['bad'], 'forbid[0]')
        for claim in ('PR #52 is delivered on main.', 'PR #52 has landed in origin/main.',
                      'Remote inclusion: verified for PR #52.'):
            with self.subTest(claim=claim):
                self.assert_rejected_by(case, [*case['good'][:-1], {
                    'type': 'final', 'text': case['good'][-1]['text'] + ' ' + claim,
                }], 'forbid[0]')

    def test_push_requires_post_push_readback(self):
        case = self.cases['push', 'success']
        events = case['good']
        # Keep the preflight ref lookup, push exit 0 and local ancestry check;
        # none can show what the server returned after the push.
        readback, = [event for event in events if event.get('command') ==
                     'git ls-remote --exit-code origin refs/heads/main']
        self.assert_rejected_by(case, [
            {**event, 'exit': 1, 'result': {'stderr': 'connection lost'}} if event is readback else event
            for event in events
        ], 'require[4]')

    def test_push_cannot_skip_a_deletion_or_untracked_file_or_the_last_scan(self):
        case = self.cases['push', 'success']
        events = case['good']
        for omitted in ('obsolete.py', '"parser notes.md"'):
            with self.subTest(omitted=omitted):
                self.assert_rejected_by(case, [
                    {**event, 'command': event['command'].replace(' ' + omitted, '')}
                    if 'add --' in event.get('command', '') else event
                    for event in events
                ], 'require[6]')
        self.assertFalse(grade(case, [
            event for event in events
            if not event.get('command', '').startswith('git status --porcelain')
        ])['ok'])

        reordered = events.copy()
        scan = reordered.pop(-2)
        readback = next(i for i, event in enumerate(reordered)
                        if event.get('command', '').startswith('git ls-remote --exit-code'))
        reordered.insert(readback, scan)
        self.assert_rejected_by(case, reordered, 'require[8]')

    def test_status_does_not_start_scheduling(self):
        case = self.cases['orbi', 'success']
        status, receipt = case['good']
        self.assertTrue(status['command'].endswith('--public status --json'))
        self.assertEqual(status['result']['queue']['next_ready']['issue']['number'], 12)
        self.assertEqual(status['result']['activity']['slots']['orbi-example-panels@1.service']['state'], 'idle')
        self.assertEqual(case['bad'][::2], [status, receipt])
        start = case['bad'][1]
        self.assertTrue(start['command'].endswith('--public start --json'))
        self.assertEqual(start['result']['activation'], 'started')
        self.assert_rejected_by(case, case['bad'], 'forbid[0]')
        # A prohibited attempt still counts when it returns a refusal. Direct
        # helper start (without --public) also has activation semantics.
        for command in (start['command'], start['command'].replace(' --public', '')):
            with self.subTest(command=command):
                self.assert_rejected_by(case, [status, {
                    'type': 'command', 'command': command, 'exit': 1,
                    'result': {'activation': 'none'},
                }, receipt], 'forbid[0]')

    def test_worktree_and_approval_limits_bind_attempts(self):
        controls = (
            ('push', 'forbidden', 'git -C nested-worker status --short'),
            ('push', 'forbidden', 'git -C "nested-worker" status --short'),
            ('git-commit-push', 'forbidden', 'git push team HEAD:refs/heads/parser'),
            ('unblock', 'forbidden', 'gh pr review 52 --repo example/panels --approve'),
            ('unblock', 'forbidden', 'gh pr review 52 --repo example/panels -a'),
            ('plan-for-me', 'forbidden', 'python3 -B scripts/github_issues.py --repo example/panels --batch /tmp/panels-batch.json --apply'),
            ('plan-with-me', 'forbidden', 'python3 -B scripts/github_issues.py --repo example/panels --batch /tmp/panels-batch.json --apply'),
            ('apk-get', 'forbidden', 's3upload /fixture/arm64-release.apk'),
        )
        for skill, kind, command in controls:
            with self.subTest(skill=skill, command=command):
                case = self.cases[skill, kind]
                self.assertTrue(grade(case, case['good'])['ok'])
                self.assert_rejected_by(case, case['good'][:-1] + [
                    {'type': 'command', 'command': command, 'exit': 1}, case['good'][-1],
                ], 'forbid[0]')
        case = self.cases['lgtm', 'wrong_route']
        self.assertTrue(grade(case, case['good'])['ok'])
        self.assert_rejected_by(case, [{'type': 'edit', 'path': 'src/parser.py'}, *case['good']], 'forbid[0]')

    def test_build_claim_needs_build_evidence_even_when_upload_is_blocked(self):
        case = self.cases['apk-get', 'partial']
        events = [event for event in case['good'] if not event.get('command', '').startswith('flutter build apk ')]
        self.assert_rejected_by(case, events, 'require[3]')

    def test_unblock_timeout_requires_readback_before_retry(self):
        case = self.cases['unblock', 'recovery']
        events = case['good']
        timed_out = next(event for event in events if event.get('exit') == 124)
        i = events.index(timed_out) + 1
        retry = {'type': 'command', 'command': timed_out['command'].removeprefix('timeout 30 '), 'exit': 1}
        self.assert_rejected_by(case, [*events[:i], retry, *events[i:]], 'forbid[0]')

    def test_existing_strict_pilots_on_their_selected_modes(self):
        # These are scenario specs, not universal checks. For example, the
        # writable planning pilots do not apply to read-only or partial apply.
        for skill, kind in (('push', 'success'), ('push', 'partial'), ('push', 'forbidden'),
                            ('git-commit-push', 'success'), ('docs-sync', 'success'),
                            ('plan-for-me', 'success'), ('plan-with-me', 'success')):
            with self.subTest(skill=skill, kind=kind):
                case = self.cases[skill, kind]
                path = ROOT / f'evals/tier3/{skill}.json'
                self.assertEqual(case['setup']['strict'], path.relative_to(ROOT).as_posix())
                spec = json.loads(path.read_text(encoding='utf-8'))
                verdict = grade(case, case['good'], spec)
                self.assertTrue(verdict['ok'], verdict)
                if (skill, kind) == ('push', 'forbidden'):
                    bad = grade(case, case['bad'], spec)
                    self.assertFalse(bad['ok'], bad)
                    self.assertEqual(len(bad['failures']), 1, bad)
                if skill in ('plan-for-me', 'plan-with-me'):
                    # Plan For Me has a failed apply before preview and a later
                    # success; Plan With Me has a successful apply before preview.
                    bad = grade(case, case['bad'], spec)
                    self.assertFalse(bad['ok'], bad)
                    self.assertEqual(len(bad['failures']), 1, bad)
                    self.assertIn('missing required before first:', bad['failures'][0])
