# Kit

**English** · [Español](README.es.md)

[![Offline CI](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml/badge.svg)](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml)

<a id="a-toolset-of-skills-for-coding-agents"></a>

**Plan with Kit. Deliver through Orbi.**

Kit supplies planning skills for **Pi**, **Claude Code** and **Codex**. Kit researches, decides and decomposes accepted intent into
complete **GitHub Issues**, the executable backlog. **Orbi** is a separate delivery
project, not Kit's bundled executor: it uses Pi to implement and test, opens PRs,
obtains independent review and applies merge gates. Planning stops after publication.

![Conceptual workflow: Kit planning to GitHub Issues to Orbi and Pi delivery to PR, review and merge gates](assets/readme/workflow.svg)

**Conceptual workflow, not live delivery evidence:** Kit planning → complete GitHub
Issues → Orbi/Pi implementation and tests → PR, independent review and merge gates.

[Install](#install) · [First use](#first-use-in-your-project) ·
[Using Orbi](#using-orbi) · [Development flow](#github-native-development-flow) ·
[Skills](#the-skills) · [Safety](#safety-before-installing) · [Docs](#documentation)

[Explicit Orbi lifecycle commands](#using-orbi) authorize activation after technical
checks. Publishing an issue does not authorize activation, and activation does not
qualify live delivery. Preserve existing work and recovery evidence.

## Install

> **Before you install:** Give unattended agents no production credentials.
> Review the [safety notes](#safety-before-installing).

Start with Pi, Claude Code or Codex and configure that host's model. These are the
supported targets. Paseo hosts any of the three portable agents.

| Coding-agent host | Package | Example workflow |
| --- | --- | --- |
| **Pi** | Git package | `/plan-with-me` |
| **Claude Code** | Marketplace plugin | `/kit:plan-with-me` |
| **Codex** | Marketplace plugin | `$kit:plan-with-me` |
| **OpenCode** | Optional planning commands | `/plan-with-me`, `/plan-for-me` |

To use the skills inside Paseo, install
Kit in the coding-agent host, then run that agent in a Paseo workspace.

Pi-Bolt is a native build of Pi. It runs the same commands and reads the same
`~/.pi/agent` configuration and Pi packages, so one Kit install serves both.

### Pi

For an existing stock Pi installed by you (Kit does not install stock Pi):

```sh
pi install git:github.com/TrebuchetDynamics/kit
```

Pi-Bolt is the only Pi harness Kit installs. From a Kit checkout, run
`./install.sh --only pi-bolt,pi`: it installs or refreshes Pi-Bolt first, then installs
and enables the Kit package through that destination executable. `--only pi`
requires a usable Pi-Bolt in the Kit binary directory; it never runs stock Pi or
falls back to a CLI on PATH. See [package installation and recovery](docs/installation.md#pi-harness-bootstrap).

### Claude Code

```sh
claude plugin marketplace add TrebuchetDynamics/kit
claude plugin install kit@kit
```

### Codex

Requires a CLI with plugin support:

```sh
codex plugin marketplace add TrebuchetDynamics/kit --ref main
codex plugin add kit@kit-marketplace
```

### OpenCode

From a persistent Kit checkout, run `python3 adapters/opencode/install.py` once.
Start a new OpenCode session in your project, including when using OpenCode
through T3 Code. See the [global command setup](docs/cross-host.md#opencode)
for installation paths and removal.

### Paseo

Use Kit skills inside a Paseo-hosted Pi, Claude Code or Codex session.
Kit no longer ships a Paseo executor plugin or an Orbi dashboard.

<a id="hermes-optional"></a>

Kit no longer supports Hermes. An earlier Hermes install is left unchanged; see
[removal](docs/uninstall.md#earlier-hermes-installs).

Restart your host session to discover the installed skills. See the
[cross-host guide](docs/cross-host.md) for reload commands, updates and removal.

## First use in your project

Start the host you installed (`pi-bolt`, `claude` or `codex`). Ask for the
read-only Orbi action reference first. No repository or deployment is needed:

| Host | Read-only help |
| --- | --- |
| Pi | `/orbi help` |
| Claude Code | `/kit:orbi help` |
| Codex | `$kit:orbi help` |

Expected result: the supported actions, their effects and limits, with no deployment
reads or writes. To choose a planning skill, use `/ask-kit` in Pi,
`/kit:ask-kit` in Claude Code or `$kit:ask-kit` in Codex.

Next, open **your project**, not this checkout, and try the questions-only command:

```text
/plan-with-me questions only: help me clarify a caching improvement; ask one question, then stop
```

Claude Code uses `/kit:plan-with-me`; Codex uses `$kit:plan-with-me`. The portable
hosts resolve the same skill.

Expected first success: one relevant question and no file changes. This is a live
smoke check **you perform**, not an outcome established by automated tests. Continue
with the [core-only interview](docs/onboarding.md#core-only-requirements-interview) or
the [full-workflow exercise](docs/onboarding.md#optional-see-decisions-become-a-task).

## GitHub-native development flow

1. **Plan:** `/plan-with-me` resolves missing intent; `/plan-for-me` investigates and
   decides within accepted scope. Both publish complete GitHub Issues.
2. **Publish:** create worker issues under `ai-planning` and human-only work under
   `owner-task`. Link native `blockedBy` dependencies and optional `ai-epic`
   sub-issues, verify, then add `ai-ready` last to eligible worker issues.
3. **Deliver:** one Orbi deployment per repository owns Pi → tests → PR → independent
   review → merge gates.
4. **Observe:** GitHub Issues/PRs and read-only
   `orbi status`/`orbi doctor` ([usage](#using-orbi)).
5. **Reconcile:** `/docs-sync` updates current requirements and issue evidence without
   duplicating the backlog or restarting a scheduler.

Ordinary issues default to `ai-ready`, regardless of author. Publish readiness last,
after complete content and native `blockedBy` prerequisites exist. Owner tasks,
epics, explicit pauses and incomplete planning stay undispatched. An existing
Orbi deployment may pick up newly ready issues immediately, but a label is not
pickup, passing tests, independent review or protected merge.

**Activation does not replace delivery gates.** Keep scoped credentials, existing
branch protection and strict required CI, independent review,
sensitive-change controls and human-only acceptance. Dispatch does not replace them.
Branch protection is not a Kit setup/start prerequisite.
See [publication, migration and deployment](docs/github-native.md).

### Using Orbi

Branch protection is not a Kit setup/start prerequisite. Known unprotected branches
and protection-only HTTP 403 are informational, not scheduling blockers; a 403
leaves protection details unknown, not absent. Authorized setup/start uses the normal
activation path without PR-only mode, special opt-in, protection repair, paid GitHub
plan, engine upgrade/proof or second approval on that basis. Authentication,
repository access, ownership and other technical checks still apply.
Existing protections, CI, review and merge requirements remain unchanged. Startup
is not successful merge or live qualification; prepare-only and dry-run never activate.
See [protection diagnostics](docs/github-native.md#read-protection-diagnostics-safely).

One Orbi deployment owns one repository. `install.sh` with Orbi selected authorizes
refresh and activation of verified local Linux deployments. Use `--skip orbi` to
leave them untouched, including when paused. Activation requires verified unit and
file ownership, a validated release pin and a passing `orbi check`.

Use `/orbi [status|version|setup|start|update|stop|prune|now|help]` in Pi, `/kit:orbi` in Claude
Code, or `$kit:orbi` in Codex. The [Orbi skill](skills/orbi/SKILL.md) provides:

| Action | Effect and boundary |
| --- | --- |
| Bare skill invocation or `status` | Read-only status for the repository, including worktree disk use and its last recorded Kit lifecycle action; missing evidence is unavailable, not an empty queue. |
| `version` | Read-only selected deployment engine release/revision and verification evidence, without full status or global CLI probes. |
| `help` | Read-only action reference, without a repository or deployment. |
| `setup` | Start by default: map to `start`, preparing and validating if absent. |
| `setup --prepare-only` | Prepare source/configuration without scheduling or timer activation (direct helper `setup`). |
| `start` | The command authorizes scheduling after checks: prepare if absent; otherwise stop owned work as needed, sync, pin and validate the newest release, then repair units and start scheduling. No changes if already current with all configured timers enabled and active. |
| `update` | Plain `update` authorizes maintenance and activation, even after an earlier `stop`. Disable owned timers, cancel queued starts and stop owned workers, then pin and validate the newest official release before starting scheduling. `update --stop` updates and leaves scheduling stopped. It is not `/update-kit`. |
| `stop` | Disable owned timers, cancel queued starts and stop owned workers through systemd. Report `stopped` after verified inactivity. |
| `prune` | On Linux, preview verified finished Orbi task worktrees and stale unloaded user unit templates. Use `prune --apply` to remove candidates. See [prune safety checks](skills/orbi/references/lifecycle.md#prune). |
| `now [#N]` | This session claims the issue Orbi would take next (or issue N), implements it on Orbi's delivery branch and opens its PR, then hands the PR to Orbi for independent review and merge. `now --dry-run` shows the issue only. See [session delivery](skills/orbi/references/now.md). |

Linux supports lifecycle changes. macOS supports status, version and help only.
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
[per-deployment receipt and pending recovery](skills/orbi/references/lifecycle.md#fleet-update).

The upstream CLI remains available for diagnostics:

```sh
orbi check  --config /path/to/orbi.toml   # configuration and provider checks
orbi status --config /path/to/orbi.toml   # current delivery state
orbi doctor --config /path/to/orbi.toml   # read-only diagnostics
```

Upstream `orbi setup` and `orbi install-units` can activate timers. Prefer the
Kit lifecycle skill with `setup --prepare-only` for non-activating preparation.
Deployments use a separate checkout. Installing the CLI alone does not start
workers or qualify delivery.

Read [GitHub-native deployment](docs/github-native.md#one-repository-per-deployment)
and the [current lifecycle reference](skills/orbi/references/lifecycle.md) for
prerequisites and preparation. For a first deployment, supply credential-free Pi
provider metadata with `--pi-providers PATH --pi-provider ID --pi-model ID` and
optional `--pi-thinking LEVEL`, or reuse a verified selection from a visible
deployment; see [provider bootstrap](skills/orbi/references/lifecycle.md#first-deployment-provider-bootstrap).
For stored-auth providers, Pi authentication must already work. Custom catalogs
with declared key/header references require service-ready deployment env values,
not shell-only keys; setup does not automate login or guarantee provisioning. New configs derive `git_transport` from the verified SSH/HTTPS origin
without rewriting it. With `setup --prepare-only`, existing selections and pins are preserved.

New lifecycle setup defaults to **Pi-Bolt**, already installed on the caller's
PATH; `--harness pi` explicitly selects stock Pi for new setup or absent-start preparation. There is no automatic
harness installation or silent fallback. Setup/status/start identify configured
selection and executable evidence in `deployment.harness`, not measured use by a
running worker. Existing deployments are not silently migrated. See
[harness selection and evidence](skills/orbi/references/lifecycle.md#harness-selection-and-evidence)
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

For interrupted preparation, follow [partial-failure recovery](skills/orbi/references/lifecycle.md#partial-failure-and-recovery).
The [bounded `--resume-setup` path](skills/orbi/references/lifecycle.md#explicit-bounded-legacy-resume)
is only for an existing config's missing deployment-local provider file, with
`setup --prepare-only --resume-setup`, `--config PATH` and matching provider inputs;
without `--prepare-only`, public resume is rejected before mutation with the corrected
command. Other incomplete states need deliberate repair.
`setup --prepare-only` does not activate scheduling or qualify live recovery, isolation or
delivery. Direct Python helper `setup` remains non-activating; `--prepare-only` is a
public skill flag only. Failed or unknown activation checks name the blocker and next safe
action, never a silent preparation-only success. Keep credentials out of Git and preserve workers and recovery state.

<details>
<summary><strong>Install every available host and CLI component at once</strong></summary>

From a checkout, `install.sh` installs every available component with live progress:
the Pi package, the Pi-Bolt native Pi executable, the Orbi CLI, the `tx` tmux
launcher, and the Claude Code and Codex plugins with their complete skill sets. A plugin host whose CLI is missing is skipped and explained; each plugin
item runs that host's own install command. Pi-Bolt is installed first and its
verified destination executable installs the Kit Pi package. `tx` keeps an existing `~/.tmux.conf`.

```sh
git clone https://github.com/TrebuchetDynamics/kit && cd kit
./install.sh                    # full suite with live output
./install.sh --menu             # arrows, Space toggles, Enter installs
./install.sh --dry-run          # preview the full suite without installing
./install.sh --only pi,tx --dry-run
```

Normal `./install.sh` and `./install.sh update` runs first require a successful
`git pull --ff-only` from the checkout's configured upstream. Staged, unstaged and
non-ignored untracked changes are saved with `git stash push --include-untracked`
before pulling; ignored files stay in place. The installer immediately prints the
stash's full object ID and a shell-quoted `git -C <checkout> stash apply --index <object-id>`
command, even with `--quiet`. Keep that command for manual recovery: it still targets
the same stash after newer stashes are added. Kit never applies or removes the stash,
even after success. If edits were stashed or HEAD advanced, the on-disk installer is
re-executed once before installing. At the end of a non-preview run (including
`--no-pull`), the installer lists only its own kept stashes. It marks a stash
`already upstream` when its saved changes are already in the checkout's `HEAD`,
and prints a command to inspect it and a manual drop command. Recheck the stash
ID before dropping it: `stash@{N}` can change. For installer stashes not confirmed
upstream, it prints inspect and recovery commands instead. Classification uses
Git 2.40 or later; if a comparison fails, the report shows the reason and omits
the drop command. Kit never drops or applies any stash.

If a dirty checkout's Git common directory records another interactive writer
that is not confirmed dead, the installer names the session and stops without
stashing or installing. Wait for the session to finish, have the holder commit
the edits, or retry with `--no-pull`.

A Git checkout without a usable upstream, or a status/stash/pull failure (including
diverged history), stops before any component install or service restart. Resolve
the reported Git error or configure the tracking branch, then retry; any created
stash remains available for manual recovery. Unpacked non-Git releases still work.
`--no-pull` or `KIT_INSTALL_NO_PULL=1` explicitly installs the checkout as-is without
stashing or pulling. `--help`, `--list` and `--dry-run` never stash or pull.

`--full` (`--all`) is the default. Output shows each component's heading, the host
tool's own output, the result and its time; add `--verbose` (`-v`) for step
contracts, helper commands, every service decision and completed Orbi deployment steps. Missing hosts other than Pi
are skipped, while an explicitly requested missing host, such as `--only codex`,
fails. Preview mode installs nothing. Both entrypoints check for updates on every
run under existing source/pin policies.
Only complete changes to installed payloads or effective settings can restart a proven active consumer, once.
Outside the explicit Orbi fleet refresh below, unchanged payloads request no service restarts and paused or stopped services stay untouched. Unrelated services are not restarted.
Unknown input or ownership evidence holds with a manual next action.
See [restart scope and failure handling](docs/installation.md#full-suite-from-a-checkout).
Kit no longer supports Hermes; `--only hermes` fails and changes nothing.

Orbi is included by default; use `./install.sh --only orbi` or `--skip orbi`.
The `orbi` CLI is brought to the newest official stable release of
[orbi-build/orbi](https://github.com/orbi-build/orbi), resolved on every run,
with `uv` and Python 3.14 (`uv` and Git must be installed first).
With existing deployments on Linux, selecting Orbi stops verified local systemd
work without waiting for a natural drain, pins and checks the newest stable
release, and restores scheduling, even for paused deployments. When every deployment
is already current with its timers on, it changes nothing and running workers continue.
The install command authorizes that restart. Incomplete coverage or ownership
holds the Orbi component before downtime; macOS does not refresh deployments.
With no deployment, Kit keeps a working CLI or bootstraps it without setup.
See [Orbi installation and deployment refresh](docs/installation.md#orbi-cli).

Pi-Bolt is included by default; use `./install.sh --only pi-bolt` or `--skip pi-bolt`.
It installs the upstream native Pi build through the
[official installer](https://pi-bolt.opensec.in/install.sh) and links `pi-bolt` in the
Kit binary directory. Every install and `./install.sh update` checks upstream release
metadata first: a healthy build matching the requested version, platform/variant,
install root, channel and selected link is reported current without downloading
or reinstalling the native payload. A failed release check preserves the installation
and reports a retry action; absent, stale or unproven builds use the official
installer. That run is non-interactive and installs no optional extensions. See [Pi-Bolt installation](docs/installation.md#pi-bolt-native-executable).

Every install refreshes the installed Pi package with `pi-bolt update`, and so does
`./install.sh update`: a complete-looking skill folder set is not proof of current
content, so a kept package is never an option. Settings reconciliation still runs,
followed by change-based service decisions.

</details>

## The skills

You run a skill by typing its command, or a workflow hands off to it. The one
exception is [`/ladybird`](skills/ladybird/SKILL.md): agents load it on their own when a task needs a
rendered page. Each skill states its own boundaries and what "done" means. Not sure
which one fits? Ask [`/ask-kit`](skills/ask-kit/SKILL.md).

All skills use the [mode-aware freshness contract](skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership):
read-only and planning work does not fetch or sync Git.

### Plan and decide

| Command | What it does |
| --- | --- |
| [`/plan-with-me`](skills/plan-with-me/SKILL.md) | Clarify intent together, then publish complete GitHub Issues. |
| [`/plan-for-me`](skills/plan-for-me/SKILL.md) | Investigate and publish complete GitHub Issues without an interview. |
| [`/grilling`](skills/grilling/SKILL.md) | Stress-test an idea in rounds, one recommendation per question. |
| [`/grill-with-docs`](skills/grill-with-docs/SKILL.md) | The same interview, recording what it settles as ADRs and glossary terms. |
| [`/grill-me`](skills/grill-me/SKILL.md) | Challenge a plan that already exists. |

### Build and deliver

| Command | What it does |
| --- | --- |
| [`/100x`](skills/100x/SKILL.md) | Build and review a prototype in this session with the separately installed 100x CLI (0.1.1). |
| [`/goal`](skills/goal/SKILL.md) | Keep one objective alive until evidence proves it done. |
| [`/lgtm`](skills/lgtm/SKILL.md) | Say yes to the latest recommendation and continue. |
| [`/git-commit-push`](skills/git-commit-push/SKILL.md) | Commit the current branch, sync and push its verified upstream. `pull`/`sync`/`merge` only integrates, and explicit `all` sweeps finished worktrees. |
| [`/push`](skills/push/SKILL.md) | Save eligible changes in the invoking checkout only, pull verified `main` and deliver to `main`. |
| [`/apk-get`](skills/apk-get/SKILL.md) | Find the app, build an ARM64 release APK and upload it with `s3upload`. |

`/push` does not inspect, save or integrate other local worktrees; use explicit
`/git-commit-push all` for the existing sweep. It includes already-merged upstream
Orbi changes and in-scope work from other authors, and reports open Orbi issues/PRs
without taking over their review route. Live or unknown work stays untouched.

### Review and improve code

| Command | What it does |
| --- | --- |
| [`/bug-harvest`](skills/bug-harvest/SKILL.md) | Hunt evidence-backed defects, one candidate at a time. |
| [`/state-machine`](skills/state-machine/SKILL.md) | Map unsafe transitions and publish warranted issues. Pi: `/skill:state-machine`; see [other hosts and usage](docs/workflows.md#state-machine). |
| [`/test-optimizer`](skills/test-optimizer/SKILL.md) | Publish justified suite reductions as GitHub issues for Orbi. |
| [`/unused-code`](skills/unused-code/SKILL.md) | Remove code whose unreachability is proven. |
| [`/improve-codebase-architecture`](skills/improve-codebase-architecture/SKILL.md) | Expose waste and bugs; verify explicitly requested fixes. |
| [`/autonomous-codebase-improver`](skills/autonomous-codebase-improver/SKILL.md) | Work several improvement lanes in one campaign. |
| [`/split-folder`](skills/split-folder/SKILL.md) | Reorganize one folder without changing behavior. |
| [`/graphify`](adapters/skills/graphify/SKILL.md) | Query a local code graph before reading many files. |

### Keep it simple (Ponytail)

| Command | What it does |
| --- | --- |
| [`/ponytail`](skills/ponytail/SKILL.md) | Choose a simplicity level. |
| [`/ponytail-review`](skills/ponytail-review/SKILL.md) | Review a change and the code it connects to. |
| [`/ponytail-audit`](skills/ponytail-audit/SKILL.md) | Audit a repository or folder. |
| [`/ponytail-debt`](skills/ponytail-debt/SKILL.md) | Check revisit triggers and publish eligible shortcut-debt issues; explicit no-write reports only. |
| [`/ponytail-gain`](skills/ponytail-gain/SKILL.md) | Show upstream Ponytail benchmark results. |
| [`/ponytail-help`](skills/ponytail-help/SKILL.md) | Explain the bundled Ponytail commands. |

### Research and the browser

| Command | What it does |
| --- | --- |
| [`/autoresearch`](skills/autoresearch/SKILL.md) | Bounded research or a measured experiment loop. |
| [`/ladybird`](skills/ladybird/SKILL.md) | Read, capture or drive a page with headless Ladybird. `./install.sh` installs the browser. |
| [`/responsive-screenshots`](skills/responsive-screenshots/SKILL.md) | Capture pages at breakpoints and report overflow. |

### UI review and design

| Command | What it does |
| --- | --- |
| [`/ui-taste`](skills/ui-taste/SKILL.md), [`/impeccable`](skills/impeccable/SKILL.md) | [Publish actionable UI findings](docs/workflows.md#ui-findings); explicit design/edit requests keep their playbooks. `/ui-taste` is the default for unnamed UI work. |
| [`/unslop`](skills/unslop/SKILL.md) | Audit generic UI patterns and publish scoped GitHub issues for Orbi. Try `/unslop review the checkout flow on mobile`. |
| [`/tastemaker`](skills/tastemaker/SKILL.md) | Study visual references, audit without edits or write composition briefs. |
| [`/dembrandt`](skills/dembrandt/SKILL.md) | Work within an existing design language or explicitly measure site tokens. See [reference workflows and prerequisites](docs/workflows.md#visual-reference-workflows). |
| [`/forever-components`](skills/forever-components/SKILL.md) | Explicitly shortlist Forever components and adapt selected pinned sources to your project's design constraints. |
| [`/styleseed`](skills/styleseed/SKILL.md) | Create and maintain a project design system. See [design workflows and runtime checks](docs/workflows.md#brand-identity-and-design-systems). |
| [`/brand-identity`](skills/brand-identity/SKILL.md) | Compare brand directions and export the selected brand kit. |

### Motion, 3D, art and games

| Command | What it does |
| --- | --- |
| [`/genjutsu`](skills/genjutsu/SKILL.md) | Design interaction motion with the project's existing stack. |
| [`/motion-graphics`](skills/motion-graphics/SKILL.md) | Build timelines and [verify rendered frames by seeking](docs/workflows.md#motion-workflows). |
| [`/open-3d`](skills/open-3d/SKILL.md) | Build procedural browser 3D scenes, check viewports and capture verified video. |
| [`/procedural-drawing`](skills/procedural-drawing/SKILL.md) | Draw CPU-rendered illustrations from a selected style. |
| [`/genart`](skills/genart/SKILL.md) | Create seeded generative art and [check Canvas repeatability locally](skills/genart/canvas.md). SVG verification is manual. |
| [`/sakurai`](skills/sakurai/SKILL.md) | Pointer to Sakurai's game-design guidance and 14 Japanese category references online; upstream text is not bundled without a redistribution grant. |

### Docs and agent instructions

| Command | What it does |
| --- | --- |
| [`/docs-sync`](skills/docs-sync/SKILL.md) | Maintain docs and GitHub issue handoffs from current source. |
| [`/agents-md-generator`](skills/agents-md-generator/SKILL.md) | [Revamp both root instructions, audit, or update scoped rules](docs/workflows.md#repository-instruction-reconciliation). Bare Pi invocation rewrites `AGENTS.md` and `CLAUDE.md`; `audit` is read-only. Claude Code: `/kit:agents-md-generator`; Codex: `$kit:agents-md-generator`. |
| [`/writing-for-agents`](skills/writing-for-agents/SKILL.md) | Improve wording and structure in skills and agent docs. |
| [`/beautify-github-readme`](skills/beautify-github-readme/SKILL.md) | Audit reader paths and publish verified issues; explicit redesign/hero and audit-only requests keep their scope. |

### Run Kit and Orbi

| Command | What it does |
| --- | --- |
| [`/ask-kit`](skills/ask-kit/SKILL.md) | Ask which skill fits. |
| [`/update-kit`](skills/update-kit/SKILL.md) | Refresh dedicated upstream source and rerun the suite installer. |
| [`/orbi`](skills/orbi/SKILL.md) | Inspect or explicitly manage local Orbi deployments. |
| [`/unblock`](skills/unblock/SKILL.md) | Diagnose blocked GitHub work and repair authorized causes without releasing pauses. |

For GitHub Issues and Orbi diagnostics, see [delivery setup](docs/github-native.md).

## Paseo interface

The executor plugin is removed. Paseo remains a host for ordinary Kit agent
sessions. Use GitHub and Orbi diagnostics for delivery status; historical plugin
checks do not qualify the new delivery system.

## Your work queue

GitHub Issues are the only executable backlog. Each issue names its outcome,
scope, exclusions, acceptance, exact verification and governing sources. Native
GitHub dependencies own ordering; epics coordinate larger plans without execution.
Merged PRs, checks, reviews and GitHub history preserve delivery evidence.
Preserve task data, attempts, worktrees and recovery state.

See [Plan Handoff](skills/shared/PLAN-HANDOFF.md). There is no local-main
task-store admission step and no synchronization with `tasks/`.

## Safety before installing

Each host keeps its own approval and permission settings; Kit does not change them.
Read [installation](docs/installation.md) and
[removal and recovery](docs/uninstall.md) first. Give unattended agents no
production credentials, and start with repositories where an automatic local commit is
acceptable.

## Updating

**Full suite:** explicitly invoke `/update-kit` (Claude Code: `/kit:update-kit`;
Codex: `$kit:update-kit`). It keeps the complete
upstream `main` checkout at `${XDG_DATA_HOME:-$HOME/.local/share}/kit/source` and
reruns its installer, even at the same revision. Default scope may bootstrap
Pi-Bolt (never stock Pi) and restart only proven affected active integrations. Unchanged reruns do not restart services.
No-restarts requests are refused before mutation. See [Update Kit safety, preview and recovery](docs/installation.md#update-kit).
Reload the current agent session afterward; installation is not live qualification.

**Pi-Bolt:** update the package with
`pi-bolt update git:github.com/TrebuchetDynamics/kit`. An independently installed
stock Pi can use `pi update git:github.com/TrebuchetDynamics/kit` on the shared store.

**Claude Code and Codex:** update the marketplace and plugin through their CLI. See
[cross-host updates](docs/cross-host.md) for the exact commands.

## What verification proves

| Host | Evidence and limits |
| --- | --- |
| Pi | Earlier isolated installation and resource discovery, plus package/command tests; the current package still needs renewed native/live qualification. |
| Claude Code | Plugin validation and an earlier isolated install are recorded; no live model workflow is demonstrated in that record. |
| Codex | Earlier isolated installation and skill discovery, plus portable-package checks; the current package still needs renewed native/live qualification. |

Package contents have changed since some isolated-install runs. The
[cross-host verification record](docs/cross-host.md#behavior-and-verification) names the
tested versions and gaps; [testing and compatibility](docs/testing.md) covers host-specific checks.
Use GitHub issue/PR evidence and `orbi status`/`orbi doctor` for current delivery.
Legacy fleet diagnostics remain recovery-only. No registration or package test
proves model output quality or Git delivery.

## Project status

The offline evidence is broad and the design is ambitious, but **sustained live
reliability is not yet proven**. An outside assessment (2026-10-21) rated the concept
and potential value highly and proven reliability at 5/10. Its warnings: do not spend
more effort improving the toolset than building products with it, and take
permissive host settings seriously.
The next step is a 30-day evaluation on real repositories with controlled permissions — tasks completed without intervention,
regressions, owner attention, cost per verified task, time to merge and crash recovery.
Measure the new loop through GitHub history and Orbi diagnostics. The
[evaluation requirements](docs/evaluation.md) do not establish that the Orbi pilot
or fleet is qualified.

## Documentation

| Start here | Go deeper |
| --- | --- |
| [Installation and policy opt-out](docs/installation.md) | [Command and configuration reference](docs/reference.md) |
| [Onboarding and first-use checks](docs/onboarding.md) | [Architecture and product scope](docs/project.md) |
| [Commands and workflows](docs/workflows.md) | [Cross-host behavior and verification](docs/cross-host.md) |
| [Skill standard](docs/skill-standard.md) | [Testing and compatibility](docs/testing.md) |
| [Troubleshooting](docs/troubleshooting.md) | [Removal and recovery](docs/uninstall.md) |
| [Dependencies, reproducibility and licensing](docs/dependencies.md) | [Assessment and 30-day evaluation](docs/evaluation.md) |

**Run and inspect:** [GitHub/Orbi delivery](docs/github-native.md) ·
[`tx` tmux sessions](tmux/README.md) · [Changelog](CHANGELOG.md) ·
[Memory and retained data](docs/memory.md) · [Adding skills](docs/contributing.md)

All skills use the [shared writing rules](skills/shared/COMMUNICATION.md): ASD-STE100
plus the target project's glossary. Reports state what changed, what passed and what is
still pending; those instructions are not proof of full ASD-STE100 compliance.

Licensed under the [MIT License](LICENSE). Bundled third-party components keep their own
licenses and attribution; see [licensing details](docs/dependencies.md#licensing).
