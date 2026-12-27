# Blocked PRs

## Blocked PRs: owner-first repair records

Apply this phase during inventory and before repair/publication. Existing invocation
limits still govern: a read-only scan reports proposed dispositions without writes.
For a current base-red block, use [base-red recovery](stale-state.md#base-red-blocks) for that
blocker instead of creating or relabeling a repair issue.

1. **Snapshot.** Inspect every scoped open PR, including PRs with no linked issue.
   Record repository/PR URL, head SHA, base ref/SHA, review decision, required checks
   and their current statuses, mergeability, linked issues/native dependencies and
   live owner (issue, worker/run and branch). Bind check/run URLs, review/conflict
   evidence and observation time to the evaluated head/base. Read ownership from
   current issue comments and configured read-only Orbi diagnostics, not assignee
   or labels alone. Failed/incomplete reads or uncertain ownership mean **Unknown**:
   report the exact read error or missing evidence, next read/action and resume
   condition, with no speculative writes. Account for every PR even if unblocked.
2. **Classify.** Distinguish failed checks, missing required checks, changes requested,
   conflicts/stale heads, native dependencies, external service/transport problems,
   explicit pause, human gate and unknown causes. Pending is a wait, not failure.
   Ignore failed checks on superseded heads as current failure evidence; inspect
   the latest applicable check attempt and any required merge-result checks.
   For a missing check, confirm repository requirements, expected trigger and
   elapsed/queued state before diagnosing failure. Unknown mergeability is not a
   proven conflict. For an external outage, do not assume a code repair: identify
   the service owner and restoration signal. Mark human/paused gates **Held** with
   a named next input, responsible owner and resume condition; do not fabricate
   approval or create meaningless executable work. Keep independent repairs separate.
3. **Reconcile owner first.** Search open and closed issues, PR links, comments and
   prior repair records for this PR/blocker and any shared prerequisite. If an
   existing issue owns the exact PR repair, reuse it. Give relevant new evidence as
   a comment for a live worker; keep its owner and PR branch, and never edit the
   live worker's instructions. An unowned existing issue may receive a scoped
   evidence/contract update after fresh readback. This path creates no second
   tracking issue or worker. Closed repair records require evidence reconciliation,
   not automatic reopening or replacement. Ambiguous ownership stays Unknown.
4. **Repair and merge.** For every open PR, including a green one, follow
   [PR delivery](pr-delivery.md) under the ownership and write
   checks in this section. Repair an eligible branch now. Keep a live delivery
   with its owner. Skip gap publication for repaired, waiting or held work.
5. **Cover gaps.** Only when a repair cannot proceed on the existing line
   and executable work lacks an owner, record the remaining scope.
   For an uncovered actionable repair, create one linked repair issue
   under the [existing publication contract](../../shared/PLAN-HANDOFF.md#publication-and-dependencies).
   Include Outcome, Scope, Exclusions, Acceptance, Verification and Sources, the
   first executable action, head-bound evidence and owner/branch handoff. Name the
   PR URL and existing PR delivery line: fix there, not on a competing repair PR.
   State who coordinates/resumes that line before readiness; an issue is not
   permission to start a second implementer. Only a truly independent prerequisite
   that must land first warrants a separate delivery line. Prefer to reuse a shared
   prerequisite; link affected repair/original issues with native blockedBy edges
   where the prerequisite really blocks them, never for priority or file overlap.
   Use the existing publisher's stable keys and ai-planning construction, verify
   contracts/edges, then publish ai-ready last only for eligible unowned work.
   Keep explicit pauses and human gates held, and preserve a live issue's contract.
6. **Recheck and deduplicate.** Use a repository-scoped stable PR/blocker key across
   invocations; head SHA belongs in evidence, not the issue identity. Match semantic
   repair scope as well as keys so pre-existing unmarked work is reused. Identify
   evidence by PR/blocker/head and evidence URLs/conclusions; unchanged evidence is
   a no-op, including comments. Immediately before each write (including comments),
   refresh PR head/base, blocker state, issue content/comments, dependencies and
   ownership. Drop resolved or superseded findings; reconcile changed evidence first.
   If the owner acquired the repair, use step 3 instead of creating work. Serialize
   publishers of the same PR/blocker; if serialization or deduplication is ambiguous,
   hold the write. GitHub creation/comment writes are not atomic deduplication.
   After a timed-out write, read back before retrying; unavailable readback leaves
   the write Unknown, not failed or permission to create a replacement.
7. **Verify and receipt.** After publication, read back issue content, PR links, native
   edges and readiness under the shared handoff contract. Verify subsequent
   PR/check/run movement separately against the current head: issue creation is not
   recovery. Observe pending movement within a bounded wait, then report its exact
   unfinished gate. Report one disposition per PR (merged, queued, repaired,
   handed back, unblocked, owned repair, newly
   covered repair, prerequisite wait, pending, Held or Unknown), with every blocker,
   repair issue or owner, head-bound evidence, actual writes or no-op, and next input.
   Publication is discoverability, not pickup; retain the recovery claim limits in “Done when” of [Unblock](../SKILL.md#boundaries).
