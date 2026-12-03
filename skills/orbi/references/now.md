# Session delivery: `/orbi now`

Branch-only detail for `/orbi now`. Load it only for that action.

`/orbi now` lets the current host session work like an Orbi worker through the
ready queue. For each issue, in turn, the session claims it, implements it and
opens its PR, then hands the PR to Orbi. Orbi does the independent review, CI
fixes and merge under the normal gates. The session never reviews or merges its
own PR, and it implements one issue at a time (at most two claims, see below), so
Orbi stays free to take the others.

The [helper](../scripts/orbi_now.py) does the GitHub steps the same way every
time. It uses Orbi's own labels and branch name, so Orbi does not start a second
implementation:

- Orbi's ready scans skip `ai-in-progress`. Its restart scan resumes only runs
  whose worktree its deployment holds, so it leaves a session claim alone.
- When Orbi claims an issue and finds an open PR on its delivery branch
  `orbi/<owner>-<repo>-issue-<N>`, it skips implementation and reviews that PR.

## Arguments

| Public skill arguments | Meaning |
| --- | --- |
| `now` | Work through the ready queue in Orbi's order (`p0`, then `bug`, then the rest, oldest first) until no issue can be claimed. |
| `now --max N` | Stop after N issues are handed off or released. |
| `now #N` | Do only issue N. |
| `now --dry-run` | Run only `pick` and show the next issue; change nothing. |

A read-only, no-write or no-push restriction allows only `pick`. The user can
stop the loop at any time; finish or release the current issue first.

## Steps

Run the helper as `python3 -B <this-skill>/scripts/orbi_now.py [--repo OWNER/NAME] [--config PATH] --json ACTION`.
Without `--repo` it uses the `origin` of the current checkout. For `base_branch`
and `active_milestone`, repository policy overrides the deployment config that
`/orbi status` binds for the repository (or `--config`). A broken deployment config
that names the repository stops the helper instead of falling back to defaults.
Only repository policy sets `dispatch_label`: use the repository's `.github/orbi.toml`
(or its configured repository policy path). An absent policy or key defaults to
`ai-ready`; a `dispatch_label` in the host `orbi.toml` is ignored.

Repeat steps 1–6 for one issue at a time. Keep a list of the issues this run
released and pass it to `pick --skip`.

1. **Pick.** Without `#N`, run `pick --skip <released>`. If the status is
   `empty`, the loop is done: go to the receipt.
2. **Claim.** Run `claim N`. On `refused` or `conflict`, note `error` (or
   `next_action`), add N to the skip list and go back to step 1; with `#N`, the run
   ends there: report it. A `conflict` issue is Orbi's: never release or hand it
   off. Claim only through the helper; an issue that Orbi or another session owns
   stays theirs.
3. **Prepare.** The claim receipt's `issue_body` is the contract: its Outcome,
   Scope, Exclusions, Acceptance and Verification are all present before you
   start; if one is missing, release N (step 6) and continue. Read the repository instructions (`AGENTS.md`, `CLAUDE.md`). Create a
   worktree with the host's own tool and the user's placement rules, on a local
   branch named `orbi-now-N`:
   `git fetch origin <base> && git switch -C orbi-now-N origin/<base>`.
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
running, you may claim and prepare the next issue: hold at most two claims, and
publish them in claim order.

**Re-check ownership before each heavy step.** Orbi keeps running while the
session works. Before you start a full test run, repair a PR or rebuild on a new
base, re-read the issue's labels and open PRs (`gh issue view N --json labels,state`
and `gh pr list --head <delivery-branch> --state all`). If the issue is closed,
labelled `ai-merged`, or has an Orbi-opened PR you did not hand off, stop: the work
is Orbi's. Drop the local change, push nothing and report it. Never repair or
rebase a PR the session did not publish; Orbi's own review loop repairs it.

**Respect machine load.** Orbi workers share the host. Before a full local suite,
read `/proc/loadavg`; if the 1-minute load exceeds the CPU count (`nproc`), run only
the tests the change can affect, and never keep two suite runs going at once. Stop a
run whose result is no longer needed instead of letting it finish.

`handoff N` does step 5's last part alone, for a PR you opened by hand.

## Known failures

| Symptom | Cause and action |
| --- | --- |
| `GraphQL: API rate limit already exceeded` while the budget shows room | GitHub refuses bursts from this account (Orbi deployments share it). `publish` uses REST; for other reads wait a few minutes, then retry once. |
| `cannot force update the branch … used by worktree` in Orbi's failure comment | A local worktree holds the delivery branch. Rename it to `orbi-now-N` or remove the worktree, then put `ai-ready` back. |
| `PR body is missing the stable run marker` in Orbi's failure comment | The PR body lacks the claim's marker or `Fixes #N`. Run `publish N` again, or add both lines by hand. |
| `Connection reset by peer` from `claim` | The branch check failed before any write. Retry once. |
| Orbi merged the issue while the session was still repairing it | The session worked on an issue it had not claimed, or skipped the ownership re-check. Drop the local work, push nothing, and claim only through `claim N`. |
| A worktree guard refuses a `git commit` | It cannot verify a long inline message. Write the message to a file and use `git commit -F FILE`, one Git command per call. |

## Receipt

Report one row per issue: the issue, PR link, checks with results, and the
helper's final status (`handed_off`, `released`, `conflict` or `refused`), then why the loop
stopped: empty queue, `--max` reached, or the user stopped it. A handoff is not
a delivery. An issue is done when Orbi merges its PR; `/orbi status` shows the
pickup.

After Orbi merges a handed-off PR, remove that issue's worktree and its local
`orbi-now-N` branch (`git worktree remove PATH`, then `git branch -D orbi-now-N`);
a squash or rebase merge leaves the branch looking unmerged, so check the PR's
merged state, not the branch. Never merge `orbi-now-N` into the base yourself.

If the session stops between claim and handoff, the issue stays
`ai-in-progress` with the claim comment. Run `release N`, or replace
`ai-in-progress` with `ai-ready` by hand, to give it back to Orbi.

## Boundaries

- One writer per issue: claim only an unowned `ai-ready` issue with no open
  native blocker, no delivery branch and no hold label (`ai-blocked`, `ai-epic`,
  `ai-planning` and the other delivery states).
- The session writes only its delivery: the `orbi-now-N` branch, its push to the
  delivery branch, and one PR per issue. Orbi reviews, approves and merges it.
- Scheduling, units and deployments stay as they are: `now` is not `start` or
  `update`. Release, content-only and ops tasks stay with Orbi.

**Done when:** the loop stopped for a stated reason (empty queue, `--max`, the
user, or one `#N`) and every issue this run claimed is `handed_off`, `released`
or `conflict` (left to Orbi), with its PR link and checks in the receipt.
