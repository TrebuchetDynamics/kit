# Documentation evidence cases

Read this when you reconcile retained check receipts, waivers, owner corrections, saved
operational notes or a repeat pass over landed work.

## Intent, receipts and evidence

Requirements/accepted decisions own intent; code/tests show implementation; release
records show delivery. Investigate mismatches rather than changing intent to match
code. Distinguish Proposed, Planned and Implemented. Ground claims in paths/symbols/
checks; never invent approval, owners, metrics, history or validation. Bind
historical receipts to their tested revision: old untested wording does not prove
current absence. Before retaining a “local-only” or “not on main” claim, check
`git merge-base --is-ancestor <reviewed-commit> <target>` and the relevant current
source blobs; integration can advance independently of an old receipt. Correct
CHANGELOG and test-plan together while keeping packaging, deployment and live
qualification separate.

Before describing a changed behavior as current, trace its accepted WHEN/THEN
scenario (or linked native OpenSpec scenario) to merged code and the relevant
behavioral test. If either is missing, report the evidence gap; do not promote
an accepted scenario to implemented behavior or rewrite it to fit the code.

Reconcile retained checks by reading the receipt, result inventory and actual
runner liveness together. If the runner is gone but its receipt lacks a terminal
exit or full aggregate, record the attempt as incomplete/unqualified, not running
or passed; failed batches do not establish an invented whole-suite total. Before
promoting a retained full-gate receipt, verify its declared log and owned-source
hashes, then reconcile the selected inventory with unique recorded test/project
identities across every batch in code. Preserve retry, flaky and skip classifications;
summed batch counters can double-count attempts or conceal missing identities.
Record a completed focused check with its source/tools, selected-versus-recorded inventory,
setup-versus-product cases, skip reasons and cleanup evidence. Keep its duration
out of full-gate speedup claims. Put the detailed result in one existing evidence
owner and link it from the live task's `Evidence:` note and the plan; update the next
action without resetting ownership or acceptance. For paired visual evidence, retain baseline and
candidate observations separately: a defect present in both is an outstanding
acceptance gap, not proof that the candidate introduced it. State fixture limits
such as substituted fonts or a blank renderer alongside the claim, because painted
widget chrome does not establish production typography or device/GPU rendering.
Record an owner-permitted acceptance waiver with its exact
criterion, authority, residual risk and remaining checks; it is never an executed
pass and does not extend to other criteria or tasks. When scope changes, reconcile
the authority owner, active task records and operational guidance together.

Trace owner corrections through dependent contracts and tasks; distinguish policy
changes from implementation. Preserve security/user state, historical receipts,
exact commands, IDs and holds. Read/pin source reports; retain reusable scratch
findings in existing owners. Withdraw unsupported reference claims, not invent
replacement evidence. Notice-only edits must reproduce original bytes after removing
only this pass's notices; preserve pre-existing annotations. Label authorized redaction; no rewritten history or reactivated proposals.
Keep public skills profile-independent, operational receipts private and fixtures
neutral. Relocation does not purge Git history. Never copy secrets/production data.
When asked to save supplied operational notes, preserve the source under a short
provenance notice and link it from existing documentation navigation. Keep its
host/version qualifications and distinguish reported measurements from checks you
actually repeated. Saving a runbook does not authorize its install/configuration
commands or convert its checklist into executable tasks.

## Repeat passes

On repeat passes, check newly landed scoped commits and update CHANGELOG and the
affected test-plan together without rewriting earlier entries. Reconcile partial
delivery explicitly: record implemented behavior under the actual Unreleased/version
section, replace blanket “all checks planned” wording with existing versus remaining
coverage, and give the same live task one concrete next action. Keep its original
acceptance and open status when qualification remains; documentation reconciliation
is not a rerun of historical tests. Anchor changelog edits to the enclosing release
section and a unique neighboring entry, because headings such as `### Fixed` recur
across versions. Stop on a failed replacement or preservation assertion.
Use `&&` or checked subprocess calls so later success cannot hide a failure. Inspect the affected
bytes and resume only the unapplied work.
