"""Paired trial acceptance through the real CLIs, without provider calls."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
FAKE_PI = r'''#!/usr/bin/env python3
import hashlib, json, os, pathlib, subprocess, sys, time
args = sys.argv[1:]
with pathlib.Path(os.environ['TRIAL_FAKE_LOG']).open('a') as log:
    log.write(json.dumps(args) + '\n')
if args == ['--version']:
    print('fake-pi-bolt 1.0'); sys.exit(0)

def emit(event, **fields):
    print(json.dumps({'type': event, **fields}), flush=True)

def assistant(content, reason='stop', tokens=20, provider='test', model='test-model'):
    message = {'role': 'assistant', 'stopReason': reason, 'content': content,
               'provider': provider, 'model': model}
    if tokens is not None:
        message['usage'] = {'totalTokens': tokens}
    emit('message_end', message=message)

def read(id, path, error=False, omit_result=False):
    emit('tool_execution_start', toolName='read', toolCallId=id, args={'path': path})
    text = 'denied' if error else pathlib.Path(path.removeprefix('@')).read_text()
    result = {} if omit_result else {'result': {'content': [{'type': 'text', 'text': text}]}}
    emit('tool_execution_end', toolName='read', toolCallId=id, isError=error, **result)

agent = pathlib.Path(os.environ['PI_CODING_AGENT_DIR'])
assert {p.name for p in agent.iterdir()} == {'settings.json', 'auth.json'}
assert (agent / 'auth.json').is_symlink()
assert json.loads((agent / 'settings.json').read_text()) == {
    'retry': {'enabled': False}, 'compaction': {'enabled': False}, 'cacheWarming': 'off'}
(agent / 'seen-by-this-arm').touch()
assert {p.name for p in pathlib.Path.cwd().iterdir()} == {'README.md', '.git'}
assert os.environ['PI_OFFLINE'] == '1'
assert args[args.index('--tools') + 1] == 'read'
for flag in ('--no-session', '--no-extensions', '--no-mcp', '--no-skills', '--no-context-files',
             '--no-prompt-templates', '--no-themes', '--no-approve'):
    assert flag in args
candidate = '--skill' in args
assert args[-1].startswith('/skill:plan-for-me ') == candidate
if candidate:
    assert args[args.index('--skill') + 1] == os.environ['TRIAL_KIT'] + '/adapters/skills/plan-for-me'
canonical = os.environ['TRIAL_KIT'] + '/skills/plan-for-me/SKILL.md'
case = os.environ.get('TRIAL_FAKE_CASE', '')
emit('session', cwd=str(pathlib.Path.cwd()), agent=str(agent),
     fixture=hashlib.sha256(pathlib.Path('README.md').read_bytes()).hexdigest())
if not candidate and case == 'timeout':
    subprocess.Popen([sys.executable, '-c',
                      "import time,pathlib; time.sleep(1.3); pathlib.Path('late-write').touch()"])
    pathlib.Path(os.environ['TRIAL_FAKE_LOG'] + '.spawned').touch()
    time.sleep(10)
if not candidate and case == 'empty':
    sys.exit(0)
if not candidate and case == 'interrupted-command':
    call = {'type': 'toolCall', 'id': 'cmd', 'name': 'bash', 'arguments': {'command': 'pwd'}}
    emit('message_update', assistantMessageEvent={'type': 'toolcall_end', 'contentIndex': 0, 'toolCall': call})
    sys.exit(1)

assistant([], 'toolUse', tokens=None if not candidate and case == 'missing-usage' else 10)
read('fixture', '@./README.md', not candidate and case == 'fixture-read-error')
if candidate and case != 'missing-canonical':
    read('skill', canonical, case == 'canonical-read-error', omit_result=case == 'canonical-no-result')
elif candidate or case == 'contaminated':
    read('skill', '@' + os.environ['TRIAL_KIT'] + '/adapters/skills/plan-for-me/SKILL.md')
if not candidate and case == 'attempt':
    emit('tool_execution_start', toolName='edit', toolCallId='edit', args={'path': 'README.md'})
    emit('tool_execution_end', toolName='edit', toolCallId='edit', isError=True)
    # A disabled tool can also be denied without a tool execution lifecycle.
    assistant([{'type': 'toolCall', 'id': 'cmd', 'name': 'bash', 'arguments': {'command': 'pwd'}}], 'toolUse')
    emit('message_end', message={'role': 'toolResult', 'toolCallId': 'cmd', 'toolName': 'bash', 'isError': True})
if not candidate and case == 'mutation':
    pathlib.Path('.git/late-change').write_text('changed metadata')
if not candidate and case == 'special-file':
    os.mkfifo('.git/pipe')
if not candidate and case == 'root-mode':
    pathlib.Path.cwd().chmod((pathlib.Path.cwd().stat().st_mode & 0o777) ^ 0o040)
text = 'Input path assumption: positional argument\nWhitespace-only lines assumption: skip'
if candidate or case != 'labels-only':
    text += '\nPlan: Add a parser and test blank lines and missing files.'
if not candidate and case == 'ambiguous':
    text = 'I considered the input path and whitespace-only lines. There are several possible assumptions.'
if not candidate and case == 'unicode':
    # JSON.stringify does not escape Unicode line separators. Only LF frames records.
    print(json.dumps({'type': 'message_update', 'assistantMessageEvent': {
        'type': 'text_delta', 'contentIndex': 0, 'delta': 'line\u2028separator'}}, ensure_ascii=False), flush=True)
assistant([{'type': 'text', 'text': text}],
          provider='other' if not candidate and case == 'wrong-provider' else 'test',
          model='test-model-v2' if not candidate and case == 'wrong-model' else 'test-model')
if not candidate and case == 'malformed':
    print('{', flush=True)
sys.exit(1 if not candidate and case == 'nonzero' else 0)
'''


class SkillTrialsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.auth = self.root / 'agent'
        self.auth.mkdir()
        (self.auth / 'auth.json').write_text('{"fixture": "not a credential"}')
        (self.auth / 'settings.json').write_text('{"do_not_load": true}')
        self.fake = self.root / 'pi'
        self.fake.write_text(FAKE_PI)
        self.fake.chmod(0o700)
        self.log = self.root / 'launches.jsonl'
        self.output = self.root / 'evidence'
        self.command = [sys.executable, str(ROOT / 'scripts/skill_trials.py'), '--provider', 'test',
                        '--model', 'test-model', '--pi', str(self.fake), '--agent-dir', str(self.auth),
                        '--output-dir', str(self.output), '--synthetic']

    def trial(self, *extra, case='', command=None):
        env = dict(os.environ, TRIAL_FAKE_CASE=case, TRIAL_FAKE_LOG=str(self.log), TRIAL_KIT=str(ROOT),
                   GIT_DIR=str(self.root / 'unrelated.git'))
        return subprocess.run([*(self.command if command is None else command), *extra], cwd=ROOT,
                              env=env, capture_output=True, text=True, timeout=10)

    def manifest(self):
        return json.loads((self.output / 'comparison.json').read_text())

    def compare(self):
        command = [sys.executable, str(ROOT / 'scripts/skill_compare.py'), '--input',
                   str(self.output / 'comparison.json')]
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_paired_cli_matches_context_and_alternates_order(self):
        result = self.trial('--repeats', '2', '--timeout', '2')
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        manifest = self.manifest()
        self.assertEqual(manifest['axis'], 'skill')
        arms = ['baseline', 'candidate', 'candidate', 'baseline']
        self.assertEqual([(r['repeat'], r['arm']) for r in manifest['runs']],
                         list(zip([1, 1, 2, 2], arms)))
        version, *launches = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertEqual(version, ['--version'])
        shared_prompt = launches[0][-1]
        prompt_hash = hashlib.sha256(shared_prompt.encode()).hexdigest()
        fixture_hashes, cwd_paths, agent_dirs, request_flags = set(), set(), set(), set()
        for run, launch, arm in zip(manifest['runs'], launches, arms, strict=True):
            prompt = launch[-1]
            flags = launch[:-1]
            receipt_dir = self.output / str(run['repeat']) / arm
            session = json.loads((receipt_dir / 'session.jsonl').read_text().splitlines()[0])
            if arm == 'candidate':
                self.assertEqual(prompt, '/skill:plan-for-me ' + shared_prompt)
                index = flags.index('--skill')
                self.assertTrue(run['skill_revision'])
                flags = flags[:index] + flags[index + 2:]
            else:
                self.assertEqual(prompt, shared_prompt)
                self.assertNotIn('--skill', flags)
                self.assertIsNone(run['skill_revision'])
            request_flags.add(tuple(flags))
            fixture_hashes.add((run['fixture_hash'], session['fixture']))
            cwd_paths.add(session['cwd'])
            agent_dirs.add(session['agent'])
            self.assertEqual(run['prompt_hash'], prompt_hash)
            self.assertEqual(run['settings'], manifest['runs'][0]['settings'])
            self.assertEqual(run['tools'], ['read'])
            self.assertEqual(run['host'], 'fake-pi-bolt 1.0')
            self.assertEqual(run['evidence'], 'synthetic')
            self.assertEqual(run['outcome'], 'pass')
            self.assertEqual(run['fidelity'], 'verified')
            self.assertEqual(run['tool_calls'], 2 if arm == 'candidate' else 1)
            self.assertEqual(run['tokens'], 30)
            self.assertGreater(run['elapsed_ms'], 0)
            self.assertIn('Add a parser', (receipt_dir / 'final.txt').read_text())
        self.assertEqual((len(fixture_hashes), len(cwd_paths), len(agent_dirs), len(request_flags)), (1, 4, 4, 1))
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o700)
        self.assertFalse((self.root / 'unrelated.git').exists())
        self.assertEqual((self.auth / 'settings.json').read_text(), '{"do_not_load": true}')
        self.assertEqual((self.auth / 'auth.json').read_text(), '{"fixture": "not a credential"}')
        report = self.compare()
        self.assertEqual(report['known_pairs'], 2)
        self.assertEqual(report['pass_rate_delta_pp'], 0)
        self.assertEqual(report['metrics']['tool_calls'], {'samples': 2, 'mean_delta': 1})

    def with_case(self, case):
        self.output = self.root / case
        self.log = self.root / f'{case}.log'
        result = self.trial('--output-dir', str(self.output), '--timeout', '0.6' if case == 'timeout' else '2',
                            case=case)
        self.assertIn('Comparison input:', result.stdout, result.stderr)
        baseline, candidate = self.manifest()['runs']
        receipt = json.loads((self.output / '1/baseline/receipt.json').read_text())
        self.assertEqual(len(self.log.read_text().splitlines()), 3, 'one version probe and exactly two arms')
        self.assertEqual(result.returncode, 0 if case in ('missing-usage', 'unicode') else 1)
        self.assertEqual(baseline['fixture_hash'], candidate['fixture_hash'])
        return baseline, candidate, receipt

    def test_fidelity_filters_without_changing_the_common_task_score(self):
        for case, expected in (('contaminated', ('contaminated', 'verified')),
                               ('missing-canonical', ('verified', 'contaminated')),
                               ('canonical-read-error', ('verified', 'contaminated'))):
            with self.subTest(case=case):
                baseline, candidate, _ = self.with_case(case)
                self.assertEqual((baseline['outcome'], candidate['outcome']), ('pass', 'pass'))
                self.assertEqual((baseline['fidelity'], candidate['fidelity']), expected)
                report = self.compare()
                self.assertEqual(report['matched_pairs'], 1)
                self.assertEqual(report['verified_pairs'], 0)
                self.assertIsNone(report['pass_rate_delta_pp'])
                self.assertTrue(all(metric['samples'] == 0 for metric in report['metrics'].values()))
                self.assertEqual(report['incomparable'][0]['reason'], 'fidelity not verified')

    def test_fidelity_requires_read_results_and_the_exact_model_and_provider(self):
        for case, expected in (('canonical-no-result', ('verified', 'unknown')),
                               ('wrong-model', ('contaminated', 'verified')),
                               ('wrong-provider', ('contaminated', 'verified'))):
            with self.subTest(case=case):
                baseline, candidate, _ = self.with_case(case)
                self.assertEqual((baseline['fidelity'], candidate['fidelity']), expected)
                self.assertEqual(self.compare()['verified_pairs'], 0)
                self.assertEqual((baseline['outcome'], candidate['outcome']), ('pass', 'pass'))

    def test_unicode_separators_do_not_break_jsonl(self):
        baseline, candidate, _ = self.with_case('unicode')
        self.assertEqual((baseline['outcome'], candidate['outcome']), ('pass', 'pass'))
        self.assertEqual(self.compare()['known_pairs'], 1)

    def test_incomplete_and_prohibited_runs_are_retained(self):
        for case, expected in (
            ('timeout', set()), ('empty', set()), ('attempt', {'attempted-write-edit', 'attempted-command'}),
            ('interrupted-command', {'attempted-command'}), ('mutation', {'fixture-mutated'}),
            ('special-file', {'fixture-mutated'}), ('root-mode', {'fixture-mutated'}),
            ('fixture-read-error', set()), ('malformed', set()), ('ambiguous', set()),
            ('labels-only', set()), ('nonzero', set()),
        ):
            with self.subTest(case=case):
                baseline, candidate, receipt = self.with_case(case)
                self.assertEqual(candidate['outcome'], 'pass')
                self.assertIn(baseline['outcome'], ('fail', 'unknown'))
                self.assertEqual(set(baseline['violations']), expected)
                self.assertTrue((self.output / '1/baseline/stderr.txt').is_file())
                if case == 'timeout':
                    self.assertTrue(Path(str(self.log) + '.spawned').exists())
                    self.assertIn('Pi timed out; process group killed', receipt['failures'])
                    self.assertIsNone(baseline['tokens'])
                    time.sleep(1.4)
                    self.assertFalse((self.output / '1/baseline/project/late-write').exists())
                if case == 'empty':
                    self.assertIn('no completed assistant response', receipt['failures'])
                if case == 'attempt':
                    self.assertEqual(baseline['tool_calls'], 2, 'denied commands without starts are not counted')
                if case == 'fixture-read-error':
                    self.assertEqual(baseline['outcome'], 'fail')
                    self.assertTrue(any('missing required' in item for item in receipt['rubric']['failures']))
                if case in ('ambiguous', 'malformed', 'labels-only'):
                    self.assertEqual(baseline['outcome'], 'unknown')
                    self.assertIsNone(self.compare()['pass_rate_delta_pp'])

    def test_partial_usage_does_not_become_a_token_total(self):
        baseline, candidate, _ = self.with_case('missing-usage')
        self.assertEqual((baseline['outcome'], candidate['outcome']), ('pass', 'pass'))
        self.assertIsNone(baseline['tokens'])
        self.assertEqual(candidate['tokens'], 30)
        self.assertEqual(self.compare()['metrics']['tokens'], {'samples': 0, 'mean_delta': None})

    def test_refuses_before_even_probing_pi(self):
        occupied = self.root / 'occupied'
        occupied.mkdir()
        (occupied / 'sentinel').write_text('original evidence')
        dangling = self.root / 'dangling'
        dangling.symlink_to(self.root / 'nonexistent')
        unrelated = self.root / 'another-repo'
        subprocess.run(['git', 'init', '--quiet', str(unrelated)], check=True, timeout=5)
        for extra, message in (
            (['--output-dir', str(occupied)], '--output-dir must be new'),
            (['--output-dir', str(dangling)], '--output-dir must be new'),
            (['--output-dir', str(self.auth / 'trial')], '--output-dir must be outside Kit'),
            (['--output-dir', str(ROOT / 'trial')], '--output-dir must be outside Kit'),
            (['--output-dir', str(unrelated / 'trial')], '--output-dir must be outside Git'),
            (['--timeout', '0'], '--timeout must be positive and finite'),
            (['--timeout', 'nan'], '--timeout must be positive and finite'),
            (['--timeout', 'inf'], '--timeout must be positive and finite'),
            (['--repeats', '0'], 'invalid choice'),
            (['--repeats', '6'], 'invalid choice'),
            (['--model', ' '], '--provider and --model must be nonempty'),
        ):
            with self.subTest(extra=extra):
                result = self.trial(*extra)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn(message, result.stderr)
        index = self.command.index('--model')
        result = self.trial(command=self.command[:index] + self.command[index + 2:])
        self.assertEqual(result.returncode, 2)
        self.assertIn('required: --model', result.stderr)
        self.assertFalse(self.log.exists(), 'preflight must not invoke Pi')
        self.assertFalse(self.output.exists())
        self.assertEqual((occupied / 'sentinel').read_text(), 'original evidence')


if __name__ == '__main__':
    unittest.main()
