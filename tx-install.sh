#!/usr/bin/env sh
# Install only tx (the tmux session launcher), its completions, tmux.conf and helpers.
# From a checkout:  ./tx-install.sh
# Without one:      curl -fsSL https://raw.githubusercontent.com/TrebuchetDynamics/kit/main/tx-install.sh | sh
# Arguments and TX_*/TMUX_* settings pass through to tmux/install.sh (see tmux/README.md).
# KIT_REF picks the branch or tag to download (default main); KIT_ARCHIVE_URL overrides the archive.
set -eu

case "$0" in
  */tx-install.sh|tx-install.sh)
    here=$(CDPATH='' cd "$(dirname "$0")" && pwd)
    if [ -f "$here/tmux/install.sh" ] && [ -f "$here/tmux/tx" ]; then
      exec sh "$here/tmux/install.sh" "$@"
    fi
    ;;
esac

ref=${KIT_REF:-main}
url=${KIT_ARCHIVE_URL:-https://codeload.github.com/TrebuchetDynamics/kit/tar.gz/$ref}

for tool in tar mkdir; do
  command -v "$tool" >/dev/null 2>&1 || { printf 'tx-install: %s is required\n' "$tool" >&2; exit 1; }
done

work=$(mktemp -d "${TMPDIR:-/tmp}/tx-install.XXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'rm -rf "$work"; exit 1' HUP INT TERM

printf 'tx-install: downloading %s\n' "$url" >&2
if command -v curl >/dev/null 2>&1; then
  curl -fsSL "$url" -o "$work/kit.tar.gz"
elif command -v wget >/dev/null 2>&1; then
  wget -q -O "$work/kit.tar.gz" "$url"
else
  printf 'tx-install: curl or wget is required\n' >&2
  exit 1
fi

mkdir "$work/src"
tar -xzf "$work/kit.tar.gz" -C "$work/src" --strip-components=1
if [ ! -f "$work/src/tmux/install.sh" ] || [ ! -f "$work/src/tmux/tx" ]; then
  printf 'tx-install: %s has no tmux/install.sh and tmux/tx\n' "$url" >&2
  exit 1
fi

sh "$work/src/tmux/install.sh" "$@"
