---
name: orbi
description: "Manage Orbi deployments or deliver ready issues now."
license: MIT
---

# Orbi

Apply the [shared Ponytail method](../shared/PONYTAIL.md) and
[shared communication rules](../shared/COMMUNICATION.md) within this workflow's
scope. The [GitHub-native contract](../../docs/github-native.md) owns delivery gates.

**Route first.** `/orbi now [#N | fix #P] [--max N]` is session delivery: follow
[now.md](references/now.md) and skip the rest of this file. Every other action is a
lifecycle action run through `scripts/orbi_control.py`. For inspection, use
[status](#status). Preserve the explicit action when a check fails. A failed
status lookup is never a request to set up or start a deployment.

**Setup with a model.** Pass `setup VERSION VARIANT` unchanged. For example,
`setup 6.3 astra` selects `openai-codex/gpt-6.3-astra`. `start VERSION VARIANT`
is the same request. The helper also accepts `v6.3 astra`, `gpt 6.3 astra`,
`6.3-astra`, `gpt-6.3-astra` and `openai-codex/gpt-6.3-astra`. The helper detects the
repository's deployment. If absent, it verifies the exact local Pi entry and
starts after checks. If present, it preserves scheduling and skips an unchanged
selection. Use `--dry-run` to preview either case. `setup model VERSION VARIANT`
(also `start model …` or `model …`) only
[changes an existing Codex deployment](references/actions.md#change-slots-or-model).

Map a plain-language request to the matching form. For example, "switch to
6.3 astra" or "cambia el modelo a 6.3 astra" becomes `setup 6.3 astra`, and
"start Orbi" becomes `start`. Ask only when the action or model is genuinely
unclear. If the helper still refuses and `error.fix` names exactly one form
that matches the stated request, run that form once. The original request
already authorizes it. Otherwise relay the rejected words and `error.fix`.
Never substitute a provider or model.

## Intent and state: fast path

| Owner intent / observed state | Meaning and next safe action |
| --- | --- |
| Explicit setup or start; genuinely absent deployment, no explicit config | `start` prepares, validates non-activating, then activates in **one invocation** if technical checks pass. No separate setup or approval. |
| Preview setup or start | `setup --dry-run` maps to `start --dry-run`: a write-free preview. Staging-dependent checks stay deferred; success is not authorization. |
| Explicit setup or start; valid existing target | Retain saved provider/harness; omit bootstrap selectors. If current with all configured timers enabled and active, relay `already-running` and the full [status](#status) from this receipt without changes. Otherwise stop owned work as needed, sync/pin/check, repair units and start scheduling. A missing explicit config, partial or foreign target is **not absent**: inspect and repair deliberately. |
| Enabled/active owned timer; no observed running workers | Scheduling active, no worker observed. Activity outside the scan is *unknown*. |
| `setup_busy` | Cite observed timer/worker state; inspect with `status`. Offer authorized stop only when deliberately re-preparing or pausing. |
| Activation check fails or cannot be verified | Name the failed check and the next read-only check or exact repair. Report prepared, not started. |

## Common path

Keep the host LLM: interpret the request once, with the conversation's scope,
restrictions and authorization. No separate model routes, validates, polls or
paraphrases a routine command; extra reasoning needs a concrete unmet need.

1. **Resolve intent.** `/orbi [status|version|explain|config|health|workers|history|events|insights|setup|start|update|stop|prune|help]`
   and `/orbi set DEPLOYMENT ...` use
   `python3 -B <this-skill>/scripts/orbi_control.py --public <arguments>` on **every host**,
   with public arguments unchanged. Apart from model changes, `--public` maps `setup` to helper
   `start`, `setup --prepare-only` runs non-activating helper `setup`; `--prepare-only`
   on another action and `setup --resume-setup` without `--prepare-only` are refused
   before any read with the corrected command. Never add `--allow-metered`.
   Direct Python helper `setup` (without `--public`) remains non-activating for
   automation and recovery.

   Bare `/orbi` means `status`. **Help first.** For help requests, run only help.
   For lifecycle commands, go directly to the requested action. Return observed
   output from the helper's `help`; it needs no repository, config or scheduler reads.
   `all`, `prune` and `set` run from any directory with no injected `--repo-dir` or
   `--config`. Other actions use the requested repo/config or current checkout;
   `update --config PATH` alone lets the config select its checkout. The helper
   verifies worktree, origin, discovery and unit ownership. If target or intent is
   genuinely ambiguous, ask one focused question before mutation. Never run bare
   `orbi` (the Runner's one-tick entry). Never guess a typo alias or silently pick
   an action the request does not name.
2. **Authorize.** Preserve read-only/no-write restrictions and literal `--dry-run`.
   Explicit `/orbi start`, plain `/orbi update`, and `install.sh` with Orbi selected
   authorize activation; `update all` only restores previously running scheduling.
   Require verified unit and file ownership, a validated release pin and a passing
   `orbi check`; do not ask for a cutover record or separate approval.
   Public `setup` has the same authority as `start` when it maps to it.
   A model change on an existing deployment only authorizes `set`.
   `setup --prepare-only` and dry-run never activate. The helper runs the
   [deployment-scoped check](references/lifecycle.md#activation-evidence) before
   activation; no separate check or dry-run validation call is needed. See
   [offline examples](references/lifecycle.md#offline-guidance-examples) for refusals.
   Do not silently fall back to preparation. Explicit `stop`, `set` and
   `prune --apply` authorize only their own effects; offline checks grant none.

   Branch protection is not a Kit setup/start prerequisite: unprotected branches and
   protection/rules HTTP 403 are informational, not scheduling blockers. Skip PR-only,
   opt-in, protection-change, paid-plan or second-approval demands on that basis;
   authentication, repository access, ownership and other technical checks still apply.
3. **Invoke once.** Build argv, never interpolate user text as shell code; shell-only
   hosts quote every element. Preserve literal values, paths, provider/model IDs,
   `--config`, `--repo-dir`, `--dry-run` and restrictions; add a known `--repo-dir`
   only to bind the requested repository. Text output for `status`/`help`, `--json`
   for mutating receipts, unless a format is named. Copy no credentials.
   No routine pre-status, help lookup, preview-then-apply, polling or post-validation
   call. Missing prerequisites are repair inputs, not authority to install/login.
   Linux is the only mutation platform. macOS supports read-only actions except journal events.
4. **Relay receipt.** Return the helper's safe result directly; a mandatory
   tool-result turn relays only observed facts. Lead with target and outcome, then a
   next action only when needed. Relay `error.fix` and any exact `repair_command`;
   never guess selectors or shorten bound recovery commands. Failed quiesce blocks
   engine sync; disabled timers alone do not prove workers stopped or the engine
   updated. `prepared` with `activated: false` does not prove scheduler inactivity.

   *Unknown*: missing, failed or out-of-scan evidence stays unknown with its reason,
   never zero, idle, empty, stopped or absent. *Live delivery*: exit success,
   activation, version, harness/doctor evidence, first-tick requests, ready order,
   labels and open PRs prove only their own step, never live delivery or completion.

   Keep `error.fix`, `error.mutated`, completed/failed `steps`, disabled timers,
   stopped workers, `preparation`, `activation` and scheduler uncertainty; a short
   summary still shows partial mutation (see
   [recovery](references/lifecycle.md#partial-failure-and-recovery)). Preserve the
   nonzero timer error, `recurring_scheduling: incomplete`, `first_tick` and
   `first_tick_evidence`; never retry the timer or configure later slots. Never expose
   credentials, environment values or raw child stderr. No blind retry, implicit
   repair, or timer/worker changes outside the helper; a timeout is not retryable.

## Focused reads

For one configured repository, pass the requested command through the same
helper. Use `explain N` for claim or resume reasons, `history N` for attempts,
`config` for effective settings and sources, or `health` for prerequisites
and doctor findings. Use `workers` for current slots and `events` for recent
Linux journal history. A past event does not establish current ownership.
`insights --dry-run` counts cached judgments only. Never substitute native
Insights, which can fetch, run a model and write even in preview.
Preserve unavailable evidence. See [coverage and limits](references/lifecycle.md#focused-reads).

## Status

`status` (also bare `/orbi`) reads once: no tick, fetch, poll, repair, activation,
session/env dump or implicit installed-helper update. Use the Kit helper, not
upstream `orbi status` (its diagnostics can fetch refs). Status never invokes
[`/unblock`](../unblock/SKILL.md), changes labels, requeues or repairs branches.

**Done when** the repository receipt opens with two answers, each with issue
number, short title and link when known.

- **Active** — list verified assignments from `activity.slots`. Separate the scheduler
  unit from any verified native capacity slot; give the phase only when evidenced.
  Relay holds in `activity.native_holders` even if the worker mapping is unknown.
  Never promote a label to an assignment.
- **Next ready** — use `queue.next_ready`. Name the first eligible fresh issue and
  priority, or report none or unknown with the reason. Relay native refusals from
  `queue.observations` even when GitHub still lists the issue as ready. A resume
  decision is separate from fresh eligibility.

For `/orbi status --issue N`, keep both answers and relay `issue_explanation`
from that same call: claim or resume reasons first, recorded attempts separately.
If detail is unavailable, say why; do not infer it from labels or a prior PR.
Status checks at most three distinct issues: explicit detail first, then one
local active candidate, then the ready head and successors in Kit order while
budget remains. Relay incomplete native coverage; an undecided head is unknown,
not an empty queue. Unsupported engines retain Kit ranking. See
[one-issue detail](references/lifecycle.md#one-issue-detail) for selectors and evidence.

Then summarize scheduler health, slot counts, deployment-bound package version,
revision, provenance and queue counts. Group idle slots and summarize the remaining
backlog unless the user requests the list. A slot's `shared_worker_limit` applies
across the user's capped deployments. It gives no target for this repository.
Relay `.worktrees/` disk use per deployment, or why it could not be measured.
Relay `last_lifecycle` as the last recorded Kit helper action, not current state.
Relay `deployment.engine` separately from selected source/pin and `bootstrap_cli`:
a matching CLI version is unverified runtime evidence; a mismatch never replaces the
deployed version. Missing, modified or unpinned metadata leaves the version unknown.
Relay `deployment.effective_config`: dispatch label, active milestone, base branch
and capacity with their sources. Distinguish native values from Kit's legacy
fallback; invalid, unreadable or conflicting policy leaves readiness unknown.
See [effective settings and read limits](references/lifecycle.md#pending-issues-and-read-coverage).

`activity.slots` distinguishes running (issue number/title/link, run ID and
phase/last activity when journal-verified), idle, starting, draining and unknown
identity. Missing live bindings mean **active/issue unknown**, never idle or the
newest retained issue; a missing title stays unknown. An activating service is
neither idle nor issue pickup.
For slot attribution or uncertain worker identity, see
[stop, status and drain](references/lifecycle.md#stop-status-and-drain).

Keep configured slots, enabled/active timers, running services and verified working
issues as separate observations. Preserve unavailable counts, scan limits, health and
last/next tick evidence. Unavailable counts are unknown, not zero.
For Linux inventory interpretation, see [scheduler inventory](references/lifecycle.md#interpreting-linux-scheduler-inventory).
Relay [doctor evidence](references/lifecycle.md#doctor-evidence) separately: name failed checks,
name unverified checks even when `doctor.state=ok`, and preserve unavailable details.

Relay `orphaned_claims`: `ai-in-progress` issues without observed holders, each
with its next action. A `/orbi now` session claim can show up here. Native holds
with no service mapping are not orphaned. When evidence is incomplete or conflicts,
report ownership as unknown without release or requeue advice.
Relay `host_load` (1-minute load against CPU count; `high` when the load is higher).
Both are read-only. Status never relabels or releases an issue.

### Pending queue evidence

The receipt retains GitHub classifications and counts separately from native
observations and the eligible next candidate. Pending groups include actionable
blocker, active/owned, native dependency, planning/paused, epic coordination, ready
and unknown, each with number/link, evidenced reason, next action and observed
prerequisite. Zero ready is not zero pending. A ready listing does not prove the
issue is unclaimed. Ready order, labels, progress and PR records never prove pickup
or liveness. Report only evidenced decisions and dependencies, never ones inferred
from ordering. Partial reads report observed lower bounds. For incomplete queue coverage or `retry_safe=false`
recovery, see [pending issues and read coverage](references/lifecycle.md#pending-issues-and-read-coverage).
Idle services with ready work call for inspecting scheduler/ownership evidence and
pauses; activation needs its own explicit command.

### Host inventory

`status all [--work] [--verbose|--json]` is one helper invocation from any directory;
pass `--work` only when requested. Relay its rows as-is (compact, `--verbose` per-unit
or `--json`), with no separate GitHub probes and its suggestions unactioned. Reject
conflicting selectors before probes. Relay partial coverage and lower-bound totals.
See [host inventory](references/lifecycle.md#host-inventory).

## Start and setup

`start` and plain public `setup` share one activation path. For model shorthand,
relay the selected provider/model and the helper's scheduling decision. An
`unchanged` result completes the request. New setup accepts installed
`--harness {pi-bolt,pi}` (default Pi-Bolt) and complete
`--pi-providers PATH --pi-provider ID --pi-model ID` with optional `--pi-thinking LEVEL`.
Reuse existing selections without bootstrap flags.

For `already-running`, say scheduling was already active and follow [Status](#status)
using the same receipt. Include each slot's verified assignment or observed state
and the queue. Never imply a worker just started or invoke the helper again.

**Done when** the receipt shows `already-running`, or `activation: started` with
configured timers enabled and active. A held or failed activation names its blocker
and repair; report it as prepared, not started.

## Update

Plain `update` stops owned work, syncs and validates the engine, then requests
scheduling, even after an earlier `stop`.

| Request | Workers | Done when |
| --- | --- | --- |
| `update` | Stopped through systemd after timers are disabled | `engine_update` is `updated` or `up_to_date` and `activation: started` |
| `update --stop` | Stopped as above | Engine validated and `activation: held` with reason `explicit --stop` |
| `update --wait` | Finish naturally for up to 30 minutes | As plain `update`; on `update_busy`, scheduling stays paused with no engine change: relay the bound rerun command |

`sync_unverified` means source may have changed without validation; relay it with the
bound recovery command. See [release update](references/lifecycle.md#release-update).

## Stop

Explicit `stop` disables owned timers, cancels verified queued starts and stops owned
workers through systemd, preserving attempts, worktrees and recovery inputs; no direct
kill or restart. **Done when** the receipt reports `stopped` with `disabled_timers`
and `stopped_services`; anything else is partial (step 4). Scheduling resumes only
through explicit `start` or plain `update`; an installer refresh keeps a stopped
deployment stopped. See [stop, status and drain](references/lifecycle.md#stop-status-and-drain).

## Other actions and exceptional paths

- `update all`, `prune [--apply]`, `set DEPLOYMENT slots|model …`, `version`: load
  the matching section of the [actions reference](references/actions.md).
- The [lifecycle reference](references/lifecycle.md) owns discovery, isolation and
  action semantics. Do not preload it for routine commands. Load only the branch:
  [provider bootstrap](references/lifecycle.md#first-deployment-provider-bootstrap),
  [harness selection](references/lifecycle.md#harness-selection-and-evidence),
  [discovery limits](references/lifecycle.md#ownership-and-discovery-limits),
  [recovery](references/lifecycle.md#partial-failure-and-recovery),
  [round-trip evidence](references/lifecycle.md#host-round-trips-and-evidence).
- Legacy `--resume-setup` or installed-helper flag mismatch:
  [bounded resume](references/lifecycle.md#explicit-bounded-legacy-resume). For a stale
  helper, report its loaded path and available Kit revision; recommend a separately
  authorized Kit update/reload, never an origin rewrite or activating upstream setup.

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| "One more model should route or rephrase this." | Interpret once; the helper's safe receipt is the answer. |
| "I remember help, so I can compose the table." | Run the helper's `help`; report observed output. |
| "Release maintenance needs a separate stop command." | It verifies inactivity before syncing; `--wait` drains without interrupting workers. |
| "A passing preview authorizes activation." | Only an explicit activating command does. |
| "The command failed, so retry is safe." | Failure can be partially applied; preserve evidence and repair deliberately. |
| "The queue is empty because the status read failed." | Failed reads are unavailable. Zero verified ready is not zero pending. |
| "Activating plus an open PR proves progress." | Each proves only its own step (*live delivery*, step 4). |

## Red Flags

- Extra routing/validation/paraphrase models, routine polling or duplicate probes.
- A guessed alias, shell interpolation, changed literal selectors or removed dry-run.
- Prepare-only/dry-run enables timers, status writes, or stop/update kills/restarts a service.
- Update syncs before fresh idle evidence, activates before engine validation or with
  unverified ownership, or reports stopped from missing evidence.
- Silently changed pin/provider/harness/origin, or automatic install/login/repair/retry
  after a refusal.
- Empty queue or stopped state inferred from unavailable evidence; secrets or raw
  child stderr in a receipt.

## Boundaries

- Lifecycle actions are a client, not an executor: no tick, claim, review or merge;
  worker inference and independent review stay intact. `/orbi now` has its own
  [boundaries](references/now.md#boundaries).
- Not `/unblock`: recovery follows [service boundaries](../unblock/references/services.md).
- Not `/git-commit-push`: no commit, push or PR for the managed repository.
- Not `/plan-with-me` or `/plan-for-me`: planning grants no live service authority.
- Not `/update-kit`: update moves deployment engines, not Kit or this helper.
- Local visibility only: no cross-machine lock or global capacity guarantee.

The standing [Definition of Done](../shared/DEFINITION-OF-DONE.md) applies beyond
this task's acceptance.

**Done when:** the lifecycle receipt identifies the target, action and observed
state or precise refusal, with only authorized scoped mutations and recovery
inputs preserved. Session delivery uses the [now workflow](references/now.md).
