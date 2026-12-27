---
name: state-machine
description: "Map unsafe transitions and publish warranted issues."
license: MIT
---

# State Machine

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).

## Process

1. **Choose the mode.** With no area supplied, inspect the current repository.
   - **Default:** analyze and publish through the [single-invocation specialist handoff](../shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff). Default publication does not implement findings locally.
   - **No-write** (`report only`, `read-only`, `no-write`, `dry-run`): return findings
     inline and write nothing. Skip tests that write caches or fixtures.
   - **Fix,** only in explicitly requested and authorized fix/apply mode: use
     [`/bug-harvest`](../bug-harvest/SKILL.md#authorized-local-fixes) in this
     invocation and reuse the map and findings as its repair scope. Keep the
     ownership, review, PR and human-only gates.
2. **Map and verify.** Apply the [state-machine analysis](PROTOCOL.md). Each finding
   needs:
   - the trigger, the initial and resulting state and the violated invariant;
   - the source location at the inspected revision;
   - a regression sequence whose expected result has independent support;
   - the nearest allowed sequence, and the guard that separates the two.

   Label reproduced defects, source-supported unexecuted counterexamples and
   hypotheses. Hold undecided product rules with the missing input, and do not
   invent expected behavior. For definitions or a worked counterexample, read
   [references](references/sources-and-example.md).
3. **Route and stop.** Publish the warranted outcomes and report the issue links, map,
   protected paths, coverage gaps and checks inline. In no-write mode, deliver the analysis inline and stop.

Other skills read `PROTOCOL.md` directly and keep their own scope, mode and output.

## Boundaries

- Use `/plan-with-me` for an undecided product rule and
  `/improve-codebase-architecture` for a structural review.
- This is not proof that every execution is safe, and publication does not start Orbi.

**Done when:** each finding has a verified issue link or a covered, held or unsaved
disposition, or no change is warranted. A fix verifies both the rejected transition
and the allowed path under the [Definition of Done](../shared/DEFINITION-OF-DONE.md).
