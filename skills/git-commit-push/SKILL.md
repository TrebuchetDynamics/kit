---
name: git-commit-push
description: "Commit current branch, sync and push its upstream."
version: 2.1.1
license: MIT
---

# Git Commit Push

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).

By default, deliver the current branch to its upstream. For delivery to `main`, use
`/push` (all branches and worktrees) or `/push here` (this checkout). Ship finished work directly. Do not add a reviewer or repeat a gate
whose evidence still matches the candidate.

**Check restrictions first.** For an audit or dry run, set `GIT_OPTIONAL_LOCKS=0`, report the
proposed actions, excluded work and freshness gaps, and stop before fetch, stage, commit,
merge or push.

## Read the request

- `/git-commit-push`, "ship it" or "commit and push" is a ship request. Text after the
  command narrows it: paths, topic, "audit", "no push", "no pull", "ff-only".
- Every ship also syncs with its upstream. "ff-only" and "no merge" permit only a fast-forward.
- "What would you commit" and delivery status are audits. A generic LGTM ships only when
  the checkpoint offered shipping.
- A request that starts with `pull`, `sync` or `merge` follows
  [pull and merge](references/pull-merge.md); it pushes only when the request also asks for a push.

| Situation | Target | Push? |
|---|---|---|
| Asked to commit only | the checked-out branch, subject to branch policy | **no** |
| Asked to push, commit and push, or ship | the checked-out branch, then its upstream | yes |
| Authorized local slice, no publication authority | owned task branch | **never** |
| Audit request | nothing | no |

- No push means no remote writes: no branch push, PR or remote merge, in any reference or handoff.
- Committing does not authorize publication. Do not infer it from an upstream or the skill name.
- A repeated commit-only request after you disclosed failing checks authorizes a local
  checkpoint. Record the failures and claim no readiness.
- Resolve branch policy before you create a branch or PR. If a main-only policy conflicts
  with a PR requirement, ask only about that conflict. See
  [branch policy and protection](references/delivery-cases.md#branch-policy-and-protection).
- Apply the [freshness and ownership contract](../shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership)
  before probes.

**Scope is authorization, not authorship.** An explicit repo-wide ship request covers
all eligible changes in requested scope, including other agents' completed work.
Take delivery ownership after you check provenance, scope, completion, secrets and
candidate-bound verification. Authorship alone never excludes changes or yields NO-OP, and
you do not ask again because the implementer is someone else or no card exists.

- A path/topic allowlist stays narrow. An
  autonomous worker/card without explicit repo-wide authorization remains limited to its owned slice.
- Local-only requests never authorize push; audit never authorizes Git writes.
- Always hold live writer/lease hunks, incomplete or unverifiable work, secrets and unapproved scope.
  A file its writer left unfinished is not eligible.
- "Commit all" does not cancel an earlier decision to keep specific files.

## Fast path

For an unusual state, read only the matching section of
[delivery cases](references/delivery-cases.md). A plain scoped delivery does not require these exceptional playbooks.

1. **Inspect once.**
   - Read the repository instructions. Bind every Git command to the verified checkout.
   - Run `git status --porcelain --untracked-files=all`, both diffs, and
     `git rev-list --left-right --count @{u}...HEAD` (behind, then ahead).
   - Classify each path: ship now, leave local with a reason, needs an owner decision, or
     red line. Include unpublished commits on completed branches in scope.
   - Submodules, large dirty sets, a checkout behind its upstream, retained candidates:
     [inspection cases](references/delivery-cases.md#inspection-cases). Login failures:
     [hosting authentication](references/hosting-authentication.md).
2. **Separate eligible work.**
   - Check actual writer activity. A path written minutes ago by a running worker is mid-write: exclude it and name it.
   - Eligibility is per hunk. If excluded hunks cannot be split safely, hold the whole file.
   - Completed cross-agent implementation is eligible under explicit repo-wide authorization.
     Attribute contributors and verification receipts in the commit message and report.
   - A card-branch commit is not proof it already reached the requested target. Compare bytes.
   - Ledgers: compare with fresh upstream, and preserve newer remote entries in an
     isolated candidate. Never delete remote lines to match a stale copy. Use supported GitHub issue operations and
     anchored prose edits, then validate and inspect the resulting diff. A stale-only ledger contains no new work: do not create a restoration commit.
   - Accumulated or uncertain changes: [shared-worktree safety](references/shared-worktree-safety.md)
     and [eligibility cases](references/delivery-cases.md#eligibility-cases).
3. **Prepare the smallest delivery.**
   - Before staging into a shared or pre-populated index, load
     [shared-index commit safety](references/shared-worktree-safety.md#shared-index-commits).
     For a main-only temporary index, load the
     [landing recipe](references/shared-worktree-safety.md#temporary-index-landing-without-a-development-branch)
     before any writes.
   - Before combining reviewed slices, load
     [combined-slice gates](references/candidate-gates.md#combining-reviewed-slices).
   - Use the fewest coherent commits, each with its tests and docs. Make only safe mechanical fixes.
   - If the dirty root would contaminate the gate, check a complete
     `git checkout-index --all --prefix=<snapshot>/` export instead. See
     [preparation cases](references/delivery-cases.md#preparation-cases).
4. **Validate once, in the right order: stage → gate → push.**
   - Run the repository's canonical check on the exact candidate, and `git diff --cached --check`.
     Record `git write-tree`, the command, exit code and tool versions. Reuse a receipt
     only while those inputs match.
   - Before gating an export that needs untracked dependencies or Git-bound validators,
     load [candidate gates](references/candidate-gates.md). Also load it for snapshot-only failures,
     HEAD drift, long or interrupted gates, asynchronous handoffs, CRLF CSV checks or a missed gate.
     For receipts and toolchain mismatches, read [validation cases](references/delivery-cases.md#validation-cases).
   - On failure, load [gate failures](references/candidate-gates.md#gate-failures-and-receipt-repair),
     fix the smallest safe cause and rerun the affected checks. A running gate is not a pass.
5. **Commit.**
   - Stage explicit paths only (`git --literal-pathspecs add -- <paths>`), never `git add -A` / `git add .`.
     Verify the staged set with `git diff --cached --name-status`.
   - Scan staged content for secrets. Report file, line and category, never the value. Prove
     the scan read the intended paths. See [commit cases](references/delivery-cases.md#commit-cases).
   - Follow the repository's message convention and read the message back.
   - Before splitting one gated tree into topic commits, load
     [partitioned commit checks](references/shared-worktree-safety.md#shared-index-commits).
     Match each commit to its pinned path/blob partition and only the final tree to the combined gated tree.
   - Just before the commit, recheck the staged paths, `HEAD` and `git write-tree`. For a single commit, require
     `HEAD^{tree}` to match the gated tree afterward. If it differs, rerun the affected checks.
6. **Sync with upstream (default).**
   - When sync is authorized (not for a commit-only or local-slice request), after the
     commits exist, fetch the verified upstream and integrate through
     [pull and merge](references/pull-merge.md): fast-forward, or `git merge --no-ff` when
     merge commits are allowed. Never rebase, stash, reset or use `--autostash`.
   - For no-pull/no-sync: use permitted remote metadata without fetch or integration. If
     inclusion cannot be proved, hold publication.
   - Recheck the areas that incoming commits touched. Never resolve a conflict by dropping tests.
     For a failure that the merge caused or a restricted sync, read
     [sync cases](references/delivery-cases.md#sync-cases).
   - Never push a branch that is behind its push target. Read the exact destination SHA and prove it
     is an ancestor of what you push.
   - Nothing to commit is not a reason to skip the sync.
7. **Push (explicit ship target only).**
   - Push to the verified destination ref with an explicit refspec. With no upstream, resolve
     it from policy; do not fall back to `origin`.
   - If upstream moves, repeat step 6 once. Never force-push.
   - Read back the exact remote ref. Push output alone is not proof.
   - When a shared checkout cannot integrate safely, or a PR is required, use the isolated
     branch in [push cases](references/delivery-cases.md#push-cases).
   - Leave the canonical checkout current after pushing the default branch from elsewhere, but only
     when local sync is authorized. It must be on the default branch, idle, clean on incoming
     paths and released by its owner. Then run
     `git -C <canonical> merge --ff-only origin/main` with its verified upstream. Otherwise report
     **local main stale** and the reason.
8. **Close the loop.** Report hashes, the push result and each remaining path with its reason.
   If an issue authorized the commit, comment the SHAs there.

## Worktree sweep (`all`)

For `/git-commit-push all` or "merge all worktrees", use the
[sweep procedure](references/worktree-sweep.md) from the canonical checkout. An audit stops
after inventory and triage. Merge only released work with completed eligible scope and
passing gates. A dirty worktree is reported for its owner. Preserve busy, unknown and Orbi-owned
checkouts. Removal has separate [closeout checks](references/worktree-closeout.md).

## Red lines

- Never commit secrets, `.env*`, credentials, keys, logs, caches, build output, databases,
  service data roots, Repomix packs, code graphs, `.understand-anything/`, other generated
  artifacts or machine state. Project files such as `PRODUCT.md`, `DESIGN.md` and
  `.impeccable/` config are not generated output. Never hand-edit legacy `tasks/` records.
- Do not discard, stash, revert, or `git clean` other agents' or the owner's work.
- Deploying, releasing, restarting services, migrations, rewriting history, changing remotes
  and deleting branches each need explicit approval for that exact action.
- Ask only when ownership, intent, secrets, destructive history or remote integration
  changes the safe action. A long file list is not a reason to ask.

## Outcomes

- **COMMITTED**: the local commit exists and was read back. No push happened.
- **SYNCED**: nothing eligible to commit; upstream changes came in.
- **SHIPPED**: checked commits reached the authorized remote target and were read back. A
  task-branch push is not main delivery. Other paths may remain local.
- **NO-OP**: no actual unshipped delta in requested scope, regardless of author. Report behind/diverged status separately;
  withheld work is HELD/ASKED, not NO-OP.
- **ASKED**: nothing safe can ship without one owner choice. Ask one short question.
- **HELD**: a red line, conflict, failed gate or unsafe remote state remains after one
  focused repair.

```text
COMMITTED|SYNCED|SHIPPED|NO-OP|ASKED|HELD — <hashes + push result | exact reason>; synced: <n incoming, ff|merge|none>
Checks: <gates and result>
Left local: <path — reason, …> | Need: <one action>
```

An audit starts with `AUDIT — <what would be committed, grouped>`.

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| "Commit implies push." | Commit, push and deployment are separate outcomes. |
| "The gate is failing, but I can ship a checkpoint." | A local checkpoint may be allowed. It claims no readiness and waives nothing. |
| "The push probably worked." | Read back the remote target. |

## Red Flags

- Staged unrelated paths, secrets or generated scratch.
- A waived gate, or a readiness claim after a failure.
- Merge or cleanup that touches dirty, locked or live worktrees.

## Boundaries

- Use `/ponytail-review` for code review. A red check is reported, never waived.

**Done when:** each requested action has evidence or an exact hold under the
[Definition of Done](../shared/DEFINITION-OF-DONE.md): owned paths and commit ID for a
commit, verified history for a sync, and a remote ref that contains the commits for a push.
