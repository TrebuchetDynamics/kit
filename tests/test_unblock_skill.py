"""Static recovery boundaries, not proof of model recovery or service health."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
REFERENCES = ROOT / 'skills/unblock/references'


def reference(name):
    """Read a branch procedure, and require the main path to link it."""
    if f'](references/{name}.md' not in (ROOT / 'skills/unblock/SKILL.md').read_text():
        raise AssertionError(f'SKILL.md does not route to references/{name}.md')
    return (REFERENCES / f'{name}.md').read_text()


class UnblockSkillTests(unittest.TestCase):
    def test_recovery_targets_github_without_reviving_executor(self):
        text = (ROOT / 'skills/unblock/SKILL.md').read_text()
        for contract in ('current repository', 'GitHub Issues', 'actual ownership',
                         'does not invoke recovery', 'Standing policy:',
                         'Observe the expected transition', 'do not claim success',
                         'do not loop unchanged retries', 'Do not create backlog work',
                         'This invocation does not authorize enabling Orbi'):
            self.assertIn(contract, text)

    def test_waits_are_not_successful_recovery(self):
        text = (ROOT / 'skills/unblock/SKILL.md').read_text()
        for contract in ('**Recovered** only', '**Idle** only', '**Blocked**',
                         'No work resumed.', 'smallest concrete question',
                         'unfinished recovery', 'then inspect consumption'):
            self.assertIn(contract, text)
        self.assertIn('A planning closure or an evidenced wait is not recovery', text)

    def test_changed_requirements_handback_contract(self):
        phase = ' '.join(reference('handoffs').split('## Changed requirements:', 1)[1].split())
        for contract in ('retained commit SHA, the missing behavior, and the test',
                         'existing delivery owner on the same issue or linked PR',
                         'required for delivery, not for handoff',
                         'follow the documented answer', 'when binding decisions conflict',
                         'Reuse an unchanged handoff without reposting',
                         'hold only the affected work', 'leave dispatch alone',
                         'report **Handed back**', 'only after observed pickup or continued work'):
            with self.subTest(contract=contract):
                self.assertIn(contract, phase)

    def test_promotes_both_eligible_issue_states(self):
        text = (ROOT / 'skills/unblock/SKILL.md').read_text()
        for contract in ('`ai-planning` → `ai-ready`', '`ai-blocked` → `ai-ready`',
                         'If both labels apply, require both conditions',
                         'explicit no-dispatch request holds publication',
                         'Confirm readiness before\n  removing resolved state labels'):
            self.assertIn(contract, text)

    def stale_state_phase(self):
        text = (ROOT / 'skills/unblock/SKILL.md').read_text()
        repair = text.split('3. **Repair.**', 1)[1].split('4. **Verify.**', 1)[0]
        self.assertIn('(references/stale-state.md#stale-issue-state)', repair)
        return reference('stale-state').split('## Stale issue state', 1)[1]

    def test_closed_cleanup_reads_back_state_and_limits_label_removal(self):
        phase = self.stale_state_phase().split('### Base-red blocks', 1)[0]
        phase = ' '.join(phase.split())
        self.assertIn('`closed_issues` from the fleet inventory or repeat the single-repo inventory with `state=closed`',
                      phase)
        self.assertRegex(phase, r'Re-read .* `CLOSED`.* Remove only .*'
                         r'`ai-blocked`, `ai-fix-needed`, `ai-in-progress` and `ai-pr-opened`')
        self.assertIn('Keep `ai-merged` and unrelated labels', phase)
        self.assertIn('Read back `CLOSED` and the remaining labels; confirm the four stale labels are absent', phase)

    def test_base_red_requeue_requires_verified_base_pass_and_pr_update(self):
        phase = self.stale_state_phase().split('### Base-red blocks', 1)[1]
        rules, example = ' '.join(phase.split()).split('**Worked example:**', 1)
        for contract in ('latest trusted failure', '`orbi:base-ci-red:v1`', '`origin/<base>`',
                         'Rerun the named checks with a timeout', 'on the new base SHA',
                         'leave the PR and labels unchanged', 'exact tested base SHA',
                         'normal merge', 'Never force-push', 'Read back the remote PR head',
                         'evidence comment', 'verified base and PR head still match',
                         'Replace `ai-blocked` with `ai-fix-needed` only if the issue is still open',
                         'Read back the open state and both labels'):
            with self.subTest(contract=contract):
                self.assertIn(contract, rules)
        self.assertLess(rules.index('Rerun'), rules.index('normal merge'))
        # A waiting record is Orbi's to recover; the steps are for stale records.
        for contract in ('Orbi recovers a `waiting` base-red block itself', 'p0 fix issue',
                         'only for a `stale` record'):
            self.assertIn(contract, rules)
        self.assertLess(rules.index('Read back the remote PR head'),
                        rules.index('Replace `ai-blocked` with `ai-fix-needed`'))
        self.assertIn('readback shows `ai-fix-needed` instead of `ai-blocked`', example)
        self.assertIn('If the check had exited 1, report its failing output and leave the PR and issue labels untouched',
                      example)

    def test_base_red_blocks_do_not_fall_through_to_other_requeues(self):
        text = ' '.join((ROOT / 'skills/unblock/SKILL.md').read_text().split())
        stale = ' '.join(reference('stale-state').split())
        self.assertIn('With `owner-task` issues set aside, route base-red blocks only to '
                      '[base-red recovery](references/stale-state.md#base-red-blocks), even when `ai-planning` also applies', text)
        self.assertIn('A held or failed base-red recheck does not fall through to '
                      '`ai-ready` or another repair record for the same blocker', stale)

    def test_owner_tasks_are_triaged_and_kept_out_of_worker_repairs(self):
        text = (ROOT / 'skills/unblock/SKILL.md').read_text()
        inventory = ' '.join(text.split('**Bind and inventory.**', 1)[1].split('**Diagnose.**', 1)[0].split())
        self.assertRegex(inventory, r'timeout [1-9]\d* gh api --paginate')
        self.assertIn("`owner_tasks` items and `untriaged_issues` for [triage](references/owner-triage.md#owner-tasks-and-untriaged-issues)",
                      inventory)
        self.assertIn('Keep them out of the worker repairs (requeue, base-red and PR repair)', inventory)
        triage = ' '.join(reference('owner-triage').split('## Owner tasks and untriaged issues', 1)[1].split())
        for contract in ('end the run `ai-ready`, delivered, closed with evidence, or holding only an owner-only action',
                         '**Already done.**', 'post that evidence and close the issue',
                         '**Agent-doable.**', 'replace `owner-task` (if present) with `ai-planning`',
                         'restoring `owner-task` reverses it', '**Mixed.** Split it.',
                         'Reduce the owner task to the human-only action', '**Owner-only.**',
                         'stay `owner-task`, never `ai-ready`', '[batched question](../SKILL.md#decide-dont-defer)',
                         'Keep epics, explicit pauses and `ai-paused` issues out of dispatch'):
            with self.subTest(contract=contract):
                self.assertIn(contract, triage)
        receipt = text.split('**Receipt:**', 1)[1]
        self.assertIn('`Owner tasks: N` separately', receipt)
        self.assertIn('oldest issue link and creation date', receipt)
        self.assertIn('give each triaged issue its disposition', ' '.join(receipt.split()))
        self.assertIn('coverage unavailable rather than a zero count', receipt)

    def test_service_boundary_preserves_pauses_jobs_and_evidence(self):
        text = (ROOT / 'skills/unblock/references/services.md').read_text()
        for contract in ('deliberate-stop', 'pending service jobs',
                         'Observe an existing restart', 'explicit user authorization',
                         'actual executable release', 'attempts/recovery state',
                         'An Unblock invocation does not enable a deployment'):
            self.assertIn(contract, text)
        self.assertIn('No Pi extension', (ROOT / 'adapters/skills/unblock/SKILL.md').read_text())

    def pr_phase(self):
        text = reference('blocked-prs')
        self.assertIn('## Blocked PRs: owner-first repair records', text)
        return ' '.join(text.split('## Blocked PRs: owner-first repair records', 1)[1].split())

    def test_pr_inventory_includes_unlinked_prs_and_head_bound_evidence(self):
        phase = self.pr_phase()
        for contract in ('every scoped open PR, including PRs with no linked issue',
                         'head SHA, base ref/SHA', 'review decision',
                         'required checks', 'mergeability', 'live owner',
                         'check/run URLs', 'observation time', 'Unknown',
                         'exact read error', 'no speculative writes'):
            with self.subTest(contract=contract):
                self.assertIn(contract, phase)

    def test_pending_superseded_and_missing_checks_are_not_guessed_failures(self):
        phase = self.pr_phase()
        for contract in ('failed checks', 'missing required checks',
                         'changes requested', 'conflicts/stale heads',
                         'native dependencies', 'external service/transport',
                         'Pending is a wait, not failure', 'superseded heads',
                         'expected trigger', 'do not assume a code repair'):
            with self.subTest(contract=contract):
                self.assertIn(contract, phase)

    def test_exact_active_owner_gets_evidence_once_not_a_second_writer(self):
        phase = self.pr_phase()
        for contract in ('existing issue owns the exact PR repair',
                         'new evidence as a comment', 'live worker',
                         'keep its owner and PR branch',
                         'never edit the live worker\'s instructions',
                         'no second tracking issue or worker',
                         'PR/blocker/head and evidence URLs/conclusions',
                         'unchanged evidence is a no-op, including comments'):
            with self.subTest(contract=contract):
                self.assertIn(contract, phase)

    def test_unowned_failure_and_independent_prerequisite_use_existing_publication(self):
        phase = self.pr_phase()
        for contract in ('uncovered actionable repair', 'one linked repair issue',
                         'Outcome, Scope, Exclusions, Acceptance, Verification and Sources',
                         'first executable action', 'owner/branch handoff',
                         'existing PR delivery line', 'independent prerequisite',
                         'reuse a shared prerequisite', 'native blockedBy',
                         'ai-planning', 'ai-ready last', 'PLAN-HANDOFF.md'):
            with self.subTest(contract=contract):
                self.assertIn(contract, phase)

    def test_repeated_scans_recheck_and_reconcile_before_writes(self):
        phase = self.pr_phase()
        for contract in ('open and closed issues', 'stable PR/blocker key',
                         'head SHA belongs in evidence, not the issue identity',
                         'Immediately before each write', 'comments',
                         'refresh PR head/base', 'ownership', 'Serialize publishers of the same PR/blocker',
                         'ambiguous', 'timed-out write', 'read back before retrying'):
            with self.subTest(contract=contract):
                self.assertIn(contract, phase)

    def test_human_paused_and_unknown_gates_are_held_with_next_input(self):
        phase = self.pr_phase()
        for contract in ('human gate', 'explicit pause', 'Held',
                         'named next input', 'resume condition',
                         'do not fabricate approval', 'meaningless executable work'):
            with self.subTest(contract=contract):
                self.assertIn(contract, phase)

    def test_publication_is_not_recovery_and_receipt_accounts_for_each_pr(self):
        phase = self.pr_phase()
        for contract in ('read back issue content, PR links, native edges and readiness',
                         'subsequent PR/check/run movement separately',
                         'issue creation is not recovery', 'one disposition per PR',
                         'repair issue or owner', 'head-bound evidence', 'next input'):
            with self.subTest(contract=contract):
                self.assertIn(contract, phase)
        workflow = (ROOT / 'docs/workflows.md').read_text()
        self.assertIn('../skills/unblock/references/blocked-prs.md#blocked-prs-owner-first-repair-records', workflow)

    def test_decides_routine_choices_and_asks_owner_gates_once(self):
        text = (ROOT / 'skills/unblock/SKILL.md').read_text()
        phase = ' '.join(text.split("## Decide, don't defer", 1)[1].split('## Recover, verify', 1)[0].split()
                         + reference('orbi-questions').split())
        for contract in ('makes this session the decision-maker for routine choices',
                         'a read-only request still wins', 'starts with `Decision:`',
                         'how to reverse it', 'Only these stay with a person: credentials and secrets',
                         'independent, fresh-context reviewer', 'one question at the end of the run',
                         'each answer authorizes only its own item', 'bounded background watch',
                         'only while a watch is actually running', 'Order repairs by how many issues',
                         'cascade in the same run', '<!-- orbi:answer:v1',
                         'a plain comment is ignored'):
            with self.subTest(contract=contract):
                self.assertIn(contract, phase)
        done = ' '.join(text.split('**Done when:**', 1)[1].split())
        self.assertIn('every routine decision is made and recorded', done)
        self.assertIn('(../SKILL.md#decide-dont-defer)', reference('owner-triage'))

    def test_decision_only_issue_and_unconsumed_answer_have_distinct_outcomes(self):
        text = ' '.join(((ROOT / 'skills/unblock/SKILL.md').read_text() + reference('orbi-questions')).split())
        for rule in ('including choices filed as `owner-task`', 'delegated decision',
                     'If the decision itself completes the issue', 'close it with evidence',
                     'latest trusted question', 'actual authenticated login',
                     'pending answer', 'success receipt', 'do not requeue by hand',
                     'Leave contract edits to Orbi', '**Resolved**', '**Merged**'):
            with self.subTest(rule=rule):
                self.assertIn(rule, text)

    def test_answer_and_dispatch_gates_precede_orbi_claim(self):
        skill = ' '.join((ROOT / 'skills/unblock/SKILL.md').read_text().split())
        delivery = ' '.join((ROOT / 'skills/unblock/references/pr-delivery.md').read_text().split())
        limits = skill.split('## Act by default', 1)[1].split('**Reconcile labels', 1)[0]
        for effect in ('no-dispatch', 'no-merge', 'answer markers', 'handoffs', 'automatic merge'):
            self.assertIn(effect, limits)
        before_claim = delivery.split('claim-pr P', 1)[0]
        for gate in ('pending answer', 'success receipt', 'amended contract',
                     'fresh ownership', 'claim, push or handoff'):
            self.assertIn(gate, before_claim)

    def test_pr_repair_precedes_gap_publication_and_routes_by_ownership(self):
        phase = self.pr_phase()
        link = '](pr-delivery.md)'
        self.assertLess(phase.index(link), phase.index('**Cover gaps.**'))
        delivery = ' '.join((ROOT / 'skills/unblock/references/pr-delivery.md').read_text().split())
        for rule in ('standalone `/unblock`', 'read-only', 'no-merge',
                     '../../orbi/references/now.md#repair-pass', 'claim-pr P',
                     'publish-pr N', 'release-pr N', 'Orbi owns review and merge',
                     'same-repository', 'fast-forward', 'independent review',
                     'expected head SHA', 'merge queue', 'merged state', 'base branch',
                     'recheck dependents'):
            with self.subTest(rule=rule):
                self.assertIn(rule, delivery)

    def test_workflow_reference_links_exist(self):
        for name in ('skills/unblock/SKILL.md', 'skills/unblock/references/services.md',
                     'adapters/skills/unblock/SKILL.md',
                     *(str(path.relative_to(ROOT)) for path in REFERENCES.glob('*.md'))):
            source = ROOT / name
            for link in re.findall(r'\[[^\]]*\]\(([^)]+)\)', source.read_text()):
                if '://' not in link and not link.startswith('#'):
                    self.assertTrue((source.parent / link.split('#')[0]).is_file(), (name, link))


if __name__ == '__main__':
    unittest.main()
