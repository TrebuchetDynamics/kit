#!/usr/bin/env python3
"""List what /push still has to deliver, without changing the repository.

    python3 -B push_inventory.py [REPO] --base origin/main [--json]

Worktree actions:
    commit    uncommitted changes and no sign of a live writer
    clean     nothing to commit
    busy      a program is running there, or its files changed in the last few minutes
    orbi      an Orbi delivery checkout; its coordinator commits and merges it
    detached  no branch is checked out
    locked    Git holds a worktree lock
    missing   the directory is gone or unreadable

Branch actions, for local branches whose work is not in the base:
    merge     merges cleanly
    conflict  needs conflict resolution
    stale     last commit is older than --stale-days; needs the user's word
    busy      checked out in a busy worktree
    orbi      an Orbi delivery branch

A branch with `uncommitted` set has a worktree whose changes are not in its SHA yet.

A branch counts as landed when it is an ancestor of the base, when merging it would
change nothing, or when the base already has an equivalent of each of its patches.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'git-commit-push/scripts'))
from worktree_sweep import ORBI_DELIVERY, worktrees  # noqa: E402

# A shell waiting at its prompt is not a writer; what it runs is checked by its own cwd.
SHELLS = {'bash', 'zsh', 'fish', 'sh', 'dash', 'tmux', 'tmux: server', 'tmux: client'}


def git(repo, *args, env=None):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True,
                          errors='surrogateescape', env={**os.environ, 'GIT_OPTIONAL_LOCKS': '0', **(env or {})})


def must(repo, *args):
    done = git(repo, *args)
    if done.returncode:
        raise SystemExit(f'push inventory: git {args[0]} failed: {done.stderr.strip()}')
    return done.stdout


def process_directories():
    """Working directory to program name, for programs other than this command's ancestors."""
    if not Path('/proc/self/stat').exists():
        return None
    own, pid = set(), os.getpid()
    while pid > 1:
        own.add(pid)
        try:
            pid = int(Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    found = []
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit() or int(entry.name) in own:
            continue
        try:
            name = (entry / 'comm').read_text().strip()
            if name not in SHELLS:
                found.append((Path(os.readlink(entry / 'cwd')), name))
        except OSError:
            continue  # exited, or owned by another account
    return found


def dirty_paths(path):
    done = git(path, 'status', '--porcelain=v1', '-z', '--untracked-files=all', '--no-renames')
    if done.returncode:
        return None
    return [row[3:] for row in done.stdout.split('\0') if row]


def inspect_worktree(record, roots, invoking, processes, idle_minutes):
    path = Path(record['path'])
    branch, flags = record.get('branch', ''), record.get('flags', [])
    entry = {'path': str(path), 'branch': branch, 'dirty': 0, 'action': '', 'reason': ''}
    if 'prunable' in flags or not path.is_dir():
        return {**entry, 'action': 'missing', 'reason': 'directory is gone'}
    # Orbi also checks out delivery work detached, in directories it names itself.
    if ORBI_DELIVERY.fullmatch(branch) or (path.parent.name == '.worktrees' and path.name.startswith('orbi-')):
        return {**entry, 'action': 'orbi', 'reason': 'owned by its Orbi coordinator'}
    if 'locked' in flags:
        return {**entry, 'action': 'locked', 'reason': 'Git worktree lock'}
    dirty = dirty_paths(path)
    if dirty is None:
        return {**entry, 'action': 'missing', 'reason': 'git status failed'}
    # A nested worktree shows up as one untracked directory; it has its own entry.
    dirty = [name for name in dirty if (path / name).resolve() not in roots]
    entry.update(dirty=len(dirty), paths=dirty[:50])
    if path != invoking:
        nested = [root for root in roots if root != path and path in root.parents]
        users = sorted({name for cwd, name in processes or () if (cwd == path or path in cwd.parents)
                        and not any(cwd == root or root in cwd.parents for root in nested)})
        if users:
            return {**entry, 'action': 'busy', 'reason': 'running there: ' + ', '.join(users[:5])}
        times = []
        for name in dirty:
            try:
                times.append((path / name).lstat().st_mtime)
            except OSError:
                pass  # deleted
        if times and time.time() - max(times) < idle_minutes * 60:
            return {**entry, 'action': 'busy', 'reason': f'files changed in the last {idle_minutes} min'}
    if not branch:
        return {**entry, 'action': 'detached', 'reason': f'{len(dirty)} uncommitted paths' if dirty else ''}
    return {**entry, 'action': 'commit' if dirty else 'clean'}


def inspect_branch(repo, base, tree, row, holders, stale_days, env):
    name, sha, stamp = row
    entry = {'branch': name, 'sha': sha, 'age_days': int((time.time() - int(stamp)) / 86400)}
    merged = git(repo, 'merge-tree', '--write-tree', '--name-only', '--no-messages', base, sha, env=env)
    if merged.returncode not in (0, 1):
        raise SystemExit(f'push inventory: cannot test-merge {name} (needs Git 2.38+): {merged.stderr.strip()}')
    lines = merged.stdout.splitlines()
    if merged.returncode == 0 and lines[0] == tree:
        return None
    unique = [line for line in must(repo, 'cherry', base, sha).splitlines() if line.startswith('+')]
    # `git cherry` skips merge commits, so only trust it when there are none.
    if not unique and not must(repo, 'rev-list', '--merges', '-1', f'{base}..{sha}').strip():
        return None
    entry['commits'] = int(must(repo, 'rev-list', '--count', f'{base}..{sha}'))
    holder = holders.get(name, '')
    if ORBI_DELIVERY.fullmatch(name) or holder == 'orbi':
        entry['action'] = 'orbi'
    elif holder in ('busy', 'locked', 'missing'):
        entry['action'] = 'busy'
    elif entry['age_days'] >= stale_days and not holder:
        entry['action'] = 'stale'
    else:
        entry['action'] = 'conflict' if merged.returncode else 'merge'
    entry['uncommitted'] = holder == 'commit'
    if merged.returncode:
        entry['conflicts'] = lines[1:]
    return entry


def inventory(repo, base, *, idle_minutes=5, stale_days=14):
    invoking = Path(must(repo, 'rev-parse', '--show-toplevel').rstrip('\n')).resolve()
    base_sha = must(repo, 'rev-parse', '--verify', base + '^{commit}').strip()
    tree = must(repo, 'rev-parse', base_sha + '^{tree}').strip()
    records = worktrees(repo)
    roots = {Path(record['path']).resolve() for record in records}
    processes = process_directories()
    with tempfile.TemporaryDirectory() as scratch, ThreadPoolExecutor(8) as pool:
        trees = list(pool.map(lambda record: inspect_worktree(record, roots, invoking, processes, idle_minutes),
                              records))
        holders = {entry['branch']: entry['action'] for entry in trees if entry['branch']}
        merged = set(must(repo, 'for-each-ref', 'refs/heads', '--merged', base_sha,
                          '--format=%(refname)').splitlines())
        rows = [line.split(' ') for line in must(
            repo, 'for-each-ref', 'refs/heads', '--format=%(refname) %(objectname) %(committerdate:unix)').splitlines()]
        # Test merges write objects; keep them out of the repository.
        objects = must(repo, 'rev-parse', '--path-format=absolute', '--git-path', 'objects').rstrip('\n')
        env = {'GIT_OBJECT_DIRECTORY': scratch, 'GIT_ALTERNATE_OBJECT_DIRECTORIES': json.dumps(objects)}
        found = pool.map(lambda row: inspect_branch(repo, base_sha, tree, row, holders, stale_days, env),
                         [(ref.removeprefix('refs/heads/'), sha, stamp) for ref, sha, stamp in rows
                          if ref not in merged])
        branches = sorted((entry for entry in found if entry), key=lambda entry: -entry['age_days'])
    return {'base': base, 'base_sha': base_sha, 'invoking': str(invoking),
            'process_check': processes is not None, 'worktrees': trees, 'branches': branches,
            'landed_branches': len(rows) - len(branches)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('repo', nargs='?', type=Path, default=Path('.'))
    parser.add_argument('--base', required=True, help='verified upstream ref, such as origin/main')
    parser.add_argument('--idle-minutes', type=int, default=5)
    parser.add_argument('--stale-days', type=int, default=14)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    result = inventory(args.repo, args.base, idle_minutes=args.idle_minutes, stale_days=args.stale_days)
    if args.json:
        print(json.dumps(result, indent=2))
        return
    print(f'base {args.base} {result["base_sha"][:12]}; {result["landed_branches"]} branches already landed')
    for entry in result['worktrees']:
        if entry['action'] != 'orbi':
            print(f'worktree {entry["action"]:8} {entry["branch"] or "(detached)"}  {entry["path"]}  '
                  f'{entry["dirty"]} dirty  {entry["reason"]}'.rstrip()
                  + ('  ' + ', '.join(map(repr, entry['paths'][:5])) if entry.get('paths') else ''))
    for entry in result['branches']:
        if entry['action'] not in ('orbi', 'stale'):
            detail = '  conflicts: ' + ', '.join(entry['conflicts'][:5]) if entry.get('conflicts') else ''
            detail += '  (worktree still has uncommitted paths)' if entry['uncommitted'] else ''
            print(f'branch   {entry["action"]:8} {entry["branch"]}  {entry["sha"][:12]}  '
                  f'{entry["commits"]} commits, {entry["age_days"]} days old{detail}')
    left = [(kind, [entry['branch'] or entry['path'] for entry in result[kind] if entry['action'] == action], action)
            for action in ('stale', 'orbi') for kind in ('worktrees', 'branches')]
    for kind, names, action in left:
        if names:
            print(f'{action} {kind}, left alone ({len(names)}): ' + ', '.join(names))
    if not result['process_check']:
        print('note: running programs could not be checked on this system; confirm no session uses a worktree')


if __name__ == '__main__':
    main()
