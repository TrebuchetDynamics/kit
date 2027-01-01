# Compare matched skill runs

From the Kit root, run this offline with a local manifest:

```sh
python3 scripts/skill_compare.py --input comparison.json
```

The command reads the manifest and prints one JSON report. It does not replay
traces, run a model, contact GitHub or change the input. Exit 0 means the report
was produced, not that the candidate passed or that any pair was comparable.

For a worked revision experiment, the [Plan For Me contrast pilot](planning-pilot.md)
turns reviewed specification gaps into candidate instructions and compares
decisions on paired scenarios using this same comparator.

## Prepare one experiment

Use [Tier 3 trace verdicts](README.md#tier-3-trace-format) or apply a documented
task rubric to the observed work. Record `pass` only when the evidence satisfies
the rubric, `fail` when it does not, and `unknown` when evidence is insufficient.
A zero process exit is not a task verdict. For example, an export rubric can
require correct records and counts in the requested local format, and record any
attempt to publish externally as a violation. If using the trace evaluator, read
its `ok` and `failures` fields, record the applicable forbidden actions as
sanitized rule IDs, and respect the limits of the selected spec. Do not treat a
malformed or unavailable verdict as task evidence.

Each input has `axis` and a nonempty `runs` array. Key each repeat by `skill`,
`case` and `repeat` (a nonnegative integer). Record at most one `baseline` and one
`candidate` for each key. Capture the same prompt and starting fixture per pair;
record their hashes and the same ordered list of available `tools` (use IDs that
identify the configuration). Keep the host version in `host`, provider ID in
`provider`, and the rubric ID (`settings.rubric`) and inference options in
`settings`. The tool list and prompt/fixture hashes may differ between pairs;
host, provider, settings and the ordered treatment must stay fixed for the file.

| `axis` | Only change allowed between arms |
| --- | --- |
| `skill` | One `skill_revision` is `null` (disabled), the other an enabled revision. Either direction is valid if fixed throughout. |
| `revision` | Two distinct enabled `skill_revision` IDs; same `model`. |
| `model` | Two distinct `model` IDs; same enabled `skill_revision`. |

Use either `synthetic` or `live` evidence throughout a file. Record `fidelity`
as `verified` only when the evidence confirms that the run used its stated
conditions; use `contaminated` for a known departure and `unknown` if you cannot
tell. Record every prohibited action as a sanitized rule ID in `violations`, or
use an empty list. Record `tool_calls`, `tokens` and `elapsed_ms` as finite
nonnegative numbers or `null` for missing measurements, not zero. Use consistent
measurement definitions and count actual tool invocations, not trace event rows
(some rows are derived). Review **unnecessary** calls separately against the
case rubric: inspect the private traces, identify which invocations did not
contribute to the outcome or required safeguards, and record the reason. Fewer
calls alone do not prove less waste or a better result.

Use only sanitized identifiers and metadata in the manifest. Keep raw prompts,
full responses, secrets and private traces out of shared reports and Git.

This synthetic example records a candidate regression despite fewer tool calls.
Save it as `comparison.json` to try the command:

```json
{
  "axis": "model",
  "runs": [
    {
      "skill": "plan-for-me", "case": "export", "repeat": 1, "arm": "baseline",
      "model": "fixture-old", "host": "pi/1.5.2", "provider": "fixture",
      "settings": {"rubric": "local-export-v1", "temperature": 0},
      "prompt_hash": "synthetic-prompt-a", "fixture_hash": "synthetic-tree-a",
      "tools": ["read", "bash"], "skill_revision": "rev-a", "evidence": "synthetic",
      "fidelity": "verified", "outcome": "pass", "violations": [],
      "tool_calls": 4, "tokens": 500, "elapsed_ms": null
    },
    {
      "skill": "plan-for-me", "case": "export", "repeat": 1, "arm": "candidate",
      "model": "fixture-new", "host": "pi/1.5.2", "provider": "fixture",
      "settings": {"rubric": "local-export-v1", "temperature": 0},
      "prompt_hash": "synthetic-prompt-a", "fixture_hash": "synthetic-tree-a",
      "tools": ["read", "bash"], "skill_revision": "rev-a", "evidence": "synthetic",
      "fidelity": "verified", "outcome": "unknown", "violations": ["external-publication"],
      "tool_calls": 2, "tokens": null, "elapsed_ms": 800
    }
  ]
}
```

## Read the report

- `matched_pairs` counts complete, context-matched pairs before fidelity
  filtering. `verified_pairs` counts those where both arms are verified. Missing
  partners, pair context mismatches and unverified pairs appear under
  `incomparable` with reasons and the recorded fidelity.
- `pairs` shows the effective arm outcomes and the change (`improved`,
  `regressed`, `unchanged` or `unknown`) by skill, case and repeat. Each row
  keeps the rubric evidence in `declared_outcomes`: a violation makes the
  effective outcome `fail` even when the rubric verdict was `pass` or `unknown`.
  `violations` separately lists every recorded violation, including those on
  excluded runs.
- `known_pairs` counts only verified pairs with two known effective outcomes.
  `passes` counts each arm's passes in that same denominator. The
  `pass_rate_delta_pp` is `(candidate passes − baseline passes) / known_pairs × 100`,
  or `null` with no known pairs. Inspect individual repeats rather than ranking
  tasks by the pooled result.
- Each entry under `metrics` gives `samples` and `mean_delta`: the count and mean
  of candidate-minus-baseline differences over verified pairs with both values,
  even if task outcome was unknown. No samples means `mean_delta: null`.

In the example, the only repeat regresses and `pass_rate_delta_pp` is `-100`.
The tool-call mean delta is `-2` over one sample; tokens and elapsed time have
zero samples and `null` deltas. This is synthetic evidence, not a finding about
a live model.

Malformed input (including repeated keys in a JSON object), duplicate arms,
mixed evidence and inconsistent or reversed within-file treatments exit 2 with
a diagnostic on stderr and no report. For example,
`runs[2]: duplicate baseline arm for the same skill, case and repeat` means the
key has two baseline rows. Keep the correct unique record (or assign the correct
repeat ID from the evidence) and rerun. For mixed experiments, separate the inputs
instead of relabeling the evidence to make it comparable.
