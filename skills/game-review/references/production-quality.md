# Production quality at play speed

Use these checks inside the selected [Game Review lenses](../SKILL.md#2-select-the-lenses).
“AAA” describes an ambition. Translate it into a player outcome such as
“read the next turn before committing to a lane.”

## Choose the scene

1. Establish the intended look, camera, player action, target device, input,
   resolution, quality preset and frame-rate goal from the available material.
   Mark unknowns. Preserve deliberate choices such as pixel edges or stepped motion.
2. For a terminal game, follow the turn, feedback and recovery. For 2D, check
   silhouettes, layers and timing at the actual display scale. For 3D, also
   check depth, lighting transitions and camera motion. Use only the rows
   that could change a finding.
3. Pick one repeatable scene per symptom. Compare the current behavior with
   the cheapest plausible adjustment before suggesting a new rendering system.
   State what the player gains, the likely cost or risk, and what must stay
   intact. Describe a proposed comparison as unrun unless actually observed.

## Account for a checklist

For named techniques or an explicit checklist, read the requested sections of
the [technique index](techniques.md). For a list of names, review only those
techniques, including any outside the index. For “everything in this area”
use all entries under that heading. Skip the index for a general polish review.

Account for each requested technique once, even when it appears twice
(such as cloud shadows). Group names that share a verdict and reason.
Use **reviewed** with the supporting evidence, **unverified**
with the missing check, or **not applicable** with the reason. Split a group
when the evidence differs. Keep names visible for itemized requests.
Check for omissions before returning the review. Keep this coverage separate
from prioritized findings and publish only through step 7 of Game Review.

Distinguish what the engine supports, what the shipping preset enables and
what the player experiences. A disabled effect can rule out a cause in this
build. Its value as an alternative still needs a comparison.

If the user requests subagents and the host supports them, split only
independent checks within the selected lenses. Give each a fresh context
window, the relevant evidence, read-only scope and one question to answer
with a cited observation or an evidence gap. The lead checks coverage,
reconciles overlap, ranks findings and owns the single issue handoff.
Otherwise review directly.

## Match the symptom to a check

| Area | Player-visible question | Comparison to make or propose |
| --- | --- | --- |
| Lighting | Can players follow the route from sunlight into shade? | Check the key light, sky fill and bounce at both ends. Compare a local fill or baked lightmap and probes with dynamic global illumination only if lighting changes during play. |
| Shadows and occlusion | Do feet float, corners lose detail or shadows jump as the camera moves? | Track a contact point across distances. Check shadow bias and cascade transitions before adding contact shadows or ambient occlusion. |
| Reflections | Does a surface flash or lose an important landmark near the screen edge? | Pan until the object leaves the frame. Compare screen-space reflections with a probe fallback or a planar reflection on a key surface. |
| Ray and path tracing | Do moving highlights smear or noisy shadows hide cues? | Where supported, compare the same camera path with tracing on and off. Check denoising trails, frame cost and the fallback on lower-end hardware. |
| Materials and surfaces | Can players tell ice from stone or climbable surfaces from scenery? | Compare base color, roughness, normal detail and decal contrast under two light conditions. Preserve stylized material rules. |
| Geometry and detail | Do silhouettes pop or obstacles arrive late? | Approach at top speed. Check LOD transitions, culling, texture mips and streaming before increasing mesh density. |
| Atmosphere and sky | Does a warning disappear against fog, clouds or weather? | Replay clear and dense conditions. Compare fog falloff, sky contrast and particle density at the decision distance. |
| Water | Can players read the bank, current or safe depth? | Cross the shoreline from both directions. Compare foam, depth color and ripples before adding refraction or more wave simulation. |
| Foliage and nature | Do plants hide paths or flicker at distance? | Compare wind, coverage and distant silhouettes in motion. Check alpha edges, LOD fades and overdraw in the densest view. |
| Post-processing and camera | Does glare, shake or focus obscure the next action? | Check exposure recovery, tone mapping and bloom across a cut or turn. Compare blur and shake with reduced motion enabled. |
| Anti-aliasing and upscaling | Do fine lines shimmer or moving objects leave trails? | Compare native and reconstructed views at the same output size. Inspect motion vectors and newly revealed edges. Separate rendered frames from generated frames and input response. |
| Animation and characters | Do feet slide or actions land before the pose reads? | Step through anticipation, contact and recovery. Compare blend timing, root motion, foot placement or sprite holds against the game event. |
| VFX and physics | Does the effect agree with contact and leave the next cue visible? | Compare collision timing with the first impact frame. Reduce particle lifetime or debris in a busy scene and check visibility and frame time. |
| Game feel | Does a reasonable input get lost, or does feedback delay control? | Repeat inputs just before and after a valid window. Isolate buffering, coyote time, hit stop or camera lag. Check the cue with haptics and shake disabled. |
| Audio | Can players locate an event and tell it from the music? | Compare the cue alone and in the busiest mix. Check spatial direction, occlusion, surface sounds and music transitions. Verify a visual alternative with sound off. |
| World building | Can players identify their destination without an overlay? | At a junction, compare sightlines, landmarks, scale, color hierarchy and clutter. Revisit after streaming or generation changes the view. |
| Performance | Does a hitch coincide with an important decision? | Repeat the route on first entry and after warm-up. Use available CPU, GPU and memory traces to distinguish shader compilation, streaming, draw calls and overdraw. |

## Verify the trade-off

Use [the measurement procedure](../../shared/GAME-MEASUREMENT.md) for
authorized web checks. For supplied profiles, record the build, device,
settings, tool and sample window. With a known target, the frame budget is
`1000 / target fps` milliseconds. Compare frame time distributions when
available. A still, a dropped video frame or a single spike cannot identify
a GPU bottleneck. Leave unmeasured costs unknown.

For each proposed test, replay the same scene with the same route, inputs,
camera and settings. Change one variable. Check the player outcome and
the frame budget together. Keep the simpler option if both solve the problem.

- **Mobile racer.** At 60 fps the budget is about 16.7 ms. A reported 27 ms
  frame near a bright exit warrants investigation. It does not prove glare
  caused the hitch. Compare the same boosted exit with and without a marker
  outline. Can the driver read the turn before steering? Profile the hitch
  separately. A different straightaway is a weak control.
- **Terminal Hangman.** If the rules promise free repeats, replay a duplicate
  guess with one life left. Check that the life count stays fixed and feedback
  explains the repeat. Rendering techniques do not address this failure.
