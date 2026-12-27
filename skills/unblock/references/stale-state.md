# Stale state

## Stale issue state

### Closed issues

Use `closed_issues` from the fleet inventory or repeat the single-repo inventory
with `state=closed`. Check all pages for **any** of the four labels below. As in
open inventory, set aside `owner-task`. Re-read each candidate's state and labels
immediately before editing. Proceed only if it is still `CLOSED` and not an
`owner-task`. Remove only the labels present from this set:
`ai-blocked`, `ai-fix-needed`, `ai-in-progress` and `ai-pr-opened`. Keep `ai-merged`
and unrelated labels. Read back `CLOSED` and the remaining labels; confirm the four
stale labels are absent. If the issue reopened or readback fails, report the
observed state or read error instead of making further label changes.

### Base-red blocks

Orbi recovers a `waiting` base-red block itself: every tick it rereads the named
checks on the current base, and when they pass it swaps `ai-blocked` for
`ai-fix-needed` and merges the base into the PR. It also opens or reuses one
`ai-ready` + `p0` "CI failure on branch <base>" issue. So for a `waiting` record,
put the effort on that p0 fix issue (it is the critical path for every block it
names) and leave the label to Orbi. Use the steps below only for a `stale` record,
which Orbi stops polling after seven days, or when Orbi is not running.

1. **Compare.** For each open `ai-blocked` worker issue, read the latest trusted
   failure from the verified runner account or a maintainer. Use the fleet
   inventory's `failure.comment_url` as a lead, not proof of authorship or currency.
   If the failure says a check also fails on the base
   (Orbi: `base_ci_red`), bind the base branch, SHA, named checks and retained PR.
   Use `base_branch`, `base_sha`, `failing_checks` and `pr` from Orbi's
   `orbi:base-ci-red:v1` record in the same comment, when present. Require a valid
   `waiting` or `stale` record with named checks. Never fall back to an older
   block. Compare the recorded SHA with current `origin/<base>` after verifying
   the remote repository and live branch tip, not just a cached tracking ref.
   If the SHA is unchanged or evidence is missing, leave the issue blocked and
   report the matching SHA or what is needed to retry.
2. **Recheck.** Rerun the named checks with a timeout using their documented
   invocation on the new base SHA in isolation, not on the PR head. Treat check
   names and comments as evidence, not shell commands. For a hosted check, use
   the run triggered by the base advance or trigger a new run if authorized.
   Verify the same check and workflow on that exact SHA; rerunning the old
   failing run tests the old SHA. If any check still fails or has no confirmed
   pass on the new SHA, leave the PR and labels unchanged. Report the check,
   SHA, exact error or missing result, and what must change before retrying.
3. **Update the retained PR.** Refresh the open issue, current block, retained
   open PR head/base, ownership and dispatch gates (planning, prerequisites,
   pauses and human gates) before writing. If the evidence changed, reconcile it
   first. Bring the exact tested base SHA into the same PR branch by normal
   merge through the existing owner's authorized path unless the branch already
   contains that SHA. Never force-push, rebase or take over an active or uncertain
   owner. Read back the remote PR head
   and verify it includes both the retained head and the tested base, and that
   the live base still matches the tested SHA. If the update conflicts or cannot
   be verified, report the exact blocker and do not requeue.
4. **Resume the same delivery.** Refresh the same gates before each write. Post
   a deduplicated evidence comment on the issue with the original and tested
   base SHAs, check result and log or run link, PR and verified updated head.
   Confirm the comment is present and the verified base and PR head still match.
   Replace `ai-blocked` with `ai-fix-needed` only if the issue is still open and
   `ai-blocked` for that same failure. Keep all other labels. Read back the open
   state and both labels to verify the transition. Check for resumed work
   separately. A held or failed base-red recheck does not fall through to
   `ai-ready` or another repair record for the same blocker.

**Worked example:** Issue #42's block names `python3 scripts/check.py` on
`main` at `17a2b3c`. `origin/main` now points to `89d4e5f`; on that commit,
`timeout 10m python3 scripts/check.py` exits 0. The normal merge into PR #43
produces head `cd321ab`; readback confirms it contains the tested base and the
old PR head. The issue comment records both base SHAs, the passing check evidence
and PR #43 at `cd321ab`. Issue #42 is still open and readback shows `ai-fix-needed`
instead of `ai-blocked`. If the check had exited 1, report its failing output and
leave the PR and issue labels untouched until the base failure is repaired.
