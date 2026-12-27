---
name: docs-sync
description: "Check docs against source and reconcile GitHub issues."
version: 1.0.0
license: MIT
---

# Docs Sync

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Follow the [shared contract](../shared/COMMON-CONTRACT.md).

Keep docs accurate, and keep intent distinct from implementation. GitHub Issues are the
authoritative backlog, Orbi owns delivery and the [GitHub handoff](../shared/PLAN-HANDOFF.md)
owns executable work.

## 1. Choose mode and scope

- **Bootstrap/Maintain:** build missing applicable document roles and correct affected
  owners from source evidence.
- **Audit/read-only/questions-only/dry-run:** read and report; no files, scratch,
  GitHub Issues, labels or service mutations.
- **docs:** document maintenance only; no issue publication.
- **tasks:** reconcile GitHub Issues, native dependencies and linked PR evidence. Legacy
  pruning follows [legacy record preservation](references/pruning.md).

A bare invocation maintains applicable docs and publishes evidenced missing work. It does not prune
legacy records or start services. Complete new issues default to `ai-ready`, so an existing
Orbi deployment may pick them up; an explicit no-dispatch request keeps `ai-planning`. Do not
invent requirements, acceptance or completion. A document-only request does not change code.

## 2. Discover and coordinate

- Read repository instructions, accepted decisions, source, tests, CI, Git status and the
  issues and PRs in scope. Reuse the caller's verified findings.
- Check actual writers and preserve unrelated changes. Reread an issue before you update it,
  and do not replace a live worker's contract.
- Resolve completed and partial work against PR, check and review evidence. Keep remaining
  qualification and the next action on the same issue.
- Use the repository's normal PR process for document edits.

Routine link, wording and task-metadata repairs use direct source evidence. For
cross-component changes, follow [repository analysis](../shared/COMMON-CONTRACT.md#repository-analysis).
A code relationship alone establishes neither a requirement nor a `blockedBy` dependency.

## 3. Intent and evidence

- Requirements and accepted decisions own intent. Code and tests show implementation. Release
  records show delivery. Investigate a mismatch; do not rewrite intent to match code.
- Distinguish Proposed, Planned and Implemented. Ground each claim in a path, symbol or check.
- Before you describe a changed behavior as current, trace its accepted WHEN/THEN scenario
  (or linked native OpenSpec scenario) to merged code and the relevant behavioral test. If
  either is missing, report the evidence gap.
- Bind a receipt to its tested revision. A failed, interrupted or waived check is not a pass.
- Preserve holds, exact commands, IDs and user state. Never copy secrets or production data.

For retained receipts, waivers, owner corrections, saved notes or repeat passes, read
[evidence cases](references/evidence-cases.md).

## 4. Core document owners

For a narrow repair, update the affected owners only. For bootstrap or unclear ownership, use
the [role templates](references/document-scaffold.md#baseline-role-templates) and
[conditional documents](references/document-scaffold.md#conditional-documents). Map roles to
existing equivalents first: several roles may share one file, and a missing default filename
does not mean a missing role.

- Record each path as maintained, created, unchanged_verified, created_with_open_questions,
  conditional_not_applicable, or not_applicable with a boundary reason.
- Write the supported content despite unknowns, and label the open questions.
- With a [role manifest](references/document-scaffold.md#optional-role-manifest), run
  `python3 -B <skill-dir>/scripts/docs.py stale <repo>` to scope Maintain and
  `python3 -B <skill-dir>/scripts/docs.py check <repo>` before reporting, and fix or report every finding. A pass does not
  prove content accuracy. Its optional [profile](references/document-scaffold.md#repository-type-profiles)
  sets the baseline roles.
- For ADRs, service contracts, storage plans, operations or release records, check the
  [rules for that document](references/document-scaffold.md#updating-specialized-documents).
  For client API delivery, load the [client contract handoff](references/client-contract-handoff.md).

## 5. Goal gaps and publication

Fix supported docs in scope now. Route behavior to requirements, decisions to ADRs, setup to
the README or runbook and verification to the test plan. Use `/plan-for-me` for consequential
engineering decomposition and `/plan-with-me` only for missing intent.

For each evidenced unmet requirement, look for an existing open or closed issue and its PRs.
Publish the rest through [Plan Handoff](../shared/PLAN-HANDOFF.md): the whole batch under
`ai-planning`, read back, then `ai-ready` last. Use native `blockedBy` edges and an `ai-epic`
for a large outcome. Report a failure before publication as **UNSAVED** with an exact retry,
and an inconclusive write as **UNKNOWN**.

## 6. Validate and report

Run proportional document, reference and contract checks once on the affected batch. Read back
remote changes. A saved issue or a document check is not evidence of Orbi pickup, review,
merge or live qualification.

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| "The issue is closed, so its feature is verified." | Read the linked PR and actual checks; closure can mean superseded. |
| "GitHub is unavailable, so save a local queue." | Keep proposals UNSAVED and report the retry. |
| "A doc pass should restart the runner." | Service control is outside document maintenance. |

## Red Flags

- A new `tasks/` store, or acceptance weakened to mark work complete.
- Readiness published before the batch and its dependencies exist.

## Boundaries

- Use `/plan-with-me` for missing intent. Orbi implements published issues.
- No archive migration or pruning unless explicitly scoped.

**Done when:** the report ties each scoped document to inspected evidence or an unresolved
discrepancy, edits are verified, and each required issue has a verified link, UNSAVED or
UNKNOWN under the [Definition of Done](../shared/DEFINITION-OF-DONE.md).
