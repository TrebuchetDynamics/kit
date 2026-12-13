---
name: ask-kit
description: "Recommend one Kit command and its next step."
license: MIT
---

# Ask Kit

Apply the [Ponytail method](../shared/PONYTAIL.md) within scope and the
[communication rules](../shared/COMMUNICATION.md) to user-facing text.

## Choose one command

1. Match the requested outcome, including limits on writes and publication.
   Read the candidate's `SKILL.md` before describing it or recommending a skipped step.
2. When two fit, compare their boundaries. Choose the one whose default effects
   fit the request. Include any required qualifier in the command itself, such
   as `/unblock read-only` for inspection or `/orbi status` for deployment state.
3. Give the host's command spelling, its next step and any default write or
   publication. If no command fits, say so or name the missing owner decision.
   A recommendation never starts the workflow.

## Main flow: idea to delivered work

| Situation | Skill |
| --- | --- |
| Test an idea or plan through questions only | `/grilling` |
| Record settled decisions as ADRs and glossary terms | `/grill-with-docs` |
| Challenge a plan and publish issues | `/plan-with-me` in challenge mode (`/grill-me` on Pi) |
| Resolve open decisions together and publish issues | `/plan-with-me` |
| Research and publish GitHub issues without an interview | `/plan-for-me` |
| Accept the latest recommendation or answer round and continue | `/lgtm` |
| Improve several areas in reviewed steps | `/autonomous-codebase-improver` |
| Commit, sync and push the current branch to its upstream | `/git-commit-push` |
| Deliver only this checkout to `main` | `/push` |
| Integrate eligible completed work across checkouts | `/git-commit-push all` |

## On-ramps

| Situation | Skill |
| --- | --- |
| Build a prototype in this session with the preinstalled 100x CLI | `/100x` |
| Map lifecycle rules and publish warranted unsafe-transition issues | `/state-machine` (Pi: `/skill:state-machine`) |
| Verify reported bugs and publish warranted issues | `/bug-harvest` |
| Publish issues for tests that add no protection | `/test-optimizer` |
| Verify suspected dead code and publish cleanup issues | `/unused-code` |
| One folder needs splitting without behavior change | `/split-folder` |
| Diagnose weak module boundaries and publish issues | `/improve-codebase-architecture` |
| One objective needs many turns and an evidence audit | `/goal` |
| Inspect a stalled Orbi PR without repairs | `/unblock read-only` |
| Recover blocked GitHub work within the existing ownership rules | `/unblock` |
| Inspect the deployment without changing it | `/orbi status` |
| Manage one Orbi deployment with an explicit lifecycle action | `/orbi` |
| Deliver ready issues from this session, the way Orbi would | `/orbi now` |
| Fix a stalled Orbi PR (red checks, conflict, `ai-fix-needed`) from this session | `/orbi now fix #P` |
| Explicitly refresh upstream Kit source and rerun the suite installer | `/update-kit` |
| Reconcile documents and issues against source evidence | `/docs-sync` |
| Run a new experiment and publish findings (add `read-only` for inline research) | `/autoresearch` |
| A research question needs a falsifiable, sourced study | `/heurisma` |
| One engineering method is missing (TDD, review, debugging) | Read [engineering](../engineering/REFERENCE.md) directly; no command |
| Build, verify and upload an ARM64 release APK | `/apk-get` |

## Design and writing

| Situation | Skill |
| --- | --- |
| Unnamed UI work: interface design, polish, frontend audit or UI audit published as GitHub issues for Orbi | `/impeccable` |
| Explicit request to find or adapt a component from the Forever catalog | `/forever-components` |
| Procedural browser 3D, exploded views, scroll films or scene capture | `/open-3d` |
| Study a supplied reference image or critique UI | `/impeccable` (add `read-only` for inline findings without writes) |
| Design motion for interactions in an interface | `/genjutsu` |
| Build timeline graphics and verify frames by seeking | `/motion-graphics` |
| Compare brand directions and export the selected identity | `/brand-identity` |
| Measure a live site's design tokens | No dedicated Kit skill |
| Design-system or token work: search a UI/UX database for styles, palettes, fonts and stack guidance | `/ui-ux-pro-max` |
| Draw an illustration in a CPU-rendered style | `/procedural-drawing` |
| Create or verify a seeded browser sketch | `/genart` |
| Game-design review with Sakurai's guidance (Japanese references online, pointer-only) | `/sakurai` |
| Game-design review: core loop, feel, difficulty, first minutes | `/game-review` |
| A game feels slow, floaty or weak on hit; too hard or unfair; players quit early | `/game-review` |
| Publish README audit findings or explicitly request README and SVG edits | `/beautify-github-readme` |
| Responsive captures at chosen breakpoints | `/responsive-screenshots` |
| Page text, layout, a screenshot or a WebDriver session in a real browser | `/ladybird` |
| Revamp root instructions, audit their evidence, or reconcile scoped rules | `/agents-md-generator` |
| Wording and structure for a skill or agent document | `/writing-for-agents` |
| Orientation in code before reading many files | `/graphify` |

## Ponytail and progress

| Situation | Skill |
| --- | --- |
| Inspect or change the simplicity level | `/ponytail` |
| Review one change and its callers | `/ponytail-review` |
| Audit a repository or folder and publish issues | `/ponytail-audit` |
| Publish issues for shortcuts whose triggers now apply | `/ponytail-debt` |
| Show existing upstream benchmark results | `/ponytail-gain` |
| Compare Ponytail commands and levels | `/ponytail-help` |
| What is open, done or next | Read GitHub Issues/PRs and existing read-only Orbi status |

## Boundaries

- Orientation only. Use GitHub issues, PRs and read-only Orbi status for live progress.
- The chosen workflow owns review, publication and delivery gates. This map runs
  only when invoked.

**Done when:** the answer names one command, its next step and any write
effects, or explains why no command fits or which owner decision is missing.
