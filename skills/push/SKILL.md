---
name: push
description: "Commit all changes here, pull, merge and push to main."
license: MIT
---

# Push

An explicit `/push` authorizes the whole sequence in this run. **Commit all
eligible changes, pull and merge verified upstream `main`, then push all
eligible commits through to remote `main`.** Include existing local commits
and released work by other authors. No separate completion note or marker
is required. Continue through the merge without asking again.
Editing this skill does not invoke it.

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).
Follow the [freshness and ownership contract](../shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership).
Use this workflow directly. Load only the linked procedures whose conditions apply.

## Restrictions

Apply caller limits before probing. The scope is the **invoking checkout only**,
even for “push all”. A path or topic limit also restricts candidate history.
Isolate attributable changes or hold an inseparable candidate.

- For audit, questions only, dry run or read-only, set `GIT_OPTIONAL_LOCKS=0`.
  Inspect existing refs and permitted remote evidence only. No writes or fetch.
- With `no commit`, deliver only existing commits. With that limit, `no merge`
  or `ff-only`, allow only fast-forward integration.
- With `no pull` or `no sync`, skip fetch and integration. Require proof of
  current destination ancestry before pushing. With `no push`, omit remote writes.

## Fast path

1. **Inventory once.** Bind commands to `git rev-parse --show-toplevel`.
   Use `git worktree list --porcelain -z` only for boundaries and placement.
   Exclude nested registered roots and their descendants before enumeration,
   reads and staging. Verify repository, main ref, fetch and push URLs and
   mappings from configuration and policy. Never guess a remote. Check branch
   policy before creating any branch. For GitHub publication check both classic
   protection and effective rulesets. Hold conflicting or unknown routes.

   Batch independent reads in parallel. Serialize Git writes.
   - Locally pin HEAD, index bytes and file contents. Inspect staged and
     unstaged diffs, submodules, ownership and unpublished history. Use
     NUL-delimited status with all untracked files. Account for both sides
     of renames, staged, unstaged, deleted and ordinary non-ignored untracked files.
   - On GitHub complete issue and PR pagination once, including remote-only
     work. Follow relevant links through merged and closed PRs. Use bodies,
     comments, labels, checks, reviews and coordinator/run evidence to bind
     candidates to owners. Deduplicate by repository and number. Record URLs,
     observation time and base/head/merge SHAs. Classify with the table below.
     Partial API coverage stays unknown. Continue independent verified work.

2. **Commit every eligible path before pulling.** Verify provenance, scope
   and actual writer inactivity under project rules. Exclude secrets, credentials,
   private runtime state, ignored untracked output, active or uncertain ownership
   and any path under a pause or recovery hold.
   Report excluded paths and reasons without exposing contents. For shared
   state or mixed eligibility use [isolation](../git-commit-push/references/shared-worktree-safety.md)
   before mutation. Preserve excluded staged entries and live edits.

   Recheck HEAD, index bytes and file contents immediately before staging.
   On drift report `Save pending`, refresh affected evidence and continue when safe.
   Stage explicit paths together with `git --literal-pathspecs add -- <paths>`.
   Include the final eligible edits to partially staged files. Keep already
   staged deletions in the expected set without adding absent paths again.
   Verify staged paths and bytes, pin `git write-tree`, scan outgoing history
   and staged changes for secrets and run `git diff --cached --check` and
   required commit checks. Recheck HEAD, paths and tree before committing.
   Commit coherent changes with their tests and docs. Verify the parent and
   tree after hooks. On drift, revalidate before continuing.
   If policy allows, save local-only work on a separate checkpoint branch
   outside outgoing history. A pending PR gate alone never blocks a safe local save.

3. **Pull once.** After saving, run `git fetch <verified-upstream>` even on a
   clean checkout. Pin the mapped upstream main SHA. Compare it with the
   selected local tip using `git rev-list --left-right --count <local>...<upstream>`.
   Before any in-place merge or final sync, refresh pins and require exclusive
   ownership, a clean index and no dirty, untracked or ignored file collisions.
   Otherwise isolate under policy or hold. Never update another checkout.
   - **Behind only.** Use `git merge --ff-only --no-autostash --no-overwrite-ignore <upstream>`.
   - **Diverged.** Reuse the fetch and [merge](../git-commit-push/references/pull-merge.md)
     both histories without rebase or autostash. Resolve only mechanical conflicts
     with clear intent. Abort an unresolved merge you started, retain saved
     commits and report `Merge pending` with affected paths and the decision needed.
   - **Ahead or equal.** Keep the local tip. A clean checkout can still need a push.

   Verify both tips and every eligible commit are included, with no unresolved
   merge or held history. If the tip already matches destination main,
   skip publication and duplicate checks. Run any required checks on incoming
   changes, then go to step 5. Reuse the fetch as readback only for the same
   verified destination.

4. **Check and publish.** Run required checks and independent review on the
   assembled change, including incoming changes. Reuse passing evidence only
   for matching tree, dependencies, tools and scope. Run independent checks
   concurrently. Use [candidate gates](../git-commit-push/references/candidate-gates.md)
   for combined slices, isolated exports or failed checks.

   Refresh destination, upstream and relevant PR ownership just before writing.
   Prove each existing target ref is an ancestor of the outgoing SHA before
   pushing. Use only a verified, permitted route. Push that SHA to the explicit
   main ref when allowed, otherwise push the candidate branch and open or reuse
   its PR. Verify its head and files. Watch required checks only. Merge that
   exact head once reviews and policy allow.
   On a moving upstream or rejected race, reconcile once through step 3
   and rerun affected gates. Hold a second advance. Never force or bypass gates.

5. **Prove delivery and finish.** Read back remote `main` after publication.
   Prove inclusion of each selected commit by ancestry or verified equivalent
   content for squash merges. Check the merged PR state when applicable.
   Recheck invoking checkout status including all untracked files and
   remaining local-only commits, even after waiting for CI.
   If new eligible work arrived, run **one follow-up pass** through steps 2–5
   with fresh ownership and baselines. Save before local sync and keep the
   previous candidate immutable. Report any further arrivals as pending.
   Fast-forward a clean invoking main when safe. Say `NO-OP` only when no work
   was needed, coverage is complete and nothing remains outstanding.

## Remote evidence

| Classification | Action |
| --- | --- |
| merged upstream | Verify merge ancestry on main and take it through the pull. |
| already included/equivalent | Cite the ancestry or content proof and skip duplicate work. |
| closed-unmerged | Preserve it and report the owner decision needed. |
| failed/blocked | Preserve recovery inputs and name the failed gate or pause and repair. |
| open/owned | Leave the PR with its coordinator even when green. Report the next gate. |
| unavailable/unknown | Identify missing pages or evidence. Hold dependent publication if ownership, protection or required review is unknown. |

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| “All means every ref.” | Account for every eligible path and commit here. Push one explicit destination. |
| “The PR is green.” | Wait for merge and verify inclusion on main. |

## Red Flags

Empty status with unpushed commits, a staged subset, blanket staging, repeated
full inventories or a missing final readback require correction before claiming success.

## Boundaries

- Use `/git-commit-push` for branch-only or pull-only work and explicit
  `/git-commit-push all` for its sweep. Never probe sibling files, status,
  activity or tips, run the sweep helper or take over an Orbi PR.
- Never use `git push --all`, force-push, stash, reset or force-stage.
  Preserve refs, worktrees, protections, task status and scheduler state.
  No cleanup, release, deployment or Orbi activation.
- Preserve blocked work and continue independent eligible delivery.

**Done when:** [delivery gates](../shared/DEFINITION-OF-DONE.md) passed, remote
`main` contains all eligible work and the final scan accounts for every path
and commit. Otherwise report partial progress and the exact publication blocker.

**Receipt:** Give the checkout path and say other worktrees were not inspected.
Summarize commits, pulled SHA, selected and final local/remote main SHAs, checks
run or reused and PR link. Include excluded or pending paths and candidate URLs
with classification, owner, reason and next action. Keep an unchanged result short.
