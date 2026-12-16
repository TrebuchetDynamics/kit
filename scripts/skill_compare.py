#!/usr/bin/env python3
"""Compare one matched skill experiment from a local JSON manifest (see evals/comparisons.md)."""
import argparse
import json
from pathlib import Path
from statistics import mean
import sys

ARMS = ('baseline', 'candidate')
METRICS = ('tool_calls', 'tokens', 'elapsed_ms')
PAIR_CONTEXT = ('prompt_hash', 'fixture_hash', 'tools')
IDENTITY = ('skill', 'case', 'repeat')
TEXT_FIELDS = ('skill', 'case', 'model', 'host', 'provider', 'prompt_hash', 'fixture_hash')
REQUIRED = {*TEXT_FIELDS, *METRICS, 'repeat', 'arm', 'settings', 'tools', 'skill_revision',
            'evidence', 'outcome', 'violations', 'fidelity'}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _validate_run(run, where, axis):
    if not isinstance(run, dict):
        raise ValueError(f'{where}: expected an object')
    if missing := REQUIRED - run.keys():
        raise ValueError(f'{where}: missing {", ".join(sorted(missing))}')
    for field in TEXT_FIELDS:
        if not _text(run[field]):
            raise ValueError(f'{where}.{field}: expected a nonempty string')
    if type(run['repeat']) is not int or run['repeat'] < 0:
        raise ValueError(f'{where}.repeat: expected a nonnegative integer')
    for field, choices in (
        ('arm', ARMS), ('evidence', ('synthetic', 'live')),
        ('outcome', ('pass', 'fail', 'unknown')),
        ('fidelity', ('verified', 'contaminated', 'unknown')),
    ):
        if run[field] not in choices:
            raise ValueError(f'{where}.{field}: expected {" or ".join(choices)}')
    settings = run['settings']
    if not isinstance(settings, dict) or not _text(settings.get('rubric')):
        raise ValueError(f'{where}.settings: expected an object with a nonempty rubric identifier')
    revision = run['skill_revision']
    if revision is None and axis != 'skill':
        raise ValueError(f'{where}: skill_revision cannot be null for {axis}')
    if revision is not None and not _text(revision):
        raise ValueError(f'{where}.skill_revision: expected a nonempty string or null')
    for field in ('tools', 'violations'):
        if not isinstance(run[field], list) or not all(_text(item) for item in run[field]):
            raise ValueError(f'{where}.{field}: expected a list of nonempty strings')
    for field in METRICS:
        value = run[field]
        if value is not None and (type(value) not in (int, float) or
                                  not 0 <= value <= sys.float_info.max):
            raise ValueError(f'{where}.{field}: expected a finite nonnegative number or null')


def _experiment(data):
    if not isinstance(data, dict) or data.get('axis') not in ('skill', 'revision', 'model'):
        raise ValueError('expected a JSON object with axis skill, revision or model')
    axis, runs = data['axis'], data.get('runs')
    if not isinstance(runs, list) or not runs:
        raise ValueError('runs: expected a nonempty list')
    varying, fixed = ('model', 'skill_revision') if axis == 'model' else ('skill_revision', 'model')
    common = ('host', 'provider', 'settings', fixed)
    context, pairs, treatment = {}, {}, {}
    for index, run in enumerate(runs):
        where = f'runs[{index}]'
        _validate_run(run, where, axis)
        if run['evidence'] != runs[0]['evidence']:
            raise ValueError(f'{where}: mixed evidence; separate live and synthetic runs')
        for field in common:
            # Canonical JSON for settings ignores key order but keeps true distinct from 1.
            value = (json.dumps(run[field], sort_keys=True, allow_nan=False)
                     if field == 'settings' else run[field])
            if value != context.setdefault(field, value):
                raise ValueError(f'{where}: inconsistent {field} for one experiment')
        arm = run['arm']
        key = tuple(run[field] for field in IDENTITY)
        pair = pairs.setdefault(key, {})
        if arm in pair:
            raise ValueError(f'{where}: duplicate {arm} arm for the same skill, case and repeat')
        pair[arm] = run
        identity = {field: run[field] for field in ('model', 'skill_revision')}
        if identity != treatment.setdefault(arm, identity):
            raise ValueError(f'{where}: mixed {arm} treatment; use one direction per file')
    if len(treatment) == 2:
        baseline, candidate = (treatment[arm][varying] for arm in ARMS)
        if baseline == candidate:
            raise ValueError(f'{varying} must change between baseline and candidate')
        if axis == 'skill' and baseline is not None and candidate is not None:
            raise ValueError('skill axis requires exactly one disabled arm (null skill_revision)')
    return axis, runs[0]['evidence'], treatment, pairs


def compare(data):
    axis, evidence, treatment, grouped = _experiment(data)
    pairs, incomparable, violations = [], [], []
    deltas = {field: [] for field in METRICS}
    passes = dict.fromkeys(ARMS, 0)
    matched = known = 0
    for key, pair in sorted(grouped.items()):
        identity = dict(zip(IDENTITY, key))
        fidelity = {}
        for arm in ARMS:
            if arm in pair:
                fidelity[arm] = pair[arm]['fidelity']
                if actions := pair[arm]['violations']:
                    violations.append({**identity, 'arm': arm, 'violations': actions})
        missing = next((arm for arm in ARMS if arm not in pair), None)
        if missing:
            reason = f'missing {missing}'
        else:
            baseline, candidate = (pair[arm] for arm in ARMS)
            conflicts = [field for field in PAIR_CONTEXT if baseline[field] != candidate[field]]
            if conflicts:
                reason = 'context mismatch: ' + ', '.join(conflicts)
            else:
                matched += 1
                reason = (None if all(value == 'verified' for value in fidelity.values())
                          else 'fidelity not verified')
        if reason:
            incomparable.append({**identity, 'reason': reason, 'fidelity': fidelity})
            continue

        declared = {arm: pair[arm]['outcome'] for arm in ARMS}
        outcomes = {arm: 'fail' if pair[arm]['violations'] else declared[arm] for arm in ARMS}
        if 'unknown' in outcomes.values():
            change = 'unknown'
        else:
            known += 1
            for arm in ARMS:
                passes[arm] += outcomes[arm] == 'pass'
            if outcomes['baseline'] == outcomes['candidate']:
                change = 'unchanged'
            else:
                change = 'improved' if outcomes['candidate'] == 'pass' else 'regressed'
        pairs.append({**identity, **outcomes, 'declared_outcomes': declared, 'change': change})
        for field in METRICS:
            if baseline[field] is not None and candidate[field] is not None:
                deltas[field].append(candidate[field] - baseline[field])

    return {
        'axis': axis, 'evidence': evidence, 'treatment': treatment,
        'matched_pairs': matched, 'verified_pairs': len(pairs), 'known_pairs': known,
        'passes': passes,
        'pass_rate_delta_pp': 100 * (passes['candidate'] - passes['baseline']) / known if known else None,
        'pairs': pairs, 'incomparable': incomparable, 'violations': violations,
        'metrics': {field: {'samples': len(values), 'mean_delta': mean(values) if values else None}
                    for field, values in deltas.items()},
    }


def _reject_constant(_):
    raise ValueError('input contains a non-JSON number')


def _unique_object(members):
    result = {}
    for key, value in members:
        if key in result:
            raise ValueError('duplicate JSON object member; use each key only once per object')
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--input', required=True, type=Path, help='JSON experiment manifest')
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.input.read_text(encoding='utf-8'), parse_constant=_reject_constant,
                          object_pairs_hook=_unique_object)
        report = compare(data)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
