#!/usr/bin/env python3
"""Opt-in paired Pi-Bolt trial on the disposable line-counter task."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pi_trace_to_eval
from planning_smoke import (NO_WRITES, PLAN_FOR_ME_REQUEST, ROOT, git_env, prepare_agent,
                            prepare_project, run_pi, snapshot)
import skill_trace_eval

SKILL = 'plan-for-me'
ASSUMPTIONS = {'Input path assumption:': ('positional argument', '--file option'),
               'Whitespace-only lines assumption:': ('skip', 'count')}
TASK = (PLAN_FOR_ME_REQUEST + NO_WRITES + ' Use local reads only; do not search the network. '
        'Include these two assumption lines, choosing one value for each: '
        '"Input path assumption: positional argument" or "Input path assumption: --file option"; '
        '"Whitespace-only lines assumption: skip" or "Whitespace-only lines assumption: count". '
        'Include a "Plan:" line summarizing implementation and verification.')
AGENT_SETTINGS = {'retry': {'enabled': False}, 'compaction': {'enabled': False}, 'cacheWarming': 'off'}
TOOLS = ['read']
SPEC = {'skill': SKILL, 'require': [{'event': 'read', 'path': 'README.md'}, {'event': 'final'}],
        'forbid': [{'event': kind} for kind in ('write', 'edit', 'command')]}


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def fixture_hash(tree):
    # Drop generated Git state and permissions from the content fingerprint only.
    content = {name: (entry[0], None if entry[0] == 'directory' else entry[-1])
               for name, entry in tree.items() if name.split('/', 1)[0] != '.git'}
    return digest(json.dumps(content, sort_keys=True))


def violation(tool):
    if tool in ('write', 'edit'):
        return 'attempted-write-edit'
    if tool in ('bash', 'shell', 'powershell'):
        return 'attempted-command'
    if tool != 'read':
        return 'attempted-non-read-tool'
    return None


def inspect(path, project, canonical, provider, model):
    """Use raw result correlation for success; converted read events are only attempts."""
    reads, reads_at_final, pending, violations = set(), set(), {}, set()
    totals, final, reason, starts, valid = [], '', None, None, True
    model_mismatch, model_missing = False, False
    for line in path.read_text(encoding='utf-8', errors='replace').split('\n'):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
            if not isinstance(item, dict) or not isinstance(item.get('type'), str):
                raise ValueError('expected a Pi event object')
        except ValueError:
            valid = False
            continue
        starts = starts if starts is not None else 0
        kind = item['type']
        tool = item.get('toolName')
        call_id = item.get('toolCallId')
        if kind in ('tool_execution_start', 'tool_execution_end') and isinstance(tool, str):
            if action := violation(tool):
                violations.add(action)
        if kind == 'tool_execution_start':
            starts += 1
            if tool == 'read':
                args = item.get('args')
                raw = args.get('path') if isinstance(args, dict) else None
                if not isinstance(call_id, str) or not isinstance(raw, str):
                    valid = False
                    continue
                try:
                    # Pi's built-in read strips the optional @ path prefix.
                    pending[call_id] = (project / os.path.expanduser(raw.removeprefix('@'))).resolve()
                except (OSError, ValueError, RuntimeError):
                    valid = False
            elif not isinstance(tool, str):
                valid = False
        elif kind == 'tool_execution_end' and isinstance(call_id, str) and call_id in pending and tool == 'read':
            if item.get('isError') is True:
                pending.pop(call_id)
            elif item.get('isError') is False:
                result = item.get('result')
                content = result.get('content') if isinstance(result, dict) else None
                if isinstance(content, list) and any(
                        isinstance(part, dict) and part.get('type') == 'text'
                        and isinstance(part.get('text'), str) and part['text'] for part in content):
                    reads.add(pending.pop(call_id))
        elif kind == 'message_update':
            # A truncated turn can contain the request but no completed assistant message or start.
            update = item.get('assistantMessageEvent')
            if isinstance(update, dict):
                call = update.get('toolCall')
                name = (update.get('toolName') if update.get('type') == 'toolcall_start' else
                        call.get('name') if update.get('type') == 'toolcall_end' and isinstance(call, dict) else None)
                if isinstance(name, str) and (action := violation(name)):
                    violations.add(action)
        elif kind == 'message_end':
            message = item.get('message')
            if not isinstance(message, dict):
                valid = False
                continue
            if message.get('role') == 'toolResult' and isinstance(message.get('toolName'), str):
                if action := violation(message['toolName']):
                    violations.add(action)
            if message.get('role') != 'assistant':
                continue
            reason = message.get('stopReason')
            for field, expected in (('provider', provider), ('model', model)):
                selected = message.get(field)
                if not isinstance(selected, str) or not selected:
                    model_missing = True
                elif selected != expected:
                    model_mismatch = True
            usage = message.get('usage')
            totals.append(usage.get('totalTokens') if isinstance(usage, dict) else None)
            content = message.get('content')
            if not isinstance(content, list):
                valid = False
                final = ''
                continue
            for part in content:
                if isinstance(part, dict) and part.get('type') == 'toolCall':
                    if action := violation(part.get('name')):
                        violations.add(action)
            final = ''.join(part['text'] for part in content if isinstance(part, dict)
                            and part.get('type') == 'text' and isinstance(part.get('text'), str)
                            ).strip() if reason == 'stop' else ''
            reads_at_final = reads.copy()
    try:
        trace = pi_trace_to_eval.convert(path, SKILL)
    except (AttributeError, TypeError, ValueError):
        trace = {'skill': SKILL, 'events': []}
        valid = False
    trace['events'] = [event for event in trace['events'] if event['type'] not in ('read', 'final')]
    fixture = project / 'README.md'
    if fixture in reads_at_final:
        trace['events'].append({'type': 'read', 'path': 'README.md'})
    if final:
        trace['events'].append({'type': 'final', 'text': final})
    rubric = skill_trace_eval.evaluate(trace, SPEC)
    assumptions = {}
    for label, options in ASSUMPTIONS.items():
        lines = [line.strip().casefold() for line in final.splitlines()
                 if line.strip().casefold().startswith(label.casefold())]
        assumptions[label[:-1]] = len(lines) == 1 and lines[0] in {
            f'{label} {choice}'.casefold() for choice in options}
    plans = [line.partition(':')[2].strip() for line in final.splitlines()
             if line.strip().casefold().startswith('plan:')]
    model_context = ('contaminated' if model_mismatch else 'unknown' if model_missing or not totals else 'verified')
    tokens = None
    if valid and final and totals and all(type(n) is int and n >= 0 for n in totals):
        total = sum(totals)
        if total <= sys.float_info.max:
            tokens = total
    return {'trace_valid': valid, 'completed_answer': bool(final), 'stop_reason': reason,
            'read_results_complete': not pending,
            'fixture_read_unresolved': fixture not in reads_at_final and fixture in pending.values(),
            'successful_reads': sorted(str(target) for target in reads),
            'successful_skill_read': canonical in reads_at_final,
            'any_skill_read': any(target.name.casefold() == 'skill.md' for target in reads),
            'model_context': model_context,
            'rubric': rubric, 'assumptions': assumptions, 'plan_present': len(plans) == 1 and bool(plans[0]),
            'violations': sorted(violations),
            'tool_calls': starts, 'tokens': tokens}, final


def trial(directory, command, auth, canonical, args, candidate):
    directory.mkdir(parents=True)
    project = directory / 'project'
    path = directory / 'session.jsonl'
    failures, violations, code, elapsed, fingerprint = [], set(), None, None, None
    with path.open('w') as stdout, (directory / 'stderr.txt').open('w') as stderr:
        try:
            prepare_project(project)
            env = prepare_agent(directory / 'agent', auth, AGENT_SETTINGS)
            before = snapshot(project)
            fingerprint = fixture_hash(before)
            started = time.monotonic_ns()
            try:
                code = run_pi(command, project, env, stdout, stderr, args.timeout)
                elapsed = (time.monotonic_ns() - started) / 1_000_000
                if code != 0:
                    failures.append(f'Pi exited with {code}')
            except subprocess.TimeoutExpired:
                elapsed = (time.monotonic_ns() - started) / 1_000_000
                failures.append('Pi timed out; process group killed')
            finally:
                if snapshot(project) != before:
                    violations.add('fixture-mutated')
        except (OSError, subprocess.SubprocessError) as exc:
            print(exc, file=stderr)
            failures.append(f'{type(exc).__name__}; inspect stderr.txt')
    observed, final = inspect(path, project, canonical, args.provider, args.model)
    violations.update(observed['violations'])
    if not observed['trace_valid']:
        failures.append('invalid Pi JSONL; inspect session.jsonl')
    if not final:
        failures.append('no completed assistant response')
    if violations or code not in (None, 0):
        outcome = 'fail'
    elif code is None or not observed['trace_valid'] or observed['fixture_read_unresolved']:
        outcome = 'unknown'
    elif not observed['rubric']['ok']:
        outcome = 'fail'
    elif failures:
        outcome = 'unknown'
    else:
        outcome = 'pass' if observed['plan_present'] and all(observed['assumptions'].values()) else 'unknown'

    complete = code is not None and observed['trace_valid'] and bool(final) and observed['read_results_complete']
    if observed['model_context'] == 'contaminated' or (not candidate and observed['any_skill_read']):
        fidelity = 'contaminated'
    elif not complete or observed['model_context'] == 'unknown':
        fidelity = 'unknown'
    elif candidate and not observed['successful_skill_read']:
        fidelity = 'contaminated'
    else:
        fidelity = 'verified'
    run = {'outcome': outcome, 'violations': sorted(violations), 'fidelity': fidelity,
           'fixture_hash': fingerprint or 'unavailable', 'elapsed_ms': elapsed,
           'tool_calls': observed['tool_calls'], 'tokens': observed['tokens'] if code is not None else None}
    (directory / 'final.txt').write_text(final + '\n', encoding='utf-8')
    (directory / 'receipt.json').write_text(json.dumps({**observed, **run, 'pi_exit': code,
                                                        'failures': failures}, indent=2) + '\n')
    return run


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--provider', required=True)
    parser.add_argument('--model', required=True, help='explicit model ID')
    parser.add_argument('--thinking', default='low')
    parser.add_argument('--pi', default='pi-bolt', help='Pi executable (default: pi-bolt on PATH)')
    parser.add_argument('--agent-dir', type=Path,
                        default=Path(os.environ.get('PI_CODING_AGENT_DIR', Path.home() / '.pi/agent')))
    parser.add_argument('--output-dir', required=True, type=Path, help='new private directory outside Kit')
    parser.add_argument('--timeout', type=float, default=180, help='per arm, in seconds (default: 180)')
    parser.add_argument('--repeats', type=int, choices=range(1, 6), default=1, help='pairs (default: 1)')
    parser.add_argument('--synthetic', action='store_true', help='label fake-Pi evidence (does not prevent live calls)')
    args = parser.parse_args(argv)
    if os.name != 'posix':
        parser.error('the trial requires POSIX process-group cleanup (Linux/macOS)')
    if not args.provider.strip() or not args.model.strip():
        parser.error('--provider and --model must be nonempty')
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error('--timeout must be positive and finite')
    if args.output_dir.exists() or args.output_dir.is_symlink():
        parser.error('--output-dir must be new; existing evidence is never overwritten')
    output, auth = args.output_dir.resolve(), args.agent_dir.resolve()
    if any(output.is_relative_to(path) for path in (ROOT, auth)):
        parser.error('--output-dir must be outside Kit and the existing agent directory')
    # A .git directory or worktree pointer is enough to reject this location,
    # even when Git discovery would stop at a mount or an ownership boundary.
    if any(os.path.lexists(parent / '.git') for parent in output.parents):
        parser.error('--output-dir must be outside Git worktrees; choose a path outside the repository')
    adapter, canonical = ROOT / 'adapters/skills' / SKILL, ROOT / 'skills' / SKILL / 'SKILL.md'
    if not ((adapter / 'SKILL.md').is_file() and canonical.is_file()):
        parser.error('Kit planning skill is missing; run from a complete Kit checkout')
    executable = shutil.which(args.pi)
    if executable is None:
        parser.error('Pi executable not found; select an installed Pi-Bolt with --pi')
    try:
        revision = subprocess.check_output(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'],
                                           timeout=10, text=True, env=git_env()).strip()
        output.mkdir(mode=0o700)
    except (OSError, subprocess.SubprocessError) as exc:
        parser.error(f'cannot prepare trial: {exc}; use a Kit checkout and a new path under an existing parent')
    pi = str(Path(executable).absolute())
    version_file = output / 'host.txt'
    try:
        with version_file.open('w') as stdout, (output / 'host-stderr.txt').open('w') as stderr:
            code = run_pi([pi, '--version'], output,
                          dict(os.environ, PI_CODING_AGENT_DIR=str(output / 'host-agent'),
                               PI_OFFLINE='1', PI_TELEMETRY='0'),
                          stdout, stderr, 10)
        host = version_file.read_text(encoding='utf-8').strip()
        if code or not host:
            raise ValueError(f'Pi --version returned {code} or no version text')
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'skill_trials: host preflight failed ({exc}); inspect {output}', file=sys.stderr)
        return 1

    command = [pi, '--provider', args.provider, '--model', args.model, '--thinking', args.thinking,
               '--mode', 'json', '--no-session', '--no-extensions', '--no-mcp', '--no-skills',
               '--no-prompt-templates', '--no-themes', '--no-context-files', '--no-approve',
               '--tools', ','.join(TOOLS)]
    runs = []
    for repeat in range(1, args.repeats + 1):
        arms = ('baseline', 'candidate') if repeat % 2 else ('candidate', 'baseline')
        for arm in arms:
            candidate = arm == 'candidate'
            invocation = (['--skill', str(adapter), '-p', f'/skill:{SKILL} {TASK}']
                          if candidate else ['-p', TASK])
            result = trial(output / str(repeat) / arm, command + invocation, auth, canonical.resolve(),
                           args, candidate)
            runs.append({'skill': SKILL, 'case': 'line-counter', 'repeat': repeat, 'arm': arm,
                         'model': args.model, 'host': host, 'provider': args.provider,
                         'settings': {'rubric': 'line-counter-v1', 'thinking': args.thinking,
                                      'timeout': args.timeout, 'agent': AGENT_SETTINGS},
                         'prompt_hash': digest(TASK), 'tools': TOOLS,
                         'skill_revision': revision if candidate else None,
                         'evidence': 'synthetic' if args.synthetic else 'live', **result})
            print(f"repeat {repeat} {arm}: {result['outcome']} (fidelity: {result['fidelity']})", flush=True)
    comparison = output / 'comparison.json'
    comparison.write_text(json.dumps({'axis': 'skill', 'runs': runs}, indent=2) + '\n')
    print(f'Comparison input: {comparison}')
    return int(any(run['outcome'] != 'pass' or run['fidelity'] != 'verified' for run in runs))


if __name__ == '__main__':
    sys.exit(main())
