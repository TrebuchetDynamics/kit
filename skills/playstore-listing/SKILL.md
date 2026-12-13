---
name: playstore-listing
description: "Create localized Google Play copy and images."
license: MIT
---

# Google Play listing

Apply [Ponytail](../shared/PONYTAIL.md) within scope and the
[communication rules](../shared/COMMUNICATION.md) to replies.

**Default.** Create a local listing pack for every Google Play listing language.
Choose the audience, search intent, message, visual direction, locale order and
experiment yourself. Honor supplied choices. Never wait for a creative brief,
a design vote or approval between languages.

**Narrow requests win.** For review, planning or read-only work, inspect existing
evidence and return inline recommendations only. Skip writes, rendering and
generation. For text-only, images-only or named locales, deliver just that scope.
An offline request keeps generation and checks local.

**Publication.** Only an explicit request to publish this app's Google Play
listing opens the [publication procedure](references/publish.md). Apply it
before any Play edit, including an audit that opens a temporary edit. A test
or draft alone makes no Play writes.

1. **Identify the release.** Use the supplied app or the project's release
   target. Match its package, current screens, store metadata, brand assets and
   supported UI languages. Prefer shipped behavior over roadmap claims. If
   several packages fit, choose the one with an existing listing, then the most
   recent production release. State the selection. Work from supplied facts
   without analytics or Console access. If no app can be identified, name the
   missing app link, package or product description instead of inventing one.
2. **Pick a promise.** Find the strongest reason to discover this app and the
   first visible result that would convince someone to install it. Tie each
   claim to a release screen, product evidence or an owner-supplied fact.
   Preserve verified differentiators, accessibility information and device
   limits when rewriting the opening. Remove unsupported claims. Record the
   original listing and baseline if available.
3. **Set coverage.** Use the requested locales or [all Play locales](locales.txt), including
   regional variants. Reconcile with [Google's translation list](https://support.google.com/googleplay/android-developer/answer/9844778?hl=en)
   when available. Store translations and app UI support are separate. Never
   shrink the target to existing files, app languages or high-traffic markets.
   Process the default market first, then the rest in batches until covered.
4. **Create the pack.** Use the requested output path or a fresh
   `playstore-listing/<package>/` draft folder in the project. Preserve existing
   files and keep drafts outside automatic publishing inputs. Use the
   [pack format](references/checks.md) from the first batch. For each locale
   write the [localized copy](references/copy.md) and
   [generate the artwork](references/artwork.md) in scope. Reuse approved art
   across locales only when it communicates equally well without translation.
5. **Verify and measure.** Run the pack checks and choose one growth test.
   Fix failures you can resolve. A missing capture, translation or tool blocks
   only the affected outputs. Continue the remaining work. Report incomplete
   coverage with exact gaps and resume from the verified files on a retry.
6. **Publish only if requested.** Follow the publication procedure through
   fresh readback. Keep draft-only locales separate from the live update.

## Boundaries

- `/apk-get` owns release builds and uploads. `/brand-identity` owns a rebrand.
  Keep the app binary, tracks, signing, contact details and pricing unchanged.
- No live experiments, paid services or transfers to unapproved providers.

**Done when:** an audit returns evidence and ranked improvements inline, or
each requested locale has checked copy and rendered images in scope. For
publication, verify the changes and preserved fields on fresh readback. Report
the pack path, decisions, coverage by asset, checks, blockers and one measurable
test. Label partial work and unmeasured growth explicitly.
