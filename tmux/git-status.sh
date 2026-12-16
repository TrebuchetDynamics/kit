#!/usr/bin/env sh
# One local Git snapshot per redraw. Avoid refreshing or locking the index.
GIT_OPTIONAL_LOCKS=0 git -C "${1:-.}" status --porcelain=v2 --branch \
    --untracked-files=normal --ignore-submodules=dirty 2>/dev/null |
awk -v mode="${2:-}" '
  /^# branch.oid /  { oid = substr($3, 1, 8) }
  /^# branch.head / { branch = $3 }
  /^# branch.ab /   { ahead = $3; behind = $4 }
  /^[12u?] /        { dirty = 1 }
  END {
    if (branch == "") exit
    if (branch == "(detached)") branch = "@" oid
    if (dirty) printf "#[bg=#3a1018,fg=#ef476f,bold] "
    else       printf "#[bg=#0f3d2e,fg=#06d6a0,bold] "
    if (mode != "--mobile") {
      if (dirty) printf "* "
      if (ahead + 0) printf "%s ", ahead
      if (behind + 0) printf "%s ", behind
    }
    printf "%s ", branch
  }
'
