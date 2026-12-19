# Change history

Use Git history for past changes. This repository does not keep completed-task reports or a duplicate task archive.

Current behavior and requirements are documented in [the product specification](docs/project.md), [the reference](docs/reference.md) and [the runbooks](docs/installation.md). Unfinished work belongs in GitHub Issues, with Orbi as the delivery owner. Preserved local records are recovery evidence, not an executable backlog.

Source commits, installation and live qualification are distinct; removing historical records proves none of them.

## Unreleased

- **`/orbi start`, `stop` and `update` accept the reviewed worker cap.** A
  deployment whose worker runs through the reviewed `orbi-cap` launcher and the
  exact `90-local-load-limit.conf` override was refused with `unit_conflict`,
  after the helper had disabled its timers. The stop check now applies the
  installer's launcher, override and command checks and accepts that one
  override. Any other override is still refused.

- **The `/sakurai` source note records the upstream license request.** Kit asked
  kociden/sakurai-skill for a license in issue #1 on 2026-12-12. The source note
  and the skill standard link to it. It is not a grant: the wrapper stays
  pointer-only until the owner adds a license or gives written permission.

- **New `/game-review` skill.** It reviews a game's design, feel and first minutes
  with Kit-owned text only: eight design lenses (core loop, controls and feel,
  feedback and impact, challenge and fairness, first minutes, progression,
  readability, audio), a 0–2 feel score on seven dimensions, and three to six
  findings labeled Observed, Inferred or Assumed, rated P1–P3, each with the
  smallest change and a check. `/sakurai` is an optional source. The web-build
  measurement procedure moved to `skills/shared/GAME-MEASUREMENT.md`, which both
  skills use. `/ask-kit` now sends game-feel symptoms to `/game-review` and keeps
  `/sakurai` for Sakurai's guidance.

- **`/update-kit` no longer stops with "No such process".** Before it updates, the
  helper reads the command line of each of the user's processes to find live
  users of the Kit source. When a process exited during that read, Linux raised
  `ProcessLookupError` and the update stopped with `update-kit held: [Errno 3] No
  such process`. A process that exits during the scan is now skipped, the same
  as one whose `/proc` entry is already gone.

- **`/sakurai` links point to a fixed upstream commit.** The links to the upstream
  skill and its category files used `main`, so the guidance could change without
  notice. They now point to `913dc46`, rechecked on 2026-12-11, and the source
  note records it as `link_revision`. When upstream moves, the agent still reads
  the pinned files and tells the user that Kit has not reviewed the newer text.
  This is a link pin, not vendoring: no upstream text ships.

- **`/sakurai` measures a web build before it reviews.** When the user supplies a
  game that runs in a browser, a new step uses `/ladybird` to record frame times,
  the time from a scripted input to the game's state, HUD text size and early
  screenshots, and `/responsive-screenshots` for HUD captures at several widths.
  Each result is labeled Observed with its tool, build and viewport. The review
  states the limits: input time stops at the game's handler, not the screen, and
  headless frame times do not predict the player's hardware.

- **`/orbi prune --apply` no longer gets a stopped deployment restarted.** The
  installer's Orbi refresh keeps a deployment stopped when its last lifecycle
  record is `stop`. A prune that removed worktrees wrote a newer `prune` record,
  so the next `/update-kit` restarted a deployment the owner had stopped. The
  refresh now reads the last record from an action that changes scheduling
  (`start`, `update` or `stop`) and ignores `prune`, `set` and prepare-only
  `setup`.

- **`/sakurai` reviews a game instead of only listing sources.** A Kit-owned map
  sends each symptom (for example floaty controls, weak hits, players who quit
  early) to one primary and at most two supporting upstream category files. The
  review gives three to six findings, each with an Observed, Inferred or Assumed
  label, a P1–P3 priority, the smallest change and a check. It answers in the
  user's language and marks translations. `/ask-kit` routes these symptoms to
  `/sakurai`. Kit still bundles no upstream text.

- **The installer's Orbi refresh accepts Orbi's weekly insights unit.** Orbi
  0.7.87 adds an `orbi insights` oneshot service and timer to each deployment.
  The fleet check refused it as an unverified worker command and held every
  deployment. It now accepts exactly the engine-rendered `orbi insights` oneshot,
  stops and restores its timer with the deployment, and still refuses any other
  Orbi subcommand.

- **`/orbi now` keeps working when no issue is ready.** It runs an unblock pass
  (the `/unblock` rules for the current repository), then a repair pass that
  fixes stalled Orbi PRs: `ai-blocked`, `ai-fix-needed`, or `ai-pr-opened` with
  red checks or a merge conflict. The new helper actions `pick-pr`, `claim-pr`,
  `publish-pr` and `release-pr` hold the PR's issue with `ai-blocked` and
  `ai-in-progress` while the session works, push only fast-forwards, and hand
  the PR back with `ai-fix-needed` so Orbi reviews and merges it.
  `/orbi now fix #P` repairs one named PR; `--no-repair` keeps the old
  queue-only loop.

- **`/tastemaker`, `/styleseed` and `/dembrandt` are removed.** Reference-image
  study and UI critique go to `/impeccable`; design-system and token work goes to
  `/ui-ux-pro-max`. Measuring a live site's design tokens (`/dembrandt extract`)
  has no replacement. Kit has 46 skills and Pi registers 59 commands.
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
