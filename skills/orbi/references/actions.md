# Orbi actions: fleet update, prune, set, version

Branch-only detail for four `/orbi` actions. [SKILL.md](../SKILL.md) owns the
routing, authority and receipt rules; load this page only for the action you run.

## Fleet update

Forward literal `update all` from any directory with only its listed flags.
The helper discovers the same local configs as `status all` and uses each config's
own checkout. It lets workers finish without stopping them and restores verified
running or stopped scheduling after a successful update or a drain timeout. The
shared drain budget is 120 minutes unless `--wait-minutes MINUTES` is supplied.
Relay each deployment's version, scheduling and drift, including pending rows and
their bound repair commands. See [fleet update recovery](lifecycle.md#fleet-update).

## Prune

Forward `prune [--apply] [--json]`. On Linux, preview is the default. Both modes
fetch the configured base for worktree checks; only explicit `--apply` removes
verified finished task worktrees and stale unloaded user templates. Relay why
worktrees stayed and the estimated bytes freed. See
[prune safety checks](lifecycle.md#prune).

## Change slots or model

```text
/orbi set sdrhf slots 1
/orbi set sdrhf model PROVIDER/MODEL [THINKING] [--allow-metered]
/orbi setup 6.3 astra --dry-run
/orbi setup 6.3 astra
/orbi setup model 6.3 astra
```

Select a prepared local deployment by a unique unit name prefix, repository
name, or path to its `orbi.toml`. Use the exact config path if a name is
ambiguous. Slots must be a positive integer from 1 to 5, the supported Orbi
scheduler range. Omit `THINKING` to
keep the saved value, or pass `off`, `minimal`, `low`, `medium`, `high`, `xhigh`,
or `max`.

Public `setup VERSION VARIANT` selects `openai-codex/gpt-VERSION-variant`.
Public `start VERSION VARIANT` is the same request. Accepted spellings include
`6.3 astra`, `v6.3 astra`, `gpt 6.3 astra`, `gpt-6.3 astra`, `6.3-astra`,
`gpt-6.3-astra` and `openai-codex/gpt-6.3-astra`.
Use the current repository or pass `--repo-dir PATH`. Add `--dry-run` to
preview the selection without writes.

- With no deployment, the helper [verifies the Pi catalog](lifecycle.md#first-deployment-provider-bootstrap)
  and prepares the requested model before starting. Add `--prepare-only` to leave scheduling off.
- With an existing Codex deployment, the helper preserves scheduling. If the
  selection and catalog already match, it skips backups and timer changes.
  A preview reports `needs_change` and `catalog_import`.
- `setup model VERSION VARIANT` (also `start model …` or `model …`) always
  requires an existing Codex deployment. It runs `set` and accepts neither
  preparation nor preview flags. A selection that already matches is reported
  `unchanged` without backups or timer changes.

Neither form accepts `--resume-setup`, `--allow-metered` or bootstrap selectors.
For a different provider on an existing deployment, use
`set DEPLOYMENT model PROVIDER/MODEL [THINKING]`.

Unexpected setup operands return `invalid_operands` (exit 2) without changes.
The message names the operands and the fix lists the accepted forms. `--json`
returns `error.mutated: false`; text mode omits the argparse usage block.

Existing deployments use their catalog first. For a missing model on the
same standard Codex route, the helper checks `~/.pi/agent/models-store.json`.
Only one matching Pi entry with the same provider, endpoint, protocol and
valid limits can extend the deployment-local `.orbi/pi-providers.json`.
Unknown models, incompatible entries and shared catalogs stay unchanged.
The helper backs up the local catalog before appending the model under the
deployment lock. Report `change.catalog_backup` alongside the config backup.

A move from a subscription provider to a metered provider (such as OpenRouter)
requires explicit `--allow-metered`. It also applies to an explicit metered
provider on first setup/start. A deployment's optional `allowed_providers`
list in `orbi.toml` still applies, even with the flag. Status marks metered models.
See [provider selection policy](lifecycle.md#provider-selection-policy).

Like `update --wait`, `set` pauses owned timers and gives workers up to 30 minutes
to finish without stopping them. If they don't finish, scheduling stays paused and
the config is unchanged. Under the same lifecycle lock, the helper saves the old
config as `orbi.toml.bak-<UTC timestamp>` beside the config before replacing it
atomically. It validates the new config without syncing or changing the engine
pin. Running scheduling resumes with only the configured timers; stopped
scheduling stays stopped. Mixed or unknown scheduling is refused. The receipt
shows old and new values and the backup path. If applying fails after the write,
preserve the backup and inspect the failed step before retrying; there is no
automatic rollback.

## Deployed engine version

`version [--repo-dir PATH] [--config PATH] [--json]` reads only the selected
deployment identity and engine evidence on Linux/macOS. Pass `version` unchanged
in one helper invocation. It does not run full status, bootstrap, scheduler, worker,
queue, authentication or network probes, acquire a lock or write files. There is
no `version all`; mutation/bootstrap selectors (including `--dry-run`) are refused.
No deployment means unconfigured. An observed revision is not a verified release;
unverifiable pin, manifest or clean source means unknown with a reason.
