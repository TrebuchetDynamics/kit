# Kit

**English** · [Español](README.es.md) · [![Offline CI](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml/badge.svg)](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml)

<a id="a-toolset-of-skills-for-coding-agents"></a>

**Kit gives Pi, Claude Code, Codex and OpenCode 49 skills for working in a repository.**
Review a change, test a page or turn a feature idea into GitHub Issues.
You can use the skills in your session without running [Orbi](#how-it-works).

[Install](#install) · [First use](#first-use-in-your-project) · [Skills](#the-skills) · [Orbi](#orbi-commands) · [Docs](#documentation)

<a id="what-you-need"></a>

## Install

Choose an agent with a configured model. Use its planning command for the [first exercise](#first-use-in-your-project).

| Install for | Planning command |
| --- | --- |
| [Pi](#pi) | `/plan-with-me` |
| [Claude Code](#claude-code) | `/kit:plan-with-me` |
| [Codex](#codex) | `$kit:plan-with-me` |
| [OpenCode](#opencode) | `/plan-with-me` |

> Kit leaves your agent's permissions unchanged. Keep production credentials out of reach.
> Planning can publish issues. If [Orbi](https://github.com/orbi-build/orbi) is active, it can merge eligible changes **without human approval** by default. [Review the safeguards](#safety-before-installing).

Run only the commands for your agent. For multiple tools, see the [suite installer](#everything-at-once-installsh).

### Pi

```sh
pi install git:github.com/TrebuchetDynamics/kit
```

Need Pi? From a Kit checkout, run `./install.sh --only pi-bolt,pi`.
Pi-Bolt is the only Pi harness Kit installs. It shares `~/.pi/agent` settings and packages with Pi.
[Pi setup and recovery](docs/installation.md#pi-harness-bootstrap)

### Claude Code

```sh
claude plugin marketplace add TrebuchetDynamics/kit
claude plugin install kit@kit
```

### Codex

Use a Codex CLI with plugin support.

```sh
codex plugin marketplace add TrebuchetDynamics/kit --ref main
codex plugin add kit@kit-marketplace
```

### OpenCode

From a [persistent Kit checkout](docs/cross-host.md#opencode), install the Kit skills and the two planning commands.

```sh
python3 adapters/opencode/install.py
```

## First use in your project

Start a new session in **your project's repository**. Try this in Pi or OpenCode.
In Claude Code, start with `/kit:plan-with-me`. In Codex, start with `$kit:plan-with-me`.

```text
/plan-with-me questions only: ask one question about caching, then stop
```

Expect one relevant question, **no file changes and no new issues**.
Keep `questions only` for a conversation. The default planning commands publish work to GitHub.
[Try the full exercise](docs/onboarding.md) or [browse the skills](#the-skills).

## Other installation options

<a id="paseo"></a>

**Paseo** · Run your configured Pi, Claude Code or Codex agent in a Paseo workspace.

<a id="hermes-optional"></a>

Kit no longer supports Hermes. [Remove an earlier install](docs/uninstall.md#earlier-hermes-installs).

<a id="everything-at-once-installsh"></a>

<details>
<summary><strong>Full suite with <code>install.sh</code></strong> · Can stash edits and restart Orbi timers turned off outside Kit</summary>

Requires Git and Python 3. Preview the installation first.

```sh
git clone https://github.com/TrebuchetDynamics/kit && cd kit
./install.sh --dry-run
```

- **Checkout.** The installer stashes local changes before pulling. Save the printed recovery command. It leaves the stash in place. Use `--no-pull` to skip both steps.
- **Orbi.** Use `--skip orbi` to leave Orbi alone. On Linux, the installer updates verified deployments to the latest Orbi release and can restart timers turned off outside Kit. Deployments stopped with `/orbi stop` or `/orbi pause` stay off, but a full refresh interrupts running workers. The installer skips the fleet update only when all other deployments are on the latest release and their configured timers are enabled and active.
- **Services.** Changes can restart affected active integrations.

Run `./install.sh --menu` to choose components or `./install.sh` for all eight.
The defaults are Pi-Bolt, Kit for Pi, `tx` for tmux, the Ladybird browser, the Claude Code, Codex and OpenCode integrations, and the Orbi CLI. Missing hosts are skipped.
[Installer details](docs/installation.md#everything-installsh-does)

</details>

<a id="only-tx-tx-installsh"></a>

<details>
<summary><strong>Only the <code>tx</code> tmux launcher</strong> · Replaces existing configuration with backups</summary>

The [standalone installer](tmux/README.md) installs `tx`, completions, tmux configuration and helpers.
It replaces existing `~/.tmux.conf` and helpers after saving `.bak.<timestamp>` backups.
From a checkout, `./install.sh --only tx` preserves existing files.

```sh
curl -fsSL https://raw.githubusercontent.com/TrebuchetDynamics/kit/main/tx-install.sh | sh
```

From a checkout, use `./tx-install.sh` or `./tx-install.sh --verbose` for per-file results.

</details>

## How it works

![Kit plans GitHub Issues. Orbi and Pi implement and test changes, then submit a pull request for independent review and merge checks.](assets/readme/workflow.svg)

1. **Plan.** `/plan-with-me` asks about decisions that need your input. `/plan-for-me` investigates within your scope without an interview.
2. **Publish.** Kit creates each issue with `ai-planning`, an outcome, scope, acceptance criteria and checks. It verifies GitHub's “blocked by” dependencies before adding `ai-ready` last. Orbi skips `owner-task` issues reserved for people.
3. **Deliver with Orbi (optional).** Each deployment polls one repository every few minutes. It takes eligible issues in order of priority (`p0`, then `bug`, then others), oldest first within each group. Pi and your model implement and test each change. Orbi opens a pull request (PR) and merges after independent review and required checks pass.

<a id="your-work-queue"></a>

GitHub Issues are the only backlog. Preserve task data, attempts, worktrees and recovery state when a run fails.
See [plan handoff](skills/shared/PLAN-HANDOFF.md) and [GitHub delivery](docs/github-native.md).

## The skills

Examples below use Pi commands. In Claude Code use `/kit:` and in Codex use `$kit:` in place of the leading slash.

- **Choose a skill.** [`/ask-kit`](skills/ask-kit/SKILL.md) recommends one command and stops.
- **Explore an idea.** [`/grilling`](skills/grilling/SKILL.md) asks questions. [`/grill-with-docs`](skills/grill-with-docs/SKILL.md) also records confirmed decisions.
- **Review local changes.** [`/ponytail-review`](skills/ponytail-review/SKILL.md) checks the diff and its callers.

Invoke a skill directly or through a workflow. Agents can load [`/ladybird`](skills/ladybird/SKILL.md) automatically when they need a rendered page.

**Git safety** · [Read-only requests](skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership) never fetch or sync Git.
Only standalone writable `/plan-with-me` and `/plan-for-me` can [pull once before analysis](skills/shared/PLANNER-FRESHNESS.md#standalone-planner-freshness).
This requires a clean checkout under exclusive control, the intended branch, a verified upstream and a fast-forward with no local-only commits.
Other planning paths and explicit no-pull or no-sync requests skip Git synchronization.

<a id="skills-that-work-in-your-session-no-orbi-needed"></a>

<details>
<summary><strong>Work in your session · interviews, code, Git, research, design and docs</strong></summary>

#### Planning interviews

- [`/grilling`](skills/grilling/SKILL.md) Stress-test an idea in rounds, one recommendation per question.
- [`/grill-with-docs`](skills/grill-with-docs/SKILL.md) Record confirmed decisions in architecture decision records and the glossary.

#### Build and Git in this session

- [`/100x`](skills/100x/SKILL.md) Build and review a prototype with the separately installed 100x CLI (0.1.1).
- [`/goal`](skills/goal/SKILL.md) Track one objective and verify each completion criterion.
- [`/lgtm`](skills/lgtm/SKILL.md) Say yes to the latest recommendation and continue.
- [`/git-commit-push`](skills/git-commit-push/SKILL.md) Commit, sync and push the current branch to its verified upstream. `pull`, `sync` or `merge` only integrate. Explicit `all` includes finished worktrees.
- [`/push`](skills/push/SKILL.md) Commit, merge and push all branches and worktrees to `main`; `/push here` does this checkout only.
- [`/apk-get`](skills/apk-get/SKILL.md) Find the app, build an ARM64 release APK and upload it with `s3upload`.
- [`/playstore-listing`](skills/playstore-listing/SKILL.md) Draft Google Play copy and images in every listing language. Publish listings only on explicit request.
- [`/autonomous-codebase-improver`](skills/autonomous-codebase-improver/SKILL.md) Improve the repository in small, independently reviewed changes.
- [`/split-folder`](skills/split-folder/SKILL.md) Reorganize one folder without changing behavior.

#### Keep it simple (Ponytail)

- [`/ponytail`](skills/ponytail/SKILL.md) Choose a simplicity level for this conversation.
- [`/ponytail-review`](skills/ponytail-review/SKILL.md) Review a change and the code it connects to.
- [`/ponytail-gain`](skills/ponytail-gain/SKILL.md) Show upstream Ponytail benchmark results.
- [`/ponytail-help`](skills/ponytail-help/SKILL.md) Explain the bundled Ponytail commands.

#### Research and the browser

- [`/wigolo`](skills/wigolo/SKILL.md) Search the public web with Wigolo and cite verified sources.
- [`/heurisma`](skills/heurisma/SKILL.md) Test a research claim against sources and counterevidence.
- [`/ladybird`](skills/ladybird/SKILL.md) Read, capture or drive a page with headless Ladybird. `./install.sh` installs the browser.
- [`/responsive-screenshots`](skills/responsive-screenshots/SKILL.md) Capture pages at breakpoints and report overflow.

#### UI design

- [`/forever-components`](skills/forever-components/SKILL.md) Find Forever components and adapt the selected source to your project.
- [`/ui-ux-pro-max`](skills/ui-ux-pro-max/SKILL.md) Search an offline [UI design database](docs/workflows.md#visual-reference-workflows) for palettes, fonts and stack guidance.
- [`/brand-identity`](skills/brand-identity/SKILL.md) Compare brand directions and export the selected brand kit.

#### Motion, 3D, art and games

- [`/genjutsu`](skills/genjutsu/SKILL.md) Design interaction motion with the project's existing stack.
- [`/motion-graphics`](skills/motion-graphics/SKILL.md) Build timelines and [verify rendered frames by seeking](docs/workflows.md#motion-workflows).
- [`/open-3d`](skills/open-3d/SKILL.md) Build procedural browser 3D scenes, check viewports and capture verified video.
- [`/procedural-drawing`](skills/procedural-drawing/SKILL.md) Draw CPU-rendered illustrations from a selected style.
- [`/genart`](skills/genart/SKILL.md) Create seeded generative art and [check Canvas repeatability locally](skills/genart/canvas.md). SVG verification is manual.
- [`/sakurai`](skills/sakurai/SKILL.md) Review a game using Sakurai’s online Japanese references. Redistribution requires permission.

#### Docs and agent instructions

- [`/docs-sync`](skills/docs-sync/SKILL.md) Update docs and reconcile GitHub issues with the source. Use `docs` for documentation only.
- [`/agents-md-generator`](skills/agents-md-generator/SKILL.md) [Rewrite](docs/workflows.md#repository-instruction-reconciliation) both `AGENTS.md` and `CLAUDE.md` by default. Use `audit` for read-only analysis. Claude Code uses `/kit:agents-md-generator` and Codex uses `$kit:agents-md-generator`.
- [`/writing-for-agents`](skills/writing-for-agents/SKILL.md) Improve wording and structure in skills and agent docs.

#### Kit itself

- [`/ask-kit`](skills/ask-kit/SKILL.md) Ask which skill fits.
- [`/update-kit`](skills/update-kit/SKILL.md) Refresh dedicated upstream source and rerun the suite installer.

</details>

<a id="skills-that-publish-issues-for-orbi"></a>

<details>
<summary><strong>Plans and audits · publish GitHub issues by default</strong></summary>

These commands publish eligible work as `ai-ready` for Orbi. Explicit edit, fix or no-write requests keep the limits of each skill.

- [`/plan-with-me`](skills/plan-with-me/SKILL.md) Clarify requirements together and publish issues.
- [`/plan-for-me`](skills/plan-for-me/SKILL.md) Investigate and publish issues without an interview.
- [`/grill-me`](skills/plan-with-me/SKILL.md) Pi alias for challenging a plan. Use `/kit:plan-with-me challenge this plan` in Claude Code or `$kit:plan-with-me challenge this plan` in Codex.
- [`/repomix`](skills/repomix/SKILL.md) Review a repository and publish verified fixes. Use `map`, `scope`, `impact` or `report` for local analysis.
- [`/bug-harvest`](skills/bug-harvest/SKILL.md) Verify suspected bugs one at a time.
- [`/state-machine`](skills/state-machine/SKILL.md) Find unsafe transitions. Use `/skill:state-machine` in Pi. [Other hosts](docs/workflows.md#state-machine)
- [`/test-optimizer`](skills/test-optimizer/SKILL.md) Identify redundant tests that add no protection.
- [`/unused-code`](skills/unused-code/SKILL.md) Publish cleanup issues for proven unreachable code. Deletion requires an explicit request.
- [`/improve-codebase-architecture`](skills/improve-codebase-architecture/SKILL.md) Identify weak module boundaries and verify requested fixes.
- [`/ponytail-audit`](skills/ponytail-audit/SKILL.md) Audit a repository or folder.
- [`/ponytail-debt`](skills/ponytail-debt/SKILL.md) Check whether shortcuts need attention. Use `no-write` for a report only.
- [`/impeccable`](skills/impeccable/SKILL.md) [Publish detailed UI issues](docs/workflows.md#ui-findings) for any UI request; `apply` authorizes the edit. Default for general UI work. Try `/impeccable review the checkout flow on mobile`.
- [`/game-review`](skills/game-review/SKILL.md) Review gameplay and controls with playtest checks. Use `report only` to avoid publishing.
- [`/beautify-github-readme`](skills/beautify-github-readme/SKILL.md) Audit the README. Request edits explicitly or use `audit only` to skip publication.
- [`/autoresearch`](skills/autoresearch/SKILL.md) Run experiments and publish actionable findings. Use `read-only` for inline results.

</details>

<a id="orbi-deliver-and-recover"></a>

<details>
<summary><strong>Manage Orbi and recover stalled work</strong></summary>

- [`/orbi`](skills/orbi/SKILL.md) Inspect deployments or manage them explicitly. `/orbi now` works through ready issues in this session.
- [`/unblock`](skills/unblock/SKILL.md) Resolve delegated decisions, repair stalled PRs and merge eligible ones. Use `/unblock read-only` to inspect only.

</details>

## Orbi commands

Automatic delivery requires Linux with systemd, an authenticated GitHub CLI (`gh`), `uv` and a model provider for Pi. Each task uses model tokens. macOS supports read-only commands except Linux journal events.

Check status with `/orbi` in Pi, `/kit:orbi` in Claude Code or `$kit:orbi` in Codex.
Read the [deployment guide](docs/github-native.md) before running `/orbi setup`, which starts delivery.

<details>
<summary><strong>Orbi commands and recovery options</strong></summary>

| Command | What it does |
| --- | --- |
| `/orbi` or `/orbi status` | Shows each deployment's slots, current issue and queue. Changes nothing. |
| `/orbi explain 47` or `/orbi history 47` | Shows why Orbi can claim or resume an issue, or lists its recorded attempts. |
| `/orbi config` or `/orbi health` | Shows effective settings and their sources, or checks prerequisites and deployment health. |
| `/orbi workers` or `/orbi events` | Shows local worker slots or recent Linux journal events. |
| `/orbi insights --dry-run` | Counts cached judgments without running a model or writing to the cache. |
| `/orbi setup` | Prepares a deployment for this repository and starts it. |
| `/orbi update` | Updates the deployment to the newest Orbi release and starts it. |
| `/orbi pause` | Turns off scheduling for this deployment and lets workers finish without waiting. A worker already starting can take one issue. |
| `/orbi resume` | Turns scheduling back on without interrupting workers or updating the engine. |
| `/orbi stop` | Stops scheduling and running workers. |
| `/orbi now` | This session works through the ready issues one by one, and hands each PR to Orbi for review and merge. When none is ready, it unblocks held issues and repairs stalled Orbi PRs. Use `--max N` to cap work, `#N` for one issue or `fix #P` for one PR. Add `--dry-run` to preview or use `/orbi now help` for options. |
| `/orbi help` | Lists every action and its limits. Changes nothing. |

Every action, flag and recovery path is in [using Orbi](docs/github-native.md#using-orbi)
and the [lifecycle reference](skills/orbi/references/lifecycle.md).

</details>

<a id="paseo-interface"></a>

## Safety before installing

- **Orbi merges automatically** after required CI and independent AI review. To require [human approval](docs/github-native.md#human-acceptance-is-a-separate-gate), set `human_review_gate = true` before activation.
  Keep branch protection and required CI on.
- **Start small.** Try Orbi first on a repository where a bad merge costs little.
- **Give agents no production credentials.** An agent can use any credential it
  can read.
- **Check your agent’s permissions.** Each host keeps its own approval settings.

Read [installation](docs/installation.md) and [removal and recovery](docs/uninstall.md).

## Updating

- **Full suite** · `/update-kit` (Claude Code: `/kit:update-kit`; Codex:
  `$kit:update-kit`), or run `./install.sh` again from your checkout. See
  [update safety](docs/installation.md#update-kit).
- **Pi-Bolt or Pi** · `pi-bolt update git:github.com/TrebuchetDynamics/kit`, or
  `pi update git:github.com/TrebuchetDynamics/kit`.
- **Claude Code, Codex and OpenCode** · See [cross-host updates](docs/cross-host.md).

Full updates can restart services. Use `/update-kit --skip orbi` to exclude Orbi. Start a new session after updating.

## Project status

**Sustained reliability remains unproven.** The [30-day evaluation plan](docs/evaluation.md) measures unattended completion, regressions, owner time, cost per task and time to merge.

<a id="what-verification-proves"></a>

Offline tests cover packaging and behavior. Model output needs separate evaluation.
The [verification record](docs/cross-host.md#behavior-and-verification) lists isolated installation checks, versions and gaps.

## Documentation

| Start here | Go deeper |
| --- | --- |
| [Installation](docs/installation.md) | [Command and configuration reference](docs/reference.md) |
| [Onboarding](docs/onboarding.md) | [Architecture and scope](docs/project.md) |
| [Commands and workflows](docs/workflows.md) | [Cross-host behavior](docs/cross-host.md) |
| [GitHub/Orbi delivery](docs/github-native.md) | [Testing](docs/testing.md) |
| [Troubleshooting](docs/troubleshooting.md) | [Removal and recovery](docs/uninstall.md) |
| [Glossary](docs/GLOSSARY.md) | [Dependencies and licensing](docs/dependencies.md) |

[`tx` tmux sessions](tmux/README.md) · [Changelog](CHANGELOG.md) ·
[Retained data](docs/memory.md) · [Adding skills](docs/contributing.md) ·
[Skill standard](docs/skill-standard.md)

Skills write in [ASD-STE100 Simplified Technical English](skills/shared/COMMUNICATION.md)
plus your project's glossary.

Licensed under the [MIT License](LICENSE). Bundled third-party components keep their
own licenses; see [licensing](docs/dependencies.md#licensing).
