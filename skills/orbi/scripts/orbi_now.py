#!/usr/bin/env python3
"""Claim one ready issue for this host session, then hand its PR to Orbi.

`/orbi now` lets an interactive session deliver an issue the way an Orbi
worker would, without a second implementation:

  pick      show the issue Orbi would claim next (read-only)
  claim N   take issue N: ai-ready -> ai-in-progress, plus a claim comment
  publish N push this checkout's HEAD to Orbi's branch for N, open its PR (with
            `Fixes #N` and the claim's run marker) and hand it off
  handoff N after the session opened a PR from Orbi's own branch for N,
            put ai-ready back so Orbi's next tick adopts the open PR and runs
            its independent review, CI fixes and merge
  release N give the issue back to Orbi without a PR

Orbi's ready scans skip `ai-in-progress`, and its restart scan resumes only
runs whose worktree this deployment holds, so a session claim is left alone.
A fresh Orbi claim that finds an open PR on `orbi/<owner>-<repo>-issue-<N>`
skips its own implementation and reviews that PR. Labels and comments on
GitHub are the only state; this helper keeps no local record.
"""
from __future__ import annotations

import argparse
import json
import re
import secrets
import subprocess
import sys
from datetime import datetime, timedelta, timezone

READY = 'ai-ready'
IN_PROGRESS = 'ai-in-progress'
# Delivery states and task types an interactive session must not take:
# Orbi owns them, a human holds them, or they are not code deliveries.
NOT_CLAIMABLE = frozenset({
    IN_PROGRESS, 'ai-pr-opened', 'ai-fix-needed', 'ai-merged', 'ai-blocked',
    'ai-awaiting-merge', 'ai-epic', 'ai-release', 'ai-content-only', 'ai-ops-only',
    'ai-planning',
})
CLAIM_MARKER = '<!-- kit:orbi-now claimed -->'
HANDOFF_MARKER = '<!-- kit:orbi-now handed-off -->'
RELEASE_MARKER = '<!-- kit:orbi-now released -->'
ORBI_STARTED = 'orbi:comment=started'
# Orbi accepts a PR only if its body carries a run marker that a trusted comment
# on the issue also carries, and says `Fixes #N` (pr_verification.py).
RUN_MARKER = re.compile(r'<!-- orbi:run=([0-9a-f]{8}) -->')
# An Orbi started comment this recent means a worker may be on the issue.
RACE_WINDOW = timedelta(minutes=30)
TIMEOUT = 60


class NowError(Exception):
    def __init__(self, message, fix=''):
        super().__init__(message)
        self.message, self.fix = message, fix


def run(argv, *, check=True, timeout=TIMEOUT):
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                              stdin=subprocess.DEVNULL)
    except FileNotFoundError as exc:
        raise NowError(f"required command '{argv[0]}' is not on PATH",
                       f'install {argv[0]} and retry') from exc
    except subprocess.TimeoutExpired as exc:
        raise NowError(f"'{argv[0]}' did not finish within {timeout}s",
                       'check the network and GitHub status, then retry') from exc
    if check and proc.returncode:
        detail = (proc.stderr or proc.stdout).strip().splitlines()
        raise NowError(f"{' '.join(argv[:3])} failed: {detail[-1] if detail else f'exit {proc.returncode}'}")
    return proc


def gh_json(*args):
    return json.loads(run(['gh', *args]).stdout or 'null')


def current_repo():
    url = run(['git', 'remote', 'get-url', 'origin']).stdout.strip()
    match = re.search(r'github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$', url)
    if not match:
        raise NowError('origin is not a GitHub repository', 'pass --repo OWNER/NAME')
    return f'{match[1]}/{match[2]}'


def delivery_branch(repo, number):
    """Orbi's stable delivery branch: the one name its takeover recognizes."""
    return f"orbi/{repo.replace('/', '-')}-issue-{number}"


def labels_of(issue):
    return {label['name'] for label in issue.get('labels') or []}


def open_blockers(issue):
    nodes = (issue.get('blockedBy') or {}).get('nodes') or []
    # A blocker whose state is missing is treated as open: fail closed.
    return [node.get('number') for node in nodes if node.get('state', 'OPEN') != 'CLOSED']


def remote_branch_exists(repo, branch):
    proc = run(['git', 'ls-remote', '--heads', f'https://github.com/{repo}.git', branch])
    return bool(proc.stdout.strip())


def ineligible(issue):
    """Why this session must not claim the issue, or '' when it may."""
    if issue.get('state') != 'OPEN':
        return 'issue is not open'
    labels = labels_of(issue)
    if READY not in labels:
        return f'issue is not {READY}'
    if held := sorted(labels & NOT_CLAIMABLE):
        return 'issue carries ' + ', '.join(held)
    if blockers := open_blockers(issue):
        return 'blocked by open issue ' + ', '.join(f'#{n}' for n in blockers)
    return ''


FIELDS = 'number,title,url,state,labels,blockedBy,createdAt'


def read_issue(repo, number):
    return gh_json('issue', 'view', str(number), '--repo', repo, '--json', FIELDS + ',body,comments')


def ready_issues(repo):
    issues = gh_json('issue', 'list', '--repo', repo, '--state', 'open', '--label', READY,
                     '--limit', '200', '--json', FIELDS)
    # Orbi's pickup order: p0, then bug, then the rest; oldest first in each.
    def rank(issue):
        labels = labels_of(issue)
        return (0 if 'p0' in labels else 1 if 'bug' in labels else 2, issue['createdAt'], issue['number'])
    return sorted(issues, key=rank)


def recent_orbi_start(issue, now):
    for comment in issue.get('comments') or []:
        created = datetime.fromisoformat(comment['createdAt'].replace('Z', '+00:00'))
        if ORBI_STARTED in (comment.get('body') or '') and now - created < RACE_WINDOW:
            return comment['createdAt']
    return None


def base_branch(repo):
    return gh_json('repo', 'view', repo, '--json', 'defaultBranchRef')['defaultBranchRef']['name']


def summary(repo, issue, **extra):
    return {'repo': repo, 'issue': issue['number'], 'title': issue['title'], 'url': issue['url'],
            'branch': delivery_branch(repo, issue['number']), **extra}


def pick(repo, args):
    skipped = []
    tried = set(getattr(args, 'skip', None) or ())
    for issue in ready_issues(repo):
        # Issues this run already released: a loop must not pick them again.
        reason = 'skipped by this run' if issue['number'] in tried else ineligible(issue)
        if not reason and remote_branch_exists(repo, delivery_branch(repo, issue['number'])):
            reason = 'delivery branch already exists'
        if reason:
            skipped.append({'issue': issue['number'], 'reason': reason})
            continue
        return {'status': 'ready', **summary(repo, issue), 'skipped': skipped}
    return {'status': 'empty', 'repo': repo, 'skipped': skipped,
            'next_action': f'no claimable {READY} issue; nothing to do now'}


def claim(repo, args):
    issue = read_issue(repo, args.number)
    if reason := ineligible(issue):
        raise NowError(f'#{args.number}: {reason}; not claimed',
                       'pick another issue with `/orbi now`, or use /unblock for held work')
    branch = delivery_branch(repo, args.number)
    if remote_branch_exists(repo, branch):
        raise NowError(f'#{args.number}: {branch} already exists; Orbi or another session may own it',
                       'inspect the branch and its PR; do not start a second implementation')
    now = datetime.now(timezone.utc)
    if started := recent_orbi_start(issue, now):
        raise NowError(f'#{args.number}: an Orbi worker started it at {started}; not claimed',
                       'let Orbi finish, or pick another issue')
    run(['gh', 'issue', 'edit', str(args.number), '--repo', repo,
         '--add-label', IN_PROGRESS, '--remove-label', READY])
    marker = f'<!-- orbi:run={secrets.token_hex(4)} -->'
    run(['gh', 'issue', 'comment', str(args.number), '--repo', repo, '--body',
         f'{CLAIM_MARKER}\n{marker}\nClaimed by an interactive session with `/orbi now`. '
         f'The work happens on `{branch}`. When its PR is open, the session puts `{READY}` back '
         'and Orbi reviews and merges that PR. If this session stops without a PR, '
         f'replace `{IN_PROGRESS}` with `{READY}` to give the issue back to Orbi.'])
    after = read_issue(repo, args.number)
    labels = labels_of(after)
    # Orbi may have claimed in the same moment: its started comment wins.
    if started := recent_orbi_start(after, now - timedelta(seconds=1)):
        return {'status': 'conflict', **summary(repo, after), 'orbi_started': started,
                'next_action': 'an Orbi worker claimed it at the same time; do not implement it'}
    if IN_PROGRESS not in labels or READY in labels:
        raise NowError(f'#{args.number}: claim labels did not read back ({", ".join(sorted(labels))})',
                       'inspect the issue labels before doing any work')
    return {'status': 'claimed', **summary(repo, after), 'base': base_branch(repo),
            'pr_body_must_include': [f'Fixes #{args.number}', marker],
            'issue_body': after.get('body') or ''}


def require_session_claim(repo, issue):
    labels = labels_of(issue)
    if issue.get('state') != 'OPEN':
        raise NowError(f"#{issue['number']}: issue is not open")
    if IN_PROGRESS not in labels:
        raise NowError(f"#{issue['number']}: issue is not {IN_PROGRESS}; nothing to hand back")
    if not any(CLAIM_MARKER in (c.get('body') or '') for c in issue.get('comments') or []):
        raise NowError(f"#{issue['number']}: no `/orbi now` claim on this issue; Orbi may own it",
                       'leave the labels alone')


def give_back(repo, number, marker, text):
    run(['gh', 'issue', 'edit', str(number), '--repo', repo,
         '--add-label', READY, '--remove-label', IN_PROGRESS])
    run(['gh', 'issue', 'comment', str(number), '--repo', repo, '--body', f'{marker}\n{text}'])
    labels = labels_of(read_issue(repo, number))
    if READY not in labels or IN_PROGRESS in labels:
        raise NowError(f'#{number}: labels did not read back ({", ".join(sorted(labels))})',
                       'inspect the issue labels')


def local_checkouts(branch):
    """Local worktrees that have `branch` checked out. Orbi's deployment may
    share this repository's Git directory, and Git refuses to create Orbi's own
    worktree on a branch another worktree holds."""
    proc = run(['git', 'worktree', 'list', '--porcelain'], check=False)
    if proc.returncode:
        return []  # not inside a checkout of this repository: nothing shared
    paths, path = [], None
    for line in proc.stdout.splitlines():
        if line.startswith('worktree '):
            path = line[len('worktree '):]
        elif line == f'branch refs/heads/{branch}':
            paths.append(path)
    return paths


def handoff(repo, args):
    issue = read_issue(repo, args.number)
    require_session_claim(repo, issue)
    branch = delivery_branch(repo, args.number)
    if held := local_checkouts(branch):
        raise NowError(f'#{args.number}: {branch} is checked out in {", ".join(held)}; '
                       'Orbi cannot create its worktree on it',
                       f'in that worktree run `git branch -m orbi-now-{args.number}`, or remove the '
                       'worktree after pushing, then retry handoff')
    prs = open_prs(repo, branch)
    if len(prs) != 1:
        raise NowError(f'#{args.number}: expected one open PR from {branch}, found {len(prs)}',
                       f'push the work to {branch} and open one PR that says "Fixes #{args.number}"')
    pr = prs[0]
    known = {m for c in issue.get('comments') or [] for m in RUN_MARKER.findall(c.get('body') or '')}
    body = pr.get('body') or ''
    missing = [] if re.search(rf'Fixes #?{args.number}(?!\d)', body) else [f'Fixes #{args.number}']
    if not known & set(RUN_MARKER.findall(body)):
        missing.append('a run marker from the claim comment' if known else 'a run marker')
    if missing:
        hint = f'<!-- orbi:run={sorted(known)[0]} -->' if known else 'the claim comment marker'
        raise NowError(f"#{args.number}: PR {pr['url']} body lacks {' and '.join(missing)}; "
                       "Orbi's takeover rejects it",
                       f'add `Fixes #{args.number}` and {hint} to the PR body, then retry handoff')
    give_back(repo, args.number, HANDOFF_MARKER,
              f"PR {pr['url']} is open from `{branch}`. Handed to Orbi: its next tick reviews, "
              'fixes and merges this PR under the normal gates.')
    return {'status': 'handed_off', **summary(repo, issue), 'pr': pr['url'],
            'next_action': 'Orbi adopts the PR on its next tick; use `/orbi status` to see pickup'}


def open_prs(repo, branch):
    """Open PRs from `branch`, read through REST (GraphQL can refuse under load)."""
    owner = repo.split('/')[0]
    rows = gh_json('api', f'repos/{repo}/pulls?state=open&per_page=100&head={owner}:{branch}')
    return [{'number': row['number'], 'url': row['html_url'], 'body': row.get('body') or ''}
            for row in rows or [] if (row.get('head') or {}).get('ref') == branch]


def claim_marker(issue):
    """The run marker of this session's claim comment."""
    for comment in reversed(issue.get('comments') or []):
        body = comment.get('body') or ''
        if CLAIM_MARKER in body and (found := RUN_MARKER.search(body)):
            return found[0]
    raise NowError(f"#{issue['number']}: the claim comment has no run marker",
                   'add `<!-- orbi:run=<8 hex> -->` to the claim comment and the PR body, then use handoff')


def with_required_lines(text, required):
    """Put Orbi's required lines above a trailing attribution line (one that
    starts with 🤖), so the attribution still ends the PR body."""
    if not required:
        return text
    lines = text.rstrip().split('\n')
    footer = []
    if lines and lines[-1].startswith('🤖'):
        footer = [lines.pop()]
        while lines and not lines[-1].strip():
            lines.pop()
    parts = ['\n'.join(lines).strip(), '\n'.join(required), '\n'.join(footer)]
    return '\n\n'.join(part for part in parts if part)


def publish(repo, args):
    issue = read_issue(repo, args.number)
    require_session_claim(repo, issue)
    marker = claim_marker(issue)
    branch = delivery_branch(repo, args.number)
    if held := local_checkouts(branch):
        raise NowError(f'#{args.number}: {branch} is checked out in {", ".join(held)}',
                       f'work on a local branch such as orbi-now-{args.number}, then retry publish')
    try:
        text = open(args.body_file, encoding='utf-8').read().strip()
    except OSError as error:
        raise NowError(f'cannot read --body-file: {error}', 'write the PR description to a file first')
    body = with_required_lines(text, [line for line in (f'Fixes #{args.number}', marker) if line not in text])
    # Hooks stay on: the repository's pre-push check can take minutes.
    run(['git', 'push', '-u', 'origin', f'HEAD:refs/heads/{branch}'], timeout=900)
    prs = open_prs(repo, branch)
    if len(prs) > 1:
        raise NowError(f'#{args.number}: {len(prs)} open PRs from {branch}', 'close the extra PRs, then retry')
    if prs:
        if not all(line in prs[0]['body'] for line in (f'Fixes #{args.number}', marker)):
            run(['gh', 'api', '-X', 'PATCH', f"repos/{repo}/pulls/{prs[0]['number']}", '-f', f'body={body}'])
    else:
        run(['gh', 'api', '-X', 'POST', f'repos/{repo}/pulls', '-f', f"title={args.title or issue['title']}",
             '-f', f'head={branch}', '-f', f'base={base_branch(repo)}', '-f', f'body={body}'])
    return handoff(repo, args)


def release(repo, args):
    issue = read_issue(repo, args.number)
    require_session_claim(repo, issue)
    branch = delivery_branch(repo, args.number)
    pushed = remote_branch_exists(repo, branch)
    give_back(repo, args.number, RELEASE_MARKER,
              'Released by the `/orbi now` session without a PR; Orbi may claim it again.'
              + (f' `{branch}` was pushed, so Orbi continues from that branch.' if pushed else ''))
    return {'status': 'released', **summary(repo, issue), 'branch_pushed': pushed}


ACTIONS = {'pick': pick, 'claim': claim, 'publish': publish, 'handoff': handoff, 'release': release}


def main(argv=None):
    parser = argparse.ArgumentParser(prog='orbi_now.py', description=__doc__.split('\n\n')[0])
    parser.add_argument('--repo', help='OWNER/NAME; default: the origin of the current checkout')
    parser.add_argument('--json', action='store_true', help='print the receipt as JSON')
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('pick', help='show the issue Orbi would claim next (read-only)').add_argument(
        '--skip', type=lambda text: [int(n.lstrip('#')) for n in text.split(',') if n],
        default=[], help='comma-separated issue numbers to pass over, such as ones this run released')
    published = sub.add_parser('publish', help="push HEAD to N's delivery branch, open its PR and hand it off")
    published.add_argument('number', type=lambda text: int(text.lstrip('#')))
    published.add_argument('--body-file', required=True, help='the PR description; the required lines are added')
    published.add_argument('--title', help='PR title; default: the issue title')
    for name, text in (('claim', 'take issue N for this session'),
                       ('handoff', "hand N's open PR to Orbi for review and merge"),
                       ('release', 'give N back to Orbi without a PR')):
        sub.add_parser(name, help=text).add_argument(
            'number', type=lambda text: int(text.lstrip('#')))
    args = parser.parse_args(argv)
    try:
        repo = args.repo or current_repo()
        receipt = ACTIONS[args.action](repo, args)
        code = 0 if receipt['status'] != 'conflict' else 3
    except NowError as error:
        receipt, code = {'status': 'refused', 'error': error.message, 'fix': error.fix}, 2
    if args.json:
        print(json.dumps(receipt, indent=2))
    else:
        for key, value in receipt.items():
            if key == 'skipped':
                value = ', '.join(f"#{s['issue']} ({s['reason']})" for s in value) or 'none'
            if value != '':
                print(f'{key}={value}')
    return code


if __name__ == '__main__':
    sys.exit(main())
