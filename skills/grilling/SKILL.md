---
name: grilling
description: "Stress-test an idea or plan in question rounds."
license: MIT
---

# Grilling

Apply the [Ponytail method](../shared/PONYTAIL.md) within scope and the
[communication rules](../shared/COMMUNICATION.md) to user-facing text.

Read the pinned [grilling reference](upstream/PROTOCOL.md). It owns the mechanism:
a **design tree**, a **frontier** of decisions whose prerequisites are settled, one
numbered round per frontier, a recommended answer for each question, and a done
condition of an empty frontier. This skill owns which facts to find and what may
follow the interview.

## Run the interview

1. Restate the subject in one sentence and identify its open decisions.
   If the proposed solution might miss the goal, [test the premise](../shared/PLANNING-CRAFT.md#test-the-premise)
   before asking about implementation details. Keep the result in this interview.
2. Resolve facts from repository evidence or a read-only command. If delegated,
   give a fresh context one bounded read-only search and specify the evidence
   to return. Only questions that depend on that result wait.
3. Ask one numbered round of independent owner choices. Give one recommendation
   per question so "yes" accepts it. Hold dependent questions for the next round.
4. Wait for answers and recompute the frontier. If a prerequisite changed,
   revisit only the choices that depend on it.

Stop when the frontier is empty. Report the decisions, the facts behind them and any
question the owner left open. Do not start implementation, edits, commits or delivery
until the owner confirms the shared understanding. Honor read-only requests and scope
limits through every round.

**Receipt:** subject; rounds asked; decisions settled with the answer source; facts
gathered and their evidence; open questions; confirmation state; next action.

## Boundaries

- Not implementation or delivery.
- Not durable records; use `/grill-with-docs` when decisions must be written down.
- To challenge an existing plan and publish issues, use `/plan-with-me` in challenge
  mode (`/grill-me` on Pi).

**Done when:** the frontier is empty, each settled decision has an answer
source, and the owner confirms the summary. List deferred questions separately.

[Source and hashes](UPSTREAM.json) · [MIT license](upstream/LICENSE).
