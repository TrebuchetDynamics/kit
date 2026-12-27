---
name: plan-with-me
description: "Resolve open decisions together and publish GitHub issues."
license: MIT
metadata:
  version: 0.5.0
---

# Plan With Me

Plan with the user participating in consequential decisions. Find repository
facts yourself. Ask only when the answer would change the outcome, scope,
authority or acceptance. Once those are settled, finish the plan.

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md)
within scope. Bind the [current permissions](../shared/RESEARCH-PLAN.md#planning-artifact-and-authority-contract)
before any probe. A prior implementation request does not carry into planning.

- **Questions only, read-only, chat-only, no-write, no changes or dry run.**
  Stay in chat. No sync, scratch, document, issue or label writes.
- **No dispatch.** When saving is authorized, keep new worker issues in
  `ai-planning` with the hold and resume condition. Preserve active owners.
- **Orbi substep.** Stay within the named task and its prerequisites.
- **Otherwise** save answered decisions in existing docs and publish the
  authorized issue batch. For audits and readiness questions use
  [the verdict and gap rules](references/special-cases.md#audits-and-readiness-questions)
  within the same limits. Audit inspection never authorizes a pull.

Follow the [shared planning interface](../shared/RESEARCH-PLAN.md#shared-planning-interface)
and [planning craft](../shared/PLANNING-CRAFT.md) before adapting the
[pinned plan protocol](../autoresearch/upstream/plan.md) to this interview.
Already-loaded sources need no reread. Do not invoke Plan For Me as a second coordinator.

## Learn enough to ask a useful question

1. **Recover intent.** Start with [conversation intake](../shared/PLAN-HANDOFF.md#conversation-findings-to-issues).
   The current repository is the default. Arguments narrow it. For `blockers` or
   held work, [check saved decisions and attempts](references/special-cases.md#blockers-and-recovery).
   Use [challenge mode](#challenge-mode) when requested.
   Preserve accepted answers on resume. Reopen only with contradictory evidence.
2. **Verify facts.** Read project instructions and apply [standalone planner freshness](../shared/PLANNER-FRESHNESS.md#standalone-planner-freshness)
   before scoped source/tests. Keep the chosen revision and receipt. Check
   the relevant docs, glossary, decisions and actual behavior. Complete
   [open-issue reconciliation](../shared/PLAN-HANDOFF.md#open-issue-reconciliation)
   before proposing work. Reuse the inventory across rounds and refresh before writes.
3. **Find the gap.** Summarize users, problem, outcome, constraints, exclusions
   and observable success. Separate accepted intent, current behavior, proposals
   and assumptions. When a governing decision fixes the approach, cite it and
   proceed to acceptance and verification. Compare practical approaches when
   a material choice remains. Resolve delegated engineering choices yourself.
   Use [a concrete example](../shared/PLANNING-CRAFT.md#executable-acceptance)
   to show how different answers would change the result. For settled intent,
   check each changed branch against current behavior, including fallbacks.

Use the matching
[special cases](references/special-cases.md) for cancellations, pending lists,
validation speed, test cleanup, companion apps, onboarding, teaching, investor
briefs, geography, long interviews, rolling plans and live gates. For changed
baselines or stale audits apply [recovery rules](../shared/PLANNING-CRAFT.md#recovery-provenance-and-qualification).

A fully specified request needs no interview. Say what settled the choice.

- In no-write mode, return the complete plan inline and write nothing.
- In writable mode, preview the batch, then follow Plan Handoff. Run the
  [required checks](#save-answers-and-finish-the-plan) before previewing.

When a consequential choice is open, give the first response in two parts.

1. **Playback.** Say what the user wants, why and what exists. Mark guesses.
   Include draft tasks only when supported by known intent and evidence, one
   line per draft. With thin intent use zero invented tasks.
2. **One question, the highest-impact decision still open.** Ask for a real
   moment if intent is thin. For a concrete trade-off, give your recommendation
   first, its cost and two or three options with room for a free-form answer.
   Use the host question tool when available, otherwise chat. Wait for the answer.

## Ask, listen, adapt

Follow the [uncertainty loop](../shared/PLANNING-CRAFT.md#consequential-uncertainty).
Ask the highest-impact ready question in the user's words. Ask a shared
constraint once across a batch. Defer dependent decisions. For vague goals
such as “fast”, ask what the user should be able to do in a specific situation.

| Reply | Next action |
| --- | --- |
| Answer or correction | Update affected acceptance and recheck changed facts. Explain a conflict with accepted intent or source and ask which direction governs if still ambiguous. |
| “What do you think?” or “Just guess” | Give a concrete recommendation and its trade-off. It remains a proposal. |
| “You decide” | Resolve that choice within constraints. Record the planner's call. |
| “Skip” or silence | A skipped choice stays open. Silence is neither an answer nor acceptance. Keep holds local to affected work. |
| A bare “yes” or LGTM | Apply round-scoped acceptance to clear recommendations in the latest round, including numbered independent choices. Preserve corrections. Clarify only ambiguous alternatives. |
| Switch to Plan For Me | Carry forward the same evidence and answers. Resolve delegated choices without restarting discovery. |
| Finish or stop | End all questions, including confirmation questions. Respect any stop on writes and account for unresolved choices. |

After each reply, check [remaining decisions](../shared/PLANNING-CRAFT.md#cover-the-ground-not-a-script).
Continue until intent and acceptance are actionable, with no fixed question count.
In noninteractive runs report the highest-value pending question once and stop.

## Challenge mode

For “grill me”, “challenge this plan”, `/grill-me` or `Selected mode: challenge`,
use the [questioning protocol](../grill-me/SKILL.md) to test assumptions, costly
choices and failure cases. This interview's rounds and stop rules override
exhaustive questioning. Use its planning synthesis without reopening settled answers.

## Save answers and finish the plan

Keep one brief and one affected batch. In writable mode save meaningful interim
answers for continuity without a docs pass per reply.

Map each outcome to its [issue contract](../shared/PLAN-HANDOFF.md#one-planning-pass-one-handoff),
existing coverage or a specific hold. Keep independent work moving. For
no-write requests return the complete plan, expected results and unrun
checks inline. For writable work apply the
[builder check](../shared/PLANNING-CRAFT.md#builder-check-before-handoff) when required.
Before writable preview, [check each issue contract](../shared/PLANNING-CRAFT.md#check-issue-contracts-before-publication)
and exclude unresolved drafts. Preview in chat without another approval round.

For authorized writes follow Plan Handoff for [publication and dependencies](../shared/PLAN-HANDOFF.md#publication-and-dependencies),
[persistence](../shared/PLAN-HANDOFF.md#persistence-not-local-main-admission) and
[progress and final receipt](../shared/PLAN-HANDOFF.md#progress-and-final-receipt).
Read back the batch and native `blockedBy` dependencies. Apply `ai-ready` last
only to eligible work when dispatch is permitted.
On failure use the [per-issue receipt](../shared/PLAN-HANDOFF.md#publication-receipt).

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| “We need one more confirmation.” | Use the settled answer and proceed within scope. |
| “The recommendation sounds good enough.” | Attribute proposals, delegated calls and accepted choices separately. |
| “One timeout lost the whole batch.” | Reconcile each issue before any retry. |

## Red Flags

Repeated questions, a menu before understanding the problem, invented tasks,
a skipped choice treated as accepted, or unverified publication claims.

## Boundaries

- Use `/plan-for-me` for unattended discovery. Challenge mode uses `/grill-me` and `/grilling`.
- Stop planning without implementing or starting a service. Return Orbi work
  to the same coordinator under [execution handoff](../shared/PLAN-HANDOFF.md#execution-handoff).

**Done when:** the next consequential question is pending, or each outcome has
a verified handoff or explicit disposition under the [Definition of Done](../shared/DEFINITION-OF-DONE.md).
No-write responses stay inline and state that nothing was saved or dispatched.
