---
name: ui-ux-pro-max
description: "Search a UI/UX database for styles, palettes and fonts."
license: MIT
---

# UI/UX Pro Max

Apply the [shared Ponytail method](../shared/PONYTAIL.md) and the
[communication rules](../shared/COMMUNICATION.md).

`/ui-ux-pro-max` applies Next Level Builder's pinned
[UI/UX Pro Max protocol](upstream/PROTOCOL.md) ([MIT](upstream/LICENSE),
[source pin and hashes](UPSTREAM.json)). Read the protocol, then apply the rules
below, which take precedence over it where they differ. Its `scripts/`, `data/`
and `references/` paths resolve inside `upstream/`.

1. **Ground.** Identify the UI decision, the product, the platform and the stack
   the project actually uses. Read existing tokens, components, brand assets and
   `DESIGN.md` or `design-system/*/MASTER.md` first. Project choices take precedence
   over database recommendations.
2. **Search.** Run the [search tool](upstream/scripts/search.py) by its absolute
   path with `python3 -B` from the project root; it needs Python 3 and no packages
   or network. Follow the protocol's query contract: the smallest mode that fits,
   one retry, and no fabricated match. Keep private project data out of queries.
3. **Report.** Return the matches actually used, with domain and row identity, and
   map them to the existing design language. Label built-in fallback guidance.
4. **Write only when authorized.** `--persist`, `--preview` and token files write
   to the project. Use them only when the request asks for saved output, always with
   `--output-dir` set to the project root. Read an existing `MASTER.md` first; use
   `--force` only with the user's explicit approval. Edit UI only within the
   project's existing delivery gates.
5. **Verify.** For a visual claim, apply the
   [shared GUI decision](../shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence).
   A generated `preview.html` loads Google Fonts when opened; when nothing renders
   it, say the checks were code-only.

Do not run the upstream installer (`npx ui-ux-pro-max-cli`) or install packages.

## Boundaries

- `/impeccable` stays the default for unnamed UI work; use one design skill per task.
- `/styleseed` compiles and maintains a project design system and its rules.
- `/dembrandt` applies an existing design language or measures a site's tokens.
- `/tastemaker` studies references and audits UI against its own gates.
- `/genjutsu` owns interaction motion briefs.

**Done when:** the answer names the searches run and the matches used (or states
that none matched), and any saved file or UI edit was requested and is listed.
