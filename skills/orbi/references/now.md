# Session delivery: `/orbi now`

Branch-only detail for `/orbi now`. Load it only for that action.

`/orbi now` lets the current host session do the work of one Orbi worker. The
session claims one ready issue, implements it and opens its PR. Then it hands
the PR to Orbi, and Orbi does the independent review, CI fixes and merge under
the normal gates. The session never reviews or merges its own PR.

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
| `now` | Claim the issue Orbi would claim next: `p0`, then `bug`, then the rest, oldest first. |
| `now #N` | Claim issue N. |
| `now --dry-run` | Run only `pick` and show the issue; change nothing. |

One issue per invocation. A read-only, no-write or no-push restriction allows
only `pick`.

## Steps

Run the helper as `python3 -B <this-skill>/scripts/orbi_now.py [--repo OWNER/NAME] --json ACTION`.
Without `--repo` it uses the `origin` of the current checkout.

1. **Pick.** Without `#N`, run `pick`. If the status is `empty`, report the
   skipped issues and their reasons, then stop.
2. **Claim.** Run `claim N`. On `refused` or `conflict`, report `error` (or
   `next_action`) and `fix`, then stop. Do not change labels by hand to force a
   claim, and do not work on an issue that Orbi or another session owns.
3. **Prepare.** Read the issue with its comments (`gh issue view N --comments`)
   and the repository instructions (`AGENTS.md`, `CLAUDE.md`). Use the issue's
   Outcome, Scope, Exclusions, Acceptance and Verification as the contract.
   Create a worktree with the host's own tool and the user's placement rules.
   In it, work on a local branch with another name, never `<branch>` itself:
   `git fetch origin <base> && git switch -C orbi-now-N origin/<base>`.
   Orbi's deployment can share this repository's Git directory, and Git does not
   let Orbi create its worktree on a branch that a local worktree has checked out.
4. **Implement.** Stay inside Scope and Exclusions. Add or change tests for each
   Acceptance item. Run the issue's Verification commands and the affected tests.
   A failed check is not done: fix it, or release the issue (step 7).
5. **Publish.** Commit with the repository's conventions, then
   `git push -u origin HEAD:<branch>`. Keep hooks on; never force-push. Open one PR
   from `<branch>` to `<base>` with the issue title. The body lists the checks
   that ran and their results, and includes both lines from the claim receipt's
   `pr_body_must_include`: `Fixes #N` and the claim's `<!-- orbi:run=… -->`
   marker. Orbi rejects a PR without them.
6. **Hand off.** Run `handoff N`. It confirms the one open PR from `<branch>`,
   its `Fixes #N` and run marker, and that no local worktree has `<branch>`
   checked out, then puts `ai-ready` back and removes `ai-in-progress`. Orbi adopts the PR on
   its next tick.
7. **Release.** To stop without a PR, run `release N`. It gives the issue back
   to Orbi. If the branch was pushed, Orbi continues from it.

## Receipt

Report the issue, branch, PR link, checks with results, and the helper's final
status: `handed_off` or `released`. A handoff is not a delivery. The issue is
done when Orbi merges the PR; `/orbi status` shows the pickup.

If the session stops between claim and handoff, the issue stays
`ai-in-progress` with the claim comment. Run `release N`, or replace
`ai-in-progress` with `ai-ready` by hand, to give it back to Orbi.

## Boundaries

- One writer per issue: never claim an issue with an Orbi or session owner, an
  open native blocker, an existing delivery branch, or a hold label
  (`ai-blocked`, `ai-epic`, `ai-planning` and the other delivery states).
- No review, approval or merge of the session's own PR. No change to scheduling,
  units or deployments: `now` is not `start` or `update`.
- Release, content-only and ops tasks stay with Orbi.
