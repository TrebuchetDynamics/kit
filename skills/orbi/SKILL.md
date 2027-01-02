---
name: orbi
description: "Manage Orbi deployments or deliver ready issues now."
license: MIT
---

# Orbi

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). The [GitHub-native contract](../../docs/github-native.md)
owns delivery gates.

**Route first.**

- `/orbi now [#N | fix #P] [--max N]` is session delivery: follow [now.md](references/now.md)
  and skip the rest of this file.
- Every other action is a lifecycle action run through `scripts/orbi_control.py`.
- Map a plain-language request to one form: "start Orbi" is `start`, and "cambia el
  modelo a 6.3 astra" is `setup 6.3 astra`. Ask only when the action or model is unclear.
- Keep the explicit action when a check fails. A failed status lookup is never a request to
  set up or start a deployment.

**Setup with a model.** Pass `setup VERSION VARIANT` unchanged, for example `setup 6.3 astra`;
`start VERSION VARIANT` is the same request. The helper detects the deployment. If absent, it
verifies the model and starts after checks. If present, it preserves scheduling and skips an
unchanged selection. `setup model VERSION VARIANT` only
[changes an existing Codex deployment](references/actions.md#change-slots-or-model).

If the helper refuses and `error.fix` names exactly one form that matches the request, run
that form once. Otherwise relay the rejected words and `error.fix`. Never substitute a
provider or model.

## Intent and state: fast path

| Owner intent / observed state | Meaning and next safe action |
| --- | --- |
| Setup or start; deployment genuinely absent, no explicit config | `start` prepares, validates, then activates in **one invocation** if technical checks pass. No separate approval. |
| Preview | `setup --dry-run` or `start --dry-run`: no writes. Success is not authorization. |
| Setup or start; valid existing target | Keep the saved provider and harness. If scheduling is already active, relay `already-running` and the [status](#status) from this receipt. A missing explicit config, partial or foreign target is **not absent**: inspect and repair deliberately. |
| Enabled/active owned timer; no observed workers | Scheduling active, no worker observed. Activity outside the scan is *unknown*. |
| `setup_busy` | Cite observed timer/worker state. Offer `pause` to let workers finish, `stop` only for an intended interruption. |
| Activation check fails or cannot be verified | Name the check and the exact repair. Report prepared, not started. |

## Common path

Interpret the request once, then run the helper once. No separate model routes, validates,
polls or rephrases a routine command.

1. **Resolve intent.** `/orbi [status|version|explain|config|health|workers|history|events|insights|setup|start|update|stop|pause|resume|prune|help]`
   and `/orbi set DEPLOYMENT ...` use
   `python3 -B <this-skill>/scripts/orbi_control.py --public <arguments>` on **every host**,
   with public arguments unchanged. Never add `--allow-metered`.
   - `--public` maps `setup` to `start`. `setup --prepare-only` prepares without activation. The helper
     refuses `--prepare-only` on another action and `setup --resume-setup` without `--prepare-only`.
     Direct Python helper `setup` (without `--public`) remains non-activating for automation.
   - Bare `/orbi` means `status`. **Help first.** For help requests, run only help.
     For lifecycle commands, go directly to the requested action. Return
     observed output from the helper's `help`.
   - `all`, `prune` and `set` run from any directory without `--repo-dir` or `--config`. Other
     actions use the requested repository or the current checkout.
   - If the target is ambiguous, ask one question before mutation. Never run bare `orbi`: it is
     the Runner's one-tick entry.
2. **Authorize.** Preserve read-only/no-write restrictions and literal `--dry-run`.
   - Explicit `/orbi start`, plain `/orbi update`, and `install.sh` with Orbi selected
     authorize activation; `update all` only restores previously running scheduling.
     Public `setup` has the same authority as `start` when it maps to it.
   - Require verified unit and file ownership, a validated release pin and a passing
     `orbi check`; do not ask for a cutover record or separate approval.
   - Explicit `/orbi resume` authorizes activation of installed timers only.
     A model change, `pause`, `stop` and `prune --apply` authorize only their own effects.
     `setup --prepare-only` and dry-run never activate.
   - The helper runs the [deployment-scoped check](references/lifecycle.md#activation-evidence)
     itself; no separate check or dry-run validation call is needed. See
     [offline examples](references/lifecycle.md#offline-guidance-examples) for refusals.
     Do not silently fall back to preparation.
   - Branch protection is not a Kit setup/start prerequisite: unprotected branches and
     protection HTTP 403 are informational, not scheduling blockers. Do not demand PR-only
     rules, a paid plan or a second approval. Authentication, repository access, ownership and technical checks still apply.
3. **Invoke once.** Build argv, never interpolate user text as shell code. Preserve literal
   values, paths, model IDs and restrictions.
   - Use text output for `status` and `help`, and `--json` for mutating receipts.
   - No routine pre-status, help lookup, preview-then-apply, polling or post-validation call.
   - A missing prerequisite does not authorize an install or login.
   - Linux is the only mutation platform. macOS supports read-only actions except journal events.
4. **Relay receipt.** Lead with target and outcome, then a next action only when needed.
   - Relay `error.fix` and any exact `repair_command`; never guess selectors.
   - Keep `error.mutated`, completed/failed `steps`, disabled timers, stopped workers,
     `preparation`, `activation`, `first_tick`, `first_tick_evidence` and scheduler uncertainty, so a short
     summary still shows partial mutation. See
     [recovery](references/lifecycle.md#partial-failure-and-recovery).
   - Failed quiesce blocks engine sync; disabled timers alone do not prove workers stopped.
     `prepared` with `activated: false` does not prove scheduler inactivity.
   - *Unknown*: missing or failed evidence stays unknown with its reason, never zero, idle,
     empty, stopped or absent.
   - *Live delivery*: exit success, activation, version, first tick, labels and open PRs each prove only
     their own step.
   - No blind retry, implicit repair, or timer/worker change outside the helper. A timeout is
     not retryable. Never expose credentials, environment values or raw child stderr.

## Focused reads

`explain N` gives claim or resume reasons, `history N` attempts, `config` effective settings,
`health` prerequisites, `workers` current slots and `events` recent Linux journal history.
A past event does not establish current ownership. `insights --dry-run` counts cached
judgments only. Never substitute native Insights: it can fetch, run a model and write.
See [coverage and limits](references/lifecycle.md#focused-reads).

## Status

`status` reads once: no tick, fetch, poll, repair or activation. Use the Kit helper, not
upstream `orbi status`, which can fetch refs. Status never invokes
[`/unblock`](../unblock/SKILL.md), relabels, requeues or releases an issue.

**Done when** the receipt opens with two answers, each with issue number, short title and link
when known:

- **Active** — verified assignments from `activity.slots`. Relay holds in
  `activity.native_holders` even when the worker mapping is unknown. Never promote a label to an assignment.
- **Next ready** — `queue.next_ready`: the first eligible fresh issue and its priority, or none
  or unknown with the reason. Relay native refusals from `queue.observations`.

Then summarize scheduler health, slots, deployed version, queue counts, disk use,
`last_lifecycle`, failed or unverified doctor checks, orphaned claims and host load.
Keep these separate: configured slots, enabled/active timers, running services and verified
working issues. Missing live bindings mean **active/issue unknown**. Preserve unavailable counts:
Unavailable counts are unknown, not zero. Partial reads report observed lower bounds. A ready listing does not prove the
issue is unclaimed. Ready order, labels and PR records never prove pickup or liveness.

Load only the detail you need:

- Field meanings and the pending queue: [status receipt](references/status-receipt.md).
- `status --issue N`: keep both answers and relay `issue_explanation`. See
  [one-issue detail](references/lifecycle.md#one-issue-detail).
- For slot attribution: [stop, status and drain](references/lifecycle.md#stop-status-and-drain).
- For incomplete queue coverage: [pending issues](references/lifecycle.md#pending-issues-and-read-coverage).
- For Linux inventory interpretation: [scheduler inventory](references/lifecycle.md#interpreting-linux-scheduler-inventory).
- Failed checks: [doctor evidence](references/lifecycle.md#doctor-evidence).
- `status all [--work] [--verbose|--json]` is one call from any directory. Relay its rows as-is. See
  [host inventory](references/lifecycle.md#host-inventory).

## Start and setup

New setup accepts an installed `--harness {pi-bolt,pi}` (default Pi-Bolt) and complete
`--pi-providers PATH --pi-provider ID --pi-model ID` with optional `--pi-thinking LEVEL`.
Reuse existing selections without these flags. An `unchanged` result completes the request.
For `already-running`, say that scheduling was already active and give the status from the same receipt.

**Done when** the receipt shows `already-running`, or `activation: started` with configured
timers enabled and active. Otherwise name the blocker and repair.

## Update

Plain `update` stops owned work, syncs and validates the engine, then requests scheduling,
even after an earlier `stop` or `pause`.

| Request | Workers | Done when |
| --- | --- | --- |
| `update` | Stopped through systemd after timers are disabled | `engine_update` is `updated` or `up_to_date` and `activation: started` |
| `update --stop` | Stopped as above | Engine validated and `activation: held` with reason `explicit --stop` |
| `update --wait` | Finish naturally for up to 30 minutes | As plain `update`; on `update_busy` the engine is unchanged but scheduling stays paused: relay the rerun command |

`sync_unverified` means source may have changed without validation: relay it with its recovery
command. See [release update](references/lifecycle.md#release-update).

## Pause, resume and stop

`pause` returns `paused` with `disabled_timers` and `finishing_services` without waiting.
A worker already starting can take one issue. `resume` returns `resumed` with
`activated_timers` without interrupting workers or updating the engine. If a timer is
missing, relay `resume_unavailable` and offer `/orbi start`; never substitute it.

`stop` disables owned timers, cancels queued starts and stops owned workers through systemd.
It preserves attempts, worktrees and recovery inputs. **Done when** the receipt reports
`stopped` with `disabled_timers` and `stopped_services`.

## Other actions

- `update all`, `prune [--apply]`, `set DEPLOYMENT slots|model …`, `version`: load the
  matching section of the [actions reference](references/actions.md).
- The [lifecycle reference](references/lifecycle.md) covers discovery and action semantics.
  Do not preload it for routine commands. Load only the branch:
  [provider bootstrap](references/lifecycle.md#first-deployment-provider-bootstrap),
  [harness selection](references/lifecycle.md#harness-selection-and-evidence),
  [discovery limits](references/lifecycle.md#ownership-and-discovery-limits) or
  [round-trip evidence](references/lifecycle.md#host-round-trips-and-evidence).
- `--resume-setup` or an installed-helper flag mismatch:
  [bounded resume](references/lifecycle.md#explicit-bounded-legacy-resume). For a stale helper,
  report its path and recommend a separately authorized Kit update.

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| "A passing preview authorizes activation." | Only an explicit activating command does. |
| "The command failed, so retry is safe." | It can be partially applied. Preserve evidence and repair deliberately. |
| "The queue is empty because the status read failed." | A failed read is unavailable. Zero ready is not zero pending. |

## Red Flags

- Extra models, routine polling or duplicate probes.
- A guessed alias, shell interpolation or a removed `--dry-run`.
- A silently changed pin, provider, harness or origin, or an automatic install, login or retry.

## Boundaries

- Lifecycle actions are a client, not an executor: no tick, claim, review or merge. `/orbi now`
  has its own [boundaries](references/now.md#boundaries).
- Use `/unblock` for recovery, `/git-commit-push` for commits, `/plan-with-me` or
  `/plan-for-me` for planning and `/update-kit` for Kit itself.
- Visibility is local only: no cross-machine lock or global capacity guarantee.

**Done when:** the receipt identifies the target, action and observed state or exact refusal,
with only authorized mutations, under the [Definition of Done](../shared/DEFINITION-OF-DONE.md).
Session delivery uses the [now workflow](references/now.md).
