---
name: ask-kit
description: "Recommend one Kit command and its next step."
license: MIT
---

# Ask Kit

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).

## Choose one command

1. Match the outcome and the user's limits. Open the linked situation to check
   the workflow's first step, default effects and stop condition. If two fit,
   compare their boundaries. Leave unrelated workflows unloaded.
2. Keep restrictions in the recommendation. For example, `/unblock read-only`
   inspects a stalled PR. Bare `/unblock` can repair it. If the workflow is
   unavailable, report the missing link or host support instead of guessing.
3. Give one command in the host's spelling, its next step and any writes or
   publication. If none fits, explain the gap or name the missing decision.
   Stop at the recommendation.

## Main flow: idea to delivered work

| Situation | Skill |
| --- | --- |
| [Test an idea or plan through questions only](../grilling/SKILL.md) | `/grilling` |
| [Record settled decisions as ADRs and glossary terms](../grill-with-docs/SKILL.md) | `/grill-with-docs` |
| [Challenge a plan and publish issues](../plan-with-me/SKILL.md) | `/plan-with-me` in challenge mode ([`/grill-me`](../grill-me/SKILL.md) on Pi) |
| [Resolve open decisions together and publish issues](../plan-with-me/SKILL.md) | `/plan-with-me` |
| [Research and publish GitHub issues without an interview](../plan-for-me/SKILL.md) | `/plan-for-me` |
| [Accept the latest recommendation or answer round and continue](../lgtm/SKILL.md) | `/lgtm` |
| [Improve several areas in reviewed steps](../autonomous-codebase-improver/SKILL.md) | `/autonomous-codebase-improver` |
| [Commit, sync and push the current branch to its upstream](../git-commit-push/SKILL.md) | `/git-commit-push` |
| [Commit, merge and push all branches and worktrees to `main`](../push/SKILL.md) | `/push` |
| [Deliver only this checkout to `main`](../push/SKILL.md) | `/push here` |
| [Integrate eligible completed work across checkouts](../git-commit-push/SKILL.md) | `/git-commit-push all` |

## On-ramps

| Situation | Skill |
| --- | --- |
| [Build a prototype in this session with the preinstalled 100x CLI](../100x/SKILL.md) | `/100x` |
| [Map lifecycle rules and publish warranted unsafe-transition issues](../state-machine/SKILL.md) | `/state-machine` (Pi: `/skill:state-machine`) |
| [Map repository architecture with compressed context](../repomix/SKILL.md) | `/repomix map` |
| [Pack one file or directory](../repomix/SKILL.md) | `/repomix scope <path>` |
| [Trace callers or assess the impact of a symbol](../repomix/SKILL.md) | `/repomix impact <symbol>` |
| [Review a repository without publishing](../repomix/SKILL.md) | `/repomix report` |
| [Pack a repository and publish high-impact fixes](../repomix/SKILL.md) | `/repomix` |
| [Verify reported bugs and publish warranted issues](../bug-harvest/SKILL.md) | `/bug-harvest` |
| [Publish issues for tests that add no protection](../test-optimizer/SKILL.md) | `/test-optimizer` |
| [Verify suspected dead code and publish cleanup issues](../unused-code/SKILL.md) | `/unused-code` |
| [One folder needs splitting without behavior change](../split-folder/SKILL.md) | `/split-folder` |
| [Diagnose weak module boundaries and publish issues](../improve-codebase-architecture/SKILL.md) | `/improve-codebase-architecture` |
| [One objective needs many turns and an evidence audit](../goal/SKILL.md) | `/goal` |
| [Inspect a stalled Orbi PR without repairs](../unblock/SKILL.md) | `/unblock read-only` |
| [Recover blocked GitHub work within the existing ownership rules](../unblock/SKILL.md) | `/unblock` |
| [Inspect the deployment without changing it](../orbi/SKILL.md) | `/orbi status` (also `/orbi`) |
| [Set up and activate one Orbi deployment after checks](../orbi/SKILL.md) | `/orbi setup` |
| [Deliver ready issues from this session, the way Orbi would](../orbi/SKILL.md) | `/orbi now` |
| [Fix a stalled Orbi PR (red checks, conflict, `ai-fix-needed`) from this session](../orbi/SKILL.md) | `/orbi now fix #P` |
| [Preview the installer without changing the installation](../update-kit/SKILL.md) | `/update-kit --dry-run` |
| [Explicitly refresh upstream Kit source and rerun the suite installer](../update-kit/SKILL.md) | `/update-kit` |
| [Reconcile documents and issues against source evidence](../docs-sync/SKILL.md) | `/docs-sync` |
| [Run a new experiment and publish findings (add `read-only` for inline research)](../autoresearch/SKILL.md) | `/autoresearch` |
| [Search the public web and cite verified sources](../wigolo/SKILL.md) | `/wigolo` |
| [A research question needs a falsifiable, sourced study](../heurisma/SKILL.md) | `/heurisma` |
| One engineering method is missing (TDD, review, debugging) | Read [engineering](../engineering/REFERENCE.md) directly; no command |
| [Identify the release app without building or uploading](../apk-get/SKILL.md) | `/apk-get read-only` |
| [Build, verify and upload an ARM64 release APK](../apk-get/SKILL.md) | `/apk-get` |
| [Create local Google Play copy and artwork in every listing language](../playstore-listing/SKILL.md) | `/playstore-listing` |
| [Publish explicitly requested Google Play listing changes and verify them](../playstore-listing/SKILL.md) | `/playstore-listing publish` |

## Design and writing

| Situation | Skill |
| --- | --- |
| [Unnamed UI work: interface design, polish, frontend audit or UI audit published as GitHub issues for Orbi](../impeccable/SKILL.md) | `/impeccable` |
| [Explicit request to find or adapt a component from the Forever catalog](../forever-components/SKILL.md) | `/forever-components` |
| [Procedural browser 3D, exploded views, scroll films or scene capture](../open-3d/SKILL.md) | `/open-3d` |
| [Study a supplied reference image or critique UI](../impeccable/SKILL.md) | `/impeccable` (add `read-only` for inline findings without writes) |
| [Design motion for interactions in an interface](../genjutsu/SKILL.md) | `/genjutsu` |
| [Build timeline graphics and verify frames by seeking](../motion-graphics/SKILL.md) | `/motion-graphics` |
| [Compare brand directions and export the selected identity](../brand-identity/SKILL.md) | `/brand-identity` |
| Measure a live site's design tokens | No dedicated Kit skill |
| [Design-system or token work: search a UI/UX database for styles, palettes, fonts and stack guidance](../ui-ux-pro-max/SKILL.md) | `/ui-ux-pro-max` |
| [Draw an illustration in a CPU-rendered style](../procedural-drawing/SKILL.md) | `/procedural-drawing` |
| [Create or verify a seeded browser sketch](../genart/SKILL.md) | `/genart` |
| [Game-design review with Sakurai's guidance (Japanese references online, pointer-only)](../sakurai/SKILL.md) | `/sakurai` |
| [Review the core loop, feel and first minutes and publish GitHub issues for Orbi](../game-review/SKILL.md) | `/game-review` |
| [Assess AAA polish, lighting, animation, audio or frame pacing against gameplay needs. Use `report only` to skip issue publication](../game-review/SKILL.md) | `/game-review` |
| [A game feels slow, floaty, weak on hit or unfair, or players quit early. Use `report only` to skip issue publication](../game-review/SKILL.md) | `/game-review` |
| [Publish README audit findings or explicitly request README and SVG edits](../beautify-github-readme/SKILL.md) | `/beautify-github-readme` |
| [Responsive captures at chosen breakpoints](../responsive-screenshots/SKILL.md) | `/responsive-screenshots` |
| [Page text, layout, a screenshot or a WebDriver session in a real browser](../ladybird/SKILL.md) | `/ladybird` |
| [Revamp root instructions, audit their evidence, or reconcile scoped rules](../agents-md-generator/SKILL.md) | `/agents-md-generator` |
| [Wording and structure for a skill or agent document](../writing-for-agents/SKILL.md) | `/writing-for-agents` |

## Ponytail and progress

| Situation | Skill |
| --- | --- |
| [Inspect or change the simplicity level](../ponytail/SKILL.md) | `/ponytail` |
| [Review one change and its callers](../ponytail-review/SKILL.md) | `/ponytail-review` |
| [Audit a repository or folder and publish issues](../ponytail-audit/SKILL.md) | `/ponytail-audit` |
| [Publish issues for shortcuts whose triggers now apply](../ponytail-debt/SKILL.md) | `/ponytail-debt` |
| [Show existing upstream benchmark results](../ponytail-gain/SKILL.md) | `/ponytail-gain` |
| [Compare Ponytail commands and levels](../ponytail-help/SKILL.md) | `/ponytail-help` |
| What is open, done or next | Read GitHub Issues/PRs and existing read-only Orbi status |

## Boundaries

- Orientation only. Use GitHub issues, PRs and read-only Orbi status for live progress.
- The chosen workflow owns review, publication and delivery gates. This map runs
  only when invoked.

**Done when:** the answer names one command, its next step and any write
effects, or explains why no command fits or which owner decision is missing.
