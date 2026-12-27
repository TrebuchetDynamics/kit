# Commands and repository workflows

GitHub Issues own executable work; Orbi owns delivery. Kit plans and supplies
explicit skills. See [support, setup and migration](github-native.md).

## Unblock repairs blocked GitHub work

Standalone `/unblock` resolves delegated decisions on issues, fixes stalled
PRs and merges eligible PRs. Use `/unblock read-only` for a report without
writes. A decision filed as an owner task can still be delegated. For example,
when the owner delegates the export format and existing consumers need CSV,
record CSV and its rationale. If that answers the whole issue, verify the
comment, close the issue and revisit dependents. A required personal sign-off
stays with the named person. The skill triages owner tasks
and issues with no `ai-*` label toward `ai-ready`: it closes finished ones, converts
agent-doable ones, splits mixed ones and keeps only owner-only actions as owner
tasks. It reports the count and oldest open `owner-task` separately. It
[cleans stale labels on closed worker issues and rechecks base-red blocks after a base advance](../skills/unblock/references/stale-state.md#stale-issue-state).
Base-red recovery requeues the existing delivery with `ai-fix-needed`. Other
eligible `ai-planning` or `ai-blocked` issues use `ai-ready` only after the plan
is complete or the blocker is repaired (both when both labels apply). It verifies
whether work resumed. Read-only requests, explicit pauses,
existing PR ownership and human gates remain binding; the skill does not grant
GitHub access or activate Orbi. `/unblock all` starts with the
[read-only inventory of repositories in local Orbi deployment configs](../skills/unblock/references/inventory.md).

When requirements change, [hand the retained work back on the same issue](../skills/unblock/references/handoffs.md#changed-requirements-hand-back-on-the-same-issue).
Name the commit, the missing behavior, and how to verify it. A handoff is not
evidence of resumed work. See [ADR 0002](adr/0002-hand-back-incomplete-work-on-the-same-issue.md).

Its [PR phase](../skills/unblock/references/blocked-prs.md#blocked-prs-owner-first-repair-records)
accounts for every scoped open PR, including those without linked issues. It reuses
the exact repair's existing issue, owner and branch, with deduplicated evidence
comments for live workers. [PR delivery](../skills/unblock/references/pr-delivery.md)
fixes released branches in place. Orbi repairs use its claim and handoff
protocol. Orbi retains review and merge. For ordinary eligible PRs, the
session verifies review, CI and branch rules and merges the checked head
without asking again. A queued PR stays pending until the merge is verified.
Only uncovered actionable repairs or independent
prerequisites need linked issues under the existing publication contract. Held,
pending and unknown gates stay explicit. Publishing a repair issue is not recovery.
See [Unblock](../skills/unblock/SKILL.md) for the full workflow.

## Bundled Ponytail

All workflows apply the [shared Ponytail method](../skills/shared/PONYTAIL.md)
within their existing authority. `/ponytail [lite|full|ultra|off]` reports or changes
only the conversation's Kit preference. `/ponytail-review`,
`/ponytail-gain` and `/ponytail-help` are one-shot reports;
they do not implement, publish, start an extra reviewer or change persistent modes.
[`/ponytail-debt`](../skills/ponytail-debt/SKILL.md) checks shortcut markers against
revisit triggers and publishes supported, uncovered outcomes in the same invocation.
It keeps the ledger as context, not a queue. Unreached or missing triggers create no
issue. Explicit read-only/dry-run/no-write reports inline; no-dispatch holds readiness.
It stops after publication and does not implement or activate services.

An ordinary [`/ponytail-audit AREA`](../skills/ponytail-audit/SKILL.md) analyzes the
requested scope and publishes warranted issues through Plan Handoff in the same
invocation, without selection or confirmation. It reports verified links and held
reasons, then stops; zero qualifying findings means zero new issues. Explicit
report-only/read-only/no-write/dry-run returns inline findings without writes.
No-dispatch, ownership and human gates remain binding. Default publication does not
implement findings or activate services; explicitly authorized local fix/apply
modes remain separate.
See [portable host invocations](cross-host.md#bundled-ponytail-on-every-host).
Existing external command owners keep their handlers; the bundled skills remain
available as `kit:ponytail` and `kit:ponytail-review` (and the other names).

All workflows inherit the [shared freshness and ownership contract](../skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership).
Read-only/audit/questions/dry-run never fetch or mutate Git. Standalone writable
Plan With Me / Plan For Me apply the shared
[planner freshness exception](../skills/shared/PLANNER-FRESHNESS.md#standalone-planner-freshness).
Other planning routes read permitted remote source without syncing. Planning never commits.
Implementation verifies baseline/ownership and isolates stale/shared source;
delivery/sync follows the invoked command's scope and caller restrictions.

[`/push`](../skills/push/SKILL.md#fast-path) commits all eligible changes in the
invoking checkout only, pulls verified upstream `main`, then delivers all eligible
commits to remote `main`. It includes staged, unstaged, deleted and ordinary
non-ignored untracked files, including edits made after staging and released work
by other authors. No separate completion note or marker is required.
Narrower requests still win. Use `/git-commit-push` for its separate branch and
sweep modes.

The skill checks provenance and writer inactivity, then rechecks HEAD, index
bytes and file contents before staging explicit paths. It reports drift as
`Save pending` and refreshes the affected evidence. Secrets, private runtime
state, ignored output, active or uncertain ownership, pauses and recovery holds
stay untouched. It reports exclusions by path and reason without contents.
Linked checkouts give no access to canonical files. Only registration metadata
is used for placement and boundaries, including nested worktrees.

Local inspection and paginated GitHub discovery can run together. Remote-only
Orbi work remains visible. Merged changes enter through upstream. Open Orbi PRs
stay with their coordinator. Closed-unmerged, failed, paused and unknown work
stays untouched. Incomplete API coverage holds dependent work while independent
verified work can proceed.

After committing, the skill fetches once and fast-forwards or merges divergent
history. It isolates unsafe landings. Matching tips skip duplicate checks and
publication. A clean checkout ahead of main still needs delivery. Required checks
and review apply to the assembled candidate. The skill pushes directly where
permitted or opens and merges a PR under repository policy. Missing checks,
missing review or an unmerged protected PR remain pending.

After verifying inclusion on remote `main`, the skill scans the invoking checkout
again. One follow-up pass delivers new eligible work that arrived during CI.
Further arrivals stay visible as pending. Receipts identify the checkout, local
commits, incoming changes, selected and final SHAs, checks, remote inclusion,
remaining local sync and pending URLs with reasons and next actions. They say
other worktrees were not inspected. Offline traces alone cannot prove live delivery.

## Commands

Use GitHub Issues/PRs and Kit's read-only `/orbi status` for current delivery
status. Repository status reports effective settings and their provenance as well
as the queue and activity. If you need to know why issue #47 was not claimed or
what attempts were recorded, run [`/orbi status --issue 47`](../skills/orbi/references/lifecycle.md#one-issue-detail).
Keep the repository summary if issue detail is unavailable; check the selected
engine and read access rather than inferring from labels. Upstream `orbi doctor`
is diagnostic; don't substitute upstream `orbi status`, which can fetch refs.
The table uses Pi spelling; Claude Code prefixes `/kit:` (for
example `/kit:plan-with-me`) and Codex prefixes `$kit:`. Existing host commands
keep their handlers; existing owners win collisions.

| Command | Purpose |
| --- | --- |
| `/orbi [status\|version\|explain\|config\|health\|workers\|history\|events\|insights\|setup\|start\|update\|stop\|prune\|help]` | [Lifecycle controls and host inventory](../skills/orbi/SKILL.md): `status all [--work] [--verbose\|--json]` summarizes observable local deployments and GitHub API budget without repo selectors (partial coverage is explicit); `--work` adds per-repo issue counts; `version` reads the selected deployment engine release/revision without full status or bootstrap probes; bare status is read-only, setup starts by default via the existing start path; setup --prepare-only prepares without activation; authorized setup/start prepares if absent then schedules, stop drains without killing workers; Linux controls, macOS read-only status/version; help prints the action reference read-only on any platform |
| `/git-commit-push` | Commit the current branch, sync and push its verified upstream with scoped changes (`no pull` or `no push` narrows it); `pull`, `sync` or `merge <branch>` only integrates |
| `/git-commit-push all` | Also merge every finished worktree into the base branch: inventory first, merge only eligible clean unmerged ones, keep owned, unknown, dirty and locked worktrees |
| `/push` | Save eligible invoking-checkout changes only, pull verified `main`, then deliver to `main` through the repository's landing route; other worktrees uninspected, open Orbi work reported without takeover |
| `/lgtm` | [Continue within inherited authority](../skills/lgtm/SKILL.md): accept unambiguous choices, clarify only ambiguous planning choices; standalone plan approval does not authorize implementation |
| `/docs-sync` | Maintain repository documentation |
| `/update-kit` | [Refresh dedicated upstream source and reinstall the suite](../skills/update-kit/SKILL.md); explicit only, full-suite/restart effects; [preview and ownership](installation.md#update-kit) |
| `/plan-with-me` | Resolve missing intent, then publish complete GitHub Issues |
| `/plan-for-me` | Investigate accepted scope and publish complete GitHub Issues without an interview |
| `/grill-me` | Stress-test a plan through questions |
| `/autoresearch` | Route a research goal or run a bounded metric loop |
| `/heurisma` | Research a question with the scientific method and write a working-paper report |
| [`/game-review`](../skills/game-review/SKILL.md) | Review gameplay and publish actionable findings as GitHub issues for Orbi. For AAA polish, use [production quality checks](../skills/game-review/references/production-quality.md) matched to the game's style and device. Request a [technique checklist](../skills/game-review/references/techniques.md) by area for itemized coverage. Each issue includes evidence and a playtest or measurement. Use `report only` for a review without writes. |
| `/100x <brief>` | [Build a prototype in this session](../skills/100x/SKILL.md); requires 100x CLI 0.1.1 on PATH. Kit does not install it. |
| `/impeccable` | Default UI skill. Every UI request, including a named redesign, [publishes detailed GitHub issues](../skills/shared/UI-FINDINGS.md) for Orbi; `apply` authorizes the local edit. Use `no-dispatch` to save without readiness, or `read-only` to preview. |
| `/forever-components` | Search the Forever index and retrieve only selected pinned components |
| `/genjutsu` | Design motion for an interface's interactions |
| `/motion-graphics` | Build and verify a seekable timeline |
| [`/playstore-listing`](../skills/playstore-listing/SKILL.md) | Generate local Google Play copy and artwork across listing languages. Use `read-only` for an inline audit. Explicit [listing publication](../skills/playstore-listing/references/publish.md) checks the live locale set and verifies readback. |
| `/brand-identity` | Compare brand directions and export the selected kit |
| `/ui-ux-pro-max` | Search the offline UI/UX database for design-system and token work |
| `/procedural-drawing` | Draw a CPU-rendered illustration from a selected style |
| `/genart` | Create seeded art and check Canvas 2D output locally |
| `/beautify-github-readme` | [Audit README reader paths and publish verified issues](../skills/beautify-github-readme/SKILL.md); explicit redesign/hero and audit-only requests keep their scope. Use `no-dispatch` to withhold readiness, or `read-only` for an inline report without writes. |

For the Orbi first-deployment journey, `/orbi help` gives context-free examples and
recovery. Use `/orbi setup --dry-run --pi-providers /path/to/models.json --pi-provider
PUBLISHED_PROVIDER_ID --pi-model PUBLISHED_MODEL_ID` to preview, then remove
`--dry-run` to prepare/validate and activate. New preparation defaults to installed
Pi-Bolt; `--harness pi` selects stock Pi. Existing valid targets skip preparation;
omit selectors to preserve their saved routing. Missing explicit `--config` and
partial targets require deliberate repair, not automatic setup/resume. An absent
preview defers staging-dependent checks; planned, prepared, activated and
live-qualified remain distinct. Public setup expresses scheduling intent and starts
by default, subject to the same technical checks as start. A failed check reports
the blocker, not a silent prepare-only result. Use `setup --prepare-only` for non-activating preparation
(direct Python helper `setup` stays unchanged). Public `--resume-setup` requires
`setup --prepare-only --resume-setup`; otherwise reject before mutation and show
that corrected command with the original arguments. Status inspects
configured harness/slots separately from process/observed-unit evidence, and stop
drains without killing workers. See the [lifecycle reference](../skills/orbi/references/lifecycle.md#start).

Both planners use the pinned Autoresearch planning method and shared
[planning craft](../skills/shared/PLANNING-CRAFT.md). They save decisions in their
existing document owners and executable plans as GitHub Issues, not local task
stores. A clear task needs no interview. Resolve consequential choices and run a
builder check before publishing the full batch under
[Plan Handoff](../skills/shared/PLAN-HANDOFF.md): native `blockedBy` dependencies,
optional `ai-epic` coordination, readback and `ai-ready` last.

`/plan-with-me` asks the highest-impact unresolved intent question, researches
repository facts itself and marks guesses. A bare "yes" or LGTM accepts the clear
recommendations in the latest round, including a batch; only genuinely ambiguous
choices need clarification. `/plan-for-me` investigates and chooses
within delegated scope without an interview. Both reuse accepted answers and
existing issues. Questions-only/read-only/no-write/dry-run requests save nothing,
locally or on GitHub. Explicit no-dispatch requests retain `ai-planning`; ordinary
writable planning can publish work an existing Orbi deployment consumes immediately.
Neither planner implements or starts a service.

After a state-machine analysis, grill discussion, bug harvest or UI review, invoke
`/plan-for-me` to turn the conversation's concrete findings into scoped GitHub
Issues. You do not need to paste the report again. Both planners reuse accepted
answers and current evidence, skip completed fixes, and keep unsupported proposals
separate. Distinct buildable outcomes become separate issues, not one ticket per
message or one giant ticket for the whole conversation.

Before publication, chat shows a **Plan preview**: each proposed issue's title,
observable change, acceptance signal and dependencies, plus reused issues and held
questions. After publication, the receipt replaces proposed keys with verified
links and ready/waiting/held states. The preview is not another approval round.
Use `/plan-for-me preview only, no writes: plan these findings` to inspect without
publishing. Planning never claims that a ready label proves Orbi pickup or delivery.
See [conversation intake and preview](../skills/shared/PLAN-HANDOFF.md#conversation-findings-to-issues).

`/plan-for-me` with no concrete objective in either the request or relevant
conversation starts project discovery instead of asking you for a goal. It reads the
repository's accepted intent, code, tests and task history, separates accepted and
derived engineering goals from new product proposals, and saves only the highest
value executable frontier. It does not promote a speculative feature into runnable
work or invent a roadmap for a project with no accepted objective. An explicit
outcome keeps focused planning; `read-only` writes nothing; an Orbi-owned
substep returns to its same coordinator and named issue. Repeated invocations reconcile the last plan and
changed evidence, so unchanged inputs add no duplicate tasks or empty planning
commit. The [discovery protocol](../skills/plan-for-me/references/discovery.md)
defines the evidence labels, gap classes and report.

For example, type `/docs-sync update the architecture documentation` in Pi, or
`/kit:git-commit-push only src/; no push` in Claude Code. Arguments are passed as
text to the skill, never executed as a shell command by the plugin. These are
conversational slash commands, not shell subcommands. The agent loads the skill and
performs its instructions using the current conversation and tools.

Bundled skills also remain available by their qualified names, such as
`kit:docs-sync`. Supporting files stay next to their `SKILL.md`. Shared contracts live in
[`skills/shared`](../skills/shared/COMMON-CONTRACT.md), alongside the skill folders;
Resolve helper commands from the loaded skill rather than assuming a host home.
An existing built-in or previously registered plugin command wins a name
collision; the skipped alias produces a warning and the qualified skill remains
available. Choose distinctive names to avoid collisions with other plugins,
local skills, and configured quick commands.

Public skill names match the workflow names. Source directories stay stable for helper links:

| Primary command | Public skill ID | Compatibility command |
| --- | --- | --- |
| `/plan-with-me` | `plan-with-me` | None |
| `/plan-for-me` | `plan-for-me` | `/autoresearch-plan`; runs the Autoresearch skill's plan protocol with the same planning adaptations |
| `/docs-sync` | `docs-sync` | None |
| `/update-kit` | `update-kit` | None |

Grill Me is the challenge mode of Plan With Me; its old command still works but
is not advertised as a separate skill. Autoresearch protocols remain accessible
through their commands and the Plan For Me adapter. Plan With Me and Docs Sync do
not register the old repo-interview or repo-docs aliases. Do not rename helper
paths or saved receipt keys for presentation. Updating source does not refresh a
running host session's command registry: start a new session and verify the new
names before claiming they work.

Docs Sync and retained fix/apply modes decide routine engineering choices autonomously within the
accepted scope. The executing session (or an optional authorized delegate) works
from the selected task, accepted decisions, scope, checks
and completion rules. For a concrete method gap or explicit request, they select one
[Addy protocol](../skills/engineering/REFERENCE.md). The executing workflow retains authority;
protocols supply techniques within its contract. Handoffs record methods that
materially changed a decision or artifact, with their check results.
Missing owner intent or authority remains an explicit question;
loading a skill alone is not proof of applying it.

The [engineering cycle](../skills/shared/ENGINEERING-CYCLE.md) is an optional routing
reference when method selection is unclear. A ready task needs no routing prepass.
A documentation-only `/docs-sync` request does not launch workers. To continue
through a spec, publish complete issues for Orbi. Already-authorized fix/apply modes preserve
their stated scope and actual ownership.
Manual implementation includes authorized recovery and closeout. Review acceptance and
executed evidence precede canonical closure; no push or deployment is implied.
Skill availability and support files are checked at use time; a missing skill is
reported with its safe fallback, not silently treated as loaded.

At verified closeout, assess the actual diff, issue acceptance and affected docs.
Update current behavior and operating instructions where needed; report remaining
documentation gaps with their resume condition. GitHub issues, PRs, checks and
reviews retain delivery evidence. A docs pass is not worker execution, merge or
live acceptance, and no retired executor report schema is required.

## Wigolo

Use `/wigolo` in Pi, `/kit:wigolo` in Claude Code or `$kit:wigolo` in Codex.
For example, `/wigolo Python 3.14 release notes site:python.org` searches the
public web and returns verified links or explains what could not be confirmed.
A bare command asks for a topic before making any network request.

The [search workflow](../skills/wigolo/SKILL.md) prefers Wigolo MCP, then a
local CLI. The first CLI search can download [Wigolo through npm](dependencies.md#current-source-policy).
Queries reach search providers. Use only public search terms.

## Autoresearch

Kit vendors [uditgoenka/autoresearch](https://github.com/uditgoenka/autoresearch)
v2.2.2 at the revision in [UPSTREAM.json](../skills/autoresearch/UPSTREAM.json), with
its MIT license and runtime scripts. It ships in every host package; no separate
installation is required.

Use `/autoresearch` for goal routing or a metric-driven loop. All 13 upstream
subcommands are available:

`plan`, `debug`, `fix`, `security`, `ship`, `probe`, `scenario`, `predict`,
`reason`, `learn`, `improve`, `evals`, `regression`.

Use `/plan-for-me` for planning. Legacy `/autoresearch-plan` remains available.
Other subcommands retain their names: for example, `/autoresearch-debug` in Pi.
`/autoresearch plan ...` also works. Existing command owners keep precedence.

```text
/plan-for-me reduce cache latency; document findings and schedule tasks; do not implement yet
/autoresearch Goal: reduce parser time Scope: src/parser Metric: milliseconds Verify: python bench.py Iterations: 10
```

GitHub Issues own executable plans and progress. Autoresearch persists accepted
findings through [Plan Handoff](../skills/shared/PLAN-HANDOFF.md); do-not-implement
still permits that planning handoff, while explicit read-only/chat-only/no-write
or dry-run writes nothing. Existing legacy records stay migration evidence.
Retained authorized implementation never uses the removed executor.

The [Autoresearch adapter](../skills/autoresearch/SKILL.md) connects research to docs-sync:
findings update existing documents, matching issues are reused, and accepted gaps
become complete issues with outcome, scope, acceptance, verification and native
dependencies. Publication does not create a timer or activate Orbi. Read-only
and planning-only requests remain scoped.
Upstream flags and analytical methods are retained; host-specific tools, generic
confirmation prompts, experimental Git handling and documentation handoffs follow
the adapter. Claude-only hooks are not installed.

## State machine

[State Machine](../skills/state-machine/SKILL.md) maps lifecycle rules scattered
across functions, fields and services. It reports state predicates, transition
rules, source-backed counterexamples and coverage gaps, then publishes all supported,
buildable, uncovered outcomes in the same invocation through
[Plan Handoff](../skills/shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff).
It reconciles existing/owned work, groups findings that share a fix, previews in chat
without waiting for selection or approval, reports verified issue links and stops.
The default route neither repairs code locally nor starts Orbi.

| Host | Invocation |
| --- | --- |
| Claude Code | `/kit:state-machine` |
| Codex | `$kit:state-machine` |
| Pi | `/skill:state-machine` |

In Pi, this is a native skill command, not a `/state-machine` extension alias.
After updating the installed package, reload skills in the host before use.

```text
/skill:state-machine inspect checkout retries and cancellation
/skill:state-machine find all implicit state machines in this app; no writes
/skill:state-machine inspect checkout retries and cancellation; report only
```

Each actionable finding needs the trigger, initial and resulting state, violated
invariant, source location and regression sequence. Undecided product rules are held
with the missing input; independent qualifying findings continue. Zero qualifying
findings means zero new issues. Explicit report-only, read-only, no-write or dry-run
returns findings inline with no GitHub, document or scratch writes. No-dispatch,
ownership, pauses and human-only gates still apply. Publication failures use Plan
Handoff's unsaved/partial receipts and reconciliation, not a replacement queue.

### Publish contextual findings

After a state-machine report, a bare Bug Harvest invocation in the same conversation
uses its findings as the bounded publication scope. In Pi:

```text
/skill:bug-harvest
```

Pi accepts `/bug-harvest`, Claude Code uses `/kit:bug-harvest`, and Codex
uses `$kit:bug-harvest`. No finding IDs, copied report or extra prompt are required:
the [contextual handoff](../skills/bug-harvest/SKILL.md#findings-from-the-preceding-response)
reuses the state map and evidence, then verifies each defect's reproducer,
observed/expected behavior, impact and regression check. It does not start local
repairs, and it reconciles any issues already published by State Machine.

An ordinary `/bug-harvest AREA` likewise analyzes and publishes in one invocation.
Bug Harvest reconciles existing work, groups shared fixes and publishes every
supported, buildable, uncovered outcome through Plan Handoff. The preview does not
wait for approval: native dependencies precede `ai-ready`, and verified issue links
end the invocation. Uncertain findings are held with reasons while independent work
continues. Zero qualifying findings means zero new issues.

Explicit report-only, no-write or dry-run returns findings inline without writes.
Explicit no-dispatch, ownership and human gates remain binding; a prior read-only
analysis does not by itself impose a continuing no-write limit. Publication does
not activate Orbi or prove delivery.

### Explicit local fixes

An explicitly requested and authorized fix/apply mode uses Bug Harvest with the map
and findings as its bounded repair scope in that invocation, separate from default
issue publication. To request repairs after a report, explicitly name the fix mode:

```text
/skill:bug-harvest fix these findings locally
```

The [authorized local fix branch](../skills/bug-harvest/SKILL.md#authorized-local-fixes)
verifies and fixes candidates one at a time, adds regression protection and runs
affected checks. It preserves ownership, review, PR and human-only gates, and does
not automatically commit or push. Explicit continuing user no-write and live-action
restrictions remain binding.

Planning, implementation and review use the shared contract's stateful-work trigger.
Bug Harvest, architecture review and Test Optimizer also link the
[analysis method](../skills/state-machine/PROTOCOL.md) at their relevant steps.
These are scoped reference loads, not automatic skill activation or wider authority.
The [online sources and example](../skills/state-machine/references/sources-and-example.md)
explain the method. Offline packaging checks do not prove exhaustive discovery or
live bug-finding effectiveness.

## Repomix

Use `/repomix` in Pi, `/kit:repomix` in Claude Code or `$kit:repomix` in Codex.
[Repomix](../skills/repomix/SKILL.md) is Kit's primary repository analysis
workflow. Choose a mode before running it.

| Pi example | Result |
| --- | --- |
| `/repomix map` | Compressed XML and an overview of entry points, modules and data flow. |
| `/repomix scope "src/my app"` | Full-text XML for a single local file or directory. |
| `/repomix impact validate_config` | Native source search for definitions, callers, affected behavior and tests. No pack or CLI required. |
| `/repomix report` | Local full-text XML and ranked findings without issue publication. |
| `/repomix` | Full review and publication of verified high-impact fixes as GitHub issues for Orbi. |

Use native source search for targeted questions. Compression can omit calls.
Read-only requests use existing evidence without creating files or issues.

For the default review or `report`, append a GitHub URL to compare upstream
with the current project. From Kit,
`/repomix report https://github.com/orbi-build/orbi` proposes improvements to Kit.
Omitting `report` publishes qualifying issues in Kit. Use `help` for
[command usage](../skills/repomix/SKILL.md#usage).

## Test optimizer

`/test-optimizer` finds justified reductions in executed cases, test code and maintenance cost
and publishes GitHub issues for Orbi in the same invocation.
It reuses the existing [test-suite optimization protocol](../skills/engineering/local/test-suite-optimization/PROTOCOL.md).
Prioritize deleting proven redundant, vacuous and obsolete tests, then shrink the
remaining fixtures and cases. A constant assertion such as `assert 0 == 0` needs
no replacement when the whole test protects no product contract. Preserve distinct
supported risks, not test counts. Rare security, data-loss and named regression
cases are not expendable merely because they rarely fail. Unchanged code or tests
unrelated to today's diff are not automatically obsolete.

A bare invocation analyzes the requested/current scope without editing tests. It
uses [Plan Handoff](../skills/shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff)
to reconcile existing work, preview without waiting, publish supported uncovered
outcomes and report verified links. It holds uncertain findings and continues
independent work; no qualifying findings means no new issues. Each proposed removal
names its retained equivalent detector and oracle, retired obligation or evidence
of no owned contract/invariant.

Explicit report-only/read-only/no-write/dry-run returns findings inline with no writes.
Only explicitly requested and authorized local fix/apply uses a separate supported
batch with existing ownership, review, PR and human gates. No-dispatch and pauses
remain binding. The default route does not implement findings or activate Orbi.
Actual reductions and measured runtime stay separate from proposals and unknowns;
neither mode silently skips tests or weakens CI.

Examples (Pi; Claude Code uses `/kit:test-optimizer`, Codex
`$kit:test-optimizer`):

```text
/test-optimizer tests/parser
/test-optimizer tests/parser; report only
/test-optimizer tests/parser; apply one batch; no commit or push
```

The [skill](../skills/test-optimizer/SKILL.md) defines the rare-scenario evidence
gate and before/after receipt. Offline packaging and decision probes do not
establish a measured suite speedup or live host effectiveness.

## Repository instruction reconciliation

[Agents MD Generator](../skills/agents-md-generator/SKILL.md) owns instruction-chain
inspection, source evidence and reconciliation. Writing For Agents owns wording
and structure and is applied by reference, not copied into a second method.

From the target repository in Pi:

```text
/agents-md-generator
/agents-md-generator audit
/agents-md-generator update only src/AGENTS.md
```

Bare invocation inspects the whole applicable chain and directly revamps both root
`AGENTS.md` and `CLAUDE.md` end to end, creating missing instructions as needed.
It can reorganize, consolidate or remove sections without a mode menu, diff approval
or follow-up. Valid requirements and compatible shared ownership survive, not the
old layout. A working symlink stays intact; it never grants writes outside the target.
Explicit `audit` or any read-only restriction returns findings and proposals inline
with no writes, including scratch, reports, issues or cache-writing tests. `update`
edits the requested scope without a second confirmation.

Inspect applicable ancestor/nested instructions, overrides, compatibility files,
commands, CI, generated ownership, source boundaries and maintained docs first.
Give each material rule a keep/update/move/remove/unresolved disposition with evidence
and reason. Preserve intended maintainer policy even when source disagrees; hold
conflicts with the precise question and continue independent accepted work.
There is no fixed length quota. Verify referenced paths/commands and separate checks
inspected, run and unrun. Report the actual diff and dispositions inline, not in a
permanent audit log. [Host spellings and package boundaries](cross-host.md#repository-instruction-reconciliation)
include explicit external target use.

During ordinary delivery, read the committed
[same-PR maintenance procedure](../skills/shared/AGENT-INSTRUCTIONS.md) only when
accepted work changes an instruction-bearing fact. Reconcile affected guidance in
the same PR; no affected guidance means no instruction edit. This is not a routine
full audit or automatic skill invocation. Full cleanup requires explicit generator
scope. Existing ownership, pauses, acceptance and PR/review gates remain.

## Writing for agents

`/writing-for-agents` applies mattpocock's skill-writing reference, the skill formerly
called `writing-great-skills`. Use it to write or prune a skill, an `AGENTS.md` or a
document an agent reaches through a pointer. Claude Code uses
`/kit:writing-for-agents`, Codex `$kit:writing-for-agents` and Pi
`/writing-for-agents`.

The pinned [reference](../skills/writing-for-agents/upstream/PROTOCOL.md) owns the
technique: pointer wording and branches, context and cognitive load, the information
hierarchy, completion criteria, leading words, positive instruction, progressive
disclosure and pruning of no-ops. [Skill mechanics](../skills/writing-for-agents/upstream/SKILL-MECHANICS.md)
answers only the skill-specific questions: model- versus user-invocation and router
skills. The local [adapter](../skills/writing-for-agents/SKILL.md) adds Kit scope,
GitHub issue authority, review and delivery limits.

Editing a document is not new authority. Keep every tested contract, move text
instead of rewriting meaning, and report lines removed with the tests you ran.
Offline link and packaging checks do not qualify model behavior.

## Brand identity and design systems

These commands run only when selected. `/impeccable` remains the default for UI
work that names no design skill, and `/ui-ux-pro-max` owns design-system and
token work. Claude Code exposes `/kit:brand-identity`; use `$kit:brand-identity`
on Codex.

- [`/brand-identity`](../skills/brand-identity/SKILL.md): start with a brief or
  an approved identity. Compare directions before choosing; the final PDF,
  logo files and tokens come from the chosen set only. The operation-specific
  preflight checks Python, Chromium and local font inputs without installing them.

Prepare any missing prerequisite explicitly and rerun the reported check. A
successful preflight does not prove a render or a model outcome.

## UI findings

`/impeccable` analyzes the requested flow and publishes supported, uncovered
outcomes through the [shared UI handoff](../skills/shared/UI-FINDINGS.md), then stops.
A named redesign, refinement or defect report takes this route; the `apply`
directive is what authorizes a local edit, under the selected playbook's delivery
gates. Each issue carries the handoff's detail contract, so a worker reproduces the
state and verifies the change without the chat. Existing issues are reused whichever
review found them; unaccepted visual preferences stay held. Captures are not attached
by default. Read-only/dry-run/no-write returns inline findings without saving;
unattended runs remain audit-only unless the accepted scope authorizes writes.
No-dispatch keeps published issues undispatched.

## Visual reference workflows

| Command | Example | Result |
| --- | --- | --- |
| [`/forever-components`](../skills/forever-components/SKILL.md) | `/forever-components Find a lightweight CSS loader and adapt it to our tokens` | Shortlist up to three matches; retrieve selected sources with their provenance and notices |
| [`/impeccable`](../skills/impeccable/SKILL.md) | `/impeccable critique this page against screenshot.png; read-only` | Study of a supplied reference image and UI critique, inline when no writes are allowed |
| [`/ui-ux-pro-max`](../skills/ui-ux-pro-max/SKILL.md) | `/ui-ux-pro-max design system for a fintech dashboard` | Matched style, palette, fonts and stack guidance from the offline database; saved files only on request |

For Forever, use `/kit:forever-components` in Claude Code and
`$kit:forever-components` in Codex. Search uses the local index and Python 3.9+
without a network connection. Retrieval needs access to the pinned GitHub source;
adaptation uses the project's browser checks, not the catalog's accessibility labels.

Use `/kit:impeccable` and `/kit:ui-ux-pro-max` in Claude Code,
`$kit:impeccable` and `$kit:ui-ux-pro-max` in Codex, and bare slash commands in Pi.
Reference-image study and UI critique go to `/impeccable`, which remains the
unnamed UI default. Select `/ui-ux-pro-max` for design-system and token work.
Project branding, tokens, frameworks and motion constraints take precedence.

UI/UX Pro Max search needs Python 3 and no network. Kit no longer measures a
live site's design tokens, and no skill replaces that workflow. Each
workflow checks its own prerequisites and reports missing ones without installing
anything. The linked wrappers identify the commands, repair paths, source pins and
license notices.

### Design inspiration

Ask for traits, not a copy of a brand. The selected skill checks the local brief,
assets and tokens before it searches the [offline references](../skills/shared/design-references/GUIDE.md#synthesis).
It cites the product slug and section or reports missing evidence. No other skill starts.

| Request | Result |
| --- | --- |
| `/impeccable read-only: Stripe typography + Linear density + Vercel restraint for settings` | One inline direction with sources, tradeoffs and exclusions. No writes. |
| `/impeccable apply Linear-inspired settings density; keep our colors and type` | Only compatible layout changes. Without `apply`, the [UI findings](#ui-findings) rules apply. |
| `/ui-ux-pro-max discover design references for a developer dashboard` | Reference matches by brief, separate from the UI/UX database results. |
| `/brand-identity compare our palette against Stripe; comparison only` | A requested benchmark, not a redesign or export. |

Use `/impeccable apply update DESIGN.md with the approved settings layout` to
request a file change. You see the proposed delta first. Conflicts need explicit
replacement approval. Locked tokens and unrelated sections stay intact.
`PRODUCT.md` and `.impeccable/design.json` each need separate permission. If a
required write is not authorized, you get the draft inline with no files saved.

## Motion workflows

| Command | Example | Result |
| --- | --- | --- |
| [`/genjutsu`](../skills/genjutsu/SKILL.md) | `/genjutsu specify enter and exit motion for this drawer; no edits` | A brief grounded in the existing stack, including the reduced-motion behavior |
| [`/motion-graphics`](../skills/motion-graphics/SKILL.md) | `/motion-graphics check ./motion.html, a 640×360 two-second loop; sample 0.37s and 1.28s` | PNGs from direct seeks, with repeatability, matching loop endpoints and visible change checked |

Use bare slash commands in Pi, `/kit:genjutsu` and `/kit:motion-graphics`
in Claude Code, or `$kit:genjutsu` and `$kit:motion-graphics` in Codex.
The commands load only on selection; `/impeccable` is still the unnamed UI default.
Genjutsu uses the current host's capabilities; team workflows need both user scope
and a delegation tool. A motion brief needs no browser or encoder. UI/UX data
questions use the `/ui-ux-pro-max` search tool, which needs Python 3.

For timeline rendering and optional export, see [capture prerequisites and
commands](../skills/motion-graphics/references/capture.md). Kit does not install
missing dependencies, change project design constraints or qualify model behavior
or device performance.

## Procedural browser 3D

Use [`/open-3d`](../skills/open-3d/SKILL.md) explicitly for a procedural scene,
exploded view, scroll film or scene capture. Use `/kit:open-3d` in Claude Code
and `$kit:open-3d` in Codex. The eight upstream protocols
are references, not separate commands. Keep the project's own stack and design
constraints. [Preflight and capture](../skills/open-3d/references/runtime.md)
explain the read-only requirements, viewport checks and time-zero MP4 workflow.
Encoded fps describes the file, not device performance.

## Responsive screenshots

`/responsive-screenshots` captures one or more pages at chosen viewport widths and
reports what each capture proves: the file, its real pixel size, whether the page
scrolls horizontally, console errors and failed requests. Its bundled
[capture script](../skills/responsive-screenshots/scripts/capture.py) drives the
installed Playwright library, so it works on every host without host-specific browser
tools.

Standard widths are `375x667`, `768x1024` and `1440x900`; `--scheme both` adds a dark
capture. Each capture fixes the viewport, device scale and reduced motion, waits on
network idle, an optional selector and document fonts rather than a fixed sleep, and
writes `report.md` plus `captures.json`. Exit status is `0` captured, `1` a capture
failed, `2` a usage refusal or horizontal overflow under `--fail-on-overflow`.

The workflow installs nothing, refuses URLs with embedded credentials, keeps captures
out of Git unless the request publishes them, and leaves design judgement to
`/impeccable`. A capture file proves a render happened, not that a layout
is correct.

```text
/responsive-screenshots src/app preview at 375x667 768x1024 1440x900; both schemes
/responsive-screenshots https://staging.example.com/pricing; fail on overflow
```

## Ladybird

`/ladybird` uses the headless [Ladybird](https://ladybird.org/) browser that
`./install.sh` installs as `ladybird` and `ladybird-driver`. It is the one Kit skill an
agent may load on its own, when a task needs a rendered page. One command prints the
page text after scripts run (`--headless=text`), the layout tree
(`--headless=layout-tree`) or saves a full-page screenshot (`--headless`).
`ladybird-driver` serves W3C WebDriver for clicks, typing and scripts. A failed load
still exits `0`, so the workflow reads stderr for failed loads and JavaScript errors
before it reports. It installs nothing itself and keeps captures out of Git.

```text
/ladybird what does http://localhost:5173 show after login loads?
/ladybird screenshot https://example.com at 375x667
```

## Ask Kit

`/ask-kit` is the map over Kit: one router that names the skill for a
situation and the next step it implies. It answers "which command do I want?", never
"what does that command decide?". It reads the chosen skill before describing it, names
one command, and sends you to that skill's `## Boundaries` when two look close.

The main flow is `/grilling` (or `/grill-with-docs` in a repository, `/grill-me` for an
existing plan), then `/plan-for-me` or `/plan-with-me` to publish GitHub Issues,
then Orbi delivery. `/git-commit-push`
handles separately authorized local publication. On-ramps cover a bug (`/bug-harvest`), a bloated suite
(`/test-optimizer`), dead code (`/unused-code`), a folder split
(`/split-folder`), shallow modules (`/improve-codebase-architecture`), a held
queue (`/unblock` within its recovery scope), drifted docs (`/docs-sync`) and measured research
(`/autoresearch`).

The router grants no authority. Scope, review gates, publication and live operations
keep their own rules, and a map is not a substitute for the skill it names.

## Grilling and architecture review

Three pinned mattpocock/skills references now run on every host.

`/grilling` is the interview engine: a design tree, a frontier of decisions whose
prerequisites are settled, one numbered round per frontier with a recommended answer
for each question, and an empty frontier as the done condition. Facts are the agent's
job; decisions are the owner's.

`/grill-with-docs` runs that interview for a plan or design, then records what it
settles: an ADR for a decision with alternatives and a reason, a glossary entry for a
named concept or resolved ambiguity. It follows Docs Sync for the write rules.

`/improve-codebase-architecture` uses Repomix maps and native source search
for discovery. It applies Ponytail to
challenge shallow modules, leaking seams, duplicated rules, concrete bugs and measured
performance costs. It verifies findings in source and ranks defects before structural
waste. The architecture publication pilot uses the shared
[single-invocation specialist handoff](../skills/shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff):
one ordinary invocation analyzes and publishes warranted GitHub Issues, previews in
chat without waiting for selection or confirmation, reports links and stops. It
requires affected callers, failure or measured cost, the smallest compatible fix,
risk and a check. Existing/owned work is reconciled; uncertain findings, speculative
refactors and unresolved ADR decisions stay held with reasons while independent work
continues. No qualifying findings means no new issues. Other skills' defaults do not change.

Writable modes also produce a temporary HTML report, never a governing issue source.
Explicit `report only`, `read-only`, `no-write` or `dry-run` returns inline findings
without GitHub, document or scratch writes. Default publication does not implement
findings or activate Orbi. No-dispatch,
ownership and human gates still apply. Explicit `fix`, `apply`, `patch` or `optimize`
requests instead implement one bounded finding within the skill's accepted scope,
with regression evidence, affected checks and Ponytail review in the existing review
lane. Unresolved design or ADR choices still need a decision; no new
commit, push or deployment authority is implied.

Examples (Pi; Claude Code prefixes `/kit:`, Codex prefixes `$kit:`):

```text
/grilling the retry design; recommend answers; read-only
/grill-with-docs the cache plan; record ADRs; no commit
/improve-codebase-architecture src/runner
/improve-codebase-architecture src/runner; report only
/improve-codebase-architecture src/cache; fix the highest-severity verified finding; no commit
```

Grill Me remains Plan With Me's challenge mode; it loads Grilling for the mechanic and
adds only the plan-specific question branches. Offline link and packaging checks do not
qualify a live interview or a rendered report.

## Pinned engineering reference

The engineering pack is a **reference**, not a command: there is no `/engineering`
entry in Claude Code, Codex or Pi. Work, Docs Sync and Autoresearch read
it on demand; ready tasks need no separate invocation. Select a technique when a
method gap is concrete:

```sh
python3 "<toolset>/skills/engineering/scripts/route.py" --protocol performance-optimization
python3 "<toolset>/skills/engineering/scripts/route.py" --protocol code-review-and-quality
```

The [reference](../skills/engineering/REFERENCE.md) provides 25 pinned protocols and
their shared references. Its router's `--protocol NAME` selects exactly one method;
explicit phase commands remain available as optional bundles. Both modes verify
selected protocol and shared reference hashes. It translates upstream plan/task
paths into existing task records and preserves prior authorization,
explicit restrictions and actual review requirements. Its protocols are not extra
workers or independently registered slash commands. See [provenance and updates](dependencies.md#refresh-the-pinned-engineering-pack).

### Automatic planning during execution

Planning resolves consequential design, dependency and product choices and saves
an executable issue with scope, decisions, acceptance and checks. The existing execution owner implements
that task without another permission round: choose reversible details, implement,
test, repair and finish authorized closeout. It can adapt a failed implementation
on the same task while preserving accepted behavior and checks.

Only a newly discovered consequential choice or missing decomposition invokes
bounded Plan For Me, automatically and within existing authority. Save the decision
in the current GitHub issue and resume only within the same accepted scope. Known recovery steps,
ordinary candidate changes and debugging stay in execution. Named task-family
scope, no-commit restrictions and live ownership remain. A planning receipt is not
proof that a worker ran or a task completed.

### Direct repository execution

Retained fix/apply modes implement only their accepted scope. GitHub Issues own
scope and native dependencies. Coordinate actual ownership, use isolated task
worktrees under the canonical `.worktrees/`, run affected checks and required
review and PR gates, and preserve candidates/recovery evidence. No retained skill
is a replacement implementation coordinator.

### Parallel workers

Dispatch every delegated worker in a fresh context with explicit scope, completion
criteria and write authority. Do not activate Orbi as part of delegation or start
a second implementer for an already-owned issue.

### Delivery batches and partial completion

Explicit manual work executes one coherent outcome in the current session: connected consumers,
runners and tests share a batch when their dependencies and authority permit it.
One useful slice is not a one-file limit. The coordinator chooses routine batch
boundaries and reuses valid exact-source evidence where repository policy allows;
required review and changed-input checks still run. Use the current
[shared completion contract](../skills/shared/DEFINITION-OF-DONE.md), not retired executor protocols.

A delivered slice is reported by its behavior and commit/integration stage, with
parent status and remaining acceptance separately. An open parent is not evidence
of zero progress. These rules do not promise a completion rate or eliminate real
worker, live-environment or runtime constraints.

### Planning without repeated setup

Plan With Me asks only unresolved user choices; Plan For Me resolves the specific
engineering uncertainty; Docs Sync persists the affected batch. They share the
[single-pass handoff](../skills/shared/PLAN-HANDOFF.md#one-planning-pass-one-handoff).
Orbi or an explicitly authorized manual session consumes the saved issue contract
and verifies current source and actual ownership before implementation. No changed
evidence means no repeat planning/docs pass. An unanswered choice holds only its
affected work. Standalone planning does not implement or start services.

Record repository obligations, bounded paths, exact checks and governing sources
in each issue. Builder review resolves consequential gaps before readiness. Publish
the full batch and native dependencies before `ai-ready`; an epic coordinates
children and never executes. Explicit pauses, live ownership, CI, sensitive-change
controls and human-only gates remain binding. See the
[publication and pause policy](../skills/shared/PLAN-HANDOFF.md#publication-and-dependencies).
No local-main planning commit, local task-store admission or legacy lease is required.

### Planning-only bulk handoff and skill recommendations

Both planners prepare complete issue batches rather than drift into implementation.
The [artifact and authority contract](../skills/shared/RESEARCH-PLAN.md#planning-artifact-and-authority-contract)
owns writable outputs and standalone/coordinator boundaries. The
[planning craft](../skills/shared/PLANNING-CRAFT.md) owns question quality, decision
closure, decomposition, source-backed scope and supporting-skill recommendations.

Inventory every requested outcome, reuse existing issues and decisions, preserve
independent lanes and record real prerequisites as native GitHub dependencies.
Keep only unresolved work under `ai-planning`, with its missing input and resume
condition. A supporting skill cannot widen scope, authorize implementation or
create a second coordinator. Required capabilities follow actual acceptance;
optional methods have scoped fallbacks. Planning installs no external skill.

The [behavioral specimens](../tests/fixtures/planning/README.md) define checks for
standalone planning, full batches, questions-only scope, prior unrelated authority,
later explicit implementation and return to the same execution coordinator.
Inspect actual tool actions, writes, complete issue bodies and dependency readback,
not just wording or wrapper registration. Earlier local-task fixtures are historical
evidence, not qualification of the GitHub handoff. Installed host/model behavior
and recommendation application still need their own live proof.
Preserve unresolved acceptance from the
[original planning requirements](https://github.com/TrebuchetDynamics/kit/blob/ecc6061d7768dbe9286c6ca09ab403744b93ec1e/docs/workflows.md#planning-only-bulk-handoff-and-skill-recommendations);
they are not instructions to resume executor development.

### Source names and compatibility

Docs Sync lives in `skills/docs-sync/`; Plan With Me lives in
`skills/plan-with-me/`. Neither workflow registers legacy command aliases.
Retired host-local worker snapshots are not installed, packaged or registered as skills.

Plan For Me lives in `skills/plan-for-me/` and is registered as its own skill.
It applies the pinned planning protocol from `skills/autoresearch/`, which remains
the separate Autoresearch skill and protocol suite. `/plan-for-me` selects planning;
`/autoresearch` selects the research router. Non-planning protocols remain available.
Legacy worker receipt fields remain preserved evidence, not current interfaces or
additional commands.

## Tasks query skill

Use GitHub Issues/PRs and existing read-only Orbi status for backlog inspection. Legacy local
records are preserved migration evidence. The [earlier task-query requirements](https://github.com/TrebuchetDynamics/kit/blob/ecc6061d7768dbe9286c6ca09ab403744b93ec1e/docs/workflows.md#tasks-query-skill)
retain unresolved obligations; their executor interfaces no longer ship.

## Scheduling behavior

Existing job IDs, settings, schedules,
pause state and recovery evidence remain intact.
Setup confirmation, actual execution and message delivery require separate evidence;
a changed prompt or installed skill proves none of them.

## Removed executor interfaces

The TUI, web UI and Paseo executor plugin are removed. Their
[prior interface and qualification requirements](https://github.com/TrebuchetDynamics/kit/blob/ecc6061d7768dbe9286c6ca09ab403744b93ec1e/docs/workflows.md#tui-confirmation-layout-and-refresh)
remain immutable evidence. Physical-client, transport and model qualification
are not satisfied by removal and must be reconciled if needed by the successor.
