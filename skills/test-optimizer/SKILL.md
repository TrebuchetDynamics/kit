---
name: test-optimizer
description: "Verify redundant tests and publish removal issues."
license: MIT
---

# Test Optimizer

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Find tests that add no protection and publish the
removal work. Keep the smallest suite that detects each distinct supported regression.
A count or a coverage score is not the goal.

Use the [test-suite optimization protocol](../engineering/local/test-suite-optimization/PROTOCOL.md)
for evidence, quarantine and review. The modes below take precedence over the protocol's audit/apply defaults.

## Scope and mode

- **Default,** without a publication directive: analyze the named/current repository
  and publish in the same invocation through the [single-invocation specialist handoff](../shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff). No default test edits: this route changes no tests or sources.
- **No-write.** `report only`, `read-only`, questions-only, `no-write` or `dry-run`
  wins over apply: return findings inline and write nothing.
- **Apply.** Only an explicitly requested and authorized local fix/apply mode uses
  [Authorized local apply](#authorized-local-apply). “Optimize this area” alone is not
  that authority.

Stop, time and spend limits win over continuation advice in the protocol. Publish the
findings themselves, never an `ai-ready` audit task.

## Optimization pass

1. **Baseline.** Record the commands, collected cases, outcomes and timings. A failing
   baseline is not permission to delete the tests that fail.
2. **Map protection.** For each candidate name the public behavior, layer, oracle,
   unique boundary or incident, and cost. Trace callers, fixtures and discovery with the
   [repository analysis](../shared/COMMON-CONTRACT.md#repository-analysis) rules.
   Note that equal coverage, similar names and never failing are not equivalence.
   - Stateful candidates: compare transitions and interleavings with the
     [state-machine analysis](../state-machine/PROTOCOL.md).
   - [Agent regressions](../shared/ENGINEERING-CYCLE.md#agent-regressions): keep both
     outcomes when similar inputs need different actions.
3. **Classify** as keep, consolidate, remove, repair or investigate. A removal needs
   one of these reasons:
   - a retained equivalent detector and oracle;
   - a retired product obligation;
   - evidence that the test protects no owned behavior or invariant.

   Check startup, import and fixture failures before you call an assertion vacuous.
   Unproven removal candidates remain intact.
4. **Publish and stop:** follow the handoff. Carry the detector/oracle mapping or
   retired/unowned evidence into each issue, with exact test/fixture IDs and a
   verification command. Use the shared publication receipt, or explain why no change is warranted.

## What to target

- Unconditional checks, tests of retired features, and tests that only verify a mock's
  return value, the framework or copied implementation logic.
- Duplicate cases and layers under equivalent conditions. Keep an integration test when it catches a real handoff a unit mock cannot.
- Fixtures, snapshots and helpers larger than the retained oracle needs.

Keep rare security, authorization, data-loss, compatibility, concurrency and named
regression protection. “Very unlikely” is a lead, not evidence: remove a scenario only
when source or contract rules out its premise at every entrypoint. Keep distinct boundaries distinct. Unknown reachability means investigate.

Example: two identical parser checks become one. An “impossible” input stays until
validated. A once-in-years corruption regression stays, with its bug ID.

## Authorized local apply

Follow the [claim-first rule](../shared/PLAN-HANDOFF.md#fix-a-published-issue-only-after-claiming-it). Change one coherent supported batch and keep every distinct required
oracle. Do not weaken assertions, skip cases or lower thresholds. Run the affected
checks, inspect the diff and obtain required independent review. Preserve the
ownership, review, PR and human-only gates. No automatic commit or push.

## Boundaries

- Use `/unused-code` for product code. To write tests first, use the
  `test-driven-development` protocol in the [engineering reference](../engineering/REFERENCE.md).

**Done when:** each proposed reduction names the protection that remains and has a
verified issue, a verified change, or a held or unsaved disposition.

Report decisions, removed IDs with their retained oracle, before and after counts of
**executed cases** separately from test functions, checks, and measured runtime or
**not measured**. Folding 80 tests into one table of 80 cases removes no executions.

[Evaluation scenarios and evidence limits](references/evaluation.md).
