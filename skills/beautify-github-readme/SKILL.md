---
name: beautify-github-readme
description: "Audit a README and publish issues, or edit on request."
version: 0.1.1
license: MIT
---

# Beautify GitHub README

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Choose the [invocation mode](#invocation-modes)
before using oil-oil's [README protocol](upstream/PROTOCOL.md) ([MIT](upstream/LICENSE),
[provenance](UPSTREAM.json)). Its references and scripts resolve under `upstream/`.

## Invocation modes

- **Default: reader audit and publication.** A bare invocation or "beautify it" audits the
  current README and publishes eligible reader problems, without a scope question and
  without selection, confirmation or a second command. It edits no README or asset.
- **Explicit edits,** such as "redesign the whole README" or "only a hero". Reuse scope already
  answered. Ask only for consequential missing intent within that edit.
- **Explicit audit-only** or report-only: return findings inline and publish nothing. For
  read-only/dry-run/no-write, write nothing, including scratch files. A no-dispatch request permits
  issues under `ai-planning` only; it does not authorize implementation. Scheduled, cron or unattended runs
  audit only unless their accepted scope authorizes more.

## Reader audit and publication

1. **Trace first use.** Compare README claims with current package exports, install instructions and
   documented user paths, from host selection to the first supported action. Use registry
   metadata to establish that a package is published; a local manifest does not prove that
   another package is missing. Do not run arbitrary README commands or install packages.
2. **Qualify findings.** File observable reader failures, not design preferences.
   - Example: an install line names a nonexistent published package and the repository
     identifies the supported package. File the mismatch.
   - Include the README location, governing source, user impact, bounded correction and an
     exact validation check with its expected result.
   - A subjective branding preference alone yields no issue.
   - Hold unsupported findings with the missing evidence and resume condition.
3. **Reconcile and publish** through the [single-invocation specialist handoff](../shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff): open and closed issues, PRs and ownership first,
   then native dependencies, with ai-ready last. Group findings that share a fix. Stop after publication and report
   links and held findings, or why no issue is warranted.

## Toolset rules

These apply to an authorized edit. Read [README edit cases](references/readme-edits.md) first
for the full preview and revision procedure.

- **The README is documentation.** Do not drop a safety or policy statement, invent adoption or
  benchmarks, or contradict [docs](../docs-sync/SKILL.md). Keep incoming heading links working.
  After editing, run `python3 <docs-sync-skill-dir>/scripts/docs.py check <repo>` when the
  repository has `docs/roles.json`.
- **First steps first.** Put host selection, the shortest install and a smoke check before
  recovery or contributor detail. Keep consequential warnings visible before installation.
- **Branding restraint.** Prefer a plain heading and real product proof over an invented logo.
  If an invented mark is rejected, remove it instead of making another.
- **Pure SVG by default.** Offer raster art only when an image tool is available and the subject
  needs it. GIF output is opt-in.
- **No unsolicited promotion.** Skip the protocol's step 9 attribution or showcase offer unless asked.
- **Preview what you ship.** Apply the
  [shared GUI decision](../shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence). Render each
  SVG at 900 px and 360 px in light and dark, and the composed Markdown at both widths. Call it
  a local approximation of GitHub. Use relative paths and meaningful `alt` text.
- **Check asset consumers** before you replace a shared image. Put new assets in `assets/readme/`.
- **Delivery stays separate:** use [Git Commit Push](../git-commit-push/SKILL.md) within its authority.
  GitHub About metadata is an external edit that needs its own authority.

Audit the README with the Kit checker, which also follows dark-mode sources and
reference-style images:

```sh
python3 "<beautify-github-readme-skill-dir>/scripts/audit_readme.py" /path/to/README.md
```

## Boundaries

- Use `/impeccable` for product or application UI.

**Done when:** a default audit reports verified issue links and held findings (or none), an audit-only run
reports inline without writes, or the requested edits are complete. Report the mode, files
changed, checks run, what was rendered and any unverified claim.
