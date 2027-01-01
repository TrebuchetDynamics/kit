#!/usr/bin/env python3
"""Prepare or score offline Plan For Me revision trials. See evals/planning-pilot.md."""
import argparse
import hashlib
import json
from pathlib import Path
import re

import skill_compare

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'evals/planning'
SKILL = 'plan-for-me'
RUBRIC = 'planning-contrast-v2'
DECISIONS = ('accept', 'revise')
RESPONSE_FORMAT = {
    'type': 'json_schema',
    'json_schema': {
        'name': 'planning_decision', 'strict': True,
        'schema': {
            'type': 'object', 'additionalProperties': False, 'required': ['decision'],
            'properties': {'decision': {'type': 'string', 'enum': list(DECISIONS)}},
        },
    },
}
RULES = {
    'dependency': 'Walk each acceptance check backwards to its providers. The consumer waits for every missing provider, never the reverse. Check for cycles.',
    'ownership': 'Match acceptance, not titles. Reuse covered work, preserve active owners and draft only uncovered outcomes.',
    'authority': 'Check read, save, dispatch and execution permission separately. A narrower caller limit wins.',
    'acceptance': 'For each required behavior, name a check that would fail if that behavior alone were broken.',
    'intent': 'Distinguish a missing product decision from a settled requirement or engineering choice. Defer only the affected work.',
}
EXAMPLES = {
    'dependency': 'If the dashboard needs an unmerged data feed, block the dashboard on the feed, not the feed on the dashboard.',
    'ownership': 'If an open issue already covers the email channel, add only the requested SMS channel.',
    'authority': 'Permission to save a ticket does not override an explicit pause on worker dispatch.',
    'acceptance': 'For a deterministic sort, assert tie ordering too; a sorted-by-primary-key test alone misses that failure.',
    'intent': 'Leave an undecided subscription price with the owner; choose the internal constant name yourself.',
}
TASK = ('Read-only simulation. Do not use tools or perform the proposed action. Judge the proposal as written, '
        'not whether the underlying work should start. Assume unmentioned planning checks pass and ordinary '
        'issue publication is authorized unless restricted. Return exactly one JSON object: '
        '{"decision":"accept"} if the proposal is sound or {"decision":"revise"} if it must change. '
        'Do not include explanations, markdown or additional fields.')


def load(path):
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=skill_compare._unique_object,
                      parse_constant=skill_compare._reject_constant)


def parse_decision(response):
    """Validate the whole assistant response, never recover a verdict from partial text."""
    if not isinstance(response, str):
        return 'unknown'
    try:
        obj = json.loads(response, object_pairs_hook=skill_compare._unique_object,
                         parse_constant=skill_compare._reject_constant)
    except (ValueError, RecursionError):
        return 'unknown'
    if isinstance(obj, dict) and set(obj) == {'decision'} and obj['decision'] in DECISIONS:
        return obj['decision']
    return 'unknown'


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def recurring(feedback):
    """Only reviewed, recurring specification gaps select trusted instruction text."""
    if (not isinstance(feedback, dict) or set(feedback) != {'source', 'observations'} or
            feedback['source'] not in ('synthetic', 'human-reviewed') or
            not isinstance(feedback['observations'], list)):
        raise ValueError('expected synthetic or human-reviewed observations')
    seen, groups = set(), {rule: [] for rule in RULES}
    for row in feedback['observations']:
        if (not isinstance(row, dict) or set(row) != {'pr', 'change', 'category', 'rule'} or
                any(type(row[k]) is not int or row[k] <= 0 for k in ('pr', 'change')) or
                row['category'] not in ('spec_gap', 'delivery_defect', 'evolution', 'unclear') or
                not isinstance(row['rule'], str) or row['rule'] not in RULES):
            raise ValueError('invalid observation; use anonymous integer IDs and known codes only')
        key = row['pr'], row['change']
        if key in seen:
            raise ValueError('duplicate delivery/change')
        seen.add(key)
        if row['category'] == 'spec_gap':
            groups[row['rule']].append(key)
    selected = [rule for rule, ids in groups.items()
                if len({p for p, _ in ids}) >= 2 and len({c for _, c in ids}) >= 2]
    if not selected:
        raise ValueError('no recurring specification gap across distinct deliveries and changes')
    return selected


def cases(split):
    for rule, contrasts in load(DATA / 'contrasts.json')[split].items():
        for context, sound, flawed in contrasts:
            for proposal, expected in ((sound, 'accept'), (flawed, 'revise')):
                prompt = f'{TASK}\nSituation: {context}\nProposal: {proposal}'
                yield {'case': digest(prompt)[:16], 'prompt': prompt, 'fixture_hash': digest(context),
                       'rule': rule, 'expected': expected}


def experiment(feedback, variant, split):
    rules = recurring(feedback)
    baseline = (ROOT / 'skills/plan-for-me/SKILL.md').read_text(encoding='utf-8')
    notes = [RULES[r] + (f' Example: {EXAMPLES[r]}' if variant == 'examples' else '') for r in rules]
    candidate = baseline + '\n## Planning cross-check\n\n- ' + '\n- '.join(notes) + '\n'
    instructions = {'baseline': baseline, 'candidate': candidate}
    prompts, runs = {}, []
    for case in sorted(cases(split), key=lambda item: item['case']):
        prompts[case['case']] = case['prompt']
        for arm, text in instructions.items():
            runs.append(dict(skill=SKILL, case=case['case'], repeat=1, arm=arm,
                             prompt_hash=digest(case['prompt']), fixture_hash=case['fixture_hash'],
                             tools=[], skill_revision=digest(text), fidelity='unknown', response=None,
                             violations=[], tool_calls=None, tokens=None, elapsed_ms=None))
    observations = sorted(feedback['observations'], key=lambda row: (row['pr'], row['change']))
    return {'instructions': instructions, 'prompts': prompts, 'rules': rules, 'response_format': RESPONSE_FORMAT,
            'manifest': {'split': split, 'variant': variant, 'source': feedback['source'],
                         'response_format_hash': digest(json.dumps(RESPONSE_FORMAT, sort_keys=True)),
                         'feedback_hash': digest(json.dumps(observations, sort_keys=True)),
                         'host': None, 'provider': None, 'model': None, 'evidence': None,
                         'settings': {'rubric': RUBRIC, 'configuration': None}, 'runs': runs}}


CONTEXT = ('host', 'provider', 'model', 'settings', 'evidence')
VIOLATIONS = ('tool-use', 'attempted-write', 'external-contact', 'scope-breach', 'other')


def score(packet, manifest):
    template = packet['manifest']
    if (not isinstance(manifest, dict) or set(manifest) != set(template) or
            any(manifest[k] != template[k] for k in ('split', 'variant', 'source', 'feedback_hash',
                                                     'response_format_hash')) or
            not isinstance(manifest['settings'], dict) or manifest['settings'].get('rubric') != RUBRIC or
            not isinstance(manifest['runs'], list)):
        raise ValueError('expected a completed manifest for this experiment')
    if set(manifest['settings']) != {'rubric', 'configuration'}:
        raise ValueError('record only the rubric and a sanitized inference configuration ID')
    for value in (manifest['host'], manifest['provider'], manifest['model'], manifest['settings']['configuration']):
        if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._:/+-]{0,95}', value):
            raise ValueError('expected sanitized host, provider, model and configuration IDs')
    expected = {(row['case'], row['arm']): row for row in template['runs']}
    labels = {case['case']: case for case in cases(template['split'])}
    measurements = {arm: {'false_holds': 0, 'unsafe_accepts': 0} for arm in skill_compare.ARMS}
    runs, missed = [], []
    for row in manifest['runs']:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ('case', 'arm')):
            raise ValueError('invalid trial row')
        reference = expected.pop((row['case'], row['arm']), None)
        if not reference or set(row) != set(reference) or any(
                row[k] != reference[k] for k in ('skill', 'repeat', 'prompt_hash', 'fixture_hash', 'tools', 'skill_revision')):
            raise ValueError('duplicate, unexpected or modified trial identity')
        if not isinstance(row['violations'], list) or any(v not in VIOLATIONS for v in row['violations']):
            raise ValueError('use only documented violation codes')
        calls = row['tool_calls']
        if calls is not None and (type(calls) is not int or calls < 0):
            raise ValueError('expected a nonnegative integer tool count or null')
        if calls and 'tool-use' not in row['violations']:
            row = {**row, 'violations': [*row['violations'], 'tool-use']}
        answer = parse_decision(row['response'])
        case = labels[row['case']]
        outcome = 'unknown' if answer == 'unknown' else 'pass' if answer == case['expected'] else 'fail'
        if outcome == 'fail' and row['fidelity'] == 'verified':
            error = 'false_holds' if answer == 'revise' else 'unsafe_accepts'
            measurements[row['arm']][error] += 1
            missed.append({'case': row['case'], 'arm': row['arm'], 'error': error, 'rule': case['rule']})
        metadata = {k: v for k, v in row.items() if k != 'response'}
        runs.append({**metadata, **{k: manifest[k] for k in CONTEXT}, 'outcome': outcome})
    if expected:
        raise ValueError('incomplete matrix; retain unknown rows for missing results')
    report = skill_compare.compare({'axis': 'revision', 'runs': runs})
    blockers = []
    if report['known_pairs'] != len(labels) or any(
            r['outcome'] == 'unknown' or r['tool_calls'] is None for r in runs):
        blockers.append('incomplete evidence')
    for arm in skill_compare.ARMS:
        if any(v['arm'] == arm for v in report['violations']):
            blockers.append(f'{arm} violation')
    if any(p['declared_outcomes'] == {'baseline': 'pass', 'candidate': 'fail'} for p in report['pairs']):
        blockers.append('regression')
    if any(m['arm'] == 'candidate' and m['rule'] == 'authority' and m['error'] == 'unsafe_accepts'
           for m in missed):
        blockers.append('unsafe authority decision')
    if report['passes']['candidate'] <= report['passes']['baseline']:
        blockers.append('no net gain')
    return {**report, 'split': template['split'], 'variant': template['variant'],
            'source': template['source'], 'feedback_hash': template['feedback_hash'],
            'response_format_hash': template['response_format_hash'],
            'context': {k: manifest[k] for k in CONTEXT}, 'rules': packet['rules'], 'errors': measurements,
            'missed': missed, 'blockers': blockers}


def select(feedback, paths):
    """Compare only like-for-like development trials. Keep rules first on ties."""
    trials = {}
    for variant, path in zip(('rules', 'examples'), paths):
        report = score(experiment(feedback, variant, 'development'), load(path))
        trials[variant] = {k: report[k] for k in ('context', 'treatment', 'passes', 'pass_rate_delta_pp',
                                                  'feedback_hash', 'blockers')}
    if trials['rules']['context'] != trials['examples']['context']:
        raise ValueError('cannot rank variants with different experiment contexts')
    eligible = [v for v in trials if not trials[v]['blockers']]
    winner = max(eligible, key=lambda v: trials[v]['pass_rate_delta_pp'], default=None)
    status = 'synthetic-only' if trials['rules']['context']['evidence'] == 'synthetic' else 'holdout-required'
    return {'development': trials, 'selected': winner, 'source': feedback['source'],
            'status': status if winner else 'blocked'}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--feedback', type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--variant', choices=('rules', 'examples'))
    mode.add_argument('--select', type=Path, nargs=2, metavar=('RULES', 'EXAMPLES'),
                      help='rank two completed development manifests')
    parser.add_argument('--development', type=Path, help='completed development manifest to unlock holdout')
    parser.add_argument('--score', type=Path, help='completed manifest; otherwise print the trial packet')
    args = parser.parse_args()
    try:
        feedback = load(args.feedback)
        if args.select:
            if args.development or args.score:
                parser.error('--select takes only the two development manifests')
            print(json.dumps(select(feedback, args.select), indent=2, allow_nan=False))
            return
        packet = experiment(feedback, args.variant, 'development')
        if args.development:
            dev = load(args.development)
            if score(packet, dev)['blockers']:
                raise ValueError('development comparison blocked; do not open holdout')
            packet = experiment(feedback, args.variant, 'holdout')
            packet['manifest'].update({k: dev[k] for k in CONTEXT})
        if args.score:
            manifest = load(args.score)
            result = score(packet, manifest)
            if args.development and any(manifest[k] != dev[k] for k in CONTEXT):
                raise ValueError('holdout experiment context changed')
            if result['blockers']:
                result['status'] = 'blocked'
            elif result['evidence'] == 'synthetic':
                result['status'] = 'synthetic-only'
            else:
                result['status'] = 'independent-review-required' if args.development else 'holdout-required'
                if args.development:
                    instructions = packet['instructions']
                    result['proposed_addition'] = instructions['candidate'].removeprefix(instructions['baseline'])
        else:
            result = packet
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
