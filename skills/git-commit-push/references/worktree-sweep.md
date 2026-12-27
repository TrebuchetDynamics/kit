# Worktree sweep

Inventory every linked worktree. Merge only finished work within the requested scope.

Apply the [shared freshness/ownership contract](../../shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership)
before inventory. Read-only/audit never fetches or runs `--apply`. Resolve the
verified repository/base/upstream/destination under repository policy, not remote
or branch naming. A clean tree is a mechanical condition, not delivery eligibility.
Orbi-owned PRs/checkouts, live or unknown owners, failed/blocked/paused and
closed-unmerged work stay with their coordinator. Report their URL, reason and next
action; a passing check does not release ownership. Use [/push](../../push/SKILL.md)
to commit, merge and push every branch and worktree.

## Explicit sweep only

Use this procedure for explicit `/git-commit-push all`. It merges finished
clean worktrees and never commits for their owners. `/push` has its own inventory and also
covers uncommitted work and branches without a worktree. `/push here`
[does neither](../../push/SKILL.md#scope-and-limits); reading shared delivery rules does not
authorize a sweep.

## States

| State | Meaning | Sweep action |
| --- | --- | --- |
| `merged` | HEAD is already contained in the base branch | close it out if clean and idle |
| `unmerged-clean` | commits are not on the base branch, tree is clean | verify scope/completion/ownership/gates before merge |
| `unmerged-dirty` | commits are not on the base branch, and the tree has changes | report it to its owner; never commit it |
| `detached` | release or review checkout with no branch | leave it |
| `locked` | Git holds a worktree lock | leave it |
| `orbi-delivery` | an `orbi-now-N` or `orbi/<owner>-<repo>-issue-N` branch | Leave delivery and cleanup to its coordinator. A merged PR alone does not release ownership. |
| `prunable` | the directory is gone but the registration remains | report the exact `git worktree prune` command |

## Procedure

1. **Inventory read-only.** Use the first checkout from `git worktree list --porcelain`.
   Check that its current branch is the verified base. Report a mismatch without
   switching branches. Run there with optional Git writes disabled.

   ```sh
   GIT_OPTIONAL_LOCKS=0 python3 "<skill-dir>/scripts/worktree_sweep.py" . --base "<verified-base>" --json
   ```

   **Pass when:** every linked worktree has a state. Inspect `idle_minutes`
   in the JSON. A missing age or a zero count on an uninspected checkout
   does not establish inactivity or cleanliness.
2. **Triage.** Count the states and verify ownership separately. Recent activity
   (default 5 minutes) can indicate a live writer. Inventory reports age, while
   only an apply attempt can return `skipped`. Preserve dirty work and report
   its paths to the owner.
   **Pass when:** each non-candidate names its reason and its next step.
   **Audit or dry run:** go directly to step 6. Report the proposed dispositions.
3. **Merge the eligible candidates.** Refresh relevant PR/ownership evidence and
   verify pinned source/base/destination immediately before integration. Include
   landed changes via verified upstream using [normal sync](pull-merge.md), then
   reconcile affected checks/review if inputs moved. Never use an open PR head.
   `--apply` is only usable when its entire selected inventory is eligible: the
   helper's clean/age checks do not establish coordinator release.
   Only for an authorized merge of a fully eligible inventory, run
   `python3 "<skill-dir>/scripts/worktree_sweep.py" . --base "<verified-base>" --apply`.
   For mixed eligibility, use the manual merge path on eligible pins only,
   leaving worker checkouts untouched. Merge clean candidates one at a time,
   oldest commit first, with `git merge --no-ff <sha>` of the exact commit it classified.
   On conflict the helper attempts `git merge --abort`. Check that no merge is
   pending before further work. Report `failed` with the actual diagnostic.
   **Pass when:** every candidate has a recorded result (`merged`, `skipped`,
   `conflict` or `failed`) and no merge is in progress.
4. **Re-gate.** Run the repository's own check on the merged tree. Integrate only what
   passes; a regression caused by the batch is repaired or reverted with `git revert`
   against the merge commit that carried it, never by rewriting the base branch.
   **Pass when:** the check result names the merged revision, and every failure is
   attributed to a worktree.
5. **Close out.** The bundled executor helper is removed. `--remove` requires an
   explicit existing `--closeout` safety helper; otherwise it fails before merging.
   The sweep keeps worktrees with tracked or untracked changes, or Git metadata newer
   than the `--idle-minutes` threshold (default 5; `0` disables the idle check).
   Apply [ownership and recovery checks](worktree-closeout.md) independently.
   Preserve existing legacy worktrees during removal; never use a force fallback.
   **Pass when:** each removed worktree is reported, and each kept one names its reason.
6. **Report.** Counts per state, merged branches, conflicts as `Merge pending`, kept dirty
   worktrees with paths, and the remaining next action.
   **Pass when:** a reader can tell which work is on the base branch and which is not.

## Rules

- Verify the base before inventory and again before applying. The helper uses
  the current branch by default. Pass `--base` with the verified branch to
  detect a mismatch. Applying also requires a clean, available checkout.
- The sweep never commits, stashes, resets or discards another writer's
  uncommitted work. Dirty work stays with its owner.
- No rebase, no force, no history rewrite, no automatic branch deletion. A supplied
  closeout helper must verify ownership and recovery evidence independently.
- The standalone sweep merges only worktrees classified as clean. A worktree you
  cannot classify is reported, not guessed.
- One conflict does not stop the sweep, and one sweep does not end the obligation: a
  branch left `Merge pending` stays in the report until it lands or its owner retires it.

## Report

```text
Worktree sweep: 77 worktrees; 30 unmerged-clean, 28 merged, 3 unmerged-dirty, 16 detached
Merged: 12 into main (oldest first); 1 conflict (delivery/TOOLSET-410) -> Merge pending
Kept: 3 dirty (paths listed); 16 detached release checkouts left alone
Checks: <command> on the merged tree, <result>
Next: coordinate the 3 dirty worktrees with their owners; preserve them until resolved
```
