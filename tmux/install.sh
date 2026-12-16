#!/usr/bin/env sh
set -eu

script_dir=$(CDPATH='' cd "$(dirname "$0")" && pwd)

: "${HOME:?HOME is required}"

TMUX_CONF_TARGET=${TMUX_CONF_TARGET:-$HOME/.tmux.conf}
TMUX_HELPER_DIR=${TMUX_HELPER_DIR:-$HOME/.tmux}
TX_BIN_DIR=${TX_BIN_DIR:-$HOME/.local/bin}
TX_BIN_NAME=${TX_BIN_NAME:-tx}
TX_INSTALL_BACKUP=${TX_INSTALL_BACKUP:-1}
TX_INSTALL_COMPLETIONS=${TX_INSTALL_COMPLETIONS:-1}
TX_BASH_COMPLETION_DIR=${TX_BASH_COMPLETION_DIR:-$HOME/.local/share/bash-completion/completions}
TX_FISH_COMPLETION_DIR=${TX_FISH_COMPLETION_DIR:-$HOME/.config/fish/completions}
TX_ZSH_COMPLETION_DIR=${TX_ZSH_COMPLETION_DIR:-$HOME/.zsh/completions}
TX_INSTALL_BASHRC_COMPLETION=${TX_INSTALL_BASHRC_COMPLETION:-1}

verbose=0
if [ "$#" -gt 1 ]; then
  printf 'tmux install: expected one option at most\n' >&2
  exit 2
fi
case "${1:-}" in
  "")
    ;;
  -v|--verbose)
    verbose=1
    ;;
  -h|--help)
    printf '%s\n' 'Kit · tx installer' 'Install the tmux session launcher, profile and helpers.' \
      '  -v, --verbose   Show each file and its destination' \
      '  --print-paths   Print destination settings without installing'
    exit 0
    ;;
  --print-paths)
    printf 'TMUX_CONF_TARGET=%s\n' "$TMUX_CONF_TARGET"
    printf 'TMUX_HELPER_DIR=%s\n' "$TMUX_HELPER_DIR"
    printf 'TX_BIN_DIR=%s\n' "$TX_BIN_DIR"
    printf 'TX_BIN_NAME=%s\n' "$TX_BIN_NAME"
    printf 'TMUX_STYLE_TARGET=%s\n' "$HOME/.tmux/style.tmux"
    printf 'TX_BASH_COMPLETION_DIR=%s\n' "$TX_BASH_COMPLETION_DIR"
    printf 'TX_FISH_COMPLETION_DIR=%s\n' "$TX_FISH_COMPLETION_DIR"
    printf 'TX_ZSH_COMPLETION_DIR=%s\n' "$TX_ZSH_COMPLETION_DIR"
    exit 0
    ;;
  *)
    printf 'tmux install: unknown argument: %s\n' "$1" >&2
    exit 2
    ;;
esac

check_switch() {
  case "$2" in
    0|1) ;;
    *) printf 'tmux install: %s must be 0 or 1\n' "$1" >&2; exit 2 ;;
  esac
}
check_switch TX_INSTALL_BACKUP "$TX_INSTALL_BACKUP"
check_switch TX_INSTALL_COMPLETIONS "$TX_INSTALL_COMPLETIONS"
check_switch TX_INSTALL_BASHRC_COMPLETION "$TX_INSTALL_BASHRC_COMPLETION"
case "$TX_BIN_NAME" in
  ''|.|..|*/*) printf 'tmux install: TX_BIN_NAME must be a file name\n' >&2; exit 2 ;;
esac

timestamp=$(date +%Y%m%d%H%M%S).$$
installed=0
updated=0
unchanged=0
style_kept=0
bash_changed=0

detail() {
  if [ "$verbose" = 1 ]; then
    printf '%s: %s\n' "$1" "$2"
  fi
}

backup_file() {
  target=$1
  if [ "$TX_INSTALL_BACKUP" != "0" ] && [ -e "$target" ]; then
    cp -p "$target" "$target.bak.$timestamp"
    printf 'Backup  %s\n' "$target.bak.$timestamp"
  fi
}

install_file() {
  mode=$1
  src=$2
  dest=$3
  if [ -f "$dest" ] && cmp -s "$src" "$dest"; then
    chmod "$mode" "$dest"
    file_changed=0
    unchanged=$((unchanged + 1))
    detail unchanged "$dest"
    return
  fi
  if [ -e "$dest" ]; then
    backup_file "$dest"
    updated=$((updated + 1))
    action=updated
  else
    installed=$((installed + 1))
    action=installed
  fi
  install -m "$mode" "$src" "$dest"
  file_changed=1
  detail "$action" "$dest"
}

shell_quote() {
  printf "'"
  printf '%s' "$1" | sed "s/'/'\\\\''/g"
  printf "'"
}

sed_replacement_escape() {
  printf '%s' "$1" | sed 's/[&|\\]/\\&/g'
}

install_tmux_conf() {
  src=$1
  dest=$2
  short_path_cmd=$(sed_replacement_escape "$(shell_quote "$TMUX_HELPER_DIR/short-path.sh")")
  git_status_cmd=$(sed_replacement_escape "$(shell_quote "$TMUX_HELPER_DIR/git-status.sh")")
  copy_cmd=$(sed_replacement_escape "$(shell_quote "$TMUX_HELPER_DIR/copy.sh")")
  tmp=$(mktemp "${TMPDIR:-/tmp}/tx-tmux.conf.XXXXXX")
  trap 'rm -f "$tmp"' EXIT
  trap 'rm -f "$tmp"; exit 1' HUP INT TERM
  sed \
    -e "s|~/.tmux/short-path.sh|$short_path_cmd|g" \
    -e "s|~/.tmux/git-status.sh|$git_status_cmd|g" \
    -e "s|~/.tmux/copy.sh|$copy_cmd|g" \
    "$src" > "$tmp"
  install_file 0644 "$tmp" "$dest"
  rm -f "$tmp"
  trap - EXIT HUP INT TERM
}

install_completion() {
  shell=$1
  dest=$2
  tmp=$(mktemp "${TMPDIR:-/tmp}/tx-completion.XXXXXX")
  trap 'rm -f "$tmp"' EXIT
  trap 'rm -f "$tmp"; exit 1' HUP INT TERM
  TX_COMPLETION_COMMAND=$TX_BIN_NAME "$script_dir/tx" completion "$shell" > "$tmp"
  install_file 0644 "$tmp" "$dest"
  rm -f "$tmp"
  trap - EXIT HUP INT TERM
}

install_completions() {
  [ "$TX_INSTALL_COMPLETIONS" = "1" ] || return 0

  mkdir -p "$TX_BASH_COMPLETION_DIR" "$TX_FISH_COMPLETION_DIR" "$TX_ZSH_COMPLETION_DIR"
  install_completion bash "$TX_BASH_COMPLETION_DIR/$TX_BIN_NAME"
  bash_changed=$file_changed
  install_completion fish "$TX_FISH_COMPLETION_DIR/$TX_BIN_NAME.fish"
  install_completion zsh "$TX_ZSH_COMPLETION_DIR/_$TX_BIN_NAME"

  bashrc="$HOME/.bashrc"
  if [ "$TX_INSTALL_BASHRC_COMPLETION" = "1" ] && [ -f "$bashrc" ] && ! grep -F "# tx completion" "$bashrc" >/dev/null 2>&1; then
    backup_file "$bashrc"
    completion_file=$(shell_quote "$TX_BASH_COMPLETION_DIR/$TX_BIN_NAME")
    {
      printf '\n# tx completion\n'
      printf '[ -r %s ] && . %s\n' "$completion_file" "$completion_file"
    } >> "$bashrc"
    updated=$((updated + 1))
    bash_changed=1
    printf 'Enabled completion in %s\n' "$bashrc"
  fi
}

printf 'Kit · tx installer\n  tmux session launcher and profile\n'
if [ "$TX_INSTALL_COMPLETIONS" = 1 ]; then
  printf '  Completions  Bash, Fish, Zsh\n'
fi
printf '\n'
mkdir -p "$(dirname "$TMUX_CONF_TARGET")" "$HOME/.tmux" "$TMUX_HELPER_DIR" "$TX_BIN_DIR"

install_tmux_conf "$script_dir/tmux.conf" "$TMUX_CONF_TARGET"
if [ -e "$HOME/.tmux/style.tmux" ] || [ -L "$HOME/.tmux/style.tmux" ]; then
  style_kept=1
  detail 'kept existing' "$HOME/.tmux/style.tmux"
else
  install_file 0644 "$script_dir/style.tmux" "$HOME/.tmux/style.tmux"
fi
profile_changed=$((installed + updated))
install_file 0755 "$script_dir/git-status.sh" "$TMUX_HELPER_DIR/git-status.sh"
install_file 0755 "$script_dir/short-path.sh" "$TMUX_HELPER_DIR/short-path.sh"
install_file 0755 "$script_dir/copy.sh" "$TMUX_HELPER_DIR/copy.sh"
install_file 0755 "$script_dir/tx" "$TX_BIN_DIR/$TX_BIN_NAME"
install_completions

summary=
if [ "$((installed + updated))" = 0 ]; then summary='Up to date'; fi
if [ "$installed" -gt 0 ]; then summary="$installed installed"; fi
if [ "$updated" -gt 0 ]; then summary="${summary:+$summary · }$updated updated"; fi
if [ "$unchanged" -gt 0 ]; then summary="${summary:+$summary · }$unchanged unchanged"; fi
if [ "$style_kept" = 1 ]; then summary="$summary · local style kept"; fi
printf '%s\n' "$summary"

next_step() {
  if [ "$steps" = 0 ]; then
    printf '\nNext steps\n'
    steps=1
  fi
  printf '  %s\n' "$1"
}

steps=0
launcher=$(shell_quote "$TX_BIN_DIR/$TX_BIN_NAME")
case ":$PATH:" in
  *":$TX_BIN_DIR:"*)
    if [ "$TX_BIN_NAME" = tx ] && [ "$(command -v tx || :)" = "$TX_BIN_DIR/tx" ]; then
      launcher=tx
    fi
    ;;
  *) next_step "Add $TX_BIN_DIR to PATH to run $TX_BIN_NAME directly." ;;
esac
if config=$("$script_dir/tx" config) && [ ! -e "$config" ] && [ ! -L "$config" ]; then
  next_step "$launcher init"
fi
if [ "$profile_changed" -gt 0 ]; then
  profile=\~/.tmux.conf
  if [ "$TMUX_CONF_TARGET" != "$HOME/.tmux.conf" ]; then
    profile=$(shell_quote "$TMUX_CONF_TARGET")
  fi
  next_step "tmux source-file $profile  # if tmux is running"
fi
case "$bash_changed:${SHELL:-}" in
  1:*/bash|1:bash)
    next_step "source $(shell_quote "$TX_BASH_COMPLETION_DIR/$TX_BIN_NAME")  # in Bash"
    ;;
esac
