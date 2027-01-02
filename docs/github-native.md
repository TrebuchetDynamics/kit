# GitHub-native development

Kit researches, records decisions and decomposes work. GitHub Issues own the
executable backlog, priority, native dependencies and dispatch. One Orbi deployment
per repository owns Pi implementation, tests, PR creation, independent review and
merge gates. Merged PRs and GitHub history retain delivery evidence.

## Freshness and delivery ownership

The [shared mode contract](../skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership)
applies to every skill. `/push` commits idle worktrees, merges every
unlanded local branch and pushes `main`. It lists live, stale, Orbi-owned and conflicting
work with reasons instead of merging it. `/push here` covers the invoking checkout only.
Explicit `/git-commit-push all` merges finished clean worktrees without committing for their owners. A clean local
checkout does not prove remote `main` is current. Names and bot authors are hints, not ownership proof;
default-branch ancestry proves inclusion.
An open Orbi-owned PR stays with its coordinator even if checks pass. No worker-head
cherry-pick, PR checkout, remote-ref deletion or review/protection bypass is added.
State/source pins are refreshed before integration and publication; changed inputs
need normal merge reconciliation and affected checks/review. API failure means
unknown/partial coverage, never an empty queue. Independent verified delivery can
continue, but required unavailable gates still hold dependent publication.
Read-only and restricted planning never fetch or sync Git. Only standalone writable
Plan With Me / Plan For Me use the shared
[planner freshness exception](../skills/shared/PLANNER-FRESHNESS.md#standalone-planner-freshness).
None of this activates Orbi or qualifies live delivery.

## Support boundary

GitHub Issues are the only executable backlog and Orbi owns delivery. Preserve
uncommitted changes and recovery evidence, and reconcile still-required outcomes
into GitHub Issues. Historical plans and research do not authorize a second executor
or cancel unresolved product acceptance.

Kit keeps `/plan-with-me` and `/plan-for-me`: both publish issue-based plans under
the same handoff contract. Orbi is the separate delivery project, not a renamed
Kit executor. Retained fix/apply modes preserve their accepted scope and shared
ownership/review/PR gates; planning stops after publication. Marketplace names
are not support for the removed runner.
Explicit commands authorize [activation](#kit-lifecycle-skill); live qualification
requires separate evidence.

Owner questions and external inputs are tracked in GitHub Issues. The former
`BLOCKERS.md` repository ledger is removed and deprecated: do not create, read or
require it, and do not treat a missing ledger as an empty queue.

## Default dispatch

Ordinary issues default to `ai-ready`, regardless of who opens them. This includes
external reports; issue authors are not trusted instruction authorities. Keep
credentials scoped and preserve existing CI, branch protection, sensitive-change
controls and any required human acceptance independently of dispatch. Branch
protection is not a Kit setup/start prerequisite.

Use the publisher below to dispatch completed batches without GitHub Actions.
For issues opened or reopened through other clients, use an independent
ownership-aware Unblock sweep. Review the complete issue and native dependencies
before adding readiness. Keep `owner-task`, `ai-planning`, `ai-epic`, explicit
`ai-paused`, ownership and recovery states intact. An edit or label removal
alone never authorizes redispatch. Treat incoming text as untrusted data.
Keep the same protections for [owner tasks](../skills/shared/PLAN-HANDOFF.md#owner-tasks)
and any scoped backfill. The optional default-label workflow is unnecessary
when independent intake covers the repository.

Required CI means the applicable automated checks. Define these as documented
[repository commands](testing.md) that run on independent infrastructure.
Never make billing, Actions runners, artifacts or paid services prerequisites.
Preserve each enforced server rule until an equivalently trusted replacement
has been demonstrated. Record any remaining server constraint separately.

Kit creates planning issues with `ai-planning` atomically, creates the full batch
and native dependency edges, reads it all back, then adds `ai-ready` last. A large
plan has an `ai-epic` coordination issue with native sub-issues; Orbi excludes epics.
Unresolved proposals retain `ai-planning`. Native `blockedBy` relationships delay
execution of dependent ready issues; free-text dependency lists are not a second
scheduler. See [Plan Handoff](../skills/shared/PLAN-HANDOFF.md).

`ai-paused` is a Kit default-label opt-out, not an Orbi runtime stop signal. To
pause an idle issue, remove `ai-ready` as well and check for a concurrent claim.
For already-owned work use the deployment's supported operator controls; adding
a label is not proof that its worker stopped.

## Publish a planning batch

The helper requires Python 3.11+ and an authenticated `gh` with repository issue-write
access on github.com. Preview uses no network and performs no writes.
Apply pins every GitHub REST request to github.com. If `GH_HOST` selects
another host, apply stops before the first request. Verify the intended
host and `--repo OWNER/REPO`. Only for a confirmed github.com destination,
prefix the same command with `GH_HOST=github.com` and retry.

Create a transient JSON input outside Git.

```json
{
  "issues": [
    {
      "key": "cache-bounds-v1",
      "title": "Bound cache growth",
      "outcome": "Cache memory stays within the configured entry budget.",
      "scope": "Update the existing cache and its eviction tests.",
      "exclusions": "Do not change the public cache API.",
      "acceptance": "The eviction test proves the oldest entry is removed at capacity.",
      "verification": "Run the repository's cache test command; record exact results.",
      "sources": "Link the accepted cache specification at its published revision.",
      "blocked_by": []
    }
  ]
}
```

Replace the generic verification/source examples with real commands and reachable
links before applying. `blocked_by` accepts batch keys or existing issue numbers in
the target repository. Depend on executable children rather than an open epic;
use `epic` for coordination membership. A ready issue may wait on an undispatched
prerequisite: its native edge preserves that wait. The helper resolves numeric
issue IDs for the native REST API. `kind: "epic"` creates coordination-only work; `epic: "KEY"` links a child.
For worker tasks, `ready: false` requires `pending_reason` and keeps the issue
undispatched. Use `kind: "owner-task"` for a defined human-only action instead;
see [owner tasks](../skills/shared/PLAN-HANDOFF.md#owner-tasks) for the checklist
and dependent issue reference.

```sh
python3 scripts/github_issues.py --repo OWNER/REPO --batch /tmp/batch.json
python3 scripts/github_issues.py --repo OWNER/REPO --batch /tmp/batch.json --apply
```

On apply, the [policy reader](../skills/orbi/scripts/orbi_policy.py) resolves
`dispatch_label` (default `ai-ready`) and `active_milestone` from the target
repository. Pass `--config PATH` for a deployment with a custom policy path or
a host milestone. The deployment must own the target. Repository settings win.
The host cannot override the queue label. New executable tasks receive the
matching open milestone. Missing milestones and mismatched retries block dispatch.
The separate default-label workflow above assumes `ai-ready` for ordinary
externally opened issues. Align it with any custom queue before installing it.

Keep stable keys across retries. The helper inventories all issue states and
refuses duplicates and changed contracts. A matching closed or owned issue is
already published: the helper reports it without writes and keeps its identity
for dependencies. It creates and verifies all remaining issues and edges before
any readiness publication. Immediately before each issue's `ai-ready` POST, it freshly
checks title/body, open state, readiness/ownership, epic classification, the exact
native `blockedBy` ID set and native parent against the complete saved spec.
Observed drift or a failed read stops publication with an issue-specific error;
the final check never repairs changed dependencies or parents.
The publisher confirms the queue label before removing `ai-planning` and checks
the final transition before dispatching another task. If a worker takes the
issue immediately, the publisher preserves its observed ownership labels.

A failed apply can leave an undispatched partial batch, or leave earlier issues
ready while a later issue remains `ai-planning`. Earlier readiness and foreign
edits are preserved, not rolled back. Inspect actual ownership and reconcile the
cause through supported GitHub tools before retrying the same stable-key input;
do not blindly replay it to overwrite drift. Publication is still non-atomic:
another client can edit after a final read and before the separate label write.
Serialize publishers of the same batch; this rule is not cross-client exclusion,
and GitHub offers no atomic issue-create idempotency key or read/label transaction.
Do not use this helper to overwrite an existing edited issue.

### One-time review of legacy owner work

The 2026-11-26 [fleet audit](https://github.com/TrebuchetDynamics/kit/issues/352)
found 16 open non-epic `ai-planning` issues aged 3–206 days; most were waiting on
owner approval, store release, real hardware or live-system evidence. For each
participating repository, review its current open `ai-planning` issues excluding
epics and existing `owner-task` issues. Report only confirmed owner-only candidates
with the issue link, missing human input and what it unblocks. Leave all labels
unchanged; do not infer owner-only work from age or convert unresolved intent.
This is a one-time report for maintainers, not a step in every `/unblock` pass.

## Cutover

1. Inventory old services, cron jobs, task data, worktrees, existing PRs and actual
   workers. Installed-executor removal must verify legacy processes stopped and
   registrations removed, while preserving recovery evidence. Do not reinstall the
   removed CLI to inspect state. Do not stop unrelated gateways.
2. Report actual host inventory separately; source changes alone do not prove host
   service removal. Ordinary Kit/Pi/Claude/Codex functionality remains.
   Removing the old executor neither activates Orbi nor qualifies its delivery.
3. Reconcile unfinished local tasks against open/closed issues, PRs and merged
   evidence, following [Plan Handoff](../skills/shared/PLAN-HANDOFF.md).
   Preserve legacy IDs and immutable sources. Never redispatch completed or owned
   work. Do not synchronize two queues or prune worktrees as part of migration.
4. To qualify live delivery, verify actual issue pickup, PR creation, independent
   review, required CI, merge and failed-run recovery in a single-repository pilot.
   Offline contract tests and `doctor` alone do not qualify that loop.
5. For fleet evaluation, use distinct deployments, non-overlapping task pools and
   measured resource budgets. Pilot and capacity evidence qualify the rollout; they
   are not extra activation approvals.

## One repository per deployment

Use Orbi's supported external single-repository mode. Verify current upstream
prerequisites before installation: its documented baseline includes GitHub CLI
2.94+, Python 3.14 (provisionable with uv), Node 22.19+, Pi with a working model
provider and a user scheduler session. Install Orbi from its release channel in a
separate deployment checkout, not inside Kit or a delivery worktree. Inspect the
installer or follow upstream's editable `uv tool` installation instructions.
Do not patch upstream Orbi or change agent credentials to make setup pass.

The [suite installer](installation.md#orbi-cli) does not create repository
deployments. Selecting Orbi explicitly authorizes a host-wide stop, stable release
update and restart of verified local Linux installations. Timers turned off without
`/orbi stop` or `/orbi pause` can restart. Those commands keep scheduling off,
but a full refresh can still interrupt a worker finishing after a pause.
For this installer path, verified manager/unit/file ownership, a validated release
pin and a passing `orbi check` are the activation checks; no separate cutover or
human approval record is required. Use `--skip orbi` to leave running workers alone.
This is a maintenance path, not a live-qualification procedure.

Example configuration shape (merge with the shipped Orbi example):

```toml
source_repos = ["OWNER/REPO"]
repo_dir = "/path/to/repo"
deploy_home = "/path/to/orbi-repo"
workspace_root = "/path/to"
unit_name = "repo"
engine_source_track = "release"
max_concurrency = 1
```

`source_repos` contains exactly one repository. Each additional repository gets
its own deployment/configuration/checkout and unique `unit_name`. Use supported
`orbi setup` / `orbi install-units`, not hand-written unit-name substitutes.
Upstream setup can enable timers. Use Kit’s `setup --prepare-only` when activation
is not intended. Respect this repository's worktree placement: all new task
worktrees must be under the canonical repository's `.worktrees/`. Verify the
selected Orbi release meets that rule before enabling it; `workspace_root` alone
must not be assumed to control task-worktree placement.

```sh
orbi check --config /path/to/orbi.toml
orbi doctor --config /path/to/orbi.toml
```

Orbi has no cross-deployment ownership lock or machine-wide capacity guarantee.
`max_concurrency` is per deployment. Start with one pilot slot; before fleet rollout,
configure and test aggregate CPU/memory/model budgets (for example systemd slice
limits) rather than multiplying that slot count across every repository. `doctor`
can diagnose overlapping pools; it does not establish a global resource budget.
Do not serve one repository from multiple deployments or machines.

### Kit lifecycle skill

Use [`/orbi [status|version|explain|config|health|workers|history|events|insights|setup|start|update|stop|pause|resume|prune|now|help]`](../skills/orbi/SKILL.md)
to inspect or manage deployments. `/orbi status all [--work] [--verbose|--json]`
summarizes observable local deployments and GitHub API budget from any directory,
without repo/config selectors. GitHub access is not required for the local inventory;
per-repo issue lists are opt-in via `--work`. Preserve literal `all` in one helper
call and never inject `--repo-dir`; partial/denied manager coverage is not an empty host. See
[host inventory](../skills/orbi/references/lifecycle.md#host-inventory).
For `prune` previews and explicit `--apply`, see [stale templates](../skills/orbi/references/lifecycle.md#lifecycle-history-and-stale-templates).
`/orbi version [--json]` identifies the selected deployment engine release/revision
and verification evidence without full status, bootstrap or network probes. Missing
deployment is unconfigured; unverifiable metadata is unknown, never the global CLI.
[Focused reads](../skills/orbi/references/lifecycle.md#focused-reads) cover
`explain N`, `history N`, `config`, `health`, `workers`, Linux `events` and
cache-only `insights --dry-run` for one deployment.
Bare invocation reads status; `--repo-dir` selects the
canonical repository and `--config` selects its existing native configuration.
Repository status leads with verified **Active** assignments and the **Next ready**
fresh issue candidate. Resumed work can take precedence. It also reports the
dispatch label, active milestone, base branch and capacity with their sources from
the selected engine's reviewed config contract or the validated Kit fallback.
Policy conflicts or failed policy reads leave readiness unknown. Use Kit's status
rather than upstream `orbi status`, which can fetch refs even for diagnostics.
See [queue ordering and coverage](../skills/orbi/references/lifecycle.md#pending-issues-and-read-coverage).
Use [`/orbi status --issue N`](../skills/orbi/references/lifecycle.md#one-issue-detail)
to add one issue's claim or resume reasons and recorded attempts without opening
Cloud. If the deployment cannot provide detail, the ordinary summary remains;
labels and recorded PR links are not substitutes for current delivery evidence.
Explicit `/orbi start`, plain `/orbi update`, and `install.sh` with Orbi selected
authorize activation. Verify unit and file ownership, the release pin and a passing
`orbi check`. Neither a cutover record nor separate human approval is required.
Public `setup` maps to helper `start`. `setup --prepare-only` prepares without
activating scheduling (direct helper `setup` remains non-activating). Failed or
unknown technical checks hold activation with the specific blocker and repair, not
a silent fallback to preparation. If genuinely absent and no explicit config was
supplied, start first uses the same setup preparation, validates non-activating,
then rebinds and revalidates under the activation lock. Existing targets skip
initial preparation and reject bootstrap/harness selectors. Start reports
`already-running` without mutation when the newest official release is pinned and
all configured timers are enabled and active. That receipt includes full status
with worker assignments, scheduler health and the queue. Otherwise it uses the same locked
release transaction as update, quiescing owned work as needed, then repairing units
and activating only after the [deployment check](../skills/orbi/references/lifecycle.md#activation-evidence)
passes. Failed sync or check starts nothing and reports a bound recovery command.
Partial, foreign or missing explicit configs require deliberate recovery, never
silent resume. Explicit `/orbi resume` authorizes activation of installed timers
only, without a release update. `/orbi pause` disables scheduling and lets workers
finish without waiting. To quiesce, disable owned timers, cancel verified queued starts
and stop owned workers through systemd. Missing evidence is unavailable, not stopped.
Linux supports lifecycle changes; macOS supports read-only actions except Linux journal events. `help`
prints the action reference read-only and needs no repository.

On Linux, status names the state it observed: `absent` when no deployment owns
the repository, and `unavailable` when scheduler evidence cannot be verified. With
readable scheduler evidence, it reports `running` while any service is active,
activating or reloading; `draining` when no service is running but one is
deactivating. Otherwise it reports `prepared` when an owned timer is enabled or
active, and `stopped` when services are inactive or failed and no owned timer is
enabled or active. macOS status reports local deployment metadata but leaves
active scheduler state `unavailable`.

New lifecycle setup (including absent-start preparation) defaults to an installed
Pi-Bolt executable; `--harness pi` explicitly selects stock Pi for new preparation. A deployment-local `.orbi/harness-bin/pi`
exec launcher and namespaced fields in `.orbi/env` persist the choice for both
workers and reviewers. No native Orbi harness field, global alias, automatic
harness install or fallback is used. Existing managed selections are reused;
legacy deployments keep their stored routing and are not silently migrated.
Setup/status/start report `deployment.harness` as configured/resolved-now evidence,
not observed running-process use. Drift/unavailable targets and incompatible
final extension PATH/HOME/agent-directory overrides block managed activation.

Declared provider key/header references must be available in persisted deployment
env and compatible final extension env, not just the caller shell. This reports
`references_available`, not successful authentication/inference. A custom deployment
catalog need not exist in the global catalog for this route. With no references,
the selected executable must pass its supported non-refreshing stored-auth check
in the pinned user auth home; otherwise preflight holds as `auth_unverified`.
No temporary auth profile, credential copying or user-catalog mutation is used.
See [harness evidence](../skills/orbi/references/lifecycle.md#harness-selection-and-evidence)
for serialization, legacy/unknown reporting and repair boundaries. Native Pi-Bolt
extensions, streaming/recovery and installed worker/reviewer compatibility remain
live-unverified; static routing does not qualify delivery.

`update` explicitly requests release maintenance even when scheduling is current.
With `--config` and no `--repo-dir` it uses the config's checkout, independent of
where it is invoked. Under lock it quiesces the deployment; `--wait` lets workers
finish without interrupting them and leaves scheduling paused on timeout. Then
`sync-engine-source` resolves the newest official semver release and the helper pins
it as `sha:<commit>`. After non-activating validation, plain update starts configured
scheduling through start’s technical checks, even after an earlier `/orbi stop` or `/orbi pause`.
`update --stop` leaves scheduling stopped and defers unit refresh to the next
authorized start. Tracked checkout
changes refuse as `source_dirty` before quiescing. Uncertain ownership or scheduler
evidence blocks sync; partial failures retain completed operations and failed steps
without claiming stopped. Update preserves origin, provider, harness
and slots; rollback is a deliberate owner edit of `engine_source_track`.
It never refreshes Kit itself: that stays `/update-kit`.

For a first authorized deployment, preview with `/orbi setup --dry-run
--pi-providers /path/to/models.json --pi-provider PUBLISHED_PROVIDER_ID
--pi-model PUBLISHED_MODEL_ID`, then remove `--dry-run` only within that authority.
Use actual published IDs and metadata, not invented limits or credentials. Without
selectors, verified donor metadata is reused or the exact missing input is reported.
An absent preview is write-free and explicitly defers staging-dependent source,
validation and activation checks. `/orbi setup --dry-run` previews the start route;
`/orbi setup --prepare-only --dry-run` previews preparation only.
`/orbi setup --harness pi` selects stock Pi for a new target then starts it;
add `--prepare-only` to opt out of activation. Public `setup --resume-setup` requires
explicit `--prepare-only`; otherwise reject before mutation with corrected
`setup --prepare-only --resume-setup` and the original arguments.
Use `/orbi status` to inspect and `/orbi stop` for an authorized worker interruption.
Context-free `/orbi help` reports the loaded helper path/default policy, parseable
examples and recovery guidance, not the installed selected harness.

Each helper mutation reports its own outcome: direct helper `setup` (public
`setup --prepare-only`) says `prepared` (staging, not scheduler activation),
helper `start` (public default setup or start) says `started` or `already-running`, `update` says
`updated` or `up_to_date`, and `stop` says `stopped` after verified inactivity.
`pause` says `paused` even while workers finish, and `resume` says `resumed`
after verifying scheduling. `--dry-run` says `planned` for these actions. Quiescing reports disabled timers and
stopped workers and preserves attempt files, worktrees and recovery inputs.
Update syncs only after quiescing and starts scheduling unless `--stop`
is used. The read-only `status` still describes current activity, not intent.
Start also retains `preparation.state` (`skipped`, `planned`, `prepared`, `failed`).
Preparation failure never activates; later failure preserves successful preparation,
actual/possible mutation evidence and the original failed operation. Activation
timeout can mean timers/workers already run: inspect status, never automatically
retry, roll back or stop workers. Prepared/activated is not live-qualified.

The [lifecycle reference](../skills/orbi/references/lifecycle.md) owns prerequisite,
retention, pinned-source and deployment-local uv isolation details. Native units
still depend on a compatible shared bootstrap: this is not a self-contained
executable per deployment. Installing the skill or passing offline checks does
not prove live isolation or qualify the pilot.

## Qualify the model provider

The diagnostics below were checked against Orbi 0.7.41. Re-check the release you
actually deploy: the output and accepted configuration are release-scoped, and a
green local diagnostic is not delivery evidence.

`orbi check` and `orbi doctor` compare Orbi's configured provider path with the
selected provider/model. They send no model request and do not inspect Pi's own
provider directory.

- **Native Pi provider (`pi_providers` unset).** Pi uses its own agent directory.
  This path can be fully configured while Orbi's provider status still says
  `NOT CONFIGURED` (setup/doctor) and `orbi check` fails at `check=model_provider`
  with `model provider not configured`: those diagnostics mean Orbi has no
  explicit provider file or selection to inspect, not that Pi has no working
  provider. Verify it with Pi's own check and one real response:

  ```sh
  pi auth check --provider PROVIDER_ID
  pi --print "reply with the single word: ok"
  ```

- **Explicit Orbi selection (`pi_providers`, `pi_provider`, `pi_model` set).**
  Point `pi_providers` at a JSON file in Pi's `models.json` shape, then select the
  provider and model in `orbi.toml`:

  ```toml
  pi_providers = ".orbi/pi-providers.json"
  pi_provider = "PROVIDER_ID"
  pi_model = "MODEL_ID"
  ```

  The file may reference a secret as `$PROVIDER_API_KEY`; keep its value in the
  gitignored state file or the service environment, never in the repository or a
  worktree. Copy the provider entry, including `id`, `name`, `contextWindow` and
  `maxTokens`, from the provider's published model catalog. Do not invent
  capabilities or reuse metadata from an unrelated model.

With an explicit provider file, Orbi materializes
`<worktree>/.orbi/pi-agent/` (gitignored) at run start: it merges the user and
file providers into the per-run `models.json`, writes the selected
provider/model into `settings.json`, and links `auth.json` to Pi's user agent
directory when that file exists. Stored authentication for a built-in
provider therefore remains usable without copying the token into the worktree;
the user's Pi catalog and auth file are not modified.

### Offline check, inference, and live delivery

- **Offline configuration check.** `orbi check` and `orbi doctor` validate file
  shape, selector presence, endpoint/API fields and key references. A status such
  as `key=PROVIDER_API_KEY=set` only proves the referenced environment variable is
  non-empty; `key=literal=set` only proves a literal value is present. Neither
  authenticates the credential nor proves the model can answer.
- **Inference through the configured path.** One real model response is required
  through the same provider/model and per-run agent directory a delivery uses.
  With an explicit Orbi selection, run one bounded test issue and inspect
  Kit's `/orbi status` plus the run journal's `provider_config_loaded` line. A
  bare `pi --print` is not proof of that path: it uses Pi's own agent directory
  and never reads `pi_providers`. A successful call proves the provider, model and
  credential path work; it does not qualify issue-to-merge delivery.
- **Live delivery.** The pilot must then show issue → PR → independent review →
  required CI → protected merge, plus failed-run recovery. Only that protected
  merge, not a provider call or an offline test, is the delivery qualification
  evidence.

Record only non-secret evidence: provider/model identifiers, a pass/fail status,
elapsed time, the non-secret journal `provider_config_loaded` line and the PR URL.
Never paste a key, token, `auth.json`, session transcript or private account
identity into an Issue, PR, test, log or document.

## Read protection diagnostics safely

Branch protection is not a Kit setup/start prerequisite. Known unprotected branches
and protection/rules endpoint HTTP 403 are informational, not scheduling blockers.
A protection-specific 403 means details are unknown, not absent; it does not prove
failure to authenticate or access the repository. Report each observed state with
its source. No protection read/repair, PR-only mode, special opt-in, no-base-write
engine proof, paid GitHub plan, engine release or second approval is required on
that basis. Normal setup-as-start and start use the same activation path, including
preparation and the first tick, when scheduling is authorized and other prerequisites
pass. Do not add a protection probe to the shared preflight.

Authentication, repository access, deployment ownership and the other technical
activation checks still apply. Prepare-only and dry-run never activate. Kit
[doctor evidence](../skills/orbi/references/lifecycle.md#doctor-evidence) is diagnostic,
not a scheduling gate. An unverified `merge_gate` can accompany `doctor.state=ok`.
Check read access to the branch protections and rulesets. Do not infer that protection
is absent or that the gate passed. Distinguish this from a confirmed failed check.
Successful startup does not imply successful merge or live qualification. Ordinary
engine behavior and the engine pin are unchanged; existing protections, required CI,
review and merge requirements remain in force.

`orbi doctor` may report
`merge_gate: FAILED classic protection enforces admins` when the target branch
enables `enforce_admins`. The merge executor uses an ordinary
`gh pr merge --match-head-commit <SHA>` with the configured GitHub identity; it
does not use an administrator override. The blocker therefore describes the
configured merge identity, not a defect in the protection.

Resolve it through the repository's supported governance path: a different
approving reviewer or ruleset where policy allows, or a human maintainer
performing the protected merge. Keep enforced administrators, strict required CI
status checks, independent review and any human-only label in place. Never
disable branch protection, required checks, administrator enforcement or the
review gate to make `doctor` green, never use an administrator override, and
never manufacture an approval or a human confirmation. If protection
legitimately blocks the deployment identity, record the exact blocker and leave
the PR unmerged. The actual protected merge of the reviewed head remains the
qualification evidence.

## Human acceptance is a separate gate

New deployments prepared by `/orbi setup` default to `human_review_gate = false`,
disabling the optional human-acceptance label gate, not required CI or independent
AI review. Setup preserves an existing deployment's explicitly selected policy.
Branch/admin protections, credential isolation and external authorization rules
remain unchanged, including any operations-specific human-only gates.

The optional supported host setting `human_review_gate = true` posts one acceptance
checklist when a PR opens and holds a delivery whose machine-unverifiable column
is non-empty. Only a human applies `ai-human-review`; the agent and Runner must
never add or remove it. An empty machine-unverifiable column is the intended pass
state. The setting does not replace branch protection, required CI, independent
review, credential isolation or sensitive-change controls, and a satisfied
checklist is not a substitute for the protected merge or live-delivery evidence.

## Verification and rollback

The pilot must show issue → PR → independent review → required checks → merge in
GitHub and matching Orbi run diagnostics. Exercise failure recovery without losing
the original PR/worktree or duplicating work. Preserve any repository-required
human acceptance and never mark it from an automated review.

If qualification fails, record the exact missing input or failed check and preserve
issues, PRs and recovery state. To pause a failed pilot, use the explicit `stop`
command. Do not reinstall or resume the removed executor. Installing a CLI or
passing offline tests is not live delivery.

## Remaining requirements after executor removal

Removal is not completion, cancellation of product acceptance or live qualification.
The original requirements are retained through immutable Git sources, not a new
completed-task archive. Reconcile still-required outcomes into GitHub Issues
without recreating the executor, duplicating finished work or losing source proof:

- [Planning authority and preservation of accepted intent](https://github.com/TrebuchetDynamics/kit/blob/ecc6061d7768dbe9286c6ca09ab403744b93ec1e/docs/plans/planning-authority-2026-11-01.md)
  and [decision/blocker coverage](https://github.com/TrebuchetDynamics/kit/blob/ecc6061d7768dbe9286c6ca09ab403744b93ec1e/docs/plans/decision-blocker-coverage.md).


These sources establish prior intent/evidence only. Preserve their still-applicable
human/live acceptance requirements and unresolved proof.

## Upstream contracts

The diagnostic details above were checked against these pinned Orbi 0.7.41
sources. Use the release you deploy and re-check its corresponding files.

- [Orbi 0.7.41 getting started: model provider](https://github.com/orbi-build/orbi/blob/v0.7.41/docs/getting-started.mdx#4-configure-the-model-provider)
- [Orbi 0.7.41 provider status](https://github.com/orbi-build/orbi/blob/v0.7.41/src/orbi/setup_config.py)
- [Orbi 0.7.41 per-run Pi agent directory](https://github.com/orbi-build/orbi/blob/v0.7.41/src/orbi/pi_session.py)
- [Orbi 0.7.41 merge gate](https://github.com/orbi-build/orbi/blob/v0.7.41/src/orbi/merge_gate.py)
- [Orbi 0.7.41 merge executor](https://github.com/orbi-build/orbi/blob/v0.7.41/src/orbi/merge_exec.py)
- [Orbi 0.7.41 example config](https://github.com/orbi-build/orbi/blob/v0.7.41/src/orbi/example_config.toml)
- [Orbi operations](https://github.com/orbi-build/orbi/blob/main/docs/operations.mdx)
- [Orbi workflow and labels](https://github.com/orbi-build/orbi/blob/main/docs/workflow.mdx)
- [GitHub issue dependencies](https://docs.github.com/en/rest/issues/issue-dependencies)
- [GitHub sub-issues](https://docs.github.com/en/rest/issues/sub-issues)

## Orbi commands in Kit

### Using Orbi

Branch protection is not a Kit setup/start prerequisite. Known unprotected branches
and protection-only HTTP 403 are informational, not scheduling blockers; a 403
leaves protection details unknown, not absent. Authorized setup/start uses the normal
activation path without PR-only mode, special opt-in, protection repair, paid GitHub
plan, engine upgrade/proof or second approval on that basis. Authentication,
repository access, ownership and other technical checks still apply.
Existing protections, CI, review and merge requirements remain unchanged. Startup
is not successful merge or live qualification; prepare-only and dry-run never activate.
See [protection diagnostics](#read-protection-diagnostics-safely).

One Orbi deployment owns one repository. `install.sh` with Orbi selected authorizes
refresh and activation of verified local Linux deployments. Only timers turned off
without `/orbi stop` or `/orbi pause` can be reactivated. Use `--skip orbi` to
leave workers untouched. Installer activation requires verified unit and
file ownership, a validated release pin and a passing `orbi check`.

Use `/orbi [status|version|explain|config|health|workers|history|events|insights|setup|start|update|stop|pause|resume|prune|now|help]` in Pi, `/kit:orbi` in Claude
Code, or `$kit:orbi` in Codex. The [Orbi skill](../skills/orbi/SKILL.md) provides:

| Action | Effect and boundary |
| --- | --- |
| Bare skill invocation or `status` | Read-only status for the repository, including worktree disk use and its last recorded Kit lifecycle action; missing evidence is unavailable, not an empty queue. |
| `version` | Read-only selected deployment engine release/revision and verification evidence, without full status or global CLI probes. |
| `explain N` or `history N` | Inspect a single issue’s claim or resume decision, or list its recorded attempts. |
| `config` or `health` | Read effective settings and sources, or inspect prerequisites and the doctor verdict. |
| `workers` or `events` | Show current local slots or recent repository events in the Linux journal. |
| `insights --dry-run` | Count cached judgments. Never fetch or invoke a model. |
| `help` | Read-only action reference, without a repository or deployment. |
| `setup` | Start by default: map to `start`, preparing and validating if absent. |
| `setup VERSION VARIANT` | [Select a Codex model](../skills/orbi/references/actions.md#change-slots-or-model) before first activation or preserve scheduling on an existing deployment. Use `--dry-run` to preview either case. |
| `setup model VERSION VARIANT` | [Change the current Codex deployment's model](../skills/orbi/references/actions.md#change-slots-or-model) through `set`. Preserve scheduling and import missing verified model metadata from Pi when eligible. |
| `setup --prepare-only` | Prepare source/configuration without scheduling or timer activation (direct helper `setup`). |
| `start` | The command authorizes scheduling after checks. Prepare if absent, otherwise stop owned work as needed, sync, pin and validate the newest release, then repair units and start scheduling. If already current with all configured timers enabled and active, return full status without changes. |
| `update` | Plain `update` authorizes maintenance and activation, even after an earlier `stop` or `pause`. Disable owned timers, cancel queued starts and stop owned workers, then pin and validate the newest official release before starting scheduling. `update --stop` updates and leaves scheduling stopped. It is not `/update-kit`. |
| `pause` | Disable owned timers and cancel queued starts. Report `paused` and list `finishing_services` without waiting. A worker already starting can take one issue. |
| `resume` | Restore only configured timers and report `resumed`. No worker interruption or engine change. If a timer is missing, use `/orbi start`. |
| `stop` | Disable owned timers, cancel queued starts and stop owned workers through systemd. Report `stopped` after verified inactivity. |
| `prune` | On Linux, preview verified finished Orbi task worktrees and stale unloaded user unit templates. Use `prune --apply` to remove candidates. See [prune safety checks](../skills/orbi/references/lifecycle.md#prune). |
| `now [#N]` | This session claims the issue Orbi would take next (or issue N), implements it on Orbi's delivery branch and opens its PR, then hands the PR to Orbi for independent review and merge. `now --dry-run` shows the issue only. See [session delivery](../skills/orbi/references/now.md). |

Linux supports lifecycle changes. macOS supports read-only actions except Linux journal events.
Never run bare `orbi` to inspect: it runs a Runner tick, not status.

Update the release and start scheduling in one command (no separate stop or start):

```text
/orbi update --dry-run
/orbi update
```

From any directory, use `/orbi update --config /path/to/orbi.toml` to select the
checkout declared in that config. Add `--wait` to let workers finish instead of
interrupting them. If work remains after 30 minutes, scheduling stays paused and
no update is applied. Update syncs only after verifying inactivity and enables
configured timers only after validation and start’s technical checks. Use `--stop`
to leave scheduling stopped and skip activating unit refresh.
To update all discoverable local deployments without stopping live workers,
use `/orbi update all`. The shared drain budget defaults to two hours; completed
updates restore each deployment's prior running or stopped scheduling. Check the
[per-deployment receipt and pending recovery](../skills/orbi/references/lifecycle.md#fleet-update).

The upstream CLI remains available for diagnostics:

```sh
orbi check  --config /path/to/orbi.toml   # configuration and provider checks
orbi doctor --config /path/to/orbi.toml   # read-only diagnostics
```

For delivery state use Kit's `/orbi status`; upstream `orbi status` can fetch
refs. Repository status distinguishes scheduler units from native capacity slots,
reports verified holds even if the worker mapping is unknown, and keeps GitHub
queue counts separate from the next eligible fresh issue. On reviewed engines,
status uses at most three issue-scoped `explain` checks in its shared native read
budget. An unresolved head is unknown, not an empty queue. See
[status and worker evidence](../skills/orbi/references/lifecycle.md#stop-status-and-drain)
and [queue coverage](../skills/orbi/references/lifecycle.md#pending-issues-and-read-coverage).
Upstream `orbi setup` and `orbi install-units` can activate timers. Prefer Kit's
`setup --prepare-only` for non-activating preparation.
Deployments use a separate checkout. Installing the CLI alone does not start
workers or qualify delivery.

Read [GitHub-native deployment](#one-repository-per-deployment)
and the [current lifecycle reference](../skills/orbi/references/lifecycle.md) for
prerequisites and preparation. For a first Codex deployment, preview
`/orbi setup 6.3 astra --dry-run` with the verified local Pi model catalog.
Other options are to supply credential-free Pi
provider metadata with `--pi-providers PATH --pi-provider ID --pi-model ID` and
optional `--pi-thinking LEVEL`, or reuse a verified selection from a visible
deployment; see [provider bootstrap](../skills/orbi/references/lifecycle.md#first-deployment-provider-bootstrap).
For stored-auth providers, Pi authentication must already work. Custom catalogs
with declared key/header references require service-ready deployment env values,
not shell-only keys; setup does not automate login or guarantee provisioning. New configs derive `git_transport` from the verified SSH/HTTPS origin
without rewriting it. With `setup --prepare-only`, existing selections and pins are preserved.

New lifecycle setup defaults to **Pi-Bolt**, already installed on the caller's
PATH; `--harness pi` explicitly selects stock Pi for new setup or absent-start preparation. There is no automatic
harness installation or silent fallback. Setup/status/start identify configured
selection and executable evidence in `deployment.harness`, not measured use by a
running worker. Existing deployments are not silently migrated. See
[harness selection and evidence](../skills/orbi/references/lifecycle.md#harness-selection-and-evidence)
for deployment-local routing, drift refusal, service credential references and
unverified live compatibility.

An authorized `/orbi setup` starts by default, using the same path as `start`
to prepare and activate in one invocation (no second approval once gates are evidenced):

```text
/orbi setup --dry-run --pi-providers /path/to/models.json --pi-provider PUBLISHED_PROVIDER_ID --pi-model PUBLISHED_MODEL_ID
/orbi setup --pi-providers /path/to/models.json --pi-provider PUBLISHED_PROVIDER_ID --pi-model PUBLISHED_MODEL_ID
```

Replace placeholders with published catalog IDs/paths. Preview checks prerequisites
without writes and explicitly defers staging-dependent validation/activation checks.
Actual preparation must validate before activation. Existing valid/active targets
skip preparation; omit bootstrap/harness selectors on subsequent starts. Explicit
`--config` must exist; partial/foreign targets are not absent. Results retain
`preparation.state` separately from activation and live qualification. `/orbi help`
provides setup/stock-Pi/status/stop examples and targeted recovery; configured slots
and harness evidence are not enabled capacity or running-process proof.

For interrupted preparation, follow [partial-failure recovery](../skills/orbi/references/lifecycle.md#partial-failure-and-recovery).
The [bounded `--resume-setup` path](../skills/orbi/references/lifecycle.md#explicit-bounded-legacy-resume)
is only for an existing config's missing deployment-local provider file, with
`setup --prepare-only --resume-setup`, `--config PATH` and matching provider inputs;
without `--prepare-only`, public resume is rejected before mutation with the corrected
command. Other incomplete states need deliberate repair.
`setup --prepare-only` does not activate scheduling or qualify live recovery, isolation or
delivery. Direct Python helper `setup` remains non-activating; `--prepare-only` is a
public skill flag only. Failed or unknown activation checks name the blocker and next safe
action, never a silent preparation-only success. Keep credentials out of Git and preserve workers and recovery state.
