#!/usr/bin/env bash
# One entry point: install the newest Orbi release, tx, Pi-Bolt and the Claude Code, Codex and Pi integrations
# with live progress by default; --verbose adds helper commands and Orbi detail, --menu selects items.
# `install.sh update` runs the same items as an in-place update of what is installed.
# Live progress and terminal colors: scripts/install_menu.py. See: install.sh --help
set -euo pipefail
if ! command -v python3 >/dev/null; then
    echo 'Kit requires Python 3.11 or newer. Install python3 and retry.' >&2
    exit 127
fi
script_dir=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
exec python3 "$script_dir/scripts/install_menu.py" "$@"
