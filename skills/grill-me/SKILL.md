---
name: grill-me
description: "Challenge an existing plan one decision round at a time."
version: 2.1.1
author: "Rafael Zendron (rafaumeu) + Matt Pocock (mattpocock/skills, grilling)"
license: MIT
platforms: [linux, macos, windows]
---

# Grill Me

Apply the [Ponytail method](../shared/PONYTAIL.md) within scope and the
[communication rules](../shared/COMMUNICATION.md) to user-facing text.

Use this branch for an existing plan in `/plan-with-me` challenge mode
(`/grill-me` on Pi). For a raw idea, use `/grilling`. For code, use
`/ponytail-review`. Skip the interview for a simple one-off task.

## Run it

Load [Grilling](../grilling/SKILL.md) first. It owns the design tree, the frontier,
the numbered round with one recommendation per question, the fact-versus-decision
rule, and the empty-frontier done condition. Do not restate or reshape that mechanic
here.

This skill adds the plan-specific branches below to that tree and the synthesis
that ends the interview within the invoking workflow's scope.

## Question Coverage (work these branches into the tree)

**Understanding** — the real goal and boundaries:
- What is the ACTUAL objective? What is explicitly IN and OUT of scope?
- What are the constraints (time, tech, team, budget)? Who are the users?

**Technical decisions** — for each architectural choice:
- "Why this approach and not X?" / "What happens if Y fails?"
- "What's the worst case?" / "How would you roll back?"
- Cross-reference the existing codebase; if the project already has a
  pattern for this, call it out.

**Edge cases:**
- "What happens if the user does Z?" / "What if dependency X goes down?"
- "What if volume is 100x expected?" / "What are the security implications?"
- Pre-mortem: "It shipped and broke something. What?" Probe up to three ways: an
  existing behaviour that regressed, an input the plan is silent on, a consumer of
  the changed state. Each needs a guard test or an explicit exclusion.

## Synthesis (when the frontier is empty)

1. Summarize all decisions and their answer sources in bullet points; settled
   answers stay settled.
2. List genuinely unresolved or skipped questions with their affected scope, and
   what is explicitly out of scope. Do not turn skipped questions into acceptance.
3. In Plan With Me challenge mode, follow [Plan Handoff](../shared/PLAN-HANDOFF.md)
   to save and hand off the settled plan, or return it inline in no-write mode.
   End within planning, with no implementation invitation and no repeated approval
   of settled choices. This overrides Grilling's generic confirmation gate.

Alignment alone does not authorize implementation or delivery.

Outside planning, confirm user alignment before acting. If the owner is unsure,
offer options and a recommendation in the owner's language. Record a skipped
choice as open.

## Boundaries

- Not a general interview of an idea; use `/grilling`.
- Not the documentation side; use `/grill-with-docs`.
- Not implementation; publish accepted work through the planners for Orbi.

**Done when:** the frontier is empty and decisions and open items are summarized;
in challenge mode the planning handoff is complete, otherwise the owner confirms alignment.
