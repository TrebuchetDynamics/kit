---
name: game-review
description: "Review a game's design, feel and first minutes."
license: MIT
---

# Game Review

Apply the [shared Ponytail method](../shared/PONYTAIL.md) within this workflow's scope.
Use the [communication rules](../shared/COMMUNICATION.md) for user-facing text.

Review a game the way a design lead does before a playtest: find the few problems
that most weaken the player's experience, and give for each the smallest change and
a way to check it. All lenses, scores and rules below are Kit-owned text.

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

## 3. Score the feel

When the material shows the game in motion (a build, a video or a detailed
description), score each dimension 0, 1 or 2. Score only the dimensions that the
material shows; write "not scored" for the others. Give one line of evidence per
score.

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

Give three to six strong findings, P1 first. Write each finding with:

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

## Boundaries

- Not Sakurai's specific guidance; use `/sakurai`.
- Not UI styling; use `/impeccable` for interface design.
- Not a game implementation or delivery workflow; use `/plan-for-me` to plan work.

**Done when:** the review names the lenses used, gives feel scores with evidence or
says why none were scored, and gives prioritized findings with evidence labels, a
smallest change and a check for each. Each measurement gives its tool, build,
viewport and limits.
