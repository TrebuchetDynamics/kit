---
name: update-kit
description: "Refresh Kit from upstream and rerun the installer."
disable-model-invocation: true
license: MIT
---

# Update Kit

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Run only after explicit invocation.

1. **Preview branch.** For read-only, questions-only or dry-run requests, run only the helper's
   `--dry-run` with the applicable flags, show the path and argv, and stop. Remote revision, host
   availability and activation are `NOT_CHECKED`. No clone, fetch, lock or host probe.
2. **Explain the effects** before a real run:
   - The default covers all available components, may bootstrap Pi-Bolt and may
     restart only proven affected active integrations. A healthy unchanged rerun restarts nothing.
   - Selecting Orbi stops, updates and restarts verified local deployments, except ones stopped with
     `/orbi stop` or `/orbi pause`. A full refresh still interrupts finishing workers.
   - Pi-Bolt is the only Pi harness Kit installs, never stock Pi.
   - An explicit no-restarts restriction cannot be honored. Refuse it before any change; never
     translate it into weaker flags.
3. **Use the owned source only:** `${XDG_DATA_HOME:-$HOME/.local/share}/kit/source`, cloned from
   `https://github.com/TrebuchetDynamics/kit.git`, branch `main`. `XDG_DATA_HOME` must be absolute.
   Never substitute the current project, a developer checkout, `/tmp` or a plugin cache. Keep the source
   after installation, because installs can link to it. Unknown ownership holds the run.
4. **Forward flags literally** as separate argv: `--only`, `--skip`, `--all`/`--full`, verbosity and
   color. The menu cannot be previewed here, so use an explicit selection. Add no consent, sudo,
   activation or restart flags.
5. **Execute** [the helper](scripts/update_kit.py) from this loaded skill's folder, never cwd. It
   needs Python 3.11+ on Linux/macOS, Git, bash and lsof:

   ```text
   python3 -B <this-skill>/scripts/update_kit.py [literal caller flags]
   ```

   It fast-forwards the source and runs `bash install.sh update --no-pull` once, even at an equal
   SHA. On a hold, preserve edits, history and staging evidence: never reset, stash, clean, force,
   adopt or delete the source.
6. **Report** the source path, old and final SHA, each component's outcome and the exit code.
   Partial successes stay installed: retry only the reported failures and do not claim a rollback. Missing hosts follow the
   [suite installer contract](../../docs/installation.md#full-suite-from-a-checkout). Tell the user
   to reload the agent session.

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| The current checkout is more convenient. | Only the dedicated persistent source is updater-owned. |
| Same SHA means nothing to do. | Host installation can be stale; rerun the installer. |
| A successful install proves the session is updated. | Reload and live checks are separate evidence. |

## Red Flags

- Another checkout or cache is used, or dirt is repaired with force.
- Partial failures or ownership uncertainty are hidden from the report.

## Boundaries

- Use `/ask-kit` to choose a skill, `/plan-with-me` for repository plans and `/orbi` for one
  deployment. Suite Orbi refresh follows [installer selection](../../docs/installation.md#orbi-cli).

**Done when:** a preview shows the path and arguments, an update reports source, installer and
reload results separately, or a refusal names the blocker and repair under the
[Definition of Done](../shared/DEFINITION-OF-DONE.md). Unrun live facts remain `NOT_CHECKED`.
