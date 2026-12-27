# Delivery cases

Detailed cases for the [main path](../SKILL.md#fast-path). Read only the section for a
condition you actually have. These cases add no commit, push or cleanup authority.
“Step N” means a step of the main path.

- [Branch policy and protection](#branch-policy-and-protection)
- [Inspection cases](#inspection-cases)
- [Eligibility cases](#eligibility-cases)
- [Preparation cases](#preparation-cases)
- [Validation cases](#validation-cases)
- [Commit cases](#commit-cases)
- [Sync cases](#sync-cases)
- [Push cases](#push-cases)

## Branch policy and protection

Resolve the repository's branch policy before choosing any helper, worktree or
remote route. A main-only policy overrides this skill's agent-branch and delivery-PR
recipes: curate owned changes in the canonical checkout and use complete immutable
filesystem exports for QA, without creating branches or branch-based worktrees.
Recheck that policy after a user correction or resumed handoff; an earlier candidate
branch is preserved evidence, not permission to keep developing there.

Compare the permitted route with effective remote protection before expensive gates.
If main-only delivery conflicts with a PR requirement, ask only about that policy
conflict; do not create a PR or weaken protection under generic shipping authority.
When the owner explicitly authorizes removal of the PR requirement, remove only that
rule, preserve every other protection and verify the ruleset plus effective branch
rules. Follow [GitHub protection changes](github-protection.md).
On GitHub read both `branches/<branch>/protection` and `rules/branches/<branch>`: a
legacy "Branch not protected" does not exclude rulesets, and an auth/access error is
not absence of protection.
A successful protection change resolves only the delivery-route question: retain the
original commit/push/main-delivery obligation and continue candidate verification.

## Inspection cases

- If the dirty set disappears or changes before committing, re-read `HEAD`, status
  and the exact remote ref: attribute another writer's commit and verify its scope
  instead of making an empty or duplicate commit. New uncommitted edits do not
  invalidate a gate on an unchanged immutable commit, but stay excluded and
  reported, never called clean.
- Read repo instructions (`AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING`), then run
  `git status --short --branch`, `git diff --stat`, `git diff --cached --stat`, and
  `git status --porcelain --untracked-files=all`. `git diff --stat` does not list untracked files.
- For authentication or browser-login blockers, follow [hosting authentication readiness](hosting-authentication.md) before repeating a login or diagnosing missing credentials. Check each required host separately; public fetch access does not prove authenticated push or CI/API access. Do not claim that a browser flow started until an authorization URL, device prompt or callback listener is actually observed.
- Check upstream: `git rev-parse --abbrev-ref @{u}` and `git rev-list --left-right --count @{u}...HEAD`.
  The first number counts commits reachable from the first argument only, the second from the
  second only. Label them from the expression you typed, not from habit: `@{u}...HEAD` prints
  behind/ahead, `HEAD...origin/main` prints ahead/behind — reading the pair the other way round
  reports a branch you are behind as one you are ahead of.
- For a changed submodule, compare `git -C <path> rev-parse HEAD` with its upstream, then
  compare that nested commit to the superproject's committed pointer (`git rev-parse HEAD:<path>`)
  and index pointer (`git ls-files -s -- <path>`). Do not use `git rev-parse <path>` as the
  submodule revision: a filesystem path is not a Git ref. Stage the gitlink explicitly and
  verify the staged SHA equals the intended nested `HEAD` before committing.
- Bind every Git probe to its intended checkout (explicit `cwd`/`-C`) and assert
  `git rev-parse --show-toplevel` before recording HEAD/index/status baselines; record
  index bytes (`git rev-parse --git-path index`) before any mutation. Equal status does
  not prove equal bytes; a misrouted baseline makes that preservation claim unverified.
- For large dirty sets capture NUL-delimited inventory and diffs privately and summarize
  programmatically; see step 1 of [shared-worktree-safety.md](shared-worktree-safety.md).
- Inventory completed agent/task branches and their unpublished commits in the same first
  pass, so an unsafe checkpoint or live writer cannot hide independent reviewed work.
  A clean checkout level with its upstream is not a repo-wide NO-OP: list authorized
  refs with `git for-each-ref --no-merged <target>` and use `git cherry <target> <ref>`
  plus blob comparison, since cherry-picked work can be delivered under different
  commit IDs. Never restore an older branch snapshot over newer target code.
- For a retained candidate, read its latest continuation and named gate/review
  receipts first: candidate, verdict, per-check exit codes, log paths and pending
  action. A stale `running` label cannot override a recorded failing check, nor an
  older "review pending" a later exact-source approval. Do not dump receipt trees or
  full process argv.
- Apply an owner restoration decision only to the named subtree
  (`git restore --source=HEAD --staged --worktree -- <subtree>`, then verify its status);
  never extend it to siblings or untracked files, and re-baseline HEAD/index afterward.
- Classify every path: **ship now**, **leave local** (with a concrete reason), **needs one
  owner decision**, or **red line**. What this conversation or card produced counts as evidence of ownership.
- **A shared checkout that is behind its upstream is not automatically the delivery queue.**
  Several agents push from sibling checkouts, so a dirty path can hold an *older revision* of a
  file upstream has since changed — its worktree blob equal to an unmerged `agent/*` branch
  tip's blob and older than `<verified-upstream-ref>`'s. Committing or overlaying it reverts reviewed
  work. Resolve every path's bytes against `<verified-upstream-ref>` and the unmerged branch tips in
  one pass before shipping a behind tree; a superseded path is an owner decision, not a flush.
  Rehearse the landing in a scratch worktree (merge, `--abort` on conflict) so the question you
  ask is specific. Depth: [shared-worktree-safety.md](shared-worktree-safety.md).

## Eligibility cases

- Preserve scheduler state during shipping: inspect the latest explicit pause/resume decision and current run activity, but do not pause a recurring job merely to obtain a staging window or reapply an older stop superseded by a later resume. Shipping authority is not scheduling authority. Exclude actively owned paths and qualify an independent slice, or report the precise remaining conflict.
- For a partial research/document delivery, qualify the selected slice against a complete index export without relying on held narrative, review receipts or ledger transitions. Source-preserving tables can ship independently when their original inputs and coverage verify; leave review-status upgrades or completion claims local when their supporting evidence is still being written. Report a partial shipment, not a clean tree or completed parent task.
- Check current ownership/continuation evidence and actual writer activity. Query
  a work board only when this repository still uses one (list its running cards for the
  assignee); an empty board or missing historical card
  does not prove writer release and is never a delivery prerequisite.
- Path age: `now=$(date +%s); for f in <paths>; do echo "$(( (now - $(stat -c %Y "$f")) / 60 ))m $f"; done`.
  A path written in the last few minutes, while a card owning that area is running, is
  mid-write. Exclude it and name it; it stays dirty for its owner's commit.
- The card bullets below apply only to a repository that still uses a work board
  and `agent/<p>/<card>` branches; skip them otherwise.
- A finished card's own files: `git diff --name-only $(git merge-base HEAD agent/<p>/<card>)..agent/<p>/<card>`.
  A path listed there establishes provenance, not an exclusion. Under explicit repo-wide
  authorization, compare its bytes with the target and include completed unshipped work
  after the same scope and verification checks; a card-branch commit is not proof it
  already reached the requested target.
- A *running* card's own files: read its body on the work board and its latest run
  summary. A live ownership contract or lease means leave its actively-owned hunks
  to its branch commit; an "authored by" label alone does not — check
  `git log agent/<p>/<card>` for the commit that already carries them instead of shipping
  them yourself and calling them your held work. Compare the branch against the working tree
  (`git diff agent/<p>/<card> -- <paths>`): empty output means the tree's bytes are already
  committed there, which establishes provenance even while the file still reads as modified
  against HEAD. For a path untracked in the tree that same diff renders as pure deletions —
  untracked files are not in the comparison, so it is not evidence the file is missing.
- Generated indexes and their classification ledgers: stage only eligible in-scope diffs.
  A regenerated index also carries rows for files you are not committing, and an
  index↔tree guard then fails on the pushed tree; read `git diff -- <index>` and hold the
  file when excluded rows ride along.
- Eligibility is per hunk, not per file. Read the diff of every co-touched file; if excluded
  hunks cannot be split out safely (`git add -p` is unavailable; use `git apply --cached`
  on an edited patch), hold the whole file.
- Ledgers (`tasks/` records, trackers) usually carry other passes' uncommitted
  edits. If you stage one, say so in the commit message and report; never present it as
  only your change. Legacy `tasks/` records stay preserved evidence: never mutate them
  through a removed CLI or a hand edit (see the [red lines](../SKILL.md#red-lines)).
  - A ledger's working copy can also be **behind** the remote, and committing that deletes other
    people's work. Another pass may have pushed its entries from a different checkout, so the copy
    you hold is missing lines that exist on `<verified-upstream-ref>` and your commit removes them on push.
    Diff the ledger against the remote before staging (`git diff origin/<branch> -- <ledger>`) and
    inspect additions, removals and task identities against fresh upstream. Reconstruct only
    genuine authorized unshipped edits **on fresh upstream in an isolated candidate**;
    preserve newer remote entries via supported GitHub issue operations and anchored
    prose edits, then validate and inspect the resulting diff.
    Never delete remote lines merely to match a stale/forked copy. A stale-only ledger
    contains no new work: leave that copy untouched and do not create a restoration commit.
  - Re-measure `git status --porcelain` right before staging. A count that moved means a
    writer is live.
- **Completed cross-agent implementation is eligible under explicit repo-wide authorization.**
  Inspect its diff, provenance and completion evidence; run or reuse candidate-bound gates
  and include its tests/docs. Missing review or verification requires evidence, not an
  authorship veto. Attribute contributors and verification receipts in the commit message
  and report; never call their implementation your own. Hold live writer/lease hunks,
  incomplete or unverifiable work, secrets and unapproved scope. Ask only when an actual
  intent or authority gap remains; do not revert or delete held work.

## Preparation cases

- Before staging into a shared or pre-populated index, load
  [shared-index commit safety](shared-worktree-safety.md#shared-index-commits).
  Preserve held staged entries, HEAD and dirty work. For main-only temporary-index
  landing, load the [landing recipe](shared-worktree-safety.md#temporary-index-landing-without-a-development-branch)
  before any writes.
- Group in-scope work into the fewest coherent commits, one per component or topic. Keep
  each change with its tests and docs. Never commit code without the test that pins it.
- Make only safe mechanical fixes (formatting, imports, ignored local output, stale paths).
  Do not expand product scope.
- Before combining reviewed slices, load
  [combined-slice gates](candidate-gates.md#combining-reviewed-slices).
  Reconcile producer/consumer contracts and run formatting, analysis and the focused
  regression union on the assembled candidate before the broad gate. Preserve
  public-behavior, ownership and recovery regressions; isolate conflicts from live workers.
- When a feature depends on uncommitted predecessors, trace required symbols and
  select only their necessary hunks with regression tests. Do not import a whole
  backend merely because one fixture gained a contract. If whole-file inclusion
  changes unrelated runtime outcomes, narrow the dependency or report the blocker.
- Gate that curated index in a complete `git checkout-index --all --prefix=.../`
  snapshot, not the dirty root or a partial source mirror. Preserve tracked native
  hosts/docs/source-contract inputs, verify every snapshot blob against the index,
  and identify historical local-only receipt links rather than importing unrelated
  ledgers or generated evidence to make Markdown closure pass.

## Validation cases

- Before gating an export that needs untracked dependencies or Git-bound validators,
  load [candidate gates](candidate-gates.md). Also load it before handling
  snapshot-only failures, HEAD drift, long/interrupted gates, asynchronous handoffs,
  CRLF CSV checks or an after-the-fact missed gate. Scope candidate `GIT_*` overrides
  to individual Git calls, never build-tool environments.
- Identify the repository's canonical check command before running the gate
  (`make check`, `make test`, or the documented equivalent). Execute it from
  the complete candidate snapshot with the supported timeout control, retaining
  its exact command and result. Prefer that entry point over an equivalent
  ad-hoc wrapper: verification integrations may recognize the canonical command
  but miss a nested invocation, forcing an otherwise redundant full run.
- Bind the gate to the curated index: record `git write-tree`, check the complete
  exported snapshot, and retain its commands, results and relevant dependency/environment
  inputs. Reuse those results only while those inputs match; unchanged source bytes alone
  do not prove unchanged tools or dependencies. Capture the fingerprint *before* launch in
  the same receipt as the exact command (tree, component trees, lockfile hashes, executable
  paths/versions, fixture config), then tree identity, exit, duration and log path on exit;
  a command-plus-duration receipt cannot show which candidate it exercised. Read the actual
  compiler/SDK version against the repository pin; on mismatch use an isolated matching
  toolchain, never another session's shared install. Run `git diff --cached --check`.
- Report suite counts from that exact candidate, not a broader dirty-tree run: excluded
  foreign tests can legitimately change the totals. Never import unrelated work merely
  to reproduce an earlier count.
- On failure, fix the smallest safe cause and rerun only failed or affected checks.
  Before repair or reporting HELD, load
  [gate failures and receipt repair](candidate-gates.md#gate-failures-and-receipt-repair).
  Preserve passing receipts only for unchanged source, tests, dependencies and tool inputs.
  No waived gate or unverified readiness claim is allowed.
- A running gate is not a pass: never push while its required checks are still running.

## Commit cases

- Stage explicit paths only (`git add -- <paths>`); never `git add -A` / `git add .` on a
  shared tree. Use `git --literal-pathspecs add` for collected filenames. Build the add list
  from paths present in the worktree or `git ls-files -z`: an already-staged deletion (common
  after `git apply --3way`) exists in neither and aborts the whole `git add`; keep it in the
  expected staged set. Deduplicate so a staged deletion plus untracked replacement stages the
  replacement. Verify with `git diff --cached --name-status` that the staged set is exactly
  what you meant, and that the files you held back are still unstaged.
- Scan staged content for secrets with the repository scanner or an in-process matcher over
  `git diff --cached` (signals: `api[_-]?key|secret|token|passw|BEGIN [A-Z ]*PRIVATE KEY`).
  Assert the scan received the intended path set and, for a nonempty added-content diff,
  a nonzero added-line count before accepting zero findings. Use an actual newline when
  splitting diff text (`String.fromCharCode(10)` avoids nested shell/Python/JavaScript
  escaping ambiguity); a filter over literal backslash-n can silently scan nothing.
  Report the scanned count without printing content. For deletion-only changes, explicitly
  record that there is no added content rather than treating empty input as a scan pass.
  Output only file, line and category; printing matched literals can itself leak a credential.
  Classify every hit before acting on it. A real value blocks the commit, but these patterns also
  catch **names and prose**: a variable assignment whose right-hand side is another variable
  (`TEST_PASSWORD="$ADMIN_PASSWORD"`) and a sentence that says "rotate any secrets" are not
  secrets. Hold the commit for a value only; never rewrite a name or a quoted sentence to silence
  the matcher.
- Follow the repo's commit-message convention (check `git log --oneline -10`). Read the
  message back before pushing; once it is on a shared branch, fixing it would need a force-push.
- Before splitting one gated tree into topic commits, load
  [partitioned commit checks](shared-worktree-safety.md#shared-index-commits).
  Match each commit to its pinned path/blob partition and only the final tree to the combined gated tree.
- Immediately before committing, re-read `git diff --cached --name-only` and compare
  it with the authorized path set. Exclude unrelated staged entries without changing
  another writer's index; if isolation is unsafe, hold. Compare `git write-tree` with
  the recorded gated tree and verify HEAD has not moved. For a single commit, require
  `git rev-parse HEAD^{tree}` to match the gated tree after committing. If hooks or another
  writer changed it, inspect the difference and rerun affected checks before claiming verification.

## Sync cases

- With sync authorized, after the owned commits exist and before pushing:
  `git fetch <verified-upstream-remote>`, then
  `git rev-list --left-right --count HEAD...@{u}`. Nothing incoming: go to step 7.
  For no-pull/no-sync: use permitted remote metadata without fetch or integration;
  verify destination inclusion using already available objects, or hold publication
  with the missing SHA/evidence. A restriction never authorizes a fallback sync.
- Integrate with the [pull and merge](pull-merge.md) procedure: verify
  checkout ownership before checking dirty-path collisions. Shared/live checkouts
  require isolation even when paths are disjoint. Fast-forward when there are no
  local commits; otherwise `git merge --no-ff @{u}` only when merge commits are
  authorized. Under ff-only/no-merge/no-commit, try only fast-forward and report
  divergence rather than creating a commit. Never rebase, stash, reset or
  `git pull --rebase`.
- Resolve conflicts as that procedure says; never by dropping either side's tests.
- Re-gate the merged tree: rerun the checks for the areas the incoming commits touched,
  and confirm your own paths' blobs are unchanged. A failure the merge caused is part of
  this delivery: fix it, or `git merge --abort` (before committing) or
  `git revert -m 1 <merge>` (after) and report HELD.
- Having nothing to commit is not a reason to skip the sync: a pull with nothing to push
  is reported as SYNCED.
- Never push a branch that is behind its push target. Before every push, including
  an explicit refspec, read the exact destination SHA (not only `@{u}`) and prove it
  is an ancestor of what you push. Fetch only within authorized sync; under caller
  restrictions use remote metadata and existing objects as above. If the verified
  destination cannot be proved included, report HELD instead of fetching anyway.

## Push cases

- Push only the verified configured destination/ref; no upstream means resolve
  repository policy and push configuration first, not an automatic `origin` fallback.
  A new delivery branch cut from remote main can inherit main as upstream: push an explicit
  refspec (`git push --set-upstream <remote> HEAD:refs/heads/<branch>`) and verify that exact
  ref. A delivery-branch push is not a main merge.
- Preserve already-qualified immutable source commits rather than cherry-picking
  duplicate bytes. If upstream advanced, incorporate them through the normal merge
  path on the verified base before publication; do not publish an older candidate
  merely because one component is unchanged. Reuse component-bound receipts only
  when source subtrees, owned-file allowlist/hashes and dependency/tool inputs
  still match; rerun affected checks/review. Read back remote ref, PR head and file list.
- Never `--autostash`. Step 6 has already merged upstream; if the push is still rejected
  because upstream moved again, repeat step 6 once and push. Rebase needs explicit approval.
  On a no-pull/no-sync request, report the moving destination without fetching or
  rebuilding on new upstream. Under ff-only/no-merge/no-commit, reconcile only by
  allowed fast-forward or report divergence; never fall back to a reference's merge
  recipe or recreate existing commits to evade that limit. Never force-push. Measure the overlap against the merge base, not against
  HEAD: `git diff --name-only $(git merge-base HEAD origin/main)..origin/main` lists what they
  changed, while `HEAD..origin/main` also lists your own unpushed files and reads as an overlap
  that is not there.
- **When a shared dirty checkout cannot safely integrate incoming work**, prepare a fresh
  isolated delivery branch at a pinned upstream revision without stashing, resetting or
  switching the shared checkout. Apply only attributed completed source deltas; reconstruct
  genuine current issue changes through supported GitHub tools instead of copying a stale file; preserve legacy records.
  Stage explicit paths, gate the coherent candidate and push its delivery branch. Reuse an
  existing suitable PR rather than creating a duplicate. When merge is authorized, satisfy
  repository protection, reviews and checks, then merge the exact inspected PR head and
  read back its merged state plus main inclusion. Merge authorization never permits direct
  main pushes or protection bypass where a PR is required. Preserve the original local
  branch/index/worktree and report any divergence; do not realign pointers or force-remove
  worktrees as incidental delivery cleanup.
- Verify the exact pushed destination ref by permitted remote readback, matching
  its SHA/inclusion to the candidate; do not silently fetch a different default
  remote. The push output alone is not proof.
- **Leave the canonical checkout current after pushing the default branch from elsewhere**
  only when local sync is authorized and ownership is released. Use its verified
  default branch/upstream, not a hard-coded remote. When it is on that branch,
  idle with known ownership, and no incoming path is dirty, fast-forward and read
  back both SHAs (for a verified `origin/main`, `git -C <canonical> merge --ff-only origin/main`).
  Never refresh a live writer's checkout, stash, reset or switch it to make this
  possible; otherwise report **local main stale** (or the actual base) with its reason.
