#!/usr/bin/env python3
"""Install the full Kit suite with live progress and exact commands.

    install.sh                       every available component, live output and exact commands
    install.sh --menu                a checkbox menu on a terminal (arrows, Space, Enter)
    install.sh --full                the full suite for available hosts, no menu (--all also works)
    install.sh update                the same refresh as the default (same items as --full)
    install.sh --only pi-bolt,pi,tx  just these items
    install.sh --skip orbi           every item except these
    install.sh --list                the items and whether each host is available
    install.sh --dry-run ...         print each command instead of running it
    install.sh --no-pull             install this checkout as it is
    install.sh -v | -q               more detail | summaries and failures only

There is no keep-on-install mode: `install` and `update` run the same items and
refresh them, and differ only in the report wording. Both first bring this checkout
up to date by fetching its upstream and merging only by fast-forward. If an ignored
file would be overwritten, the installer stops. Otherwise it runs the on-disk installer.
Local staged, unstaged and non-ignored untracked changes are stashed first and kept
for manual recovery; the stash ID and restore command are always printed, even in
quiet mode. A live interactive writer record blocks stashing and installation.
A missing upstream or status/stash/fetch/merge failure also aborts before installing or
restarting services. Unpacked non-Git releases remain supported. --no-pull or
KIT_INSTALL_NO_PULL bypasses stashing and pulling; --help, --list and --dry-run do neither.

Each host item runs its own supported install command; a host whose CLI is not
installed is skipped and says so, and fails when named with --only. Pi-Bolt is
the only Pi harness Kit installs; its destination executable manages the Kit package.
The Pi package is refreshed on both `install` and `update` even when its files look
complete; Pi-Bolt checks release metadata and skips a proven current native build.
Orbi selection authorizes stopping, updating and restarting verified local Linux
deployments. Timers turned off without /orbi stop or /orbi pause can be turned back on.
Use --skip orbi to leave them alone.
With no deployment, bootstrap/reuse the pinned CLI. Pi-Bolt bootstraps or refreshes the upstream
native Pi build and never installs its optional extensions.
Ladybird installs the newest official Linux AppImage, checked against the SHA-256
in its release index and unpacked, as ladybird and ladybird-driver (WebDriver).
Refresh success alone is not a change: compare installed identity, content, links and settings.
Only complete changed payloads with proven active consumers are eligible for one restart.
Unknown evidence holds with a manual next action.
Standard library only.
"""
import argparse
import codecs
from collections import Counter
from contextlib import contextmanager, nullcontext
import fcntl
import hashlib
import importlib.util
import json
from dataclasses import dataclass, field
import os
from pathlib import Path
import platform
import re
import selectors
import signal
import shutil
import shlex
import stat
import subprocess
import sys
import textwrap
import tempfile
import time

if sys.version_info < (3, 11):
    sys.exit('Kit requires Python 3.11 or newer. Update python3 and retry.')

import tomllib

ROOT = Path(__file__).resolve().parents[1]
SOURCE = 'TrebuchetDynamics/kit'
PI_SOURCE = 'git:github.com/TrebuchetDynamics/kit'
ORBI_GIT = 'git+https://github.com/orbi-build/orbi.git'
HOME = Path(os.environ.get('HOME', str(Path.home())))
BIN = Path(os.environ.get('KIT_BIN_DIR') or HOME / '.local' / 'bin')
ITEM_KEYS = ('pi-bolt', 'pi', 'tx', 'ladybird', 'claude', 'codex', 'opencode', 'orbi')

def manifest_name(relative, key='name'):
    """A plugin or marketplace name declared by a manifest in this checkout."""
    try:
        data = json.loads((ROOT / relative).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return ''
    return str(data.get(key) or '')


CLAUDE_PLUGIN = manifest_name('.claude-plugin/plugin.json') or 'kit'
CLAUDE_MARKETPLACE = manifest_name('.claude-plugin/marketplace.json') or 'kit'
CODEX_PLUGIN = manifest_name('.codex-plugin/plugin.json') or CLAUDE_PLUGIN
CODEX_MARKETPLACE = manifest_name('.agents/plugins/marketplace.json') or 'kit-marketplace'


class Output:
    """Flush progress immediately; color only where requested or supported."""
    COLORS = {'heading': '1;36', 'installed': '32', 'failed': '31',
              'skipped': '33', 'warning': '33', 'planned': '36', 'command': '2'}

    def __init__(self, color='auto', verbosity=2, *, verbose=False):
        self.verbosity = verbosity
        self.verbose = verbose
        self.color = color == 'always' or (color == 'auto' and sys.stdout.isatty()
                      and os.environ.get('TERM') != 'dumb' and not os.environ.get('NO_COLOR'))

    def line(self, message='', style=''):
        if self.color and style in self.COLORS:
            message = f'\033[{self.COLORS[style]}m{message}\033[0m'
        print(message, flush=True)

    def raw(self, message):
        print(message, end='', flush=True)


class HeadingFirst:
    """An Output that prints a heading once, just before its first line of text."""

    def __init__(self, output, heading):
        self._output, self._heading = output, heading

    def __getattr__(self, name):
        return getattr(self._output, name)

    def _start(self):
        if self._heading:
            heading, self._heading = self._heading, None
            self._output.line(heading, 'heading')

    def line(self, message='', style=''):
        self._start()
        self._output.line(message, style)

    def raw(self, message):
        self._start()
        self._output.raw(message)


def run_command(argv, output, extra_env=None, timeout=None):
    """Stream both child channels, including prompts without a trailing newline.

    Keep a bounded diagnostic tail for quiet failures; stdin remains inherited.
    Quiet mode still shows native prompts/output when input is a terminal.
    """
    env = dict(os.environ, PYTHONUNBUFFERED='1', **(extra_env or {}))
    env.pop('KIT_INSTALL_LOCK_FD', None)  # the installer lock is never a child's
    if not output.color:
        env['NO_COLOR'] = '1'
    stream = output.verbosity > 0 or sys.stdin.isatty()
    decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
    tail = ''
    terminal = None
    previous_ttou = None
    if timeout is not None:
        try:
            terminal = os.open('/dev/tty', os.O_RDWR)
            if os.tcgetpgrp(terminal) != os.getpgrp():
                os.close(terminal)
                terminal = None
        except OSError:
            if terminal is not None:
                os.close(terminal)
            terminal = None
        if terminal is not None:
            previous_ttou = signal.signal(signal.SIGTTOU, signal.SIG_IGN)

    def prepare_child():
        os.setpgrp()
        if terminal is not None:
            # Keep native /dev/tty reads in the foreground, not SIGTTIN-stopped.
            os.tcsetpgrp(terminal, os.getpgrp())

    try:
        deadline = time.monotonic() + timeout if timeout is not None else None
        # A process group bounds descendants too, without detaching /dev/tty prompts.
        with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env,
                              preexec_fn=prepare_child if timeout is not None else None,
                              pass_fds=(terminal,) if terminal is not None else ()) as child:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(child.stdout, selectors.EVENT_READ)
                    while True:
                        remaining = None if deadline is None else max(0, deadline - time.monotonic())
                        if remaining == 0 or not selector.select(remaining):
                            raise subprocess.TimeoutExpired(argv, timeout)
                        chunk = child.stdout.read1(4096)
                        if not chunk:
                            break
                        text = decoder.decode(chunk)
                        tail = (tail + text)[-16384:]
                        if stream:
                            output.raw(text)
                text = decoder.decode(b'', final=True)
                tail = (tail + text)[-16384:]
                if stream:
                    output.raw(text)
                code = child.wait(timeout=None if deadline is None else max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
                code = 124
                tail += f'\ncommand timed out after {timeout} seconds; stopped command and descendants'
            except BaseException:
                if timeout is not None:
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                child.terminate()
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                raise
    finally:
        if terminal is not None:
            try:
                os.tcsetpgrp(terminal, os.getpgrp())
            finally:
                os.close(terminal)
                signal.signal(signal.SIGTTOU, previous_ttou)
    if stream and tail and not tail.endswith('\n'):
        output.line()
    if code and not stream and tail:
        output.line(tail.rstrip(), 'failed')
    return code, tail.strip()


def terminal_receipt(text):
    """Read a final JSON receipt, never infer a native decision from log wording."""
    decoder = json.JSONDecoder()
    receipt = None
    for index, character in enumerate(text):
        if character != '{':
            continue
        try:
            value, end = decoder.raw_decode(text, index)
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get('status'), str) and not text[end:].strip():
            receipt = value
            break
    return receipt


def failure_summary(text, receipt=None):
    """Prefer a native receipt over the bounded log tail."""
    receipt = receipt or terminal_receipt(text)
    if receipt is not None:
        parts = [receipt.get(key) for key in ('status', 'error')]
        # Scoped/recovery receipts keep per-profile diagnostics.
        diagnostics = [receipt]
        if isinstance(receipt.get('recovery'), dict):
            diagnostics.append(receipt['recovery'])
        for diagnostic in diagnostics:
            rows = diagnostic.get('profiles')
            for row in rows.values() if isinstance(rows, dict) else ():
                if isinstance(row, dict) and row.get('error'):
                    parts.append(row['error'])
        useful = list(dict.fromkeys(part for part in parts if isinstance(part, str) and part.strip()))
        if useful:
            cause = ' '.join('; '.join(useful).split())[:750]
            action = receipt.get('action') or receipt.get('note')
            return cause + ('; ' + ' '.join(action.split())[:400] if isinstance(action, str) else '')
    lines = [line.strip() for line in text.splitlines() if line.strip()
             and line.strip() not in ('{', '}', '[', ']', '},', '],')
             and not line.lstrip().startswith(('"status"', '"pid"', '"started_ns"'))]
    return ' '.join(' | '.join(lines[-3:]).split())[-1200:] or 'command failed; inspect the native output'


def host_unavailable(binary):
    """Detect absent CLIs and stale simple wrappers without executing host code."""
    if not binary:
        return ''
    executable = shutil.which(binary)
    if not executable:
        return f'{binary} not found'
    try:
        with open(executable) as stream:
            text = stream.read(4096)
        if text.startswith(('#!/bin/sh\n', '#!/usr/bin/env sh\n', '#!/bin/bash\n', '#!/usr/bin/env bash\n')):
            words = shlex.split(text.split('\n', 1)[1], comments=True)
            if (len(words) == 3 and words[0] == 'exec' and words[2] == '$@'
                    and not any(char in words[1] for char in '$`*?[{')):
                target = Path(words[1])
                if target.is_absolute() and (not target.is_file() or not os.access(target, os.X_OK)):
                    return f'{binary} launcher target is missing or not executable'
    except (OSError, UnicodeError, ValueError):
        pass  # Not a recognizable wrapper: leave host admission to its own installer.
    return ''


@dataclass
class Step:
    describe: str                   # what this step does, for --dry-run and the summary
    argv: list = None               # a command to run, or
    run: object = None              # a Python callable returning a message
    tolerate: tuple = ()            # failure text that means the step's goal already holds


@dataclass
class Item:
    key: str
    label: str
    needs: str = ''                 # the host CLI this item needs, '' for none
    note: str = ''                  # why it is unavailable or what is special
    steps: list = field(default_factory=list)
    missing: str = ''               # what else it needs that is absent, '' for nothing
    refusal_warning: bool = False
    refuse: str = ''                # why the selected options cannot be honored
    inputs: object = None           # read service-consumed installed paths, never refresh them

    @property
    def available(self):
        return not self.missing and not host_unavailable(self.needs)


def pi_settings_path():
    """The Pi settings file that stores package filters (PI_CODING_AGENT_DIR wins)."""
    return Path(os.environ.get('PI_CODING_AGENT_DIR') or HOME / '.pi/agent') / 'settings.json'


def same_pi_source(left, right):
    """Compare package sources the way Pi does, ignoring a trailing slash or .git."""
    def canonical(value):
        value = str(value).strip().rstrip('/')
        return value[:-4] if value.endswith('.git') else value
    return canonical(left) == canonical(right)


def enable_pi_package(source=PI_SOURCE, settings=None):
    """Let the installed package load its skills and commands.

    Pi records a package resource filter as an object such as
    ``{"source": ..., "skills": [], "extensions": []}``; an empty list hides every
    resource of that type. An empty filter survives ``pi install`` and
    ``pi update``, so the package stays installed but filtered: no commands and no ``/skill:<name>``.
    Remove only empty filters; keep deliberate partial filters untouched.
    """
    path = Path(settings) if settings else pi_settings_path()
    if not path.is_file():
        return f'no Pi settings at {path}; the package manifest applies'
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise OSError(f'cannot read {path}: {exc}') from exc
    packages = data.get('packages') if isinstance(data, dict) else None
    if not isinstance(packages, list):
        return f'no package filter in {path}; the package manifest applies'
    changed = False
    for index, entry in enumerate(packages):
        if not isinstance(entry, dict) or not same_pi_source(entry.get('source', ''), source):
            continue
        for key in ('skills', 'extensions'):
            if entry.get(key) == []:
                del entry[key]
                changed = True
        if set(entry) == {'source'}:
            packages[index] = entry['source']  # no filter left: the plain source form
            changed = True
    if not changed:
        return f'{path} already loads the {source} package resources'
    # Write beside the original and replace, so an interrupted install cannot truncate it.
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.write('\n')
        os.chmod(temporary, stat.S_IMODE(path.stat().st_mode))
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
    return f'enabled {source} package resources in {path}'


def pi_package(source=PI_SOURCE, binary=None, strict=False):
    """The directory Pi installed this package source in, or None."""
    binary = binary or BIN.absolute() / 'pi-bolt'
    try:
        listed = subprocess.run([str(binary), 'list'], stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, timeout=60)
        if strict and listed.returncode:
            raise OSError(f'{binary} list failed (exit {listed.returncode}); installed package path unverified')
        lines = listed.stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        if strict:
            raise
        return None
    for i, line in enumerate(lines):
        # Pi marks a package with a filter as `<source> (filtered)`.
        # Pi may list the source as typed: with `.git` or a trailing slash.
        words = line.split()
        if words and same_pi_source(words[0], source) and i + 1 < len(lines):
            package = Path(lines[i + 1].strip())
            if package.is_dir():
                return package
    return None


def set_aside(path, *, backup_dir=None):
    """Move a file or symlink to .bak/.bak.N. With a separate backup_dir,
    use increasing numbers and keep only the newest five; otherwise keep all."""
    previous = []
    if backup_dir is not None:
        backup_dir.mkdir(parents=True, exist_ok=True)
        pattern = re.compile(re.escape(path.name) + r'\.bak(?:\.(\d+))?')
        for candidate in backup_dir.iterdir():
            match = pattern.fullmatch(candidate.name)
            if match:
                previous.append((int(match[1] or 0), candidate))
        previous.sort()
        number = previous[-1][0] + 1 if previous else 0
        backup = backup_dir / (path.name + '.bak' + (f'.{number}' if number else ''))
    else:
        backup, n = path.with_name(path.name + '.bak'), 1
        while backup.exists() or backup.is_symlink():
            backup, n = path.with_name(f'{path.name}.bak.{n}'), n + 1
    if backup_dir is not None:
        # KIT_BIN_DIR may be on another filesystem. shutil.move copies
        # files or recreates symlinks before unlinking the original on EXDEV.
        shutil.move(path, backup)
    else:
        os.replace(path, backup)
    for _, old in previous[:-4]:
        old.unlink()
    return backup


def install_tx():
    """tx and its completions; tmux config and helpers only where none exist yet."""
    BIN.mkdir(parents=True, exist_ok=True)
    done = []
    target = BIN / 'tx'
    source = ROOT / 'tmux' / 'tx'
    if target.is_file() and target.read_bytes() == source.read_bytes():
        done.append(f'{target} is current')
    else:
        # Prepare the replacement before moving the old command, including symlinks.
        staged = target.with_name('.tx.kit-new')
        staged.unlink(missing_ok=True)
        note = ''
        try:
            shutil.copy2(source, staged)
            staged.chmod(0o755)
            if target.exists() or target.is_symlink():
                backup = set_aside(target, backup_dir=HOME / '.local/state/kit/backups')
                note = f' (the old one is {backup})'
            os.replace(staged, target)
        finally:
            staged.unlink(missing_ok=True)
        done.append(f'{target} written{note}')  # the summary row already says "installed"

    kept_shells = []
    for shell, folder, name in (('bash', HOME / '.local/share/bash-completion/completions', 'tx'),
                                ('zsh', HOME / '.zsh/completions', '_tx'),
                                ('fish', HOME / '.config/fish/completions', 'tx.fish')):
        dest = folder / name
        if dest.is_symlink() or (dest.exists() and not dest.is_file()):
            kept_shells.append(shell)
            continue
        text = subprocess.run(['bash', str(target), 'completion', shell],
                              capture_output=True, check=True, timeout=30).stdout
        if dest.is_file() and dest.read_bytes() == text:
            kept_shells.append(shell)
            continue
        note, status = '', 'written'
        if dest.is_file():
            note, status = f' (the old one is {set_aside(dest)})', 'replaced'
        folder.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(text)
        done.append(f'{shell} completion {status}{note}')
    if kept_shells:
        # One clause for every unchanged completion instead of one per shell.
        names = kept_shells[0] if len(kept_shells) == 1 else \
            ', '.join(kept_shells[:-1]) + ' and ' + kept_shells[-1]
        done.append(f"{names} completion{'s' if len(kept_shells) > 1 else ''} kept")
    kept = []
    for src, dest in ((ROOT / 'tmux/tmux.conf', HOME / '.tmux.conf'),
                      (ROOT / 'tmux/style.tmux', HOME / '.tmux/style.tmux'),
                      (ROOT / 'tmux/git-status.sh', HOME / '.tmux/git-status.sh'),
                      (ROOT / 'tmux/short-path.sh', HOME / '.tmux/short-path.sh'),
                      (ROOT / 'tmux/copy.sh', HOME / '.tmux/copy.sh')):
        if dest.exists() or dest.is_symlink():
            kept.append(dest.name)
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        text = src.read_text()
        if dest.name == '.tmux.conf':  # point at the installed helpers
            # copy-command is a shell command inside a tmux double-quoted string.
            copy_command = shlex.quote(str(HOME / '.tmux/copy.sh'))
            copy_command = re.sub(r'([\\"$])', r'\\\1', copy_command)
            text = text.replace('~/.tmux/copy.sh', copy_command)
            text = text.replace('~/.tmux/', f'{HOME}/.tmux/')
        dest.write_text(text)
        if dest.suffix == '.sh':
            dest.chmod(0o755)
        done.append(f'installed {dest}')
    if len(kept) == 5:
        done.append('kept your existing .tmux.conf and ~/.tmux helpers')
    elif kept:
        done.append('kept your existing ' + ', '.join(kept))
    return '; '.join(done)


MIGRATION_GUIDE = 'docs/cross-host.md#legacy-marketplace-migration'


def marketplace_hold(host, reason, code=None):
    message = (f'{host}: {reason}; manual migration required or host qualification needed. '
               f'Marketplace/plugin modification steps held. See {MIGRATION_GUIDE}')
    if code is not None:
        raise subprocess.CalledProcessError(code, host, output=message)
    raise OSError(message)


def registry_json(path):
    """Absent is fresh; unreadable or unknown registry data is not fresh."""
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        marketplace_hold('Claude', f'cannot read {path}: {exc}')
    if not isinstance(data, dict):
        marketplace_hold('Claude', f'unsupported registry object in {path}')
    return data


def owned_git(source):
    return source in (SOURCE, f'https://github.com/{SOURCE}',
                      f'https://github.com/{SOURCE}.git', f'git@github.com:{SOURCE}.git',
                      f'ssh://git@github.com/{SOURCE}.git')


def owned_directory(path, manifest, name):
    """A local source must still identify the Kit marketplace and plugin."""
    if not isinstance(path, str) or not Path(path).is_absolute():
        return False
    try:
        data = json.loads((Path(path) / manifest).read_text(encoding='utf-8'))
        return (isinstance(data, dict) and data.get('name') == name
                and any(isinstance(p, dict) and p.get('name') == 'kit'
                        for p in data.get('plugins', [])))
    except (OSError, ValueError, TypeError):
        return False


def claude_registration(output):
    """Inspect Kit settings scopes and installed IDs; never rewrite registries ourselves.

    Reject conflicting records rather than guessing which source the host will use.
    Installed project records outside this invocation's context are not update targets.
    """
    config = Path(os.environ.get('CLAUDE_CONFIG_DIR') or HOME / '.claude')
    sources, scopes, installed = [], [], []
    records, declarations = {}, {}
    enabled_records = []
    payload_paths, identities = [], []
    settings_paths = {}
    cwd = Path.cwd().resolve()
    contexts = [cwd]
    if not (cwd / '.git').exists():
        for parent in cwd.parents:
            contexts.append(parent)
            if (parent / '.git').exists():
                break
        else:
            contexts = [cwd]

    def in_current_project(project):
        """One rule for "this project": the resolved current folder or a parent up to the Git root."""
        return isinstance(project, str) and Path(project).is_absolute() and Path(project).resolve() in contexts

    settings = [(config / 'settings.json', 'user')]
    for parent in reversed(contexts):
        settings.extend([(parent / '.claude/settings.json', 'project'),
                         (parent / '.claude/settings.local.json', 'local')])
    managed = (Path('/Library/Application Support/ClaudeCode/managed-settings.json')
               if platform.system() == 'Darwin' else Path('/etc/claude-code/managed-settings.json'))
    settings.append((managed, 'managed'))
    for path, scope in settings:
        data = registry_json(path)
        entries = data.get('extraKnownMarketplaces', {})
        enabled = data.get('enabledPlugins', {})
        if not isinstance(entries, dict) or not isinstance(enabled, dict):
            marketplace_hold('Claude', f'unsupported marketplace/plugin settings in {path}')
        for name, entry in entries.items():
            records.setdefault(name, []).append(entry.get('source') if isinstance(entry, dict) else None)
            declarations.setdefault(name, []).append(scope)
            settings_paths.setdefault(name, []).append(path)
        enabled_records.extend((identity, scope) for identity in enabled)
        if CLAUDE_MARKETPLACE in entries:
            entry = entries[CLAUDE_MARKETPLACE]
            sources.append(entry.get('source') if isinstance(entry, dict) else None)
        if 'kit' in enabled:
            marketplace_hold('Claude', f'unresolved installed Kit identity in {path}')
        # `false` is a deliberate opt-out: it must not choose a scope to install into.
        if enabled.get(f'kit@{CLAUDE_MARKETPLACE}') is True:
            scopes.append(scope)
    known = registry_json(config / 'plugins/known_marketplaces.json')
    for name, entry in known.items():
        records.setdefault(name, []).append(entry.get('source') if isinstance(entry, dict) else None)
    candidates = [name for name, entries in records.items() if name != CLAUDE_MARKETPLACE
                  and any(claude_git(source) for source in entries)]
    if len(candidates) > 1:
        marketplace_hold('Claude', 'ambiguous official Git registrations')
    mismatch = candidates[0] if candidates else None
    if CLAUDE_MARKETPLACE in known:
        entry = known[CLAUDE_MARKETPLACE]
        sources.append(entry.get('source') if isinstance(entry, dict) else None)
    # Use the documented installed-plugin interface, not a private registry schema.
    rows = host_registry_json(['claude', 'plugin', 'list', '--json'], output)
    if not isinstance(rows, list):
        marketplace_hold('Claude', 'unsupported plugin list --json output')
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('id'), str):
            marketplace_hold('Claude', 'unknown installed plugin identity')
        identity = row['id']
        if identity == 'kit':
            marketplace_hold('Claude', 'unresolved installed Kit identity')
        if identity != f'kit@{CLAUDE_MARKETPLACE}':
            continue
        scope = row.get('scope')
        if scope not in ('user', 'project', 'local', 'managed') or not isinstance(row.get('enabled'), bool):
            marketplace_hold('Claude', 'unknown installed Kit scope or enabled state')
        if scope in ('project', 'local'):
            project = row.get('projectPath')
            if not isinstance(project, str) or not Path(project).is_absolute():
                marketplace_hold('Claude', 'missing installed Kit projectPath')
            if not in_current_project(project):
                continue
        installed.append(scope)
        identities.append({key: row.get(key) for key in ('id', 'scope', 'enabled', 'version', 'projectPath')})
        install_path = row.get('installPath')
        if isinstance(install_path, str) and Path(install_path).is_absolute():
            payload_paths.append(Path(install_path))
    if not sources and (scopes or installed):
        marketplace_hold('Claude', 'installed Kit has no known marketplace source')
    for source in sources:
        if not isinstance(source, dict):
            marketplace_hold('Claude', 'missing canonical marketplace source metadata')
        kind = source.get('source')
        owned = ((kind == 'github' and source.get('repo') == SOURCE)
                 or (kind == 'git' and owned_git(source.get('url')))
                 or (kind == 'directory' and owned_directory(source.get('path'),
                     '.claude-plugin/marketplace.json', CLAUDE_MARKETPLACE)))
        if not owned:
            marketplace_hold('Claude', 'canonical marketplace has foreign, unknown or stale source')
    if sources and any(source != sources[0] for source in sources[1:]):
        marketplace_hold('Claude', 'conflicting canonical marketplace source records')
    priority = {'managed': 0, 'user': 1, 'project': 2, 'local': 3}
    scope = max(installed or scopes, key=priority.get, default='user')
    if scope == 'managed' and not installed:
        marketplace_hold('Claude', 'managed Kit declaration requires an administrator-installed plugin')
    replacement = []
    if mismatch:
        if not all(claude_git(source) and source == records[mismatch][0] for source in records[mismatch]):
            marketplace_hold('Claude', 'conflicting mismatched marketplace source records')
        paths = [config / 'plugins/known_marketplaces.json', *settings_paths.get(mismatch, [])]
        if (len(declarations.get(mismatch, [])) > 1
                or any(path.exists() and (not os.access(path, os.W_OK)
                                          or not os.access(path.parent, os.W_OK)) for path in paths)):
            marketplace_hold('Claude', 'ambiguous or unwritable replacement registration')
        affected_scopes = declarations.get(mismatch, [])[:]
        for identity, declared_scope in enabled_records:
            if identity.endswith('@' + mismatch):
                if identity != f'{CLAUDE_PLUGIN}@{mismatch}':
                    marketplace_hold('Claude', 'replacement could remove another plugin declaration')
                affected_scopes.append(declared_scope)
        for row in rows:
            if not row['id'].endswith('@' + mismatch):
                continue
            if row['id'] != f'{CLAUDE_PLUGIN}@{mismatch}':
                marketplace_hold('Claude', 'replacement could uninstall another plugin')
            installed_scope = row.get('scope')
            if installed_scope not in ('user', 'project', 'local') or not isinstance(row.get('enabled'), bool):
                marketplace_hold('Claude', 'unknown or managed replacement plugin scope')
            if installed_scope in ('project', 'local') and not in_current_project(row.get('projectPath')):
                marketplace_hold('Claude', 'replacement affects a plugin outside the current project')
            affected_scopes.append(installed_scope)
        affected_scopes = set(affected_scopes or ['user'])
        if len(affected_scopes) != 1 or not affected_scopes <= {'user', 'project', 'local'}:
            marketplace_hold('Claude', 'ambiguous or managed replacement scope')
        replacement_scope = affected_scopes.pop()
        replacement = [['claude', 'plugin', 'marketplace', 'remove', mismatch, '--scope', replacement_scope]]
        if not installed and not scopes:
            scope = replacement_scope
    return MarketplaceState(bool(sources), scope in installed, scope=scope,
                            mismatch=mismatch, replacement=replacement, paths=payload_paths,
                            identity=[identities, records, enabled_records])


# Refreshing a marketplace catalog changes no installed plugin, so a rerun is safe.
REFRESH_COMMANDS = (('plugin', 'marketplace', 'update'), ('plugin', 'marketplace', 'upgrade'))

# Git and HTTP errors from a dropped or briefly unreachable network: a refresh that
# fails with one of these is retried once, because a second try usually succeeds.
TRANSIENT_NETWORK = re.compile(
    r'Connection reset by peer|Could not resolve host|Connection timed out|Failed to connect to'
    r'|early EOF|unexpected disconnect|RPC failed|The requested URL returned error: 5\d\d'
    r'|TLS connection was non-properly terminated|gnutls_handshake\(\) failed', re.I)


def retry_reason(code, text):
    """Why a failed refresh may be retried once, or None when it must not be."""
    if code == 124:
        return 'timed out'
    if code and TRANSIENT_NETWORK.search(text or ''):
        return 'hit a network error'
    return None


def host_commands(commands, output):
    for argv in commands:
        if output.verbose:
            output.line('  $ ' + shlex.join(argv), 'command')
        code, text = run_command(argv, output, timeout=120)
        if tuple(argv[1:4]) in REFRESH_COMMANDS and (why := retry_reason(code, text)):
            # A slow or dropped clone of the catalog is usually transient: try once more.
            output.line(f'  {shlex.join(argv[:4])} {why}; retrying once')
            code, text = run_command(argv, output, timeout=120)
        if code:
            raise subprocess.CalledProcessError(code, argv, output=text)


@dataclass
class MarketplaceState:
    registered: bool
    installed: bool
    scope: str = 'user'
    kind: str = 'git'
    mismatch: str | None = None
    replacement: list = field(default_factory=list)
    paths: list = field(default_factory=list)
    identity: object = None


def claude_git(source):
    return isinstance(source, dict) and (
        (source.get('source') == 'github' and source.get('repo') == SOURCE)
        or (source.get('source') == 'git' and owned_git(source.get('url'))))


def host_changes(commands, read, output, before=None):
    host = commands[0][0]
    try:
        host_commands(commands, output)
    except (OSError, subprocess.SubprocessError) as exc:
        if before is not None:
            exc.installed_evidence = before
        try:
            observed = read(output)
            evidence = marketplace_evidence(observed)
            if before:
                evidence['inputs'] = {**before['inputs'], **evidence['inputs']}
                evidence['directories'] = sorted(set(before.get('directories', []))
                                                  | set(evidence.get('directories', [])))
            exc.installed_evidence = evidence
            detail = (f'canonical={observed.registered}, mismatched={observed.mismatch}, '
                      f'installed={observed.installed}')
        except (OSError, subprocess.SubprocessError) as probe:
            detail = f'readback held: {probe}'
        message = (f'{host}: partial state after {shlex.join(commands[-1])}: {detail}; '
                   f'{getattr(exc, "output", None) or exc}; repair the cause and rerun '
                   f'./install.sh --only {host}')
        if isinstance(exc, subprocess.CalledProcessError):
            raise subprocess.CalledProcessError(exc.returncode, exc.cmd, output=message) from exc
        raise OSError(message) from exc


def marketplace_readback(host, read, output, before=None):
    try:
        return read(output)
    except (OSError, subprocess.SubprocessError) as exc:
        if before is not None:
            exc.installed_evidence = before
        message = (f'{host}: partial state: post-change readback failed; '
                   f'{getattr(exc, "output", None) or exc}; observed state is unknown; '
                   f'repair the cause and rerun ./install.sh --only {host}')
        if isinstance(exc, subprocess.CalledProcessError):
            raise subprocess.CalledProcessError(exc.returncode, exc.cmd, output=message) from exc
        raise OSError(message) from exc


def reconcile_marketplace(host, read, add, output):
    """One replacement at most; qualify readback before update/upgrade."""
    state = read(output)
    before = marketplace_evidence(state)
    scope = state.scope

    if not state.registered and not state.mismatch:
        # A nonzero add is not identity evidence either. Read before deciding
        # whether this is an already-present source or an actual add failure.
        try:
            host_commands([add], output)
        except subprocess.CalledProcessError as exc:
            state = marketplace_readback(host, read, output, before=before)
            if not state.registered and not state.mismatch:
                raise subprocess.CalledProcessError(exc.returncode, exc.cmd,
                    output=f'{host}: partial state: canonical absent; {exc.output}; repair and rerun') from exc
        else:
            state = marketplace_readback(host, read, output, before=before)
        scope = state.scope
    if state.mismatch:
        scope = state.scope
        previous_name = state.mismatch
        host_changes(state.replacement, read, output, before=before)
        state = marketplace_readback(host, read, output, before=before)
        if state.mismatch:
            marketplace_hold(host, f'partial state: mismatched registration {state.mismatch} remains; '
                             'replacement attempted once; reconcile ownership and rerun')
        if host == 'claude':
            remaining = host_registry_json(['claude', 'plugin', 'list', '--json'], output)
            removed = isinstance(remaining, list) and all(isinstance(row, dict)
                and isinstance(row.get('id'), str) and not row['id'].endswith('@' + previous_name)
                for row in remaining)
        else:
            remaining = codex_list(['codex', 'plugin', 'list', '--marketplace', previous_name, '--json'],
                                   'installed', output)
            removed = remaining['installed'] == []
        if not removed:
            marketplace_hold(host, f'partial state: plugins remain for {previous_name}; repair and rerun')
        if not state.registered:
            host_changes([add + (['--scope', scope] if host == 'claude' and scope != 'user' else [])], read, output, before=before)
            state = marketplace_readback(host, read, output, before=before)
    if not state.registered or state.mismatch:
        marketplace_hold(host, 'partial state: canonical source/name absent after add/readback; '
                         'repair host source registration and rerun')
    state.scope = scope
    state.before = before
    return state


def payload_revision(state):
    """The short Kit commit a host plugin payload holds: its Git HEAD, or a commit-named cache folder."""
    for path in state.paths if state and state.installed else ():
        path = Path(path)
        if (path / '.git').exists():
            if head := git_short_head(path):
                return head
        elif re.fullmatch(r'[0-9a-f]{12,40}', path.name):
            return path.name[:8]
    return None


def git_short_head(path):
    """The short commit a Git checkout is at, or None when it cannot be read."""
    try:
        head = subprocess.run(['git', '-C', str(path), 'rev-parse', '--short=8', 'HEAD'],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    text = head.stdout.strip()
    return text if head.returncode == 0 and re.fullmatch(r'[0-9a-f]{7,40}', text) else None


def commit_note(was, now):
    """' at <commit>', plus '(was <commit>)' when it moved from an earlier one."""
    if not now:
        return ''
    return f' at {now}' + (f' (was {was})' if was and was != now else '')


def revision_note(was, after):
    """' at <commit>', plus '(was <commit>)' when the payload moved from an earlier one."""
    return commit_note(was, payload_revision(after))


def install_claude(output):
    state = reconcile_marketplace('claude', claude_registration,
        ['claude', 'plugin', 'marketplace', 'add', SOURCE], output)
    was = payload_revision(state)
    host_changes([['claude', 'plugin', 'marketplace', 'update', CLAUDE_MARKETPLACE]],
                 claude_registration, output, before=state.before)
    command = ['claude', 'plugin', 'update' if state.installed else 'install',
               f'{CLAUDE_PLUGIN}@{CLAUDE_MARKETPLACE}']
    if state.scope != 'user' or state.installed:
        command += ['--scope', state.scope]
    host_changes([command], claude_registration, output, before=state.before)
    final = marketplace_readback('claude', claude_registration, output, before=state.before)
    if not final.registered or not final.installed or final.mismatch or final.scope != state.scope:
        marketplace_hold('Claude', 'partial state: expected installed ID/scope not verified; repair and rerun')
    return Refresh(f'{CLAUDE_PLUGIN}@{CLAUDE_MARKETPLACE}{revision_note(was, final)} verified; '
                   f'source and {state.scope} scope preserved',
                   state.before, marketplace_evidence(final))


def host_registry_json(argv, output):
    """Actual-install-only probes: CLI initialization may write cache/auth state."""
    host = argv[0].capitalize()
    if output.verbose:
        output.line('  $ ' + shlex.join(argv), 'command')
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as exc:
        marketplace_hold(host, f'required capability {shlex.join(argv)} failed: {exc}')
    if done.returncode:
        marketplace_hold(host, f'required capability {shlex.join(argv)} failed: '
                         f'{failure_summary(done.stdout + done.stderr)} (exit {done.returncode})', done.returncode)
    try:
        return json.loads(done.stdout)
    except ValueError:
        marketplace_hold(host, f'{shlex.join(argv)} returned malformed JSON')


def codex_list(argv, key, output):
    data = host_registry_json(argv, output)
    if not isinstance(data, dict) or not isinstance(data.get(key), list):
        marketplace_hold('Codex', f'{shlex.join(argv)} returned unsupported {key} output')
    return data


def codex_registration(output):
    rows = codex_list(['codex', 'plugin', 'marketplace', 'list', '--json'],
                     'marketplaces', output)['marketplaces']
    candidates = [row['name'] for row in rows if isinstance(row, dict)
                  and isinstance(row.get('name'), str) and row['name'] != CODEX_MARKETPLACE
                  and isinstance(row.get('marketplaceSource'), dict)
                  and row['marketplaceSource'].get('sourceType') == 'git'
                  and owned_git(row['marketplaceSource'].get('source'))]
    if len(candidates) > 1:
        marketplace_hold('Codex', 'ambiguous official Git registrations')
    mismatch = candidates[0] if candidates else None
    names = (CODEX_MARKETPLACE, *candidates)
    registrations = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('name'), str) or not row['name']:
            marketplace_hold('Codex', 'unknown marketplace identity in list output')
        name = row['name']
        if name not in names:
            continue
        if (name in registrations or not isinstance(row.get('root'), str)
                or not row['root'] or not Path(row['root']).is_absolute()):
            marketplace_hold('Codex', f'ambiguous or missing marketplace root for {name}')
        registrations[name] = row
    plugins = {}
    for name in names:
        data = codex_list(['codex', 'plugin', 'list', '--marketplace', name, '--json'],
                          'installed', output)
        if not isinstance(data.get('available'), list) or data['available']:
            marketplace_hold('Codex', f'unsupported filtered plugin list for {name}')
        plugins[name] = data['installed']
        seen = set()
        for plugin in data['installed']:
            if (not isinstance(plugin, dict) or not isinstance(plugin.get('name'), str) or not plugin['name']
                    or plugin.get('marketplaceName') != name
                    or plugin.get('pluginId') != f"{plugin.get('name')}@{name}"
                    or plugin.get('installed') is not True
                    or not isinstance(plugin.get('enabled'), bool)):
                marketplace_hold('Codex', f'unresolved installed identity in {name}')
            if plugin['pluginId'] in seen:
                marketplace_hold('Codex', f'ambiguous installed identity in {name}')
            seen.add(plugin['pluginId'])
            if plugin['name'] != CODEX_PLUGIN:
                continue
            registration = registrations.get(name)
            if (not registration or not plugin.get('marketplaceSource')
                    or plugin['marketplaceSource'] != registration.get('marketplaceSource')
                    or not isinstance(plugin.get('source'), dict)
                    or plugin['source'].get('source') != 'local'
                    or plugin['source'].get('path') != registration['root']):
                marketplace_hold('Codex', f'missing or mismatched installed Kit source in {name}')
    canonical = registrations.get(CODEX_MARKETPLACE)
    kind = None
    if canonical:
        source = canonical.get('marketplaceSource')
        if not isinstance(source, dict):
            marketplace_hold('Codex', 'missing canonical marketplaceSource metadata')
        kind = source.get('sourceType')
        owned = ((kind == 'git' and owned_git(source.get('source')))
                 or (kind == 'local' and source.get('source') == canonical['root']
                     and owned_directory(source.get('source'), '.agents/plugins/marketplace.json',
                                         CODEX_MARKETPLACE)))
        if not owned:
            marketplace_hold('Codex', 'canonical marketplace has foreign, unknown or stale source')
    replacement = []
    if mismatch:
        if any(p['name'] != CODEX_PLUGIN for p in plugins[mismatch]):
            marketplace_hold('Codex', 'replacement could remove another plugin')
        codex_writable_registration(mismatch, registrations[mismatch], output)
        if plugins[mismatch]:
            replacement.append(['codex', 'plugin', 'remove', f'{CODEX_PLUGIN}@{mismatch}'])
        replacement.append(['codex', 'plugin', 'marketplace', 'remove', mismatch])
    return MarketplaceState(bool(canonical),
        any(p['name'] == CODEX_PLUGIN for p in plugins[CODEX_MARKETPLACE]),
        kind=kind or 'git', mismatch=mismatch, replacement=replacement,
        paths=[Path(canonical['root'])] if canonical else [],
        identity=[{key: canonical.get(key) for key in ('name', 'root', 'marketplaceSource')} if canonical else None,
                  [{key: row.get(key) for key in ('pluginId', 'installed', 'enabled', 'source', 'marketplaceSource')}
                   for row in plugins[CODEX_MARKETPLACE]]])


def codex_config_layers(output):
    """Native config/read supplies provenance missing from marketplace list JSON.

    No model/session is started. Bound all reads and always reap the stdio server.
    """
    if output.verbose:
        output.line('  $ codex app-server (config/read includeLayers, current cwd)', 'command')
    with tempfile.TemporaryFile() as errors:
        with subprocess.Popen(['codex', 'app-server'], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=errors) as process:
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    pending = b''
                    def request(identity, method, params):
                        nonlocal pending
                        process.stdin.write((json.dumps({'id': identity, 'method': method,
                                                        'params': params}) + '\n').encode())
                        process.stdin.flush()
                        deadline = time.monotonic() + 30
                        while time.monotonic() < deadline:
                            if b'\n' not in pending:
                                if not selector.select(max(0, deadline - time.monotonic())):
                                    break
                                chunk = os.read(process.stdout.fileno(), 65536)
                                if not chunk:
                                    break
                                pending += chunk
                                continue
                            line, pending = pending.split(b'\n', 1)
                            row = json.loads(line)
                            if not isinstance(row, dict):
                                raise ValueError('unknown app-server response')
                            if row.get('id') == identity:
                                if not isinstance(row.get('result'), dict):
                                    raise ValueError(f'{method} failed: {row.get("error")}')
                                return row['result']
                        raise ValueError(f'{method} timed out or closed')
                    init = request(1, 'initialize', {'clientInfo': {'name': 'kit-installer', 'version': '1'},
                                                   'capabilities': {'experimentalApi': True}})
                    result = request(2, 'config/read', {'includeLayers': True, 'cwd': str(Path.cwd())})
                    return init, result
            except (OSError, ValueError) as exc:
                marketplace_hold('Codex', f'cannot qualify writable config layers: {exc}')
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def codex_writable_registration(name, registration, output):
    init, result = codex_config_layers(output)
    home = init.get('codexHome')
    layers = result.get('layers')
    if not isinstance(home, str) or not Path(home).is_absolute() or not isinstance(layers, list):
        marketplace_hold('Codex', 'missing config layer provenance')
    expected = {'type': 'user', 'file': str(Path(home) / 'config.toml'), 'profile': None}
    config = result.get('config')
    effective = config.get('marketplaces', {}) if isinstance(config, dict) else {}
    effective = effective.get(name) if isinstance(effective, dict) else None
    if (not isinstance(effective, dict) or effective.get('source_type') != 'git'
            or effective.get('source') != registration['marketplaceSource']['source']):
        marketplace_hold('Codex', 'effective configuration and marketplace source disagree')
    matches = []
    for layer in layers:
        if not isinstance(layer, dict) or not isinstance(layer.get('config'), dict):
            marketplace_hold('Codex', 'unknown config layer')
        if layer.get('disabledReason'):
            continue
        plugins = layer['config'].get('plugins', {})
        if not isinstance(plugins, dict):
            marketplace_hold('Codex', 'unknown plugin config layer')
        for identity in plugins:
            if identity.endswith('@' + name) and (identity != f'{CODEX_PLUGIN}@{name}'
                                                  or layer.get('name') != expected):
                marketplace_hold('Codex', 'replacement affects another plugin or non-user plugin scope')
        entries = layer['config'].get('marketplaces', {})
        if not isinstance(entries, dict):
            marketplace_hold('Codex', 'unknown marketplace config layer')
        for key, entry in entries.items():
            if key.casefold() == name.casefold():
                matches.append((key, entry, layer.get('name')))
    source = registration['marketplaceSource']
    if (len(matches) != 1 or matches[0][0] != name or matches[0][2] != expected
            or not isinstance(matches[0][1], dict)
            or matches[0][1].get('source_type') != 'git'
            or matches[0][1].get('source') != source['source']
            or not os.access(Path(home), os.W_OK)
            or (Path(home, 'config.toml').exists() and not os.access(Path(home, 'config.toml'), os.W_OK))):
        marketplace_hold('Codex', 'replacement is not an unambiguous writable base-user Git registration')


def install_codex(output):
    state = reconcile_marketplace('codex', codex_registration,
        ['codex', 'plugin', 'marketplace', 'add', SOURCE, '--ref', 'main'], output)
    was = payload_revision(state)  # a Git marketplace moves in place: read it before the upgrade
    commands = []
    if state.kind != 'local':
        commands.append(['codex', 'plugin', 'marketplace', 'upgrade', CODEX_MARKETPLACE])
    if not state.installed:
        commands.append(['codex', 'plugin', 'add', f'{CODEX_PLUGIN}@{CODEX_MARKETPLACE}'])
    if commands:
        host_changes(commands, codex_registration, output, before=state.before)
    final = marketplace_readback('codex', codex_registration, output, before=state.before)
    if not final.registered or not final.installed or final.mismatch:
        marketplace_hold('Codex', 'partial state: expected installed ID not verified; repair and rerun')
    return Refresh(f'{CODEX_PLUGIN}@{CODEX_MARKETPLACE}{revision_note(was, final)} verified; '
                   'existing source/context preserved',
                   state.before, marketplace_evidence(final))


def opencode_config_dir():
    return Path(os.environ.get('XDG_CONFIG_HOME') or HOME / '.config') / 'opencode'


def opencode_evidence():
    config = opencode_config_dir()
    paths = [config / 'commands' / f'{name}.md' for name in ('plan-with-me', 'plan-for-me')]
    paths += [config / 'skills' / name / 'SKILL.md'
              for name in sorted(skill_folders(ROOT / 'adapters/skills') or ())]
    return installed_evidence(paths)


def install_opencode(output=None):
    output = output or Output()
    argv = [sys.executable, str(ROOT / 'adapters' / 'opencode' / 'install.py')]
    code, text = run_command(argv, output)
    if code:
        raise OSError(f'OpenCode installation failed (exit {code}): {failure_summary(text)}; '
                      'repair the reported cause and retry ./install.sh --only opencode')
    count = len(skill_folders(ROOT / 'adapters/skills') or ())
    return f'{count} skills and 2 planning commands in {opencode_config_dir()}'


def orbi_version(binary):
    result = subprocess.run([str(binary), '--version'], capture_output=True,
                            text=True, timeout=30)
    version = result.stdout.strip()
    if result.returncode or not re.fullmatch(r'orbi [0-9]+\.[0-9]+\.[0-9]+[a-zA-Z0-9.+-]*', version):
        raise OSError(f'{binary}: Orbi version verification failed; existing installation left untouched')
    return version


def orbi_editable_source(binary):
    """The checkout an editable uv tool CLI runs from, or None for any other install."""
    target = Path(binary).resolve()
    if target.parent.name != 'bin':
        return None
    try:
        receipt = tomllib.loads((target.parent.parent / 'uv-receipt.toml').read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return None
    for requirement in receipt.get('tool', {}).get('requirements', []):
        if isinstance(requirement, dict) and requirement.get('editable'):
            return requirement['editable']
    return None


def checkout_head(path):
    try:
        proc = subprocess.run(['git', '-C', str(path), 'rev-parse', 'HEAD'], capture_output=True,
                              text=True, timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def fleet_checkouts(fleet):
    """Deploy homes of deployments the refresh left running on its release."""
    homes = []
    for row in (fleet or {}).get('deployments', []):
        if row.get('status') not in ('started', 'current'):
            continue
        if row.get('deploy_home'):
            # The fleet refresh resolved it already (a relative deploy_home is under the config).
            homes.append(Path(row['deploy_home']))
            continue
        config = Path(row['config'])
        try:
            home = tomllib.loads(config.read_text(encoding='utf-8')).get('deploy_home')
        except (OSError, tomllib.TOMLDecodeError):
            continue
        homes.append(config.parent / home if home else config.parent)
    return homes


def install_orbi(output=None, release=None, checkouts=()):
    """Bring the CLI to the newest official stable release; never setup/tick a deployment."""
    output = output or Output()
    tag, head = release or orbi_latest_release()
    wanted = f'orbi {tag.removeprefix("v")}'
    destination = Path(os.environ.get('UV_TOOL_BIN_DIR') or BIN).absolute()
    candidates = [shutil.which('orbi'), destination / 'orbi', HOME / '.local/bin/orbi']
    existing = next((c for c in candidates if c and os.path.lexists(c)), None)
    previous = ''
    if existing:
        version = orbi_version(existing)
        previous = f' (was {version.removeprefix("orbi ")})'
        if version == wanted:
            return f'{existing}: {version} (newest release {tag}; kept)'
        if source := orbi_editable_source(existing):
            # A deployment's editable CLI follows its checkout, which the fleet refresh
            # pins. A checkout the refresh left behind (kept stopped) would hold the
            # shared CLI back: follow a deployment checkout on the release instead.
            current = next((home for home in checkouts if checkout_head(home) == head), None)
            if current is None or checkout_head(source) == head:
                return f'{existing}: {version} (editable from {source}; follows that checkout, not replaced)'
            return reinstall_editable_orbi(output, existing, current, source, wanted, tag, previous)
    uv = shutil.which('uv')
    if not uv:
        raise OSError('Orbi requires uv; install uv and retry ./install.sh --only orbi')
    if not shutil.which('git'):
        raise OSError('Orbi requires git to install the Orbi CLI; install git and retry ./install.sh --only orbi')
    argv = [uv, 'tool', 'install', '--force', '--python', '3.14', f'{ORBI_GIT}@{head}']
    output.line('  $ ' + shlex.join(argv), 'command')
    code, text = run_command(argv, output, extra_env={'UV_TOOL_BIN_DIR': str(destination)})
    if code:
        raise OSError(f'Orbi CLI installation failed (exit {code}): {failure_summary(text)}')
    binary = destination / 'orbi'
    version = orbi_version(binary)
    if version != wanted:
        raise OSError(f'{binary}: installed {version}, expected {wanted} from release {tag}')
    message = f'{binary}: {version}{previous}; newest release {tag}'
    on_path = shutil.which('orbi')
    if on_path and Path(on_path).resolve() != binary.resolve():
        message += f'; {on_path} comes first on PATH and was not replaced'
    return message


def reinstall_editable_orbi(output, existing, checkout, source, wanted, tag, previous):
    uv = shutil.which('uv')
    if not uv:
        raise OSError('Orbi requires uv; install uv and retry ./install.sh --only orbi')
    # The same form a deployment unit uses to bootstrap its editable CLI.
    argv = [uv, 'tool', 'install', '--force', '--reinstall', '--editable', '--python', '3.14', str(checkout)]
    output.line('  $ ' + shlex.join(argv), 'command')
    destination = Path(existing).parent
    code, text = run_command(argv, output, extra_env={'UV_TOOL_BIN_DIR': str(destination)})
    if code:
        raise OSError(f'Orbi CLI reinstall from {checkout} failed (exit {code}): {failure_summary(text)}')
    version = orbi_version(existing)
    if version != wanted:
        raise OSError(f'{existing}: reinstalled {version}, expected {wanted} from release {tag}')
    return (f'{existing}: {version}{previous}; editable from {checkout} on {tag} '
            f'(the previous checkout {source} is not on it)')


def orbi_control_module():
    path = ROOT / 'skills/orbi/scripts/orbi_control.py'
    spec = importlib.util.spec_from_file_location('kit_installer_orbi_control', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    previous = sys.dont_write_bytecode
    try:
        # Match the lifecycle helper's regular `python -B` entry point.
        sys.dont_write_bytecode = True
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
        del sys.modules[spec.name]
    return module


def orbi_latest_release():
    """(tag, commit) of the newest official stable release, by the fleet refresh's own rule."""
    module = orbi_control_module()
    try:
        return module.official_latest_release(module.Context(noninteractive=True))
    except module.ControlError as error:
        raise OSError(f'Orbi release resolution failed: {error}') from error


def refresh_orbi_fleet(*, report_progress=None):
    module = orbi_control_module()
    return module.installer_fleet(module.Context(noninteractive=True), report_progress=report_progress)


# A current deployment is pinned to the newest release with its timers on;
# the refresh left it running instead of restarting it.
FLEET_LABELS = {'current': 'already current (left running)',
                'kept_stopped': 'stopped by /orbi stop or /orbi pause (left stopped)'}


def ignored_config_reason(path, receipt):
    """Why an orbi.toml outside the installed deployments is ignored, naming the
    deployment that already serves its repository when there is one."""
    try:
        repos = tomllib.loads(Path(path).expanduser().read_text()).get('source_repos') or []
    except (OSError, ValueError):
        repos = []
    if any(str(repo).startswith('OWNER/') for repo in repos):
        return "an unedited copy of Orbi's example config; fill it in or delete it"
    wanted = {str(repo).casefold() for repo in repos}
    for row in receipt.get('deployments', []):
        if str(row.get('repo', '')).casefold() in wanted:
            name = row['repo'].rsplit('/', 1)[-1]
            return f"a stale copy: the {name} deployment uses {row['config']}"
    return 'no installed Orbi service uses it'


def orbi_fleet_summary(receipt, *, verbose=False):
    status = receipt['status']
    if status == 'no_deployments':
        summary = 'No installed Orbi deployment verified; CLI only'
    else:
        rows = receipt['deployments']
        counts = Counter(row['status'] for row in rows)
        if status == 'completed':
            counts.update(row['engine_update'] for row in rows if row['status'] not in FLEET_LABELS)
        summary = f'Orbi fleet {status}'
        if counts:
            summary += ': ' + ', '.join(f"{count} {FLEET_LABELS.get(label, label.replace('_', ' '))}"
                                        for label, count in counts.items())
    if names := receipt.get('not_checked'):
        system = receipt.get('not_checked_system', [])
        running = [name for name in receipt.get('not_checked_running', []) if name in system]
        people = [name for name in names if name not in system]
        offline = [name for name in system if name not in running]
        # System accounts below the login UID range cannot hold a deployment a user can act on:
        # count them only in verbose output so every default run does not repeat them.
        listed = people + ([f"{len(offline)} system account{'s' if len(offline) > 1 else ''}"]
                           if offline and verbose else [])
        if listed:
            listed = [f"{', '.join(listed)} (home unreadable, no running manager, no linger)"]
        if verbose and running:
            listed.append(f"{len(running)} running system account{'s' if len(running) > 1 else ''}"
                          ' (home or manager inaccessible, no login shell)')
        if listed:
            summary += f"; not checked: {', '.join(listed)}"
    for path in receipt.get('ignored_configs', []):
        summary += f'; ignored {path} ({ignored_config_reason(path, receipt)})'
    return summary


def orbi_fleet_details(receipt, *, verbose=False):
    failed = receipt['status'] != 'completed'
    lines = [f"Orbi fleet {receipt['status']}"]
    if error := receipt.get('error'):
        where = ' '.join(error[key] for key in ('config', 'unit', 'step') if error.get(key))
        lines[0] += f": {where + ': ' if where else ''}{error['message']}"
        if error.get('fix'):
            lines.append(error['fix'])
    for path in receipt.get('repaired_unit_fragments', []):
        lines.append(f'Removed group/other write permission: {path}')
    deployments = receipt['deployments']
    names = Counter(row['repo'].rsplit('/', 1)[-1] for row in deployments)
    # A deployment the refresh never touched needs no repair of its own: count it once.
    untouched = [row for row in deployments if failed and row['status'] == 'untouched' and not row['steps']]
    healthy = {}  # (result, slots) -> names, for one line per shared outcome
    for row in deployments:
        if row in untouched and not verbose:
            continue
        result = FLEET_LABELS.get(row['status']) or \
            f"{row['status']} ({row.get('engine_update', 'not_applied').replace('_', ' ')})"
        needs_repair = failed and row['status'] not in ('started', 'kept_stopped')
        if needs_repair:
            line = f"{row['config']}: {result}"
        else:
            slug = row['repo'].rsplit('/', 1)[-1]
            # Different owners can deploy repositories with the same basename.
            name = ' '.join((row['repo'] if names[slug] > 1 else slug).splitlines())
            slots = row.get('slots', 'unknown')  # older delegated receipts omit the count
            line = f"{name}  {result}, {slots} {'slot' if slots == 1 else 'slots'}"
            if verbose:
                line += f"; {row['config']}"
            else:
                healthy.setdefault((result, slots), []).append((len(lines), name, line))
        if verbose or needs_repair:
            steps = ', '.join(step['step'] + (' ' + step['unit'] if 'unit' in step else '')
                              for step in row['steps'])
            if steps:
                line += f'; completed: {steps}'
            if needs_repair:
                line += f"; {row['recovery']}"
        lines.append(line)
    # Deployments that ended the same way share one line: names stay, repeats go.
    for (result, slots), group in healthy.items():
        if len(group) > 1:
            first = group[0][0]
            unit = 'slot' if slots == 1 else 'slots'
            lines[first] = (f"{len(group)} deployments {result}, {slots} {unit} each: "
                            + ', '.join(name for _, name, _ in group))
            for index, _, _ in group[1:]:
                lines[index] = None
    lines = [line for line in lines if line is not None]
    if any(row['status'] == 'kept_stopped' for row in deployments):
        lines.append('To start a stopped deployment again, run /orbi start in its repository. '
                     'For a paused deployment, run /orbi resume.')
    if untouched and not verbose:
        count = len(untouched)
        lines.append(f"{count} other deployment{'s were' if count > 1 else ' was'} not touched "
                     '(left as they were; --verbose lists them)')
    if 'recovery' in receipt:
        lines.append(receipt['recovery'])
    return '\n  '.join(lines)


def orbi_item(output=None):
    return Item('orbi', 'Orbi host deployment refresh / CLI bootstrap',
                note='stops, updates and restarts verified local Linux deployments; '
                     'timers turned off without /orbi stop or /orbi pause can restart; --skip orbi opts out',
                missing='unsupported Orbi platform: Windows' if platform.system() == 'Windows' else '',
                steps=[Step('verify local managers and ownership; stop deployments without natural drain, '
                            'pin and validate the newest official stable release, then restart scheduling '
                            'and authorized services except on deployments kept off by /orbi stop or /orbi pause; '
                            'a fleet already pinned to that release with all '
                            'configured timers on is left running; '
                            'macOS has no lifecycle mutations; then bring a non-editable CLI to that release with '
                            f'uv tool install --force --python 3.14 {ORBI_GIT}@<release commit>',
                            run=refresh_orbi_fleet)],
                inputs=lambda: installed_evidence([Path(shutil.which('orbi') or
                    Path(os.environ.get('UV_TOOL_BIN_DIR') or BIN).absolute() / 'orbi')]))


LADYBIRD_RELEASES = 'https://download.ladybird.org/releases.json'
LADYBIRD_DOWNLOADS = 'https://download.ladybird.org/'
LADYBIRD_ARCH = {'x86_64': 'x86_64', 'amd64': 'x86_64', 'aarch64': 'aarch64', 'arm64': 'aarch64'}
LADYBIRD_LAYOUTS = (('usr/bin/ladybird', 'usr/bin/ladybird-driver'),
                    ('usr/bin/Ladybird', 'usr/bin/WebDriver'))


def ladybird_arch():
    """The AppImage architecture for this host, or None where Ladybird ships no AppImage."""
    return LADYBIRD_ARCH.get(platform.machine().lower()) if platform.system() == 'Linux' else None


def ladybird_root():
    """Unpacked releases live here; only the linked one is kept."""
    data = os.environ.get('XDG_DATA_HOME') or str(Path(os.environ.get('HOME', str(HOME))) / '.local/share')
    return Path(data) / 'kit' / 'ladybird'


def fetch(url, destination, *, max_bytes, max_time):
    """Download one HTTPS file with curl, bounded in size and time."""
    argv = ['curl', '--disable', '--proto', '=https', '--proto-redir', '=https', '--tlsv1.2',
            '--location', '--max-redirs', '5', '--connect-timeout', '15', '--max-time', str(max_time),
            '--max-filesize', str(max_bytes), '--fail', '--silent', '--show-error',
            '--output', str(destination), url]
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                            errors='replace', timeout=max_time + 10)
    if result.returncode:
        raise OSError(f'download of {url} failed: {failure_summary(result.stderr)} (exit {result.returncode})')
    if not 0 < destination.stat().st_size <= max_bytes:
        raise OSError(f'download of {url} is empty or exceeds its size limit')


def ladybird_release(arch):
    """The newest published version and its AppImage entry from Ladybird's release index."""
    try:
        with tempfile.TemporaryDirectory(prefix='kit-ladybird-check-') as directory:
            index = Path(directory) / 'releases.json'
            fetch(LADYBIRD_RELEASES, index, max_bytes=4 * 1024 * 1024, max_time=30)
            data = json.loads(index.read_text(encoding='utf-8'))
        if not isinstance(data, dict) or data.get('format') != 1 or not isinstance(data.get('releases'), list):
            raise ValueError('unknown release index format')
        found = []
        for release in data['releases']:
            version = release.get('version') if isinstance(release, dict) else None
            if not isinstance(version, str) or not re.fullmatch(r'[0-9]+(\.[0-9]+)+', version):
                continue
            name = f'ladybird-{version}-Linux-{arch}.AppImage'
            for asset in release.get('downloads') or []:
                if isinstance(asset, dict) and asset.get('name') == name:
                    if (not str(asset.get('url', '')).startswith(LADYBIRD_DOWNLOADS)
                            or not re.fullmatch(r'[0-9a-f]{64}', str(asset.get('sha256', '')))
                            or not isinstance(asset.get('size'), int) or asset['size'] <= 0):
                        raise ValueError(f'malformed entry for {name}')
                    found.append((tuple(map(int, version.split('.'))), version, asset))
        if not found:
            raise ValueError(f'no Linux {arch} AppImage in the release index')
        _, version, asset = max(found, key=lambda row: row[0])
        return version, asset
    except (OSError, ValueError, AttributeError, TypeError, subprocess.SubprocessError) as exc:
        raise OSError(f'Ladybird release check failed: {exc}; installation preserved; '
                      'retry ./install.sh --only ladybird') from exc


def ladybird_version(binary):
    """Ask the binary itself; Qt needs a platform plugin even for --version."""
    try:
        result = subprocess.run([str(binary), '--version'], stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, errors='replace', timeout=30,
                                env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r'^Version (\S+)$', result.stdout, re.MULTILINE)
    return match.group(1) if not result.returncode and match else None


def replace_link(path, target):
    """Point BIN/<name> at target; a link into Kit's Ladybird folder is replaced, anything else kept."""
    note = ''
    if path.is_symlink() and Path(os.readlink(path)) == target:
        return note
    if os.path.lexists(path):
        ours = path.is_symlink() and ladybird_root() in Path(os.readlink(path)).parents
        if not ours:
            note = f' (the old one is {set_aside(path, backup_dir=HOME / ".local/state/kit/backups")})'
    staged = path.with_name(f'.{path.name}.kit-new')
    if os.path.lexists(staged):
        staged.unlink()
    staged.symlink_to(target)
    os.replace(staged, path)
    return note


def install_ladybird(output=None):
    """Install the newest Ladybird AppImage, checksum verified and unpacked, as ladybird and ladybird-driver."""
    arch = ladybird_arch()
    if not arch:
        raise OSError(f'Ladybird ships no AppImage for {platform.system()} {platform.machine()}')
    if not shutil.which('curl'):
        raise OSError('Ladybird requires curl; install it and retry --only ladybird')
    BIN.mkdir(parents=True, exist_ok=True)
    browser, driver = BIN.absolute() / 'ladybird', BIN.absolute() / 'ladybird-driver'
    before = ladybird_version(browser) if os.path.lexists(browser) else None
    version, asset = ladybird_release(arch)
    root = ladybird_root()
    release = root / version
    links = (browser, driver)
    if before == version and all(link.is_symlink() for link in links):
        targets = tuple(link.readlink() for link in links)
        if (any(targets == tuple(release / path for path in layout) for layout in LADYBIRD_LAYOUTS)
                and all(target.is_file() and os.access(target, os.X_OK) for target in targets)):
            return f'{browser}: Ladybird {version}; current (release checked; download skipped)'

    root.mkdir(parents=True, exist_ok=True)
    # Unpack beside the final folder so the move into place is one rename.
    with tempfile.TemporaryDirectory(prefix='.download-', dir=root) as directory:
        image = Path(directory) / asset['name']
        fetch(asset['url'], image, max_bytes=asset['size'], max_time=1800)
        size, digest = image.stat().st_size, hashlib.sha256()
        with image.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        if size != asset['size'] or digest.hexdigest() != asset['sha256']:
            raise OSError(f'{asset["name"]} does not match the size and SHA-256 in the release index; '
                          'nothing was replaced')
        image.chmod(0o700)
        # Unpacking needs no FUSE, and gives the WebDriver binary its own command.
        unpack = subprocess.run([str(image), '--appimage-extract'], cwd=directory, stdin=subprocess.DEVNULL,
                                capture_output=True, text=True, errors='replace', timeout=600)
        if unpack.returncode:
            raise OSError(f'{asset["name"]} did not unpack: {failure_summary(unpack.stderr or unpack.stdout)}; '
                          'nothing was replaced')
        unpacked = Path(directory) / 'squashfs-root'
        layout = next((layout for layout in LADYBIRD_LAYOUTS
                       if all((unpacked / path).is_file() and os.access(unpacked / path, os.X_OK)
                              for path in layout)), None)
        if layout is None:
            expected = ' or '.join(' and '.join(pair) for pair in LADYBIRD_LAYOUTS)
            raise OSError(f'{asset["name"]} unpacked without a complete executable layout: expected {expected}; '
                          'nothing was replaced')
        if ladybird_version(unpacked / layout[0]) != version:
            raise OSError(f'the unpacked Ladybird does not report version {version}; nothing was replaced')
        if os.path.lexists(release):
            shutil.rmtree(release)  # an unlinked or broken earlier unpack of this version
        os.rename(unpacked, release)
    notes = ''.join(replace_link(link, release / path) for link, path in zip(links, layout))
    if ladybird_version(browser) != version:
        raise OSError(f'{browser} does not report version {version} after linking')
    for old in root.iterdir():
        if old != release and not old.name.startswith('.'):
            shutil.rmtree(old, ignore_errors=True)
    was = f' (was {before})' if before else ''
    return f'{browser}: Ladybird {version}{was}; {driver} for WebDriver{notes}'


def ladybird_item():
    arch = ladybird_arch()
    return Item('ladybird', 'Ladybird browser for headless page checks and WebDriver',
                note='official AppImage, SHA-256 checked and unpacked; no FUSE or root needed',
                missing='' if arch else f'no Ladybird AppImage for {platform.system()} {platform.machine()} '
                                        '(needs Linux x86-64 or ARM64)',
                steps=[Step(f'read {LADYBIRD_RELEASES}; skip a linked current release; otherwise download the '
                            'Linux AppImage, check its size and SHA-256, unpack it under '
                            f'{ladybird_root()} and link {BIN}/ladybird and {BIN}/ladybird-driver; '
                            'verify ladybird --version', run=install_ladybird)],
                inputs=lambda: installed_evidence([BIN.absolute() / 'ladybird', BIN.absolute() / 'ladybird-driver']))


PI_BOLT_INSTALLER = 'https://pi-bolt.opensec.in/install.sh'
PI_BOLT_RELEASES = 'https://api.github.com/repos/opensec-git/Pi-Bolt/releases'
PI_BOLT_VERSION = r'[0-9]+\.[0-9]+\.[0-9]+'
PI_BOLT_TAG = rf'(?:pi-)?bolt-v({PI_BOLT_VERSION})'
PI_BOLT_TARGET = r'(?:linux|darwin)-(?:arm64|x64)(?:-musl)?(?:-baseline|-jit)?, JIT (?:on|off)'


def pi_bolt_version(destination, expected=None):
    """Verify the linked destination executable, never another pi-bolt on PATH."""
    version = subprocess.run([str(destination / 'pi-bolt'), '--version'],
                             stdin=subprocess.DEVNULL, capture_output=True, text=True,
                             errors='replace', timeout=30)
    banner = version.stdout.removesuffix('\n')
    # In the older banner the first number is Pi's version, not Pi-Bolt's.
    match = (re.fullmatch(rf'Pi-Bolt ({PI_BOLT_VERSION}), Pi {PI_BOLT_VERSION}, {PI_BOLT_TARGET}', banner)
             or re.fullmatch(rf'{PI_BOLT_VERSION} \(Pi-Bolt ({PI_BOLT_VERSION}), {PI_BOLT_TARGET}\)', banner)
             or re.fullmatch(rf'({PI_BOLT_VERSION})', banner))
    if version.returncode or not match:
        raise OSError('Pi-Bolt destination version verification failed')
    if expected and match.group(1) != expected:
        raise OSError(f'expected Pi-Bolt {expected}, found {match.group(1)}')
    return banner


def pi_bolt_version_key(version):
    return tuple(map(int, version.split('.')))


def pi_bolt_release(output):
    """Upstream stable latest / explicit tag / highest numeric tag in 30 beta releases."""
    requested = os.environ.get('PIBOLT_VERSION') or 'latest'
    pin = re.fullmatch(PI_BOLT_TAG, requested)
    channel = os.environ.get('PIBOLT_CHANNEL') or 'stable'
    source = os.environ.get('PIBOLT_SOURCE') or 'auto'
    prefix = os.environ.get('PREFIX', '')
    termux = platform.system() == 'Linux' and prefix and (
        os.environ.get('TERMUX_VERSION') or prefix.endswith('/com.termux/files/usr'))
    # Leave alternate payload sources, install actions and invalid overrides to upstream.
    if (termux or os.environ.get('PIBOLT_DOWNLOAD_BASE')
            or os.environ.get('PIBOLT_NO_PATH') == '1' or os.environ.get('PIBOLT_LAUNCHER') == '1'
            or os.environ.get('PIBOLT_PASEO') not in (None, '', 'no')
            or source not in ('auto', 'npm', 'github') or channel not in ('stable', 'beta')
            or (requested != 'latest' and not pin)):
        return None
    beta_list = requested == 'latest' and channel == 'beta'
    # GitHub includes asset metadata for every row; the 30-release listing can exceed 1 MiB.
    max_bytes = (8 if beta_list else 1) * 1024 * 1024
    # Curl before 8.4 cannot enforce --max-filesize during an unknown-length transfer.
    # Rate and time bound that transfer too; the size check rejects any oversized result.
    rate = '512K' if beta_list else '64K'
    try:
        if pin:
            # Match upstream release_tag(): both prefixes are accepted as input.
            version = pin.group(1)
            tag_prefix = 'pi-bolt-v' if pi_bolt_version_key(version) >= (1, 5, 1) else 'bolt-v'
            requested = tag_prefix + version
            url = f'{PI_BOLT_RELEASES}/tags/{requested}'
        elif beta_list:
            url = f'{PI_BOLT_RELEASES}?per_page=30'
        else:
            url = f'{PI_BOLT_RELEASES}/latest'
        with tempfile.TemporaryDirectory(prefix='kit-pi-bolt-check-') as directory:
            metadata = Path(directory) / 'release.json'
            metadata.touch(mode=0o600)
            argv = ['curl', '--disable', '--proto', '=https', '--proto-redir', '=https',
                    '--tlsv1.2', '--location', '--max-redirs', '5', '--connect-timeout', '10',
                    '--max-time', '30', '--max-filesize', str(max_bytes), '--limit-rate', rate,
                    '--fail', '--silent', '--show-error', '--header', 'Accept: application/vnd.github+json',
                    '--output', str(metadata), url]
            if output.verbose:
                output.line('  $ ' + shlex.join(argv), 'command')
            code, text = run_command(argv, output, timeout=40)
            if code:
                raise OSError(f'{failure_summary(text)} (exit {code})')
            if not 0 < metadata.stat().st_size <= max_bytes:
                raise ValueError('empty or oversized release metadata')
            data = json.loads(metadata.read_text(encoding='utf-8'))
        rows = data if beta_list else [data]
        if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
            raise ValueError('malformed release metadata')
        tags = []
        for row in rows:
            tag = row.get('tag_name')
            if not isinstance(tag, str) or not isinstance(row.get('draft'), bool) or not isinstance(row.get('prerelease'), bool):
                raise ValueError('malformed release metadata')
            match = re.fullmatch(PI_BOLT_TAG, tag)
            if not beta_list and not match:
                raise ValueError(f'unrecognized Pi-Bolt release tag {ascii(tag[:80])} '
                                 '(expected pi-bolt-vX.Y.Z or bolt-vX.Y.Z)')
            if match and not row['draft']:
                if requested != 'latest' and tag != requested:
                    raise ValueError('release tag does not match request')
                if requested == 'latest' and not beta_list and row['prerelease']:
                    raise ValueError('stable metadata selects a prerelease')
                tags.append(match.group(1))
        if not tags:
            raise ValueError('no Pi-Bolt release tag in metadata')
        return max(tags, key=pi_bolt_version_key)
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError) as exc:
        raise OSError(f'Pi-Bolt release check failed: {exc}; installation preserved; '
                      'retry ./install.sh --only pi-bolt') from exc


def pi_bolt_current(destination, release):
    """Conservative proof of an upstream build/link; unknown layouts use official repair.

    Selection and manifest/banner formats follow upstream install.sh, build-pi.sh
    and version-fast-path.ts. Special launch/Termux modes are left to upstream.
    """
    if not release:
        return None
    try:
        system = platform.system().lower()
        arm = platform.machine().lower() in ('arm64', 'aarch64')
        if system not in ('linux', 'darwin') or (system == 'darwin' and not arm):
            return None
        musl = ''
        if system == 'linux' and not arm:
            try:
                libc = subprocess.run(['ldd', '--version'], capture_output=True, text=True,
                                      errors='replace', timeout=5)
            except FileNotFoundError:
                pass  # upstream's is_musl finds no musl marker when ldd is absent
            else:
                musl = '-musl' if 'musl' in libc.stdout + libc.stderr else ''
        variant = os.environ.get('PIBOLT_VARIANT') or ''
        if variant == 'jit':
            variant = 'arm64-jit' if arm else f'x64{musl}-jit'
        elif not variant:
            if arm:
                variant = 'arm64'
            else:
                try:
                    avx2 = re.search(r'\bavx2\b', Path('/proc/cpuinfo').read_text(errors='replace'))
                except OSError:
                    avx2 = None  # upstream's grep selects baseline if cpuinfo is unavailable
                variant = f'x64{musl}' + ('' if avx2 else '-baseline')
        allowed = ('arm64', 'arm64-jit') if arm else tuple(
            f'x64{musl}{suffix}' for suffix in ('', '-baseline', '-jit'))
        if variant not in allowed:
            return None
        install_root = os.environ.get('PIBOLT_INSTALL') or str(HOME / '.pi-bolt')
        if not install_root.startswith('/'):
            pwd = os.environ.get('PWD') or os.getcwd()
            if not os.path.isabs(pwd) or not Path(pwd).is_dir() or not os.path.samefile(pwd, '.'):
                pwd = os.getcwd()
            install_root = f'{pwd}/{install_root}'
        root = Path(install_root)
        name = f'pi-bolt-{system}-{variant}'
        build = root / name
        if build.is_symlink() or (build / 'pi').is_symlink():
            return None
        jit = 'on' if variant.endswith('-jit') else 'off'
        channel_file = root / 'channel'
        if channel_file.is_symlink() or (channel_file.exists() and not channel_file.is_file()):
            return None
        channel = channel_file.read_text().strip() if channel_file.is_file() else 'stable'
        # Upstream selects stable latest when the override is unset, but preserves
        # the stored channel for future native updates. Only an explicit override
        # requests a channel change during this install.
        requested_channel = os.environ.get('PIBOLT_CHANNEL')
        if channel not in ('stable', 'beta') or (requested_channel and channel != requested_channel):
            return None
        target = build / 'pi'
        start = build / 'pi-start'
        launcher = root / f'{name}.start'
        if system == 'linux' and variant == 'x64' and (os.path.lexists(start) or launcher.is_file()):
            if (not launcher.is_file() or launcher.is_symlink() or (os.path.lexists(start) and
                    (not start.is_file() or start.is_symlink() or not os.access(start, os.X_OK)))):
                return None
            target = launcher
            # The generated script embeds upstream's literal install path.
            quoted = f'{install_root}/{name}'.replace("'", "'\\''")
            expected = (f"#!/bin/sh\ndir='{quoted}'\n"
                        'if [ -x "$dir/pi-start" ]; then exec "$dir/pi-start" "$@"; fi\n'
                        'exec "$dir/pi" "$@"\n')
            if target.read_text() != expected:
                return None
        binary = destination / 'pi-bolt'
        if not binary.is_symlink() or binary.resolve(strict=True) != target.resolve(strict=True):
            return None
        # --version bypasses the normal CLI, including export's mandatory sibling assets.
        required = ['pi', 'pi-bolt.txt', 'package.json', 'README.md', 'photon_rs_bg.wasm',
                    'export-html/template.html', 'export-html/template.css', 'export-html/template.js',
                    'export-html/vendor/highlight.min.js', 'export-html/vendor/marked.min.js',
                    'export-html/vendor/marked-cjk-friendly.min.js']
        native_platform = f'{system}-{"arm64" if arm else "x64"}'
        helper = 'darwin-platform.node' if system == 'darwin' else 'linux-platform-x11.node'
        required += [f'native/{system}/prebuilds/{native_platform}/{helper}']
        if system == 'darwin':
            required += ['pi-bin', 'pi-spawn']
        if any(not (build / file).is_file() or not (build / file).stat().st_size for file in required):
            return None
        executables = [target, build / 'pi']
        if system == 'darwin':
            executables += [build / 'pi-bin', build / 'pi-spawn']
        if any(not os.access(binary, os.X_OK) for binary in executables):
            return None
        if any(not (build / folder).is_dir() or not any((build / folder).iterdir())
               for folder in ('docs', 'examples', 'theme', 'assets')):
            return None
        pi_version = json.loads((build / 'package.json').read_text()).get('version')
        if not isinstance(pi_version, str) or not re.fullmatch(PI_BOLT_VERSION, pi_version):
            return None
        banner = pi_bolt_version(destination)
        target_info = f'{system}-{variant}, JIT {jit}'
        if banner not in (f'Pi-Bolt {release}, Pi {pi_version}, {target_info}',
                          f'{pi_version} (Pi-Bolt {release}, {target_info})'):
            return None
        manifest = (build / 'pi-bolt.txt').read_text().splitlines()
        expected = f'Pi-Bolt {release} (Pi {pi_version}), {target_info}, built '
        if not (len(manifest) == 1 and re.fullmatch(re.escape(expected) + r'[0-9]{4}-[0-9]{2}-[0-9]{2}', manifest[0])):
            return None
        return banner
    except (OSError, ValueError, IndexError, AttributeError, RuntimeError, subprocess.SubprocessError):
        return None


def install_pi_bolt(output=None):
    """Check freshness before downloading; only a proven current build skips upstream."""
    output = output or Output()
    destination = BIN.absolute()
    for command in ('curl', 'sh'):
        if not shutil.which(command):
            raise OSError(f'Pi-Bolt requires {command}; install it and retry --only pi-bolt')

    release = None
    if os.path.lexists(destination / 'pi-bolt'):
        release = pi_bolt_release(output)
        current = pi_bolt_current(destination, release)
        if current:
            return f'{destination / "pi-bolt"}: {current}; current (release checked; native install skipped)'

    def run(argv, stage, env=None):
        if output.verbose:
            output.line('  $ ' + shlex.join(argv), 'command')
        code, text = run_command(argv, output, env)
        if code:
            raise OSError(f'{stage}: {failure_summary(text)} (exit {code})')

    with tempfile.TemporaryDirectory(prefix='kit-pi-bolt-') as directory:
        installer = Path(directory) / 'install.sh'
        installer.touch(mode=0o600)
        run(['curl', '--disable', '--proto', '=https', '--proto-redir', '=https',
             '--tlsv1.2', '--location', '--max-redirs', '5', '--connect-timeout', '15',
             '--max-time', '300', '--max-filesize', '1048576', '--fail', '--silent',
             '--show-error', '--output', str(installer), PI_BOLT_INSTALLER], 'Pi-Bolt installer download failed')
        if not 0 < installer.stat().st_size <= 1048576:
            raise OSError('Pi-Bolt installer download is empty or exceeds its size limit')
        # A non-interactive run takes the default action and never installs OpenSec's
        # optional extensions; the payload keeps upstream's default location.
        env = {'PIBOLT_BIN_DIR': str(destination), 'PIBOLT_YES': '1', 'PIBOLT_EXTENSIONS': 'no'}
        if output.verbose:
            output.line('  Environment: ' + shlex.join(f'{key}={value}' for key, value in env.items()), 'command')
        try:
            run(['sh', str(installer)], 'Pi-Bolt upstream installer failed', env)
            if release is None and (pin := re.fullmatch(PI_BOLT_TAG, os.environ.get('PIBOLT_VERSION', ''))):
                release = pin.group(1)
            version = pi_bolt_version(destination, release)
        except (OSError, subprocess.SubprocessError) as exc:
            raise OSError(f'{exc}; upstream may have left a partial installation; no rollback performed') from exc
    return f'{destination / "pi-bolt"}: {version}'


def pi_bolt_evidence():
    """Track the native executables even when the link and launcher stay identical."""
    binary = BIN.absolute() / 'pi-bolt'
    paths = [binary]
    if binary.is_symlink() and binary.exists():
        target = binary.resolve()
        if target.name == 'pi-bolt-linux-x64.start':
            build = target.with_suffix('')
            paths.extend((build / 'pi', build / 'pi-start'))
        elif target.name == 'pi' and target.parent.name in ('pi-bolt-darwin-arm64', 'pi-bolt-darwin-arm64-jit'):
            paths.extend((target.parent / 'pi-bin', target.parent / 'pi-spawn'))
    evidence = installed_evidence(paths)
    if len(paths) > 1 and not evidence.get('error'):
        # Service definitions reference the public command even when only its payload changes.
        inputs = evidence['inputs']
        inputs[str(binary)] = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    return evidence


def pi_bolt_item(output=None):
    system, machine = platform.system(), platform.machine().lower()
    supported = ((system == 'Darwin' and machine in ('arm64', 'aarch64'))
                 or (system == 'Linux' and machine in ('x86_64', 'amd64', 'aarch64', 'arm64')))
    destination = BIN.absolute()
    return Item('pi-bolt', 'Pi-Bolt native Pi executable',
                note='native Pi build; reuses ~/.pi/agent; optional extensions stay off',
                missing='' if supported else f'unsupported Pi-Bolt platform: {system} {machine} (needs GNU/Linux x86-64/ARM64 or macOS Apple silicon)',
                steps=[Step('check Pi-Bolt release selection for existing builds; skip a proven match; '
                            f'otherwise bootstrap/repair: download {PI_BOLT_INSTALLER} privately and run the unmodified sh installer '
                            f'with PIBOLT_BIN_DIR={destination} PIBOLT_YES=1 PIBOLT_EXTENSIONS=no; '
                            f'verify {destination}/pi-bolt --version',
                            run=lambda: install_pi_bolt(output))], inputs=pi_bolt_evidence)


def skill_folders(folder):
    """Names of the skill folders in ``folder``; None when it exists but cannot be read."""
    try:
        return {p.name for p in folder.iterdir() if (p / 'SKILL.md').is_file()}
    except FileNotFoundError:
        return set()  # no such folder: this side ships nothing, or an older layout
    except OSError:
        return None   # unreadable: cannot prove what it ships


def missing_package_skills(package, *, verify=False):
    """Skill folders this checkout ships that the installed package checkout lacks.

    Every install runs `pi-bolt update`, so this is the post-refresh proof: a package that
    still lacks a shipped folder has not reached Pi, and the skill has no
    `/skill:<name>` and no command. An unreadable inventory permits a repair
    attempt but cannot prove that a refresh succeeded.
    """
    shipped, present = skill_folders(ROOT / 'adapters/skills'), skill_folders(package / 'adapters/skills')
    if not shipped or present is None:
        if verify:
            raise OSError('cannot verify Kit skill inventory; check access to both adapters/skills directories')
        return []
    return sorted(shipped - present)


def install_pi_package(output=None, mode='install'):
    """Refresh the package on every install and update; a kept copy goes stale.

    Keeping a package whose skill folders merely exist leaves edited and removed
    skills live forever, so `install` no longer short-circuits to `kept`: it runs the
    same `pi-bolt update` as `update` and proves the result afterwards. The reason line
    still names what made a copy out of date. A refresh that cannot reach the source
    fails this item with its cause instead of claiming a complete install.
    """
    output = output or Output()
    destination = BIN.absolute()
    binary = destination / 'pi-bolt'
    try:
        pi_bolt_version(destination)
    except (OSError, subprocess.SubprocessError) as exc:
        raise OSError(f'{binary}: usable destination Pi-Bolt required: {exc}; '
                      'run ./install.sh --only pi-bolt,pi') from exc
    probe_error = None
    try:
        package = pi_package(binary=binary, strict=True)
    except (OSError, subprocess.SubprocessError) as exc:
        package, probe_error = None, str(exc)
    before = installed_evidence(([package] if package else []) + [pi_settings_path()],
                                identity=str(package) if package else None)
    was = git_short_head(package) if package else None
    if probe_error:
        before['error'] = probe_error
    try:
        action = 'update' if package else 'install'
        reason = ''
        if package:
            stale = missing_package_skills(package)
            if mode == 'update':
                reason = 'update requested'
            elif stale:
                reason = f'skills missing: {", ".join(stale)}'
            else:
                reason = 'every install refreshes the installed package'
        if reason and output.verbosity:
            output.line(f'  refreshing {package} ({reason})')
        argv = [str(binary), action, PI_SOURCE]
        if output.verbose:
            output.line('  $ ' + shlex.join(argv), 'command')
        code, text = run_command(argv, output, timeout=600)
        if action == 'update' and code != 124 and (why := retry_reason(code, text)):
            # Only an update of an existing package is rerun; a timeout already took 600s.
            output.line(f'  {binary.name} update {why}; retrying once')
            code, text = run_command(argv, output, timeout=600)
        if code:
            raise OSError(f'Pi package {action} failed (exit {code}): {failure_summary(text)}; '
                          'repair the reported cause and retry ./install.sh --only pi')
        package = pi_package(binary=binary)
        missing = missing_package_skills(package, verify=True) if package else []
        if not package or missing:
            detail = f'skills still missing: {", ".join(missing)}' if package else 'package is not registered at an existing directory'
            if missing:
                local, installed = git_short_head(ROOT), git_short_head(package)
                if local and installed and local != installed:
                    detail += (f'; package at {installed}, installer at {local}. '
                               'Check that the missing skills have reached upstream main')
            raise OSError(f'Pi package {action} did not complete: {detail}; '
                          'check Pi-Bolt output and PI_OFFLINE (offline mode skips package updates), '
                          'then retry ./install.sh --only pi')
        skills = skill_folders(package / 'adapters/skills')
        count = f'{len(skills)} skills' if skills else 'Kit package'
        # Lead with what Pi now has; the command that put it there follows.
        note = commit_note(was, git_short_head(package))
        return Refresh(f'{count}{note} in {package} ({binary.name} {action} {PI_SOURCE})', before,
                       installed_evidence([package, pi_settings_path()], identity=str(package)))
    except (OSError, subprocess.SubprocessError) as exc:
        exc.installed_evidence = before
        raise


def items(output=None, mode='install'):
    bolt = pi_bolt_item(output)
    binary = BIN.absolute() / 'pi-bolt'
    pi = Item('pi', 'Kit package for Pi (through Pi-Bolt) + bundled Ponytail',
              note='requires usable Pi-Bolt in the Kit binary directory; never runs stock Pi',
              missing=bolt.missing,
              steps=[Step(f'verify {binary} --version; if unusable run ./install.sh --only pi-bolt,pi; '
                          f'{binary} install {PI_SOURCE} when absent, otherwise always '
                          f'{binary} update {PI_SOURCE} '
                          'so a shipped, edited or removed skill reaches Pi; no kept copy',
                          run=lambda: install_pi_package(output, mode)),
                     Step('enable the package skills and commands in Pi settings', run=enable_pi_package)])
    return [
        bolt,
        pi,
        Item('tx', 'tx tmux session launcher', note='keeps your existing ~/.tmux.conf',
             steps=[Step(f'install {BIN}/tx and completions', run=install_tx)],
             inputs=lambda: installed_evidence([BIN.absolute() / 'tx'])),
        ladybird_item(),
        Item('claude', 'Claude Code plugin and full suite + bundled Ponytail', needs='claude',
             steps=[Step('registry status: NOT_CHECKED until actual install; validate official Git source, '
                         'settings scopes and installed IDs via claude plugin list --json; automatically remove '
                         'one writable wrong-name Kit-only registration (including its plugin); '
                         f'claude plugin marketplace add {SOURCE} if canonical is absent; read back source/name before '
                         f'claude plugin marketplace update {CLAUDE_MARKETPLACE}; '
                         f'claude plugin install {CLAUDE_PLUGIN}@{CLAUDE_MARKETPLACE} or scoped plugin update; verify installed ID',
                         run=lambda: install_claude(output or Output()))]),
        Item('codex', 'Codex plugin and full suite + bundled Ponytail', needs='codex',
             steps=[Step('registry status: NOT_CHECKED until actual install; validate '
                         'codex plugin marketplace list --json and codex plugin list --marketplace NAME --json; '
                         'qualify wrong-name official Git ownership with codex app-server config/read layers; '
                         'automatically remove one writable wrong-name Kit-only plugin/registration '
                         '(CLI initialization may write cache/auth state); '
                         f'codex plugin marketplace add {SOURCE} --ref main if canonical is absent; '
                         f'read back source/name before codex plugin marketplace upgrade {CODEX_MARKETPLACE} for Git; '
                         f'codex plugin add {CODEX_PLUGIN}@{CODEX_MARKETPLACE} only if not installed; verify installed ID',
                         run=lambda: install_codex(output or Output()))]),
        Item('opencode', 'OpenCode skills and planning commands', needs='opencode',
             steps=[Step('install Kit skills and planning commands for OpenCode',
                         argv=[sys.executable, str(ROOT / 'adapters/opencode/install.py')],
                         run=lambda: install_opencode(output or Output()))],
             inputs=opencode_evidence),
        orbi_item(output),
    ]


def describe(item):
    return host_unavailable(item.needs) or item.missing or item.note


# Content evidence excludes incidental receipts/caches, never mtimes or success text.
def payload_digest(path, ancestors=(), *, settings=False):
    path = Path(path)
    if path.is_symlink():
        resolved = path.resolve(strict=True)
        if resolved in ancestors:
            raise OSError(f'cyclic installed input {path}')
        return ['link', os.readlink(path), str(resolved), payload_digest(resolved, (*ancestors, resolved), settings=settings)]
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return ['absent']
    if path.is_file():
        if settings:
            return ['file', stat.S_IMODE(mode), json.loads(path.read_text(encoding='utf-8'))]
        # Native builds can be hundreds of MiB. Keep the before/after checks bounded.
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        return ['file', stat.S_IMODE(mode), digest.hexdigest()]
    if path.is_dir():
        return ['directory', [(child.name, payload_digest(child, ancestors))
                for child in sorted(path.iterdir())
                if child.name not in ('.git', '__pycache__', '.DS_Store')]]
    raise OSError(f'unsupported installed input {path}')


def installed_evidence(paths, identity=None):
    evidence = {'inputs': {}, 'identity': identity, 'directories': [], 'existed': False}
    try:
        for path in paths:
            path = Path(path).absolute()
            evidence['existed'] = evidence['existed'] or path.exists()
            value = payload_digest(path, settings=path == pi_settings_path())
            if path.is_dir():
                evidence['directories'].append(str(path))
            if path.is_dir() and (path / '.git').exists():
                revision = subprocess.run(['git', '-C', str(path), 'rev-parse', '--verify', 'HEAD'],
                                          capture_output=True, text=True, timeout=30, check=True).stdout.strip()
                value.append(['revision', revision])
            evidence['inputs'][str(path)] = hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()
        if not paths:
            evidence['error'] = 'installed payload path unavailable'
    except (OSError, UnicodeError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        evidence['error'] = str(exc)
    return evidence


def read_evidence(item):
    try:
        return item.inputs() if item and item.inputs else {'inputs': {}, 'error': 'installed inputs unavailable'}
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return {'inputs': {}, 'error': str(exc)}


@dataclass
class Refresh:
    message: str
    before: dict
    after: dict


def evidence_change(before, after):
    if before.get('error') or after.get('error'):
        return 'unverified', []
    paths = sorted(set(before['inputs']) | set(after['inputs']))
    changed = [path for path in paths if before['inputs'].get(path) != after['inputs'].get(path)]
    if before.get('identity') != after.get('identity'):
        changed = paths
    return ('changed' if changed else 'unchanged'), changed


def marketplace_evidence(state):
    if not state.installed:
        return {'inputs': {}, 'identity': state.identity}
    evidence = installed_evidence(state.paths, state.identity)
    for path in state.paths:
        if not path.is_dir():
            evidence['error'] = f'installed payload unavailable: {path}'
    return evidence


# -- choosing ---------------------------------------------------------------------
def choose_curses(all_items, chosen):
    import curses

    def ui(screen):
        curses.curs_set(0)
        row = 0
        while True:
            screen.erase()
            screen.addstr(0, 0, 'Kit installer: Space toggles, a all, n none, Enter installs, q quits')
            for i, item in enumerate(all_items):
                box = '[x]' if item.key in chosen else '[ ]'
                text = f' {box} {item.label:<44} {describe(item)}'
                screen.addstr(2 + i, 0, text[:curses.COLS - 1], curses.A_REVERSE if i == row else 0)
            key = screen.getch()
            if key in (curses.KEY_UP, ord('k')):
                row = (row - 1) % len(all_items)
            elif key in (curses.KEY_DOWN, ord('j')):
                row = (row + 1) % len(all_items)
            elif key == ord(' '):
                item = all_items[row]
                if item.available:
                    chosen.symmetric_difference_update({item.key})
            elif key == ord('a'):
                chosen.update(i.key for i in all_items if i.available)
            elif key == ord('n'):
                chosen.clear()
            elif key in (10, 13, curses.KEY_ENTER):
                return True
            elif key in (ord('q'), 27):
                return False
    return curses.wrapper(ui)


def choose_text(all_items, chosen, read=input, write=print):
    while True:
        write('\nKit installer (all available items are checked):')
        for i, item in enumerate(all_items, 1):
            write(f"  [{'x' if item.key in chosen else ' '}] {i} {item.label:<44} {describe(item)}")
        try:
            answer = read('Toggle numbers (e.g. 4 5), a = all, n = none, Enter = install, q = quit: ').strip().lower()
        except EOFError:  # Ctrl-D or closed input: cancel, as q does
            write('')
            return False
        if answer == '':
            return True
        if answer == 'q':
            return False
        if answer == 'a':
            chosen.update(i.key for i in all_items if i.available)
            continue
        if answer == 'n':
            chosen.clear()
            continue
        for part in answer.replace(',', ' ').split():
            if part.isdigit() and 1 <= int(part) <= len(all_items) and all_items[int(part) - 1].available:
                chosen.symmetric_difference_update({all_items[int(part) - 1].key})


# -- installing -------------------------------------------------------------------
class RestartStateError(RuntimeError):
    pass


def read_pending_restarts(path):
    try:
        pending = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(pending, dict) or any(
                not isinstance(row, dict) or any(
                    not isinstance(row.get(field), list) or
                    any(not isinstance(value, str) for value in row[field])
                    for field in ('changed_inputs', 'directories', 'restarted_units'))
                for row in pending.values()):
            raise ValueError('invalid pending restart record')
        return pending
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise RestartStateError(f'cannot read {path}: {exc}') from exc


def write_pending_restarts(path, pending):
    try:
        if not pending:
            path.unlink(missing_ok=True)
            return
        descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
                json.dump(pending, stream)
            os.replace(temporary, path)
        finally:
            Path(temporary).unlink(missing_ok=True)
    except OSError as exc:
        raise RestartStateError(f'cannot save {path}: {exc}') from exc


def restart_services(output, observations=None, settled=None):
    """Restart proven consumers, updating any supplied restart progress sets.

    An item's restarted_units tracks its successful units; settled tracks items
    that no longer need a service decision.
    """
    observations = {key: row for key, row in (observations or {}).items() if key != 'orbi'}
    candidates = {key: row for key, row in observations.items()
                  if row['change'] in ('changed', 'unverified')}
    reasons = []
    for key, row in observations.items():
        if row['status'] == 'failed':
            reasons.append(f'{key}: held (incomplete payload); repair and rerun ./install.sh --only {key}')
        elif row['change'] == 'unchanged':
            reasons.append(f'{key}: skipped (effective installed contents unchanged)')
        if row['change'] == 'unverified':
            error = row['after'].get('error') or row['before'].get('error')
            inputs = ', '.join(sorted(set(row['before'].get('inputs', {})) | set(row['after'].get('inputs', {}))))
            reasons.append(f'{key}: held (unverified input{": " + inputs if inputs else ""}; {error})')
    if any(row['change'] == 'unverified' for row in observations.values()):
        reasons.append('Inspect named inputs; retry ./install.sh --only ITEM')
    if not candidates:
        return '; '.join(reasons) or 'no complete changed payloads; no service restart requests'
    ctl = os.environ.get('KIT_SYSTEMCTL', 'systemctl')
    if platform.system() != 'Linux' or not shutil.which(ctl):
        if settled is not None:
            settled.update(key for key, row in candidates.items()
                           if row['change'] == 'changed' and row['status'] != 'failed')
        return '; '.join(reasons + ['service restarts unavailable (requires Linux user systemd)'])
    listed = subprocess.run(
        [ctl, '--user', 'list-units', '--type=service', '--state=active',
         '--plain', '--no-legend', 'kit-*.service'], capture_output=True, text=True, timeout=30)
    if listed.returncode:
        raise RuntimeError('cannot discover Kit services: ' + failure_summary(listed.stderr))
    units = sorted({line.split()[0] for line in listed.stdout.splitlines() if line.split()
                    and len(line.split()) >= 3 and line.split()[2] == 'active'
                    and re.fullmatch(r'kit-[^/]+\.service', line.split()[0])})
    failed, matched, unsettled = [], set(), set()
    for unit in units:
        try:
            shown = subprocess.run([ctl, '--user', 'show', unit, '--property=ExecStart',
                                    '--property=EnvironmentFiles', '--property=Environment'],
                                   capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            # An unverified unit could still consume any of these changed inputs.
            unsettled.update(candidates)
            reasons.append(f'{unit}: held (cannot verify executable/config references: {exc}); '
                           f'inspect systemctl --user show {unit} and restart manually if affected')
            continue
        # Read executable/config references, not Description, name prefixes or checkout HEAD.
        consumed = '\n'.join(line for line in shown.stdout.splitlines()
                             if line.startswith(('ExecStart=', 'EnvironmentFiles=')))
        references = {Path(value) for value in re.findall(r'(?<![\w./-])(/[^\s;"{}]+)', consumed)}
        # An Orbi deployment can use an arbitrary unit name, including kit-*.
        # Never restart it through the payload-consumer path, even if the
        # installer skipped Orbi and the unit also uses a selected host input.
        if not shown.returncode and (re.search(r'(?:^|[\s"=])ORBI_CONFIG=', shown.stdout, re.M)
                                    or re.search(r'\s-m\s+orbi(?:\.runner)?(?:\s|;|$)', consumed)
                                    or any(p.name in {'orbi', 'orbi-exporter.py'}
                                           or p.parts[-2:] == ('.orbi', 'env') for p in references)):
            reasons.append(f'{unit}: skipped (Orbi lifecycle is separate)')
            continue
        if shown.returncode or not references:
            unsettled.update(candidates)
            reasons.append(f'{unit}: held (unverified executable/config references for '
                           f'{", ".join(candidates)}); inspect systemctl --user show {unit} and restart manually if affected')
            continue
        affected, blocked = set(), set()
        for key, row in observations.items():
            paths = set(row.get('changed_inputs', []))
            if row['status'] == 'failed' or row['change'] == 'unverified':
                paths.update(row['before'].get('inputs', {}))
                paths.update(row['after'].get('inputs', {}))
            # The executable alone does not prove which Pi profile/package it loads.
            if key == 'pi' and (paths or row['status'] == 'failed'):
                environment = next((line.removeprefix('Environment=') for line in shown.stdout.splitlines()
                                    if line.startswith('Environment=')), '')
                try:
                    profile = dict(value.split('=', 1) for value in shlex.split(environment)
                                   if '=' in value).get('PI_CODING_AGENT_DIR')
                except ValueError:
                    profile = None
                env_files = re.search(r'^EnvironmentFiles=\s*\S', shown.stdout, re.MULTILINE)
                if profile and not env_files and Path(profile) == pi_settings_path().parent:
                    paths.add(str(BIN.absolute() / 'pi-bolt'))
                elif (not profile or env_files) and BIN.absolute() / 'pi-bolt' in references:
                    blocked.add(key)
                    reasons.append(f'{unit}: held (unverified Pi profile for {pi_settings_path()}); '
                                   'inspect unit Environment/EnvironmentFiles and restart manually if it consumes this package')
            # A failed refresh may already have removed a payload directory.
            # Preserve its before/after type evidence instead of probing it now.
            directories = set(row['before'].get('directories', [])) | set(row['after'].get('directories', []))
            consumes = any(Path(path) == ref or (path in directories and ref.is_relative_to(path))
                           for path in paths for ref in references)
            if not consumes:
                continue
            if row['status'] == 'failed' or row['change'] == 'unverified':
                blocked.add(key)
            elif row['change'] == 'changed':
                matched.add(key)
                if unit not in row.get('restarted_units', ()):
                    affected.add(key)
        if blocked:
            unsettled.update(affected | blocked)
            reasons.append(f'{unit}: held (incomplete/unverified {", ".join(sorted(blocked))}); repair those inputs before manual restart')
        elif affected:
            argv = [ctl, '--user', 'try-restart', unit]
            output.line('  $ ' + shlex.join(argv), 'command')
            try:
                code, _ = run_command(argv, output, timeout=30)
            except (OSError, subprocess.SubprocessError) as exc:
                failed.append(unit)
                unsettled.update(affected)
                reasons.append(f'{unit}: restart failed ({exc})')
            else:
                if code:
                    failed.append(unit)
                    unsettled.update(affected)
                    reasons.append(f'{unit}: restart failed (exit {code})')
                else:
                    for key in affected:
                        completed = observations[key].get('restarted_units')
                        if completed is not None:
                            completed.add(unit)
                    reasons.append(f'{unit}: restarted ({", ".join(sorted(affected))} changed)')
        else:
            reasons.append(f'{unit}: skipped (no outstanding proven changed consumer input)')
    for key, row in candidates.items():
        if key not in matched | unsettled and row['status'] != 'failed' and row['change'] == 'changed':
            reasons.append(f'{key}: no proven active consumer for {", ".join(row["changed_inputs"])}; '
                           'no restart requested; inspect unit executable/config references if a service uses these inputs')
    if settled is not None:
        settled.update(key for key, row in candidates.items()
                       if key not in unsettled and row['change'] == 'changed' and row['status'] != 'failed')
    if failed:
        raise RuntimeError('service restart failed: ' + ', '.join(failed) + '; ' + '; '.join(reasons)
                           + '; resolve the named service errors and rerun ./install.sh with the same options')
    return '; '.join(reasons) or 'no active supported consumers; no service restart requests'


def install(all_items, chosen, dry_run=False, output=None, mode='install', baseline=None, *, lock=None):
    output = output or Output()
    if dry_run or (not chosen and not os.environ.get('KIT_INSTALL_REPORT')):
        return _install(all_items, chosen, dry_run=dry_run, output=output, mode=mode)
    with (installer_lock(output) if lock is None else nullcontext(lock)) as held:
        if held is None:
            return 1
        binary_dir = BIN.resolve()
        state_path = binary_dir.with_name(binary_dir.name + '.kit-install-restarts.json')
        try:
            return _install(all_items, chosen, output=output, mode=mode,
                            baseline=baseline, state_path=state_path)
        except RestartStateError as exc:
            output.line(f'  FAILED: pending service restarts: {exc}; repair the state file or its access and rerun ./install.sh with the same options', 'failed')
            return 1


@contextmanager
def installer_lock(output, before_pull=False):
    # Resolve aliases so checkouts targeting the same binary directory share one
    # persistent inode. Never unlink it: that would allow two independent locks.
    lock = None
    lock_path = BIN
    placement_error = None
    try:
        binary_dir = BIN.resolve()
        lock_path = binary_dir.with_name(binary_dir.name + '.kit-install.lock')
        if before_pull:
            # Git must not replace the lock entry or change which inode BIN selects.
            bin_alias = Path(os.path.abspath(BIN))
            if lock_path.is_relative_to(ROOT) or lock_path.resolve().is_relative_to(ROOT):
                placement_error = f'installer lock {lock_path} is inside the Git checkout'
            elif bin_alias.is_relative_to(ROOT) and not binary_dir.is_relative_to(ROOT):
                placement_error = f'KIT_BIN_DIR alias {bin_alias} is inside the Git checkout'
            if placement_error:
                placement_error += '; set KIT_BIN_DIR outside it or retry with --no-pull.'
        inherited = os.environ.get('KIT_INSTALL_LOCK_FD')
        if not placement_error:
            lock_path.parent.mkdir(parents=True, exist_ok=True)
        if inherited:
            lock = os.fdopen(os.dup(int(inherited)), 'a+', encoding='utf-8')
        else:
            # If a lock already exists, preserve the usual contention diagnostic.
            def open_lock(path, flags):
                return os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
            lock = open(lock_path, 'r+' if placement_error else 'a+', encoding='utf-8',
                        errors='replace', opener=open_lock)
        actual, expected = os.fstat(lock.fileno()), lock_path.lstat()
        if not stat.S_ISREG(actual.st_mode) or actual.st_nlink != 1 or actual.st_uid != os.getuid():
            raise OSError('expected a regular, single-link lock file owned by this user')
        if (actual.st_dev, actual.st_ino) != (expected.st_dev, expected.st_ino):
            raise OSError('inherited installer lock does not match the binary directory')
    except (OSError, RuntimeError, ValueError) as exc:
        if lock is not None:
            lock.close()
        detail = f'cannot open installer lock {lock_path}: {exc}'
        if placement_error and isinstance(exc, FileNotFoundError):
            detail = placement_error
        output.line(f'  FAILED: {detail}', 'failed')
        yield None
        return
    with lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.seek(0)
            holder = lock.read(128).strip() or 'unknown (holder metadata unavailable)'
            output.line(f'  FAILED: installer lock {lock_path} held by PID {holder}; '
                        'let the holder finish, then retry; do not remove the lock file.', 'failed')
            yield None
            return
        except OSError as exc:
            output.line(f'  FAILED: cannot acquire installer lock {lock_path}: {exc}', 'failed')
            yield None
            return
        if placement_error:
            output.line(f'  FAILED: {placement_error}', 'failed')
            yield None
            return
        if not inherited:
            lock.seek(0)
            lock.truncate()
            lock.write(f'{os.getpid()}\n')
            lock.flush()
        yield lock


def _install(all_items, chosen, dry_run=False, output=None, mode='install',
             baseline=None, *, state_path=None):
    results = []
    baseline = dict(baseline or {})
    pending = read_pending_restarts(state_path) if state_path else {}
    observations = {}
    # Private machine-readable progress, separate from the terminal output.
    report = None if dry_run else os.environ.get('KIT_INSTALL_REPORT')
    if report:
        Path(report).write_text('')

    def record(key, status, detail, code=None, **fields):
        results.append((key, status, detail))
        if report:
            with Path(report).open('a') as stream:
                stream.write(json.dumps({'item': key, 'status': status, 'exit': code, **fields}) + '\n')

    def report_orbi_progress(fleet):
        # The native delegate can enforce a suite-wide timeout. Persist the last
        # known fleet stages without adding a result to the live installer summary.
        try:
            with Path(report).open('a') as stream:
                stream.write(json.dumps({'item': 'orbi', 'status': 'failed', 'exit': 1, 'orbi_fleet': fleet}) + '\n')
        except OSError as exc:
            output.line(f'  Could not save intermediate Orbi receipt: {exc}')

    save_orbi_progress = report and os.environ.get('KIT_INSTALL_ORBI_PROGRESS') == '1'
    announced = set()

    def orbi_progress(fleet):
        # A fleet update can take minutes: name each deployment as its release is applied.
        current = fleet.get('error') or {}
        config = current.get('config')
        if output.verbosity and current.get('step') == 'apply_release' and config and config not in announced:
            announced.add(config)
            rows = [row for row in fleet.get('deployments', []) if row.get('status') != 'kept_stopped']
            name = next((row['repo'].rsplit('/', 1)[-1] for row in rows if row.get('config') == config), config)
            tag = (fleet.get('release') or {}).get('tag')
            target = f' to {tag}' if tag else ''
            output.line(f'  updating {name}{target} ({len(announced)}/{len(rows) or len(announced)})')
        if save_orbi_progress:
            report_orbi_progress(fleet)

    def pending_key(key):
        # Only Pi infers a consumer from the settings profile as well as paths.
        return f'pi:{pi_settings_path().absolute()}' if key == 'pi' else key

    def observe(key, status, before, after):
        before = baseline.get(key, before)
        if key in observations:
            before = observations[key]['before']
            if observations[key]['status'] == 'failed':
                status = 'failed'
        change, paths = evidence_change(before, after)
        observations[key] = dict(status=status, before=before, after=after,
                                 change=change, changed_inputs=paths)
        # Orbi's separate lifecycle never uses the consumer restart pass.
        if not state_path or key == 'orbi':
            return
        state_key = pending_key(key)
        owed = pending.get(state_key, {})
        if change == 'changed':
            changed_inputs = set(paths) | set(owed.get('changed_inputs', []))
            directories = set(before.get('directories', [])) | set(after.get('directories', []))
            directories = (directories & set(paths)) | set(owed.get('directories', []))
            # New changes invalidate restart successes for the previous payload.
            row = dict(changed_inputs=sorted(changed_inputs), directories=sorted(directories), restarted_units=[])
        elif owed:
            row = dict(owed)
        else:
            return
        if row != owed:
            # Save before the next component can interrupt or abort the run.
            pending[state_key] = row
            write_pending_restarts(state_path, pending)

    total = len(chosen)
    current = 0
    started = time.monotonic()
    if output.verbosity or dry_run:
        title = 'Kit suite update' if mode == 'update' else 'Kit full suite installer'
        output.line(title + (' — preview' if dry_run else ''), 'heading')
        output.line('Selected: ' + (', '.join(i.key for i in all_items if i.key in chosen) or 'none'))
    for item in all_items:
        if item.key not in chosen:
            record(item.key, 'skipped', describe(item) if not item.available else 'not chosen')
            continue
        current += 1
        if output.verbosity or dry_run:
            output.line(f'\n[{current}/{total}] {item.label}', 'heading')
        if not item.available or item.refuse:
            if not dry_run:
                held = read_evidence(item)
                observe(item.key, 'failed', held, held)
            record(item.key, 'failed', item.refuse or describe(item), 1)
            if item.refuse:
                level = 'WARNING' if item.refusal_warning else 'FAILED'
                style = 'warning' if item.refusal_warning else 'failed'
                output.line(f'  {level}: {item.refuse}', style)
            continue
        if not item.steps:
            record(item.key, 'skipped', item.note)
            continue
        before = read_evidence(item) if not dry_run else None
        refresh = None
        fleet = None
        outcome, detail, exit_code = 'installed', [], 0
        item_started = time.monotonic()
        for index, step in enumerate(item.steps, 1):
            # Step contracts and helper commands are audit detail: --verbose or --dry-run.
            if output.verbose or dry_run:
                output.line(f'  ({index}/{len(item.steps)}) {step.describe}')
            if step.argv and (output.verbose or dry_run):
                output.line('  $ ' + shlex.join(step.argv), 'command')
            if dry_run:
                detail.append('dry run')
                continue
            step_started = time.monotonic()
            attempt = 0
            while True:
                attempt += 1
                try:
                    if step.run:
                        message = step.run(report_progress=orbi_progress) if item.key == 'orbi' else step.run()
                        if isinstance(message, Refresh):
                            refresh, message = message, message.message
                        if item.key == 'orbi':
                            fleet = message
                            if fleet['status'] == 'no_deployments':
                                note = orbi_fleet_summary(fleet, verbose=output.verbose)
                                if note != orbi_fleet_summary({'status': 'no_deployments'}):
                                    detail.append(note)
                                message = install_orbi(output) + '; CLI only, no deployment configured or started'
                            else:
                                detail.append(orbi_fleet_summary(fleet, verbose=output.verbose))
                                if fleet['status'] != 'completed':
                                    outcome, exit_code = 'failed', 1
                                    output.line('  FAILED: ' + orbi_fleet_details(fleet, verbose=output.verbose), 'failed')
                                    break
                                if output.verbosity:
                                    output.line('  ' + orbi_fleet_details(fleet, verbose=output.verbose))
                                release = fleet.get('release') or {}
                                message = install_orbi(output, (release['tag'], release['head'])
                                                       if release.get('tag') and release.get('head') else None,
                                                       checkouts=fleet_checkouts(fleet))
                        detail.append(message)
                        if output.verbosity and outcome != 'failed':
                            output.line('  ' + message)
                        break
                    code, text = run_command(step.argv, output)
                    if code:
                        if any(marker in text for marker in step.tolerate):
                            message = 'the goal already holds; kept the existing configuration'
                            detail.append(message)
                            output.line('  ' + message)
                            break
                        outcome, exit_code = 'failed', code
                        cause = failure_summary(text)
                        detail.append(f'{cause} (exit {code})')
                        output.line(f'  FAILED: {step.describe} (exit {code})', 'failed')
                        break
                    detail.append('ok')
                    break
                except (OSError, subprocess.SubprocessError) as exc:
                    observed = getattr(exc.__cause__ or exc, 'installed_evidence', None)
                    if observed:
                        before = observed
                    outcome = 'failed'
                    exit_code = exc.returncode if isinstance(exc, subprocess.CalledProcessError) else 1
                    cause = (failure_summary(exc.output) if isinstance(exc, subprocess.CalledProcessError)
                             and exc.output else str(exc))
                    if isinstance(exc, subprocess.CalledProcessError):
                        cause += f' (exit {exit_code})'
                    detail.append(cause)
                    output.line(f'  FAILED: {cause}', 'failed')
                    break
            if outcome == 'failed':
                break  # skip this component's dependent steps, not independent items
            if output.verbose:
                output.line(f'  Done in {time.monotonic() - step_started:.1f}s', 'installed')
        # By default one line closes the item; --verbose times each numbered step above.
        if output.verbosity and not output.verbose and not dry_run and outcome != 'failed':
            output.line(f'  Done in {time.monotonic() - item_started:.1f}s', 'installed')
        fields = {}
        if not dry_run:
            after = read_evidence(item)
            if outcome == 'failed' and before.get('inputs') and not after.get('inputs'):
                after = before
            if refresh:
                before = refresh.before
                after = installed_evidence(list(refresh.after['inputs']), refresh.after.get('identity'))
                if refresh.after.get('error'):
                    after['error'] = refresh.after['error']
            observe(item.key, outcome, before, after)
            if outcome == 'installed':
                row = observations[item.key]
                fields = {'change': row['change'], 'changed_inputs': row['changed_inputs'],
                          'evidence': {'before': row['before'], 'after': row['after']}}
                if row['change'] != 'unverified':
                    detail.append(f'checked; contents {row["change"]}')
        if fleet is not None:
            fields['orbi_fleet'] = fleet
        record(item.key, 'planned' if dry_run else outcome, '; '.join(d for d in detail if d),
               None if dry_run else exit_code, **fields)
    if chosen:
        heading = '\nService decisions (complete changed payloads and proven active consumers only)'
        if dry_run or output.verbose:
            output.line(heading, 'heading')
        if dry_run:
            record('services', 'planned', 'check effective installed changes; restart only proven affected active consumers')
        else:
            service_observations = dict(observations)
            for key, row in observations.items():
                owed = pending.get(pending_key(key))
                if not owed:
                    continue
                # Carry forward only paths proven changed. The current refresh
                # still decides whether the payload is complete enough to use.
                change = row['change']
                if change == 'unchanged' and row['status'] == 'installed':
                    change = 'changed'
                directories = set(row['before'].get('directories', [])) | set(owed['directories'])
                service_observations[key] = dict(
                    row, change=change, before=dict(row['before'], directories=sorted(directories)),
                    changed_inputs=sorted(set(row['changed_inputs']) | set(owed['changed_inputs'])),
                    restarted_units=set(owed['restarted_units']))
            settled = set()
            try:
                # By default the heading appears only above restart output; the summary row says the rest.
                quiet = output if output.verbose else HeadingFirst(output, heading)
                detail = restart_services(quiet, service_observations, settled)
                record('services', 'installed', detail, 0, decision=detail)
            except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                record('services', 'failed', str(exc), 1, reason=str(exc))
            finally:
                # Retain successful restarts even if a later unit interrupted the pass.
                remaining = dict(pending)
                for key, row in service_observations.items():
                    if 'restarted_units' not in row:
                        continue
                    state_key = pending_key(key)
                    if key in settled:
                        del remaining[state_key]
                    else:
                        remaining[state_key] = dict(pending[state_key], restarted_units=sorted(row['restarted_units']))
                if remaining != pending:
                    write_pending_restarts(state_path, remaining)
    output.line('\nSummary:', 'heading')
    counts = dict.fromkeys(('installed', 'updated', 'current', 'planned', 'skipped', 'failed'), 0)
    for key, outcome, detail in results:
        label = outcome
        change = observations.get(key, {}).get('change')
        if outcome == 'installed' and key not in ('services', 'orbi') and change in SHORT_OUTCOMES:
            # A first install keeps "installed"; only a replaced payload is "updated".
            if change == 'unchanged' or observations[key]['before'].get('existed', True):
                label = SHORT_OUTCOMES[change]
        if outcome == 'installed' and not output.verbose:
            # The progress above already printed each detail; the summary is a recap.
            if key == 'services':
                detail = service_summary(detail)
            elif key == 'orbi':
                detail = detail.split('; checked; contents ')[0]
            elif change in SHORT_OUTCOMES:
                # Keep the first fact (path and version, or plugin ID) and the verified outcome.
                # Progress already printed the Pi helper command; the recap keeps only the result.
                first = re.sub(r' \([\w.-]+ (?:update|install) \S+\)$', '', detail.split('; ')[0])
                detail = re.sub(r'(?: is current|; current)$', '', first) if change == 'unchanged' else first
        if not output.verbose:
            detail = home_relative(detail)
        # The services row is a restart decision, not an installed component.
        if key == 'services' and outcome == 'installed':
            label = 'checked'
        output.line(f'  {key:<9} {label:<9} {detail}', outcome)
        if key != 'services' or outcome == 'failed':
            counts[label] += 1
    output.line('\n' + ', '.join(f'{count} {state}' for state, count in counts.items()
                                 if count or state == 'failed')
                + f' — {time.monotonic() - started:.1f}s', 'failed' if counts['failed'] else 'heading')
    # Only a changed host payload needs a new session; an unchanged refresh does not.
    # Sessions already open keep the skill text they loaded, so name the hosts that changed.
    hosts = list(dict.fromkeys(HOST_NAMES[key] for key, outcome, _ in results
                               if key in HOST_NAMES and outcome == 'installed'
                               and observations.get(key, {}).get('change') != 'unchanged'))
    if hosts:
        output.line(session_reminder(hosts))
    return int(bool(counts['failed']))


# Hosts whose open sessions keep the skills they loaded until a new session starts.
HOST_NAMES = {'claude': 'Claude Code', 'codex': 'Codex', 'opencode': 'OpenCode', 'pi': 'Pi', 'pi-bolt': 'Pi'}


LIST_INDENT = 25  # two spaces, the 9-column key, a space and the 12-column status and a space


def list_row(key, status, text):
    """One --list row, wrapped at the terminal width (at most 100) under the description column."""
    width = max(60, min(shutil.get_terminal_size((100, 24)).columns, 100))
    lines = textwrap.wrap(text, width - LIST_INDENT, break_on_hyphens=False, break_long_words=False) or ['']
    return f'  {key:<9} {status:<12} ' + ('\n' + ' ' * LIST_INDENT).join(lines)


def session_reminder(hosts):
    """Tell the user which hosts need a new session to load the updated skills."""
    if len(hosts) == 1:
        start = f'Start a new {hosts[0]} session'
    else:
        start = f"Start new {', '.join(hosts[:-1])} and {hosts[-1]} sessions"
    return f'{start} to use this Kit; sessions already open keep the old skills.'


# Default summary status for an installed item whose change was verified.
SHORT_OUTCOMES = {'unchanged': 'current', 'changed': 'updated'}


# Routine service notes that need no action; --verbose still prints them.
ROUTINE_SERVICE_NOTES = (': skipped (', ': no proven active consumer for ', 'no restart requested',
                         'inspect unit executable/config references if a service uses these inputs',
                         'no complete changed payloads', 'no service restart requests',
                         'no active supported consumers')


def service_summary(detail):
    """Drop routine notes from the default summary; keep restarts, holds and advice verbatim."""
    kept = [part for part in detail.split('; ') if not any(note in part for note in ROUTINE_SERVICE_NOTES)]
    return '; '.join(kept) or 'no restarts needed'


def home_relative(text):
    """Write the user's home folder as ~ so summary rows stay short and readable."""
    home = os.environ.get('HOME', '').rstrip('/')
    if not home or not os.path.isabs(home):
        return text
    # Only a whole path that starts at the home folder, never /data/home/... or /home/user2.
    return re.sub(r'(?<![\w/.~-])' + re.escape(home) + r'(?=/|$|[\s;,)])', '~', text)


def has_checkout(root):
    marker = root / '.git'
    return marker.exists() or marker.is_symlink()


INSTALLER_STASH_PREFIX = 'Kit installer: local changes before pull'
GIT_CHECKOUT_OVERRIDES = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
                          'GIT_OBJECT_DIRECTORY', 'GIT_NAMESPACE', 'GIT_SHALLOW_FILE')


def report_installer_stashes(root, output):
    """Compare kept stashes with HEAD without applying them to the checkout."""
    command = ['git', '-C', str(root)]

    def read(*args, directory=root, env=None, allow_conflict=False):
        result = subprocess.run(['git', '-C', str(directory), *args], env=env,
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
        if allow_conflict and result.returncode == 1:  # merge-tree found conflicts
            return None
        if result.returncode:
            detail = result.stderr.decode(errors='replace').strip().partition('\n')[0] or f'exit {result.returncode}'
            raise RuntimeError(f'git {args[0]}: {detail}')
        return result.stdout

    inspect = shlex.join([*command, 'stash', 'list', '--format=%gd %H'])
    try:
        overrides = [name for name in GIT_CHECKOUT_OVERRIDES if name in os.environ]
        if overrides:
            raise RuntimeError('Git environment redirects checkout state; unset ' + ', '.join(overrides))
        if Path(os.fsdecode(read('rev-parse', '--show-toplevel').removesuffix(b'\n'))).resolve() != root:
            raise RuntimeError('installer path is not the Git checkout root')
        fields = read('stash', 'list', '-z', '--format=%gd%x00%H%x00%gs').decode(errors='replace').split('\0')
        entries = []
        for ref, oid, subject in zip(fields[::3], fields[1::3], fields[2::3]):
            message = subject.partition(': ')[2] if subject.startswith('On ') else subject
            if message.startswith(INSTALLER_STASH_PREFIX):
                entries.append((ref, oid))
        if not entries:
            return
        head = read('rev-parse', '--verify', 'HEAD').decode().strip()
        head_tree = read('rev-parse', '--verify', f'{head}^{{tree}}').strip()
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        output.line(f'Warning: cannot report Kit installer stashes: {exc}. Inspect with {inspect}', 'warning')
        return

    def already_upstream(oid, scratch, env):
        # A stash stores the tracked worktree, its base and index parents, and
        # optionally a third parent with untracked files only.
        parents = read('rev-list', '--parents', '-1', oid).decode().split()[1:]
        if len(parents) not in (2, 3):
            raise RuntimeError('unexpected stash parents')
        base, index, *untracked = parents
        for saved in (oid, index):
            merged = read('merge-tree', '--write-tree', '--no-messages', f'--merge-base={base}',
                          head, saved, directory=scratch, env=env, allow_conflict=True)
            if merged is None or merged.strip() != head_tree:
                return False
        # For saved untracked files, compare path, mode and object ID in HEAD.
        return not untracked or set(read('ls-tree', '-r', '-z', untracked[0]).split(b'\0')) <= set(
            read('ls-tree', '-r', '-z', head).split(b'\0'))

    try:
        object_format = read('rev-parse', '--show-object-format').decode().strip()
        objects = os.fsdecode(read('rev-parse', '--path-format=absolute', '--git-path', 'objects').removesuffix(b'\n'))
        # Quote the one alternate path so Git doesn't split it on colons.
        alternate = '"' + objects.replace('\\', '\\\\').replace('"', '\\"') + '"'
        # merge-tree writes objects and can run configured merge drivers. Use only
        # Git's built-in merge logic, writing results outside the Kit checkout.
        env = {'PATH': os.environ.get('PATH', os.defpath), 'GIT_CONFIG_NOSYSTEM': '1',
               'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_ATTR_NOSYSTEM': '1',
               'GIT_ALTERNATE_OBJECT_DIRECTORIES': alternate}
        with tempfile.TemporaryDirectory(prefix='kit-stash-report-') as scratch:
            read('init', '--quiet', '--bare', '--template=', f'--object-format={object_format}',
                 directory=scratch, env=env)
            statuses = []
            for _, oid in entries:
                try:
                    statuses.append('already upstream' if already_upstream(oid, scratch, env) else 'not upstream')
                except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
                    statuses.append(f'upstream status unknown ({exc})')
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        statuses = [f'upstream status unknown ({exc})'] * len(entries)

    output.line('\nKept Kit installer stashes:', 'heading')
    for (ref, oid), status in zip(entries, statuses):
        output.line(f'  {ref} {oid} — {status}')
        output.line('    ' + shlex.join([*command, 'stash', 'show', '--include-untracked', '--patch', oid]))
        if status == 'already upstream':
            output.line(f'    After checking the ID with {inspect}:')
            output.line('    ' + shlex.join([*command, 'stash', 'drop', ref]))
        else:
            output.line('    ' + shlex.join([*command, 'stash', 'apply', '--index', oid]))


def pull_checkout(root, write=print, run=subprocess.run, before_change=None):
    """Keep local edits in a stash, then require an upstream fast-forward.

    Return whether disk code must be re-executed (stash or HEAD change).
    Fail closed before component actions; never restore or remove a stash.
    """
    root = Path(root).resolve()
    if not has_checkout(root):
        return False  # unpacked release; do not discover a parent repository
    # -C alone does not override these (for example when called from a Git hook).
    # Refuse before even reading status rather than stash into a foreign repository
    # or reset this checkout using somebody else's index/object database.
    overrides = [name for name in GIT_CHECKOUT_OVERRIDES if name in os.environ]
    if overrides:
        raise RuntimeError('Git environment redirects checkout state; unset ' +
                           ', '.join(overrides) + ' before retrying')

    def checked(result, args):
        if result.returncode:
            detail = result.stderr.strip() or result.stdout.strip() or f'exit {result.returncode}'
            raise RuntimeError(f'git {shlex.join(args)} failed: {detail}')
        return result.stdout.strip()

    def git(*args):
        return run(['git', '-C', str(root), *args], capture_output=True, text=True, timeout=120)

    def read(*args):
        return checked(git(*args), args)

    if Path(read('rev-parse', '--show-toplevel')).resolve() != root:
        raise RuntimeError('installer path is not the Git checkout root; refusing to change another checkout')
    upstream = git('rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}')
    if upstream.returncode or not upstream.stdout.strip():
        raise RuntimeError('this checkout has no usable upstream branch (detached or local-only); '
                           'switch to a tracking branch or configure its upstream before retrying')
    read('rev-parse', '--verify', '@{u}^{commit}')
    tracking = read('for-each-ref', '--format=%(upstream:remotename)%09%(upstream:remoteref)',
                    read('symbolic-ref', 'HEAD'))
    remote, _, ref = tracking.partition('\t')
    if not remote or not ref:
        raise RuntimeError('cannot identify the upstream remote and ref; check the tracking branch')
    before = read('rev-parse', '--verify', 'HEAD')
    stashed = False
    dirty = read('status', '--porcelain', '--untracked-files=all', '--ignore-submodules=none')
    if dirty:
        # Import without creating a cache file in the checkout we're inspecting.
        previous_bytecode = sys.dont_write_bytecode
        try:
            sys.dont_write_bytecode = True
            import checkout_lock
        finally:
            sys.dont_write_bytecode = previous_bytecode
        common = read('rev-parse', '--path-format=absolute', '--git-common-dir')
        writer = checkout_lock.read(common)
        if (writer and writer.get('pid') != os.getpid()
                and not checkout_lock.passed_on(writer, root, time.time())):
            raise RuntimeError(f'cannot stash local edits: interactive writer session {writer["session"]!r} '
                               'holds the checkout; wait for the session to finish, have the holder commit '
                               'the edits, or retry with --no-pull')
    if before_change:
        before_change()  # installed links may consume this checkout before stash/pull
    if dirty:
        previous = read('stash', 'list', '--format=%H').splitlines()
        # Git can reuse the object (and not add a reflog entry) for identical
        # edits in the same second. A sub-second message makes this a new stash.
        message = f'{INSTALLER_STASH_PREFIX} ({time.time_ns()})'
        args = ('stash', 'push', '--include-untracked', '--message', message)
        saved = git(*args)
        current = read('stash', 'list', '--format=%H').splitlines()
        if current and current[1:] == previous:
            stash_id = current[0]
            # Print before any further operation can fail, including stash cleanup.
            write(f'Kept local changes in Kit installer stash {stash_id}. Manual recovery (also kept after success):')
            write(shlex.join(['git', '-C', str(root), 'stash', 'apply', '--index', stash_id]))
            stashed = True
        checked(saved, args)
        if not stashed:
            raise RuntimeError('git stash did not create a new stash; inspect git status and git stash list before retrying')
        if read('status', '--porcelain', '--untracked-files=all', '--ignore-submodules=none'):
            raise RuntimeError('checkout is still dirty after git stash; inspect git status before retrying; '
                               'the printed stash is kept for manual recovery')
    # Request the exact ref so a deleted upstream cannot leave us using a stale tracking tip.
    read('fetch', '--quiet', '--', remote, ref)
    target = read('rev-parse', '--verify', 'FETCH_HEAD^{commit}')
    if target != read('rev-parse', '--verify', '@{u}^{commit}'):
        raise RuntimeError('FETCH_HEAD does not match the tracking branch; check the upstream and retry')
    # Only merge supports protecting ignored files on older Git. Keep autostash disabled.
    read('merge', '--ff-only', '--no-autostash', '--no-overwrite-ignore', '--quiet', target)
    after = read('rev-parse', '--verify', 'HEAD')
    if after != before:
        write(f'Updated this checkout {before[:8]}..{after[:8]} ({upstream.stdout.strip()}); installing the new version.')
    return stashed or after != before


def installed_baseline(keys, output):
    """Read inputs before source mutation; never use this to skip a refresh."""
    keys = set(keys)
    readers = {
        'pi-bolt': pi_bolt_evidence,
        'tx': lambda: installed_evidence([BIN.absolute() / 'tx']),
        'ladybird': lambda: installed_evidence([BIN.absolute() / 'ladybird', BIN.absolute() / 'ladybird-driver']),
        'orbi': lambda: installed_evidence([Path(shutil.which('orbi') or
            Path(os.environ.get('UV_TOOL_BIN_DIR') or BIN).absolute() / 'orbi')]),
        'claude': lambda: marketplace_evidence(claude_registration(output)),
        'codex': lambda: marketplace_evidence(codex_registration(output)),
        'opencode': opencode_evidence,
    }
    def pi_inputs():
        binary = BIN.absolute() / 'pi-bolt'
        package = pi_package(binary=binary, strict=True) if binary.exists() else None
        return installed_evidence(([package] if package else []) + [pi_settings_path()],
                                  identity=str(package) if package else None)
    readers['pi'] = pi_inputs
    return {key: read_evidence(Item(key, key, inputs=read)) for key, read in readers.items()
            if key in keys and (key not in ('claude', 'codex', 'opencode') or shutil.which(key))}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='Claude/Codex: automatically replace one source-qualified writable wrong-name Kit-only '
               'Git marketplace and its affected plugin; refuse ambiguous/managed/foreign ownership. '
               'Dry-run performs no registry probes or mutations. See docs/cross-host.md.')
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--all', '--full', action='store_true', help='install the full suite for every available host (default)')
    selection.add_argument('--only', action='append', help=f'comma-separated items to install (repeatable): ({",".join(ITEM_KEYS)})')
    parser.add_argument('--skip', action='append', help='comma-separated items to leave out, including in menus (repeatable)')
    parser.add_argument('--list', action='store_true', help='show the items and whether each is available')
    parser.add_argument('--dry-run', action='store_true', help='print each command instead of running it')
    parser.add_argument('--menu', action='store_true', help='choose components using the checkbox menu')
    verbosity = parser.add_mutually_exclusive_group()
    verbosity.add_argument('-v', '--verbose', action='store_true',
                           help='also print each step contract, helper commands, every service decision and completed Orbi deployment steps')
    verbosity.add_argument('-q', '--quiet', action='store_true', help='show summary and failures only (native terminal prompts remain visible)')
    parser.add_argument('--color', choices=('auto', 'always', 'never'), default='auto',
                        help='color output (default: auto; respects NO_COLOR)')
    parser.add_argument('--no-pull', action='store_true',
                        help="install this checkout as it is, without stashing or pulling (also KIT_INSTALL_NO_PULL=1)")
    parser.add_argument('command', nargs='?', choices=('install', 'update'), default='install',
                        help='install (default) or update the installed suite in place; both run the same items')
    args = parser.parse_args(argv)

    def components(flag, values):
        names = [key.strip() for value in values or [] for key in value.split(',')]
        if '' in names:
            parser.error(f'{flag} requires a non-empty list of components (see --list)')
        if 'hermes' in names:
            parser.error('Kit no longer supports Hermes; drop hermes from --only/--skip')
        unknown = [key for key in names if key not in ITEM_KEYS]
        if unknown:
            parser.error(f'unknown item(s): {", ".join(unknown)}; choose from {", ".join(ITEM_KEYS)}')
        return set(names)

    allowed = components('--only', args.only) or set(ITEM_KEYS)
    args.selected = allowed - components('--skip', args.skip)
    if not args.list:
        if not args.selected:
            print('Nothing installed.')
            return 0
        if (args.menu and not (sys.stdin.isatty() and sys.stdout.isatty())
                and os.environ.get('KIT_INSTALL_UI') != 'text'):
            parser.error('no terminal for the menu; choose with --all, --only or --skip (see --list)')

    output = Output(args.color, 0 if args.quiet else 2, verbose=args.verbose)
    if (args.no_pull or args.list or args.dry_run or os.environ.get('KIT_INSTALL_PULLED')
            or os.environ.get('KIT_INSTALL_NO_PULL') or not has_checkout(ROOT)):
        result = run_suite(args, output)
    else:
        with installer_lock(output, before_pull=True) as lock:
            if lock is None:
                return 1
            result = run_suite(args, output, lock=lock, argv=argv)
    if not (args.list or args.dry_run) and has_checkout(ROOT):
        report_installer_stashes(ROOT, output)
    return result


def run_suite(args, output, lock=None, argv=None):
    baseline = {}
    inherited = os.environ.pop('KIT_INSTALL_BASELINE_FD', None)
    if inherited:
        try:
            with os.fdopen(int(inherited), encoding='utf-8') as stream:
                baseline = json.load(stream)
        except (OSError, ValueError) as exc:
            output.line(f'FAILED: installed baseline unavailable: {exc}; rerun ./install.sh with the same options', 'failed')
            return 1
        # Older installers tracked only the launcher. If that input survived the pull
        # unchanged, use the richer pre-install snapshot instead of counting newly
        # tracked executables as an upgrade. Preserve actual changes and read errors.
        prior = baseline.get('pi-bolt', {})
        binary = BIN.absolute() / 'pi-bolt'
        if (not prior.get('error') and list(prior.get('inputs', {})) == [str(binary)]
                and prior == installed_evidence([binary])):
            del baseline['pi-bolt']
    if lock is not None:  # checkout preparation is enabled and already owns the lock
        try:
            def snapshot():
                baseline.update(installed_baseline(args.selected, output))
            changed = pull_checkout(ROOT, write=output.line, before_change=snapshot)
        except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
            output.line(f'FAILED: checkout preparation: {exc}', 'failed')
            output.line('Nothing installed or restarted. Resolve the Git error and retry; '
                        'any created stash is kept (inspect git stash list; use the printed recovery command).')
            return 1
        if changed:
            # Pull or stash may have replaced the running installer: run disk code once.
            # Preserve the flock across exec and carry the baseline separately, so
            # the re-executed installer keeps the lock and the pre-pull baseline.
            with tempfile.TemporaryFile(mode='w+', encoding='utf-8') as stream:
                json.dump(baseline, stream)
                stream.seek(0)
                os.set_inheritable(stream.fileno(), True)
                os.set_inheritable(lock.fileno(), True)
                os.execvpe('bash', ['bash', str(ROOT / 'install.sh'), *(sys.argv[1:] if argv is None else argv)],
                           dict(os.environ, KIT_INSTALL_PULLED='1', KIT_INSTALL_BASELINE_FD=str(stream.fileno()),
                                KIT_INSTALL_LOCK_FD=str(lock.fileno())))
    all_items = items(output, mode=args.command)
    if args.list:
        for item in all_items:
            status = 'available' if item.available else 'unavailable'
            text = item.label + (f' ({describe(item)})' if describe(item) else '')
            output.line(list_row(item.key, status, text), 'installed' if item.available else 'skipped')
        return 0
    candidates = [item for item in all_items if item.key in args.selected]
    chosen = {item.key for item in candidates if args.only or item.available}
    if args.menu:
        try:
            go = choose_curses(candidates, chosen) if os.environ.get('KIT_INSTALL_UI') != 'text' \
                else choose_text(candidates, chosen, write=output.line)
        except Exception:  # no usable terminal for curses: the numbered menu
            go = choose_text(candidates, chosen, write=output.line)
        if not go:
            print('Nothing installed.')
            return 0
    return install(all_items, chosen, dry_run=args.dry_run, output=output, mode=args.command, baseline=baseline,
                   lock=lock)


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except BrokenPipeError:
        # Redirect the final interpreter flush as well when a pipeline reader exits early.
        with open(os.devnull, 'w') as sink:
            os.dup2(sink.fileno(), sys.stdout.fileno())
        raise SystemExit(141)
    except KeyboardInterrupt:
        print('\nInstallation interrupted; completed steps remain installed.', file=sys.stderr)
        raise SystemExit(130)
