#!/bin/sh
set -eu

usage() {
    echo 'Usage: search.sh "search terms"' >&2
    exit 2
}

[ "$#" -eq 1 ] || usage
case "$1" in
    *[![:space:]]*) ;;
    *) usage ;;
esac

# Wigolo parses leading -- as an option before trimming positional queries.
set -- search " $1" --max-results=5 --read=2 --json
if command -v wigolo >/dev/null 2>&1; then
    exec wigolo "$@"
fi

if ! command -v npx >/dev/null 2>&1 ||
   ! node -e 'process.exit(Number.parseInt(process.versions.node, 10) >= 22 ? 0 : 1)' 2>/dev/null; then
    echo 'Wigolo search needs Wigolo MCP, the wigolo CLI, or Node.js 22+ with npx.' >&2
    exit 127
fi

# Keep npm away from the invoking project's dependencies and .npmrc.
work=$(mktemp -d)
trap 'rmdir "$work" 2>/dev/null || :' EXIT
(cd "$work" && npx --yes wigolo@0.4.0 "$@")
