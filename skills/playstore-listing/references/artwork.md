# Generate the visual story

Use the [current preview asset rules](https://support.google.com/googleplay/android-developer/answer/9866151?hl=en)
for the actual device types. Keep sources, display order and rights for each
asset. Use authorized brand material, original artwork and sanitized demo data.

## Make the artwork

1. Derive one visual motif from what the app does. Choose a distinctive
   silhouette, a brand palette with one contrasting accent and a material or
   lighting treatment that reads at thumbnail size. Make two different
   compositions for the feature graphic. Pick the one whose benefit survives
   a small crop and carry its motif through the set.
2. Use the host's image generator for original art. Give it the subject,
   action, composition, lighting, palette and crop. Keep words, logos and app UI
   out of generated backgrounds. If generation is unavailable or off limits,
   draw original, product-specific vector art locally and rasterize it with an
   available renderer. Save real image files. A prompt, mockup plan or source
   file alone leaves the render pending.
3. **Feature graphic.** Export an opaque 1024×500 RGB PNG or JPEG. Keep the
   subject near the center, away from crop edges. For example, a watering log
   could use a trail of translucent droplets sprouting into seven cut-paper
   leaves. Compare that against a single close-up leaf reflecting a week of
   water drops. Avoid duplicating the icon or adding a fake play button.
4. **Icon.** Prefer the approved mark if it reads at a glance. Otherwise draw a
   simpler candidate from that motif. Export a 512×512 RGBA PNG up to 1024 KB.
   Keep recognizable branding and leave platform masking to Play.

## Show actual use

- Check for the project's capture manifest before designing frames. Verify
  original digests, app version and crop boundaries. When composing a caption
  band, compare the exported UI region pixel for pixel with the source. Keep
  source language, capture date, device and unresolved version gaps in the report.
- Capture the released app with permitted tools or use matching supplied
  captures. Lead with the result, then the key action, then distinct proof.
  Prioritize real UI in the first three frames. Keep game footage authentic.
  Never generate, redraw or translate pixels inside the app UI.
- For phones use 2–8 different captures, ideally four at 1080×1920 or
  1920×1080 for an app, three for a game. Export opaque RGB PNG or JPEG,
  at most 8 MB each, sides 320–3840 px, long side at most 2.3× the short.
  For other devices check their own rules and capture native layouts.
- Use the actual in-language build where available. Otherwise keep the real
  fallback UI visible and disclose its language. If captures are missing,
  finish independent artwork and copy. List the missing screen, locale and
  device. Never fill the gap with duplicate or fabricated screens.
- Typeset localized captions separately with script-capable fonts. Use one
  short benefit only when needed, within 20% of a phone image. Keep the UI
  unobscured. Mirror layout for RTL where appropriate, never the screenshot.
  Omit rankings, badges, testimonials, prices and calls to install.
- Inspect each distinct final render full-size and as a thumbnail. Check crop,
  contrast, glyphs, line breaks, reading order, bidirectional text and private
  data. Repair and render again. Reuse a verified text-free master by relative
  path. Render every language-bearing variant and record its actual UI language.
- Write localized alt text for each graphic and screenshot, including shared
  assets. Describe the visible subject or task in one sentence. Check it against
  the selected render after the last revision.
