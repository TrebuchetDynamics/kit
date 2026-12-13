---
name: sakurai
description: "Review game design using Sakurai's online materials."
license: MIT
---

# Sakurai

Apply the [Ponytail method](../shared/PONYTAIL.md) within scope and the
[communication rules](../shared/COMMUNICATION.md) to user-facing text.

This is a pointer-only skill for [kociden/sakurai-skill](https://github.com/kociden/sakurai-skill).
No written redistribution grant is available, so Kit includes no upstream skill text
or references. The MIT license above covers only this Kit-owned wrapper.
See the [source and license note](UPSTREAM.json) for checked evidence and the
unresolved requested commit. External links below point to upstream commit
`913dc46`, which Kit checked on the date in the source note. They are links, not a
vendored snapshot. Reading them requires network access or a user-provided copy
that the user is authorized to share.

## 1. Intake

Find these facts in the request and the supplied material before you read upstream:

- **Material:** source code, a build or gameplay video, screenshots, a design
  document, playtest notes or only a description. Read all supplied material.
- **Context:** genre, platform and input method, target player and production
  stage (concept, prototype, production, polish or release).
- **Problem:** the symptom in the user's words, for example "the jump feels floaty".

Ask at most one short question if the answer changes the category. Otherwise
state assumptions and continue. If the request rules out network access, use
only an authorized supplied copy. Without either source, report the access
gap before attributing a recommendation to Sakurai.

## 2. Select the categories

Use this Kit-owned map to select one primary category and at most two supporting
categories. Each file is in the
[upstream category references](https://github.com/kociden/sakurai-skill/tree/913dc46b9dedc5e0b12e3834d25d684cf8213f87/skills/sakurai/references).
For a broad audit, select up to five.

| Symptom or question | Primary file | Supporting files |
| --- | --- | --- |
| Controls feel slow, heavy, floaty or imprecise | `specs.md` | `motion.md`, `effects.md` |
| Hits or attacks feel weak, no impact | `effects.md` | `specs.md`, `motion.md` |
| Animation looks stiff, soft or hard to read | `motion.md` | `graphics.md` |
| Too hard, too easy, unfair, slow retry | `gameplay.md` | `planning.md` |
| No reason to continue, weak rewards, balance, randomness | `gameplay.md` | `planning.md` |
| Players leave early, slow start, tutorial, story, pacing | `planning.md` | `ui.md` |
| Concept feels like a copy or has no clear hook | `mindset.md` | `concepts.md`, `gameplay.md` |
| The screen is hard to read, scale, art direction | `graphics.md` | `effects.md`, `ui.md` |
| Menus, HUD, text size, skips, key config, accessibility | `ui.md` | `planning.md` |
| Sound effects, music or ambience | `sound.md` | `effects.md` |
| Tuning workflow, parameters, debug tools | `tech.md` | `team.md` |
| Team decisions, communication, specifications, proposals | `team.md` | `mindset.md` |
| Trailer, store page, demo or announcements | `pr.md` | `mindset.md` |
| Case studies from Sakurai's own games | `concepts.md` | |

`misc.md` holds topics outside these categories. Read it only when no row fits.
The map is Kit's own routing aid. It is not upstream content.

## 3. Read the guidance

1. Open the original Japanese [upstream skill](https://github.com/kociden/sakurai-skill/blob/913dc46b9dedc5e0b12e3834d25d684cf8213f87/skills/sakurai/SKILL.md).
   It gives the core principles in short form.
2. Read only the selected category files. They give the concrete numbers,
   procedures and work examples. Do not install upstream tools or examples.
3. Check the upstream `main` commit once. If it is not `913dc46`, still read the pinned files. Tell
   the user that upstream changed after Kit's check and that Kit has not reviewed
   the newer text.
4. If a fetch fails, report the concrete error and URL. Retry when online or ask
   for an authorized local copy. Do not invent missing guidance.

## 4. Measure the running game

Do this step only when the user supplies a web build that runs in a browser and
the selected guidance makes a claim that a measurement can check. Then follow the
[shared measurement procedure](../shared/GAME-MEASUREMENT.md). Otherwise go to
step 5.

## 5. Review the game

Compare the guidance with the user's material and any measurements. Write each finding with:

- **Evidence label:** **Observed** (in the material), **Inferred** (follows from
  the described rules or code) or **Assumed** (depends on a stated assumption).
- **What you found:** name the file, screen, rule or playtest note.
- **Guidance:** the upstream file and the point it makes, in your own words.
- **Priority:** **P1** breaks the core promise or blocks progress; **P2**
  noticeably weakens feel, clarity or motivation; **P3** is polish.
- **Smallest change** and **how to check it**, for example a frame count,
  a timing measurement or a playtest question.

Give three to six strong findings, P1 first. Do not apply every principle to every
game. Keep observations apart from interpretations. Never attribute your own
conclusion to Sakurai. Do not invent playtest results, metrics or quotes.
Accessibility, safety and platform requirements take priority over a design
heuristic.

## Language

Write the review in the user's language. Upstream text is Japanese. Explain the
guidance in your own words. Keep a short Japanese term when it is the key idea,
and give its meaning. Mark any translation as your translation.

## Attribution and reliability

Upstream is an unofficial fan-made resource based on Masahiro Sakurai's YouTube
series [桜井政博のゲーム作るには / Masahiro Sakurai on Creating Games](https://www.youtube.com/@sora_sakurai_jp).
The series belongs to its copyright holders, Masahiro Sakurai and Sora Ltd.
Neither upstream nor this wrapper implies affiliation or endorsement.
The upstream content consists of AI summaries of automatic YouTube captions.
They may contain transcription errors and are not human-verified. They are not
verbatim statements by Sakurai. Check the original videos before relying on a
specific claim.

## Boundaries

- Not a general game-design review; use `/game-review`.
- Not UI styling; use `/impeccable` for interface design.
- Not a game implementation or delivery workflow; use `/plan-for-me` to plan work.
- Not an offline reference pack or permission to redistribute upstream content.

**Done when:** the review lists the categories and sources actually read, and gives
prioritized findings with evidence labels, a smallest change and a check for each.
Each measurement gives its tool, build, viewport and limits.
If upstream could not be read, the access failure and safe next action are explicit.
