"""`/orbi now` helper: claim, hand off and release with fake gh and git."""
import importlib.util
import json
import re
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / 'skills/orbi/scripts/orbi_now.py'
REPO = 'example/demo'
BRANCH = 'orbi/example-demo-issue-{}'

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, sys
state_path = os.environ['FAKE_STATE']
state = json.load(open(state_path))
args = sys.argv[1:]
state['calls'].append(args)
def save():
    json.dump(state, open(state_path, 'w'))
def issue(number):
    return next(i for i in state['issues'] if i['number'] == int(number))
if args[:2] == ['issue', 'list']:
    labels = {args[n + 1] for n, flag in enumerate(args) if flag == '--label'}
    rows = [i for i in state['issues'] if i['state'] == 'OPEN'
            and labels <= {l['name'] for l in i['labels']}]
    rows.sort(key=lambda row: row['createdAt'])
    if 'comments' not in args[args.index('--json') + 1].split(','):
        rows = [dict(item, comments=[]) for item in rows]
    print(json.dumps(rows[:int(args[args.index('--limit') + 1])]))
elif args[:2] == ['issue', 'view']:
    item = issue(args[2])
    item.setdefault('assignees', [])
    if state.get('view_changes'):
        change = state['view_changes'].pop(0)
        if change == 'fail':
            save()
            sys.exit('issue read failed')
        if change == 'incomplete':
            del item['assignees']
        if change == 'replace':
            item['comments'].append(dict(item['comments'][-1], id='new-claim'))
        if change == 'edit':
            item['comments'][-1]['body'] += ' changed'
        if change == 'pause':
            item['labels'].append({'name': 'ai-paused'})
    result = dict(item)
    if 'closedByPullRequestsReferences' in args[args.index('--json') + 1].split(','):
        result['closedByPullRequestsReferences'] = state.get('linked_prs', [])
    print(json.dumps(result))
elif args[:2] == ['issue', 'edit']:
    item = issue(args[2])
    names = [l['name'] for l in item['labels']]
    for flag, value in zip(args, args[1:]):
        if flag == '--add-label' and value not in names:
            names.append(value)
        if flag == '--remove-label' and value in names:
            names.remove(value)
    item['labels'] = [{'name': n} for n in names]
    if state.get('race_on_edit'):
        item['comments'].append({'body': '<!-- orbi:comment=started -->', 'createdAt': state['race_on_edit']})
elif args[:2] == ['issue', 'comment']:
    comments = issue(args[2])['comments']
    comments.append({'id': f'{args[2]}-{len(comments)}', 'body': args[args.index('--body') + 1],
                     'createdAt': '2026-11-29T00:00:00Z'})
elif args[0] == 'api' and '/contents/' in args[-1]:
    path = args[-1].split('/contents/', 1)[1]
    if state.get('policy_error'):
        save()
        sys.exit('gh: API rate limit exceeded (HTTP 403)')
    if path not in state.get('policies', {}):
        save()
        sys.exit('gh: Not Found (HTTP 404)')
    print(state['policies'][path])
elif args[0] == 'api' and '/pulls' in ' '.join(args):
    method = args[args.index('-X') + 1] if '-X' in args else 'GET'
    fields = dict(a.split('=', 1) for a in args[1:] if '=' in a and not a.startswith('repos/'))
    if method == 'GET':
        head = args[1].split('head=', 1)[1].split(':', 1)[1]
        print(json.dumps([{'number': p['number'], 'html_url': p['url'], 'body': p.get('body', ''),
                           'head': {'ref': p['headRefName']}} for p in state['prs'] if p['headRefName'] == head]))
    elif method == 'POST':
        number = 100 + len(state['prs'])
        state['prs'].append({'number': number, 'url': f'https://github.com/example/demo/pull/{number}',
                             'headRefName': fields['head'], 'body': fields['body'], 'title': fields['title']})
    else:
        number = int(args[args.index('-X') + 2].rsplit('/', 1)[1])
        next(p for p in state['prs'] if p['number'] == number)['body'] = fields['body']
elif args[:2] == ['pr', 'list']:
    print(json.dumps([p for p in state['prs'] if p.get('state', 'OPEN') == 'OPEN']))
elif args[:2] == ['pr', 'view']:
    print(json.dumps(next(p for p in state['prs'] if p['number'] == int(args[2]))))
elif args[:2] == ['repo', 'view']:
    print(json.dumps({'defaultBranchRef': {'name': 'main'}}))
else:
    sys.exit(f'unexpected gh {args}')
save()
'''

FAKE_GIT = r'''#!/usr/bin/env python3
import json, os, sys
state = json.load(open(os.environ['FAKE_STATE']))
args = sys.argv[1:]
if args[:3] == ['remote', 'get-url', 'origin']:
    print('git@github.com:example/demo.git')
elif args[:3] == ['worktree', 'list', '--porcelain']:
    for path, branch in state.get('worktrees', []):
        print(f'worktree {path}\nHEAD {"b" * 40}\nbranch refs/heads/{branch}\n')
elif args[0] == 'push':
    state['pushed'] = state.get('pushed', []) + [args[-1]]
    if state.get('during_push'):
        item = next(i for i in state['issues'] if i['number'] == 14)
        if state['during_push'] == 'pause':
            item['labels'].append({'name': 'ai-paused'})
        elif state['during_push'] == 'replace':
            item['comments'].append(dict(item['comments'][-1], id='new-claim'))
        elif state['during_push'] == 'fail':
            state['view_changes'] = ['fail']
        state['after_push'] = item
    json.dump(state, open(os.environ['FAKE_STATE'], 'w'))
elif args[:2] == ['ls-remote', '--heads']:
    if args[3] in state['branches']:
        print('a' * 40 + '\trefs/heads/' + args[3])
elif args[:3] == ['rev-parse', '--abbrev-ref', 'HEAD']:
    print(state.get('head', 'orbi-now-1'))
elif args[0] == 'fetch':
    pass
elif args[:2] == ['rev-list', '--count']:
    print(state.get('ahead', '2'))
elif args[:2] == ['merge-base', '--is-ancestor']:
    sys.exit(0 if state.get('contains', True) else 1)
else:
    sys.exit(f'unexpected git {args}')
'''


def issue(number, labels, created, blockers=(), comments=()):
    return {'number': number, 'title': f'Issue {number}', 'url': f'https://github.com/{REPO}/issues/{number}',
            'state': 'OPEN', 'labels': [{'name': name} for name in labels], 'createdAt': created,
            'blockedBy': {'nodes': [{'number': n, 'state': s} for n, s in blockers], 'totalCount': len(blockers)},
            'comments': list(comments)}


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    previous, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
        del sys.modules[name]
    return module


class HeldLabelTests(unittest.TestCase):
    def test_every_label_status_holds_is_one_orbi_now_will_not_claim(self):
        control = load('kit_test_orbi_control', ROOT / 'skills/orbi/scripts/orbi_control.py')
        now = load('kit_test_orbi_now', HELPER)
        # Orbi v0.7.90 labels.toml (c8546052) plus Kit's planning and human holds.
        candidates = {'ai-in-progress', 'ai-pr-opened', 'ai-fix-needed', 'ai-merged',
                      'ai-blocked', 'ai-awaiting-merge', 'ai-epic', 'ai-release',
                      'ai-content-only', 'ai-ops-only', 'ai-needs-detail',
                      'ai-planning', 'ai-paused', 'owner-task'}
        self.assertEqual(candidates, now.NOT_CLAIMABLE)
        empty = {'nodes': [], 'pageInfo': {'hasNextPage': False}}
        for label in candidates:
            with self.subTest(label=label):
                labels = {'nodes': [{'name': 'ai-ready'}, {'name': label}], 'pageInfo': {'hasNextPage': False}}
                held = control.pending_classification({
                    'number': 1, 'title': 't', 'url': 'u', 'labels': labels,
                    'assignees': empty, 'blockedBy': empty}, 'ai-ready')[0] != 'ready'
                issue = {'state': 'OPEN', 'labels': labels['nodes'], 'body': ''}
                self.assertTrue(held)
                self.assertIn(label, now.ineligible(issue))


class OrbiNowHarness(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        bin_dir = root / 'bin'
        bin_dir.mkdir()
        for name, text in (('gh', FAKE_GH), ('git', FAKE_GIT)):
            (bin_dir / name).write_text(text.replace('#!/usr/bin/env python3', f'#!{sys.executable}', 1))
            (bin_dir / name).chmod(0o755)
        self.state_path = root / 'state.json'
        # An empty data folder: the tests must not read this machine's Orbi deployments.
        (root / 'share').mkdir()
        (root / 'units').mkdir()
        self.env = {**os.environ, 'PATH': f'{bin_dir}:{os.environ["PATH"]}', 'FAKE_STATE': str(self.state_path),
                    'XDG_DATA_HOME': str(root / 'share'), 'ORBI_UNIT_DIR': str(root / 'units')}
        self.write({'issues': [
            issue(1, ['ai-ready'], '2026-01-01T00:00:00Z'),
            issue(2, ['ai-ready', 'bug'], '2026-01-03T00:00:00Z'),
            issue(3, ['ai-ready', 'ai-epic'], '2026-01-01T00:00:00Z'),
            issue(4, ['ai-ready'], '2026-01-01T00:00:00Z', blockers=[(9, 'OPEN')]),
            issue(5, ['ai-ready', 'p0'], '2026-01-05T00:00:00Z'),
        ], 'prs': [], 'branches': [], 'calls': []})

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, state):
        self.state_path.write_text(json.dumps(state))

    def state(self):
        return json.loads(self.state_path.read_text())

    def labels(self, number):
        return {l['name'] for l in next(i for i in self.state()['issues'] if i['number'] == number)['labels']}

    def run_helper(self, *args):
        proc = subprocess.run([sys.executable, '-B', str(HELPER), '--json', *args], env=self.env,
                              capture_output=True, text=True, timeout=60)
        return proc.returncode, json.loads(proc.stdout)

    def claim_marker(self, number):
        issue = next(i for i in self.state()['issues'] if i['number'] == number)
        return re.search(r'<!-- orbi:run=[0-9a-f]{8} -->', issue['comments'][-1]['body'])[0]

    def pr(self, number, body=None):
        if body is None:
            body = f'Summary.\n\nFixes #{number}\n{self.claim_marker(number)}'
        return {'number': 7, 'url': f'https://github.com/{REPO}/pull/7',
                'headRefName': BRANCH.format(number), 'body': body}

    def writes(self):
        return [c for c in self.state()['calls'] if c[:2] in (['issue', 'edit'], ['issue', 'comment'])]


class PlanningClaimTests(OrbiNowHarness):
    BODY = """<!-- kit-issue:cache-limit -->
## Outcome
Bound the cache size.
## Scope
Change cache eviction.
## Exclusions
Keep the API.
## Acceptance
WHEN the cache fills, THEN the oldest entry disappears.
## Verification
Run the eviction test.
## Sources
Cache specification v1.
"""

    def setUp(self):
        super().setUp()
        self.item = issue(609, ['ai-planning', 'bug'], '2026-01-01T00:00:00Z')
        self.item.update(body=self.BODY, assignees=[])
        self.fixture = dict(self.state(), issues=[self.item])

    def read_only(self, *args):
        self.write(self.fixture)
        result = self.run_helper(*args)
        self.assertEqual(self.writes(), [])
        self.assertEqual(dict(self.state(), calls=[]), self.fixture)
        return result

    def test_named_claim_promotes_then_claims(self):
        self.write(self.fixture)
        code, doc = self.run_helper('claim', '609')
        self.assertEqual((code, doc['status']), (0, 'claimed'), doc)
        self.assertEqual(doc['promotion'], {'from': 'ai-planning', 'to': 'ai-ready'})
        self.assertEqual(self.labels(609), {'ai-in-progress', 'bug'})
        promote, note, claim, comment = self.writes()
        self.assertEqual([call[1] for call in (promote, note, claim, comment)],
                         ['edit', 'comment', 'edit', 'comment'])
        self.assertEqual([(call[call.index('--remove-label') + 1], call[call.index('--add-label') + 1])
                          for call in (promote, claim)],
                         [('ai-planning', 'ai-ready'), ('ai-ready', 'ai-in-progress')])
        readiness, claimed = self.state()['issues'][0]['comments']
        self.assertIn('/orbi now #609', readiness['body'])
        self.assertIn('ai-ready', readiness['body'])
        self.assertIn('<!-- kit:orbi-now claimed -->', claimed['body'])
        self.assertIn(self.claim_marker(609), doc['pr_body_must_include'])
        self.assertEqual(doc['issue_body'], self.BODY)

    def test_named_dry_run_previews_both_steps(self):
        code, doc = self.read_only('pick', '#609')
        self.assertEqual((code, doc['status']), (0, 'ready'), doc)
        self.assertEqual(doc['promotion'], {'from': 'ai-planning', 'to': 'ai-ready'})
        self.assertIn('claim #609', doc['next_action'])

    def test_observable_prose_and_repository_queue_label(self):
        self.item['body'] = self.BODY.replace('WHEN the cache fills, THEN the oldest entry disappears.',
                                              'The eviction log shows the oldest key. No open questions remain.')
        self.fixture['policies'] = {'.github/orbi.toml': 'dispatch_label = "go"\n'}
        code, doc = self.read_only('pick', '609')
        self.assertEqual((code, doc['status']), (0, 'ready'), doc)
        self.assertEqual(doc['promotion'], {'from': 'ai-planning', 'to': 'go'})

    def test_observable_list_with_a_measurable_limit_and_fenced_verification(self):
        self.item['body'] = self.BODY.replace('WHEN the cache fills, THEN the oldest entry disappears.',
                                              '- The cache contains at most 10 entries.\n- Eviction tests pass.')
        self.item['body'] = self.item['body'].replace('Run the eviction test.', '```sh\npytest test_cache.py\n```')
        code, doc = self.read_only('pick', '609')
        self.assertEqual((code, doc['status']), (0, 'ready'), doc)
        self.assertEqual(doc['promotion'], {'from': 'ai-planning', 'to': 'ai-ready'})

    def test_worker_taking_promoted_issue_prevents_session_claim(self):
        self.fixture['race_on_edit'] = datetime.now(timezone.utc).isoformat()
        self.write(self.fixture)
        code, doc = self.run_helper('claim', '609')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('worker', doc['error'])
        self.assertEqual(self.labels(609), {'ai-ready', 'bug'})
        started, readiness = self.state()['issues'][0]['comments']
        self.assertIn('orbi:comment=started', started['body'])
        self.assertIn('/orbi now #609', readiness['body'])

    def test_queue_never_releases_planning_even_after_a_pick(self):
        code, doc = self.read_only('pick')
        self.assertEqual((code, doc['status']), (0, 'empty'))
        self.assertIn('only an explicit', doc['next_action'])
        self.item['labels'].append({'name': 'ai-ready'})
        code, doc = self.read_only('pick')
        self.assertEqual((code, doc['status']), (0, 'empty'))
        self.assertIn('/orbi now #609', doc['skipped'][0]['reason'])
        code, doc = self.read_only('claim', '609', '--from-queue')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('ai-planning', doc['error'])

    def test_other_holds_are_absolute(self):
        for label in ('ai-paused', 'owner-task', 'ai-needs-detail', 'ai-epic', 'ai-blocked',
                      'ai-in-progress', 'ai-pr-opened', 'ai-fix-needed', 'ai-awaiting-merge',
                      'ai-merged', 'ai-release', 'ai-content-only', 'ai-ops-only'):
            with self.subTest(label=label):
                self.item['labels'] = [{'name': 'ai-planning'}, {'name': label}]
                code, doc = self.read_only('claim', '#609')
                self.assertEqual((code, doc['status']), (2, 'refused'))
                self.assertIn(label, doc['error'])

    def test_ownership_branch_pr_and_blockers_are_absolute(self):
        started = {'body': '<!-- orbi:comment=started -->', 'createdAt': datetime.now(timezone.utc).isoformat()}
        for reason, change, state in (
                ('assignee', {'assignees': [{'login': 'owner'}]}, {}),
                ('worker', {'comments': [started]}, {}),
                ('already exists', {}, {'branches': [BRANCH.format(609)]}),
                ('PR #7', {}, {'prs': [self.pr(609, 'Fixes #609')]}),
                ('PR #71', {}, {'linked_prs': [{'number': 71, 'url': f'https://github.com/{REPO}/pull/71'}]}),
                ('native blockers', {'blockedBy': {'nodes': [], 'totalCount': 1}}, {}),
                ('ownership', {'assignees': None}, {}),
                ('external PR #8', {'body': self.BODY + '<!-- orbi:external-pr:8 -->'}, {}),
                ('blocked by open issue #9', {'blockedBy': {'nodes': [{'number': 9, 'state': 'OPEN'}]}}, {})):
            with self.subTest(reason=reason):
                self.fixture.update(issues=[dict(self.item, **change)], branches=[], prs=[], linked_prs=[])
                self.fixture.update(state)
                code, doc = self.read_only('claim', '609')
                self.assertEqual((code, doc['status']), (2, 'refused'))
                self.assertIn(reason, doc['error'])

    def test_incomplete_contract_lists_defects_and_repair(self):
        for defect, body in (
                ('Sources', self.BODY.split('## Sources')[0]),
                ('Scope', self.BODY.replace('Change cache eviction.', '  ')),
                ('Verification', self.BODY.replace('Run the eviction test.', '```sh\n\n```')),
                ('Acceptance', self.BODY.replace('WHEN the cache fills, THEN the oldest entry disappears.',
                                                 'Looks good.')),
                ('Acceptance', self.BODY.replace('the oldest entry disappears.', '...')),
                ('Acceptance', self.BODY.replace('the oldest entry disappears.', 'it works.')),
                ('Acceptance', self.BODY.replace('the oldest entry disappears.', 'the cache works as expected.')),
                ('Acceptance', self.BODY.replace('disappears.', 'disappears. WHEN empty THEN ...')),
                ('Acceptance', self.BODY.replace('disappears.', 'disappears.\n- Looks good.')),
                ('Sources', self.BODY.replace('## Sources\nCache specification v1.', '```\n## Sources\nexample\n```')),
                ('Pending', self.BODY + '## Pending\nChoose a limit.'),
                ('Pending', self.BODY + '### **Pending**\nChoose a limit.'),
                ('needs decision', self.BODY + 'Limit needs a\ndecision.'),
                ('TBD', self.BODY + 'tbd'),
                ('Open questions', self.BODY + '### Open questions\n- Which limit?'),
                ('needs decision', self.BODY + 'Limit needs decision.')):
            with self.subTest(defect=defect):
                self.item['body'] = body
                code, doc = self.read_only('claim', '609')
                self.assertEqual((code, doc['status'], doc.get('code')), (2, 'refused', 'contract_incomplete'))
                self.assertIn(defect, doc['error'])
                self.assertEqual(doc['fix'], '/kit:plan-with-me #609')
        self.item['body'] = '## Pending\nChoose a limit.'
        code, doc = self.read_only('pick', '#609')
        self.assertEqual((code, doc.get('code')), (2, 'contract_incomplete'))
        for part in ('Outcome', 'Scope', 'Exclusions', 'Acceptance', 'Verification', 'Sources', 'Pending'):
            self.assertIn(part, doc['error'])


class OrbiNowTests(OrbiNowHarness):
    def test_receipt_guards_worktree_and_branch_cleanup(self):
        guide = (ROOT / 'skills/orbi/references/now.md').read_text()
        receipt = ' '.join(guide.split('## Receipt')[1].split('## Boundaries')[0].split())
        self.assertNotIn('git branch -D', receipt)
        self.assertEqual(receipt.count('git worktree remove'), 1)
        self.assertEqual(receipt.count('git branch -d'), 1)
        guard, after = receipt.split('`git worktree remove "PATH"`')
        for condition in ('merged PR', 'repository', 'head branch', 'target base',
                          'git worktree list --porcelain', 'registered path belongs to this session',
                          'orbi-now-N', 'local tip to equal the PR head SHA', 'verified base',
                          'git merge-base --is-ancestor TIP BASE', 'exit zero', 'extra commits',
                          'squash', 'rebase', 'git ls-files -v', 'only `H`',
                          'empty output and success', 'git status --porcelain', '--ignored',
                          '--untracked-files=all', 'locked', 'active session', 'recovery',
                          'keep both the worktree and branch', 'path and reason', 'Recheck'):
            self.assertIn(condition, guard)
        before_delete, fallback = after.split('`git branch -d orbi-now-N`')
        self.assertIn('Only after success', before_delete)
        self.assertIn('still points to the integrated tip', before_delete)
        self.assertIn('unused', before_delete)
        self.assertIn('keep the branch', fallback)

    def test_assigned_issue_is_never_claimed_or_requeued(self):
        state = self.state()
        state['issues'][0]['assignees'] = [{'login': 'human'}]
        self.write(state)
        self.assertEqual(self.run_helper('claim', '1')[0], 2)
        self.assertEqual(self.writes(), [])
        self.assertEqual(self.run_helper('claim', '5')[0], 0)
        state = self.state()
        state['issues'][4]['labels'].append({'name': 'owner-task'})
        self.write(state)
        writes = self.writes()
        self.assertEqual(self.run_helper('release', '5')[0], 2)
        self.assertEqual(self.writes(), writes)

    def test_priority_and_window_expansion_with_held_work(self):
        state = self.state()
        state['issues'] = [issue(n, ['ai-ready', 'owner-task'], f'{n:04}') for n in range(1, 201)]
        state['issues'].append(issue(201, ['ai-ready'], '0201'))
        self.write(state)
        code, doc = self.run_helper('pick')
        self.assertEqual((code, doc['issue'], len(doc['skipped'])), (0, 201, 200))
        self.assertTrue(any('400' in call for call in self.state()['calls']))
        state['issues'].append(issue(202, ['ai-ready', 'p0'], '0202'))
        self.write(state)
        self.assertEqual(self.run_helper('pick')[1]['issue'], 202)
        self.assertEqual(self.run_helper('claim', '1')[0], 2)
        self.assertEqual(self.writes(), [])

    def test_pick_follows_orbi_order_and_skips_held_work(self):
        code, doc = self.run_helper('pick')
        self.assertEqual((code, doc['status'], doc['issue']), (0, 'ready', 5))  # p0 first
        self.assertEqual(doc['branch'], BRANCH.format(5))
        state = self.state()
        state['issues'] = [i for i in state['issues'] if i['number'] != 5]
        state['branches'] = [BRANCH.format(2)]  # bug, but its delivery branch exists
        self.write(state)
        code, doc = self.run_helper('pick')
        self.assertEqual(doc['issue'], 1)
        self.assertEqual({s['issue']: s['reason'] for s in doc['skipped']},
                         {2: 'delivery branch already exists'})
        self.assertEqual(self.writes(), [])

    def test_pick_skips_issues_status_reports_as_paused(self):
        state = self.state()
        state['issues'][4]['labels'].append({'name': 'ai-needs-detail'})
        state['issues'][1]['labels'].append({'name': 'ai-paused'})
        self.write(state)
        code, doc = self.run_helper('pick')
        self.assertEqual((code, doc['issue']), (0, 1), doc)
        self.assertIn({'issue': 5, 'reason': 'issue carries ai-needs-detail'}, doc['skipped'])
        self.assertIn({'issue': 2, 'reason': 'issue carries ai-paused'}, doc['skipped'])

    def test_pick_skips_issues_this_run_already_released(self):
        code, doc = self.run_helper('pick', '--skip', '5,#1')
        self.assertEqual((code, doc['issue']), (0, 2))  # bug next, after the skipped p0
        reasons = {s['issue']: s['reason'] for s in doc['skipped']}
        self.assertEqual(reasons[5], 'skipped by this run')
        code, doc = self.run_helper('pick', '--skip', '5,2,1')
        self.assertEqual(doc['status'], 'empty')

    def test_pick_reports_why_nothing_is_claimable(self):
        state = self.state()
        state['issues'] = [i for i in state['issues'] if i['number'] in (3, 4)]
        self.write(state)
        code, doc = self.run_helper('pick')
        self.assertEqual(doc['status'], 'empty')
        reasons = {s['issue']: s['reason'] for s in doc['skipped']}
        self.assertEqual(reasons, {3: 'issue carries ai-epic', 4: 'blocked by open issue #9'})

    def test_named_preview_never_falls_back_to_the_queue(self):
        code, doc = self.run_helper('pick', f'https://github.com/{REPO.upper()}/issues/1#issuecomment-3')
        self.assertEqual((code, doc['status'], doc['issue']), (0, 'ready', 1))
        code, doc = self.run_helper('pick', '#4')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('blocked by open issue #9', doc['error'])
        self.assertEqual(self.writes(), [])

    def test_claim_refuses_a_redirected_issue(self):
        state = self.state()
        state['issues'][0]['url'] = 'https://github.com/another/repo/issues/1'
        self.write(state)
        code, doc = self.run_helper('claim', '1')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('resolved to', doc['error'])
        self.assertEqual(self.writes(), [])

    def test_pick_skips_a_recent_worker(self):
        state = self.state()
        state['issues'][4]['comments'].append({'body': '<!-- orbi:comment=started -->',
                                              'createdAt': datetime.now(timezone.utc).isoformat()})
        self.write(state)
        code, doc = self.run_helper('pick')
        self.assertEqual((code, doc['issue']), (0, 2))
        self.assertIn('worker', doc['skipped'][0]['reason'])
        self.assertEqual(self.writes(), [])

    def test_claim_swaps_labels_and_records_the_session(self):
        code, doc = self.run_helper('claim', '#1')
        self.assertEqual((code, doc['status'], doc['base']), (0, 'claimed', 'main'))
        self.assertEqual(self.labels(1), {'ai-in-progress'})
        comment = next(i for i in self.state()['issues'] if i['number'] == 1)['comments'][-1]['body']
        self.assertIn('<!-- kit:orbi-now claimed -->', comment)
        self.assertIn(BRANCH.format(1), comment)

    def test_claim_refuses_owned_blocked_or_branched_issues_without_writes(self):
        state = self.state()
        state['branches'] = [BRANCH.format(2)]
        self.write(state)
        for number, reason in ((3, 'ai-epic'), (4, 'blocked by open issue #9'), (2, 'already exists')):
            code, doc = self.run_helper('claim', str(number))
            self.assertEqual((code, doc['status']), (2, 'refused'), number)
            self.assertIn(reason, doc['error'])
        self.assertEqual(self.writes(), [])

    def test_claim_yields_to_a_recent_orbi_start(self):
        recent = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat().replace('+00:00', 'Z')
        state = self.state()
        state['issues'][0]['comments'].append({'body': '<!-- orbi:comment=started -->', 'createdAt': recent})
        self.write(state)
        code, doc = self.run_helper('claim', '1')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('Orbi worker started it', doc['error'])
        self.assertEqual(self.writes(), [])

    def test_claim_reports_a_same_moment_orbi_claim_as_conflict(self):
        state = self.state()
        state['race_on_edit'] = datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')
        self.write(state)
        code, doc = self.run_helper('claim', '1')
        self.assertEqual((code, doc['status']), (3, 'conflict'))
        # The claim is withdrawn, so this session can no longer release or hand it off.
        self.assertIn('<!-- kit:orbi-now withdrawn -->',
                      next(i for i in self.state()['issues'] if i['number'] == 1)['comments'][-1]['body'])
        self.assertIn('do not implement', doc['next_action'])
        code, released = self.run_helper('release', '1')
        self.assertEqual((code, released['status']), (2, 'refused'))
        self.assertIn('Orbi owns it', released['error'])
        self.assertIn('ai-in-progress', self.labels(1))

    def test_handoff_needs_the_one_pr_then_gives_the_issue_to_orbi(self):
        self.run_helper('claim', '1')
        code, doc = self.run_helper('handoff', '1')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('expected one open PR', doc['error'])
        self.assertEqual(self.labels(1), {'ai-in-progress'})
        state = self.state()
        state['prs'] = [self.pr(1)]
        self.write(state)
        code, doc = self.run_helper('handoff', '1')
        self.assertEqual((code, doc['status'], doc['pr']), (0, 'handed_off', f'https://github.com/{REPO}/pull/7'))
        self.assertEqual(self.labels(1), {'ai-ready'})

    def test_handoff_refuses_while_a_local_worktree_holds_the_delivery_branch(self):
        self.run_helper('claim', '1')
        state = self.state()
        state['prs'] = [self.pr(1)]
        state['worktrees'] = [('/repo', 'main'), ('/repo/.worktrees/claude-issue-1', BRANCH.format(1))]
        self.write(state)
        code, doc = self.run_helper('handoff', '1')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('/repo/.worktrees/claude-issue-1', doc['error'])
        self.assertIn('git branch -m orbi-now-1', doc['fix'])
        self.assertEqual(self.labels(1), {'ai-in-progress'})
        state = self.state()
        state['worktrees'] = [('/repo/.worktrees/claude-issue-1', 'orbi-now-1')]
        self.write(state)
        code, doc = self.run_helper('handoff', '1')
        self.assertEqual((code, doc['status']), (0, 'handed_off'))

    def test_claim_gives_the_pr_lines_orbi_requires(self):
        code, doc = self.run_helper('claim', '1')
        self.assertEqual(doc['pr_body_must_include'], ['Fixes #1', self.claim_marker(1)])

    def test_handoff_refuses_a_pr_body_orbi_would_reject(self):
        self.run_helper('claim', '1')
        marker = self.claim_marker(1)
        for body, missing in (('Closes #1\n' + marker, 'Fixes #1'),
                              ('Fixes #1\n<!-- orbi:run=0badc0de -->', 'run marker'),
                              ('Fixes #12\n' + marker, 'Fixes #1')):
            with self.subTest(body=body):
                state = self.state()
                state['prs'] = [self.pr(1, body)]
                self.write(state)
                code, doc = self.run_helper('handoff', '1')
                self.assertEqual((code, doc['status']), (2, 'refused'))
                self.assertIn(missing, doc['error'])
                self.assertIn(marker, doc['fix'])
        self.assertEqual(self.labels(1), {'ai-in-progress'})

    def test_claim_returns_the_issue_body(self):
        state = self.state()
        state['issues'][0]['body'] = '## Outcome\nDo the thing.'
        self.write(state)
        code, doc = self.run_helper('claim', '1')
        self.assertEqual(doc['issue_body'], '## Outcome\nDo the thing.')

    def test_publish_pushes_opens_the_pr_with_required_lines_and_hands_off(self):
        self.run_helper('claim', '1')
        body = Path(self.tmp.name) / 'body.md'
        body.write_text('Summary of the change.\n')
        code, doc = self.run_helper('publish', '1', '--body-file', str(body))
        self.assertEqual((code, doc['status']), (0, 'handed_off'), doc)
        state = self.state()
        self.assertEqual(state['pushed'], [f'HEAD:refs/heads/{BRANCH.format(1)}'])
        pr = state['prs'][0]
        self.assertEqual((pr['headRefName'], pr['title']), (BRANCH.format(1), 'Issue 1'))
        self.assertIn('Summary of the change.', pr['body'])
        self.assertIn('Fixes #1', pr['body'])
        self.assertIn(self.claim_marker_from_claim(1), pr['body'])
        self.assertEqual(self.labels(1), {'ai-ready'})

    def test_publish_keeps_the_attribution_line_last(self):
        self.run_helper('claim', '1')
        body = Path(self.tmp.name) / 'body.md'
        body.write_text('Summary.\n\n🤖 Generated with a tool\n')
        code, doc = self.run_helper('publish', '1', '--body-file', str(body))
        self.assertEqual((code, doc['status']), (0, 'handed_off'), doc)
        lines = self.state()['prs'][0]['body'].split('\n')
        self.assertEqual(lines[-1], '🤖 Generated with a tool')
        self.assertLess(lines.index('Fixes #1'), len(lines) - 1)

    def test_publish_runs_only_from_the_issue_branch_with_new_commits(self):
        self.run_helper('claim', '1')
        body = Path(self.tmp.name) / 'body.md'
        body.write_text('Summary.\n')
        for change, text in (({'head': 'main'}, 'not orbi-now-1'), ({'ahead': '0'}, 'no commits beyond origin/main')):
            with self.subTest(change=change):
                state = self.state()
                state.pop('head', None)
                state.pop('ahead', None)
                state.update(change)
                self.write(state)
                code, doc = self.run_helper('publish', '1', '--body-file', str(body))
                self.assertEqual((code, doc['status']), (2, 'refused'), doc)
                self.assertIn(text, doc['error'])
                self.assertNotIn('pushed', self.state())

    def test_publish_does_not_read_fixes_12_as_fixes_1(self):
        self.run_helper('claim', '1')
        body = Path(self.tmp.name) / 'body.md'
        body.write_text('Also Fixes #12 upstream.\n')
        code, doc = self.run_helper('publish', '1', '--body-file', str(body))
        self.assertEqual((code, doc['status']), (0, 'handed_off'), doc)
        self.assertRegex(self.state()['prs'][0]['body'], r'(?m)^Fixes #1$')

    def test_pick_follows_the_deployment_milestone(self):
        config = Path(self.tmp.name) / 'orbi.toml'
        config.write_text('source_repos = ["example/demo"]\nactive_milestone = "v2"\n')
        state = self.state()
        state['issues'][1]['milestone'] = {'title': 'v2'}
        self.write(state)
        code, doc = self.run_helper('--config', str(config), 'pick')
        self.assertEqual((code, doc['issue']), (0, 2), doc)
        self.assertIn(['issue', 'list', '--repo', REPO, '--state', 'open', '--label', 'ai-ready',
                       '--milestone', 'v2', '--label', 'bug', '--search', 'sort:created-asc', '--limit', '200', '--json',
                       'number,title,url,state,labels,blockedBy,createdAt,milestone,body,assignees'], self.state()['calls'])

    def test_pick_and_claim_ignore_the_host_dispatch_label_without_repository_policy(self):
        config = Path(self.tmp.name) / 'orbi.toml'
        config.write_text('source_repos = ["example/demo"]\nbase_branch = "stable"\n'
                          'active_milestone = "v2"\ndispatch_label = "orbi-queue"\n')
        state = self.state()
        state['issues'][0]['milestone'] = {'title': 'v2'}
        state['issues'][4]['labels'] = [{'name': 'orbi-queue'}, {'name': 'p0'}]
        state['issues'][4]['milestone'] = {'title': 'v2'}
        self.write(state)
        code, doc = self.run_helper('--config', str(config), 'pick')
        self.assertEqual((code, doc.get('status'), doc.get('issue')), (0, 'ready', 1), doc)
        self.assertIn(['issue', 'list', '--repo', REPO, '--state', 'open', '--label', 'ai-ready',
                       '--milestone', 'v2', '--search', 'sort:created-asc', '--limit', '200', '--json',
                       'number,title,url,state,labels,blockedBy,createdAt,milestone,body,assignees'], self.state()['calls'])
        self.assertEqual([call[-1] for call in self.state()['calls'] if call[0] == 'api'],
                         [f'repos/{REPO}/contents/.github/orbi.toml'])
        code, doc = self.run_helper('--config', str(config), 'claim', '1')
        self.assertEqual((code, doc.get('status'), doc.get('base')), (0, 'claimed', 'stable'), doc)
        self.assertEqual(self.labels(1), {'ai-in-progress'})

    def test_an_invalid_deployment_config_naming_the_repo_is_refused(self):
        deployment = Path(self.tmp.name) / 'share/orbi-demo'
        deployment.mkdir()
        (deployment / 'orbi.toml').write_text('source_repos = ["example/demo"]\nactive_milestone = \n')
        code, doc = self.run_helper('pick')
        self.assertEqual((code, doc['status']), (2, 'refused'), doc)
        self.assertIn(str(deployment / 'orbi.toml'), doc['error'])
        self.assertFalse(any(call[:2] == ['issue', 'list'] for call in self.state()['calls']))

    def test_pick_follows_the_deployment_lifecycle_status_binds(self):
        # A deployment at the canonical checkout's root and one named by an installed unit
        # are both found by /orbi status; /orbi now must follow them too.
        checkout = Path(self.tmp.name) / 'checkout'
        checkout.mkdir()
        (checkout / 'orbi.toml').write_text('source_repos = ["example/demo"]\nactive_milestone = "v2"\n')
        state = self.state()
        state['worktrees'] = [[str(checkout), 'main']]
        state['issues'][1]['milestone'] = {'title': 'v2'}
        self.write(state)
        code, doc = self.run_helper('pick')
        self.assertEqual((code, doc['issue']), (0, 2), doc)
        self.assertTrue(any(call[:2] == ['issue', 'list'] and '--milestone' in call
                            for call in self.state()['calls']))
        (checkout / 'orbi.toml').unlink()
        elsewhere = Path(self.tmp.name) / 'elsewhere'
        elsewhere.mkdir()
        (elsewhere / 'orbi.toml').write_text('source_repos = ["example/demo"]\nactive_milestone = "v3"\n'
                                            'dispatch_label = "host-queue"\n')
        (Path(self.env['ORBI_UNIT_DIR']) / 'orbi-demo.service').write_text(
            f'[Service]\nEnvironment=ORBI_CONFIG={elsewhere}/orbi.toml\n')
        state = self.state()
        state['calls'] = []
        state['issues'][0]['milestone'] = {'title': 'v3'}
        self.write(state)
        code, doc = self.run_helper('pick')
        self.assertEqual((code, doc['issue']), (0, 1), doc)
        self.assertTrue(any(call[:2] == ['issue', 'list'] and call[call.index('--label') + 1] == 'ai-ready'
                            and call[call.index('--milestone') + 1] == 'v3'
                            for call in self.state()['calls']))

    def test_pick_without_a_deployment_keeps_the_defaults(self):
        code, doc = self.run_helper('pick')
        self.assertEqual((code, doc['issue']), (0, 5), doc)
        self.assertTrue(any(call[:2] == ['issue', 'list'] and call[call.index('--label') + 1] == 'ai-ready'
                            and '--milestone' not in call for call in self.state()['calls']))

    def test_pick_and_claim_skip_an_issue_orbi_routes_to_an_external_pr(self):
        state = self.state()
        state['issues'][4]['body'] = 'Reviewed upstream.\n<!-- orbi:external-pr:77 -->'
        self.write(state)
        code, doc = self.run_helper('pick')
        self.assertIn({'issue': 5, 'reason': 'Orbi routes it to external PR #77'}, doc['skipped'])
        code, doc = self.run_helper('claim', '5')
        self.assertEqual((code, doc['status']), (2, 'refused'))

    def test_repository_policy_wins_and_its_read_errors_are_not_ignored(self):
        config = Path(self.tmp.name) / 'orbi.toml'
        config.write_text('source_repos = ["example/demo"]\n'
                          '[[repositories]]\ngithub = "example/demo"\nconfig_path = "ops/orbi.toml"\n')
        state = self.state()
        state['policies'] = {'ops/orbi.toml': 'dispatch_label = "go"\n'}
        state['issues'][0]['labels'].append({'name': 'go'})
        self.write(state)
        code, doc = self.run_helper('--config', str(config), 'pick')
        self.assertEqual((code, doc['issue']), (0, 1), doc)
        self.assertTrue(any(call[:2] == ['issue', 'list'] and call[call.index('--label') + 1] == 'go'
                            for call in self.state()['calls']))
        state = self.state()
        state['policy_error'] = True
        self.write(state)
        code, doc = self.run_helper('--config', str(config), 'pick')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('rate limit', doc['error'])

    def test_publish_adds_missing_lines_to_an_existing_pr(self):
        self.run_helper('claim', '1')
        state = self.state()
        state['prs'] = [{'number': 7, 'url': f'https://github.com/{REPO}/pull/7',
                         'headRefName': BRANCH.format(1), 'body': 'Closes #1'}]
        self.write(state)
        body = Path(self.tmp.name) / 'body.md'
        body.write_text('Updated description.')
        code, doc = self.run_helper('publish', '1', '--body-file', str(body))
        self.assertEqual((code, doc['status']), (0, 'handed_off'), doc)
        self.assertEqual(len(self.state()['prs']), 1)
        self.assertIn('Fixes #1', self.state()['prs'][0]['body'])

    def claim_marker_from_claim(self, number):
        issue = next(i for i in self.state()['issues'] if i['number'] == number)
        return next(re.search(r'<!-- orbi:run=[0-9a-f]{8} -->', c['body'])[0]
                    for c in issue['comments'] if 'kit:orbi-now claimed' in c['body'])

    def test_handoff_and_release_refuse_an_issue_this_session_did_not_claim(self):
        state = self.state()
        state['issues'][0]['labels'] = [{'name': 'ai-in-progress'}]  # Orbi's own claim
        self.write(state)
        for action in ('handoff', 'release'):
            code, doc = self.run_helper(action, '1')
            self.assertEqual((code, doc['status']), (2, 'refused'))
            self.assertIn('no `/orbi now` claim', doc['error'])
        self.assertEqual(self.labels(1), {'ai-in-progress'})

    def test_release_gives_the_issue_back_and_names_a_pushed_branch(self):
        self.run_helper('claim', '1')
        state = self.state()
        state['branches'] = [BRANCH.format(1)]
        self.write(state)
        code, doc = self.run_helper('release', '1')
        self.assertEqual((code, doc['status'], doc['branch_pushed']), (0, 'released', True))
        self.assertEqual(self.labels(1), {'ai-ready'})
        comment = next(i for i in self.state()['issues'] if i['number'] == 1)['comments'][-1]['body']
        self.assertIn('Orbi continues from that branch', comment)

    def test_pick_reports_the_unblock_and_repair_passes_when_the_queue_is_empty(self):
        state = self.state()
        state['issues'] = []
        self.write(state)
        code, doc = self.run_helper('pick')
        self.assertEqual((code, doc['status']), (0, 'empty'))
        self.assertIn('unblock pass', doc['next_action'])
        self.assertIn('pick-pr', doc['next_action'])


RED = [{'name': 'tests', 'conclusion': 'FAILURE'}]
GREEN = [{'name': 'tests', 'conclusion': 'SUCCESS'}]


def delivery_pr(number, issue_number, checks=GREEN, mergeable='MERGEABLE', created='2026-01-01T00:00:00Z',
                head=None):
    return {'number': number, 'title': f'PR {number}', 'url': f'https://github.com/{REPO}/pull/{number}',
            'state': 'OPEN', 'isDraft': False, 'headRefName': head or BRANCH.format(issue_number),
            'mergeable': mergeable, 'statusCheckRollup': checks, 'createdAt': created, 'body': ''}


class OrbiNowRepairTests(OrbiNowHarness):
    """`pick-pr`, `claim-pr`, `publish-pr` and `release-pr`: repair a stalled Orbi PR."""

    def setUp(self):
        super().setUp()
        base_red = ('<!-- orbi:failure:v1 {} -->\n<!-- orbi:base-ci-red:v1 '
                    '{"schema":1,"state":"waiting","base_branch":"main"} -->')
        self.write({'issues': [
            issue(11, ['ai-pr-opened'], '2026-01-01T00:00:00Z'),
            issue(12, ['ai-pr-opened'], '2026-01-01T00:00:00Z'),
            issue(13, ['ai-fix-needed'], '2026-01-01T00:00:00Z'),
            issue(14, ['ai-blocked'], '2026-01-01T00:00:00Z'),
            issue(15, ['ai-awaiting-merge', 'ai-fix-needed'], '2026-01-01T00:00:00Z'),
            issue(16, ['ai-blocked'], '2026-01-01T00:00:00Z',
                  comments=[{'body': base_red, 'createdAt': '2026-01-02T00:00:00Z'}]),
            issue(17, ['ai-fix-needed', 'ai-in-progress'], '2026-01-01T00:00:00Z'),
        ], 'prs': [
            delivery_pr(21, 11),                  # Orbi reviews it, nothing red
            delivery_pr(22, 12, checks=RED),      # red checks
            delivery_pr(23, 13, mergeable='CONFLICTING', created='2026-01-02T00:00:00Z'),
            delivery_pr(24, 14, created='2026-01-03T00:00:00Z'),
            delivery_pr(25, 15),
            delivery_pr(26, 16),
            delivery_pr(27, 17),
            delivery_pr(28, 13, head='feature/by-hand'),  # not an Orbi delivery branch
        ], 'branches': [], 'calls': [], 'head': 'orbi-now-14'})

    def test_pick_pr_takes_blocked_then_fix_needed_then_red_prs_and_says_why_it_skips(self):
        code, doc = self.run_helper('pick-pr')
        self.assertEqual((code, doc['status'], doc['pr'], doc['issue']), (0, 'ready', 24, 14))
        skipped = {s['pr']: s['reason'] for s in doc['skipped']}
        self.assertIn('nothing is red', skipped[21])
        self.assertIn('ai-awaiting-merge', skipped[25])
        self.assertIn('red base', skipped[26])
        self.assertIn('ai-in-progress', skipped[27])
        self.assertNotIn(28, skipped)
        code, doc = self.run_helper('pick-pr', '--skip', '24')
        self.assertEqual((doc['pr'], doc['reason']), (23, 'ai-fix-needed; merge conflict'))
        code, doc = self.run_helper('pick-pr', '--skip', '24,23')
        self.assertEqual((doc['pr'], doc['reason']), (22, 'ai-pr-opened; failing tests'))
        self.assertEqual(self.writes(), [])

    def test_named_pr_preview_matches_explicit_claim_policy(self):
        code, doc = self.run_helper('pick-pr', f'https://github.com/{REPO}/pull/21/files')
        self.assertEqual((code, doc['pr'], doc['issue']), (0, 21, 11))
        code, doc = self.run_helper('pick-pr', '#26')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('red base', doc['error'])
        self.assertEqual(self.writes(), [])

    def test_target_validation_precedes_writes(self):
        for action, target in [('claim-pr', 'https://github.com/other/demo/pull/23'),
                               ('claim-pr', f'https://github.com/{REPO}/issues/23'),
                               ('claim', f'https://github.com/{REPO}/pull/1'),
                               ('release-pr', f'https://github.com/{REPO}/pull/23'),
                               ('claim-pr', '23/files'), ('claim', '#0')]:
            with self.subTest(target=target):
                code, doc = self.run_helper(action, target)
                self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertEqual(self.writes(), [])

    def test_claim_pr_holds_the_issue_from_every_orbi_scan_and_records_its_labels(self):
        code, doc = self.run_helper('claim-pr', f'https://github.com/{REPO}/pull/23/files')
        self.assertEqual((code, doc['status'], doc['issue'], doc['prior_labels']),
                         (0, 'claimed', 13, ['ai-fix-needed']), doc)
        self.assertEqual(self.labels(13), {'ai-in-progress', 'ai-blocked'})
        self.assertIn('orbi-now-13', doc['next_action'])
        comment = next(i for i in self.state()['issues'] if i['number'] == 13)['comments'][-1]['body']
        self.assertIn('<!-- kit:orbi-now pr-claimed -->', comment)
        self.assertIn('prior-labels=ai-fix-needed', comment)
        self.assertIn('release-pr 13', comment)
        self.assertIn('leave labels untouched', comment)

    def test_claim_pr_refuses_held_green_or_foreign_prs_without_writes(self):
        for pr, text in (('21', 'nothing is red'), ('25', 'ai-awaiting-merge'), ('26', 'red base'),
                         ('27', 'ai-in-progress'), ('28', 'not on an Orbi delivery branch')):
            with self.subTest(pr=pr):
                code, doc = self.run_helper('claim-pr', pr)
                self.assertEqual((code, doc['status']), (2, 'refused'))
                self.assertIn(text, doc['error'])
        self.assertEqual(self.writes(), [])
        code, doc = self.run_helper('claim-pr', '--named', '21')  # the user named it
        self.assertEqual((code, doc['status']), (0, 'claimed'), doc)

    def repair_fixture(self):
        self.assertEqual(self.run_helper('claim-pr', '24')[1]['status'], 'claimed')
        note = Path(self.tmp.name) / 'repair.md'
        note.write_text('Repaired.')
        state = self.state()
        state['calls'] = []
        return state, ('publish-pr', '14', '--body-file', str(note))

    def test_repair_refuses_stale_claims_before_writing(self):
        original, publish = self.repair_fixture()
        for command in (publish, ('release-pr', '14')):
            for change in ('ai-blocked', 'ai-in-progress', 'ai-human-review', 'ai-awaiting-merge',
                           'assigned', 'missing-id', 'pr-released', 'pr-handed-off', 'withdrawn',
                           'started', 'red-base', 'closed', 'missing-body', 'pause', 'replace', 'edit',
                           'fail', 'incomplete', 'missing-prior'):
                with self.subTest(command=command[0], change=change):
                    self.write(original)
                    state = self.state()
                    row = next(i for i in state['issues'] if i['number'] == 14)
                    if change in ('ai-blocked', 'ai-in-progress'):
                        row['labels'].remove({'name': change})
                    elif change.startswith('ai-'):
                        row['labels'].append({'name': change})
                    elif change == 'assigned':
                        row['assignees'] = [{'login': 'owner'}]
                    elif change == 'missing-prior':
                        claim = row['comments'][-1]
                        claim['body'] = claim['body'].replace('prior-labels=ai-blocked', 'prior-labels=')
                    elif change == 'missing-id':
                        del row['comments'][-1]['id']
                    elif change in ('pr-released', 'pr-handed-off', 'withdrawn'):
                        row['comments'].append({'body': f'<!-- kit:orbi-now {change} -->'})
                    elif change == 'started':
                        row['comments'].append({'body': '<!-- orbi:comment=started -->'})
                    elif change == 'red-base':
                        blocked = next(i for i in state['issues'] if i['number'] == 16)
                        row['comments'].extend(blocked['comments'])
                    elif change == 'closed':
                        row['state'] = 'CLOSED'
                    elif change == 'missing-body':
                        row['comments'].append({'id': 'unreadable'})
                    else:
                        state['view_changes'] = [None, change]  # drift after initial read
                    self.write(state)
                    code, doc = self.run_helper(*command)
                    self.assertEqual((code, doc['status']), (2, 'refused'), doc)
                    self.assertNotIn('pushed', self.state())
                    self.assertEqual(self.writes(), [])

    def test_successful_push_with_lost_claim_reports_incomplete_handback(self):
        state, publish = self.repair_fixture()
        for change in ('pause', 'replace', 'fail'):
            with self.subTest(change=change):
                self.write(dict(state, during_push=change))
                code, doc = self.run_helper(*publish)
                after = self.state()
                self.assertEqual(after['pushed'], [f'HEAD:refs/heads/{BRANCH.format(14)}'])
                self.assertEqual(self.writes(), [])
                self.assertEqual(next(i for i in after['issues'] if i['number'] == 14), after['after_push'])
                self.assertEqual((code, doc['status']), (2, 'refused'))
                self.assertIn('push succeeded', doc['error'])
                self.assertIn('handback', doc['error'])
                self.assertIn('/pull/24', doc['fix'])
                self.assertIn('claim', doc['fix'])

    def test_publish_pr_fast_forwards_the_pr_branch_and_hands_it_back_for_review(self):
        self.run_helper('claim-pr', '24')
        note = Path(self.tmp.name) / 'note.md'
        note.write_text('Fixed the failing test.')
        state = self.state()
        state['contains'] = False
        self.write(state)
        code, doc = self.run_helper('publish-pr', '14', '--body-file', str(note))
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('does not contain', doc['error'])
        self.assertNotIn('pushed', self.state())
        state = self.state()
        state['contains'] = True
        self.write(state)
        code, doc = self.run_helper('publish-pr', '14', '--body-file', str(note))
        self.assertEqual((code, doc['status']), (0, 'handed_off'), doc)
        self.assertEqual(self.state()['pushed'], [f'HEAD:refs/heads/{BRANCH.format(14)}'])
        self.assertEqual(self.labels(14), {'ai-fix-needed'})
        comment = next(i for i in self.state()['issues'] if i['number'] == 14)['comments'][-1]['body']
        self.assertIn('pr-handed-off', comment)
        self.assertIn('Fixed the failing test.', comment)

    def test_release_pr_restores_the_labels_the_pr_had(self):
        self.run_helper('claim-pr', '24')
        self.run_helper('claim-pr', '22')
        for number, labels in ((14, {'ai-blocked'}), (12, {'ai-pr-opened'})):
            code, doc = self.run_helper('release-pr', str(number))
            self.assertEqual((code, doc['status']), (0, 'released'), doc)
            self.assertEqual(self.labels(number), labels)
            self.assertNotIn('pushed', self.state())

    def test_issue_and_pr_claims_are_not_interchangeable(self):
        self.run_helper('claim-pr', '24')
        for action in ('handoff', 'release'):
            code, doc = self.run_helper(action, '14')
            self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertEqual(self.labels(14), {'ai-in-progress', 'ai-blocked'})
        self.run_helper('release-pr', '14')
        state = self.state()
        state['issues'].append(issue(30, ['ai-ready'], '2026-01-01T00:00:00Z'))
        self.write(state)
        self.run_helper('claim', '30')
        code, doc = self.run_helper('release-pr', '30')
        self.assertEqual((code, doc['status']), (2, 'refused'))
        self.assertIn('no `/orbi now` PR claim', doc['error'])


if __name__ == '__main__':
    unittest.main()
