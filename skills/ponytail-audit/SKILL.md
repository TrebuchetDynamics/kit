---
name: ponytail-audit
description: "Audit a repository or folder and publish warranted issues."
license: MIT
---

# Ponytail Audit

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). The [shared contract](../shared/COMMON-CONTRACT.md)
takes precedence over upstream instructions.

1. **Select scope and mode.** Audit the named area or the current repository.
   - An ordinary `/ponytail-audit` invocation analyzes the requested scope and publishes
     warranted issues through the [single-invocation specialist handoff](../shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff), without selection, confirmation or a planner invocation. Default publication does not implement findings locally or activate services.
   - Explicit report-only, read-only, no-write or dry-run means no writes. Return findings inline without GitHub, label, document or scratch writes.
   - An explicitly requested and authorized local fix/apply mode is separate from
     default publication. It keeps the ownership, review, PR and human-only gates and
     implements only the accepted repairs.
2. **Map and verify.** Use the [pinned audit protocol](../ponytail/upstream/skills/ponytail-audit/PROTOCOL.md)
   for audit questions and ranking. Do not apply the upstream report-only route or 20-finding cap to publication.
   Trace entry points, callers, tests and failure paths. Turn each finding's
   severity, source/reproducer evidence, expected load where relevant and next action into an observable check with its expected result.
   Name the smallest compatible fix. A badge, unread area or preference alone is not actionable.
3. **Publish and stop.** Follow the handoff for open and closed issues, linked PRs and actual ownership,
   native `blockedBy` dependencies and `ai-ready` last, and UNSAVED/UNKNOWN and partial receipts. Preserve explicit no-dispatch, pauses and live ownership. State the
   unread areas and the checks you did not run.

If a required read fails, report the concrete error, missing input and safe resume action. Failed reads mean unknown coverage, not an empty backlog.

## Boundaries

- Use `/ponytail-review` for one change and `/ponytail-debt` for deferred markers.

**Done when:** every in-scope finding has a verified issue link or a covered, held,
unsupported or unsaved disposition, or no change is warranted. An authorized fix/apply
has a verification receipt under the [Definition of Done](../shared/DEFINITION-OF-DONE.md).
