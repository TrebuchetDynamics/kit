# Kit

**English** · [Español](README.es.md)

[![Offline CI](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml/badge.svg)](https://github.com/TrebuchetDynamics/kit/actions/workflows/test.yml)

<a id="a-toolset-of-skills-for-coding-agents"></a>

**Kit is a set of 49 skills for coding agents.** It works in **Pi**, **Claude Code**
and **Codex**. You type a command, such as `/plan-with-me`, and the agent follows that
skill's steps and limits.

Most skills do their work in your session: they review code, write docs, test pages in
a headless browser, design UI and more. The planning and audit skills turn an idea or a
finding into complete **GitHub Issues**, each with an outcome, scope, acceptance
criteria and checks.

**[Orbi](https://github.com/orbi-build/orbi)** is a separate, optional project that
delivers those issues. It runs on your Linux machine and checks GitHub every few
minutes. It picks eligible `ai-ready` issues in priority order (`p0`, then `bug`,
then the rest), oldest first within each group. It uses Pi and your model to write and test
the code, and opens a PR. A separate review run checks the PR, and Orbi merges it when CI
passes. **By default, no human approves the merge.** Read
[safety](#safety-before-installing) before you let Orbi work on a repository.

![Kit plans GitHub Issues; Orbi and Pi implement, test, open a PR, review and merge](assets/readme/workflow.svg)

[Install](#install) · [First use](#first-use-in-your-project) ·
[How it works](#how-it-works) · [Skills](#the-skills) · [Orbi](#orbi-commands) ·
[Safety](#safety-before-installing) · [Docs](#documentation)

## What you need

- **For the skills:** one of [Pi](#pi), [Claude Code](#claude-code) or [Codex](#codex),
  with a model already set up. [OpenCode](#opencode) gets the two planning commands.
- **For `install.sh`:** Git and Python 3.
- **For Orbi:** Linux with systemd, the GitHub CLI (`gh`) logged in, `uv`, and a model
  provider that Pi can use. Each Orbi task costs model tokens. macOS supports read-only Orbi
  commands except Linux journal events.

## Install

Install Kit into the agent you use. Then start a new session so the agent finds the skills.

### Pi

If you installed Pi yourself:

```sh
pi install git:github.com/TrebuchetDynamics/kit
```

Pi-Bolt is the only Pi harness Kit installs. Pi-Bolt is a native build of Pi that
reads the same `~/.pi/agent` settings and packages, so one Kit install serves both.
From a Kit checkout, `./install.sh --only pi-bolt,pi` installs Pi-Bolt and then Kit.
See [Pi setup and recovery](docs/installation.md#pi-harness-bootstrap).

### Claude Code

```sh
claude plugin marketplace add TrebuchetDynamics/kit
claude plugin install kit@kit
```

### Codex

Requires a Codex CLI with plugin support:

```sh
codex plugin marketplace add TrebuchetDynamics/kit --ref main
codex plugin add kit@kit-marketplace
```

### OpenCode

From a Kit checkout, run `python3 adapters/opencode/install.py` once. See
[OpenCode setup](docs/cross-host.md#opencode).

### Paseo

Install Kit in Pi, Claude Code or Codex as above, then run that agent in a Paseo
workspace.

<a id="hermes-optional"></a>

Kit no longer supports Hermes. To remove an earlier Hermes install, see
[removal](docs/uninstall.md#earlier-hermes-installs).

### Everything at once: `install.sh`

```sh
git clone https://github.com/TrebuchetDynamics/kit && cd kit
./install.sh --dry-run    # show what it would do
./install.sh              # install everything available
./install.sh --menu       # choose components
```

By default, `install.sh` installs or updates seven components: Pi-Bolt, the Kit Pi
package, `tx` (a tmux launcher), Ladybird (a headless browser), the Claude Code and
Codex plugins, and the Orbi CLI. A missing host is skipped. Know these two effects
before the first run:

- **It pulls this checkout first.** It saves your uncommitted changes in a Git stash
  and prints the command to get them back. It never drops the stash. Use `--no-pull`
  to skip this.
- **It updates your Orbi deployments.** On Linux it updates each Orbi deployment to
  the newest release and starts its scheduling again, even if its timers were
  paused. A deployment you stopped with `/orbi stop` stays stopped, and if every
  deployment is already current, it changes nothing. Use `--skip orbi` to
  leave Orbi alone.

See [everything `install.sh` does](docs/installation.md#everything-installsh-does).

### Only `tx`: `tx-install.sh`

To install just the [`tx` tmux launcher](tmux/README.md), its completions, tmux
config and helpers, without a checkout:

```sh
curl -fsSL https://raw.githubusercontent.com/TrebuchetDynamics/kit/main/tx-install.sh | sh
```

From a checkout, run `./tx-install.sh`. It replaces an existing `~/.tmux.conf` and
helpers and keeps `.bak.<timestamp>` backups; `./install.sh --only tx` keeps them.
Run `./tx-install.sh --verbose` to see the result for each file.

## First use in your project

Open **your project**, not this checkout, and ask one planning question:

```text
/plan-with-me questions only: help me clarify a caching improvement; ask one question, then stop
```

In Claude Code type `/kit:plan-with-me`, and in Codex `$kit:plan-with-me`. You should
get one relevant question and no file changes. Not sure which skill fits? Ask
`/ask-kit`. Then try the [full onboarding exercise](docs/onboarding.md).

## How it works

1. **Plan.** `/plan-with-me` asks you what you want. `/plan-for-me` investigates and
   decides for you, inside the scope you accept. Both publish GitHub Issues.
2. **Publish.** Each issue is first created as `ai-planning`. Kit links the
   dependencies (GitHub's native "blocked by"), checks the issue, then adds `ai-ready`
   last. Work only a person can do gets `owner-task` and is never dispatched.
3. **Deliver.** Orbi takes `ai-ready` issues one by one: implement, test, PR, review,
   merge. One Orbi deployment serves one repository. To work the queue in your own
   session as well, use `/orbi now`: it takes the ready issues one at a time.
4. **Watch.** GitHub Issues and PRs are the record. `/orbi status` shows what each
   deployment is doing.
5. **Recover.** `/unblock` decides delegated questions, fixes stalled PRs and
   merges eligible PRs. Use `/unblock read-only` to inspect without changes.

<a id="your-work-queue"></a>

GitHub Issues are the only backlog. Kit and Orbi keep no other task list.
Preserve task data, attempts, worktrees and recovery state: Kit never deletes them
to clear a failure. See [plan handoff](skills/shared/PLAN-HANDOFF.md) and
[GitHub-native delivery](docs/github-native.md).

## The skills

You run a skill by typing its command, or a workflow hands off to it. The one
exception is [`/ladybird`](skills/ladybird/SKILL.md): agents load it on their own when a task needs a
rendered page. Each skill states its own boundaries and what "done" means. Not sure
which one fits? Ask [`/ask-kit`](skills/ask-kit/SKILL.md).

All skills use the [mode-aware freshness contract](skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership).
Read-only requests, including the questions-only example above, never fetch or sync Git.
Only standalone writable invocations of **Plan With Me** and **Plan For Me** may
fetch and advance the local branch with a single
[fast-forward-only pull before code analysis](skills/shared/COMMON-CONTRACT.md#standalone-planner-freshness).
This requires a clean, exclusively held checkout on the intended branch, a verified
configured upstream, and no local-only commits. Explicit no-pull or no-sync requests
and all other planning paths never fetch or sync Git.

### Orbi: deliver and recover

Run and repair the Orbi deployments on this machine, or work Orbi's queue from this
session.

| Command | What it does |
| --- | --- |
| [`/orbi`](skills/orbi/SKILL.md) | Inspect or explicitly manage local Orbi deployments. `/orbi now` works the ready queue from this session and hands each PR to Orbi. |
| [`/unblock`](skills/unblock/SKILL.md) | Resolve issue decisions, fix PRs and merge eligible PRs within ownership and review rules. |

For GitHub Issues and Orbi diagnostics, see [delivery setup](docs/github-native.md).

### Skills that publish issues for Orbi

By default these skills publish complete GitHub Issues labeled `ai-ready`; Orbi, or
`/orbi now` in your session, delivers them. Explicit edit, fix or no-write requests
keep the scope each skill describes.

| Command | What it does |
| --- | --- |
| [`/plan-with-me`](skills/plan-with-me/SKILL.md) | Clarify intent together, then publish complete GitHub Issues. |
| [`/plan-for-me`](skills/plan-for-me/SKILL.md) | Investigate and publish complete GitHub Issues without an interview. |
| [`/grill-me`](skills/plan-with-me/SKILL.md) | Challenge an existing plan. Pi keeps this alias for compatibility. In Claude Code, use `/kit:plan-with-me challenge this plan`. In Codex, use `$kit:plan-with-me challenge this plan`. |
| [`/repomix`](skills/repomix/SKILL.md) | Map architecture, pack a path, trace callers or review the repo. The default publishes verified fixes as GitHub issues. |
| [`/bug-harvest`](skills/bug-harvest/SKILL.md) | Hunt evidence-backed defects, one candidate at a time. |
| [`/state-machine`](skills/state-machine/SKILL.md) | Map unsafe transitions and publish warranted issues. Pi: `/skill:state-machine`; see [other hosts and usage](docs/workflows.md#state-machine). |
| [`/test-optimizer`](skills/test-optimizer/SKILL.md) | Publish justified suite reductions as GitHub issues. |
| [`/unused-code`](skills/unused-code/SKILL.md) | Remove code whose unreachability is proven. |
| [`/improve-codebase-architecture`](skills/improve-codebase-architecture/SKILL.md) | Expose waste and bugs; verify explicitly requested fixes. |
| [`/ponytail-audit`](skills/ponytail-audit/SKILL.md) | Audit a repository or folder. |
| [`/ponytail-debt`](skills/ponytail-debt/SKILL.md) | Check revisit triggers and publish eligible shortcut-debt issues; explicit no-write reports only. |
| [`/impeccable`](skills/impeccable/SKILL.md) | [Publish actionable UI findings](docs/workflows.md#ui-findings) as scoped GitHub issues; explicit design/edit requests keep their playbooks. The default for unnamed UI work. Try `/impeccable review the checkout flow on mobile`. |
| [`/game-review`](skills/game-review/SKILL.md) | Review the core loop, feel and first minutes. Publish actionable findings as GitHub issues for Orbi with playtest checks. Use `report only` for an inline review without writes. |
| [`/beautify-github-readme`](skills/beautify-github-readme/SKILL.md) | Audit reader paths and publish verified issues; explicit redesign/hero and audit-only requests keep their scope. |

### Skills that work in your session (no Orbi needed)

These skills do their work in the current session. They need no Orbi deployment.

#### Planning interviews

| Command | What it does |
| --- | --- |
| [`/grilling`](skills/grilling/SKILL.md) | Stress-test an idea in rounds, one recommendation per question. |
| [`/grill-with-docs`](skills/grill-with-docs/SKILL.md) | The same interview, recording what it settles as ADRs and glossary terms. |

#### Build and Git in this session

| Command | What it does |
| --- | --- |
| [`/100x`](skills/100x/SKILL.md) | Build and review a prototype in this session with the separately installed 100x CLI (0.1.1). |
| [`/goal`](skills/goal/SKILL.md) | Keep one objective alive until evidence proves it done. |
| [`/lgtm`](skills/lgtm/SKILL.md) | Say yes to the latest recommendation and continue. |
| [`/git-commit-push`](skills/git-commit-push/SKILL.md) | Commit the current branch, sync and push its verified upstream. `pull`/`sync`/`merge` only integrates, and explicit `all` sweeps finished worktrees. |
| [`/push`](skills/push/SKILL.md) | Save eligible changes in the invoking checkout only, pull verified `main` and deliver to `main`. |
| [`/apk-get`](skills/apk-get/SKILL.md) | Find the app, build an ARM64 release APK and upload it with `s3upload`. |
| [`/playstore-listing`](skills/playstore-listing/SKILL.md) | Draft Google Play copy and images in every listing language. Publish listings only on explicit request. |
| [`/autonomous-codebase-improver`](skills/autonomous-codebase-improver/SKILL.md) | Work several improvement lanes in one campaign. |
| [`/split-folder`](skills/split-folder/SKILL.md) | Reorganize one folder without changing behavior. |

#### Keep it simple (Ponytail)

| Command | What it does |
| --- | --- |
| [`/ponytail`](skills/ponytail/SKILL.md) | Choose a simplicity level. |
| [`/ponytail-review`](skills/ponytail-review/SKILL.md) | Review a change and the code it connects to. |
| [`/ponytail-gain`](skills/ponytail-gain/SKILL.md) | Show upstream Ponytail benchmark results. |
| [`/ponytail-help`](skills/ponytail-help/SKILL.md) | Explain the bundled Ponytail commands. |

#### Research and the browser

| Command | What it does |
| --- | --- |
| [`/autoresearch`](skills/autoresearch/SKILL.md) | Bounded research or a measured experiment loop. |
| [`/wigolo`](skills/wigolo/SKILL.md) | Search the public web with Wigolo and cite verified sources. |
| [`/heurisma`](skills/heurisma/SKILL.md) | Research a question with the scientific method: falsifiable hypotheses, reproducible analysis, a Reviewer #2 gate and a working-paper report. |
| [`/ladybird`](skills/ladybird/SKILL.md) | Read, capture or drive a page with headless Ladybird. `./install.sh` installs the browser. |
| [`/responsive-screenshots`](skills/responsive-screenshots/SKILL.md) | Capture pages at breakpoints and report overflow. |

#### UI design

| Command | What it does |
| --- | --- |
| [`/forever-components`](skills/forever-components/SKILL.md) | Explicitly shortlist Forever components and adapt selected pinned sources to your project's design constraints. |
| [`/ui-ux-pro-max`](skills/ui-ux-pro-max/SKILL.md) | Design systems and tokens: search an offline UI/UX database for styles, palettes, fonts and stack guidance. See [visual reference workflows](docs/workflows.md#visual-reference-workflows). |
| [`/brand-identity`](skills/brand-identity/SKILL.md) | Compare brand directions and export the selected brand kit. |

#### Motion, 3D, art and games

| Command | What it does |
| --- | --- |
| [`/genjutsu`](skills/genjutsu/SKILL.md) | Design interaction motion with the project's existing stack. |
| [`/motion-graphics`](skills/motion-graphics/SKILL.md) | Build timelines and [verify rendered frames by seeking](docs/workflows.md#motion-workflows). |
| [`/open-3d`](skills/open-3d/SKILL.md) | Build procedural browser 3D scenes, check viewports and capture verified video. |
| [`/procedural-drawing`](skills/procedural-drawing/SKILL.md) | Draw CPU-rendered illustrations from a selected style. |
| [`/genart`](skills/genart/SKILL.md) | Create seeded generative art and [check Canvas repeatability locally](skills/genart/canvas.md). SVG verification is manual. |
| [`/sakurai`](skills/sakurai/SKILL.md) | Reviews a game with Sakurai's guidance: maps the symptom to the right Japanese category references online and gives prioritized findings with evidence; upstream text is not bundled without a redistribution grant. |

#### Docs and agent instructions

| Command | What it does |
| --- | --- |
| [`/docs-sync`](skills/docs-sync/SKILL.md) | Maintain docs and GitHub issue handoffs from current source. |
| [`/agents-md-generator`](skills/agents-md-generator/SKILL.md) | [Revamp both root instructions, audit, or update scoped rules](docs/workflows.md#repository-instruction-reconciliation). Bare Pi invocation rewrites `AGENTS.md` and `CLAUDE.md`; `audit` is read-only. Claude Code: `/kit:agents-md-generator`; Codex: `$kit:agents-md-generator`. |
| [`/writing-for-agents`](skills/writing-for-agents/SKILL.md) | Improve wording and structure in skills and agent docs. |

#### Kit itself

| Command | What it does |
| --- | --- |
| [`/ask-kit`](skills/ask-kit/SKILL.md) | Ask which skill fits. |
| [`/update-kit`](skills/update-kit/SKILL.md) | Refresh dedicated upstream source and rerun the suite installer. |

## Orbi commands

Use `/orbi` in Pi, `/kit:orbi` in Claude Code or `$kit:orbi` in Codex.

| Command | What it does |
| --- | --- |
| `/orbi` or `/orbi status` | Shows each deployment's slots, current issue and queue. Changes nothing. |
| `/orbi explain 47` or `/orbi history 47` | Shows why Orbi can claim or resume an issue, or lists its recorded attempts. |
| `/orbi config` or `/orbi health` | Shows effective settings and their sources, or checks prerequisites and deployment health. |
| `/orbi workers` or `/orbi events` | Shows local worker slots or recent Linux journal events. |
| `/orbi insights --dry-run` | Counts cached judgments without running a model or writing to the cache. |
| `/orbi setup` | Prepares a deployment for this repository and starts it. |
| `/orbi update` | Updates the deployment to the newest Orbi release and starts it. |
| `/orbi stop` | Stops scheduling and running workers. |
| `/orbi now` | This session works through the ready issues one by one, and hands each PR to Orbi for review and merge. When none is ready, it unblocks held issues and repairs stalled Orbi PRs. Use `--max N` to cap work, `#N` for one issue or `fix #P` for one PR. Add `--dry-run` to preview or use `/orbi now help` for options. |
| `/orbi help` | Lists every action and its limits. Changes nothing. |

Every action, flag and recovery path is in [using Orbi](docs/github-native.md#using-orbi)
and the [lifecycle reference](skills/orbi/references/lifecycle.md).

<a id="paseo-interface"></a>

## Safety before installing

- **Orbi merges without a person by default.** Required CI and an independent AI
  review still apply, but no human approves the merge. To require one, set
  `human_review_gate = true`; see [human acceptance](docs/github-native.md#human-acceptance-is-a-separate-gate).
  Keep branch protection and required CI on.
- **Start small.** Try Orbi first on a repository where a bad merge costs little.
- **Give agents no production credentials.** An agent can use any credential it
  can read.
- **Kit does not change your agent's permissions.** Each host keeps its own approval
  settings.

Read [installation](docs/installation.md) and [removal and recovery](docs/uninstall.md).

## Updating

- **Everything:** `/update-kit` (Claude Code: `/kit:update-kit`; Codex:
  `$kit:update-kit`), or run `./install.sh` again from your checkout. See
  [update safety](docs/installation.md#update-kit).
- **Pi-Bolt or Pi:** `pi-bolt update git:github.com/TrebuchetDynamics/kit`, or
  `pi update git:github.com/TrebuchetDynamics/kit`.
- **Claude Code and Codex:** see [cross-host updates](docs/cross-host.md).

Start a new agent session after an update.

## Project status

Kit and Orbi run daily on real repositories, and the offline test suite is large.
But **sustained reliability is not yet proven**. An outside review (2026-10-21) rated
the idea highly and its proven reliability at 5/10. The next step is a 30-day
[evaluation](docs/evaluation.md) on real repositories: tasks done without help,
regressions, owner time, cost per task and time to merge.

<a id="what-verification-proves"></a>

Tests prove packaging and behavior offline, not the quality of model output. Each host
install was last checked in an isolated home; see the
[verification record](docs/cross-host.md#behavior-and-verification) for versions and gaps.

## Documentation

| Start here | Go deeper |
| --- | --- |
| [Installation](docs/installation.md) | [Command and configuration reference](docs/reference.md) |
| [Onboarding](docs/onboarding.md) | [Architecture and scope](docs/project.md) |
| [Commands and workflows](docs/workflows.md) | [Cross-host behavior](docs/cross-host.md) |
| [GitHub/Orbi delivery](docs/github-native.md) | [Testing](docs/testing.md) |
| [Troubleshooting](docs/troubleshooting.md) | [Removal and recovery](docs/uninstall.md) |
| [Glossary](docs/GLOSSARY.md) | [Dependencies and licensing](docs/dependencies.md) |

Also: [`tx` tmux sessions](tmux/README.md) · [Changelog](CHANGELOG.md) ·
[Retained data](docs/memory.md) · [Adding skills](docs/contributing.md) ·
[Skill standard](docs/skill-standard.md)

Skills write in [ASD-STE100 Simplified Technical English](skills/shared/COMMUNICATION.md)
plus your project's glossary.

Licensed under the [MIT License](LICENSE). Bundled third-party components keep their
own licenses; see [licensing](docs/dependencies.md#licensing).
