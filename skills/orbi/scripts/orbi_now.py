#!/usr/bin/env python3
"""Claim one ready issue for this host session, then hand its PR to Orbi.

`/orbi now` lets an interactive session deliver an issue the way an Orbi
worker would, without a second implementation:

  pick [N]  preview issue N or show the issue Orbi would claim next (read-only)
  claim N   release a complete named plan if needed, then claim; use --from-queue for picks
  publish N push this checkout's HEAD to Orbi's branch for N, open its PR (with
            `Fixes #N` and the claim's run marker) and hand it off
  handoff N after the session opened a PR from Orbi's own branch for N,
            put ai-ready back so Orbi's next tick adopts the open PR and runs
            its independent review, CI fixes and merge
  release N give the issue back to Orbi without a PR

When no issue is ready, the session can repair a stalled Orbi PR instead:

  pick-pr [P]   preview PR P or show the stalled delivery PR to repair next (read-only)
  claim-pr P    hold PR P's issue for this session (ai-blocked + ai-in-progress)
  publish-pr N  push the repair on orbi-now-N to the PR branch, then hand the
                PR back to Orbi's review loop with ai-fix-needed
  release-pr N  give the PR back to Orbi unchanged, with its labels from before

Orbi's ready scans skip `ai-in-progress`, and its restart scan resumes only
runs whose worktree this deployment holds, so a session claim is left alone.
Every Orbi scan (ready, restart and opened-PR resume) skips `ai-blocked`, so a
PR claim holds the issue with it: Orbi keeps its own worktree of an open
delivery, so `ai-in-progress` alone would let its restart scan resume the PR.
A fresh Orbi claim that finds an open PR on `orbi/<owner>-<repo>-issue-<N>`
skips its own implementation and reviews that PR. Labels and comments on
GitHub are the only state; this helper keeps no local record.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import orbi_policy
finally:
    sys.path.pop(0)

READY = orbi_policy.DEFAULT_QUEUE
IN_PROGRESS = 'ai-in-progress'
BLOCKED = 'ai-blocked'
FIX_NEEDED = 'ai-fix-needed'
PR_OPENED = 'ai-pr-opened'
# The opened-PR states a session may repair, in repair order.
REPAIRABLE = (BLOCKED, FIX_NEEDED, PR_OPENED)
# States in which the PR's issue is not the session's to repair.
NOT_REPAIRABLE = orbi_policy.HOLDS | {IN_PROGRESS, 'ai-merged', 'ai-awaiting-merge', 'ai-epic', 'ai-human-review'}
# Delivery states and task types an interactive session must not take:
# Orbi owns them, a human holds them, or they are not code deliveries.
PLANNING = orbi_policy.PLANNING
ABSOLUTE = orbi_policy.ACTIVE | orbi_policy.TERMINAL | orbi_policy.ABSOLUTE_HOLDS | orbi_policy.SPECIAL
NOT_CLAIMABLE = ABSOLUTE | {PLANNING}
CLAIM_MARKER = '<!-- kit:orbi-now claimed -->'
HANDOFF_MARKER = '<!-- kit:orbi-now handed-off -->'
RELEASE_MARKER = '<!-- kit:orbi-now released -->'
# Posted when Orbi claimed the issue in the same moment: the session's claim is void.
WITHDRAWN_MARKER = '<!-- kit:orbi-now withdrawn -->'
PR_CLAIM_MARKER = '<!-- kit:orbi-now pr-claimed -->'
PR_HANDOFF_MARKER = '<!-- kit:orbi-now pr-handed-off -->'
PR_RELEASE_MARKER = '<!-- kit:orbi-now pr-released -->'
PRIOR_LABELS = re.compile(r'<!-- kit:orbi-now prior-labels=([a-z0-9,-]*) -->')
# Orbi re-checks a `waiting` base-red block every tick and requeues it itself.
BASE_RED_WAITING = re.compile(r'orbi:base-ci-red:v1 \{[^>]*"state":"waiting"')
FAILED_CHECK = frozenset({'FAILURE', 'ERROR', 'CANCELLED', 'TIMED_OUT', 'ACTION_REQUIRED', 'STARTUP_FAILURE'})
# Orbi routes an issue with this body marker to a contributor's PR (delivery_scene.py).
EXTERNAL_PR = re.compile(r'<!--\s*orbi:external-pr:(\d+)\s*-->')
ORBI_STARTED = 'orbi:comment=started'
# Orbi accepts a PR only if its body carries a run marker that a trusted comment
# on the issue also carries, and says `Fixes #N` (pr_verification.py).
RUN_MARKER = re.compile(r'<!-- orbi:run=([0-9a-f]{8}) -->')
# An Orbi started comment this recent means a worker may be on the issue.
RACE_WINDOW = timedelta(minutes=30)
TIMEOUT = 60


class NowError(Exception):
    def __init__(self, message, fix='', *, code=None):
        super().__init__(message)
        self.message, self.fix, self.code = message, fix, code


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


def lifecycle_helper():
    """orbi_control.py, the `/orbi` lifecycle helper: one deployment search for both."""
    path = Path(__file__).with_name('orbi_control.py')
    spec = importlib.util.spec_from_file_location('kit_orbi_now_control', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
        del sys.modules[spec.name]
    return module


def canonical_checkout(repo):
    """The main checkout of the current repository when its origin is `repo`, else None."""
    try:
        if current_repo().casefold() != repo.casefold():
            return None
        listing = run(['git', 'worktree', 'list', '--porcelain']).stdout
    except NowError:
        return None
    return next((Path(line[len('worktree '):]) for line in listing.splitlines()
                 if line.startswith('worktree ')), None)


def find_deployment(repo, path=None):
    """The deployment `/orbi status` binds for `repo`: --config, the checkout's
    orbi.toml, installed configs and configs named by installed units."""
    control = lifecycle_helper()
    ctx = control.Context(noninteractive=True, stderr=sys.stderr)
    # Without a local checkout there is no repository-root config to read.
    checkout = canonical_checkout(repo) or Path(os.devnull)
    try:
        deployments = control.load_deployments(ctx, checkout, path, repo_full=repo)
    except control.ControlError as error:
        raise NowError(error.message, error.fix or 'fix the config or pass --config PATH') from error
    matching = [item for item in deployments
                if any(str(name).casefold() == repo.casefold() for name in item.source_repos)]
    if path:
        explicit = Path(path).expanduser().resolve()
        matching = [item for item in matching if item.config_path == explicit]
        if not matching:
            raise NowError(f'{explicit} does not serve {repo}', 'pass the config whose source_repos names it')
    if len(matching) > 1:
        raise NowError(f'{len(matching)} Orbi deployments serve {repo}: '
                       + ', '.join(str(item.config_path) for item in matching),
                       'pass --config PATH for the one to follow')
    return matching[0] if matching else None


def deployment_config(repo, path=None):
    """Use the deployment `/orbi status` binds for base branch and milestone defaults.

    The queue label comes only from repository policy, never the host config.
    """
    deployment = find_deployment(repo, path)
    data = {}
    if deployment:
        data = dict(deployment.data)
        data.setdefault('base_branch', 'main')  # Orbi's default when the config omits it

    def read(path):
        proc = run(['gh', 'api', '-H', 'Accept: application/vnd.github.raw+json',
                    f'repos/{repo}/contents/{path}'], check=False)
        if not proc.returncode:
            return proc.stdout
        if re.search(r'\(HTTP 404\)\s*$', proc.stderr or ''):
            return None
        raise NowError(f'cannot read {repo}/{path}: {(proc.stderr or "").strip()[-200:]}',
                       'check gh authentication and the API budget, then retry')
    try:
        policy = orbi_policy.resolve(repo, read, data)
    except ValueError as error:
        raise NowError(f'invalid policy for {repo}: {error}', 'fix the repository policy file') from error
    return {'config': str(deployment.config_path) if deployment else None,
            'base': policy['base_branch'], 'milestone': policy['active_milestone'],
            'label': policy['dispatch_label']}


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


def ineligible(issue, *, named=False):
    """Why this session must not claim the issue, or '' when it may."""
    if issue.get('state') != 'OPEN':
        return 'issue is not open'
    labels = labels_of(issue)
    if held := sorted(labels & ABSOLUTE):
        return 'issue carries ' + ', '.join(held)
    if PLANNING in labels:
        if not named:
            return f"only an explicit /orbi now #{issue.get('number', 'N')} may release {PLANNING}"
    elif ready_label() not in labels:
        return f'issue is not {ready_label()}'
    if issue.get('assignees'):
        return 'issue has an assignee'
    if (milestone := SETTINGS.get('milestone')) and (issue.get('milestone') or {}).get('title') != milestone:
        return f'issue is outside the active milestone {milestone!r}'
    if blockers := open_blockers(issue):
        return 'blocked by open issue ' + ', '.join(f'#{n}' for n in blockers)
    if found := EXTERNAL_PR.search(issue.get('body') or ''):
        return f'Orbi routes it to external PR #{found[1]}'
    return ''


FIELDS = 'number,title,url,state,labels,blockedBy,createdAt,milestone,body,assignees'


def read_issue(repo, number, *, linked_prs=False):
    fields = FIELDS + ',comments' + (',closedByPullRequestsReferences' if linked_prs else '')
    issue = gh_json('issue', 'view', str(number), '--repo', repo, '--json', fields)
    if issue['url'].casefold() != f'https://github.com/{repo}/issues/{number}'.casefold():
        raise NowError(f'#{number} resolved to {issue["url"]}', 'verify the repository and issue number')
    return issue


def ready_issues(repo):
    scope = ['--milestone', SETTINGS['milestone']] if SETTINGS.get('milestone') else []
    seen = set()
    for priority in (*orbi_policy.READY_PRIORITIES, None):
        extra = ['--label', priority] if priority else []
        for limit in (200, 400, 800, 1000):
            issues = gh_json('issue', 'list', '--repo', repo, '--state', 'open', '--label', ready_label(),
                             *scope, *extra, '--search', 'sort:created-asc', '--limit', str(limit), '--json', FIELDS)
            for issue in sorted(issues, key=lambda row: (row['createdAt'], row['number'])):
                if issue['number'] in seen or (priority and priority not in labels_of(issue)):
                    continue
                seen.add(issue['number'])
                yield issue
            if len(issues) < limit:
                break
        else:
            raise NowError('queue scan reached the 1000-result search limit',
                           'inspect remaining work or name an issue explicitly')


def recent_orbi_start(issue, now):
    for comment in issue.get('comments') or []:
        created = datetime.fromisoformat(comment['createdAt'].replace('Z', '+00:00'))
        if ORBI_STARTED in (comment.get('body') or '') and now - created < RACE_WINDOW:
            return comment['createdAt']
    return None


# Filled from the deployment config in main(); empty means GitHub's defaults.
SETTINGS = {}


def ready_label():
    """Orbi's queue label for this repository (`dispatch_label`, default ai-ready)."""
    return SETTINGS.get('label') or READY


def base_branch(repo):
    if SETTINGS.get('base'):
        return SETTINGS['base']
    return gh_json('repo', 'view', repo, '--json', 'defaultBranchRef')['defaultBranchRef']['name']


def summary(repo, issue, **extra):
    return {'repo': repo, 'issue': issue['number'], 'title': issue['title'], 'url': issue['url'],
            'branch': delivery_branch(repo, issue['number']), **extra}


def pick(repo, args):
    if args.number is not None:
        issue, _, promotion = check_issue(repo, args.number)
        preview = {'status': 'ready', **summary(repo, issue), 'skipped': []}
        if promotion:
            preview.update(promotion=promotion, next_action=f'would release {PLANNING} and claim #{args.number}')
        return preview
    skipped = []
    tried = set(getattr(args, 'skip', None) or ())
    for issue in ready_issues(repo):
        # Issues this run already released: a loop must not pick them again.
        reason = 'skipped by this run' if issue['number'] in tried else ineligible(issue)
        if not reason and remote_branch_exists(repo, delivery_branch(repo, issue['number'])):
            reason = 'delivery branch already exists'
        if not reason:
            issue = read_issue(repo, issue['number'])
            reason = issue_hold(issue)
        if reason:
            skipped.append({'issue': issue['number'], 'reason': reason})
            continue
        return {'status': 'ready', **summary(repo, issue), 'skipped': skipped}
    return {'status': 'empty', 'repo': repo, 'skipped': skipped,
            'next_action': f'no claimable {ready_label()} issue; run the unblock pass, then pick-pr; '
                           f'only an explicit /orbi now #N may release {PLANNING}'}


def issue_hold(issue, *, named=False):
    if reason := ineligible(issue, named=named):
        return reason
    if started := recent_orbi_start(issue, datetime.now(timezone.utc)):
        return f'an Orbi worker started it at {started}'
    return ''


def observable_acceptance(text):
    """Check each list item or WHEN/THEN scenario, not just the first result."""
    criteria = re.split(r'(?m)^[ \t]*(?:[-*+]|\d+[.)])[ \t]+|(?<=[.!?])\s+(?=when\b)', text.casefold())
    for criterion in criteria:
        text = ' '.join(criterion.split())
        if not text:
            continue
        scenario = re.search(r'\bwhen\b(.*?)\bthen\b(.*)', text)
        if scenario:
            condition, result = scenario.groups()
            if not re.search(r'\w', condition) or not re.search(r'\w', result):
                return False
            if re.search(r'\b(?:works(?: as expected)?|should work|looks good|is done|is better)\W*$', result):
                return False
        elif not re.search(r'\b(?:prints?|returns?|displays?|shows?|reports?|exits?|asserts?|proves?|verifies)\s+\W*\w'
                           r'|\b(?:tests?|checks?) (?:pass|passes)\b'
                           r'|(?:\bat (?:most|least)\b|\bexactly\b|[<>=]=?)\s*\d', text):
            return False
    return True


def check_contract(issue):
    """Check the Kit publisher's level-two sections on the live planning issue."""
    body = issue.get('body') or ''
    visible = re.sub(r'<!--.*?-->', '', body, flags=re.S)
    # A fenced example can supply content (e.g. Verification), not section headings.
    visible = re.sub(r'(?ms)^ {0,3}(`{3,}|~{3,})[^\n]*\n(.*?)(?:^ {0,3}\1[ \t]*\r?$|\Z)',
                     lambda match: 'code' if match[2].strip() else '', visible)
    parts = re.split(r'(?m)^ {0,3}##[ \t]+(.*)$', visible)
    sections = {heading.strip().casefold(): text.strip() for heading, text in zip(parts[1::2], parts[2::2])}
    required = ('Outcome', 'Scope', 'Exclusions', 'Acceptance', 'Verification', 'Sources')
    problems = [name for name in required if not re.search(r'\w', sections.get(name.casefold(), ''))]
    acceptance = sections.get('acceptance', '')
    if 'Acceptance' not in problems and not observable_acceptance(acceptance):
        problems.append('Acceptance (give an observable WHEN/THEN result or test evidence)')
    for name, pattern in (('Pending', r'^ {0,3}#{1,6}[ \t]+[*_]*pending\b'),
                          ('TBD', r'\btbd\b'),
                          ('Open questions', r'^[ \t#*_>-]*open questions?\b|^[ \t]*(?:[-*+]|\d+[.)])\s+.+\?\s*$'),
                          ('needs decision', r'\bneeds\s+(?:a\s+)?decision\b')):
        if re.search(pattern, body, re.I | re.M):
            problems.append(name)
    if problems:
        number = issue['number']
        raise NowError(f"#{number}: incomplete contract: {', '.join(problems)}",
                       f'/kit:plan-with-me #{number}', code='contract_incomplete')


def check_issue(repo, number, *, named=True):
    issue = read_issue(repo, number, linked_prs=named)
    if reason := issue_hold(issue, named=named):
        raise NowError(f'#{number}: {reason}; not claimed',
                       'leave active work to its owner, or use /unblock for held work')
    branch = delivery_branch(repo, number)
    if remote_branch_exists(repo, branch):
        raise NowError(f'#{number}: {branch} already exists; Orbi or another session may own it',
                       'inspect the branch and its PR; do not start a second implementation')
    promotion = None
    if PLANNING in labels_of(issue):
        # gh returns at most 50 blockedBy nodes and only open closing PRs.
        deps = issue.get('blockedBy') or {}
        if not isinstance(deps.get('nodes'), list) or deps.get('totalCount') != len(deps['nodes']):
            raise NowError(f'#{number}: incomplete native blockers list', 'verify all dependencies before claiming')
        if not all(isinstance(issue.get(key), list) for key in ('assignees', 'comments', 'closedByPullRequestsReferences')):
            raise NowError(f'#{number}: incomplete ownership data', 'verify issue owners and open PRs before claiming')
        if prs := issue['closedByPullRequestsReferences'] or open_prs(repo, branch):
            raise NowError(f"#{number}: delivery PR #{prs[0]['number']} already exists", 'inspect the open PR')
        check_contract(issue)
        promotion = {'from': PLANNING, 'to': ready_label()}
    return issue, branch, promotion


def claim(repo, args):
    issue, branch, promotion = check_issue(repo, args.number, named=not args.from_queue)
    if promotion:
        run(['gh', 'issue', 'edit', str(args.number), '--repo', repo,
             '--add-label', ready_label(), '--remove-label', PLANNING])
        run(['gh', 'issue', 'comment', str(args.number), '--repo', repo, '--body',
             f'Explicit `/orbi now #{args.number}` request: released `{PLANNING}` to `{ready_label()}`.'])
        # A worker can take the newly ready issue before this session claims it.
        ready, _, _ = check_issue(repo, args.number, named=False)
        if ready.get('body') != issue.get('body'):
            raise NowError(f'#{args.number}: contract changed during promotion', 'inspect the issue before claiming')
    now = datetime.now(timezone.utc)
    run(['gh', 'issue', 'edit', str(args.number), '--repo', repo,
         '--add-label', IN_PROGRESS, '--remove-label', ready_label()])
    marker = f'<!-- orbi:run={secrets.token_hex(4)} -->'
    run(['gh', 'issue', 'comment', str(args.number), '--repo', repo, '--body',
         f'{CLAIM_MARKER}\n{marker}\nClaimed by an interactive session with `/orbi now`. '
         f'The work happens on `{branch}`. When its PR is open, the session puts `{ready_label()}` back '
         'and Orbi reviews and merges that PR. If this session stops without a PR, '
         f'replace `{IN_PROGRESS}` with `{ready_label()}` to give the issue back to Orbi.'])
    after = read_issue(repo, args.number)
    labels = labels_of(after)
    # Orbi may have claimed in the same moment: its started comment wins.
    if started := recent_orbi_start(after, now - timedelta(seconds=1)):
        # Void this session's claim so a later release or handoff cannot undo Orbi's.
        run(['gh', 'issue', 'comment', str(args.number), '--repo', repo, '--body',
             f'{WITHDRAWN_MARKER}\nThe `/orbi now` claim above is withdrawn: an Orbi worker '
             f'started this issue at {started}. Orbi owns it; this session leaves its labels alone.'])
        return {'status': 'conflict', **summary(repo, after), 'orbi_started': started,
                'next_action': 'an Orbi worker claimed it at the same time; do not implement or release it'}
    if (labels & (NOT_CLAIMABLE - {IN_PROGRESS}) or after.get('assignees')
            or after.get('state') != 'OPEN' or open_blockers(after)):
        raise NowError(f'#{args.number}: eligibility changed during claim', 'inspect the issue before doing work')
    if IN_PROGRESS not in labels or ready_label() in labels:
        raise NowError(f'#{args.number}: claim labels did not read back ({", ".join(sorted(labels))})',
                       'inspect the issue labels before doing any work')
    return {'status': 'claimed', **summary(repo, after), 'base': base_branch(repo),
            **({'promotion': promotion} if promotion else {}),
            'pr_body_must_include': [f'Fixes #{args.number}', marker],
            'issue_body': after.get('body') or ''}


def require_session_claim(repo, issue, marker=CLAIM_MARKER):
    """The issue's newest `/orbi now` claim is a `marker` claim and Orbi has not
    started the issue since. Returns that claim comment."""
    labels = labels_of(issue)
    if issue.get('state') != 'OPEN':
        raise NowError(f"#{issue['number']}: issue is not open")
    if issue.get('assignees') or labels & (orbi_policy.HOLDS | {'ai-merged', 'ai-epic'}):
        raise NowError(f"#{issue['number']}: held or completed issue", 'leave the labels alone')
    if IN_PROGRESS not in labels:
        raise NowError(f"#{issue['number']}: issue is not {IN_PROGRESS}; nothing to hand back")
    bodies = [c.get('body') or '' for c in issue.get('comments') or []]
    claims = [i for i, body in enumerate(bodies) if CLAIM_MARKER in body or PR_CLAIM_MARKER in body]
    if not claims or marker not in bodies[claims[-1]]:
        kind = 'PR claim' if marker == PR_CLAIM_MARKER else 'claim'
        raise NowError(f"#{issue['number']}: no `/orbi now` {kind} on this issue; Orbi may own it",
                       'leave the labels alone')
    # A withdrawal or an Orbi start after the newest session claim means Orbi owns it now.
    later = bodies[claims[-1] + 1:]
    if any(WITHDRAWN_MARKER in body or ORBI_STARTED in body for body in later):
        raise NowError(f"#{issue['number']}: Orbi started this issue after the `/orbi now` claim; Orbi owns it",
                       'leave the labels alone and pick another issue')
    if marker == PR_CLAIM_MARKER:
        ended = (PR_RELEASE_MARKER, PR_HANDOFF_MARKER, RELEASE_MARKER, HANDOFF_MARKER)
        if any(token in body for body in later for token in ended):
            raise NowError(f"#{issue['number']}: the repair claim already ended", 'leave the labels alone')
        if waiting_on_red_base(later):
            raise NowError(f"#{issue['number']}: Orbi is waiting on a red base", 'leave the labels alone')
    return issue['comments'][claims[-1]]


def give_back(repo, number, marker, text):
    run(['gh', 'issue', 'edit', str(number), '--repo', repo,
         '--add-label', ready_label(), '--remove-label', IN_PROGRESS])
    run(['gh', 'issue', 'comment', str(number), '--repo', repo, '--body', f'{marker}\n{text}'])
    labels = labels_of(read_issue(repo, number))
    if ready_label() not in labels or IN_PROGRESS in labels:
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


def require_issue_checkout(repo, number):
    """Publish only the issue's own work: run from its `orbi-now-N` branch, in a
    checkout of `repo`, with commits the base branch does not have."""
    if current_repo().casefold() != repo.casefold():
        raise NowError(f'this checkout is not {repo}', 'run publish from the issue worktree of that repository')
    head = run(['git', 'rev-parse', '--abbrev-ref', 'HEAD']).stdout.strip()
    if head != f'orbi-now-{number}':
        raise NowError(f'the current branch is {head}, not orbi-now-{number}',
                       f'run publish from the worktree where #{number} was implemented')
    base = base_branch(repo)
    run(['git', 'fetch', '--quiet', 'origin', base], timeout=300)
    ahead = run(['git', 'rev-list', '--count', f'origin/{base}..HEAD']).stdout.strip()
    if ahead in ('', '0'):
        raise NowError(f'orbi-now-{number} has no commits beyond origin/{base}', 'commit the work, then retry publish')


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
    fixes = re.compile(rf'Fixes #?{args.number}(?!\d)')
    body = with_required_lines(text, ([] if fixes.search(text) else [f'Fixes #{args.number}'])
                               + ([] if marker in text else [marker]))
    require_issue_checkout(repo, args.number)
    # Hooks stay on: the repository's pre-push check can take minutes.
    run(['git', 'push', '-u', 'origin', f'HEAD:refs/heads/{branch}'], timeout=900)
    prs = open_prs(repo, branch)
    if len(prs) > 1:
        raise NowError(f'#{args.number}: {len(prs)} open PRs from {branch}', 'close the extra PRs, then retry')
    if prs:
        if not (fixes.search(prs[0]['body']) and marker in prs[0]['body']):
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


# --- Repair a stalled Orbi PR ------------------------------------------------

PR_FIELDS = 'number,title,url,state,isDraft,headRefName,mergeable,statusCheckRollup,createdAt'


def issue_of_branch(repo, ref):
    """The issue whose Orbi delivery branch is `ref`, else None."""
    prefix = f"orbi/{repo.replace('/', '-')}-issue-"
    if ref.startswith(prefix) and ref[len(prefix):].isdigit():
        return int(ref[len(prefix):])
    return None


def failed_checks(pr):
    return [check.get('name') or check.get('context') or 'check'
            for check in pr.get('statusCheckRollup') or []
            if (check.get('conclusion') or check.get('state') or '').upper() in FAILED_CHECK]


def waiting_on_red_base(bodies):
    latest = next((body for body in reversed(bodies) if 'orbi:' in body), '')
    return bool(BASE_RED_WAITING.search(latest))


def repair_reason(issue, pr, now, named=False):
    """(why the session may repair `pr`, '') or ('', why it may not)."""
    if issue.get('state') != 'OPEN':
        return '', 'issue is not open'
    labels = labels_of(issue)
    if issue.get('assignees'):
        return '', 'issue has an assignee'
    if held := sorted(labels & NOT_REPAIRABLE):
        return '', 'issue carries ' + ', '.join(held)
    states = [label for label in REPAIRABLE if label in labels]
    if not states:
        return '', 'issue is in none of the PR states Orbi stops in (' + ', '.join(REPAIRABLE) + ')'
    if pr.get('isDraft'):
        return '', 'PR is a draft'
    if recent_orbi_start(issue, now):
        return '', 'an Orbi worker started it in the last 30 minutes'
    bodies = [c.get('body') or '' for c in issue.get('comments') or []]
    if states[0] == BLOCKED and waiting_on_red_base(bodies):
        return '', 'blocked on a red base that Orbi re-checks itself; fix the base first'
    failing, conflict = failed_checks(pr), pr.get('mergeable') == 'CONFLICTING'
    if states[0] == PR_OPENED and not (failing or conflict or named):
        return '', 'Orbi is reviewing it and nothing is red'
    return '; '.join([states[0]] + (['failing ' + ', '.join(failing)] if failing else [])
                     + (['merge conflict'] if conflict else [])), ''


def pr_preview(repo, pr, number, reason, skipped):
    return {'status': 'ready', 'repo': repo, 'pr': pr['number'], 'url': pr['url'], 'title': pr['title'],
            'issue': number, 'branch': pr['headRefName'], 'reason': reason, 'skipped': skipped}


def pick_pr(repo, args):
    if args.number is not None:
        pr, issue, reason = check_pr(repo, args.number, named=True)
        return pr_preview(repo, pr, issue['number'], reason, [])
    issues = {}
    for label in REPAIRABLE:
        for item in gh_json('issue', 'list', '--repo', repo, '--state', 'open', '--label', label,
                            '--limit', '200', '--json', FIELDS):
            issues[item['number']] = item
    prs = gh_json('pr', 'list', '--repo', repo, '--state', 'open', '--limit', '200', '--json', PR_FIELDS)
    tried = set(getattr(args, 'skip', None) or ())
    now = datetime.now(timezone.utc)
    candidates, skipped = [], []
    for pr in prs or []:
        number = issue_of_branch(repo, pr.get('headRefName') or '')
        if number is None or number not in issues:
            continue
        _, why_not = repair_reason(issues[number], pr, now)
        if pr['number'] in tried:
            why_not = 'skipped by this run'
        if why_not:
            skipped.append({'pr': pr['number'], 'issue': number, 'reason': why_not})
            continue
        rank = min(REPAIRABLE.index(label) for label in labels_of(issues[number]) & set(REPAIRABLE))
        candidates.append((rank, pr['createdAt'], pr, number))
    # List responses omit comments. Check worker starts and red-base holds in priority order.
    for _, _, pr, number in sorted(candidates, key=lambda item: item[:2]):
        reason, why_not = repair_reason(read_issue(repo, number), pr, now)
        if not why_not:
            return pr_preview(repo, pr, number, reason, skipped)
        skipped.append({'pr': pr['number'], 'issue': number, 'reason': why_not})
    return {'status': 'empty', 'repo': repo, 'skipped': skipped,
            'next_action': 'no stalled Orbi PR to repair; nothing to do now'}


def check_pr(repo, target, named):
    pr = gh_json('pr', 'view', str(target), '--repo', repo, '--json', PR_FIELDS)
    if pr['url'].casefold() != f'https://github.com/{repo}/pull/{target}'.casefold():
        raise NowError(f'PR #{target} resolved to {pr["url"]}', 'verify the repository and PR number')
    if pr.get('state') != 'OPEN':
        raise NowError(f'PR #{target} is not open; not claimed', 'pick another PR with `pick-pr`')
    number = issue_of_branch(repo, pr.get('headRefName') or '')
    if number is None:
        raise NowError(f"PR #{target} is not on an Orbi delivery branch ({pr.get('headRefName')}); "
                       'not claimed', 'repair it as an ordinary PR, outside `/orbi now`')
    issue = read_issue(repo, number)
    now = datetime.now(timezone.utc)
    reason, why_not = repair_reason(issue, pr, now, named=named)
    if why_not:
        raise NowError(f'PR #{target} (issue #{number}): {why_not}; not claimed',
                       'leave it to Orbi, or use /unblock for held work')
    return pr, issue, reason


def claim_pr(repo, args):
    pr, issue, reason = check_pr(repo, args.number, args.named)
    number = issue['number']
    now = datetime.now(timezone.utc)
    prior = [label for label in REPAIRABLE if label in labels_of(issue)]
    removed = [label for label in prior if label != BLOCKED]
    edit = ['gh', 'issue', 'edit', str(number), '--repo', repo, '--add-label', IN_PROGRESS, '--add-label', BLOCKED]
    for label in removed:
        edit += ['--remove-label', label]
    run(edit)
    run(['gh', 'issue', 'comment', str(number), '--repo', repo, '--body',
         f"{PR_CLAIM_MARKER}\n<!-- kit:orbi-now prior-labels={','.join(prior)} -->\n"
         f"An interactive session took PR {pr['url']} with `/orbi now` to repair it ({reason}). "
         f"`{BLOCKED}` keeps Orbi's scans off the PR while the session works on `{pr['headRefName']}`; "
         f"the session then hands the PR back with `{FIX_NEEDED}` for Orbi's review and merge. "
         f"If interrupted, check the PR head, labels and claim. Run `release-pr {number}` only if no repair "
         "was pushed and this session still owns the claim. On drift or uncertainty, leave labels untouched."])
    after = read_issue(repo, number)
    if started := recent_orbi_start(after, now - timedelta(seconds=1)):
        run(['gh', 'issue', 'comment', str(number), '--repo', repo, '--body',
             f'{WITHDRAWN_MARKER}\nThe `/orbi now` PR claim above is withdrawn: an Orbi worker '
             f'started this issue at {started}. Orbi owns it; this session leaves its labels alone.'])
        return {'status': 'conflict', 'repo': repo, 'pr': pr['number'], 'url': pr['url'], 'issue': number,
                'orbi_started': started,
                'next_action': 'an Orbi worker took it at the same time; do not repair or release it'}
    labels = labels_of(after)
    if after.get('assignees') or labels & (NOT_REPAIRABLE - {IN_PROGRESS}):
        raise NowError(f'#{number}: eligibility changed during PR claim', 'inspect the issue before doing work')
    if not {IN_PROGRESS, BLOCKED} <= labels or labels & set(removed):
        raise NowError(f'#{number}: PR claim labels did not read back ({", ".join(sorted(labels))})',
                       'inspect the issue labels before doing any work')
    branch = pr['headRefName']
    return {'status': 'claimed', 'repo': repo, 'pr': pr['number'], 'url': pr['url'], 'title': pr['title'],
            'issue': number, 'branch': branch, 'reason': reason, 'prior_labels': prior,
            'base': base_branch(repo), 'issue_body': after.get('body') or '',
            'next_action': f'git fetch origin {branch} && git switch -c orbi-now-{number} origin/{branch}; '
                           f'repair, commit, then publish-pr {number}'}


def repair_claim(repo, number, expected=None):
    """Pin the claim within one command. Two successive claims can have identical text."""
    try:
        issue = read_issue(repo, number)
        if any(not isinstance(c.get('body'), str) for c in issue['comments']):
            raise NowError(f'#{number}: incomplete issue comments', 'inspect the issue and claim')
        comment = require_session_claim(repo, issue, PR_CLAIM_MARKER)
        labels = labels_of(issue)
    except (json.JSONDecodeError, KeyError, AttributeError, TypeError) as exc:
        raise NowError(f'#{number}: invalid issue readback', 'inspect the issue and claim') from exc
    if (issue.get('assignees') != [] or BLOCKED not in labels
            or labels & (NOT_REPAIRABLE - {IN_PROGRESS})):
        raise NowError(f'#{number}: repair ownership changed', 'leave the labels alone')
    identity = (comment.get('id'), comment['body'])
    if not identity[0] or (expected is not None and identity != expected):
        raise NowError(f'#{number}: cannot confirm the same PR claim', 'leave the labels alone')
    found = PRIOR_LABELS.search(comment['body'])
    prior = found[1].split(',') if found else []
    if not prior or not set(prior) <= set(REPAIRABLE):
        raise NowError(f'#{number}: cannot verify prior repair labels', 'inspect the claim before recovery')
    return identity, prior


def give_back_pr(repo, number, claim, add, marker, text):
    edit = ['gh', 'issue', 'edit', str(number), '--repo', repo, '--remove-label', IN_PROGRESS]
    for label in add:
        edit += ['--add-label', label]
    if BLOCKED not in add:
        edit += ['--remove-label', BLOCKED]
    repair_claim(repo, number, claim)
    run(edit)
    run(['gh', 'issue', 'comment', str(number), '--repo', repo, '--body', f'{marker}\n{text}'])
    labels = labels_of(read_issue(repo, number))
    if IN_PROGRESS in labels or not set(add) <= labels or (BLOCKED not in add and BLOCKED in labels):
        raise NowError(f'#{number}: labels did not read back ({", ".join(sorted(labels))})',
                       'inspect the issue labels')


def publish_pr(repo, args):
    claim, _ = repair_claim(repo, args.number)
    branch = delivery_branch(repo, args.number)
    prs = open_prs(repo, branch)
    if len(prs) != 1:
        raise NowError(f'#{args.number}: expected one open PR from {branch}, found {len(prs)}',
                       f'run release-pr {args.number}')
    try:
        note = open(args.body_file, encoding='utf-8').read().strip()
    except OSError as error:
        raise NowError(f'cannot read --body-file: {error}', 'write the repair note to a file first')
    if current_repo().casefold() != repo.casefold():
        raise NowError(f'this checkout is not {repo}', 'run publish-pr from the repair worktree')
    head = run(['git', 'rev-parse', '--abbrev-ref', 'HEAD']).stdout.strip()
    if head != f'orbi-now-{args.number}':
        raise NowError(f'the current branch is {head}, not orbi-now-{args.number}',
                       f"run publish-pr from the worktree where {prs[0]['url']} was repaired")
    run(['git', 'fetch', '--quiet', 'origin', branch], timeout=300)
    # Only a fast-forward of the PR head: never rewrite Orbi's branch.
    if run(['git', 'merge-base', '--is-ancestor', f'origin/{branch}', 'HEAD'], check=False).returncode:
        raise NowError(f'orbi-now-{args.number} does not contain origin/{branch}',
                       f'merge origin/{branch} into orbi-now-{args.number} (no rebase), then retry')
    ahead = run(['git', 'rev-list', '--count', f'origin/{branch}..HEAD']).stdout.strip()
    if ahead in ('', '0'):
        raise NowError(f'orbi-now-{args.number} has no commits beyond origin/{branch}',
                       'commit the repair, then retry publish-pr')
    repair_claim(repo, args.number, claim)
    # Hooks stay on, and no force: a remote that moved refuses the push.
    run(['git', 'push', 'origin', f'HEAD:refs/heads/{branch}'], timeout=900)
    try:
        give_back_pr(repo, args.number, claim, [FIX_NEEDED], PR_HANDOFF_MARKER,
                     f"The `/orbi now` session pushed a repair to {prs[0]['url']} and hands the PR back: "
                     f"Orbi's review loop reviews and merges it under the normal gates.\n\n{note}")
    except NowError as exc:
        raise NowError(f'#{args.number}: push succeeded but handback is unconfirmed. {exc.message}',
                       f"inspect {prs[0]['url']}, the issue labels and claim before recovery. "
                       "Do not repeat the push or override holds.") from exc
    return {'status': 'handed_off', 'repo': repo, 'issue': args.number, 'pr': prs[0]['url'], 'branch': branch,
            'next_action': 'Orbi resumes the PR on its next tick; use `/orbi status` to see pickup'}


def release_pr(repo, args):
    claim, prior = repair_claim(repo, args.number)
    give_back_pr(repo, args.number, claim, prior, PR_RELEASE_MARKER,
                 'Released by the `/orbi now` session without a repair; the PR is back in its earlier state: '
                 + ', '.join(f'`{label}`' for label in prior) + '.')
    return {'status': 'released', 'repo': repo, 'issue': args.number, 'labels': prior}


ACTIONS = {'pick': pick, 'claim': claim, 'publish': publish, 'handoff': handoff, 'release': release,
           'pick-pr': pick_pr, 'claim-pr': claim_pr, 'publish-pr': publish_pr, 'release-pr': release_pr}


def target_number(text, repo, kind):
    text = text.strip()
    if re.fullmatch(r'#?[1-9][0-9]{0,18}', text):
        return int(text.lstrip('#'))
    link = re.fullmatch(r'https://github[.]com/([^/\s]+/[^/\s]+)/(issues|pull)/([1-9][0-9]{0,18})(?:[/?#]\S*)?',
                        text, re.IGNORECASE)
    if link and link[1].casefold() == repo.casefold() and link[2].lower() == kind:
        return int(link[3])
    what = 'PR' if kind == 'pull' else 'issue'
    raise NowError(f'expected a positive {what} number or a {what} link for {repo}',
                   f'use 12, #12 or https://github.com/{repo}/{kind}/12')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='orbi_now.py', description=__doc__.split('\n\n')[0])
    parser.add_argument('--repo', help='OWNER/NAME; default: the origin of the current checkout')
    parser.add_argument('--json', action='store_true', help='print the receipt as JSON')
    parser.add_argument('--config', help='deployment config for base branch and active milestone')
    sub = parser.add_subparsers(dest='action', required=True)
    for name, kind in (('pick', 'issue'), ('pick-pr', 'PR')):
        picker = sub.add_parser(name, help=f'preview the next or a named {kind} (read-only)')
        selection = picker.add_mutually_exclusive_group()
        selection.add_argument('number', nargs='?', help=f'{kind} number or link')
        selection.add_argument('--skip', type=lambda text: [int(n.lstrip('#')) for n in text.split(',') if n],
                               default=[], help=f'comma-separated {kind} numbers to pass over')
    claimed = sub.add_parser('claim-pr', help="hold PR P's issue so this session can repair the PR")
    claimed.add_argument('number', help='PR number or link')
    claimed.add_argument('--named', action='store_true',
                         help='the user named this PR: allow it while Orbi reviews it with nothing red')
    repaired = sub.add_parser('publish-pr', help="push the repair to N's PR branch and hand the PR back")
    repaired.add_argument('number', help='issue number')
    repaired.add_argument('--body-file', required=True, help='the repair note for the hand-back comment')
    sub.add_parser('release-pr', help="give N's PR back to Orbi without a repair").add_argument(
        'number', help='issue number')
    published = sub.add_parser('publish', help="push HEAD to N's delivery branch, open its PR and hand it off")
    published.add_argument('number')
    published.add_argument('--body-file', required=True, help='the PR description; the required lines are added')
    published.add_argument('--title', help='PR title; default: the issue title')
    claim_issue = sub.add_parser('claim', help='take issue N for this session')
    claim_issue.add_argument('number', help='issue number or link')
    claim_issue.add_argument('--from-queue', action='store_true', help='require ready work; never release planning')
    for name, text in (('handoff', "hand N's open PR to Orbi for review and merge"),
                       ('release', 'give N back to Orbi without a PR')):
        sub.add_parser(name, help=text).add_argument('number', help='issue number or link')
    args = parser.parse_args(argv)
    try:
        repo = args.repo or current_repo()
        if args.number is not None:
            kind = 'pull' if args.action in ('pick-pr', 'claim-pr') else 'issues'
            args.number = target_number(args.number, repo, kind)
        SETTINGS.update(deployment_config(repo, args.config))
        receipt = ACTIONS[args.action](repo, args)
        code = 0 if receipt['status'] != 'conflict' else 3
    except NowError as error:
        receipt, code = {'status': 'refused', 'error': error.message, 'fix': error.fix}, 2
        if error.code:
            receipt['code'] = error.code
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
