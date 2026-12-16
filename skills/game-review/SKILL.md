---
name: game-review
description: "Review gameplay and publish GitHub issues for Orbi."
license: MIT
---

# Game Review

An explicit `/game-review` authorizes review and issue publication by default.
Use the [single-invocation specialist handoff](../shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff)
to publish actionable findings in the same invocation. For `report only`,
`read-only`, `no-write` or `dry-run`, return the review inline and write nothing,
including reports, captures and scratch files. Skip step 7 in that mode.

Apply the [Ponytail method](../shared/PONYTAIL.md) within scope and the
[communication rules](../shared/COMMUNICATION.md) to user-facing text.

Start with the player's reported problem. For each high-impact finding,
name the evidence, the smallest change and the playtest that would distinguish
improvement from a change in preference. All lenses, scores and rules below
are Kit-owned text.

## 1. Intake

Find these facts in the request and the supplied material before you judge:

- **Material:** source code, a build, a gameplay video, screenshots, a design
  document, playtest notes or only a description. Read all supplied material.
- **Context:** genre, platform and input method, target player and production
  stage (concept, prototype, production, polish or release).
- **Problem:** the symptom in the user's words, or "general review".

Ask at most one short question, and only if the answer changes which lenses apply.
Otherwise state your assumptions and continue.

## 2. Select the lenses

Select one primary lens for the stated problem and at most two supporting lenses.
For a general review, select up to four, and always include the core loop.

For **AAA quality**, a named technique, a feature checklist or a concern about
rendering, animation, sound or performance, use the
[production quality checks](references/production-quality.md). Apply the lens
limits to deep tests. Account for the full requested checklist separately.
Start with a player decision. Keep scores and findings within the requested scope.

| Lens | What to examine |
| --- | --- |
| Core loop | The action the player repeats, its goal and its reward. Is it clear in the first minute, and does it change enough to stay interesting? |
| Controls and feel | Input response, acceleration and stopping, jump arc, air control, buffering and forgiveness windows. |
| Feedback and impact | What confirms each action: hit-stop, screen shake, flash, particles, sound, knockback. Does a strong action feel strong? |
| Challenge and fairness | Difficulty curve, telegraphs before danger, whether a failure shows its cause, retry time. |
| First minutes | Time to the first meaningful action, what the tutorial forces, what a new player understands without text. |
| Progression and motivation | Rewards, unlock pacing, short and long goals, randomness and how the player can influence it. |
| Readability | Whether the player, threats, pickups and HUD stand out at play speed and on the target screen size. |
| Audio | Whether each important event has a distinct sound, and whether music supports the current state. |
| Art direction | How lighting, materials, silhouettes and staging guide attention and support the intended style. |
| Performance | Where frame pacing, load stalls or resource pressure interfere with a decision or action on the target device. |

## 3. Score the feel

When the material shows the game in motion (a build, a video or a detailed
description), score each relevant dimension 0, 1 or 2. For general reviews
consider all seven. Write "not scored" for any relevant dimension the material
does not show. Give one line of evidence per score.

| Dimension | 0 | 1 | 2 |
| --- | --- | --- | --- |
| Input response | Delay or lost input is visible | Responds, but late or inconsistent | Responds at once, every time |
| Movement control | Hard to place the character | Controllable with effort | Precise, and the player can predict it |
| Impact | Hits or actions do not register | Registers, but weak | Strong and clear |
| Animation readability | Actions cannot be told apart | Readable when slow | Readable at play speed |
| Camera | Hides threats or causes discomfort | Adequate | Shows what the player needs next |
| Audio feedback | Missing for key events | Present, but generic | Distinct per event |
| Flow and retry | Long waits or menus between attempts | Short interruptions | Back in play almost at once |

A score is your judgment from the evidence, not a measurement. Do not total the
scores into one grade.

Score input response only when footage, a trace or a timing report links
the player's actual input to the game's response or lack of one. A beat prompt
alone shows when to press. Silent footage cannot establish missing sound.
Separate missing evidence from features that do not apply to this game.

## 4. Measure the running game

Do this step only when the user supplies a web build that runs in a browser and a
finding can be checked by a measurement. Then follow the
[shared measurement procedure](../shared/GAME-MEASUREMENT.md). Otherwise go to
step 5.

## 5. Add a guidance source (optional)

When the user asks for a named design source, or a finding needs an expert view,
run that source's own workflow. For Masahiro Sakurai's guidance, use `/sakurai`; it
reads the Japanese references online and labels its findings the same way.
Report which source supplied which point. Do not quote or summarize books or
videos that the user did not supply.

## 6. Write the findings

Aim for three to six strong findings, P1 first. Give fewer when the evidence
supports fewer. Include every actionable outcome in the handoff.

- **Evidence label:** **Observed** (in the material or a measurement), **Inferred**
  (follows from the described rules or code) or **Assumed** (depends on a stated
  assumption).
- **Lens** and **what you found:** name the file, screen, rule, timestamp or
  playtest note.
- **Priority:** **P1** breaks the core promise or blocks progress; **P2**
  noticeably weakens feel, clarity or motivation; **P3** is polish.
- **Smallest change** and **how to check it**, for example a frame count, a
  timing measurement or a playtest question.

Do not apply every lens to every game. Keep observations apart from
interpretations. Do not invent playtest results, metrics or quotes. Accessibility,
safety and platform requirements take priority over a design heuristic. Write the
review in the user's language.

## 7. Publish GitHub issues for Orbi

1. Verify the game repository from the request and repository evidence. A build
   URL or screenshot alone does not identify it. If the target is unclear, give
   the review inline and name the missing repository. Reconcile issues and linked
   PRs through the shared handoff, reuse matching issues and preserve ownership.
2. Group findings that share a fix and a check. For each uncovered outcome, link
   the source revision, name the player impact, priority and evidence, and bound
   the smallest change and exclusions. A missing technique alone never warrants
   an issue. If the symptom is verified but the cause is uncertain, state the
   required player outcome and leave the implementation open.
   Turn the measurement or playtest into observable acceptance criteria
   with exact verification steps. Keep private material out of GitHub.
   Hold **Assumed** causes and unresolved design choices with the evidence
   or decision needed. Continue independent work.
   For example, if Retry ignores the first tap, check that one tap starts exactly
   one playable attempt. Leave a suspected input delay unconfirmed until measured.
3. Preview proposed issues in chat and continue without waiting for approval.
   Validate the batch with [Kit's publisher](../../scripts/github_issues.py)
   and run it with `--apply` against the verified game repository. Use stable
   keys. The publisher creates issues with `ai-planning`, verifies the batch and
   native `blockedBy` dependencies, then adds `ai-ready` last (or the configured
   dispatch label). For `no-dispatch`, set `ready: false` and `pending_reason`
   to keep new issues in `ai-planning`.
4. Return verified issue links and observed states alongside the findings.
   If nothing qualifies, create no new issues and explain why. Before publication,
   report blocked proposals as **UNSAVED** with the exact failure and retry.
   After a failed write, use the [per-issue partial receipt](../shared/PLAN-HANDOFF.md#publication-receipt)
   and reconcile before retrying.

## Boundaries

- Not Sakurai's specific guidance; use `/sakurai`.
- Not UI styling; use `/impeccable` for interface design.
- Stop after publication. Orbi owns implementation. Do not edit the game,
  activate Orbi or infer worker pickup from a label.

**Done when:** the review names the lenses used, gives feel scores with evidence or
says why none were scored, and gives prioritized findings with evidence labels, a
smallest change and a check for each. Each measurement gives its tool, build,
viewport and limits. Each actionable finding has an issue link or an explicit
reason it was held, covered or left unpublished.
