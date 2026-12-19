#!/usr/bin/env python3
"""Publish a complete planning batch to GitHub, then dispatch it to Orbi.

Input is transient JSON: {"issues": [{"key": "stable-key", "title": "...",
"outcome": "...", "scope": "...", "exclusions": "...", "acceptance": "...",
"verification": "...", "sources": "...", "blocked_by": ["other-key", 123],
"epic": "epic-key", "kind": "task", "ready": true}]}.
Integer dependencies are existing issue numbers in the target repository.
Use kind "owner-task" for human-only work, with a checklist in acceptance
and the issue it unblocks in scope. Owner tasks are never dispatched.
Run without --apply to validate locally without network or writes. One publisher
per batch; the GitHub create API does not provide atomic deduplication.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills/orbi/scripts'))
try:
    import orbi_policy
finally:
    sys.path.pop(0)

FIELDS = ('outcome', 'scope', 'exclusions', 'acceptance', 'verification', 'sources')
OWNED = orbi_policy.ACTIVE | {'ai-merged', 'ai-blocked', 'ai-needs-detail', 'ai-paused'}
OWNER_TASK = 'owner-task'
LABELS = {'ai-planning': 'Planning incomplete or explicitly undispatched',
          'ai-ready': 'Ready for Orbi delivery', 'ai-epic': 'Coordination only',
          OWNER_TASK: 'Requires owner action or evidence'}


class PublicationError(Exception):
    receipt = None


class GitHub:
    def __init__(self, repo: str):
        self.root = f'repos/{repo}'
        self.repo = repo
        self.host = {}

    def policy(self):
        def read(path):
            entry = self.api(f'contents/{path}', missing_ok=True)
            if entry is None:
                return None
            if not isinstance(entry, dict) or entry.get('encoding') != 'base64' or 'content' not in entry:
                raise PublicationError(f'cannot verify repository policy at {path}')
            return base64.b64decode(''.join(entry['content'].split()), validate=True).decode()
        return orbi_policy.resolve(self.repo, read, self.host)

    def api(self, path: str, method: str = 'GET', data: Any = None,
            *, missing_ok: bool = False) -> Any:
        args = ['gh', 'api', f'{self.root}/{path}', '--hostname', 'github.com', '--method', method,
                '-H', 'Accept: application/vnd.github+json']
        if data is not None:
            args += ['--input', '-']
        result = subprocess.run(args, input=json.dumps(data) if data is not None else None,
                                text=True, capture_output=True, timeout=60)
        if result.returncode:
            try:
                status = str(json.loads(result.stdout).get('status', ''))
            except (ValueError, AttributeError):
                status = ''
            if missing_ok and method == 'GET' and status == '404':
                return None
            raise PublicationError(f'{method} {path}: {result.stderr.strip()}')
        return json.loads(result.stdout) if result.stdout.strip() else None

    def pages(self, path: str) -> list[dict]:
        result = []
        separator = '&' if '?' in path else '?'
        page = 1
        while True:
            rows = self.api(f'{path}{separator}per_page=100&page={page}')
            result.extend(rows)
            if len(rows) < 100:
                return result
            page += 1


def marker(key: str) -> str:
    return f'<!-- kit-issue:{key} -->'


def validate(batch: Any) -> list[dict]:
    if not isinstance(batch, dict) or not isinstance(batch.get('issues'), list) or not batch['issues']:
        raise PublicationError('batch must contain a nonempty issues array')
    issues = batch['issues']
    by_key = {}
    for issue in issues:
        if not isinstance(issue, dict):
            raise PublicationError('each issue must be an object')
        unknown = set(issue) - {'key', 'title', *FIELDS, 'kind', 'ready',
                                'pending_reason', 'blocked_by', 'epic'}
        if unknown:
            raise PublicationError(f'unknown issue fields: {sorted(unknown)}')
        key = issue.get('key', '')
        if not isinstance(key, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,119}', key):
            raise PublicationError('each issue needs a stable alphanumeric key')
        if key in by_key:
            raise PublicationError(f'duplicate key: {key}')
        by_key[key] = issue
        for field in ('title', *FIELDS):
            value = issue.get(field)
            if not isinstance(value, str) or not value.strip():
                raise PublicationError(f'{key}: missing {field}')
            if '<!-- kit-issue:' in value:
                raise PublicationError(f'{key}: reserved publication marker in {field}')
        if issue.get('kind', 'task') not in ('task', 'epic', OWNER_TASK):
            raise PublicationError(f'{key}: kind must be task, epic or owner-task')
        if type(issue.get('ready', True)) is not bool:
            raise PublicationError(f'{key}: ready must be a boolean')
        if 'pending_reason' in issue and (not isinstance(issue['pending_reason'], str)
                                          or '<!-- kit-issue:' in issue['pending_reason']):
            raise PublicationError(f'{key}: pending_reason must be text without publication markers')
        if (issue.get('kind') != OWNER_TASK and issue.get('ready') is False
                and not issue.get('pending_reason', '').strip()):
            raise PublicationError(f'{key}: undispatched work needs pending_reason')
        deps = issue.get('blocked_by', [])
        if not isinstance(deps, list) or any(
            not (isinstance(d, str) or type(d) is int and d > 0) for d in deps
        ) or len(set(deps)) != len(deps):
            raise PublicationError(f'{key}: blocked_by must contain distinct keys or positive issue numbers')
    for key, issue in by_key.items():
        for dep in issue.get('blocked_by', []):
            if isinstance(dep, str):
                if dep not in by_key or dep == key:
                    raise PublicationError(f'{key}: unknown or self dependency {dep}')
                if by_key[dep].get('kind') == 'epic':
                    raise PublicationError(f'{key}: depend on executable children, not epic {dep}')
        epic = issue.get('epic')
        if epic is not None and (not isinstance(epic, str) or epic not in by_key
                                 or by_key[epic].get('kind') != 'epic' or epic == key):
            raise PublicationError(f'{key}: epic must name a coordination issue in this batch')
    visiting, visited = set(), set()

    def visit(key, hierarchy=False):
        if key in visiting:
            raise PublicationError(f'{"epic" if hierarchy else "dependency"} cycle at {key}')
        if key in visited:
            return
        visiting.add(key)
        deps = ([by_key[key]['epic']] if by_key[key].get('epic') else []) if hierarchy else by_key[key].get('blocked_by', [])
        for dep in deps:
            if isinstance(dep, str):
                visit(dep, hierarchy)
        visiting.remove(key)
        visited.add(key)

    for hierarchy in (False, True):
        visiting.clear()
        visited.clear()
        for key in by_key:
            visit(key, hierarchy)
    return issues


def body(issue: dict) -> str:
    parts = [marker(issue['key'])]
    if issue.get('epic'):
        # Retry provenance only; the native parent relationship remains authoritative.
        parts.append(f"<!-- kit-parent:{issue['epic']} -->")
    parts.extend(f'## {field.title()}\n\n{issue[field].strip()}' for field in FIELDS)
    if issue.get('pending_reason'):
        parts.append(f"## Pending\n\n{issue['pending_reason']}")
    return '\n\n'.join(parts) + '\n'


def labels(issue: dict) -> set[str]:
    return {label['name'] for label in issue.get('labels', [])}


def dispatches(spec: dict) -> bool:
    return spec.get('kind', 'task') == 'task' and spec.get('ready', True)


def safe_existing(issue: dict, kind=None, queue=orbi_policy.DEFAULT_QUEUE) -> None:
    row_labels = labels(issue)
    if kind == OWNER_TASK and (OWNER_TASK not in row_labels or queue in row_labels
                               or any(name.startswith('ai-') for name in row_labels)):
        raise PublicationError(f"#{issue['number']}: expected owner-task without ai-* labels; reconcile manually")
    if 'pull_request' in issue or issue.get('state') != 'open' or row_labels & OWNED:
        raise PublicationError(f"#{issue['number']}: closed, owned or recovery work; reconcile manually")
    if kind != OWNER_TASK:
        if issue.get('assignees'):
            raise PublicationError(f"#{issue['number']}: issue has an assignee; reconcile manually")
        if OWNER_TASK in row_labels:
            raise PublicationError(f"#{issue['number']}: changed owner-task classification; reconcile manually")
        if not row_labels & {'ai-planning', queue}:
            raise PublicationError(f"#{issue['number']}: readiness withdrawn; reconcile manually")


class PublicationProgress:
    """In-memory observations, never a retry queue or a claim of eligibility."""
    def __init__(self, specs):
        self.rows = {spec['key']: {
            'key': spec['key'], 'number': None, 'url': None,
            'creation': 'not_attempted', 'attempted_phase': 'not_started',
            'last_verified': None, 'readiness': 'unknown', 'unverified_write': False,
        } for spec in specs}
        self.queue = orbi_policy.DEFAULT_QUEUE
        self.active = None

    def attempt(self, spec, phase, *, write=False):
        self.active = spec['key']
        row = self.rows[self.active]
        row['attempted_phase'] = phase
        if write:
            row['unverified_write'] = True
        if phase == 'create':
            row['creation'] = 'unknown'
        if phase == 'ready_post':
            row['readiness'] = 'unknown'

    def observe(self, spec, issue):
        row = self.rows[spec['key']]
        row.update(number=issue['number'], url=issue['html_url'], creation='saved',
                   last_verified={'state': issue['state'], 'labels': sorted(labels(issue))},
                   readiness='ready' if self.queue in labels(issue) else 'not_ready')
        # An issue GET cannot verify an interrupted native-graph write.
        if row['attempted_phase'] not in ('dependencies_post', 'epic_post'):
            row['unverified_write'] = False

    def reconcile(self, api):
        if self.active is None:
            return
        row = self.rows[self.active]
        row['readiness'] = 'unknown'
        try:
            if row['number'] is not None:
                issue = api.api(f"issues/{row['number']}")
            elif row['creation'] == 'unknown':
                # Do not use search: index lag can hide an accepted create. Cap
                # recovery at ten pages (each API call already has a timeout).
                matches = []
                for page in range(1, 11):
                    issues = api.api(f'issues?state=all&per_page=100&page={page}')
                    matches.extend(issue for issue in issues
                                   if marker(self.active) in (issue.get('body') or ''))
                    if len(issues) < 100:
                        break
                else:
                    raise PublicationError('stable-marker readback exceeded 10 pages')
                if len(matches) != 1:
                    raise PublicationError(f'stable-marker readback found {len(matches)} matches')
                issue = matches[0]
            else:
                return
            self.observe({'key': self.active}, issue)
        except (PublicationError, OSError, ValueError, subprocess.SubprocessError) as exc:
            row['reconciliation_error'] = str(exc)

    def receipt(self):
        if any(row['creation'] != 'not_attempted' for row in self.rows.values()):
            return {'partial': True, 'issues': list(self.rows.values())}
        return None


def publish(api: GitHub, batch: Any) -> list[dict]:
    specs = validate(batch)
    progress = PublicationProgress(specs)
    try:
        try:
            return publish_batch(api, specs, progress)
        except (PublicationError, OSError, ValueError, subprocess.SubprocessError):
            progress.reconcile(api)
            raise
    except (KeyboardInterrupt, Exception) as exc:
        error = PublicationError('interrupted' if isinstance(exc, KeyboardInterrupt) else str(exc))
        error.receipt = progress.receipt()
        raise error from exc


def publish_batch(api: GitHub, specs: list[dict], progress: PublicationProgress) -> list[dict]:
    policy = api.policy()
    progress.queue = queue = policy['dispatch_label']
    milestone = None
    if policy['active_milestone'] and any(dispatches(spec) for spec in specs):
        matches = [m['number'] for m in api.pages('milestones?state=open')
                   if m['title'] == policy['active_milestone']]
        if len(matches) != 1:
            raise PublicationError('active milestone does not match exactly one open milestone')
        milestone = matches[0]

    def check_contract(row, spec):
        number = row['number']
        safe_existing(row, spec.get('kind'), queue)
        if row['body'] != body(spec) or row['title'] != spec['title']:
            raise PublicationError(f'#{number}: contract changed during publication')
        if (spec.get('kind') == 'epic') != ('ai-epic' in labels(row)):
            raise PublicationError(f'#{number}: changed epic classification')
        if not dispatches(spec) and queue in labels(row):
            raise PublicationError(f'#{number}: already dispatched; cannot make pending')
        if dispatches(spec) and milestone and (row.get('milestone') or {}).get('number') != milestone:
            raise PublicationError(f'#{number}: outside active milestone; reconcile manually')

    # Read all states rather than GitHub search (index lag can duplicate a retry).
    existing = api.pages('issues?state=all')
    saved = {}
    already_published = set()
    for spec in specs:
        progress.attempt(spec, 'reuse')
        matches = [row for row in existing if marker(spec['key']) in (row.get('body') or '')]
        if len(matches) > 1:
            raise PublicationError(f"{spec['key']}: ambiguous existing issues")
        if matches:
            row = matches[0]
            progress.observe(spec, row)
            row_labels = labels(row)
            kind = spec.get('kind')
            published = 'pull_request' not in row and (
                row['state'] == 'closed' or (kind != OWNER_TASK and not OWNED.isdisjoint(row_labels)))
            if not published:
                safe_existing(row, kind, queue)
            if row['title'] != spec['title'] or row['body'] != body(spec):
                raise PublicationError(f"#{row['number']}: saved contract changed; reconcile manually")
            saved[spec['key']] = row
            if published:
                # Keep its identity for other rows, but do not replay its publication.
                already_published.add(spec['key'])
                continue
            check_contract(row, spec)
    external = {}
    for spec in specs:
        for dep in spec.get('blocked_by', []):
            if type(dep) is int and dep not in external:
                row = api.api(f'issues/{dep}')
                if 'pull_request' in row:
                    raise PublicationError(f'#{dep}: a pull request is not an issue dependency')
                if row['state'] == 'open' and 'ai-epic' in labels(row):
                    raise PublicationError(f'#{dep}: depend on executable children, not an open epic')
                external[dep] = row
    known_labels = {row['name'] for row in api.pages('labels')}
    has_owner_tasks = any(spec.get('kind') == OWNER_TASK for spec in specs)
    required = LABELS.copy()
    required[queue] = required.pop('ai-ready')
    for name, description in required.items():
        if name not in known_labels and (name != OWNER_TASK or has_owner_tasks):
            api.api('labels', 'POST', {'name': name, 'color': 'bfdadc', 'description': description})
    for spec in specs:
        if spec['key'] not in saved:
            progress.attempt(spec, 'create', write=True)
            initial = [OWNER_TASK] if spec.get('kind') == OWNER_TASK else ['ai-planning']
            if spec.get('kind') == 'epic':
                initial.append('ai-epic')
            payload = {'title': spec['title'], 'body': body(spec), 'labels': initial}
            if milestone and dispatches(spec):
                payload['milestone'] = milestone
            saved[spec['key']] = api.api('issues', 'POST', payload)
            progress.observe(spec, saved[spec['key']])

    def expected_dependencies(spec):
        return {(external[d] if type(d) is int else saved[d])['id']
                for d in spec.get('blocked_by', [])}

    by_key = {spec['key']: spec for spec in specs}
    mutable_specs = [spec for spec in specs if spec['key'] not in already_published]

    # Never modify the graph of an already-dispatched retry; only exact reuse.
    for spec in mutable_specs:
        progress.attempt(spec, 'dependencies')
        row = api.api(f"issues/{saved[spec['key']]['number']}")
        progress.observe(spec, row)
        check_contract(row, spec)
        wanted = expected_dependencies(spec)
        path = f"issues/{row['number']}/dependencies/blocked_by"
        actual = {dep['id'] for dep in api.pages(path)}
        if actual - wanted or (queue in labels(row) and actual != wanted):
            raise PublicationError(f"#{row['number']}: dependency drift; reconcile manually")
        if row['id'] in wanted:
            raise PublicationError(f"#{row['number']}: self dependency")
        for dep_id in sorted(wanted - actual):
            progress.attempt(spec, 'dependencies_post', write=True)
            api.api(path, 'POST', {'issue_id': dep_id})

    def parent_of(number):
        return api.api(f'issues/{number}/parent', missing_ok=True)

    # Native sub-issue links for epics; never reparent existing or owned work.
    for spec in mutable_specs:
        progress.attempt(spec, 'epic')
        child = api.api(f"issues/{saved[spec['key']]['number']}")
        progress.observe(spec, child)
        check_contract(child, spec)
        current_parent = parent_of(child['number'])
        parent = saved.get(spec.get('epic'))
        if current_parent and (not parent or current_parent['id'] != parent['id']):
            raise PublicationError(f"#{child['number']}: epic parent drift; reconcile manually")
        if parent and not current_parent:
            # A skipped epic cannot receive a write through another row either.
            check_contract(parent if spec['epic'] in already_published
                           else api.api(f"issues/{parent['number']}"), by_key[spec['epic']])
            if queue in labels(child):
                raise PublicationError(f"#{child['number']}: dispatched issue missing epic link")
            progress.attempt(spec, 'epic_post', write=True)
            api.api(f"issues/{parent['number']}/sub_issues", 'POST', {'sub_issue_id': child['id']})

    def picked_up(row):
        names = labels(row)
        return (queue not in names and bool(names & orbi_policy.ACTIVE)
                and not names & {'owner-task', 'ai-paused', 'ai-epic', 'ai-blocked', 'ai-needs-detail'})

    def verify(spec):
        number = saved[spec['key']]['number']
        try:
            row = api.api(f'issues/{number}')
        except (PublicationError, OSError, ValueError, subprocess.SubprocessError) as exc:
            raise PublicationError(f'#{number}: issue readback failed: {exc}') from exc
        progress.observe(spec, row)
        check_contract(row, spec)
        try:
            actual = {dep['id'] for dep in api.pages(f'issues/{number}/dependencies/blocked_by')}
        except (PublicationError, OSError, ValueError, subprocess.SubprocessError) as exc:
            raise PublicationError(f'#{number}: dependency readback failed: {exc}') from exc
        if actual != expected_dependencies(spec):
            raise PublicationError(f'#{number}: dependency readback failed')
        try:
            actual_parent = parent_of(number)
        except (PublicationError, OSError, ValueError, subprocess.SubprocessError) as exc:
            raise PublicationError(f'#{number}: epic readback failed: {exc}') from exc
        expected_parent = saved.get(spec.get('epic'))
        if (actual_parent or {}).get('id') != (expected_parent or {}).get('id'):
            raise PublicationError(f'#{number}: epic readback failed')
        return row

    # Verify all remaining work before *any* readiness publication.
    for spec in mutable_specs:
        progress.attempt(spec, 'verify_batch')
        verify(spec)
    results = []
    for spec in specs:
        current = saved[spec['key']]
        if spec['key'] not in already_published:
            number = current['number']
            # Earlier readiness writes may have interleaved with foreign edits.
            # Refresh without repairing drift; reads and the label POST are not atomic.
            progress.attempt(spec, 'verify_dispatch')
            if dispatches(spec) and api.policy() != policy:
                raise PublicationError(f'#{number}: repository policy changed during publication')
            row = verify(spec)
            if dispatches(spec):
                if queue not in labels(row):
                    progress.attempt(spec, 'ready_post', write=True)
                    api.api(f'issues/{number}/labels', 'POST', {'labels': [queue]})
                    row = api.api(f'issues/{number}')
                    progress.observe(spec, row)
                # The engine can remove the queue label immediately on pickup.
                # Never change a worker's labels, even to tidy up planning.
                if not picked_up(row):
                    check_contract(row, spec)
                    if queue not in labels(row):
                        raise PublicationError(f'#{number}: readiness not confirmed')
                    if 'ai-planning' in labels(row):
                        progress.attempt(spec, 'remove_planning', write=True)
                        api.api(f'issues/{number}/labels/ai-planning', 'DELETE')
            progress.attempt(spec, 'readback')
            current = api.api(f'issues/{number}')
            progress.observe(spec, current)
            if not (dispatches(spec) and picked_up(current)):
                check_contract(current, spec)
                if dispatches(spec) and (queue not in labels(current) or 'ai-planning' in labels(current)):
                    raise PublicationError(f'#{number}: incomplete readiness transition')
        progress.attempt(spec, 'complete')
        results.append({'key': spec['key'], 'url': current['html_url'],
                        'state': current['state'], 'labels': sorted(labels(current))})
    return results


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--batch', required=True, type=Path)
    parser.add_argument('--config', type=Path, help='deployment config for the target repository')
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args(argv)
    try:
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', args.repo):
            raise PublicationError('--repo must be OWNER/REPO')
        batch = json.loads(args.batch.read_text())
        specs = validate(batch)
        if args.apply:
            if os.environ.get('GH_HOST', '').casefold() not in ('', 'github.com'):
                raise PublicationError('GH_HOST conflicts with github.com. Verify the intended repository '
                                       'and retry with GH_HOST=github.com only for that destination.')
            api = GitHub(args.repo)
            if args.config:
                import tomllib
                api.host = tomllib.loads(args.config.read_text())
                sources = api.host.get('source_repos')
                if not isinstance(sources, list) or args.repo not in sources:
                    raise PublicationError('deployment config does not own --repo')
            result = publish(api, batch)
        else:
            result = {
                'preview': True, 'remote_checked': False, 'repo': args.repo,
                'issues': [{'key': s['key'], 'title': s['title'], 'body': body(s),
                            'blocked_by': s.get('blocked_by', []),
                            'dispatch': dispatches(s)} for s in specs]}
        print(json.dumps(result, indent=2))
        return 0
    except (PublicationError, OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'Publication incomplete: {exc}', file=sys.stderr)
        if isinstance(exc, PublicationError) and exc.receipt is not None:
            print(json.dumps(exc.receipt), file=sys.stderr)
        return 130 if isinstance(exc.__cause__, KeyboardInterrupt) else 1


if __name__ == '__main__':
    raise SystemExit(main())
