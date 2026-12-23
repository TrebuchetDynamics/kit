# Find a design reference offline

Set `library` to the absolute path of `skills/shared/design-references` in Kit.
From any project directory, run the [search script](scripts/search.py) with Python 3:

```sh
python3 -B "$library/scripts/search.py" --name Linear
python3 -B "$library/scripts/search.py" --query 'premium developer analytics'
python3 -B "$library/scripts/search.py" --query developer --facet appearance=dark --facet components=terminal
```

- `--name` requires the complete name or alias. `Linear` and `Linear App`
  resolve to `linear.app`; `Line` does not. A slug alone is not a lookup key.
- `--query` ranks by the number of distinct query tokens found in names,
  aliases and facet values, then by slug in ascending order. Both modes ignore
  case and split on punctuation and whitespace. Name lookup preserves word order.
- Repeat `--facet KEY=VALUE` to require **all** filters, even for the same key.
  Use exact values from `vocabulary` in [index.json](index.json) for `category`,
  `style`, `density`, `typography`, `color`, `components`, `appearance` and
  `use_cases`. Filters alone never earn a match.

## Read the evidence

The JSON `matches` array contains up to three results. For `premium developer
analytics`, `clickhouse`, `composio` and `cursor` tie on `developer` alone.
The first result shows exactly what the catalog supports:

```json
{
  "slug": "clickhouse",
  "path": "references/clickhouse/DESIGN.md",
  "matched_tokens": ["developer"],
  "matched_traits": ["category/developer-tools"],
  "evidence": {"category/developer-tools": "L387"}
}
```

Resolve `path` relative to `library`. Each matched facet (including filters)
points to a line or inclusive range in that file, counting from 1 including
front matter. Names and aliases point into the index, for example
`index.json#/entries/31/name`. Search ranks from the index alone. For the
results it returns, it checks that each cited line or range endpoint exists
and is not blank. Open only the cited sources you need. These are
[third-party analyses](UPSTREAM.json), not official guidelines. Keep the
project's approved identity.

A miss returns `{"matches": []}` with exit status 0. Invalid input or data
produces a diagnostic on stderr and a nonzero exit. For `invalid facet`, check
`vocabulary` (use `appearance=dark`, not `appearance=night`). For a damaged
index, missing reference or missing evidence, restore the library from the
same Kit package.
