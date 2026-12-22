# Session delivery: `/orbi now`

Branch-only detail for `/orbi now`. Load it only for that action.

`/orbi now` lets the current host session work like an Orbi worker through the
ready queue. For each issue, in turn, the session claims it, implements it and
opens its PR, then hands the PR to Orbi. Orbi does the independent review, CI
fixes and merge under the normal gates. The session never reviews or merges its
own PR, and it implements one issue at a time (at most two claims, see below), so
Orbi stays free to take the others.

When no issue is ready, the session does not stop. It runs an
[unblock pass](#unblock-pass) to make held work ready, and a
[repair pass](#repair-pass) that fixes stalled Orbi PRs (red checks, merge
conflicts, `ai-fix-needed` or `ai-blocked`) and hands each one back to Orbi's
review loop.

The [helper](../scripts/orbi_now.py) does the GitHub steps the same way every
time. It uses Orbi's own labels and branch name, so Orbi does not start a second
implementation:

- Orbi's ready scans skip `ai-in-progress`. Its restart scan resumes only runs
  whose worktree its deployment holds, so it leaves a session claim alone.
- When Orbi claims an issue and finds an open PR on its delivery branch
  `orbi/<owner>-<repo>-issue-<N>`, it skips implementation and reviews that PR.

## Arguments

For `now help` or `now --help`, show the table and stop without running tools.
Reject unknown options, missing targets after `fix`, multiple targets and
nonpositive or noninteger limits before any claim. Accept a number, `#N` or a
GitHub link for the current repository. Pass links intact to the helper and
quote targets in the shell so `#` stays literal.

| Public skill arguments | Meaning |
| --- | --- |
| `now` | Work through the ready queue in Orbi's order (`p0`, then `bug`, then the rest, oldest first). When it is empty, run the unblock pass and the repair pass, then pick again, until none of the three has work. |
| `now --max N` | Stop after N issues or PRs are handed off or released. |
| `now #N` | Do only issue N, starting at step 2. This can [release a complete plan](#boundaries). |
| `now fix #P` or `now fix <PR link>` | Repair only PR P (the [repair pass](#repair-pass) for one PR). |
| `now --no-repair` | Work only the ready queue, as before: no unblock or repair pass. |
| `now --dry-run` | Preview the next action or the exact target without writing. |

For `--dry-run` or any read-only, no-write or no-push restriction, use only
the read commands below. Show the target, link and reason to proceed or stop.
Never claim, unblock, prepare a worktree or fall back from a named target.

- `/orbi now #42 --dry-run` runs `pick '#42'`. Report any planned `promotion` and claim.
- `/orbi now fix #75 --dry-run` runs `pick-pr '#75'`. Naming a PR allows a
  review fix even when checks are green.
- `/orbi now --dry-run` runs `pick`. On `empty`, unless `--no-repair` is set,
  explain that unblocking comes first and show the repair candidate from `pick-pr`.

The user can stop the loop at any time. Finish or release the current claim first.

## Steps

Run the helper as `python3 -B <this-skill>/scripts/orbi_now.py [--repo OWNER/NAME] [--config PATH] --json ACTION`.
Without `--repo` it uses the `origin` of the current checkout. For `base_branch`
and `active_milestone`, repository policy overrides the deployment config that
`/orbi status` binds for the repository (or `--config`). A broken deployment config
that names the repository stops the helper instead of falling back to defaults.
Only repository policy sets `dispatch_label`: use the repository's `.github/orbi.toml`
(or its configured repository policy path). An absent policy or key defaults to
`ai-ready`; a `dispatch_label` in the host `orbi.toml` is ignored.

The picker queries each priority oldest first, expanding from 200 to 1,000
results and skipping duplicates. At the search ceiling it reports incomplete
coverage. It skips assigned issues and `owner-task` even with a queue label.

Repeat steps 1–6 for one issue at a time. Keep a list of the issues this run
released and pass it to `pick --skip`.

1. **Pick.** Without `#N`, run `pick --skip <released>`. If the status is
   `empty`, run the [unblock pass](#unblock-pass) and the
   [repair pass](#repair-pass); with `--no-repair`, go to the receipt.
2. **Claim.** For a queue pick, run `claim N --from-queue` even after unblocking.
   Only when the user named issue N, run `claim N`. Report any `promotion` with
   the claim. On `refused` or `conflict`, relay the reason and `fix` or `next_action`.
   Stop for a named request; otherwise add N to the skip list and return to step 1.
   A `conflict` issue is Orbi's: never release or hand it off.
3. **Prepare.** The claim receipt's `issue_body` is the contract: its Outcome,
   Scope, Exclusions, Acceptance and Verification are all present before you
   start; if one is missing, release N (step 6) and continue. Read the repository instructions (`AGENTS.md`, `CLAUDE.md`). Create a
   worktree with the host's own tool and the user's placement rules, on a local
   branch named `orbi-now-N`:
   `git fetch origin <base> && git switch -c orbi-now-N origin/<base>`.
4. **Implement.** Stay inside Scope and Exclusions. Each Acceptance item gets a
   test that goes **red** on the base commit and green with the change: run it
   against the original file before you trust it. Then run the issue's
   Verification commands and the affected tests. The step is done when every
   new test has gone red then green and every check passes; otherwise fix it, or
   release the issue (step 6) and continue with the next one.
5. **Publish.** Commit with the repository's conventions. Write the PR
   description (the change and each check with its result) to a file, then run
   `publish N --body-file FILE` from the issue's worktree, on `orbi-now-N`; the
   helper refuses another branch or a branch with no new commits. It pushes `HEAD` to `<branch>` with hooks on,
   opens the PR through the REST API with `Fixes #N` and the claim's run marker
   added, and hands it off. Done when its status is `handed_off`; on `refused`,
   apply its `fix` and run it again.
6. **Release.** To stop without a PR, run `release N`. It gives the issue back
   to Orbi. If the branch was pushed, Orbi continues from it. Add N to the skip
   list.

After step 5 or 6, go back to step 1, unless the run was for one `#N` or has
reached `--max`. While only the current issue's full test suite is still
running, prepare a second claim only if both fit under `--max` and the user
did not name a target. Count active claims against the remaining limit.
Publish in claim order. If a local branch already exists, preserve it and its
worktree. Stop to verify ownership before resuming any work there.

**Re-check ownership before each heavy step.** Orbi keeps running while the
session works. Before you start a full test run, repair a PR or rebuild on a new
base, re-read the issue's labels and open PRs (`gh issue view N --json labels,state`
and `gh pr list --head <delivery-branch> --state all`). If the issue is closed,
labelled `ai-merged`, or has an Orbi-opened PR you did not hand off, stop: the work
is Orbi's. Preserve the local change, push nothing and report it. Repair a PR the
session did not publish only after `claim-pr` holds it (see the
[repair pass](#repair-pass)), and never rebase or force-push it.

**Respect machine load.** Orbi workers share the host. Before a full local suite,
read `/proc/loadavg`; if the 1-minute load exceeds the CPU count (`nproc`), run only
the tests the change can affect, and never keep two suite runs going at once. Stop a
run whose result is no longer needed instead of letting it finish.

`handoff N` does step 5's last part alone, for a PR you opened by hand.

### Unblock pass

Run it once each time `pick` comes back `empty`. Follow [`/unblock`](../../unblock/SKILL.md)
for this repository only: answer Orbi questions, finish or requeue open blockers,
triage untriaged issues and requeue `ai-blocked` work whose cause is fixed.

- Leave `ai-planning` in place. Report that only an explicit `/orbi now #N`
  can release it in this workflow. Neither a scan nor this pass is that request.
- An `ai-blocked` issue whose fix is a change to its open PR goes to the repair
  pass; do not requeue it by hand.
- Owner-only gates stay with the owner: collect them for the receipt and keep
  going.

Then run `pick` again. If the pass made an issue ready, go back to step 2.

### Repair pass

For `now fix #P`, skip step 1 and run `claim-pr P --named` directly. Stop on
refusal or conflict and report the reason. For queue work, start at step 1 after
the unblock pass. Repeat for one PR
at a time and keep a list of PRs this run released, for `pick-pr --skip`.

1. **Pick.** Run `pick-pr --skip <released PRs>`. It returns the oldest open PR
   on an Orbi delivery branch whose issue Orbi stopped: `ai-blocked` first, then
   `ai-fix-needed`, then `ai-pr-opened` with failing checks or a merge conflict.
   It skips PRs that Orbi is still reviewing with nothing red, `ai-awaiting-merge`,
   human review, `ai-in-progress`, a worker start in the last 30 minutes, and a
   block on a red base that Orbi re-checks itself (fix the base issue instead).
   If it returns `empty`, the pass is done.
2. **Claim.** Run `claim-pr P` (add `--named` when the user named the PR, so a
   review finding on a green PR can be fixed). The claim adds `ai-in-progress`
   and `ai-blocked` and records the issue's earlier labels: every Orbi scan
   (ready, restart and opened-PR resume) skips `ai-blocked`, so no worker takes
   the PR while the session works. In queue mode only, on `refused` or `conflict`, add P to the skip
   list and go back to step 1.
3. **Repair.** Create a worktree on a local branch `orbi-now-N` (N is the issue)
   from the PR head: `git fetch origin <branch> && git switch -c orbi-now-N origin/<branch>`.
   Read the failing checks' logs, the conflict, or the latest review and failure
   comments, and fix the cause inside the issue's Scope. Resolve a conflict with
   `git merge origin/<base>`, not a rebase. Each fix of behavior gets a test that
   goes red before and green after; then run the failing checks and the affected
   tests locally. On a cause outside the PR, such as a red base, credentials or
   an owner decision, release it (step 5).
4. **Publish.** Commit, write a short repair note (cause, change, each check with
   its result) to a file, then run `publish-pr N --body-file FILE` from the
   worktree. The helper verifies the same claim comment ID and body, both
   claim labels and continued eligibility before the fast-forward push with
   hooks on and again before editing labels. On success it replaces
   `ai-in-progress` and `ai-blocked` with `ai-fix-needed` and posts the note.
   Orbi reviews and merges the PR. Done when the helper returns `handed_off`.
5. **Release.** To stop without a repair, run `release-pr N`. It rechecks
   ownership before restoring the claim's earlier labels. Add P to the skip list.

Each command checks for changes since its first read. If a check fails, stop
and reconcile the PR head, issue labels and latest claim. A successful push
can leave handback incomplete. Preserve the pushed commits and any new hold.
Do not repeat the push or override labels by hand.

After step 4 or 5, go back to step 1 unless the run was `now fix #P` or reached
`--max`. When the repair pass is empty, run `pick` once more; the loop stops when
`pick`, the unblock pass and `pick-pr` all find no work.

## Known failures

| Symptom | Cause and action |
| --- | --- |
| `GraphQL: API rate limit already exceeded` while the budget shows room | GitHub refuses bursts from this account (Orbi deployments share it). `publish` uses REST; for other reads wait a few minutes, then retry once. |
| `cannot force update the branch … used by worktree` in Orbi's failure comment | A local worktree holds the delivery branch. Check ownership and preserve any active worktree. Use a separate local branch for session work. |
| `PR body is missing the stable run marker` in Orbi's failure comment | The PR body lacks the claim's marker or `Fixes #N`. Run `publish N` again, or add both lines by hand. |
| `Connection reset by peer` from `claim` | The branch check failed before any write. Retry once. |
| Orbi merged the issue while the session was still repairing it | The session worked on an issue it had not claimed, or skipped the ownership re-check. Preserve the local work, push nothing, and claim only through `claim N`. |
| A worktree guard refuses a `git commit` | It cannot verify a long inline message. Write the message to a file and use `git commit -F FILE`, one Git command per call. |

## Receipt

Report one row per issue or repaired PR: the issue, PR link, what was done
(delivered, repaired, or unblocked and why), checks with results, and the
helper's final status (`handed_off`, `released`, `conflict` or `refused`). Then
list the owner-only gates the unblock pass found, each with its exact action,
and say why the loop stopped: no ready issue, unblock work or stalled PR left,
`--max` reached, or the user stopped it. A handoff is not a delivery. An issue
is done when Orbi merges its PR; `/orbi status` shows the pickup.

Clean up only this session's inactive worktree after verifying the merged PR.
If any check fails, changes or is uncertain, keep both the worktree and branch.
Report the path and reason.

1. Verify the handoff PR is merged. Match its repository to `origin`, its
   issue and head branch to the handoff, and its target base to the claim.
   Read the merged PR's head SHA, not the merge commit.
2. From the canonical checkout, use `git worktree list --porcelain` to confirm
   the registered path belongs to this session and matches the worktree it
   created for this issue. Verify the checkout there is on `orbi-now-N` in
   the same repository. Stop if locked, in use by an active session or runner,
   or needed for recovery. Check for open files and unfinished Git operations.
3. Require the local tip to equal the PR head SHA. Fetch the verified base
   with `timeout 60 git fetch origin "refs/heads/<base>"`. Require
   `git merge-base --is-ancestor TIP BASE` to exit zero for the local tip
   and fetched base commit IDs. Keep extra commits and unproven squash or
   rebase merges. Never merge the session branch into the base yourself.
4. At the worktree root, require `git ls-files -v` to succeed with only `H`
   tags: `assume-unchanged` and `skip-worktree` can hide tracked edits
   from status. Require empty output and success from
   `git status --porcelain --ignored --untracked-files=all --ignore-submodules=none`.
   Tracked edits, untracked files and ignored files all prevent removal.
5. Recheck these conditions immediately before cleanup. From the canonical
   checkout run `git worktree remove "PATH"` with the verified path. Only
   after success, verify the branch still points to the integrated tip and
   is unused before running `git branch -d orbi-now-N`. On doubt or failure,
   keep the branch and report why. Never force either operation.

If the session stops between claim and handoff, the issue stays
`ai-in-progress` with the claim comment. Run `release N`, or replace
`ai-in-progress` with `ai-ready` by hand, to give it back to Orbi.

For an interrupted PR repair, check the remote head, claim and labels first.
Only run `release-pr N` if no repair was pushed and this session still owns
the claim with both `ai-in-progress` and `ai-blocked`. On drift or uncertainty,
leave labels untouched and report what needs reconciliation.

## Boundaries

- One writer per issue: claim only unowned ready work with no open native blocker
  or delivery branch. `ai-paused`, `owner-task`, `ai-needs-detail`, `ai-blocked`,
  `ai-epic` and other delivery states still prevent a claim.
- Only an explicit `/orbi now #N` can release `ai-planning` on that issue. With
  no other hold or delivery PR, the helper checks the live body for nonempty
  Outcome, Scope, Exclusions, observable Acceptance, Verification and Sources.
  A missing part, Pending section, TBD, open questions or “needs decision” stops
  the claim before writes: relay `contract_incomplete` and `/kit:plan-with-me #N`.
  Otherwise the helper replaces `ai-planning` with `ai-ready` (or the configured
  queue label), comments once citing the request, then claims as usual.
- One writer per PR: repair only a PR that `claim-pr` holds for this session,
  push only fast-forwards to its branch, and never review, approve or merge it.
- The session writes only its delivery and repairs: the `orbi-now-N` branch, its
  push to the delivery branch, one PR per issue, and the label and comment
  changes the helper and the unblock pass make. Orbi reviews, approves and
  merges every PR.
- Scheduling, units and deployments stay as they are: `now` is not `start` or
  `update`. Release, content-only and ops tasks stay with Orbi.

**Done when:** the loop stopped for a stated reason (no work left in the queue,
the unblock pass or the repair pass, `--max`, the user, or one `#N` or `fix #P`)
and every issue or PR this run claimed is `handed_off`, `released` or `conflict`
(left to Orbi), with its PR link and checks in the receipt.
