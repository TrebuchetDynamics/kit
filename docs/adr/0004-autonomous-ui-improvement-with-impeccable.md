# 0004 — Coordinate autonomous UI improvements through Impeccable

**Status:** Accepted design. The new command behavior and Orbi merge requirement still need implementation and verification.

## Decision

Use Impeccable as the single entry point for improving an interface. The user should
be able to name a goal without choosing a design specialist or directing each edit.
Keep the [existing rule of one design skill per task](../project.md). Following
[ADR 0003](0003-use-engineering-methods-on-demand.md), Impeccable can consult a
[supporting method](../GLOSSARY.md#supporting-method) when it needs one. Running
every specialist would duplicate reviews and could trigger unrelated writes.

For example, consult UI/UX Pro Max for platform guidance, Genjutsu for motion,
and Responsive Screenshots for layout checks. Use brand, component, game or
art guidance only where it serves the user’s task. A named specialist keeps its
own scope. Consulting its guidance grants no additional permissions.

## Command behavior

**Amended after review of real use.** A design request published nothing: the
earlier table made `improve` and `redesign` local edits, so a user who typed
`redesign the controls overlay` received an unpublished worktree instead of a
dispatchable issue. Publication is now the default for every UI request, and the
single word `apply` authorizes the edit. These examples use Codex syntax.

The [current skill](../../skills/impeccable/SKILL.md#modes) separates issue
publication, `apply` edits and read-only requests. The accepted design keeps the
scope of autonomous edits explicit.

| Request | Expected outcome |
| --- | --- |
| `$kit:impeccable` | Analyze the relevant flow and publish verified, uncovered improvements as detailed GitHub Issues for Orbi, then stop. Zero issues is a valid result. |
| `$kit:impeccable redesign the controls overlay` | Publish detailed issues for that scope. Change no UI. |
| `$kit:impeccable read-only` | Report findings inline without writing files, downloading tools or publishing issues. |
| `$kit:impeccable apply improve` | Implement and verify improvements locally within the requested screen or flow. Preserve its identity and behavior. |
| `$kit:impeccable apply improve all` | Discover the application’s screens and journeys. Improve them locally in independently verifiable batches. Report any gaps in coverage. |
| `$kit:impeccable apply redesign` | Develop and implement a new visual direction within the requested scope. Preserve product intent and functionality. |

Local edits do not authorize publication, deployment or extra issues. Retain the
[UI findings handoff](../../skills/shared/UI-FINDINGS.md) for publication, including
its detail contract, duplicate checks, existing ownership and restrictions on
unattended writes.

## Design judgment

Identify the audience, platform and task for each screen. Distinguish inferred
needs from observed user research. A dashboard may need dense, scannable rows.
A creative tool may need more room for the work itself. Compare alternatives
for consequential choices and choose independently within the accepted direction.
Ask the owner only about unresolved product or brand decisions, or conflicting
requirements that cannot all be met.

Apply explicit requirements and accepted product decisions first. Preserve
accessibility, safety and functionality. Then weigh established identity and
design conventions, platform conventions, evidence from the actual journey,
specialist guidance and finally aesthetic preference, in that order.

Follow connected states within scope, including loading, errors and recovery.
Fix shared causes once, inspect affected consumers and preserve intentional
exceptions. Remove generic decoration that impedes use or obscures identity.
Reuse approved assets, tokens, components and design records. During authorized
writes, maintain confirmed decisions in the project’s existing documentation.
Keep proposals separate from approved choices.

Prefer local resources. Check licenses and provenance for external assets.
New paid services, private uploads and consequential dependencies require
explicit authorization.

## Verification and delivery

Use the target platform’s own tools for web, Flutter, Android, iOS, desktop,
terminal and game interfaces. Compare the original and revised experience with
the same task, data and state. Inspect representative sizes, themes, input
methods and text scales where relevant. Recheck affected behavior after each fix.

- **Required checks** cover functionality, accessibility, legibility, reachable
  actions and responsive layout. Regressions block acceptance.
- **Quality improvements** need evidence that hierarchy, consistency, density
  or error recovery helps the user complete the task.
- **Polish** should serve the product. Avoid a universal score or a quota of changes.

Iterate while a specific defect remains and progress is measurable. Stop when
criteria are met, returns diminish, failures repeat or the agreed limits are
reached. Report remaining defects and unverified states. A sound interface may
need no changes.

For visually consequential changes, require independent [visual acceptance](../GLOSSARY.md#visual-acceptance)
before Orbi merges. Kit must provide reproducible visual and interaction checks
in the issue. Orbi must hold the affected delivery if required evidence is
missing. Continue independent work where possible. Use sanitized fixtures and
keep private captures out of GitHub unless explicitly cleared for publication.
This requirement is separate from [Orbi’s optional human approval](../github-native.md#human-acceptance-is-a-separate-gate).
Recording acceptance criteria in Kit alone cannot enforce an Orbi merge decision.

## Expected behavior

- **WHEN** `improve all` finds a shared Flutter button that clips text at large
  font sizes, **THEN** fix the shared widget, compare representative screens at
  the failing size and verify that the actions still work. Preserve the approved
  theme and screen-specific exceptions.
- **WHEN** the same defect appears in a bare audit, **THEN** publish one verified
  issue for the shared fix or reuse the existing issue. Leave the UI unchanged.
- **WHEN** automated tests pass but the reviewer cannot inspect the revised
  screen, **THEN** report the missing render and hold visual acceptance and
  the affected merge. Other independently verified changes can proceed.
