---
name: push
description: "Commit, push and merge all branches and worktrees to main."
license: MIT
---

# Push

`/push` means: commit everything, merge every branch and worktree of this repository
into `main`, and push `main`. The command authorizes the whole sequence, including
finished work by other sessions and agents. No separate completion note or marker is
required, and you do not ask again between steps. Editing this skill does not invoke it.

Be quick: inventory once with the script, test the combined result once, and put
everything you left out in one short list at the end.

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).
Follow the [freshness and ownership contract](../shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership).

## Scope and limits

| Request | Scope |
| --- | --- |
| `/push` | every local branch and worktree of this repository |
| `/push here`, "this checkout only" | the invoking checkout only: skip step 3, and never read or change another worktree |
| `/push <paths or topic>` | only that work, in the invoking checkout; hold it if you cannot separate it |

- **Audit, dry run, read-only:** set `GIT_OPTIONAL_LOCKS=0`, run the inventory against
  existing refs, report the plan and stop. No fetch and no writes.
- **No commit:** deliver existing commits only. **No merge / ff-only:** fast-forward only.
- **No pull / no sync:** skip fetch; first prove that the current remote `main` is an
  ancestor of what you push. **No push:** stop after the local merge.

## Steps

1. **Look once.** Bind Git to `git rev-parse --show-toplevel`. Get the remote, main branch
   and landing route from configuration and repository policy; never guess a remote. On
   GitHub check branch protection and rulesets. Fetch, then run:

   ```sh
   python3 -B <this-skill>/scripts/push_inventory.py --base <remote>/main
   ```

   It is read-only and prints one action per worktree and per branch that is not on `main`.
   For `here`, skip the script and use `git status --porcelain=v1 -z --untracked-files=all`.

2. **Commit** in the invoking checkout and in each worktree marked `commit`, on the branch
   it has checked out. If policy forbids commits on `main`, create a branch first.
   - Include staged, unstaged, deleted and ordinary non-ignored untracked files.
   - Leave out secrets, credentials, private runtime state, ignored untracked output, nested
     worktrees, work of active or uncertain ownership, and paths under a pause or recovery
     hold. Report those paths without exposing contents.
   - Read the diff. Recheck HEAD, index bytes and file contents just before staging. If they
     changed, someone is writing: report `Save pending` and leave that worktree alone.
   - Stage explicit paths with `git --literal-pathspecs add -- <paths>`, run
     `git diff --cached --check`, and commit coherent changes with a real message.
   - For a shared index or mixed ownership, read
     [isolation](../git-commit-push/references/shared-worktree-safety.md) first.

3. **Merge.** Run the inventory again and pin the listed SHAs. Create a temporary branch
   `push/<date-time>` from the fetched `main`. Use the invoking checkout if it is yours and
   has no uncommitted tracked changes, otherwise a new worktree under repository policy.
   Merge each `merge` branch in listed order with `git merge --no-ff <sha>`, local `main` first.
   Files that you left uncommitted in step 2 do not hold back the commits on that branch.
   - `conflict`: try it last. Resolve only when both intents are clear. Otherwise run
     `git merge --abort` and report `Merge pending` with the files.
   - Skip a branch whose diff plainly breaks a test, and say why.
   - A branch whose PR is a draft, has changes requested or was closed without merging:
     leave it. One `gh pr list --state all --head <branch>` per branch is enough.
   - `stale`, `busy`, `orbi`, `locked`, `detached`, `missing`: leave them. The table below
     says why.

   If only the invoking checkout has work, skip the temporary branch:
   fast-forward with `git merge --ff-only --no-autostash --no-overwrite-ignore <remote>/main`,
   or [merge](../git-commit-push/references/pull-merge.md) both histories if they diverged.

4. **Check once and publish.** Run the repository's required checks on the combined result.
   If one branch breaks them, create a second temporary branch without it and report it. Scan
   outgoing commits for secrets.
   - Fetch again. Remote `main` must be an ancestor of the outgoing SHA. If it moved, merge
     it and rerun affected checks once; hold after a second move.
   - Push that SHA to `main` when policy allows it. Otherwise push the candidate branch, open
     its PR, wait for required checks and merge that exact head. Reviews still apply.
   - If the remote already has everything, skip publication and duplicate checks.

5. **Prove it.** Read remote `main` with `git ls-remote` and check that every selected SHA
   is an ancestor (for a squash merge, compare content). Fast-forward a clean, idle local
   `main`. Delete only the temporary branches that this run created
   (`git branch -D` is fine for a rejected one). If new eligible work
   arrived meanwhile, do one follow-up pass, then report the rest.

## What stays out

| State | Why, and what to say |
| --- | --- |
| stale | No commit for 14 days. Old branches often bring back removed code. List them and ask once, at the end, whether to merge, keep or delete them. |
| busy | A program is running there or files just changed. Name it; the next `/push` takes it. |
| open/owned by Orbi | Its coordinator reviews and merges it, even when green. |
| detached with changes | No branch to merge. Give the path and offer to save it on a branch. |
| failed/blocked | Name the failing check or pause and the next action. |
| closed-unmerged | Someone rejected it. The owner decides. |
| unavailable/unknown | Evidence is missing, for example an API failure. Hold only what depends on it. |
| already included/equivalent, merged upstream | Nothing to do. Give the count. |

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| "All means every ref, so merge the stale ones too." | A clean merge of an old branch can still undo later work. Ask once. |
| "The PR is green." | Wait for the merge and verify `main`. |

## Red Flags

Blanket staging, a full test run per branch, repeated questions, or a success claim
without the final remote readback.

## Boundaries

- Never force-push, use `git push --all`, stash, reset, rebase, or bypass a required check
  or review. Never take over an Orbi PR.
- Do not delete branches or worktrees that you did not create, release, deploy or start Orbi.
- For the current branch and its own upstream, use `/git-commit-push`.
- One blocked branch never stops the others.

**Done when:** the [delivery gates](../shared/DEFINITION-OF-DONE.md) passed, remote `main`
contains every selected commit, and each remaining branch and worktree has a reason.
Otherwise report partial progress and the exact publication blocker.

**Receipt:** Final `main` SHA and PR link, branches merged, commits made, checks run, then one
list of what was left out with the reason and next action. For `here`, give the checkout
path and say that other worktrees were not inspected. Say `NO-OP` only if nothing was left to do.
