---
name: graphify
description: "Trace code relationships in a local Graphify graph."
disable-model-invocation: true
---

# Graphify

Read the [host contract](../COMMON.md), then use this host's native terminal and file
tools. Graphify maps a project into a local graph; you query that graph instead of
reading many files. This adapter is Kit content that calls the official Graphify
CLI. It does not bundle, install or configure Graphify. Where the official `/graphify`
skill is installed, that skill builds the graph; this workflow owns the
Kit scope, evidence, limit and reporting rules that follow.

Apply [Ponytail](../../../skills/shared/PONYTAIL.md) within scope and [communication rules](../../../skills/shared/COMMUNICATION.md) to replies.

## Preconditions

- A read-only request builds nothing and writes nothing. If no usable graph
  exists, report the gap and use source search.
- Require the `graphify` command. The PyPI distribution is `graphifyy` and needs
  Python 3.10+. Detect it with a shell lookup and record `graphify --version`.
- Do not install the tool, change host settings, add hooks or call a model from this
  workflow. When the command is absent, report the missing tool and continue with
  text search. A user can install it with `uv tool install graphifyy`.
- Never run `graphify hook install` or `graphify <agent> install` here; they write
  repository or agent configuration outside this workflow's authority.

## Build or reuse a graph

1. Read repository instructions. Inspect existing output and run
   `GIT_OPTIONAL_LOCKS=0 git status --short --branch` to avoid refreshing the
   index during inspection.
2. Reuse `graphify-out/graph.json` only with readable `graph.schema_version` and
   `graph.graphify_version`. Compare `built_at_commit` to `git rev-parse HEAD`
   and check local changes even when the revisions match. For different revisions,
   include the intervening changes. Verify each queried node's `source_file` is
   untouched by the combined changes. Treat missing versions, unknown changes
   or changed nodes as stale. Check actual key names for the installed release.
3. If reuse passes, skip extraction and verify the existing graph in step 4.
   Otherwise, when writes are allowed, build code-only output. Parsing is local
   and deterministic. It needs no key.

   ```sh
   graphify extract . --code-only --out <ignored-directory>
   ```

   Use one repository or folder, add `--exclude` for large unrelated trees, and keep
   the run bounded. Keep one shared graph per repository: the first need builds it and
   other readers query it with `--graph`; do not rebuild a graph another worker is
   building or reading. Do not request a semantic pass or network call unless the user
   asks for it.
4. Verify the result before use: a nonempty `graph.json`, `nodes` and `links` counts
   read from that file, its schema and tool version, and `graphify --version`. Each
   link carries `relation` and `confidence`. Empty output is not a map.

## Declared state

A graph is never perfectly current. Report the state defined in the
[shared contract](../../../skills/shared/COMMON-CONTRACT.md#graph-state), and reach it
from these facts:

- `graphify_fresh` requires readable versions, a matching revision or verified
  unchanged queried inputs, nonzero node and link counts and a recorded tool
  version. Check the working tree too. A matching commit alone misses local edits.
- `graphify_stale` or `graphify_partial` for an unresolved revision mismatch, an unknown or changed
  node in the queried scope, uncommitted or excluded files, or an integrity warning.
- `graphify_unavailable` for a missing command, missing skill or failed extraction;
  include the exact failure.

Freshness is a statement about the inputs a graph represents, never proof that its
edges are correct. Coverage gaps such as unsupported languages and zero-symbol files
belong in the report under every state.

## Query instead of wide reading

| Purpose | Command |
| --- | --- |
| One node with its neighbors | `graphify explain "<node>"` |
| Shortest connection between two nodes | `graphify path "<A>" "<B>"` |
| What depends on a node | `graphify affected "<node>" --depth 3 --relation calls` |
| Scoped answer to a question | `graphify query "<words>" --budget 2000` |
| Most connected nodes | `graphify god-nodes --top 10 --json` |

`query`, `path` and `explain` exit `0` with an answer, `3` when a name matches
several nodes and `4` when no node matches. On `3`, choose one printed candidate; do
not guess. `path` can also exit `0` and report that no directed path exists; add
`--undirected` only when direction is not part of the question. Pass
`--graph PATH` to read a graph outside the default location.

## Evidence rules

- `EXTRACTED` edges are explicit in the source. `INFERRED` edges are resolved by
  Graphify and are not runtime proof. Source line numbers can be stale.
- A graph is orientation, never proof of behavior, usage or deadness. Verify each lead
  in live source: callers, imports, re-exports, public entrypoints, runtime discovery,
  strings, configuration and tests.
- Do not commit `graphify-out/`, caches or absolute local paths. Never rewrite tracked
  files, ignore rules or settings to make a scan pass.
- Graph counts, query output and a rendered `graph.html` are not test, security
  or runtime evidence.

## Boundaries

- Absent inbound edges do not prove unreachable code. For a deletion assessment,
  follow [`/unused-code`](../../../skills/unused-code/SKILL.md), including its
  ownership boundaries and post-delete checks.
- Resolve tool and repository permissions before extraction. Fall back to
  source search when a graph cannot be used.

## Report

For a caller diagram, show `caller → callee` inline and cite the source for
each verified edge. Label inferred edges separately. If the graph is missing
or stale, show only what source inspection confirmed and name gaps.

State the declared state and which reuse condition it rests on, the scope, the command
and tool version, the graph path and source revision, node and link counts, the queries
with their exit codes, verified findings, coverage gaps such as unsupported languages
or zero-symbol files, and any stale or mixed-state input. Separate what the graph
returned from what the source confirmed. Do not claim dead code, runtime behavior or
effort savings from the graph alone.

**Done when:** the report distinguishes graph leads from source-confirmed
findings and names the graph state, coverage gaps and unresolved questions.
