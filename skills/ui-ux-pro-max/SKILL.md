---
name: ui-ux-pro-max
description: "Search UI styles, palettes, typography and stack guidance."
license: MIT
---

# UI/UX Pro Max

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).

`/ui-ux-pro-max` applies Next Level Builder's pinned
[UI/UX Pro Max protocol](upstream/PROTOCOL.md) ([MIT](upstream/LICENSE),
[source pin and hashes](UPSTREAM.json)). Read the protocol, then apply the rules
below, which take precedence over it where they differ. Its `scripts/`, `data/`
and `references/` paths resolve inside `upstream/`.

1. **Ground.** Identify the UI decision, the product, the platform and the stack
   the project actually uses. Read existing tokens, components, brand assets and
   `DESIGN.md` or `design-system/*/MASTER.md` first. Project choices take precedence
   over database recommendations. If a search result conflicts with an approved
   token, keep the token and explain which part of the result still applies.
2. **Search.** For explicit inspiration or reference discovery, use the
   [design reference guide](../shared/design-references/GUIDE.md#synthesis)
   alongside the independent database below. Report reference citations separately
   from database rows. A reference match does not authorize persistence.

   For database advice only, omit `--preview` as well as `--persist`.
   Both write files. Run the [search tool](upstream/scripts/search.py) by its absolute
   path with `python3 -B` from the project root; it needs Python 3 and no packages
   or network. Follow the protocol's query contract: the smallest mode that fits,
   one retry, and no fabricated match. Keep private project data out of queries.
3. **Report.** Return the matches actually used, with domain and row identity, and
   map them to the existing design language. Label built-in fallback guidance.
   For product screen recommendations, check the proposed layout and behavior
   against [UI details](../shared/UI-DETAILS.md). Identify Kit guidance separately
   from database matches.
4. **Save requested output.** Write previews, design systems or token files only
   when requested, always with `--output-dir` set to the project root. Read an existing `MASTER.md` first; use
   `--force` only with the user's explicit approval. Edit UI only within the
   project's existing delivery gates.
5. **Verify.** For a visual claim, apply the
   [shared GUI decision](../shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence).
   A generated `preview.html` loads Google Fonts when opened; when nothing renders
   it, say the checks were code-only.

Do not run the upstream installer (`npx ui-ux-pro-max-cli`) or install packages.

## Boundaries

- `/impeccable` stays the default for unnamed UI work; use one design skill per task.
- `/impeccable` studies reference images and audits UI.
- `/genjutsu` owns interaction motion briefs.

**Done when:** the answer ties each recommendation to the search and match
used, or reports no match. List requested files saved or UI edits made and
distinguish source checks from rendered observations.
