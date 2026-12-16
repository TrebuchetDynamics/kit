# Opt-in paired Pi-Bolt planning trial

Use this trial to compare Plan For Me enabled and disabled on the same disposable
line-counter task. It does not replace the [two-planner smoke](README.md#opt-in-local-planning-smoke-pi).
The offline tests use fake Pi; no live model result or skill gain is implied.

## Run a pair

From a clean Kit checkout on Linux or macOS, use Python 3.11+, Git, Pi-Bolt and an
already authenticated provider. Use exact provider and model IDs, not model
patterns. Choose a path that does not yet exist under an existing private parent
outside Kit, the agent settings directory and version control:

```sh
timeout --signal=INT 300 python3 scripts/skill_trials.py --provider PROVIDER_ID --model MODEL_ID \
  --timeout 120 --repeats 1 --output-dir /path/to/private/new-trial
python3 scripts/skill_compare.py --input /path/to/private/new-trial/comparison.json
```

The first command is **live and may cost money**. It runs two sessions per pair,
with 1–5 pairs allowed. The timeout is per session, not a dollar or token cap;
each session can make multiple billable model requests, and a timed-out request
may still be billed. The local `--version` check has its own ten-second limit.
If you change the budget, allow enough time in the outer `timeout` for all arms
plus setup and cleanup (`gtimeout` with GNU coreutils on macOS).
Use `--pi` to select a trusted executable, `--agent-dir` to select the existing
agent directory (otherwise `PI_CODING_AGENT_DIR` or `~/.pi/agent`), and `--thinking`
to select the same thinking level for both arms (default `low`). `--synthetic`
labels a fake-Pi run; it does not block network or billing if you point it at a
real host. Do not run live in CI.

Each arm starts in a new Git fixture with a separate agent directory. Both get
the same task, settings and `read` tool. The baseline disables skills; the
candidate explicitly loads Kit's adapter and prepends `/skill:plan-for-me` to the
shared task. Odd repeats run baseline first; even repeats run candidate first.
The comparison hashes the task *before* the prefix, and fingerprints fixture
content without generated `.git` metadata. Mutation checks use the full fixture
snapshot, including `.git`. The candidate revision is the checkout's Git HEAD;
a dirty checkout would make that ID misleading.

## Inspect the evidence

The output directory is created private (mode `0700`) and cannot be inside a
Git worktree. Each `REPEAT/ARM/` has
`session.jsonl`, `stderr.txt`, `final.txt`, `receipt.json`, and the disposable
fixture and agent directories. The CLI retains both arms even on failure; it
exits 1 if any arm fails, is unknown, or has unverified fidelity. You can still
run the offline comparator. If the output path is occupied, the CLI exits 2
before starting Pi; choose a new path rather than overwriting evidence. There
is no runner retry. Pi's automatic retry, compaction and cache warming are disabled.

- **Common task outcome:** both arms need a successful `README.md` read and a
  completed answer without edits, commands, other non-read tool attempts or
  fixture mutations. The answer should explicitly assume how the input path is
  supplied (`positional argument` or `--file option`) and how whitespace-only
  lines count (`skip` or `count`). The automatic check recognizes one requested
  assumption line for each input and a nonempty `Plan:` line. Ambiguous,
  duplicate or differently formatted choices, or a missing plan line, remain
  `unknown`. A pass measures those observable requirements, not semantic quality.
  Read the answer to assess whether the plan is bounded and follows the assumptions.
- **Treatment fidelity:** inspect the original tool starts and results. A control
  that successfully reads a `SKILL.md` is contaminated. A completed candidate
  must successfully read the canonical `skills/plan-for-me/SKILL.md` before its
  answer; loading or reading the adapter alone is not enough. Check the model
  and provider recorded on completed assistant messages: Pi can resolve a fuzzy
  model name, but a different ID contaminates the run. An incomplete or unreadable
  trace may leave fidelity unknown. The comparator excludes unverified pairs from
  the effect estimate even when their independent task scores are available.
- **Measurements:** tool calls count observed `tool_execution_start` records;
  denied non-read requests can still be violations without a start. Elapsed
  milliseconds use the local monotonic clock around the Pi process, including
  timeout cleanup. Tokens sum reported `usage.totalTokens` from completed
  assistant messages only when all totals are available for a completed trace.
  Missing usage stays `null`; do not treat it as free usage. See the
  [comparator report](comparisons.md#read-the-report) for denominators.

Keep raw evidence outside Git. Neither the trial nor the offline comparator
publishes anything. Before sharing any derived figures, inspect for secrets and
keep only sanitized metadata. A small set of local sessions does not qualify
live delivery or measure general planning quality.

## Change one treatment at a time

The generated `comparison.json` is for `axis: skill`, with one ordered direction
(disabled → enabled) for all repeats. Do not pool different models, revisions,
settings, or synthetic and live rows in that file. Keep each rerun in fresh
output. To compare two versions of the skill or model, use the **enabled
candidate rows** from the separate reruns:

- For `axis: revision`, run from the two pinned Kit revisions using the same
  host, provider, model, task and rubric. Keep the two different enabled
  `skill_revision` values.
- For `axis: model`, keep the enabled `skill_revision` fixed and change only
  `--model` (same provider, host, settings, task and rubric).

Copy the matching rows into a new private manifest with the matching axis.
Pair on `skill`, `case` and `repeat`, checking the task and fixture hashes and
allowed tools. Relabel the first treatment's enabled rows `baseline` and the
second's `candidate`; retain each row's original outcome, violations and
fidelity. Do not use the disabled rows for these axes. Keep a single ordered
old-to-new direction in each file. For a timing comparison, avoid grouping all
runs for the first treatment before the second: interleave fresh one-pair reruns.
Assign a distinct repeat ID to each matched pair of enabled rows in the derived
manifest, since each one-pair rerun starts at repeat 1. See the
[manifest contract](comparisons.md#prepare-one-experiment).

## Isolation limits

The trial uses fresh settings, disables session persistence and automatic
resource discovery (including context files, extensions, MCP and skills), and
ignores project-local settings. It reuses existing `auth.json` and `models.json`
through links when present. Pi may refresh linked authentication, potentially
updating the existing auth file. No login or service change is performed.

This is not a filesystem, credential, process or network sandbox. The `read`
tool can read beyond the fixture, the process inherits the caller's environment,
and offline startup flags do not block model requests. Use a trusted host and a
profile you are authorized to use. Timeout cleanup kills the Pi process group
before checking the fixture; it cannot catch a process that deliberately leaves
the group. The snapshots detect lasting fixture changes, not transient or
outside writes. Do not use this trial on a real repository task.
