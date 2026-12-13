# Measured planning configs

1. **Define the metric.** Split independent failure modes. For each, record the
   source revision, inputs, baseline, target and units. Fix the case identities
   and count so removing a check cannot improve the score.
2. **Check the controls.** Include a valid path beside each refusal test.
   A system that refuses everything must fail the valid path. Count a triggered
   effect sentinel as an attempted effect even if it raises an exception.
3. **Verify within scope.** Inspect each Verify and Guard command before a
   dry run against pinned source. Skip commands that exceed the caller's limits.
   Read-only excludes setup and scratch writes. Mark each unrun check unvalidated.
4. **Interpret results.** Parse the structured result and accept only documented
   exit states. Report process exit separately from the metric. Exit zero can
   still carry failures. Stop a command chain on failure. Worker states and
   pending decisions measure the handoff only. Preserve owner gates.
5. **Return the configuration.** Include the sanitized commands and variables.
   In writable scope, save self-contained configurations and harnesses with the
   durable research owner. For read-only requests, return them inline.
