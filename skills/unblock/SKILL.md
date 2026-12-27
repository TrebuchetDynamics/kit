---
name: unblock
description: "Resolve issue decisions, fix PRs and merge eligible PRs."
license: MIT
---

# Unblock

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Use the [GitHub handoff](../shared/PLAN-HANDOFF.md)
for issue contracts and publication.

`/unblock [repo|all]` recovers the current repository by default. `all` means only the
repositories in local Orbi deployment configs. `/unblock read-only` returns the cause,
evidence and proposed repair inline. Editing this skill does not invoke recovery.

## Act by default

Standalone `/unblock` authorizes in-scope decisions, issue updates, comments, scoped
labels, PR repairs, normal pushes to the existing PR branch and eligible merges.

- Read-only, audit, dry-run, planning-only and questions-only return proposals and write
  nothing.
- No-push, no-dispatch and no-merge limits cover indirect effects too. Withhold answer
  markers, labels, pushes or handoffs that could trigger a dispatch or automatic merge.
- A supporting pass inherits its caller's limits. The
  [Orbi unblock pass](../orbi/references/now.md#unblock-pass) returns PR work to its
  coordinator.
- GitHub Issues are the only backlog and Orbi the only executor. This invocation does not authorize enabling Orbi, clearing a pause or starting another implementer.
- Preserve existing tasks, worktrees, attempts and recovery evidence.

**Reconcile labels after fixing the cause.** Re-read the issue, latest attempt, linked PR,
dependencies and labels first. If another worker claimed it, leave its state alone. With
`owner-task` issues set aside, route base-red blocks only to
[base-red recovery](references/stale-state.md#base-red-blocks), even when `ai-planning` also applies.

- `ai-planning` → `ai-ready`: verify scope, acceptance, checks, native dependencies and the
  complete batch. Do not race the publishing planner. Unresolved intent or an
  explicit no-dispatch request holds publication.
- `ai-blocked` → `ai-ready`: verify that the cause is fixed and a same-issue retry is
  safe. With an open Orbi PR, use its `ai-fix-needed` handoff instead. For an owner's
  local-only commit, use the [candidate handoff](references/handoffs.md#hand-off-a-local-candidate).
- If both labels apply, require both conditions. Publish `ai-ready` last. Confirm readiness before
  removing resolved state labels. Preserve unrelated labels, read back the result and
  check for pickup.

Never dispatch epics, explicit pauses or human acceptance. If a PR already owns the fix,
route the repair there.

Example: a push times out. Compare the retained commit with the remote ref. If it landed,
resume at the next step. If it is absent, push that exact commit again with hooks enabled.
If the remote diverged, keep both heads and reconcile with the owner. A timeout never
authorizes a force-push.

## Decide, don't defer

Invoking `/unblock` makes this session the decision-maker for routine choices within the
accepted outcome. As always, a read-only request still wins.

- **Decide now.** Resolve every delegated choice, including choices filed as `owner-task`.
  Apply explicit answers and standing delegations first, then policy, code and tests. When
  several options fit, choose the smallest reversible one. If binding decisions conflict,
  hold only the affected choice. A recommendation alone is no grant.
- **Record once.** Refresh the issue and reuse a matching answer. Post one comment that
  starts with `Decision:` and gives the choice, evidence, effect and how to reverse it.
  Label a delegated decision as the agent's call, and cite owner approval separately. If the decision itself completes the issue, close it with evidence and
  recheck its dependents.
- **Orbi questions.** For an `open_question`, follow [answer an Orbi question](references/orbi-questions.md)
  before writing: a plain comment is ignored.
- **Owner-only gates.** Only these stay with a person: credentials and secrets, spending or plan
  changes, licence or legal acceptance, production deployment or data deletion, explicit
  pauses, merges reserved for a named person, and a new product direction or
  unaccepted proposal (it keeps `ai-planning`). Do every preparatory step, then name the exact
  action left. An answer cannot replace a required signature or external action.
- **PRs.** Repair through the merge result. Use an independent, fresh-context reviewer for
  the exact candidate.
- **Ask once, batched.** Put the owner-only decisions in one question at the end of the run,
  each with a recommendation and its effect on dependent work. Act on the answers in the
  same session; each answer authorizes only its own item.
- **Running checks.** Do independent work, then use a bounded background watch (30 minutes
  at most) and act on the result. Say "I'll report when it finishes" only while a watch is actually running.
- **Critical path first.** Order repairs by how many issues each one unblocks, then cascade in the same run.

## Recover, verify, continue

1. **Bind and inventory.** For `all`, run
   `timeout 15m python3 -B <this-skill>/scripts/inventory.py --json`. Use `repositories` as
   the scope, and `owner_tasks` items and `untriaged_issues` for [triage](references/owner-triage.md#owner-tasks-and-untriaged-issues).
   Report [inventory gaps](references/inventory.md). For one bound `repo=OWNER/REPO`:

   ```sh
   timeout 60 gh api --paginate --jq '.[] | select(.pull_request == null) | {number, html_url, created_at, labels: [.labels[].name]}' \
     "repos/$repo/issues?state=open&per_page=100"
   ```

   - Read all open issues and PRs, not only `ai-blocked`. Missing labels and failed checks
     hide stalled work.
   - Send `owner-task` issues and issues with no `ai-*` label to triage. Keep them out of the worker repairs (requeue, base-red and PR repair). Count owner tasks and find the oldest.
   - Read worker issues, dependencies, linked PRs, checks and actual ownership. Use
     read-only `orbi status` and `orbi doctor` if installed. A failed read is unavailable
     evidence, not an empty queue.
2. **Diagnose.** Read policy, accepted scope, latest attempts and the failed operation's
   log. Distinguish a dependency, active ownership, a failed check, missing external input
   and an explicit pause. Check same-issue recovery first: retain its
   candidate, findings, budgets and coordinator; do not create replacement work. Record a
   routine repair choice as `Standing policy:` where useful. Never fabricate an owner
   answer, waiver or live qualification.
3. **Repair.** Load only the branch that matches the cause:

   | Cause | Procedure |
   | --- | --- |
   | Closed issue with stale labels, or a base-red block | [Stale issue state](references/stale-state.md#stale-issue-state) |
   | Open PR, green or not | [Owner-first repair](references/blocked-prs.md#blocked-prs-owner-first-repair-records) |
   | Requirements changed after an attempt | [Hand back on the same issue](references/handoffs.md#changed-requirements-hand-back-on-the-same-issue) |
   | Finished commit that was never pushed | [Candidate handoff](references/handoffs.md#hand-off-a-local-candidate) |
   | Owner task, or no `ai-*` label | [Triage](references/owner-triage.md#owner-tasks-and-untriaged-issues) |
   | Service or timer | [Service boundaries](references/services.md) |

   Keep one writer per checkout. Never replace an active worker's instructions. Reuse
   valid exact-source checks and rerun invalidated ones. Keep acceptance, affected checks,
   independent review and PR gates.
4. **Verify.** Run the affected checks and required review, then inspect consumption of the
   repair. Observe the expected transition in the issue, PR, checks or run; do not claim success
   from an edited label or a saved plan. A known pending operation is unfinished recovery: inspect it
   within a bounded wait and do not loop unchanged retries. Do not create backlog work to
   keep a deployment busy.

For an owner-only gate, ask the smallest concrete question. Continue independent repairs.
A planning closure or an evidenced wait is not recovery.

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| "Restarting fixes every stall." | Repair the cause and preserve pauses. |
| "I saved the answer, so it is unblocked." | An issue edit is not executed recovery. |
| "The user should decide this." | Decide routine choices. Batch only owner-only gates. |
| "The PR is green, so ask for a merge." | Check the gates and merge an eligible PR in this run. |

## Red Flags

- Clearing ownership, retry history or failed evidence to make status green.
- Releasing a pause, weakening acceptance or competing with an issue's owner.
- Counting a repair ticket, push or queue admission as a merge.

## Boundaries

- Use `/orbi status` for status only and the planners for missing intent.
- Read-only/audit/questions-only requests mutate no files, issues, labels or services.
- Do not restart paused services, kill competing sessions, delete runtime state or change
  credentials, approval policy, spend grants or security defaults.
- Production operations and publication outside this scope need their own authority.

**Done when:** every scoped cause has an observed disposition, every routine decision is made and recorded, each eligible PR
has a verified merge or an exact outstanding gate, and owner decisions were asked once.
Use these outcomes under the [Definition of Done](../shared/DEFINITION-OF-DONE.md):

- **Resolved**: a completed decision. **Merged**: a verified merge.
- **Recovered** only when work consumed the repair and continued. Otherwise say
  "No work resumed."
- **Idle** only for a confirmed empty Orbi queue. **Blocked** for unfinished work with its
  exact gate.

**Receipt:** decisions with sources, transitions, repairs and checks per repository; PR
links, reviewed heads, merge SHAs or gate, owner and next action. Report
`Owner tasks: N` separately with the oldest issue link and creation date, and give each triaged issue its disposition.
If the inventory failed, report coverage unavailable rather than a zero count.
