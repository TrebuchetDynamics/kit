# Skill standard

The bar every skill in `skills/` and `adapters/skills/` meets. It adapts
mattpocock/skills, whose own rules live in its `AGENTS.md`,
`.agents/invocation.md`, `.agents/writing-docs.md` and
`skills/productivity/writing-for-agents/`. Load
[Writing For Agents](../skills/writing-for-agents/SKILL.md) for an editing pass; this
page is the review checklist.

Provenance: the repository layout, frontmatter, invocation and description rules are
from [mattpocock/skills](https://github.com/mattpocock/skills) at the revision pinned in
each `UPSTREAM.json`. Where Kit differs, the difference is stated below rather
than silently copied.

## 1. One job, stated in the description

The description names what the skill does in one sentence, under the 60-character index
limit. It is a summary, not a trigger list: no "Use when the user…". A reader browsing
commands must know the job without loading the file.

Name default side effects such as publishing issues or uploading a build.
Keep the summary identical in the skill and its portable adapter. For a Pi
command that opens the same skill, match the summary in
[`adapters/pi.mjs`](../adapters/pi.mjs). Pi may omit the final period.
Mode aliases describe the mode they select.

*Why:* every entry here is user-invoked (hosts register it as a command and
disable model invocation), so the description is read by a person, not a router.
The one exception is `ladybird`: a browser tool agents load when a task needs a
rendered page. Its description still states the job, not a trigger list.

## 2. Boundaries before overlap

Every skill carries a `## Boundaries` section that names what it does not do and which
sibling to use instead, by command name. Sibling pairs that must stay distinct:

| Question | Skill |
| --- | --- |
| Plan interactively, or investigate and save a plan | `plan-with-me` / `plan-for-me` |
| Stress-test any idea, challenge a plan, record decisions | `grilling` / `grill-me` / `grill-with-docs` |
| Improve many lanes, review architecture | `autonomous-codebase-improver` / `improve-codebase-architecture` |
| Hunt a bug, remove dead code, shrink a suite | `bug-harvest` / `unused-code` / `test-optimizer` |
| Reconcile instruction evidence/ownership, improve wording/structure | `agents-md-generator` / `writing-for-agents` |
| Commit and push, review a change, audit a repository | `git-commit-push` / `ponytail-review` / `ponytail-audit` |

## 3. Done is checkable

Each skill ends on a `**Done when:**` line the agent can evaluate, plus the receipt it
already reports. "Understanding reached" is not a criterion; "frontier empty and the
owner confirmed" is. The [Definition of Done](../skills/shared/DEFINITION-OF-DONE.md)
is the standing bar beyond task acceptance; it never replaces a task's own criteria.

## 4. Steps first, reference behind a pointer

The body reads as an ordered sequence. Material only some branches need moves into
`references/` behind a live link, and the pointer names the branch that should load it.
Inline what every branch needs. A file that mixes both without pointers is sprawl.

**Size budget.** A `SKILL.md` has at most 1,800 words, and most need fewer than 700. The
four files that every invocation can load (`adapters/skills/COMMON.md`, `COMMON-CONTRACT.md`,
`PONYTAIL.md` and `COMMUNICATION.md`) have at most 2,400 words together.
`tests/test_skill_standard.py` checks both. When a skill exceeds the budget, cut what the
model already knows, then move rare branches to `references/`. Do not raise the number.
Put the most important rules first, because hosts can truncate a loaded skill when they
compact context. Keep references one level below `SKILL.md`, and start a long one with a
list of its sections.

*Source:* Anthropic's [skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
and the [Agent Skills specification](https://agentskills.io/specification), read 2026-12-26. Both
advise under 500 lines or 5,000 tokens; Kit's word budget is stricter.

## 5. One meaning, one home

State a rule once, in the owner file, and point from elsewhere. Pinned upstream bytes
stay byte-exact; local policy lives in the adapter. Do not restate a sibling skill's
mechanic: load it. Use one line for the shared rules:
`Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).`
A test that checks a rule reads the file that owns it, so prose can shrink without
losing the contract.

## 6. Positive instruction with a leading word

State the target behaviour, not the prohibition, unless the guardrail cannot be phrased
positively. Reach for a pretrained word (_frontier_, _no-op_, _deep module_) over a
spelled-out triad.

## 7. Handoffs name the command

A step that needs another skill says so as a command the host exposes: "run
`/docs-sync`", "load `kit:docs-sync`" in a message. Upstream can say "call the
Skill tool"; our hosts have commands, so the adapter states the composition directly.

## 8. Evidence, then claim

Every skill separates what it read, what it changed and what it ran. Offline checks
never qualify a live run, a rendered artifact or model behavior.

For skill revisions, use the [Writing For Agents editing pass](../skills/writing-for-agents/SKILL.md#editing-an-existing-skill).
Look for a baseline, a matched replay that protects required behavior, and a retained
regression case. Check sources for external claims and name missing evidence.

For authorized GUI actions or visual claims, load the
[shared GUI decision](../skills/shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence)
from the common entry routes, independent of optional Ponytail coaching. Keep the
conditional decision in that owner; add short workflow pointers only where needed,
including explicit edit verification as well as findings. Use current semantic
targets when available, rendered evidence for appearance, and report missing host
modalities rather than claiming parity. Complete source/CLI evidence needs no browser.
All-entrypoint and portable archive checks must test the actual conditional
instruction and GUI anchor, not fragment-stripped reachability. Discovery proves
that instructions are available, not that a model read or followed them.

## 9. Adapters stay thin

`adapters/skills/<name>/SKILL.md` names the host contract, links the host-neutral
skill and adds only host mechanics such as invocation metadata and tool names.
Put the host contract and workflow before supplementary references. Keep policy
in the workflow.

## 10. Deletion is a valid outcome

A skill whose job a sibling already does is a candidate for removal, not a rename. The
repository keeps one owner per job.

## 11. Dispatched work starts fresh

A skill that dispatches a subagent or worker says to start it in a fresh context
window, states its scope and completion criterion, and marks a read-only run as
read-only. A fork inherits the context the dispatch was meant to escape.

*Source:* the upstream repository's `AGENTS.md` states this for every skill.

## 12. One map over the set

A growing set of user-invoked skills needs one router skill that names the others and
when to reach for each: `ask-kit` here, upstream's `ask-matt`. The router is
orientation, never authority, and it reads a skill's `SKILL.md` before describing it.
Link each situation directly to the workflow that owns the command. Include any
qualifier needed to preserve the user's limits. Check the links in the shipped
package as well as the checkout.

*Source:* upstream `.agents/invocation.md` (router skills) and
`skills/engineering/ask-matt`.

## 13. Name the excuses and warning signs

High-risk skills carry `## Common Rationalizations` and `## Red Flags` before
`## Boundaries`. These are the skills in `PILOT` in `tests/test_skill_standard.py`; other
skills omit both sections. The table names the excuses that skip the process and the reality
that rejects them. Keep only excuses that the steps do not already answer. The list names observable signs that the skill is being violated.
Keep `**Done when:**` as the single completion line; do not add a second checklist.
Link the [Definition of Done](../skills/shared/DEFINITION-OF-DONE.md) where the skill
closes or reviews work.

*Source:* addyosmani/agent-skills at revision
`1be8e34187e34647bb83adc3a1323b26ae6f6abe`, adapted to Kit's explicit-only standard.
General criteria come from its pinned
[Definition of Done](../skills/engineering/upstream/references/definition-of-done.md);
Kit-specific gates live in the shared reference.

Tier 3 trace grading lives in [evals/README.md](../evals/README.md). It grades a
recorded trace against `evals/tier3/<skill>.json`; it does not call a model or prove
live adherence. The checked-in traces are synthetic fixtures.

## Deliberate differences from upstream

- **No bucket split.** Every folder is discovered; `skills/shared/` holds contracts and
  is not a skill.
- **No per-skill docs page or published URL.** `docs/workflows.md` and
  `docs/cross-host.md` carry the human-facing description and host invocation.
- **No em-dash ban and no changeset tool.** ASD-STE100 rules in
  [shared/COMMUNICATION.md](../skills/shared/COMMUNICATION.md) own prose style.
- **Pinned vendoring.** Upstream bytes live under `upstream/` with `UPSTREAM.json`
  hashes and the license; policy lives in the local adapter.
- **No auto-activation or Addy lifecycle commands.** Kit keeps explicit-only
  commands and `ask-kit` as its only router; Addy's phases map to existing
  owners instead of a second command set. High-risk skills adopt Addy's
  rationalization and red-flag sections.

## Unlicensed upstream: Sakurai pointer

The [`sakurai` wrapper](../skills/sakurai/SKILL.md) ships pointer-only. On
2026-11-25, [kociden/sakurai-skill](https://github.com/kociden/sakurai-skill) had
no LICENSE file, GitHub reported no detectable license (license endpoint HTTP 404),
and no owner's written redistribution grant was available. There is no grant URL
or grant condition to encode. On 2026-12-12 a
[license request](https://github.com/kociden/sakurai-skill/issues/1) was opened upstream; until the owner answers with a
license or written grant, the wrapper stays pointer-only. The [source note](../skills/sakurai/UPSTREAM.json)
records the checked URLs, evidence and empty file inventory. Package inventory
already includes `skills/` and `adapters/`, so it ships the wrapper and portable
adapter without upstream text, tools, examples or images.

The requested commit `c138943cd6c35276d02e9bcbcf9e4332e58aa2ef` returns HTTP 404
upstream. Observed main `913dc46b9dedc5e0b12e3834d25d684cf8213f87` matches the
requested timestamp and skill blob, but is not a replacement vendoring pin.
Links point to that commit (`link_revision` in the source note, rechecked
2026-12-11); no byte-integrity pass is claimed for this pointer.
Before vendoring, obtain the owner's written redistribution grant, record its URL
and summary in the source note and this section, and resolve the verified commit.
Encode any grant conditions in the wrapper and source note, then preserve upstream
bytes and verify their recorded hashes under the pinned-vendoring convention.

Upstream is an unofficial fan-made resource based on Masahiro Sakurai's
[桜井政博のゲーム作るには / Masahiro Sakurai on Creating Games](https://www.youtube.com/@sora_sakurai_jp)
YouTube series, whose copyright holders are Masahiro Sakurai and Sora Ltd.
Its AI summaries of automatic YouTube captions may contain transcription errors
and are not human-verified or verbatim statements. Check the original videos.
The wrapper preserves this caveat and attribution without implying endorsement.

## Review checklist

- [ ] Description is a one-sentence summary under 60 characters, with no "Use when…".
- [ ] `## Boundaries` names the real siblings by command.
- [ ] `**Done when:**` is checkable from the conversation or the repository.
- [ ] Steps are in order; branch-only reference sits behind a live pointer.
- [ ] The skill is within the [size budget](#4-steps-first-reference-behind-a-pointer), with its key rules first.
- [ ] No rule is stated twice in the repository, and no sibling's mechanic is restated.
- [ ] Handoffs name a command the host exposes.
- [ ] Claims stop at executed evidence.
- [ ] The adapter adds host mechanics only.
- [ ] A dispatching skill says to start the child in a fresh context window.
- [ ] The router (`ask-kit`) lists the skill, and the skill's Boundaries name
      the sibling a confused caller should use instead.
- [ ] High-risk (`PILOT`) skills carry `## Common Rationalizations` and `## Red Flags`,
      and link the Definition of Done.
- [ ] The standing Definition of Done is separate from task acceptance and names
      local commit, integration, push, deployment and live qualification separately.
- [ ] Tier 3 trace specs have a passing fixture and the evaluator refuses a
      forbidden action; `tests/test_skill_trace_evals.py` passes.
- [ ] Checks pass: `python3 scripts/check.py tests/test_skill_standard.py` plus the
      modules that read the touched files.
