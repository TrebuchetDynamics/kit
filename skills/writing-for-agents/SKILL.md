---
name: writing-for-agents
description: "Edit skills and agent docs for clear steps and checks."
license: MIT
---

# Writing For Agents

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).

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
and delivery rules. For edits or advice that depend on an external method or changing
upstream behavior, use [verified research](references/verified-research.md) before
relying on the claim.

## The bar for a document

- Every always-loaded line is a **pointer** with sharp wording and one trigger per
  branch. The body carries steps; reference moves behind a pointer once only some
  branches need it.
- Each step ends on a completion criterion the agent can check. State the positive
  target; keep a prohibition only as a guardrail you cannot phrase positively.
- The host already knows how to code, use Git and write prose. Keep only what it cannot
  know: this project's rules, exact commands and real gotchas.
- Keep a `SKILL.md` short, with the rules that matter most first. A long skill loses its
  tail when the host compacts context.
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
proposed design inline: the explicit host-command handoff, or a plain shared reference
if only instructions need reuse.

## Editing an existing skill

Use these steps only for an authorized edit. Run model cases only within the
caller's permissions and budget. Use stand-ins for real side effects.

1. Read the target skill, its adapter, applicable references and tests.
2. **Baseline.** Capture one real correction or realistic case that exposes the
   hardest choice. Pair it with a near miss that belongs elsewhere or permits
   fewer actions. Record the expected decision for each. When model runs are
   available and authorized, run both against the previous skill in fresh contexts
   before editing. Save the outputs and tool actions. Otherwise, inspect what the
   previous instructions require and record a source-only baseline. For observed
   failures, follow [agent regressions](../shared/ENGINEERING-CYCLE.md#agent-regressions).
3. **Revise.** Make the smallest change that addresses the failure. Classify each
   paragraph as a step, inline reference, linked reference or noise. Cut noise.
   Link branch-only material from the branch that needs it. Move text rather than
   rewrite it when the meaning already holds. Keep every contract a test, host or
   user relies on.
   For a high-risk skill, check the rationalization table, red flags and Definition
   of Done link while you check the steps.
4. **Replay.** When a model baseline exists and replay is available and authorized,
   run both cases with the revision in fresh contexts matched to the baseline.
   Hold the model, tools, inputs and permissions fixed. Inspect outputs and tool
   actions for both versions and record failures.
5. **Compare.** Compare quality (route, links, actions and receipt claims) and cost when known
   (context loaded, time or user interventions). Keep the smallest revision the evidence
   supports. Reject any loss of required behavior. For example, compare APK discovery
   with a build that forbids upload. Only the build may produce a local artifact.
   Neither may upload. Reject a shorter edit that drops this check.
   On a model upgrade, compare old and new models on the same cases with unchanged
   instructions. Replay on the new model with and without the rule before retiring a workaround.
6. **Preserve.** Retain the regression case, expected decision and any observed failure
   in the skill's existing tests or examples. Preserve policy across upgrades.
7. **Verify.** Run the affected tests. Report lines removed and what stayed. If replay
   is unavailable, name the live or manual check and why it was not run. Report structural
   savings separately. Source-only checks do not prove model improvement.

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
moved/deleted/merged, pointers added, comparison results and checks run. For advice,
report the proposal, sources checked and proposed/unrun checks. Separate source
checks from model tests and name unverified claims.

[Source and hashes](UPSTREAM.json) · [MIT license](upstream/LICENSE).
