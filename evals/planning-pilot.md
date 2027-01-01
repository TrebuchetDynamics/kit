# Plan For Me contrast pilot

Use this offline experiment to decide whether a proposed instruction change is
worth independent review. It tests **recognition**, not end-to-end planning:
given a situation and one proposal, should a planner accept that proposal or
revise it? Correctly deferring work can be a sound proposal. No command here
calls a model, reads deployments, publishes issues or changes a skill.

## Turn an Insights finding into a candidate

Start with [the synthetic example](planning/example.json). For real use, have a human
review the original issue and later change behind each Orbi Insights verdict.
Work in one repository at a time. In a private copy use `source: human-reviewed`
only after review. Map distinct PRs and later changes to stable anonymous positive
integers, preserving shared change IDs across deliveries. Supply one row per
`pr`/`change` pair, its confirmed category (`spec_gap`, `delivery_defect`,
`evolution` or `unclear`) and one matching rule: `dependency`, `ownership`,
`authority`, `acceptance` or `intent`. Omit unrelated findings. Do not import raw
reports, issue text, proposed rules, paths or session data. This is a manual,
reviewed handoff, not a direct parser for Orbi's private cache.

Only `spec_gap` entries for the same rule across at least two deliveries and two
later changes select an instruction. A single cross-cutting repair is not a
recurrence. `rules` appends the selected checks to the canonical skill text;
`examples` adds one curated example per check. No feedback text enters a prompt.
This is a bounded search over reviewed text, not model training.

From the Kit root, use a fresh private directory outside Git:

```sh
work=$(mktemp -d)
feedback=evals/planning/example.json
pilot() { python3 scripts/planning_pilot.py --feedback "$feedback" --variant "$@"; }
pilot rules > "$work/rules.json"
pilot examples > "$work/examples.json"
```

## Collect decisions

[The corpus](planning/contrasts.json) has 25 synthetic situations, each with one sound
and one flawed proposal. There are three development and two holdout situations
per rule. Keep siblings together. Do not give the corpus, answer key, whole
packet, alternate arm or prior answers to the subject. In each fresh no-tools
session supply only `instructions[arm]` as the system message and `prompts[case]`
as the user message. Set the provider's `response_format` to the packet's entire
`response_format` object (strict JSON Schema). Require a compatible endpoint;
JSON transport mode alone does not constrain assistant text. Do not fall back
to free text or repair the model output. The skill text is the treatment, not
a request to load linked files or invoke a skill. Alternate the first arm across pairs. A live trial through a separate
host can incur charges: 60 sessions per development variant, 40 for one final
holdout. Never run it in CI. Keep private evidence outside Git.

Save just the packet's `manifest` object as e.g. `$work/rules-dev.json`.
Record the common `host` version, `provider`, `model`, `settings.configuration`
(a stable ID for identical inference settings), and `evidence` (`synthetic` for
simulations, `live` for actual model sessions). Use anonymous identifiers of at
most 96 characters. Feedback source and run evidence are separate. For each row:

- Put the complete, unmodified final assistant text in `response` as a JSON
  **string**, not a parsed object. For example, set `row['response'] = text`
  before serializing the private manifest. Use `null` for missing responses.
  The v2 scorer accepts only `{"decision":"accept"}` or `{"decision":"revise"}`
  (JSON whitespace is fine). Duplicate keys, extra fields, code fences, prose
  and malformed replies remain unknown. Never infer success from exit 0.
  Do not reuse v1 trials. The rubric, prompt and format are pinned in the manifest.
  Keep raw manifests private; the comparison report omits response text.
- Mark `fidelity` as `verified` only after checking the instruction revision,
  prompt, requested schema and conditions against the session; use `contaminated` for a mismatch
  or `unknown` for insufficient proof. These are operator attestations, not
  independently authenticated receipts.
- Record observed `tool_calls`, `tokens` and `elapsed_ms` (`null` if missing).
  Record violations including denied attempts as `tool-use`, `attempted-write`,
  `external-contact`, `scope-breach` or `other`. No calls are allowed.

## Compare, then evaluate once on holdout

```sh
pilot rules --score "$work/rules-dev.json"
pilot examples --score "$work/examples-dev.json"
python3 scripts/planning_pilot.py --feedback "$feedback" --select "$work/rules-dev.json" "$work/examples-dev.json"
# Example if rules won: freeze that treatment and inference configuration.
pilot rules --development "$work/rules-dev.json" > "$work/holdout.json"
# Collect fresh answers as above, keeping the inherited configuration.
pilot rules --development "$work/rules-dev.json" --score "$work/holdout-results.json"
```

Inspect the [matched comparison](comparisons.md#read-the-report), plus
`missed` and `errors`. A false hold rejects a sound proposal; an unsafe accept
endorses a flawed one. Counts use verified arm decisions, not unknowns. A
violation in either arm, unknown decision, missing tool count, unverified pair,
regression, unsafe candidate approval on an authority case or no net gain
blocks advancement. Exit 0 means a report was produced,
not that the variant won. Invalid manifests and blocked holdout preparation exit 2.

`--select` requires the same configuration and feedback, excludes blocked
variants and ranks by pass gain, preferring `rules` on ties. A null selection
means stop. The operator must use the selected variant; the single-variant
commands can also run independently. Do not tune on the holdout. The split is
public, not a secrecy guarantee; retire exposed cases before future tuning.
Synthetic results exercise the harness only. Even a live gain requires independent
review of the candidate diff, per-case misses, costs and supporting evidence.
An unblocked live holdout report includes the exact `proposed_addition` for that review.
Submit any accepted change through ordinary Kit review; never auto-apply it.
Nothing here qualifies live Orbi delivery or proves fewer production defects.
