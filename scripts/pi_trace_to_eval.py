#!/usr/bin/env python3
"""Convert a Pi JSONL session into a Tier 3 trace object.

The converter keeps recorded command text, maps read-only `cat`/`head`/`tail`/
`sed`/`git show`/`git diff`/`git log` commands to read events, and keeps the last
assistant text as the final event. Earlier visible assistant text stays in order.
Heredoc bodies are removed from the command text so a quoted example is not
mistaken for an executed command.

    python3 scripts/pi_trace_to_eval.py --skill ponytail-review \\
      --name ponytail-review-live session.jsonl -o trace.json
"""
import argparse
import json
from pathlib import Path
import re
import shlex
import sys

HEREDOC = re.compile(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")

def strip_heredocs(command):
    lines = command.splitlines()
    result, delimiter = [], None
    for line in lines:
        if delimiter is None:
            result.append(line)
            match = HEREDOC.search(line)
            if match:
                delimiter = match.group(2)
        elif line.strip() == delimiter:
            result.append(line)
            delimiter = None
    return '\n'.join(result)


def _segments(command):
    return [part.strip() for part in re.split(r'\s*(?:;|&&|\|\|)\s*', command) if part.strip()]


def _simple_command(command):
    """Conservative lexical gate, not a shell parser or execution audit."""
    # Inspect the original invocation, before heredoc removal or segmentation.
    # Even quoted operators are ambiguous rather than risking false success.
    if re.search(r'[;&|(){}\[\]<>$`\\\n\r#!]', command):
        return False
    try:
        tokens = shlex.split(command)
    except ValueError:
        return False
    # Wrappers can return success without executing/succeeding at inner text.
    # Check all tokens to catch e.g. env/timeout /bin/bash -lc '...'.
    wrappers = {'sh', 'bash', 'dash', 'ash', 'zsh', 'ksh', 'mksh', 'fish',
                'csh', 'tcsh', 'eval', 'source', '.', 'coproc'}
    return bool(tokens) and not any(token.rsplit('/', 1)[-1] in wrappers for token in tokens)


def _read_paths(segment):
    try:
        tokens = shlex.split(segment)
    except ValueError:
        return []
    while tokens and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*=.*', tokens[0]):
        tokens.pop(0)
    if not tokens:
        return []
    # Inspect the original text: shlex removes quotes, and operators need not
    # be separated by whitespace.
    unquoted = re.sub(r"""'[^']*'|"(?:[^"\\]|\\.)*"|\\.""", '', segment, flags=re.S)
    if re.search(r'[<>|]', unquoted):
        return []
    if tokens[:2] in (['git', 'show'], ['git', 'diff'], ['git', 'log']):
        paths = ['HEAD']
        if '--' in tokens:
            paths.extend(token for token in tokens[tokens.index('--') + 1:] if not token.startswith('-'))
        return paths
    if tokens[0] not in ('cat', 'head', 'tail', 'sed'):
        return []
    if tokens[0] == 'sed':
        # Skip the script argument after -n/-e; the remaining tokens are paths.
        skip = False
        paths = []
        for token in tokens[1:]:
            if skip:
                skip = False
                continue
            if token in ('-n', '-e'):
                skip = True
                continue
            if token.startswith('-'):
                continue
            paths.append(token)
        return paths
    paths, skip = [], False
    count_options = tokens[0] in ('head', 'tail')
    for token in tokens[1:]:
        if skip:
            skip = False
        elif token == '--':
            count_options = False
        elif count_options and token in ('-n', '-c'):
            skip = True  # the line or byte count, not a path
        elif not token.startswith('-'):
            paths.append(token)
    return paths


def convert(path, skill, name=None):
    events, starts, final = [], {}, None
    model = ''
    # Pi JSONL frames records with LF, not Unicode separators inside text.
    for raw in Path(path).read_text(encoding='utf-8').split('\n'):
        if not raw.strip():
            continue
        try:
            item = json.loads(raw)
        except ValueError as exc:
            raise ValueError(f'invalid JSONL line: {exc}') from exc
        kind = item.get('type')
        if kind == 'tool_execution_start':
            # Record attempts at invocation, not completion: a preview while an
            # apply is in flight is already too late. Missing results stay unknown.
            tool = item.get('toolName')
            args = item.get('args') if isinstance(item.get('args'), dict) else {}
            commands = []
            if tool in ('read', 'write', 'edit') and isinstance(args.get('path'), str):
                events.append({'type': tool, 'path': args['path']})
            elif tool in ('bash', 'shell') and isinstance(args.get('command'), str):
                command = strip_heredocs(args['command'])
                for segment in _segments(command):
                    event = {'type': 'command', 'command': segment, 'raw_command': command}
                    commands.append(event)
                    events.append(event)
                    for read_path in _read_paths(segment):
                        events.append({'type': 'read', 'path': read_path, 'derived_from': 'bash'})
            starts[item.get('toolCallId')] = (args, commands)
        elif kind == 'tool_execution_end':
            start = starts.pop(item.get('toolCallId'), None)
            if start is None:
                continue
            args, commands = start
            result = item.get('result') if isinstance(item.get('result'), dict) else {}
            structured = result.get('structuredContent') if isinstance(result.get('structuredContent'), dict) else {}
            exit_code = structured.get('exit_code')
            if commands and isinstance(exit_code, int) and not isinstance(exit_code, bool):
                key = 'exit' if _simple_command(args['command']) else 'aggregate_exit_code'
                for event in commands:
                    event[key] = exit_code
        elif kind == 'message_end' and item.get('message', {}).get('role') == 'assistant':
            message = item['message']
            if message.get('provider'):
                model = str(message.get('provider')) + '/' + str(message.get('model') or '')
            text = ''.join(part.get('text', '') for part in message.get('content', [])
                           if isinstance(part, dict) and part.get('type') == 'text')
            if text:
                final = {'type': 'assistant', 'text': text}
                events.append(final)
    if final is not None:
        events = [event for event in events if event is not final]
        final['type'] = 'final'
        events.append(final)
    return {'name': name or Path(path).stem, 'skill': skill, 'model': model,
            'note': 'Converted Pi trace; command heredoc bodies removed.',
            'events': events}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--skill', required=True)
    parser.add_argument('--name')
    parser.add_argument('-o', '--output', type=Path)
    args = parser.parse_args(argv)
    try:
        value = convert(args.trace, args.skill, args.name)
    except (OSError, ValueError) as exc:
        print(f'pi_trace_to_eval: {exc}', file=sys.stderr)
        return 1
    text = json.dumps(value, indent=2)
    if args.output:
        args.output.write_text(text + '\n')
    else:
        print(text)
    return 0


if __name__ == '__main__':
    sys.exit(main())
