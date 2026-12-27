---
name: autonomous-codebase-improver
description: "Improve a repository in small, reviewed changes."
license: MIT
---

# Autonomous Codebase Improver

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Read the
[host and authority adaptations](../shared/PI-TOOLSET.md), then the pinned
[campaign protocol](upstream/PROTOCOL.md) and the references it needs. The rules below win over
its Pi-only worker requirement, repeated approvals and conversation-only task state.

For open-ended improvement, compare the evidence for competing changes and choose one
independently verifiable slice. A known defect, fixed plan or audit keeps its narrower workflow.

## Local authority rules

| Area | Rule for this adapter |
| --- | --- |
| Execution | Use the host's own capabilities. Implement in-session only when repository policy permits it and independent review is available. |
| Review | Require fresh independent review of each slice. Without it, stay read-only. Never self-approve or install tools to bypass this gate. |
| Decisions | Reuse accepted scope. Ask only for missing product, risk or external-action authority. |
| Task state | GitHub Issues own the backlog. The coordinator updates them; workers report results. Never edit legacy `tasks/`. |
| Limits | Continue within this session. One-improvement, read-only, time, budget and stop limits win. |
| Delivery | Follow existing commit and integration authority. Orbi reviews and merges an issue claimed through `/orbi now`. Push and deployment need their own authority. |

## Current-session campaign

1. **Orient.** Establish scope, non-goals, limits, ownership and checks from source.
2. **Rank** at most three evidenced candidates by consequence, confidence, reversibility and
   validation cost. After two slices, refresh an underexplored area. Urgent security or
   data-loss work may defer that: record what was deferred. Do not make edits for coverage.
3. **Choose one task** with acceptance and checks, under the
   [issue contract](../shared/PLAN-HANDOFF.md).
   - Claim an `ai-ready` issue first through [`/orbi now #N`](../orbi/references/now.md) and
     deliver it through that workflow's steps 3–5.
   - Keep a new issue you will implement here under `ai-planning` until the PR that says
     `Fixes #N` merges. With `ai-ready`, Orbi would implement it again.
   - Park blocked work with its exact missing decision and continue independent work.
4. **Prepare.** Check [capacity](references/acceptance.md#pre-slice-capacity) for the
   implementation, checks, review and recovery. Record a recoverable baseline and be the
   only writer. If capacity is short, narrow the slice or checkpoint before mutation.
5. **Validate and accept.** Apply the
   [acceptance checklist](references/acceptance.md#acceptance-and-recovery):
   - compare checks with the baseline and resolve every review finding;
   - recheck after each fix, for at most three review rounds;
   - at the cap, reject the slice and remove only its own delta.

   Worker success is not acceptance, and a timed-out check is not a pass. If a writer's status
   is unknown, keep ownership and stop. Do not launch a replacement or reset files.
6. **Report and continue** within limits. An empty shortlist triggers one bounded search
   with a named question. Say "no further actionable candidates found" only after a fresh
   pass across the areas in scope. If everything useful is gated, report blocked.

Child workers never become the controller or delegate. A pause prevents new launches.

## Progress notes and evidence

Save progress, coverage and deferred leads as a comment on the relevant issue, never in its
body: the body is the worker contract. In read-only mode, report in conversation only. If
GitHub is unavailable, report the unsaved update.

**Receipt:** task and reason; baseline and result; paths, checks and review; accepted and
rejected slices; coverage and blocked leads; next action or stop reason; commit, push and
live evidence separately.

**Example:** after accepted A, continue authorized independent B. If the user said “one
improvement”, checkpoint after A with B pending. Use the
[adapter evaluation scenarios](references/adapter-evaluation.md) to check these rules.

## Boundaries

- Use `/bug-harvest` for one known defect, `/improve-codebase-architecture` for an architecture
  review and `/test-optimizer` for test-suite reduction.

**Done when:** the receipt accounts for accepted slices and their checks, or reports the bounded
search, blocker or stop limit with the remaining work. A checkpoint is not the whole campaign.

[Source and hashes](UPSTREAM.json) · [MIT license](upstream/LICENSE).
