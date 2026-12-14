---
name: writing-for-agents
description: "Edit skills and agent docs for clear steps and checks."
license: MIT
---

# Writing For Agents

Apply the [Ponytail method](../shared/PONYTAIL.md) within scope and the
[communication rules](../shared/COMMUNICATION.md) to user-facing text.

Read the pinned [writing reference](upstream/PROTOCOL.md) before writing or editing a
skill, an `AGENTS.md`/`CLAUDE.md`, or a document an agent reaches through a pointer.
For a skill, resolve invocation before choosing metadata or applying the pinned
[skill mechanics](upstream/SKILL-MECHANICS.md):

- **Kit public skills** stay explicit-only, even when another workflow needs them,
  except the documented exceptions in the [skill standard](../../docs/skill-standard.md)
  (such as `ladybird`).
  Name the explicit host command in the handoff (for example, `/docs-sync` on Pi
  or `/kit:docs-sync` on Claude Code). Put shared instructions in a plain reference
  file and link it instead of making an automatically activated skill.
  Portable adapters retain `disable-model-invocation: true` and Codex
  `policy.allow_implicit_invocation: false` in `agents/openai.yaml`; descriptions
  remain human-facing summaries, not model trigger lists.
  These inline Kit rules also cover skills-only installations without that document
  and override upstream's advice to enable model invocation for composition.
- For **non-Kit projects**, use upstream's invocation guidance under the target
  project's conventions.

Apply the technique; keep the invoking workflow's scope, GitHub handoff, review
and delivery rules.

## The bar for a document

- Every always-loaded line is a **pointer** with sharp wording and one trigger per
  branch. The body carries steps; reference moves behind a pointer once only some
  branches need it.
- Each step ends on a completion criterion the agent can check. State the positive
  target; keep a prohibition only as a guardrail you cannot phrase positively.
- One meaning, one home. The environment is a source of truth, so do not cache a
  one-command lookup; cache the convention, reason or gotcha it cannot show.
- Delete instructions that cannot change an action or a claim. Replace vague
  cautions with the condition that changes the next step. Put the condition
  before any command it restricts.
- Prefer a familiar **leading word** when it captures the full rule. Keep the
  explicit steps when a mistake would write, publish or discard data.
- For a high-risk skill, name the excuses that skip the process and the observable
  red flags. Link the [Definition of Done](../shared/DEFINITION-OF-DONE.md); keep
  the skill's single completion line as the only criterion.

## Planning or read-only advice

For planning-only requests, return the proposed design or authorized issue handoff;
leave executable instructions (including `SKILL.md`), code and metadata unchanged.
For read-only requests, return advice inline and write nothing, including scratch
files or issues.

Example: “Plan a Kit skill that another workflow needs; do not edit.” Return the
proposed design inline: name the proposed skill's explicit host-command handoff,
or recommend a plain shared reference if only instructions need reuse. Retain the
Kit metadata rules above if a portable skill is needed. No file writes are needed.

## Editing an existing skill

Use these steps only for an authorized edit.

1. Read the skill, its adapter, its references and the tests that read them.
2. Test the hardest choice before rewriting. Pair a request that belongs here
   with one that belongs elsewhere or permits fewer actions. For observed failures,
   follow [agent regressions](../shared/ENGINEERING-CYCLE.md#agent-regressions).
3. Classify each paragraph as a step, inline reference, linked reference or
   noise. Link material needed by only one branch from that branch. Delete noise.
4. Keep every contract a test, host or user relies on, and move text rather than
   rewriting it when the meaning already holds.
   For a high-risk skill, check the rationalization table, red flags and Definition
   of Done link while you check the steps.
5. Replay both requests. Check the route, links and what the receipt claims.
   For example, compare APK discovery with a build that forbids upload.
   Only the build may produce a local artifact. Neither may upload.
6. Run the affected tests. Report lines removed and what stayed.

## Pruning instructions

When reducing context or revisiting a model workaround, compare the original
and revised instructions on identical cases. Hold the model, tools, inputs
and permissions fixed for each comparison. Track material loaded, wrong routes,
unsupported claims, unauthorized actions and avoidable user interventions.
Check the difficult case and its control. Reject any loss of required behavior.

Prefer a shared owner, a conditional pointer or a deterministic check when it
preserves the decision. Retest model-specific workarounds on the target model
before retiring them. Preserve policy and regression evidence across upgrades.
If model runs are unavailable, report structural savings separately and leave
behavioral effects unverified.

## Boundaries

- `/agents-md-generator` owns instruction-chain discovery, source evidence and
  reconciliation; this reference owns wording and structure within that scope.
- Not a rewriter of pinned upstream bytes, a hosting dependency or a change to what a
  skill is authorized to do.
- Not a review or delivery authority: editing a document never widens scope.

**Done when:** an authorized edit reports actual changes, line delta and affected checks;
planning/read-only advice returns the requested design or handoff within caller scope,
without implementation or a line delta.

**Receipt:** for edits, report documents changed, lines before and after, meanings
moved/deleted/merged, pointers added and checks run. For advice, report the proposal,
sources checked and proposed/unrun checks. Separate source checks from model tests
and name unverified claims.

[Source and hashes](UPSTREAM.json) · [MIT license](upstream/LICENSE).
