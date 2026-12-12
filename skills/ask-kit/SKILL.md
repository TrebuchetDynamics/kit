---
name: ask-kit
description: "Find the skill that fits the situation."
license: MIT
---

# Ask Kit

Apply the [shared Ponytail method](../shared/PONYTAIL.md) within this workflow's scope.

Use the [ASD-STE100 and project language rules](../shared/COMMUNICATION.md) for user-facing text.

You do not remember every command, so ask. This map names the skill for a situation; it
never replaces reading it. Before you describe what a skill does or recommend skipping
a step, read that skill's `SKILL.md`: a summary here is orientation only.

## Before you answer or act

Check this map before a non-trivial response or action. A short request or a question
can still match a skill. If one fits, read its `SKILL.md`, name it, and explain its next step. If
none fits, say so. This map grants no authority and does not start work the user did
not ask for.

## Main flow: idea to delivered work

1. **Sharpen the idea.** `/grilling` interviews you in rounds and stops when the
   decision tree is empty. Working in a repository? `/grill-with-docs` also records the
   settled decisions as ADRs and glossary terms. A plan that already exists gets
   `/plan-with-me` in challenge mode (`/grill-me` on Pi), the plan-specific branch.
2. **Make the plan executable.** `/plan-for-me` investigates and saves goals and tasks
   without an interview; `/plan-with-me` asks only what it cannot find.
3. **Deliver through GitHub.** Orbi implements ready issues through tests, PRs,
   independent review and merge gates. Retained fix/apply modes stay within their
   accepted scope and shared ownership, review and PR gates.
   For one objective that must stay in view across many turns, use `/goal`. For many
   lanes at once, `/autonomous-codebase-improver`.
4. **Deliver.** `/git-commit-push` commits, syncs and pushes when the request allows.
   `/lgtm` says yes to the latest recommendation, including recommended answers to a
   question round, and continues.

## On-ramps

| Situation | Skill |
| --- | --- |
| Build a prototype in this session with the preinstalled 100x CLI | `/100x` |
| Map lifecycle rules and publish warranted unsafe-transition issues | `/state-machine` (Pi: `/skill:state-machine`) |
| Something is broken and you cannot yet reproduce it | `/bug-harvest` |
| The suite is bloated, slow or full of low-value tests | `/test-optimizer` |
| Code looks unused and you want it gone | `/unused-code` |
| Merge every finished worktree into main | `/git-commit-push all` |
| Save all changes, pull `main` and push `main`; report open Orbi work | `/push` |
| One folder needs splitting without behavior change | `/split-folder` |
| Modules are shallow or seams leak | `/improve-codebase-architecture` |
| One objective needs many turns and an evidence audit | `/goal` |
| Consequential owner intent is missing | `/plan-with-me` |
| A runner is stalled or waiting and needs autonomous repair | `/unblock` |
| One repository's Orbi deployment needs setup, start, update, status, stop or help | `/orbi` |
| Deliver ready issues from this session, the way Orbi would | `/orbi now` |
| Fix a stalled Orbi PR (red checks, conflict, `ai-fix-needed`) from this session | `/orbi now fix #P` |
| Explicitly refresh upstream Kit source and rerun the suite installer | `/update-kit` |
| Docs or task records drifted | `/docs-sync` |
| A question needs measured evidence | `/autoresearch` |
| A research question needs a falsifiable, sourced study | `/heurisma` |
| One engineering method is missing (TDD, review, debugging) | Read [engineering](../engineering/REFERENCE.md) directly; no command |
| A compact Android release build is needed | `/apk-get` |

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
| Measure a live site's design tokens | No Kit skill replaces this workflow. |
| Design-system or token work: search a UI/UX database for styles, palettes, fonts and stack guidance | `/ui-ux-pro-max` |
| Draw an illustration in a CPU-rendered style | `/procedural-drawing` |
| Create or verify a seeded browser sketch | `/genart` |
| Game-design review with Sakurai's guidance (Japanese references online, pointer-only) | `/sakurai` |
| Game-design review: core loop, feel, difficulty, first minutes | `/game-review` |
| A game feels slow, floaty or weak on hit; too hard or unfair; players quit early | `/game-review` |
| README visuals and SVG assets | `/beautify-github-readme` |
| Responsive captures at chosen breakpoints | `/responsive-screenshots` |
| Page text, layout, a screenshot or a WebDriver session in a real browser | `/ladybird` |
| Revamp root instructions, audit their evidence, or reconcile scoped rules | `/agents-md-generator` |
| Wording and structure for a skill or agent document | `/writing-for-agents` |
| Orientation in code before reading many files | `/graphify` |
| Ponytail guidance, review, audit, debt or benchmarks | `/ponytail`, `/ponytail-review`,
  `/ponytail-audit`, `/ponytail-debt`, `/ponytail-gain`, `/ponytail-help` |
| What is open, done or next | Read GitHub Issues/PRs and existing read-only Orbi status |

## How to answer

1. Name the one command that fits, then the next concrete step it implies.
2. When two fit, read both `## Boundaries` sections and pick the narrower one.
3. Say plainly when a request needs no skill, or when it needs an owner decision
   rather than a command.
4. This map grants no authority: scope, review gates, publication and live operations
   keep their own rules.

## Boundaries

- Not a dispatcher: it recommends a command, and the user or caller runs it.
- Not a queue or status report; inspect GitHub issue/PR evidence and read-only Orbi status.
- Not a substitute for the chosen skill's instructions; read that file.
- Not an always-on meta-skill: it runs when invoked; the shared contract asks for a
  check, not automatic activation.

**Done when:** one command is named with its next step, or the request is reported as
needing no skill or an owner decision.
