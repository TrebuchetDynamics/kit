# Owner triage

## Owner tasks and untriaged issues

Every open issue should end the run `ai-ready`, delivered, closed with evidence, or
holding only an owner-only action. Triage each owner task and each open issue with
no `ai-*` label: read its body, comments, linked PRs and native dependencies, plus
the repository code and history it names. Apply [decision authority](../SKILL.md#decide-dont-defer)
first. Classify only the work that remains:

1. **Already done.** If merged work or recorded evidence meets the acceptance, post
   that evidence and close the issue.
2. **Agent-doable.** If an authorized agent can finish the action with the
   repository and deployment tools, make it worker
   work: write the contract under the [GitHub handoff](../../shared/PLAN-HANDOFF.md),
   replace `owner-task` (if present) with `ai-planning`, explain in the `Decision:`
   comment why and that restoring `owner-task` reverses it, then promote under
   the [`ai-planning` → `ai-ready` rules](../SKILL.md#act-by-default).
3. **Mixed.** Split it. Publish the agent-doable part (a check that detects the
   human step is done, a script, documentation, a parts list with exact part
   numbers) as a linked worker issue and promote it to `ai-ready`. Reduce the owner
   task to the human-only action: a checklist and the evidence to record. Add a
   native `blocked_by` edge only where one issue really waits for the other.
4. **Owner-only.** Physical hardware, purchases, credentials, approvals and legal
   or store actions stay `owner-task`, never `ai-ready`: Orbi cannot do them. Add
   `owner-task` when it is absent, with the checklist per
   [owner tasks](../../shared/PLAN-HANDOFF.md#owner-tasks). Make the checklist exact, do every preparatory step, and put the action in the run's
   [batched question](../SKILL.md#decide-dont-defer).

Keep epics, explicit pauses and `ai-paused` issues out of dispatch. An untriaged
issue whose intent no evidence or judgment can settle goes into the batched question.

Orbi's other stops get the same treatment. For `ai-needs-detail` (Orbi asked for
missing pieces), add them to the issue contract under those rules, then
apply the eligibility checks before replacing `ai-needs-detail` with `ai-ready`
for unowned work without a PR. Route existing PRs and `ai-awaiting-merge`
through [owner-first repair](blocked-prs.md#blocked-prs-owner-first-repair-records).
Verify the actual human checklist and evidence. Never add or remove the
human confirmation label `ai-human-review` on someone's behalf.
