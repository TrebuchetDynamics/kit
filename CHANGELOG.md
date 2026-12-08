# Change history

Use Git history for past changes. This repository does not keep completed-task reports or a duplicate task archive.

Current behavior and requirements are documented in [the product specification](docs/project.md), [the reference](docs/reference.md) and [the runbooks](docs/installation.md). Unfinished work belongs in GitHub Issues, with Orbi as the delivery owner. Preserved local records are recovery evidence, not an executable backlog.

Source commits, installation and live qualification are distinct; removing historical records proves none of them.

## Unreleased

- **`/impeccable` is the default UI skill; `/ui-taste` and `/unslop` are removed.**
  UI work that names no design skill now uses `/impeccable`, and a bare
  `/impeccable` publishes UI findings as GitHub issues, which was `/unslop`'s job.
  Kit's own UI Taste rules and its three validation references moved into the
  Impeccable wrapper. Unslop's review order and direction brief now live in the
  [shared UI findings handoff](skills/shared/UI-FINDINGS.md), with their CC BY 4.0
  attribution. Kit has 49 skills and Pi registers 62 commands.
- **Hermes support removed.** Kit now installs into Claude Code, Codex and Pi (through
  Pi-Bolt), plus `tx` and the Orbi CLI. The Hermes plugin, its Telegram menu policy,
  fleet setup and update bundles, `install-plugins.sh`, `install-skills.sh`,
  `plugins/` and the `install.sh` Hermes item and flags (`--hermes-home`,
  `--bundle-only`, `--no-reload`, `--yes-deps`) are gone. `./install.sh --only hermes`
  fails with "Kit no longer supports Hermes". An earlier Hermes install is left
  unchanged; see [removal](docs/uninstall.md#earlier-hermes-installs).
- **Quieter installer output.** Step contracts and helper commands print only with
  `--verbose` or `--dry-run`; the default `services` summary hides routine notes.
