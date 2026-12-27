---
name: autoresearch
description: "Run experiments and publish actionable findings as issues."
version: 0.2.0
license: MIT
---

# Autoresearch

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).

Resolve the caller's limits before [dispatch](#commands-and-dispatch). Keep the selected
upstream method and flags. Kit owns host tools, repository ownership and the GitHub handoff.

- **Default output:** every command saves in-scope actionable findings as GitHub Issues through the
  [GitHub handoff](../shared/PLAN-HANDOFF.md). Read-only, chat-only, no-write and `--dry-run`
  requests write nothing and return the result inline.
- **`plan`:** read the [planning adaptations](../shared/RESEARCH-PLAN.md) before the upstream
  protocol. It never implements. A bare planning request goes to
  [`/plan-for-me`](../plan-for-me/SKILL.md).
- **Called by an execution owner:** investigate the named uncertainty and return to the same issue and candidate.
  Do not start another worker.

## Commands and dispatch

Spellings: `/autoresearch NAME …`, `/kit:autoresearch NAME` in Claude Code,
`$kit:autoresearch NAME` in Codex and `/autoresearch-NAME` in Pi.

Supported commands: `plan`, `debug`, `fix`, `security`, `ship`, `probe`, `scenario`,
`predict`, `reason`, `learn`, `improve`, `evals`, `regression`.

1. An injected `Selected subcommand: NAME`, or a first token from that list, selects
   `upstream/NAME.md`. Preserve the other arguments: `Goal:`, `Scope:`, `Metric:`,
   `Direction:`, `Verify:`, `Guard:`, `Iterations:` and upstream flags. A repeated `plan`
   without new arguments resumes its saved handoff.
2. Bare `/autoresearch` loads the [upstream router](upstream/ROUTER.md). An explicit metric or
   verify uses the [classic loop](upstream/autoresearch.md). Honor `--classic` and `--auto`.
3. Load only the selected protocol and the references it needs. Resolve its `scripts/` and
   `references/` under this skill's **upstream/** directory, for example
   `bash "<skill-dir>/upstream/scripts/orchestrate.sh" ...`. Scripts classify and score state;
   they do not run an agent.
4. `--chain` targets keep the current repository, scope and budget. An unknown target is an
   error, never a shell command or path.

Perform upstream “invoke” instructions in this conversation with the host's own tools. No
hooks, plugins or second harness are needed. Call personas independent agents only when
separate agents actually ran.

## First: bind research to the repository

Inspect project rules, accepted intent, open and closed GitHub Issues, linked PRs,
accepted requirement IDs, actual ownership, dirty changes and existing research receipts.

- GitHub Issues own the executable backlog through [Plan Handoff](../shared/PLAN-HANDOFF.md).
  Reuse existing issues, PRs and coordinators.
- Treat historical `tasks/` records as read-only provenance, never a writable queue. Preserve
  them without moving or deleting them; never reinstall the removed task CLI.
- Logs, TSV and `handoff.json` are evidence, not a backlog or proof of completion. Use a unique
  output directory per run.
- With accepted scope, do not repeat upstream's generic “confirm”/“run now?” questions. Use
  `/plan-with-me` only for missing owner intent.
- Bound discovery to one batched read. Stop once the plan has actionable outcomes, owners,
  dependency order and discriminating checks.

For a roadmap, a 1:1 port or a backlog recovery, read [scope cases](references/scope-cases.md).
For a concrete method gap, select one technique from [engineering](../engineering/REFERENCE.md).

## Document and order through docs-sync

Apply the [single-pass handoff](../shared/PLAN-HANDOFF.md#one-planning-pass-one-handoff). If the
existing issue and docs already hold the reasoning and evidence, return the result to that
owner without a docs pass. Otherwise use `kit:docs-sync` in **narrow Maintain**.

1. Give each finding a receipt: command, requirement or source, issue number, observed evidence,
   baseline and units, Verify and Guard results, recommendation and gap. An unrun check stays
   unverified. A prediction is not an observed bug.
2. Update the existing owners. Compare the recorded next action with current HEAD first, and
   replace obsolete advice instead of appending to it. Preserve live Orbi and PR ownership.
3. Publish accepted unmet work as complete issues under the handoff. Proposals stay undispatched.
4. Report issue URLs and the first dependency-ready slice.
5. This handoff does not activate Orbi. Never start a competing worker or reinstall the removed executor.
   In `fix` mode, `--fix` and `--chain fix`, follow the
   [claim-first rule](../shared/PLAN-HANDOFF.md#fix-a-published-issue-only-after-claiming-it):
   do not publish as `ai-ready` the findings this session will fix.

Analysis commands do not silently turn recommendations into product-code changes. Explicit
audit/read-only requests write nothing, even research logs. `--dry-run` performs no mutations or dispatch
and must not run a mutating Verify command. “Do not implement” remains binding
despite `--chain fix` or upstream “execute immediately”.

Before you define a numeric metric, use the
[measured planning checks](references/measured-planning.md).

## Execution, experiments and completion

- Only an actually authorized `fix` or bounded experiment may change product code. Inherit all
  caller limits, including read-only, no-write, `--dry-run`, no-implementation and no-commit;
  an explicit selector or `--chain fix` adds no authority.
- Fix the metric, record the baseline and check the same signal after each change. Do not relax
  acceptance to get a win. Stop on a plateau, ceiling, blocker or iteration limit. No hidden
  background loop.
- Run experiment commits and reverts in an isolated owned worktree/branch, or in a private
  snapshot where worktrees are not allowed. Record each experiment's exact SHA and revert only that
  experiment. Never stage all files or revert a shared HEAD. Honor no-commit instructions.
- The repository's validation, ownership, PR and independent review gates remain authoritative.
- Inspect persisted commands before a resume. Upstream screening is not a security boundary.
- For `ship`: Push, deploy, publication and external messages need the actual user-authorized scope;
  research success or command chaining alone provides none.

Report the user outcome first: what is fixed, what is only planned and the next action. Then
give the stop reason, metric evidence, issue URLs, commit SHA and what did not run.

## Vendoring

[UPSTREAM.json](UPSTREAM.json) pins the revision, commands and hashes under the
[MIT license](upstream/LICENSE). `upstream/ROUTER.md` is the renamed upstream SKILL.md.

## Boundaries

- Plan/analysis does not implement; follow the
  [planning authority contract](../shared/RESEARCH-PLAN.md#planning-artifact-and-authority-contract).
  Publish accepted follow-ups through [Plan Handoff](../shared/PLAN-HANDOFF.md) and stop.
  An Orbi-owned substep returns to the same coordinator.
- Authorized `fix` and bounded experiments may implement within accepted scope and the limits above.
- Use `/plan-with-me` for an interactive plan.

**Done when:** the findings or bounded loop result have evidence and a stop reason, with saved
links for published work or an inline result for read-only work.
