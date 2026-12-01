# Engineering protocols

This pack is a **reference**, not a registered skill or command. Read it, or the
protocol it selects, from the path that needs it; do not expect `/engineering`,
`/skill:engineering` or a `kit:engineering` skill entry on any host.
Apply the [shared Ponytail method](../shared/PONYTAIL.md) within this reference's scope.

Use the [ASD-STE100 and project language rules](../shared/COMMUNICATION.md) for user-facing text.

Apply the pinned Addy Osmani protocols to the current repository task. Upstream files
retain their MIT license, with two documented defensive-example adaptations. Read
[provenance](UPSTREAM.json) for the exact revision and file hashes.
No external import, separate agent harness or upstream hook installation is needed.

## Select one technique when needed

Use for a concrete method gap or explicit protocol request. Zero protocols is valid for a clear
task with sufficient repository instructions and checks. The invoking workflow owns scope,
authorization, task state, review and completion. These protocols supply techniques
within that contract. Upstream lifecycle instructions do not add planning artifacts,
human approval checkpoints, review lanes or publication authority. Preserve explicit
user methods, repository requirements and all required acceptance checks.

Select exactly one protocol and verify its pinned hash and shared reference hashes:

```sh
python3 "<engineering-skill-dir>/scripts/route.py" --protocol performance-optimization
```

Read the returned protocol and relevant supporting references.

The reference pack also carries toolset-written protocols under `local/`, versioned with this
repository rather than pinned, selected only with `--protocol` and never in a phase
bundle: [test-suite-optimization](local/test-suite-optimization/PROTOCOL.md) defines
minimum sufficient regression protection for slow, redundant or low-signal tests.
Default to audit of the named/current repository; read-only saves nothing. Explicit
apply or existing implementation authority permits a bounded verified batch without
another approval ceremony. Preserve risk-to-oracle mappings, named bug traceability
and required gates; use proportional evidence and disclose unknowns, not count targets.
Apply the [test budget](../shared/ENGINEERING-CYCLE.md#test-budget), including justified
unique-risk exceptions. If the method is unclear, consult the menu in
[engineering cycle](../shared/ENGINEERING-CYCLE.md).
Stop when the gap is resolved; do not load every protocol or invent a skill quota.

For a stateful design, debugging or review gap, read the
[state-machine analysis](../state-machine/PROTOCOL.md) directly. It is a local
reference, not a `route.py` protocol. Keep its map and counterexamples in the
current workflow's artifact and preserve that workflow's authority.

### Optional phase bundles

Request a phase bundle only when several methods are needed. Existing phase
commands remain supported; `--domain` adds to that bundle. `--protocol` cannot be
combined with a phase or `--domain`.

| Phase | Protocols |
| --- | --- |
| plan | planning-and-task-breakdown, documentation-and-adrs |
| implement | incremental-implementation, test-driven-development for behavior changes |
| debug | debugging-and-error-recovery, test-driven-development |
| review | code-review-and-quality |
| document | documentation-and-adrs |
| deliver | git-workflow-and-versioning |

```sh
python3 "<engineering-skill-dir>/scripts/route.py" plan
python3 "<engineering-skill-dir>/scripts/route.py" implement --domain frontend-ui-engineering
```

Omit an inapplicable technique (for example TDD for a prose-only correction). Test-first
work uses the [test budget](../shared/ENGINEERING-CYCLE.md#test-budget): start with
one discriminating regression where sufficient; review extra cases for distinct risks.
Upstream advice to add tests does not justify duplicates or waive safety obligations.

This vendored pack is the default source for Addy methods, including when a profile
has no external imports. Existing native imports are preserved but do not take
precedence merely because their bare names match. An explicit user-selected source
wins; identify its revision and disclose missing support. If a host scanner blocks
a protocol, honor that decision and use a disclosed safe fallback; vendoring is not
permission to bypass a scanner or execution restriction.

## Resolve supporting files in the snapshot

The upstream tree preserves `skills/<name>/` and root `references/` relationships.
Only filenames `SKILL.md` are renamed `PROTOCOL.md` to prevent duplicate host
registration; content adaptations and original hashes are recorded in UPSTREAM.json. For upstream links ending in SKILL.md,
use the corresponding PROTOCOL.md in this snapshot. `../../references/...` is
relative to the selected protocol's folder. Upstream support-document references
under `references/`, `skills/`, `docs/`, `agents/` and `commands/` resolve within
this pack's `upstream/` root. Artifact/output paths (such as `docs/decisions/`)
always belong to the target repository and reuse its existing document owners.
Preserve normal document-relative links otherwise. Read referenced
checklists when relevant; never claim missing material was consulted.

Read this reference at its verified installed path or via the selected protocol.
Other upstream skills are protocol files, not separately registered commands.
Analytical personas are not actual subagents unless separate agents ran.
Do not execute upstream host integration commands or install hooks from examples.

## Adapt artifacts and authority

Apply [Plan Handoff](../shared/PLAN-HANDOFF.md). GitHub Issues own executable
work. Map upstream task files onto existing issues and linked plans; never create
a competing backlog or duplicate issues. Reuse accepted specs, quality requirements
and decisions. Docs Sync reconciles documentation; planning publishes complete
batches with native dependencies and readiness last. Autoresearch performs bounded
research. Retained fix/apply modes preserve their own scope and shared ownership,
independent review and PR gates.

Carry existing user authorization through phases. Routine engineering choices and
an agent-written plan do not require another approval. Ask only for a material
missing product decision or authority beyond the existing request; continue
independent authorized work. Read-only/no-write requests change no files.
Planning-only writes accepted planning artifacts, not product implementation.
Upstream automatic commits/ship steps use the invoking workflow's owned-file completion/review
path and actual publication authority; no implicit push, deployment or live action.
Keep repository-specific tests, active-writer protection and genuine review gates.

## Record application, not just selection

For a technique that materially changes a decision or artifact, record in the
owning GitHub issue or PR (as a comment), supporting receipt or worker handoff:

`Skill application: <trigger>; <protocol path>@<revision>; <decision or changed artifact>; <executed check/result or NOT_CHECKED>.`

`<revision>` is the router's pinned upstream revision, or the Kit commit for a
toolset protocol (the router returns `revision: null` for those).

Planning receipts accompany the task into execution; workers add implementation,
debugging and review evidence as needed. A router response, loaded file or list of
skill names is not application or task completion. Finish with issue/PR numbers, artifacts,
checks and next action; follow the shared completion and reporting contract.
## Boundaries

- Not a workflow or an authority; Orbi delivers published issues.
- Not planning; use `/plan-for-me`.

**Done when:** the selected protocol's method is applied to the current task and its check is recorded.
