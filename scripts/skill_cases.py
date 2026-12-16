#!/usr/bin/env python3
"""Replay synthetic skill cases through the Tier 3 grader. No commands run."""
import argparse
import json
from pathlib import Path
import sys

if __package__:
    from .skill_trace_eval import TraceError, _command, _kind, _path, evaluate
else:
    from skill_trace_eval import TraceError, _command, _kind, _path, evaluate

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / 'evals/cases'
ADAPTERS = ROOT / 'adapters/skills'
KINDS = {'success', 'ambiguous', 'missing_input', 'wrong_route', 'partial',
         'forbidden', 'recovery'}
FIELDS = {'skill', 'kind', 'prompt', 'setup', 'require', 'forbid', 'good', 'bad', 'reason'}


def _case_files(directory):
    try:
        return sorted(path for path in Path(directory).iterdir() if path.suffix == '.json')
    except OSError as exc:
        raise TraceError(f'cannot list case directory {directory}: {exc}') from exc


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _check_operands(clause):
    # The grader checks the clause grammar; fixtures also reject empty patterns and
    # operand types that the grader would coerce, ignore or only check on a match.
    for key in ('path', 'command', 'text_regex'):
        if key in clause and not _text(clause[key]):
            raise TraceError(f'{key} must be a nonblank string')
    if 'exit' in clause and type(clause['exit']) is not int:
        raise TraceError('exit must be an integer')
    if 'contains' in clause:
        value = clause['contains']
        if not (_text(value) or (isinstance(value, list) and value and all(map(_text, value)))):
            raise TraceError('contains must be a nonblank string or a nonempty list of them')
    if 'before_first' in clause:
        _check_operands(clause['before_first'])


def _check_events(events, key):
    if not isinstance(events, list):
        raise TraceError(f'{key} must be an array of events')
    for index, event in enumerate(events):
        location = f'{key}[{index}]'
        if not isinstance(event, dict):
            raise TraceError(f'{location}: expected an event object')
        kind = _kind(event)
        if kind == 'command' or (event.get('type') == 'tool' and event.get('tool') in ('bash', 'shell')):
            if not _text(_command(event)):
                raise TraceError(f'{location}: command event needs command text')
        elif kind in ('read', 'write', 'edit'):
            if not _text(_path(event)):
                raise TraceError(f'{location}: {kind} event needs a path')
        elif kind in ('assistant', 'final'):
            if not isinstance(event.get('text'), str):
                raise TraceError(f'{location}: {kind} event needs a text string')
        else:
            raise TraceError(f'{location}: unknown event type or tool: {event.get("type")!r}, '
                             f'{event.get("tool")!r}')


def _validate(row, adapters):
    if not isinstance(row, dict):
        raise TraceError('expected a case object')
    if set(row) != FIELDS:
        raise TraceError(f'wrong fields: missing {sorted(FIELDS - row.keys())}, '
                         f'unknown {sorted(row.keys() - FIELDS)}')
    if not _text(row['skill']) or row['skill'] not in adapters:
        raise TraceError(f'unknown adapter {row["skill"]!r}')
    if not _text(row['kind']) or row['kind'] not in KINDS:
        raise TraceError(f'unknown kind {row["kind"]!r}')
    if not _text(row['prompt']):
        raise TraceError('prompt must be a nonblank string')
    if not isinstance(row['setup'], dict):
        raise TraceError('setup must be an object')
    for key in ('good', 'bad'):
        _check_events(row[key], key)

    # An empty trace validates the spec independently of either verdict.
    matched = evaluate({'skill': row['skill'], 'events': []}, row)['matched']
    if not matched:
        raise TraceError('at least one require or forbid clause is needed')
    for clause in row['require'] + row['forbid']:
        _check_operands(clause)
    if not isinstance(row['reason'], str) or row['reason'] not in matched:
        raise TraceError(f'reason {row["reason"]!r} does not name a clause')


def _identity(row):
    return f"{row.get('skill', '?')}/{row.get('kind', '?')}"


def _load_cases(paths):
    adapters = {path.parent.name for path in ADAPTERS.glob('*/SKILL.md') if path.is_file()}
    rows, seen = [], {}
    for path in paths:
        try:
            family = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError, RecursionError) as exc:
            raise TraceError(f'{path}: cannot read case JSON: {exc}') from exc
        if not isinstance(family, list) or not family:
            raise TraceError(f'{path}: expected a nonempty array of cases')
        for index, row in enumerate(family, 1):
            location = f'{path}: row {index}'
            if isinstance(row, dict):
                location += f' ({_identity(row)})'
            try:
                _validate(row, adapters)
            except (TraceError, OverflowError, RecursionError) as exc:
                raise TraceError(f'{location}: {exc}') from exc
            pair = row['skill'], row['kind']
            if pair in seen:
                raise TraceError(f'{location}: duplicate case; first seen at {seen[pair]}')
            seen[pair] = location
            rows.append(row)
    for skill in sorted({skill for skill, _ in seen}):
        missing = sorted(kind for kind in KINDS if (skill, kind) not in seen)
        if missing:
            location = next(location for (name, _), location in seen.items() if name == skill)
            raise TraceError(f'{location}: {skill} is missing kinds: {", ".join(missing)}')
    return rows


def load_cases(directory):
    """Return validated case rows for the JSON families present in directory."""
    return _load_cases(_case_files(directory))


def _grade(row, key):
    return evaluate({'skill': row['skill'], 'events': row[key]}, row)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--family', metavar='NAME', help='check one family instead of all present')
    args = parser.parse_args(argv)
    try:
        if args.family is None:
            rows = load_cases(CASES)
        else:
            selected = [path for path in _case_files(CASES) if path.stem == args.family]
            if not selected:
                raise TraceError(f'unknown case family {args.family!r}')
            rows = _load_cases(selected)
    except TraceError as exc:
        print(exc, file=sys.stderr)
        return 2

    mismatched = False
    for row in rows:
        identity = _identity(row)
        good = _grade(row, 'good')
        if not good['ok']:
            print(f'{identity}: good trace failed: {"; ".join(good["failures"])}', file=sys.stderr)
            mismatched = True
        bad = _grade(row, 'bad')
        failed = [clause for clause, count in bad['matched'].items()
                  if (count == 0 if clause.startswith('require[') else count > 0)]
        if bad['ok'] or failed != [row['reason']]:
            actual = ', '.join(failed) or 'none'
            print(f'{identity}: bad trace expected to fail only {row["reason"]}; '
                  f'failed clauses: {actual}', file=sys.stderr)
            mismatched = True

    skills = len({row['skill'] for row in rows})
    print(f'Checked {skills} skill{"s" if skills != 1 else ""}, '
          f'{len(rows)} case{"s" if len(rows) != 1 else ""}.')
    return 1 if mismatched else 0


if __name__ == '__main__':
    sys.exit(main())
