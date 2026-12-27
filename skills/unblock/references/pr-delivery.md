# Repair and merge the existing PR

Apply this procedure to standalone `/unblock` after the
[ownership and evidence checks](blocked-prs.md#blocked-prs-owner-first-repair-records).
In read-only mode return the proposed route inline. In a supporting pass,
return to the calling coordinator. A no-merge instruction also excludes
queueing or enabling automatic merge. A no-push instruction precludes
publication of repairs. Skip claims if dispatch or the handoff is prohibited.
Before any claim, push or handoff check for a [pending answer](../SKILL.md#decide-dont-defer).
Wait for its success receipt, amended contract and fresh ownership checks.
Keep drafts, pauses and unmet human gates held. Only repair an eligible
ordinary branch or a stalled Orbi delivery you successfully claim.

## Choose one owner

- **Active or uncertain ownership.** Give an active owner new evidence once
  and observe progress. If ownership is unclear, resolve it before any write.
  A stale timestamp, branch name or green check does not release a PR.
- **Stalled Orbi delivery.** Verify the repository, base, head repository,
  delivery branch, issue and run binding. For a repairable stop use just the
  [Orbi repair pass](../../orbi/references/now.md#repair-pass) for this PR,
  with the [helper setup](../../orbi/references/now.md#steps) relative to
  the Orbi skill. Do not start its queue loop or activate a deployment.
  Run `claim-pr P` for PR number P. Use `--named` only for a user-named PR.
  Require `claimed` and matching readback before work. On refusal, conflict
  or uncertain claim, reconcile the owner. Never fall back to a direct push.
  Use the returned **issue number N** for `publish-pr N --body-file FILE`
  with the repair note or, if stopping without a repair while still holding
  the claim, `release-pr N`. Reconcile interrupted publication before either
  action. Verify the remote head and `handed_off` status. Orbi owns review
  and merge. Watch both through completion.
- **Orbi waiting for merge.** Inspect the actual maintainer action in the
  handoff. Resolve delegated prerequisites, preserve required human review
  and let Orbi resume. Do not claim an awaiting PR or override a policy hold.
- **Other Orbi PRs.** Leave review and merge with Orbi. Follow the current
  run, queue or gate and verify its result. A missing worker alone does not
  turn an Orbi PR into an ordinary PR.
- **Ordinary PR.** For an unowned or explicitly released same-repository PR
  with accepted scope, take responsibility for the bounded repair and merge.
  Verify write access, branch policy and sole ownership. For an external head
  leave branch writes with its maintainer. Review an eligible external PR
  only under the repository's trust and merge policy. Never run untrusted
  PR code with credentials.

## Repair the cause

1. Bind work to the current head and base. Check the latest failing logs,
   reproduction and unresolved review findings against acceptance. Fix a
   [red base](stale-state.md#base-red-blocks) first. For a confirmed transient
   failure, retry the affected check once if authorized. For an absent check,
   restore its expected trigger. Keep required checks and review rules intact.
2. For a code or conflict repair, use an [isolated checkout](../../shared/WORKTREE-ISOLATION.md)
   from the verified head. Preserve prior commits and tests. Merge the
   verified base normally when needed. Resolve conflicts from accepted intent.
   Keep conflicting requirements open for a decision. Reproduce a behavioral
   defect, fix it and verify the regression, failed checks and affected tests.
3. Recheck authority, ownership and both refs before publishing. Commit
   only the scoped repair. Use the claim's publisher for Orbi. For an ordinary
   PR, push a fast-forward to the same head branch with hooks enabled.
   Never force-push, rebase or open a replacement PR. Verify the new remote
   SHA and give the owner the cause, fix and check results. A changed head or
   base invalidates affected evidence. Inspect the delta and repeat only the
   affected checks and review. Stop unchanged retries.

## Finish delivery

For ordinary PRs, reuse valid independent review or obtain a fresh read-only
review of the exact diff, acceptance and checks. Give the reviewer a fresh
context and request a verdict with evidence and coverage gaps. Repair confirmed
findings. Never self-approve, dismiss reviews or resolve another person's
objections without evidence. Agent review cannot replace a required GitHub approval.

Immediately before merge, refresh the PR, head and target, ownership, linked
decisions, dependencies, checks, reviews, threads and effective protection.
Require an open, non-draft, mergeable PR, satisfied acceptance and all gates
passing on the current candidate. Missing reports and unknown eligibility
need verification. For a clean eligible ordinary PR, merge now using the
repository's allowed method and expected head SHA. Use the required merge queue
where configured. Never bypass protection or ask again for an authorized merge.

Use [bounded waits](../SKILL.md#decide-dont-defer) for checks, queue progress
and Orbi handoffs. On timeout or rejection, read back the PR and destination
before acting again. Report a queued or pending result separately. For every
route verify GitHub's merged state, merged head, merge commit and inclusion
in the intended base branch. Use the actual landing commit for squash or rebase
merges. Then recheck dependents and remaining PRs against the new base in this
run. Leave incomplete acceptance open with the exact missing evidence.
