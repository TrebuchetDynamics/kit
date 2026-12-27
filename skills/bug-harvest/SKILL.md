---
name: bug-harvest
description: "Verify defects and publish warranted GitHub issues."
license: MIT
---

# Bug Harvest

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Apply the
[host and authority adaptations](../shared/PI-TOOLSET.md) before reading the pinned
[bug-harvest protocol](upstream/PROTOCOL.md). The modes below take precedence over the upstream fix/campaign loop.

## Choose the mode

- **Default,** without a publication directive: verify defects and publish warranted
  issues in the same invocation through the [single-invocation specialist handoff](../shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff).
  Default publication does not patch locally.
- **No-write.** Explicit `report only`, `read-only`, `no-write` or `dry-run` means
  report inline and write nothing, including scratch repro files.
- **Fix.** Only an explicitly requested and authorized local fix/apply mode uses
  [Authorized local fixes](#authorized-local-fixes).

## Findings from the preceding response

Invoked without arguments after an analysis such as `/state-machine`, take that
response's findings as the bounded publication scope, not local repairs. Reuse the
state map and evidence. No extra prompt, report file or repeated analysis is needed.
Recheck the findings against current source and ownership. Hypotheses remain leads
until verified. A prior skill's read-only default does not limit this run, but the
user's own no-write limits do.

## Workflow

1. **Bound the search.** Use the requested area, the preceding findings or the current
   repository. Look for executable evidence, not code smells or TODOs. Keep at most
   three leads and work one at a time. This is a discovery frontier, not a cap on an explicit batch.
   Trace callers with the
   [repository analysis](../shared/COMMON-CONTRACT.md#repository-analysis) rules. For
   an ordering or lifecycle lead, apply the
   [state-machine analysis](../state-machine/PROTOCOL.md) first.
2. **Verify each defect.** Record:
   - source locations and a bounded reproducer with current failure evidence;
   - observed behavior, expected behavior and the contract that governs it;
   - concrete impact and trigger;
   - the smallest compatible correction, likely files and a regression check with its
     expected result after the fix.

   Separate confirmed defects from hypotheses and pre-existing check failures. If a
   safe reproduction is not possible, mark the lead uncertain. For a recurring agent
   mistake, use [paired regression cases](../shared/ENGINEERING-CYCLE.md#agent-regressions).
3. **Publish and stop.** Account for every in-scope finding, not just the top bug. Hold unresolved product rules and missing evidence with the input needed to
   resume. Follow the handoff for reconciliation, grouping, publication and the
   shared publication receipt.

Never claim no bugs exist. Report what you searched.

## Authorized local fixes

1. Recheck ownership. Follow the [claim-first rule](../shared/PLAN-HANDOFF.md#fix-a-published-issue-only-after-claiming-it) for a finding with an open `ai-ready` issue.
2. Confirm the failure and its root cause. Make the smallest safe fix.
3. Add discriminating regression protection, then rerun the repro and affected checks.
4. Satisfy the ownership, review, PR and human-only gates.

Take one candidate at a time and stay inside the caller's limits. Stop when a bounded
rescan finds nothing, a limit is reached or ownership is unsafe. Report other findings
as pending. No automatic commit or push.

## Boundaries

- Use `/unused-code` to remove dead code and `/test-optimizer` to reduce tests.
- Fix mode keeps the shared [Definition of Done](../shared/DEFINITION-OF-DONE.md).

**Done when:** each finding has a verified issue link, a verified fix, or a reason it
is covered, owned, unsupported, held or unsaved.

**Receipt:** search scope and limits; evidence and disposition per defect; checks run
and not run; for a fix, repro before and after, changed paths and review state; stop
reason and next action.

[Source and hashes](UPSTREAM.json) · [MIT license](upstream/LICENSE).
