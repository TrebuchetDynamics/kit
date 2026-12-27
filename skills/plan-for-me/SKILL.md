---
name: plan-for-me
description: "Research a goal and publish issues without an interview."
license: MIT
metadata:
  version: 0.6.0
---

# Plan For Me

Investigate the goal, resolve engineering choices and account for every
requested outcome. Ask only for missing product intent, authority or external
input that investigation cannot supply. Continue independent planning.

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md)
within scope. Bind the [current permissions](../shared/RESEARCH-PLAN.md#planning-artifact-and-authority-contract)
before any probe. Apply restrictions to every route.

- **Read-only, chat-only, no-write or dry-run.** For these limits, questions only
  or no changes, skip sync and save nothing, including queue metadata and scratch.
- **No dispatch.** When saving is authorized, keep new worker issues in
  `ai-planning` with the hold and resume condition. Preserve active owners.
- **An Orbi-owned planning substep** stays within the named task and its
  authorized prerequisites, including when no goal is repeated.
- **Otherwise** save the authorized batch and stop after publication.

Follow the [shared planning interface](../shared/RESEARCH-PLAN.md#shared-planning-interface)
and [planning craft](../shared/PLANNING-CRAFT.md) before adapting the
[pinned plan protocol](../autoresearch/upstream/plan.md). Reuse evidence already
loaded. The pinned method cannot start an interview or execution chain here.

## Route the request

An explicit target wins. Apply [conversation intake](../shared/PLAN-HANDOFF.md#conversation-findings-to-issues)
to the relevant conversation, including prior interviews, audits and design reviews.

- **Named goal or concrete findings.** Focused planning for that outcome and
  its authorized prerequisites applies even to a one-line request. A bare
  `/plan-for-me` after concrete findings plans those findings.
  Keep wider aspirations separate.
  Cover the [full requested batch](../shared/RESEARCH-PLAN.md#full-requested-batch)
  across all requested projects. Discovery limits never truncate it.
- **No concrete objective.** Without that context it is a discovery request, not an interview.
  A broad direction such as “improve performance” qualifies. Say so and use
  [autonomous project discovery](references/discovery.md) after choosing the
  source below. Do not ask for a goal before investigating. Select one
  evidence-backed set of next tasks inside accepted goals.
- **Missing direction.** If the repository has no accepted objective or meaningful source,
  name the missing intent and the one decision that would unblock planning.
  New product directions stay proposals.

## Investigate and decide

1. **Choose the source.** Read project instructions and apply
   [standalone planner freshness](../shared/PLANNER-FRESHNESS.md#standalone-planner-freshness)
   before scoped source/tests. Use the chosen revision and receipt throughout.
   Check the relevant implementation, tests, docs and accepted decisions.
2. **Reconcile.** Complete [open-issue reconciliation](../shared/PLAN-HANDOFF.md#open-issue-reconciliation)
   before proposing work. Match outcomes to open and closed issues, linked PRs
   and actual owners. Reuse existing IDs. Plan only uncovered acceptance.
   Surface contradictions between the request and source.
3. **Decide.** When a governing decision fixes the approach, cite it and proceed
   to acceptance and verification. Compare practical approaches when a material choice remains.
   [Test the premise](../shared/PLANNING-CRAFT.md#test-the-premise) if the means
   could miss the goal. Choose the supported design, interfaces and checks.
   Apply [decision closure](../shared/PLANNING-CRAFT.md#decision-closure) to
   focused tasks and discovered frontiers, record planner calls and keep
   only genuinely owner/external-blocked affected tasks pending.
4. **Make success observable.** State the user's constraints separately from
   defaults you chose. Include non-goals and what would count as failure even
   if the feature works. Give the evidence and trade-off for each material call.
   Follow [naming and ADR rules](../shared/PLANNING-CRAFT.md#name-things-precisely).
   State the general rule. In each [acceptance example](../shared/PLANNING-CRAFT.md#executable-acceptance),
   show the inputs, today's output and the expected output together. Include
   the fallback. If both outputs could match, choose a better example.
   For selection changes, give each candidate set different members. For
   example, put one matching item off the current page so a page-only
   implementation fails the “all matches” check even with no selection.

For quality targets, superseded limits, state transitions, blockers, security
exceptions, faster delivery, game animation or levels and validation speed,
use the matching [special case](references/special-cases.md) during investigation.

For held work, changed baselines or stale audits, check the original task,
latest runs and retained candidate against [recovery rules](../shared/PLANNING-CRAFT.md#recovery-provenance-and-qualification).
For a runtime, transport or gate failure with no new intent decision, return
the exact operation, task ID, attempt and source-bound evidence to the
[same coordinator](../shared/RESEARCH-PLAN.md#existing-execution-is-not-a-new-planning-problem).
Mark unavailable evidence unassessed. Preserve the candidate, history and
acceptance. Record findings on the existing task when authorized. No replacement
task, split, redispatch or recovery execution just because a run failed.

## Save the plan and hand off

State the size in plain words. A clear task needs one [complete contract](../shared/PLAN-HANDOFF.md#one-planning-pass-one-handoff).
A project needs a plan in its existing owner and tasks with real prerequisites.
Keep independent tasks independent. Account for every actionable accepted outcome
with a new or reused issue, or a proposed contract inline in no-write mode.
When missing intent, existing coverage or no-write mode leaves zero new issues,
give an explicit disposition with evidence and any missing input and resume condition.

- **No writes.** Return the complete plan inline. Keep the before and after
  outputs for each changed branch, the proposed checks and verification gaps.
  State that nothing was saved or dispatched.
- **Writable.** Save decisions in existing document owners. Apply the
  [builder check](../shared/PLANNING-CRAFT.md#builder-check-before-handoff) when required.
  Before preview, [check each issue contract](../shared/PLANNING-CRAFT.md#check-issue-contracts-before-publication).
  Exclude unresolved drafts. Preview in chat, refresh affected evidence and
  proceed within scope without another approval round.

For authorized writes follow Plan Handoff for [publication and dependencies](../shared/PLAN-HANDOFF.md#publication-and-dependencies),
[persistence](../shared/PLAN-HANDOFF.md#persistence-not-local-main-admission) and
[progress and final receipt](../shared/PLAN-HANDOFF.md#progress-and-final-receipt).
Read back the batch and native `blockedBy` dependencies. Apply `ai-ready` last
only to eligible work when dispatch is permitted.
On failure use the [per-issue receipt](../shared/PLAN-HANDOFF.md#publication-receipt).

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| “The user gave no goal.” | Check the conversation before starting discovery. |
| “We need another issue.” | Existing coverage can resolve the whole request. Cite it. |
| “The worker can ask later.” | Settle consequential engineering decisions during planning. |
| “One timeout lost the whole batch.” | Reconcile each issue before any retry. |

## Red Flags

A repeated audit after concrete findings, a proposal marked accepted, duplicate
issues, an omitted outcome, invented verification or a hold without a resume condition.

## Boundaries

- Use `/plan-with-me` for an interactive interview.
- Stop planning without implementing or starting a service. Return Orbi work
  to the same coordinator under [execution handoff](../shared/PLAN-HANDOFF.md#execution-handoff).

**Done when:** each outcome maps to a validated issue or explicit disposition
under the [Definition of Done](../shared/DEFINITION-OF-DONE.md). Report outcomes,
dependencies and observed publication state. No-write proposals stay inline.
