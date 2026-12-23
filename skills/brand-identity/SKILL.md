---
name: brand-identity
description: "Compare brand directions and export the approved kit."
license: MIT
---

# Brand Identity

Apply the [shared Ponytail method](../shared/PONYTAIL.md) and the
[communication rules](../shared/COMMUNICATION.md).

1. **Scope.** For read-only critique, inspect the supplied material and return
   findings inline. When comparing supplied marks, use exactly those marks.
   Skip upstream generation and redesign rounds unless requested.
   Only for a requested benchmark, use the [design reference guide](../shared/design-references/GUIDE.md#synthesis)
   for comparison only. Compare traits on the same axes, without adding marks,
   changing the approved identity or authorizing export.
   A comparison-only request ends at step 3 even if the user picks a favorite.
   Read the [pinned protocol](upstream/PROTOCOL.md) within these limits.
   Load its references from `upstream/` as needed. Treat supplied approved marks,
   colors and type as `keep`; do not use defaults or reopen selection for these parts.
2. **Preflight.** Run the [Kit capability check](upstream/scripts/preflight.py) with the same
   Python 3.10+ interpreter as [`brand.py`](upstream/scripts/brand.py). Intake and catalog
   search need no flags. Add `--render` for browser-backed boards, site work and PDFs;
   `--type` for font audits and variable-font instancing, and `--outlines` for
   logo variants and wordmark outlines (includes type). Bind the selected faces to
   licensed local files and check each with `--font PATH`. For a PDF kit with type
   and logo assets, combine `--render --outlines` and the font paths.
   Use a prepared interpreter with the [Python requirements](upstream/requirements.txt).
   Chromium produces PNG and PDF directly; no separate encoder is needed. Run plain
   Python with a bounded shell timeout; ignore the protocol's `uv` bootstrap advice.
   On failure, report the diagnostic and stop the affected operation without
   installing anything or substituting artwork or type.
3. **Compare.** When there is a choice to make, present labeled sets with the same
   specimens and comparison axes. Inspect the board and show the tradeoffs and checks.
   Stop before final export until the user selects a set or combination.
   Work outside the user's project tree: pass `brand.py init --root` a scratch
   folder, or a project path the user names, and report that location.
4. **Deliver a requested export.** Record the selected set ID and source paths.
   Use `brand.py kit SET_DIR` for that exact set only, or use the supplied approved identity
   as the source. Preserve original inputs. Compare the exported marks, palette and
   type with the approved source; report paths and any checks not run.

## Boundaries

- Use `/impeccable` for UI work that names no design skill.
- Preserve the original marks and site files during comparison.

[Source and hashes](UPSTREAM.json) · [MIT license](upstream/LICENSE) · [Third-party notices](upstream/THIRD_PARTY_NOTICES.md).

**Done when:** a review returns findings, a comparison shows the same specimens
for each direction, or an export matches the selected marks, palette and type.
Name any blocked operation and its missing prerequisite.
