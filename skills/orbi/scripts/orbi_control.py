#!/usr/bin/env python3
"""Orbi repository lifecycle controls, read-only host inventory and local user template maintenance.

`python3 -B orbi_control.py [status|version|explain|config|health|workers|history|events|insights|setup|start|update|stop|pause|resume|prune|help] [all | N] [--repo-dir PATH]
[--config PATH] [--issue N] [--dry-run] [--wait] [--wait-minutes MINUTES] [--apply] [--json] [--verbose] [--work]`
`python3 -B orbi_control.py set DEPLOYMENT {slots N | model PROVIDER/MODEL [THINKING]} [--json]`

- `status` (the default) is read-only: local reads, reviewed `orbi config`,
  `orbi doctor` and explicit `gh`/`systemctl` reads. It never fetches, installs,
  locks or creates a receipt. Repository status uses bounded, reviewed `orbi explain` evidence.
- `version` reads one deployment identity and engine release/revision without bootstrap, scheduler or network probes.
- `status all` inventories accessible local managers/configs without repo binding,
  provider/env/session reads or scheduler actions; partial coverage is explicit.
  Reports GitHub API budget and, with `--work`, per-repo labeled issue counts.
- `setup` prepares one repository deployment without activating a timer:
  repository identity, native config, `.orbi/env` isolation, provider metadata
  reuse and a non-activating `orbi check`.
- `start` prepares an absent target or updates and validates an existing one,
  then repairs and activates scoped scheduling. A current deployment with all
  configured timers enabled and active is unchanged.
- `update` disables owned timers, cancels queued starts and stops owned workers
  (or waits for them to finish with `--wait`), then
  advances to the newest official release through `sync-engine-source`, locks
  the resolved commit as `sha:<commit>` and validates non-activating. It starts
  scheduling after validation, even after an earlier `stop`, unless `--stop`
  was requested. It never selects a provider or harness.
- `update all` discovers local deployments, drains without stopping workers, and
  preserves verified scheduling after an update or drain timeout.
- `set` drains like `update --wait` and applies a backed-up config change without moving the engine pin.
- `stop` quiesces the same owned units under lock and reports `stopped` only
  after idle readback. Neither action kills or restarts a worker directly.
- `pause` disables scheduling without interrupting workers; `resume` restores
  configured timers without changing the engine or directly starting a service.
- `prune` previews finished task worktrees and stale unloaded user unit templates.
  `--apply` removes verified candidates and reloads the user manager only if it
  removed templates. Configs are never deleted.

Linux owns the mutations; macOS supports read-only actions except events; help works on every platform.
All subprocesses use an argv list (no shell). Secrets are never printed: the
helper never copies credentials and never echoes environment values or child
stderr. Minimum compatible Python: 3.11 (stdlib only, `tomllib` included).
"""
from __future__ import annotations

import argparse
from collections import Counter
import contextlib
import dataclasses
from datetime import datetime, timezone
try:
    import fcntl
except ModuleNotFoundError:  # pragma: no cover - Windows is unsupported and refused
    fcntl = None
import hashlib
from itertools import islice
import json
import os
import plistlib
import re
import selectors
import shutil
import shlex
import signal
import subprocess
import sys
import stat
import tempfile
import time
from pathlib import Path
from xml.parsers.expat import ExpatError

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import orbi_policy
finally:
    sys.path.pop(0)

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - the guard reports it before mutations
    tomllib = None

MIN_PYTHON = (3, 11)
UPSTREAM_PYTHON_FLOOR = (3, 14)
SUPPORTED_PIN = 'ce97e015ca433a9312e5bdf69353be58ab394fd9'
PIN_TRACK = 'sha:' + SUPPORTED_PIN
OFFICIAL_ORIGIN = 'https://github.com/orbi-build/orbi'
OFFICIAL_REPO = 'orbi-build/orbi'
# `git remote get-url` applies url.<base>.insteadOf, so a common
# `git@github.com:` rewrite reports the official HTTPS clone over SSH.
OFFICIAL_ORIGINS = frozenset({OFFICIAL_ORIGIN, OFFICIAL_ORIGIN + '.git',
                              f'git@github.com:{OFFICIAL_REPO}', f'git@github.com:{OFFICIAL_REPO}.git'})
# Pi subscription OAuth providers and whether the same ID also supports API keys.
# Unlisted IDs, including OpenRouter and custom gateways, are treated as metered.
SUBSCRIPTION_PROVIDERS = {
    'openai-codex': 'oauth',
    'google-gemini-cli': 'oauth',
    'google-antigravity': 'oauth',
    'anthropic': 'dual',
    'github-copilot': 'dual',
    'kimi-coding': 'dual',
    'meta': 'dual',
    'xai': 'dual',
}
MAX_INSTANCES = 5
NODE_FLOOR = (22, 19)
PROBE_TIMEOUT = 20
NATIVE_CAPTURE_LIMIT = 1024 * 1024
# A version string alone doesn't certify that a fork has the reviewed behavior.
# Review the exact release's command path and schema before adding it here.
NATIVE_RELEASES = (
    ('0.7.91', '554369e13a96a7f80d655fea4afbcdf8d6eacc22'),
    ('0.7.92', '0373896dba8fff5e5ae781023e3adf9f30e9ecfd'),
    ('0.7.93', '69e9cfe84fe52429e25ea5ddb1d02b4646dc4a09'),
)
NATIVE_CONTRACTS = {name: dict.fromkeys(NATIVE_RELEASES, schema) for name, schema in (
    ('config', 1), ('explain', 3), ('check', 'text'), ('doctor', 'text'))}
# Editable installs generate these non-module files alongside the source package.
NATIVE_PACKAGING_FILES = frozenset('? src/orbi_cli.egg-info/' + name for name in (
    'PKG-INFO', 'SOURCES.txt', 'dependency_links.txt', 'entry_points.txt', 'top_level.txt'))
# The released console entry point is orbi.cli:main. Invoke it from the verified
# source with site and ambient imports disabled, not through the shared script.
NATIVE_ENTRY = ('import sys; sys.path.insert(0, sys.argv.pop(1)); '
                'from orbi.cli import main; raise SystemExit(main())')
HOST_WORK_LIMIT = 1000  # GitHub search result ceiling
MUTATION_TIMEOUT = 600
CHECK_TIMEOUT = 300
DIAGNOSTIC_ENV = {'GIT_OPTIONAL_LOCKS': '0', 'GIT_TERMINAL_PROMPT': '0',
                  'GH_PROMPT_DISABLED': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
START_JOB_TYPES = frozenset({'start', 'restart', 'reload-or-start'})
ACTIVE_STATES = frozenset({'active', 'activating', 'reloading'})
DRAIN_STATES = frozenset({'active', 'activating', 'reloading', 'deactivating'})
INACTIVE_STATES = frozenset({'inactive', 'failed'})
OWNED_ENV_KEYS = ('HOME', 'PATH', 'PYTHONPATH', 'UV_TOOL_DIR', 'UV_TOOL_BIN_DIR',
                  'PYTHONDONTWRITEBYTECODE')
HARNESS_KEYS = ('KIT_ORBI_HARNESS', 'KIT_ORBI_HARNESS_EXECUTABLE',
                'KIT_ORBI_HARNESS_SOURCE')
ENV_HEADER = '# Managed by /orbi lifecycle controls; unrelated entries are preserved.'


class ControlError(Exception):
    """One honest, actionable failure. `message`/`fix` never carry a secret."""

    def __init__(self, code, message, *, fix='', exit_code=1, mutated=False,
                 evidence=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fix = fix
        self.exit_code = exit_code
        self.mutated = mutated
        self.evidence = evidence or {}


@dataclasses.dataclass
class Repo:
    path: Path
    full: str
    owner: str
    name: str
    git_transport: str | None


@dataclasses.dataclass
class Deployment:
    config_path: Path
    data: dict
    source_repos: tuple
    unit_name: str | None
    deploy_home: Path
    repo_dir: Path | None
    pin: str
    max_concurrency: int
    harness_selection: dict | None = None  # unpublished setup intent, never native TOML

    @property
    def prefix(self) -> str:
        return unit_prefix(self.unit_name)

    @property
    def env_path(self) -> Path:
        return self.deploy_home / '.orbi/env'

    @property
    def provider_file(self) -> Path | None:
        return provider_path(self)


class Context:
    def __init__(self, *, env=None, platform=None, cwd=None, stdout=None, stderr=None,
                 noninteractive=False, clock=None):
        self.env = dict(os.environ if env is None else env)
        self.platform = normalize_platform(platform or sys.platform)
        self.cwd = Path(cwd or os.getcwd())
        self.out = stdout if stdout is not None else sys.stdout
        self.err = stderr if stderr is not None else sys.stderr
        self.noninteractive = noninteractive
        self.lifecycle_home = None
        self.clock = time.monotonic if clock is None else clock
        self.native_deadline = None
        self.native_calls = []
        self.native_entries = {}
        self.status_metadata = {}

    def which(self, name):
        return shutil.which(name, path=self.env.get('PATH'))

    def run(self, argv, *, env=None, timeout=PROBE_TIMEOUT, allow_failure=False,
            cwd=None, umask=-1, native=None):
        child = dict(self.env if env is None else env)
        child.setdefault('PYTHONDONTWRITEBYTECODE', '1')
        stdin = {}
        if self.noninteractive or native:
            child.update(GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0',
                         GIT_ASKPASS='/bin/false', SSH_ASKPASS_REQUIRE='never')
            stdin['stdin'] = subprocess.DEVNULL
        if native:
            child.update(DIAGNOSTIC_ENV, GH_NO_UPDATE_NOTIFIER='1', GH_NO_EXTENSION_UPDATE_NOTIFIER='1')
        command = [str(part) for part in argv]
        try:
            if native:
                proc = self.run_native(command, child, cwd, native)
            else:
                proc = subprocess.run(command, env=child, capture_output=True,
                                      text=True, timeout=timeout,
                                      cwd=str(cwd) if cwd else None, umask=umask, **stdin)
        except FileNotFoundError as exc:
            raise ControlError(
                'prerequisite_missing',
                f"required command '{command[0]}' is not available on PATH",
                fix=f'install {command[0]} and retry') from exc
        except subprocess.TimeoutExpired as exc:
            raise ControlError(
                'command_timeout',
                f"'{Path(command[0]).name}' did not finish within {timeout}s",
                fix='inspect the command manually; a timeout is never retried unchanged'
            ) from exc
        if proc.returncode and not allow_failure:
            action = command[1] if len(command) > 1 else ''
            raise ControlError(
                'command_failed',
                f"'{Path(command[0]).name} {action}' failed with exit {proc.returncode}".strip(),
                fix='inspect the command output manually')
        return proc

    def run_native(self, command, env, cwd, label):
        if self.native_deadline is None:
            self.native_deadline = self.clock() + PROBE_TIMEOUT

        def remaining():
            left = self.native_deadline - self.clock()
            if left <= 0:
                raise ControlError('command_timeout', 'native observation deadline exceeded')
            return left

        remaining()
        self.native_calls.append(label)
        with subprocess.Popen(command, env=env, cwd=cwd, start_new_session=True,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE) as child:
            streams = {child.stdout: bytearray(), child.stderr: bytearray()}
            total = 0
            try:
                with selectors.DefaultSelector() as selector:
                    for stream in streams:
                        selector.register(stream, selectors.EVENT_READ)
                    while selector.get_map():
                        events = selector.select(remaining())
                        if not events:
                            raise ControlError('command_timeout', 'native observation deadline exceeded')
                        for key, _ in events:
                            chunk = os.read(key.fd, min(65536, NATIVE_CAPTURE_LIMIT - total + 1))
                            if not chunk:
                                selector.unregister(key.fileobj)
                                continue
                            total += len(chunk)
                            if total > NATIVE_CAPTURE_LIMIT:
                                raise ControlError('capture_limit', 'native observation capture limit exceeded')
                            streams[key.fileobj].extend(chunk)
                child.wait(timeout=remaining())
                remaining()
            except BaseException:
                # Even if the leader exited, a descendant may be holding either pipe.
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGKILL)
                raise  # Popen's context manager closes both pipes and reaps the leader.
        return subprocess.CompletedProcess(command, child.returncode,
                                           streams[child.stdout].decode('utf-8'),
                                           streams[child.stderr])


def normalize_platform(value):
    if str(value).startswith('linux'):
        return 'linux'
    return 'darwin' if value == 'darwin' else str(value)


def home_dir(ctx):
    return Path(ctx.env.get('HOME') or Path.home())


def data_home(ctx):
    return Path(ctx.env.get('XDG_DATA_HOME') or home_dir(ctx) / '.local/share')


def config_home(ctx):
    return Path(ctx.env.get('XDG_CONFIG_HOME') or home_dir(ctx) / '.config')


def cache_home(ctx):
    return Path(ctx.env.get('XDG_CACHE_HOME') or home_dir(ctx) / '.cache')


def user_unit_dir(ctx):
    override = ctx.env.get('ORBI_UNIT_DIR')
    if override:
        return Path(override).expanduser()
    return config_home(ctx) / 'systemd/user'


def derive_unit_name(full_repo):
    """Collision-resistant, repository-derived unit suffix."""
    owner, _, name = full_repo.partition('/')
    slug = re.sub(r'[^a-z0-9]+', '-', (name or owner).lower()).strip('-')[:20] or 'repo'
    digest = hashlib.sha256(full_repo.lower().encode('utf-8')).hexdigest()[:8]
    return f'{slug}-{digest}'


def unit_prefix(unit_name):
    return 'orbi' if unit_name is None else f'orbi-{unit_name}'


def parse_github_remote(value):
    match = re.search(r'github\.com[:/]+([^/]+)/([^/]+?)(?:\.git)?/?$', value.strip())
    if not match:
        return None
    return f'{match.group(1)}/{match.group(2)}'


def checked_path(path, label):
    """Reject symlinks, including parents, before resolving or writing a path."""
    raw = Path(path).expanduser().absolute()
    for component in (raw, *raw.parents):
        if component.is_symlink():
            raise ControlError(
                'unknown_target', f'the {label} {raw} traverses symlink {component}',
                fix='use a regular path owned by this deployment, without symlink parents',
                exit_code=2)
    return raw


def installed_config(path, home=None):
    path = Path(path)
    if not path.is_file():
        return None
    match = re.search(r'\bORBI_CONFIG=(?:"([^"]+)"|([^\s"]+))', path.read_text())
    if not match:
        return None
    value = (match.group(1) or match.group(2)).replace('%h', str(home or Path.home()))
    return checked_path(value, 'installed config').resolve()


def read_toml(path):
    if tomllib is None:
        raise ControlError('python_unsupported',
                           'reading native Orbi configs requires Python 3.11 or newer',
                           fix='run the helper with a compatible Python')
    try:
        return tomllib.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise ControlError('config_invalid',
                           f'cannot read the native Orbi config {path}: {exc.__class__.__name__}',
                           fix='repair or remove the config, then rerun status') from exc


def deployment_from(config_path, data=None):
    path = checked_path(config_path, 'config')
    data = read_toml(path) if data is None else data
    for key in ('deploy_home', 'repo_dir', 'pi_providers', 'pi_provider', 'pi_model',
                'pi_thinking', 'git_transport', 'engine_source_track'):
        if key in data and not isinstance(data[key], str):
            raise ControlError('config_invalid', f'{path} has a non-string {key}',
                               fix='repair the native config deliberately; preserve recovery inputs',
                               exit_code=2)
    if 'allowed_providers' in data:
        allowed = data['allowed_providers']
        if not isinstance(allowed, list) or not all(isinstance(item, str) and item.strip() for item in allowed):
            raise ControlError('config_invalid', f'{path} has an invalid allowed_providers',
                               fix='set allowed_providers to an array of provider IDs', exit_code=2)
    source_repos = data.get('source_repos')
    if (not isinstance(source_repos, list) or not source_repos
            or not all(isinstance(item, str) and '/' in item for item in source_repos)):
        raise ControlError('config_invalid',
                           f'{path} does not declare a valid source_repos list',
                           fix='set source_repos to exactly one OWNER/REPO entry')
    unit_name = data.get('unit_name')
    if unit_name is not None and not isinstance(unit_name, str):
        raise ControlError('config_invalid', f'{path} has a non-string unit_name',
                           fix='remove unit_name or set a repository-derived string')
    deploy_home = Path(data['deploy_home']) if data.get('deploy_home') else path.parent
    if not deploy_home.is_absolute():
        deploy_home = path.parent / deploy_home
    deploy_home = checked_path(deploy_home, 'deploy home')
    repo_dir = data.get('repo_dir')
    if repo_dir:
        repo_dir = Path(repo_dir)
        if not repo_dir.is_absolute():
            repo_dir = path.parent / repo_dir
        repo_dir = repo_dir.resolve()
    max_concurrency = data.get('max_concurrency', 1)
    if not isinstance(max_concurrency, int) or max_concurrency < 1:
        raise ControlError('config_invalid', f'{path} has an invalid max_concurrency',
                           fix='set max_concurrency to a positive integer')
    pin = data.get('engine_source_track') or 'main'
    return Deployment(config_path=path.resolve(), data=data,
                      source_repos=tuple(source_repos), unit_name=unit_name,
                      deploy_home=deploy_home.resolve(), repo_dir=repo_dir,
                      pin=str(pin), max_concurrency=max_concurrency)


def explicit_config_file(value):
    path = checked_path(value, 'config').resolve()
    if not path.is_file():
        raise ControlError('config_missing', f'explicit config {path} does not exist',
                           fix='pass an existing native Orbi config path')
    return path


def load_deployments(ctx, repo_path, explicit_config=None, *, repo_full=None):
    paths = []
    if explicit_config:
        paths.append(explicit_config_file(explicit_config))
    paths.append(repo_path / 'orbi.toml')
    strict_paths = set(paths)
    share = data_home(ctx)
    if share.is_dir():
        paths.extend(sorted(share.glob('*/orbi.toml')))
    units = user_unit_dir(ctx)
    if units.is_dir():
        for service in sorted(units.glob('orbi*.service')):
            config = installed_config(service, home_dir(ctx))
            if config is not None:
                paths.append(config)
    deployments, invalid, seen = [], [], set()
    for candidate in paths:
        resolved = checked_path(candidate, 'config').resolve()
        key = str(resolved)
        if key in seen:
            continue
        seen.add(key)
        if not resolved.is_file():
            continue
        try:
            deployments.append(deployment_from(resolved))
        except ControlError as exc:
            if candidate in strict_paths or repo_full is None:
                raise
            invalid.append((resolved, exc))
    if invalid:
        if not any(repo_full in item.source_repos for item in deployments):
            raise invalid[0][1]
        # A broken TOML file can still name the repo. Do not confuse it with a longer name.
        repo_name = re.compile(rf'(?<![\w.-]){re.escape(repo_full)}(?![\w.-])', re.ASCII)
        for path, exc in invalid:
            try:
                raw = path.read_text(encoding='utf-8', errors='replace')
            except OSError:
                raw = ''
            if repo_name.search(raw):
                raise exc
            warning = f'warning=invalid_discovered_config path={path} fix=repair or remove the config\n'
            with contextlib.suppress(OSError, ValueError):
                if ctx.err is sys.__stderr__:
                    # A failed buffered write could also fail on interpreter exit.
                    os.write(ctx.err.fileno(), warning.encode(ctx.err.encoding or 'utf-8', 'backslashreplace'))
                else:
                    ctx.err.write(warning)
    return deployments


def select_target(ctx, repo, explicit_config=None, *, require=False):
    deployments = load_deployments(ctx, repo.path, explicit_config, repo_full=repo.full)
    matching = [item for item in deployments if repo.full in item.source_repos]
    if len(matching) > 1:
        paths = ', '.join(str(item.config_path) for item in matching)
        raise ControlError(
            'ambiguous_deployment',
            f'multiple deployments claim {repo.full}: {paths}',
            fix='keep one task pool per repository, remove or repoint the duplicate, then rerun',
            exit_code=2)
    if explicit_config:
        explicit = Path(explicit_config).expanduser().resolve()
        for item in matching:
            if item.config_path == explicit:
                return item
        raise ControlError('config_mismatch',
                           f'config {explicit} does not own repository {repo.full}',
                           fix='pass the config whose source_repos names this repository',
                           exit_code=2)
    if matching:
        return matching[0]
    # A repository rename can leave the checkout bound under its old name.
    bound = [str(item.config_path) for item in deployments if item.repo_dir == repo.path]
    if bound:
        raise ControlError(
            'config_mismatch',
            f'origin {repo.full} for {repo.path} does not match source_repos in {", ".join(bound)}',
            fix='verify the checkout origin and reconcile repo_dir and source_repos in the existing config',
            exit_code=2)
    if require:
        raise ControlError('not_prepared',
                           f'no Orbi deployment owns {repo.full}',
                           fix='run `/orbi setup --prepare-only` to prepare this repository without activation first')
    return None


def repo_identity(ctx, repo_dir):
    path = Path(repo_dir).expanduser()
    if not path.is_absolute():
        # Git receives both cwd and -C. Bind a relative selector to the caller once.
        path = (ctx.cwd / path).resolve()
    if not path.exists():
        raise ControlError('repo_missing', f'repository directory {path} does not exist',
                           fix='pass --repo-dir with an existing checkout', exit_code=2)
    canonical = None
    listing = ctx.run(['git', '-C', str(path), 'worktree', 'list', '--porcelain'],
                      allow_failure=True, cwd=path)
    if listing.returncode == 0:
        for line in listing.stdout.splitlines():
            if line.startswith('worktree '):
                canonical = Path(line[len('worktree '):]).resolve()
                break
    if canonical is None:
        top = ctx.run(['git', '-C', str(path), 'rev-parse', '--show-toplevel'],
                      allow_failure=True, cwd=path)
        if top.returncode != 0 or not top.stdout.strip():
            raise ControlError('repo_unavailable',
                               f'{path} is not a Git checkout with a readable worktree',
                               fix='pass the canonical repository checkout', exit_code=2)
        canonical = Path(top.stdout.strip()).resolve()
    origin = ctx.run(['git', '-C', str(canonical), 'config', '--get', 'remote.origin.url'],
                     allow_failure=True, cwd=canonical)
    full = parse_github_remote(origin.stdout) if origin.returncode == 0 else None
    if not full:
        raise ControlError('origin_unavailable',
                           f'{canonical} has no verifiable GitHub origin',
                           fix='use a canonical GitHub checkout with a supported SSH or HTTPS origin',
                           exit_code=2)
    owner, _, name = full.partition('/')
    url = origin.stdout.strip()
    transport = ('ssh' if url.startswith(('git@github.com:', 'ssh://git@github.com/'))
                 else 'https' if url.startswith('https://github.com/') else None)
    return Repo(path=canonical, full=full, owner=owner, name=name,
                git_transport=transport)


def persisted_env(deployment):
    """Pinned config._load_deploy_env_file literal parsing; never evaluate a shell."""
    path = checked_path(deployment.env_path, 'env file')
    values = {}
    if path.is_file():
        for line in path.read_bytes().decode('utf-8').splitlines():
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            line = line.removeprefix('export ')
            if '=' not in line:
                raise ControlError('env_invalid', 'deployment .orbi/env requires KEY=VALUE lines',
                                   fix='repair the env file privately; preserve credential bytes', exit_code=2)
            key, value = line.split('=', 1)
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
                value = value[1:-1]
            values[key.strip()] = value
    return values


def env_literal(value, *, path=False):
    """Common native-loader/systemd single-quoted EnvironmentFile subset."""
    if (not isinstance(value, str) or not value or value != value.strip()
            or any(c in value for c in "'\"\\")
            or any(ord(c) < 32 or 127 <= ord(c) <= 159 or c in '\u2028\u2029' for c in value)
            or (path and (not Path(value).is_absolute() or ':' in value))):
        raise ControlError('env_value_unsupported',
                           'a managed env value/path cannot round-trip through native Orbi and systemd',
                           fix='use absolute colon-free paths without quotes, backslashes, controls or '
                               'edge whitespace; interior spaces are supported')
    return "'" + value + "'"


def launcher_path(deployment):
    return deployment.deploy_home / '.orbi/harness-bin/pi'


def launcher_text(executable):
    return '#!/bin/sh\nexec ' + shlex.quote(executable) + ' "$@"\n'


def harness_evidence(ctx, deployment):
    if deployment is None:
        return {'management': 'legacy', 'requested_kind': None,
                'selection_source': 'legacy', 'launcher': None, 'executable': None,
                'state': 'unknown', 'reason': 'unconfigured; new setup defaults to pi-bolt'}
    evidence = {'management': 'legacy', 'requested_kind': None, 'selection_source': 'legacy',
                'launcher': None, 'executable': None, 'state': 'unknown'}
    try:
        values = persisted_env(deployment)
        fields = [key in values for key in HARNESS_KEYS]
        launcher = launcher_path(deployment)
        if not any(fields) and not deployment.harness_selection and not launcher.exists() and not launcher.is_symlink():
            stored = values.get('PATH')
            if stored is not None:
                try:
                    for part in stored.split(':'):
                        env_literal(part, path=True)
                except ControlError:
                    return {**evidence, 'resolution': 'stored PATH is not reliably interpretable; '
                            'service resolution unverified'}
            found = shutil.which('pi', path=stored if stored is not None else ctx.env.get('PATH'))
            evidence.update(executable=str(Path(found).resolve()) if found else None,
                            state=('verified' if found else 'unavailable') if stored else 'unknown',
                            resolution='stored PATH' if stored is not None else
                                       'ambient helper only; service resolution unverified')
            return evidence
        evidence.update(management='managed', launcher=str(launcher), state='drift')
        selection = deployment.harness_selection
        if selection is None:
            if not all(fields):
                return {**evidence, 'reason': 'missing or partial harness metadata'}
            selection = dict(zip(('kind', 'executable', 'source'), (values[k] for k in HARNESS_KEYS)))
        if selection['kind'] not in ('pi-bolt', 'pi') or selection['source'] not in ('default', 'explicit'):
            return {**evidence, 'reason': 'invalid harness metadata'}
        env_literal(selection['executable'], path=True)
        evidence.update(requested_kind=selection['kind'], executable=selection['executable'],
                        selection_source=selection['source'])
        file_identity(deployment.env_path)
        file_identity(launcher)
        executable = Path(selection['executable'])
        if (not executable.is_file() or not os.access(executable, os.X_OK)
                or str(executable.resolve()) != str(executable)):
            return {**evidence, 'state': 'unavailable', 'reason': 'selected executable unavailable or redirected'}
        planned = selection is deployment.harness_selection and not deployment.config_path.exists()
        if planned and not any(fields):
            return {**evidence, 'state': 'unknown', 'reason': 'launcher/env publication planned'}
        if not all(fields):
            return {**evidence, 'reason': 'missing harness metadata'}
        if tuple(values[k] for k in HARNESS_KEYS) != tuple(selection[k] for k in ('kind', 'executable', 'source')):
            return {**evidence, 'reason': 'persisted selection differs from setup intent'}
        for key, expected in (('PYTHONPATH', str(deployment.deploy_home / 'src')),
                              ('UV_TOOL_DIR', str(deployment.deploy_home / '.orbi/uv-tools')),
                              ('UV_TOOL_BIN_DIR', str(deployment.deploy_home / '.orbi/bin')),
                              ('PYTHONDONTWRITEBYTECODE', '1')):
            if values.get(key) != expected:
                return {**evidence, 'reason': 'deployment isolation env drift'}
        # Managed values have one exact literal representation; duplicates cannot hide drift.
        lines = deployment.env_path.read_bytes().decode('utf-8').splitlines()
        for key in (*HARNESS_KEYS, *OWNED_ENV_KEYS):
            matching = [line for line in lines if re.match(r'^(?:export\s+)?' + key + r'\s*=', line.strip())]
            if key not in values or matching != [key + '=' + env_literal(values[key])]:
                return {**evidence, 'reason': 'managed env metadata/serialization drift'}
        env_literal(values['HOME'], path=True)
        for part in values['PATH'].split(':'):
            env_literal(part, path=True)
        if values['PATH'].split(':')[0] != str(launcher.parent):
            return {**evidence, 'reason': 'PATH does not begin with the owned harness directory'}
        if (not launcher.is_file() or not os.access(launcher, os.X_OK)
                or launcher.read_bytes() != launcher_text(selection['executable']).encode('utf-8')):
            return {**evidence, 'reason': 'launcher missing, altered or not executable'}
        if shutil.which('pi', path=values['PATH']) != str(launcher):
            return {**evidence, 'reason': 'scoped pi does not resolve through the owned launcher'}
        if planned:
            return {**evidence, 'state': 'unknown', 'reason': 'config publication planned; saved routing verified'}
        return {**evidence, 'state': 'verified'}
    except (ControlError, OSError, UnicodeError):
        return {**evidence, 'management': 'managed' if launcher_path(deployment).exists() else evidence['management'],
                'state': 'drift', 'reason': 'harness/env identity cannot be verified'}


def require_harness(ctx, deployment):
    evidence = harness_evidence(ctx, deployment)
    if evidence['management'] == 'managed' and evidence['state'] != 'verified':
        # A fresh setup may probe the absolute target before publishing anything.
        if deployment.harness_selection and not deployment.config_path.exists() and evidence['state'] == 'unknown':
            return evidence
        raise ControlError('harness_' + evidence['state'],
                           evidence.get('reason', 'harness cannot be verified'),
                           fix='inspect persisted harness fields, owned launcher and selected executable; '
                               'repair deliberately, never regenerate from the current default',
                           evidence={'deployment': {'harness': evidence}})
    return evidence


def select_harness(ctx, deployment, requested, *, new):
    if not new:
        evidence = require_harness(ctx, deployment)
        if requested and evidence['management'] == 'legacy':
            raise ControlError('harness_migration_required', 'legacy deployment is unmanaged',
                               fix='omit --harness to preserve routing; migrate deliberately in a separately '
                                   'authorized deployment operation, not setup')
        if requested and requested != evidence['requested_kind']:
            raise ControlError('harness_conflict', 'selector conflicts with the persisted harness',
                               fix='omit --harness or use the saved kind; changing it requires deliberate migration')
        return
    stored = persisted_env(deployment)
    if any(k in stored for k in HARNESS_KEYS):
        if (not all(k in stored for k in HARNESS_KEYS) or stored[HARNESS_KEYS[0]] not in ('pi-bolt', 'pi')
                or stored[HARNESS_KEYS[2]] not in ('default', 'explicit')):
            raise ControlError('harness_drift', 'partial or malformed unpublished harness fields',
                               fix='preserve preparation evidence and repair deliberately')
        kind = stored[HARNESS_KEYS[0]]
        if requested and requested != kind:
            raise ControlError('harness_conflict', 'selector conflicts with unpublished saved harness',
                               fix='reuse saved selection; preserve preparation evidence')
        executable = stored[HARNESS_KEYS[1]]
        source = stored[HARNESS_KEYS[2]]
        found = executable
    else:
        kind = requested or 'pi-bolt'
        found = ctx.which(kind)
        source = 'explicit' if requested else 'default'
        executable = str(Path(found).resolve()) if found else None
    if not found or not Path(found).is_file() or not os.access(found, os.X_OK):
        raise ControlError('prerequisite_missing', f"required harness '{kind}' is not executable on caller PATH",
                           fix=f'install {kind} separately and retry; no fallback or automatic harness installation')
    env_literal(executable, path=True)
    if str(Path(executable).resolve()) != executable:
        raise ControlError('harness_drift', 'saved harness executable redirected',
                           fix='repair selected target deliberately; no fallback')
    deployment.harness_selection = {'kind': kind, 'executable': executable,
                                    'source': source}
    # Validate all generated managed values/paths before locks or writes.
    for value in (str(deployment.deploy_home), str(home_dir(ctx))):
        env_literal(value, path=True)
    env_values(ctx, deployment)


def service_path(ctx, deployment):
    values = persisted_env(deployment)
    if 'PATH' in values and (not deployment.harness_selection or all(k in values for k in HARNESS_KEYS)):
        return values['PATH']  # Managed and legacy deployments retain stored routing.
    deploy_home = deployment.deploy_home
    entries = [str(deploy_home / '.orbi/bin'), str(home_dir(ctx) / '.local/bin')]
    for command in ('node', 'pi'):
        found = ctx.which(command)
        if found:
            entries.append(str(Path(found).parent))
    entries.extend(['/usr/local/bin', '/usr/bin', '/bin'])
    entries.extend(ctx.env.get('PATH', '').split(':'))
    if deployment.harness_selection:
        entries.insert(0, str(launcher_path(deployment).parent))
    unique = []
    for entry in entries:
        # A service has no meaningful working folder: an empty or relative caller
        # entry (a trailing `:`, `.`, `node_modules/.bin`) is dropped, not refused.
        if os.path.isabs(entry) and entry not in unique:
            unique.append(entry)
    return ':'.join(unique)


def scoped_env(ctx, deployment):
    env = dict(ctx.env)
    env.update(persisted_env(deployment))  # file, not ambient shell, owns service credentials/routing
    env.update(env_values(ctx, deployment))
    return env


def env_values(ctx, deployment):
    deploy_home = deployment.deploy_home
    values = {
        'PATH': service_path(ctx, deployment),
        'PYTHONPATH': str(deploy_home / 'src'),
        'UV_TOOL_DIR': str(deploy_home / '.orbi/uv-tools'),
        'UV_TOOL_BIN_DIR': str(deploy_home / '.orbi/bin'),
        'PYTHONDONTWRITEBYTECODE': '1',
    }
    selection = deployment.harness_selection
    stored = persisted_env(deployment)
    if selection or any(k in stored for k in HARNESS_KEYS):
        values['HOME'] = stored.get('HOME', str(home_dir(ctx)))
    if selection:
        values.update(zip(HARNESS_KEYS, (selection[k] for k in ('kind', 'executable', 'source'))))
    else:
        stored = persisted_env(deployment)
        values.update((k, stored[k]) for k in HARNESS_KEYS if k in stored)
    if selection or any(k in values for k in HARNESS_KEYS):
        for key, value in values.items():
            env_literal(value, path=key in ('HOME', 'PYTHONPATH', 'UV_TOOL_DIR', 'UV_TOOL_BIN_DIR'))
        for part in values['PATH'].split(':'):
            env_literal(part, path=True)
    return values


def file_identity(path):
    """Private comparison only: never render file contents/digests in a receipt."""
    path = checked_path(path, 'setup path')
    for component in (path, *path.parents):
        if component.exists() and component.stat().st_uid != os.getuid():
            raise ControlError('foreign_owner', 'a setup path is not owned by the current user',
                               fix='have the owner repair deployment-local ownership deliberately',
                               exit_code=2)
        if component.exists():
            break
    if not path.exists():
        return None
    info = path.stat()
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise ControlError('unknown_target', 'setup requires regular files and directories',
                           fix='inspect the deployment-local path without removing recovery inputs',
                           exit_code=2)
    return (info.st_dev, info.st_ino, info.st_uid, info.st_mode,
            path.read_bytes() if path.is_file() else None)


def atomic_publish(path, text, *, mode=0o600, reuse_only=False):
    """Publish complete bytes without clobbering new targets; return whether bytes changed."""
    path = checked_path(path, 'publication path')
    before = file_identity(path)
    payload = text.encode('utf-8')
    if before is not None:
        if not path.is_file():
            raise ControlError('unknown_target', 'publication target is not a regular file',
                               fix='inspect the target and preserve recovery evidence', exit_code=2)
        if before[-1] == payload:
            return False
        if reuse_only:
            raise ControlError('publication_conflict', 'existing setup file differs from intended bytes',
                               fix='inspect the conflicting deployment-local file; repair deliberately '
                                   'or choose a fresh deployment path; never overwrite recovery inputs',
                               exit_code=2)
        mode = stat.S_IMODE(before[3])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.' + path.name + '.',
                                         delete=False) as handle:
            temporary = Path(handle.name)
            os.fchmod(handle.fileno(), mode)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        if file_identity(path) != before:
            raise ControlError('target_changed', 'publication target changed during setup',
                               fix='inspect the concurrent change and rerun preflight deliberately',
                               exit_code=2)
        if before is None:
            os.link(temporary, path)  # atomic create-if-absent, not replacement
        else:
            os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return True


def render_env(ctx, deployment):
    path = checked_path(deployment.env_path, 'env file')
    # Preserve unrelated bytes, including CRLF, whitespace, quotes and missing final LF.
    existing = path.read_bytes().decode('utf-8') if path.is_file() else ''
    values = env_values(ctx, deployment)
    rendered, seen = [], set()
    for line in existing.splitlines(keepends=True):
        match = re.match(r'^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)=(.*)', line)
        if match and match.group(1) in values:
            key = match.group(1)
            if key not in seen:
                legacy_path = key == 'PATH' and not any(k in values for k in HARNESS_KEYS)
                rendered.append(line if legacy_path else f'{key}={env_literal(values[key])}\n')
                seen.add(key)
        else:
            rendered.append(line)
    if not existing:
        rendered = [ENV_HEADER + '\n']
    missing = [key for key in values if key not in seen]
    additions = [f'{key}={env_literal(values[key])}\n' for key in missing]
    if missing and rendered and not rendered[-1].endswith(('\n', '\r')):
        # Prepend, rather than adding a terminator to an unrelated final line.
        rendered = additions + rendered
    else:
        rendered.extend(additions)
    return ''.join(rendered)


def has_managed_env_fields(deployment):
    return any(k in persisted_env(deployment) for k in (*OWNED_ENV_KEYS, *HARNESS_KEYS))


def write_env(ctx, deployment, *, reuse_only=False):
    # A pre-provisioned credential-only file is not partial Kit preparation.
    # Preserve its bytes/mode while appending managed fields. Once any owned
    # field exists, config-last retry requires byte-identical intended content.
    reuse_only = reuse_only and has_managed_env_fields(deployment)
    return atomic_publish(deployment.env_path, render_env(ctx, deployment), reuse_only=reuse_only)


def write_launcher(deployment):
    if deployment.harness_selection:
        atomic_publish(launcher_path(deployment),
                       launcher_text(deployment.harness_selection['executable']),
                       mode=0o755, reuse_only=True)


def provider_path(deployment):
    value = deployment.data.get('pi_providers')
    if not value:
        return None
    if not isinstance(value, str):
        raise ControlError('config_invalid', 'pi_providers must name a regular metadata file',
                           fix='repair the native provider path deliberately, preserving recovery inputs',
                           exit_code=2)
    candidate = Path(value)
    if not candidate.is_absolute():
        for base in (deployment.config_path.parent, deployment.deploy_home):
            resolved = checked_path(base / candidate, 'provider file').resolve()
            if resolved.is_file():
                return resolved
        return checked_path(deployment.config_path.parent / candidate, 'provider file').resolve()
    return checked_path(candidate, 'provider file').resolve()


def load_provider_metadata(deployment):
    path = provider_path(deployment)
    if path is None or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    # Pi models.json structure, also required by the pinned upstream loader.
    providers = data.get('providers') if isinstance(data, dict) else None
    if not isinstance(providers, dict) or not providers:
        return None
    for entry in providers.values():
        if not isinstance(entry, dict):
            return None
        models = entry.get('models')
        if models is not None:
            if (not isinstance(models, list) or not models
                    or not isinstance(entry.get('baseUrl'), str) or not entry['baseUrl']
                    or not all(isinstance(item, dict) and item.get('id') for item in models)):
                return None
            if not (isinstance(entry.get('api'), str) and entry['api']):
                if not all(isinstance(item.get('api'), str) and item['api'] for item in models):
                    return None
    return data


def provider_evidence(deployment, metadata=None):
    provider = deployment.data.get('pi_provider')
    model = deployment.data.get('pi_model')
    if not provider or not model:
        return {'state': 'unavailable', 'reason': 'no explicit pi_provider/pi_model selection'}
    if metadata is None:
        metadata = load_provider_metadata(deployment)
    if not metadata:
        return {'state': 'unavailable', 'reason': 'pi_providers metadata is missing or invalid'}
    providers = metadata.get('providers')
    if not isinstance(providers, dict):
        return {'state': 'unavailable', 'reason': 'pi_providers must contain a providers object'}
    entry = providers.get(provider)
    if not isinstance(entry, dict):
        return {'state': 'unavailable', 'reason': f'provider {provider} is not in pi_providers'}
    models = entry.get('models')
    if not isinstance(models, list):
        return {'state': 'unavailable', 'reason': f'provider {provider} declares no models'}
    for item in models:
        if (isinstance(item, dict) and item.get('id') == model
                and type(item.get('contextWindow')) is int and item['contextWindow'] > 0
                and type(item.get('maxTokens')) is int and item['maxTokens'] > 0):
            return {'state': 'ok', 'provider': provider, 'model': model,
                    'provider_file': str(provider_path(deployment))}
    return {'state': 'unavailable',
            'reason': f'model {model} has no verified metadata for provider {provider}'}


def require_allowed_provider(deployment, provider, model):
    allowed = deployment.data.get('allowed_providers')
    if allowed is not None and provider not in allowed:
        raise ControlError('provider_not_allowed',
                           f'{provider}/{model} is not permitted by allowed_providers in {deployment.config_path}',
                           fix='select an allowed provider or deliberately update allowed_providers in orbi.toml; '
                               '--allow-metered does not override this policy', exit_code=2)


def provider_metered(ctx, deployment, provider, model):
    """Classify the configured route; None means a dual-mode provider lacks auth evidence."""
    mode = SUBSCRIPTION_PROVIDERS.get(provider)
    if mode is None:
        return True
    # A model catalog can provide explicit credentials even for a built-in ID.
    # Use a bounded read here: host inventory must not block on deployment files.
    try:
        path = provider_path(deployment)
        entry = json.loads(bounded_text(path, limit=1024 * 1024))['providers'][provider] if path else {}
        overrides = entry.get('modelOverrides', {})
        selected = [item for item in entry.get('models', []) if isinstance(item, dict) and item.get('id') == model]
        for item in (entry, *selected, overrides.get(model)):
            if isinstance(item, dict) and (item.get('apiKey') or (
                    isinstance(headers := item.get('headers'), dict)
                    and any(key.lower() in ('authorization', 'x-api-key') for key in headers))):
                return True
    except (ControlError, OSError, ValueError, AttributeError, KeyError, TypeError, RecursionError):
        return None
    if mode == 'oauth':
        return False
    # The pinned Runner links this auth store into its per-run profile. Read only
    # the credential type; do not execute key commands, refresh, or disclose credentials.
    try:
        auth = json.loads(bounded_text(home_dir(ctx) / '.pi/agent/auth.json', limit=1024 * 1024))
    except (OSError, ValueError, RecursionError):
        return None
    credential = auth.get(provider) if isinstance(auth, dict) else None
    kind = credential.get('type') if isinstance(credential, dict) else None
    return False if kind == 'oauth' else True if kind in ('api_key', 'apiKey') else None


def guard_provider_selection(ctx, deployment, candidate, *, allow_metered, bootstrap=False):
    provider, model = candidate.data['pi_provider'], candidate.data['pi_model']
    require_allowed_provider(deployment, provider, model)
    saved = deployment.data.get('pi_provider'), deployment.data.get('pi_model')
    if (not allow_metered and (provider, model) != saved
            and (metered := provider_metered(ctx, candidate, provider, model)) is not False
            and (not saved[0] or provider_metered(ctx, deployment, *saved) is not True)):
        retry = ('use `/orbi set DEPLOYMENT model PROVIDER/MODEL --allow-metered` to change the saved selection'
                 if bootstrap else 'rerun with --allow-metered to confirm')
        pricing = 'is metered' if metered else 'may incur metered charges (subscription auth not verified)'
        raise ControlError('metered_confirmation_required', f'{provider}/{model} {pricing}',
                           fix=f'keep a subscription provider or {retry}', exit_code=2)


def require_provider(deployment, *, metadata=None):
    if provider := deployment.data.get('pi_provider'):
        require_allowed_provider(deployment, provider, deployment.data.get('pi_model'))
    if review := deployment.data.get('review_pi_provider'):
        require_allowed_provider(deployment, review,
                                 deployment.data.get('review_pi_model') or deployment.data.get('pi_model'))
    evidence = provider_evidence(deployment, metadata)
    if evidence['state'] != 'ok':
        raise ControlError(
            'provider_unavailable',
            f'deployment {deployment.config_path} has no verified model provider: '
            + evidence.get('reason', 'unknown reason'),
            fix='configure pi_providers/pi_provider/pi_model with published model metadata, '
                'then run `/orbi setup --prepare-only` for non-activating validation')
    return evidence


def find_provider_source(ctx, deployments):
    sources = []
    for deployment in sorted(deployments, key=lambda item: str(item.config_path)):
        evidence = provider_evidence(deployment)
        if evidence['state'] == 'ok':
            metadata = load_provider_metadata(deployment)
            sources.append((deployment, evidence, metadata))
    if not sources:
        raise ControlError(
            'provider_unavailable',
            'no visible deployment has a verified pi_provider/pi_model selection to reuse',
            fix='run `/orbi setup --prepare-only --pi-providers PATH --pi-provider ID --pi-model ID '
                '[--pi-thinking LEVEL]` with published Pi model metadata; '
                'credentials are never copied')
    distinct = {(evidence['provider'], evidence['model'])
                for _, evidence, _ in sources}
    if len(distinct) > 1:
        raise ControlError('provider_ambiguous',
                           f'visible deployments disagree on the model provider: {sorted(distinct)}',
                           fix='keep one verified provider selection for this host', exit_code=2)
    source, evidence, metadata = sources[0]
    return source, evidence, metadata


def sanitized_metadata(metadata):
    data = json.loads(json.dumps(metadata))
    for entry in data['providers'].values():
        overrides = entry.get('modelOverrides', {})
        if not isinstance(overrides, dict) or not all(
                isinstance(item, dict) for item in overrides.values()):
            raise ControlError('provider_unavailable', 'Pi modelOverrides must map IDs to objects',
                               fix='repair the published metadata and preview setup again')
        for item in (entry, *(entry.get('models') or []), *overrides.values()):
            # Pi supports credentials in provider/model/override headers as well as apiKey.
            # Require references for all headers: arbitrary names can carry secrets.
            headers = item.get('headers', {})
            if not isinstance(headers, dict):
                raise ControlError('provider_unavailable', 'Pi metadata headers must be an object',
                                   fix='repair the published metadata and preview setup again')
            values = list(headers.values())
            if 'apiKey' in item:
                values.append(item['apiKey'])
            for value in values:
                if not (isinstance(value, str) and re.fullmatch(
                        r'\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})', value)):
                    raise ControlError(
                        'credential_copy_refused',
                        'pi_providers stores a literal credential or invalid credential reference',
                        fix='use only $VARIABLE or ${VARIABLE} references for apiKey and headers; '
                            '/orbi never copies credentials')
    return data


def source_evidence(ctx, deployment):
    track = deployment.pin
    if not track.startswith('sha:'):
        return {'state': 'unverified', 'track': track, 'reason': 'track is not an exact sha lock'}
    expected = track[len('sha:'):]
    proc = ctx.run(['git', '-C', str(deployment.deploy_home), 'rev-parse', 'HEAD'],
                   allow_failure=True)
    if proc.returncode != 0 or not proc.stdout.strip():
        return {'state': 'unavailable', 'track': track, 'expected': expected}
    head = proc.stdout.strip()
    return {'state': 'verified' if head == expected else 'drift',
            'track': track, 'expected': expected, 'head': head}


def require_source(ctx, deployment):
    evidence = source_evidence(ctx, deployment)
    if evidence['state'] == 'drift':
        raise ControlError(
            'source_drift',
            f'{deployment.deploy_home} HEAD {evidence["head"]} does not match pinned '
            f'{evidence["expected"]}',
            fix=f'git -C {deployment.deploy_home} checkout --detach {evidence["expected"]}')
    if evidence['state'] == 'unavailable':
        raise ControlError('source_unavailable',
                           f'cannot read the checkout at {deployment.deploy_home}',
                           fix='repair the deployment checkout, then rerun')
    return evidence


def bootstrap_evidence(ctx, deployment):
    path = home_dir(ctx) / '.local/bin/orbi'
    if path.is_symlink() and not path.exists():
        return 'incompatible', path
    if not path.exists():
        return 'missing', path
    proc = ctx.run([str(path), '--version'], env={**scoped_env(ctx, deployment), **DIAGNOSTIC_ENV},
                   allow_failure=True)
    return ('compatible' if proc.returncode == 0 else 'incompatible'), path


def select_python(ctx):
    exe = ctx.which('python3')
    if exe:
        probe = ctx.run([exe, '-S', '-c',
                         'import sys; raise SystemExit(0 if sys.version_info[:2] >= '
                         f'{UPSTREAM_PYTHON_FLOOR} else 1)'],
                        allow_failure=True, timeout=15)
        if probe.returncode == 0:
            return 'python3'
    return f'{UPSTREAM_PYTHON_FLOOR[0]}.{UPSTREAM_PYTHON_FLOOR[1]}'


def require_commands(ctx, names):
    for name, windows in names:
        found = ctx.which(name)
        if not found:
            raise ControlError(
                'prerequisite_missing',
                f"required command '{name}' is not available on PATH",
                fix=f'install {name} ({windows}) and retry; /orbi never runs sudo')


def node_evidence(ctx):
    node = ctx.which('node')
    if not node:
        raise ControlError('prerequisite_missing',
                           "required command 'node' is not available on PATH",
                           fix='install Node 22.19 or newer and retry')
    proc = ctx.run([node, '--version'], allow_failure=True)
    match = re.search(r'v(\d+)\.(\d+)', proc.stdout)
    if proc.returncode != 0 or not match:
        raise ControlError('node_unsupported', 'cannot verify the Node version',
                           fix='install Node 22.19 or newer and retry')
    version = (int(match.group(1)), int(match.group(2)))
    if version < NODE_FLOOR:
        raise ControlError(
            'node_unsupported',
            f'Node {match.group(0)} is older than the supported {NODE_FLOOR[0]}.{NODE_FLOOR[1]}',
            fix='install Node 22.19 or newer and retry')
    return {'state': 'ok', 'version': match.group(0), 'path': node}


def gh_auth(ctx):
    if not ctx.which('gh'):
        raise ControlError('prerequisite_missing',
                           "required command 'gh' is not available on PATH",
                           fix='install the GitHub CLI and run gh auth login')
    proc = ctx.run(['gh', 'auth', 'status'], allow_failure=True)
    if proc.returncode != 0:
        raise ControlError('gh_auth_unavailable',
                           'GitHub CLI authentication is not ready',
                           fix='run gh auth login as the deployment user')
    return {'state': 'ok'}


def final_extension_env(ctx, deployment):
    """Mirror pinned pi_session.pi_extension_env + pi_process's final child merge.

    prepare_pi_agent_dir later supplies the per-run PI_CODING_AGENT_DIR and links
    HOME/.pi/agent/auth.json. We never create that profile during preflight.
    """
    env = scoped_env(ctx, deployment)
    values = persisted_env(deployment)
    expected_home = values.get('HOME', str(home_dir(ctx)))
    expected_agent = str(Path(expected_home) / '.pi/agent')
    if (ctx.env.get('HOME', str(home_dir(ctx))) != expected_home or env.get('HOME') != expected_home or
            env.get('PI_CODING_AGENT_DIR', expected_agent) != expected_agent):
        raise ControlError('auth_home_mismatch', 'inherited HOME/PI_CODING_AGENT_DIR differs from pinned auth home',
                           fix='remove incompatible inherited or persisted overrides; pinned runs link HOME/.pi/agent/auth.json')
    extensions = {}
    entries = deployment.data.get('pi_extensions', [])
    if not isinstance(entries, list):
        raise ControlError('config_invalid', 'pi_extensions must be an array of tables',
                           fix='repair native extension configuration deliberately')
    for item in entries:
        if (not isinstance(item, dict) or type(item.get('enabled', True)) is not bool
                or not isinstance(item.get('env', {}), dict)
                or not all(isinstance(k, str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', k)
                           and isinstance(v, str) for k, v in item.get('env', {}).items())):
            raise ControlError('config_invalid', 'invalid pi_extensions environment',
                               fix='repair native extension configuration deliberately')
        if item.get('enabled', True):
            extensions.update(item.get('env', {}))
    managed = require_harness(ctx, deployment)['management'] == 'managed'
    for key in ('PATH', 'HOME', 'PI_CODING_AGENT_DIR'):
        if key in extensions and (key == 'PI_CODING_AGENT_DIR' or extensions[key] != env.get(key)):
            if managed or key != 'PATH':
                raise ControlError('extension_env_mismatch', f'enabled extension overrides {key} incompatibly',
                                   fix=f'repair enabled extension {key} deliberately; do not bypass routing/auth home')
    return values, extensions


def pi_auth(ctx, deployment, provider, *, metadata=None):
    metadata = metadata or load_provider_metadata(deployment)
    stored, extensions = final_extension_env(ctx, deployment)
    providers = [provider['provider']]
    review = deployment.data.get('review_pi_provider') or provider['provider']
    if review not in providers:
        providers.append(review)
    evidence = []
    env = scoped_env(ctx, deployment)
    selected = require_harness(ctx, deployment)
    pi = ((selected['launcher'] if selected['state'] == 'verified' else selected['executable'])
          if selected['management'] == 'managed' else
          shutil.which('pi', path=env['PATH']))
    if not pi:
        raise ControlError('prerequisite_missing', "required command 'pi' is unavailable in deployment PATH",
                           fix='repair deployment routing and configure its provider; no fallback')
    for identity in providers:
        entry = (metadata or {}).get('providers', {}).get(identity)
        if not isinstance(entry, dict):
            raise ControlError('auth_unverified', f'provider {identity} missing from deployment catalog',
                               fix=f'provision published metadata/auth input for provider {identity}')
        try:
            sanitized_metadata({'providers': {identity: entry}})
        except ControlError as exc:
            raise ControlError('auth_unverified', f'provider {identity} has invalid credential metadata',
                               fix=exc.fix) from exc
        refs = set()
        for item in (entry, *(entry.get('models') or []),
                     *entry.get('modelOverrides', {}).values()):
            for value in ([item['apiKey']] if 'apiKey' in item else []) + list(item.get('headers', {}).values()):
                match = re.fullmatch(r'\$(?:([A-Za-z_][A-Za-z0-9_]*)|\{([A-Za-z_][A-Za-z0-9_]*)\})', value) if isinstance(value, str) else None
                if not match:
                    raise ControlError('auth_unverified', f'provider {identity} has unsupported credential input',
                                       fix='use declared $VARIABLE or ${VARIABLE} references, never literal credentials')
                refs.add(match.group(1) or match.group(2))
        if refs:
            for name in sorted(refs):
                # Native config validates references before extension env is merged;
                # require both service config-load and final-child availability.
                if not stored.get(name) or not extensions.get(name, stored.get(name)):
                    raise ControlError('credential_reference_missing',
                                       f'provider {identity} requires {name} in deployment .orbi/env and final child environment',
                                       fix=f'provision nonempty {name} separately in {deployment.env_path}; '
                                           'shell-only variables are not service-ready; values are never copied')
            evidence.append({'provider': identity, 'state': 'references_available', 'references': sorted(refs)})
            continue
        # Use the real user catalog/auth home, not a temporary per-run profile.
        # A deployment-only custom provider with no references cannot be proven by
        # upstream schema validation; the selected executable must support it here.
        auth_env = {**stored, **env_values(ctx, deployment), 'HOME': str(home_dir(ctx)),
                    'PI_CODING_AGENT_DIR': str(home_dir(ctx) / '.pi/agent')}
        proc = ctx.run([pi, 'auth', 'check', '--provider', identity, '--no-refresh'],
                       env=auth_env, allow_failure=True, timeout=60)
        if proc.returncode != 0:
            raise ControlError('auth_unverified', f'stored authentication/catalog check unavailable for provider {identity}',
                               fix=f'configure provider {identity} in the existing user catalog/auth home, '
                                   'or declare complete service credential references in deployment metadata')
        evidence.append({'state': 'stored_auth_checked', 'provider': identity})
    return evidence


def prerequisites(ctx, deployment, *, action, provider=None, metadata=None, allow_bootstrap_install):
    names = [('git', 'https://git-scm.com'), ('gh', 'https://cli.github.com')]
    if action in ('setup', 'start'):
        names.append(('uv', 'https://docs.astral.sh/uv/'))
    require_commands(ctx, names)
    node_evidence(ctx)
    gh_auth(ctx)
    final_extension_env(ctx, deployment)
    state, path = bootstrap_evidence(ctx, deployment)
    if state == 'incompatible':
        raise ControlError(
            'bootstrap_incompatible',
            f'the shared user-local bootstrap {path} did not answer --version',
            fix='repair or install a compatible user-local Orbi bootstrap for this user; '
                '/orbi never replaces another deployment launcher')
    if state == 'missing' and not allow_bootstrap_install:
        raise ControlError(
            'bootstrap_missing',
            f'the shared user-local bootstrap {path} is missing',
            fix='run `/orbi setup --prepare-only` to install it without activation, or uv tool install --editable '
                f'{deployment.deploy_home}')
    harness = require_harness(ctx, deployment)
    auth = pi_auth(ctx, deployment, provider, metadata=metadata) if provider else []
    env = scoped_env(ctx, deployment)
    executable = (harness['launcher'] if harness['management'] == 'managed' and harness['state'] == 'verified'
                  else harness['executable'] or shutil.which('pi', path=env['PATH']))
    version = ctx.run([executable, '--version'], env=env, allow_failure=True) if executable else None
    if version is None or version.returncode != 0:
        raise ControlError('harness_unavailable', 'selected harness --version probe failed',
                           fix='repair the selected executable; no fallback or installation')
    evidence = {'bootstrap': state, 'bootstrap_path': str(path), 'auth': auth,
                'harness': {**harness, 'observed_version': version.stdout.strip()[:200]}}
    if state == 'missing':
        evidence['python'] = bootstrap_preflight(ctx)
    return evidence


def bootstrap_preflight(ctx):
    selected = select_python(ctx)
    uv = ctx.which('uv')
    try:
        listing = ctx.run([uv, 'tool', 'list'], allow_failure=True)
    except ControlError as exc:
        raise ControlError(exc.code, 'uv tool list evidence is unavailable',
                           fix='inspect uv tool list manually; do not retry a timeout unchanged') from exc
    if listing.returncode != 0:
        raise ControlError('bootstrap_unverified', 'uv tool list evidence is unavailable',
                           fix='repair uv tool list before preparation; no conflict-free claim is possible')
    if 'orbi-cli' in listing.stdout:
        raise ControlError(
            'bootstrap_conflict',
            'the user-local orbi tool environment exists but its launcher is missing',
            fix='inspect `uv tool list` and repair or remove the conflicting installation '
                'manually; /orbi never force-reinstalls shared tools')
    return selected


def install_bootstrap(ctx, deployment, selected):
    uv = ctx.which('uv')
    env = dict(ctx.env)
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    ctx.run([uv, 'tool', 'install', '--editable', '--python', selected,
             str(deployment.deploy_home)], env=env, timeout=MUTATION_TIMEOUT)
    state, path = bootstrap_evidence(ctx, deployment)
    if state != 'compatible':
        raise ControlError(
            'bootstrap_incompatible',
            f'the installed bootstrap {path} still does not answer --version',
            fix='inspect the uv tool install output and repair the bootstrap manually',
            mutated=True)
    return {'step': 'install_bootstrap', 'status': 'installed', 'python': selected}


def toml_literal(value):
    """A one-line TOML value. TOML takes UTF-8 text but not the surrogate-pair
    escapes `json.dumps` writes for characters outside the BMP (such as emoji)."""
    return json.dumps(value, ensure_ascii=False).replace('\x7f', r'\u007f')


def write_config(deployment, repo, provider):
    path = checked_path(deployment.config_path, 'config')
    if path.exists() or path.is_symlink():
        raise ControlError('unknown_target',
                           f'{path} already exists; refusing to overwrite a native config',
                           fix='inspect the existing deployment and rerun status',
                           exit_code=2)
    lines = [
        '# Prepared by /orbi lifecycle controls (Issue #18).',
        '# One repository per deployment; never edit a pin in place.',
        f'source_repos = [{toml_literal(repo.full)}]',
        f'repo_dir = {toml_literal(str(repo.path))}',
        f'deploy_home = {toml_literal(str(deployment.deploy_home))}',
        f'workspace_root = {toml_literal(str(repo.path.parent))}',
        f'unit_name = {toml_literal(deployment.unit_name)}',
        '# Verified retention-capable source; a change is a deliberate operation.',
        f'engine_source_track = {toml_literal(PIN_TRACK)}',
        'keep_failed_worktrees = true',
        'max_concurrency = 1',
        '# Optional human-label gate disabled; required CI and independent AI review remain.',
        'human_review_gate = false',
        'base_branch = "main"',
        f'git_transport = {toml_literal(repo.git_transport)}',
        'pi_providers = ".orbi/pi-providers.json"',
        f'pi_provider = {toml_literal(provider["provider"])}',
        f'pi_model = {toml_literal(provider["model"])}',
    ]
    if provider.get('thinking'):
        lines.append(f'pi_thinking = {toml_literal(provider["thinking"])}')
    path.parent.mkdir(parents=True, exist_ok=True)
    text = '\n'.join(lines) + '\n'
    atomic_publish(path, text, mode=0o644, reuse_only=True)
    return text.encode('utf-8')


def provider_text(metadata):
    return json.dumps(sanitized_metadata(metadata), indent=2) + '\n'


def write_provider_metadata(deployment, metadata):
    path = deployment.deploy_home / '.orbi/pi-providers.json'
    atomic_publish(path, provider_text(metadata), reuse_only=True)


def validate_deployment_paths(deployment):
    for path, label in ((deployment.config_path, 'config'),
                        (deployment.deploy_home, 'deploy home'),
                        (deployment.env_path, 'env file'),
                        (deployment.deploy_home / '.orbi/pi-providers.json', 'provider file'),
                        (deployment.deploy_home / '.orbi/uv-tools', 'uv tool directory'),
                        (deployment.deploy_home / '.orbi/bin', 'uv bin directory'),
                        (deployment.provider_file, 'provider file')):
        if path is not None:
            checked_path(path, label)


def validate_target(deployment, repo):
    validate_deployment_paths(deployment)
    if not deployment.deploy_home.is_dir():
        raise ControlError('unknown_target',
                           f'the deploy home {deployment.deploy_home} is not a directory',
                           fix='repair the deployment before starting it', exit_code=2)
    if len(deployment.source_repos) != 1 or deployment.source_repos[0] != repo.full:
        raise ControlError(
            'config_conflict',
            f'{deployment.config_path} declares {list(deployment.source_repos)}, not exactly '
            f'{repo.full}',
            fix='keep one repository per deployment config', exit_code=2)
    if deployment.repo_dir is not None and deployment.repo_dir != repo.path:
        raise ControlError(
            'repo_mismatch',
            f'{deployment.config_path} repo_dir {deployment.repo_dir} is not the canonical '
            f'checkout {repo.path}',
            fix='point repo_dir at the canonical checkout or run the helper from that checkout',
            exit_code=2)


def require_unit_ownership(ctx, deployment, *, symlink_error='unknown_target'):
    units = user_unit_dir(ctx)
    if not units.is_dir():
        return
    prefix = deployment.prefix
    service = units / f'{prefix}@.service'
    timer = units / f'{prefix}@.timer'
    for path in (service, timer):
        if path.is_symlink():
            raise ControlError(symlink_error,
                               f'installed unit {path} is a symlink',
                               fix='inspect the unit ownership manually; /orbi never adopts '
                                   'unknown units', exit_code=2)
    if service.exists():
        config = installed_config(service, home_dir(ctx))
        if config != deployment.config_path:
            raise ControlError(
                'unit_conflict',
                f'unit {service.name} belongs to {config}, not {deployment.config_path}',
                fix='keep one deployment per unit name and remove the foreign unit',
                exit_code=2)
    if timer.exists() and not service.exists():
        raise ControlError(
            'unit_conflict',
            f'timer {timer.name} exists without a service owned by this deployment',
            fix='inspect the unit ownership manually; /orbi never adopts unknown units',
            exit_code=2)


def ensure_staging_path(ctx, deploy_home, pin):
    checked_path(deploy_home, 'staging path')
    if not deploy_home.exists():
        return 'absent'
    if not deploy_home.is_dir():
        raise ControlError('unknown_target', f'staging path {deploy_home} is not a directory',
                           fix='remove or relocate the unrelated file', exit_code=2)
    if not any(deploy_home.iterdir()):
        return 'empty'
    origin = ctx.run(['git', '-C', str(deploy_home), 'config', '--get', 'remote.origin.url'],
                     allow_failure=True)
    if origin.returncode != 0 or parse_github_remote(origin.stdout) != OFFICIAL_REPO:
        raise ControlError(
            'unknown_target',
            f'{deploy_home} exists with unknown files or a non-official origin',
            fix='choose a new deployment path; /orbi never adopts an unknown directory',
            exit_code=2)
    head = ctx.run(['git', '-C', str(deploy_home), 'rev-parse', 'HEAD'], allow_failure=True)
    if head.returncode != 0 or head.stdout.strip() != pin:
        raise ControlError(
            'pin_mismatch',
            f'{deploy_home} HEAD {head.stdout.strip() or "unreadable"} is not the pinned {pin}',
            fix=f'git -C {deploy_home} checkout --detach {pin}; /orbi never silently moves a pin',
            exit_code=2)
    return 'reused'


def stage_checkout(ctx, deploy_home, pin):
    state = ensure_staging_path(ctx, deploy_home, pin)
    if state == 'reused':
        return {'step': 'stage_checkout', 'status': 'reused'}
    deploy_home.parent.mkdir(parents=True, exist_ok=True)
    ctx.run(['git', 'clone', '--quiet', OFFICIAL_ORIGIN, str(deploy_home)],
            timeout=MUTATION_TIMEOUT)
    origin = ctx.run(['git', '-C', str(deploy_home), 'config', '--get', 'remote.origin.url'],
                     allow_failure=True)
    if origin.returncode != 0 or parse_github_remote(origin.stdout) != OFFICIAL_REPO:
        raise ControlError('staging_failed',
                           f'the staged checkout {deploy_home} is not the official Orbi source',
                           fix='remove the staged directory and retry', mutated=True)
    head = ctx.run(['git', '-C', str(deploy_home), 'rev-parse', 'HEAD'], allow_failure=True)
    if head.returncode != 0 or head.stdout.strip() != pin:
        ctx.run(['git', '-C', str(deploy_home), 'fetch', '--quiet', 'origin', pin],
                allow_failure=True, timeout=MUTATION_TIMEOUT)
        ctx.run(['git', '-C', str(deploy_home), 'checkout', '--quiet', '--detach', pin],
                timeout=MUTATION_TIMEOUT)
        head = ctx.run(['git', '-C', str(deploy_home), 'rev-parse', 'HEAD'],
                       allow_failure=True)
    if head.returncode != 0 or head.stdout.strip() != pin:
        raise ControlError(
            'pin_mismatch',
            f'the staged checkout is at {head.stdout.strip() or "unreadable"}, expected {pin}',
            fix=f'git -C {deploy_home} fetch origin {pin} and checkout --detach {pin}',
            mutated=True)
    return {'step': 'stage_checkout', 'status': 'staged'}


def plan_new_deployment(ctx, repo, deployments, args):
    if repo.git_transport is None:
        raise ControlError(
            'transport_unsupported', 'the repository origin is not supported SSH or HTTPS',
            fix='use a canonical GitHub checkout with a supported SSH or HTTPS origin; '
                '/orbi never rewrites remotes', exit_code=2)
    unit_name = derive_unit_name(repo.full)
    for item in deployments:
        if item.unit_name == unit_name:
            raise ControlError(
                'unit_conflict',
                f'unit name {unit_prefix(unit_name)} is already owned by {item.config_path} '
                f'for {list(item.source_repos)}',
                fix='keep one deployment per repository and do not duplicate unit ownership',
                exit_code=2)
    units = user_unit_dir(ctx)
    prefix = unit_prefix(unit_name)
    if units.is_dir():
        for name in (f'{prefix}@.service', f'{prefix}@.timer'):
            if (units / name).exists() or (units / name).is_symlink():
                raise ControlError(
                    'unit_conflict',
                    f'installed unit {name} already exists without a matching deployment config',
                    fix='inspect the unit ownership manually; /orbi never adopts unknown units',
                    exit_code=2)
    deploy_home = checked_path(data_home(ctx) / f'orbi-{unit_name}', 'staging path').resolve()
    ensure_staging_path(ctx, deploy_home, SUPPORTED_PIN)
    deployment = Deployment(
        config_path=deploy_home / 'orbi.toml',
        data={'source_repos': [repo.full], 'unit_name': unit_name,
              'engine_source_track': PIN_TRACK, 'max_concurrency': 1,
              'git_transport': repo.git_transport},
        source_repos=(repo.full,), unit_name=unit_name, deploy_home=deploy_home,
        repo_dir=repo.path, pin=PIN_TRACK, max_concurrency=1)
    validate_deployment_paths(deployment)
    select_harness(ctx, deployment, args.harness, new=True)
    if args.setup_pair:
        provider, metadata = new_codex_selection(ctx, deployment, args.setup_pair)
    elif args.pi_providers is not None:
        selection = dataclasses.replace(deployment, data={
            **deployment.data, 'pi_providers': str(checked_path(args.pi_providers, 'provider file')),
            'pi_provider': args.pi_provider, 'pi_model': args.pi_model})
        guard_provider_selection(ctx, deployment, selection, allow_metered=args.allow_metered)
        provider = require_provider(selection)
        provider['thinking'] = args.pi_thinking
        metadata = load_provider_metadata(selection)
    else:
        source, evidence, metadata = find_provider_source(ctx, deployments)
        provider = dict(evidence)
        provider['thinking'] = source.data.get('pi_thinking')
    # Validate credentials before staging, locking or writing the native config.
    metadata = sanitized_metadata(metadata)
    return deployment, provider, metadata


@contextlib.contextmanager
def locked(ctx, key, *, nonblocking=False):
    if fcntl is None:
        raise ControlError('unsupported_platform',
                           'serialized lifecycle mutation needs a POSIX file lock',
                           fix='run mutations on Linux', exit_code=2)
    folder = checked_path(cache_home(ctx) / 'orbi-control', 'lock directory')
    file_identity(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (hashlib.sha256(str(key).encode('utf-8')).hexdigest()[:16] + '.lock')
    checked_path(path, 'lock file')
    file_identity(path)
    handle = path.open('a+')
    failed = True
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0))
        except BlockingIOError as error:
            raise ControlError('deployment_locked', f'deployment lock busy: {key}',
                               fix='wait for the other lifecycle operation to finish') from error
        # Remove the old scheduling record under its deployment lock; never read it.
        path.with_suffix('.maintenance.json').unlink(missing_ok=True)
        yield
        failed = False
    finally:
        try:
            try:
                fcntl.flock(handle, fcntl.LOCK_UN)
            finally:
                handle.close()
        except OSError:
            # Cleanup must not replace the original lifecycle failure. Closing
            # the handle is still attempted even when explicit unlock fails.
            if not failed:
                raise


def orbi(ctx, deployment, *argv, timeout=CHECK_TIMEOUT, allow_failure=False, engine_src=None):
    """engine_src: run another engine source (a release preview) instead of the deployment's own."""
    require_harness(ctx, deployment)
    bootstrap = home_dir(ctx) / '.local/bin/orbi'
    # The engine creates unit templates with the process umask. Do not change
    # the parent mask (the installer can call this helper in-process).
    umask = 0o022 if argv[:1] in (('setup',), ('install-units',), ('sync-engine-source',)) else -1
    env = scoped_env(ctx, deployment)
    if engine_src is not None:
        env['PYTHONPATH'] = str(engine_src)
    if argv[:1] == ('doctor',):
        env.update(DIAGNOSTIC_ENV)
    return ctx.run([str(bootstrap), *argv], env=env,
                   timeout=timeout, allow_failure=allow_failure, cwd=ctx.cwd, umask=umask)


CHECK_FAILED = re.compile(r'^check_failed check=([a-z][a-z0-9_]{0,40})(?:\s|$)', re.M)


def run_orbi_check(ctx, deployment, *, engine_src=None, fix=None):
    proc = orbi(ctx, deployment, 'check', '--config', str(deployment.config_path),
                allow_failure=True, engine_src=engine_src)
    if proc.returncode != 0:
        # Name only the failed checks: they come from a fixed vocabulary. The
        # reason text can hold paths or provider detail, so keep it private.
        names = sorted({match.group(1) for match in CHECK_FAILED.finditer(
            f'{proc.stdout or ""}\n{proc.stderr or ""}')})
        failed = f' (failed: {", ".join(names)})' if names else ''
        message = (f'orbi check failed with exit {proc.returncode}{failed}; '
                   'inspect diagnostics privately')
        raise ControlError(
            'validation_failed', message,
            fix=fix or 'inspect and repair the partially prepared native config/provider metadata; '
                'rerun `/orbi setup --prepare-only` without bootstrap inputs for non-activating validation '
                '(or run orbi check --config ' + str(deployment.config_path) + '); '
                'use `/orbi status` to inspect scheduler state; upstream setup/install-units '
                'are activating and are not preparation repairs', mutated=engine_src is None)
    return {'step': 'validate', 'status': 'ok'}


def systemctl_show(ctx, unit, prop):
    if prop == 'FragmentPath':
        argv = ['systemctl', '--user', 'show', unit, '-p', 'FragmentPath', '--value']
    else:
        argv = ['systemctl', '--user', 'show', '-p', prop, '--value', unit]
    return ctx.run(argv, allow_failure=True)


def systemctl_state(ctx, unit):
    try:
        proc = systemctl_show(ctx, unit, 'ActiveState')
    except ControlError:
        return 'unavailable'
    if proc.returncode != 0:
        return 'unavailable'
    return proc.stdout.strip() or 'unknown'


def timer_enabled(ctx, unit):
    proc = ctx.run(['systemctl', '--user', 'is-enabled', unit], allow_failure=True)
    state = proc.stdout.strip()
    # systemctl(1)'s is-enabled table: runtime enablement is still enablement;
    # failed/unknown evidence must never be interpreted as disabled scheduling.
    if proc.returncode == 0:
        if state in {'enabled', 'enabled-runtime', 'alias'}:
            return True
        if state in {'static', 'indirect', 'generated', 'transient'}:
            return False
    elif proc.returncode > 0 and state in {'disabled', 'masked', 'masked-runtime',
                                          'linked', 'linked-runtime'}:
        return False
    raise ControlError('scheduler_unavailable', 'timer enablement could not be verified',
                       fix='restore readable systemctl --user is-enabled evidence before preparation',
                       evidence={'scheduler': {'state': 'unavailable',
                                               'reason': 'timer enablement could not be verified'}})


def scheduler_inventory(deployment, *, scan_last=MAX_INSTANCES):
    """The scan describes local evidence, not total deployment capacity/activity."""
    return {'scope': 'local-target-prefix', 'scan_first': 1, 'scan_last': scan_last,
            'outside_scan': 'unobserved', 'configured_slots': deployment.max_concurrency,
            'configured_slots_covered': deployment.max_concurrency <= scan_last,
            'counts': {name: {'state': 'unavailable', 'value': None}
                       for name in ('enabled_timers', 'active_timers', 'running_services')}}


def unavailable_scheduler(deployment, reason, *, scan_last=MAX_INSTANCES):
    return {'state': 'unavailable', 'reason': reason, 'timers': {}, 'services': {},
            'inventory': scheduler_inventory(deployment, scan_last=scan_last)}


def fragment_kind(fragment, unit):
    if not fragment:
        return 'absent'
    path = Path(fragment)
    try:
        path.read_text()
    except (OSError, UnicodeError):
        return 'unknown'
    if path.name == unit:
        return 'instance'
    if path.name == re.sub(r'@\d+\.', '@.', unit):
        return 'template'
    return 'unknown'


def scheduler_snapshot(ctx, deployment, *, indices=None, scan_last=MAX_INSTANCES):
    timers, services = {}, {}
    inventory = scheduler_inventory(deployment, scan_last=scan_last)
    ownership_complete = True
    for index in (indices if indices is not None else range(1, scan_last + 1)):
        timer = f'{deployment.prefix}@{index}.timer'
        service = f'{deployment.prefix}@{index}.service'
        fragment = systemctl_show(ctx, timer, 'FragmentPath')
        if fragment.returncode != 0:
            return unavailable_scheduler(deployment, 'the systemd user session is not readable',
                                         scan_last=scan_last)
        timer_fragment = fragment.stdout.strip()
        installed = bool(timer_fragment)
        service_fragment = systemctl_show(ctx, service, 'FragmentPath')
        if service_fragment.returncode != 0:
            return unavailable_scheduler(deployment, 'loaded service ownership could not be verified',
                                         scan_last=scan_last)
        service_path = service_fragment.stdout.strip()
        owned = False
        if service_path:
            owned = installed_config(Path(service_path), home_dir(ctx)) == deployment.config_path
            # Legacy owned remains unchanged. Ambiguous/foreign fragments cannot
            # support numeric target counts, even if the first binding matches.
            if not owned or len(re.findall(r'\bORBI_CONFIG=', Path(service_path).read_text())) != 1:
                ownership_complete = False
        if installed and not owned:
            ownership_complete = False
        state = systemctl_state(ctx, service)
        services[service] = {'state': state, 'owned': owned,
                             'installed': bool(service_path),
                             'configured': index <= deployment.max_concurrency,
                             'fragment_kind': fragment_kind(service_path, service)}
        if installed:
            try:
                enabled = timer_enabled(ctx, timer)
            except ControlError as exc:
                exc.evidence['scheduler'] = unavailable_scheduler(deployment, exc.message,
                                                                  scan_last=scan_last)
                raise
            timers[timer] = {'installed': True, 'owned': owned, 'enabled': enabled,
                             'active': systemctl_state(ctx, timer),
                             'configured': index <= deployment.max_concurrency,
                             'fragment_kind': fragment_kind(timer_fragment, timer)}
    known_states = DRAIN_STATES | INACTIVE_STATES
    values = dict.fromkeys(inventory['counts'])
    if ownership_complete:
        timer_fragments_known = all(item['fragment_kind'] != 'unknown' for item in timers.values())
        if timer_fragments_known:
            values['enabled_timers'] = sum(item['enabled'] for item in timers.values())
            if all(item['active'] in known_states for item in timers.values()):
                values['active_timers'] = sum(item['active'] == 'active' for item in timers.values())
        if all(item['fragment_kind'] != 'unknown'
               and (not item['installed'] or item['state'] in known_states)
               for item in services.values()):
            values['running_services'] = sum(item['installed'] and item['owned']
                                             and item['state'] in ACTIVE_STATES
                                             for item in services.values())
    inventory['counts'] = {name: {'state': 'ok' if value is not None else 'unavailable',
                                 'value': value} for name, value in values.items()}
    if any(item['state'] not in known_states for item in services.values()):
        return {'state': 'unavailable', 'reason': 'some service states could not be verified',
                'timers': timers, 'services': services, 'inventory': inventory}
    return {'state': 'ok', 'timers': timers, 'services': services, 'inventory': inventory}


def safe_scheduler_snapshot(ctx, deployment, *, known_indices=None):
    scan_last = max(MAX_INSTANCES, deployment.max_concurrency)
    try:
        if known_indices is not None:
            # A timer can fire during queue lookup. Refresh the full start inventory,
            # including pending jobs and any instances outside the usual status scan.
            return update_observation(ctx, deployment, known_indices=known_indices)
        return scheduler_snapshot(ctx, deployment, scan_last=scan_last)
    except (ControlError, OSError, UnicodeError, subprocess.SubprocessError):
        return unavailable_scheduler(deployment, 'scheduler evidence could not be read',
                                     scan_last=scan_last)


def deployment_state(snapshot):
    if snapshot.get('state') != 'ok':
        return 'unavailable'
    states = [item['state'] for item in snapshot['services'].values()]
    if any(state not in DRAIN_STATES | INACTIVE_STATES for state in states):
        return 'unavailable'
    if 'active' in states:
        return 'running'
    if any(state in {'activating', 'reloading'} for state in states):
        return 'transitional'
    if any(state in DRAIN_STATES for state in states):
        return 'draining'
    if any(item['owned'] and (item['enabled'] or item['active'] == 'active')
           for item in snapshot['timers'].values()):
        return 'prepared'
    return 'stopped'


# Batch native dependency evidence rather than one detail/LLM call per issue.
QUEUE_PAGE_LIMIT = 3
QUEUE_DETAIL_LIMIT = 10
QUEUE_QUERY = '''query($owner:String!, $name:String!, $cursor:String) {
  repository(owner:$owner, name:$name) {
    issues(first:100, after:$cursor, states:OPEN,
           orderBy:{field:CREATED_AT,direction:ASC}) {
      nodes {
        __typename number title url state milestone { title }
        labels(first:100) { nodes { name } pageInfo { hasNextPage } }
        assignees(first:10) { nodes { login } pageInfo { hasNextPage } }
        blockedBy(first:20) {
          nodes { number title url state } pageInfo { hasNextPage }
        }
      }
      pageInfo { hasNextPage endCursor }
    }
  }
}'''


def github_read(ctx, argv):
    """Read JSON without leaking child output (including GraphQL error text)."""
    try:
        # Repository identity and native explain are both bound to github.com.
        proc = ctx.run(['gh', *argv], env={**ctx.env, 'GH_HOST': 'github.com'}, allow_failure=True)
        value = json.loads(proc.stdout)
        # gh exits nonzero for GraphQL errors even when data is partially usable.
        # Let the queue validator retain valid rows and disclose the errors.
        if proc.returncode and not (argv[:2] == ['api', 'graphql']
                                    and isinstance(value, dict) and value.get('errors')):
            return None
        return value
    except (ControlError, OSError, ValueError):
        return None


def read_repository_policy(ctx, repo, relative):
    path = f'{repo}/{relative}'
    fix = 'check gh auth status, repository access, GitHub API limits and connectivity'
    try:
        proc = ctx.run(['gh', 'api', '-H', 'Accept: application/vnd.github.raw+json',
                        f'repos/{repo}/contents/{relative}'],
                       env={**ctx.env, 'GH_HOST': 'github.com'}, allow_failure=True)
    except ControlError as exc:
        raise ControlError('repository_policy_unavailable', f'cannot read {path}: {exc.message}',
                           fix=exc.fix) from exc
    except (OSError, UnicodeError) as exc:
        raise ControlError('repository_policy_unavailable', f'cannot read {path}', fix=fix) from exc
    if proc.returncode:
        # gh puts the HTTP status at the end of its error line. Do not echo child output.
        status = re.search(r'\(HTTP (\d{3})\)\s*$', proc.stderr)
        if status and status[1] == '404':
            return None
        detail = f'HTTP {status[1]}' if status else f'gh exit {proc.returncode}'
        raise ControlError('repository_policy_unavailable', f'cannot read {path} ({detail})', fix=fix)
    return proc.stdout


def repository_policy(ctx, repo, target=None):
    host = target.data if target else None
    if host and isinstance(entries := host.get('repositories'), list):
        # The registry supplies the host fallback for this repository's branch.
        # The repository policy file still wins, and the shared resolver owns
        # validation of the file and the registry's policy path.
        entry = next((row for row in entries if isinstance(row, dict) and row.get('github') == repo), {})
        if 'base_branch' in entry:
            host = {**host, 'base_branch': entry['base_branch']}
    try:
        return orbi_policy.resolve(repo, lambda path: read_repository_policy(ctx, repo, path), host)
    except ValueError as exc:
        raise ControlError('repository_policy_invalid', f'{repo}: invalid TOML or policy: {exc}',
                           fix='fix the repository policy and rerun status') from exc


def pending_classification(issue, dispatch_label, milestone=None):
    labels = {node['name'] for node in issue['labels']['nodes']}
    owners = [node['login'] for node in issue['assignees']['nodes']]
    deps = [node for node in issue['blockedBy']['nodes'] if node['state'] == 'OPEN']
    incomplete = any(issue[field]['pageInfo']['hasNextPage']
                     for field in ('labels', 'assignees', 'blockedBy'))
    item = {key: issue[key] for key in ('number', 'title', 'url')}
    item.update(labels=sorted(labels), owners=owners, prerequisites=deps)
    conflict = dispatch_label in labels and labels & (orbi_policy.HOLDS | orbi_policy.TERMINAL | orbi_policy.ACTIVE)
    if 'owner-task' in labels:
        group, reason, action = ('human_owned', 'owner-task requires a human', 'Leave this task with its owner.')
    elif 'ai-merged' in labels:
        group, reason, action = ('delivered', 'ai-merged reported', 'Verify the merged PR and acceptance evidence.')
    elif 'ai-blocked' in labels:
        group, reason, action = ('actionable_blocker', 'ai-blocked; recovery diagnosis required',
                                'Use /unblock deliberately with the existing owner; preserve retained work, '
                                'inspect the blocker before any retry; do not blindly requeue.')
    elif labels & orbi_policy.ACTIVE or owners:
        group, reason, action = ('active_owned', 'ownership/active label or assignee; worker activity unverified',
                                'Consult the existing owner and linked PR/checks; do not start a competing attempt.')
    elif 'ai-epic' in labels:
        group, reason, action = ('epic', 'ai-epic coordination; not executable',
                                'Inspect child issue outcomes with the planning owner; do not dispatch the epic.')
    elif labels & orbi_policy.HOLDS:
        group, reason, action = ('planning_paused', 'planning/paused label; not dispatchable',
                                'Next required input is unknown from status evidence; consult the issue and '
                                'planning owner for the recorded decision or pause gate.')
    elif deps:
        group, reason, action = ('native_dependency', 'open native blockedBy prerequisite',
                                'Follow the linked prerequisites to verified completion; issue ordering is not a dependency.')
    elif milestone and (issue.get('milestone') or {}).get('title') != milestone:
        group, reason, action = ('outside_milestone', f'outside active milestone {milestone}',
                                'Check the milestone with the planning owner.')
    elif labels & orbi_policy.SPECIAL:
        group, reason, action = ('special_delivery', 'special Orbi delivery type', 'Inspect the Orbi delivery route.')
    elif dispatch_label is not None and dispatch_label in labels and not incomplete:
        group, reason, action = ('ready', f'{dispatch_label} with no observed ownership, hold or open native prerequisite',
                                'Ready is not pickup: inspect scheduler/owner evidence and existing pauses; '
                                'only separately authorized /orbi start may activate scheduling.')
    else:
        group, reason, action = ('unknown', 'readiness not evidenced or nested evidence incomplete',
                                'Inspect the issue with its owner; resolve missing readiness/dependency evidence without guessing.')
    if conflict:
        item['conflicting_labels'] = sorted(conflict | {dispatch_label})
        action = 'Conflicting dispatch labels. Reconcile with the owner before claiming. ' + action
    item.update(reason=reason, next_action=action)
    return group, item, incomplete


def ready_rank(item):
    # Orbi's ordinary fresh-claim scans. Keep GitHub's CREATED_AT ASC within each.
    for rank, label in enumerate(orbi_policy.READY_PRIORITIES):
        if label in item['labels']:
            return rank
    return len(orbi_policy.READY_PRIORITIES)


def next_ready(queue, held=(), *, observations=None):
    if not queue['coverage']['readiness_complete']:
        return {'state': 'unknown', 'reason': 'queue policy or issue coverage incomplete'}
    for item in queue['pending']['ready']:
        number = item['number']
        if number in held:
            continue
        if observations is not None:
            decision = observations.get(number)
            if decision is None or decision['state'] == 'unknown':
                return {'state': 'unknown', 'blocked_at': number, 'source': 'native_explain',
                        'reason': decision['reason'] if decision else 'native explain budget exhausted'}
            if decision['state'] != 'claimable':
                continue
        priority = (*orbi_policy.READY_PRIORITIES, 'normal')[ready_rank(item)]
        return {'state': 'candidate', 'priority': priority,
                'issue': {key: item[key] for key in ('number', 'title', 'url')},
                **({'source': 'native_explain', 'reason': 'fresh claimable within Kit queue policy'}
                   if observations is not None else {})}
    return {'state': 'none'}


def queue_evidence(ctx, repo, target=None, *, observation=None):
    milestone = None
    policy_failure = None
    try:
        policy = repository_policy(ctx, repo.full, target)
        if observation is not None:
            check_effective_policy(target, policy, observation)
        dispatch_label, milestone = policy['dispatch_label'], policy['active_milestone']
    except ControlError as exc:
        policy_failure, dispatch_label = exc, None
    issues, gaps, cursor, seen_cursors = {}, [], None, set()
    pages = 0
    listing_complete = False
    for _ in range(QUEUE_PAGE_LIMIT):
        # `-f` sends a raw string: `-F` would turn a repository named `2048` or
        # `true` into a JSON number or boolean and fail the String! variable.
        argv = ['api', 'graphql', '-f', 'query=' + QUEUE_QUERY,
                '-f', 'owner=' + repo.owner, '-f', 'name=' + repo.name]
        if cursor:
            argv += ['-f', 'cursor=' + cursor]
        value = github_read(ctx, argv)
        try:
            if isinstance(value, dict) and value.get('errors'):
                gaps.append('GitHub reported GraphQL errors; coverage incomplete')
            connection = value['data']['repository']['issues']
            nodes, info = connection['nodes'], connection['pageInfo']
            if not isinstance(nodes, list) or not isinstance(info['hasNextPage'], bool):
                raise ValueError
            for issue in nodes:
                if issue.get('__typename') != 'Issue' or issue.get('state') != 'OPEN':
                    continue  # Never count PR records or closed issues as pending.
                # Validate the contract before retaining a row as evidence.
                if not isinstance(issue['number'], int):
                    raise ValueError
                pending_classification(issue, dispatch_label, milestone)
                issues[issue['number']] = issue
            pages += 1
            if not info['hasNextPage']:
                listing_complete = True
                break
            cursor = info['endCursor']
            if not cursor or cursor in seen_cursors:
                gaps.append('issue pagination cursor missing or repeated')
                break
            seen_cursors.add(cursor)
        except (KeyError, TypeError, ValueError, AttributeError):
            gaps.append('GitHub issue read failed or returned incomplete/unreadable data')
            break
    if not listing_complete and not gaps:
        gaps.append('issue page limit reached; more open issues may exist')
    if policy_failure:
        gaps.append(policy_failure.message)

    groups = {name: [] for name in ('actionable_blocker', 'active_owned', 'native_dependency',
                                   'planning_paused', 'epic', 'human_owned', 'delivered',
                                   'outside_milestone', 'special_delivery', 'ready', 'unknown')}
    details_left, pr_cache = QUEUE_DETAIL_LIMIT, {}
    # Prioritize blockers for the bounded detail budget, retaining list order within groups.
    classified = [pending_classification(issue, dispatch_label, milestone) for issue in issues.values()]
    # Comment/PR detail gaps affect recovery advice, not the fresh-issue ranking.
    readiness_complete = listing_complete and not gaps and not any(row[2] for row in classified)
    classified.sort(key=lambda row: list(groups).index(row[0]))
    for group, item, incomplete in classified:
        groups[group].append(item)
        if incomplete:
            gaps.append(f"#{item['number']} nested label/owner/dependency coverage incomplete")
        if group not in {'actionable_blocker', 'active_owned'}:
            continue
        comments, comments_complete = [], False
        for page in range(1, QUEUE_PAGE_LIMIT + 1):
            if not details_left:
                break
            details_left -= 1
            value = github_read(ctx, ['api', '--method', 'GET',
                f'repos/{repo.full}/issues/{item["number"]}/comments?per_page=100&page={page}'])
            if not isinstance(value, list) or any(not isinstance(row, dict) or
                                                     not isinstance(row.get('body'), str)
                                                     for row in value):
                break
            comments.extend(value)
            if len(value) < 100:
                comments_complete = True
                break
        item['detail_coverage'] = 'complete' if comments_complete else 'partial'
        if not comments_complete:
            gaps.append(f"#{item['number']} comment detail unavailable or capped")
        pr_numbers = set()
        retry_unsafe, branch_changed = False, False
        for comment in comments:
            body = comment['body']
            # Only structured failure receipts establish retry safety; never infer safe retry.
            if group == 'actionable_blocker':
                for match in re.finditer(r'<!-- orbi:failure:v1 (\{.*?\}) -->', body):
                    try:
                        failure = json.loads(match.group(1))
                    except ValueError:
                        continue
                    if failure.get('retry_safe') is False:
                        retry_unsafe = True
                        if re.search(r'(?:branch|remote).{0,120}(?:chang|conflict)', body, re.I):
                            branch_changed = True
            # GitHub owner and repository names ignore letter case.
            pr_numbers.update(int(number) for number in re.findall(
                rf'https://github\.com/{re.escape(repo.full)}/pull/(\d+)\b', body, re.I))
        # A later terse duplicate receipt must not erase the concrete diagnosis.
        if retry_unsafe:
            item['retry_safe'] = False
            item['reason'] = 'ai-blocked; failure receipt forbids blind retry (retry_safe=false)'
            item['next_action'] = ('Use /unblock deliberately with the existing owner; '
                'inspect the failure and retained work before any retry; '
                'retry_safe=false forbids blind retry or requeue.')
            if branch_changed:
                item['reason'] += '; reported branch change/conflict'
                item['next_action'] = ('Use /unblock deliberately: compare the current remote head '
                    'and retained work with the existing owner before any retry; '
                    'retry_safe=false forbids blind retry or requeue. Preserve both candidates.')
        item['pull_request_scope'] = 'observed comment links only; unlinked PRs unknown'
        item['pull_requests'] = []
        for number in sorted(pr_numbers):
            if number not in pr_cache:
                if not details_left:
                    gaps.append(f'PR #{number} detail budget exhausted')
                    continue
                details_left -= 1
                pr_cache[number] = github_read(ctx, ['pr', 'view', str(number), '--repo', repo.full,
                    '--json', 'number,url,state,headRefName,headRefOid'])
            value = pr_cache[number]
            if not isinstance(value, dict) or value.get('state') not in {'OPEN', 'CLOSED', 'MERGED'}:
                gaps.append(f'PR #{number} state unavailable')
                item['pull_requests'].append({'number': number,
                    'url': f'https://github.com/{repo.full}/pull/{number}', 'state': 'unavailable'})
                continue
            item['pull_requests'].append({key: value.get(key) for key in
                                         ('number', 'url', 'state', 'headRefName', 'headRefOid')})
            item['pull_requests'][-1]['meaning'] = (
                'open PR, not successful delivery' if value['state'] == 'OPEN' else
                'merged PR; issue acceptance/live qualification not established by status' if value['state'] == 'MERGED' else
                'closed PR, not evidence of successful delivery')

    coverage = {'complete': listing_complete and not gaps, 'listing_complete': listing_complete,
                'readiness_complete': readiness_complete,
                'pages_read': pages, 'page_limit': QUEUE_PAGE_LIMIT, 'page_size': 100,
                'detail_limit': QUEUE_DETAIL_LIMIT, 'details_read': QUEUE_DETAIL_LIMIT - details_left,
                'gaps': gaps}
    result = {'state': 'ok' if coverage['complete'] else 'partial' if issues else 'unavailable',
              'coverage': coverage, 'classification_source': 'github',
              'next_action': ('Inspect the evidenced next actions; zero ready does not mean zero pending. '
                              'Status authorizes no recovery or scheduler writes.' if coverage['complete'] else
                              'Restore GitHub auth/read access or inspect the disclosed coverage limits; '
                              'rerun read-only status. Counts are observed lower bounds, not an empty repository.')}
    if issues or listing_complete:
        if not policy_failure:
            groups['ready'].sort(key=ready_rank)
            result['ready'] = [f"#{item['number']} {item['title']}" for item in groups['ready']]
        result.update(pending_count=len(issues), pending=groups)
    if policy_failure:
        result['next_action'] = f'Queue label unknown; {policy_failure.fix}. Status authorizes no writes.'
        if listing_complete:
            result['state'] = 'partial'
    if gaps:
        result['reason'] = '; '.join(gaps)
    result['next_ready'] = next_ready(result)
    return result

# Orbi v0.7.91 public doctor verdict: fixed order, one occurrence per list.
DOCTOR_FAILED_CHECKS = ('engine_source', 'deploy_home', 'transport', 'unit_drift',
                        'unmanaged_units', 'source_pool', 'model_provider', 'cli_source',
                        'merge_gate', 'timer')
DOCTOR_VERDICT = re.compile(
    r'doctor=(?:ok|attention failed=([a-z_,]+))(?: unknown=(merge_gate))?')


def doctor_evidence(ctx, deployment):
    unavailable = {'state': 'unavailable', 'verdict': 'unavailable'}
    try:
        state, _ = bootstrap_evidence(ctx, deployment)
        if state != 'compatible':
            return {**unavailable, 'reason': f'bootstrap is {state}'}
        proc = orbi(ctx, deployment, 'doctor', '--config', str(deployment.config_path),
                    timeout=120, allow_failure=True)
    except ControlError as exc:
        return {**unavailable, 'reason': exc.code}
    except (OSError, UnicodeError) as exc:
        return {**unavailable, 'reason': type(exc).__name__}
    evidence = doctor_verdict(proc)
    if proc.returncode and evidence['verdict'] == 'legacy':
        # The terminal exception explains an interrupted probe, never a check result.
        last_error = proc.stderr.removesuffix('\n').rpartition('\n')[2]
        if last_error.startswith('orbi.gh_rate_limit.GitHubRateLimited:'):
            return {**unavailable, 'reason': 'GitHub API rate limit exceeded'}
    return evidence


def doctor_verdict(proc):
    evidence = {'state': 'ok' if proc.returncode == 0 else 'failed', 'verdict': 'unavailable'}
    # Never infer details from check lines, journal text or stderr.
    line = proc.stdout.removesuffix('\n').rpartition('\n')[2]
    if not line.lstrip().startswith('doctor='):
        return {**evidence, 'verdict': 'legacy'}
    match = DOCTOR_VERDICT.fullmatch(line)
    if not match or proc.returncode != (3 if match[1] else 0):
        return evidence
    failed = match[1].split(',') if match[1] else []
    if failed != [name for name in DOCTOR_FAILED_CHECKS if name in failed]:
        return evidence
    return {**evidence, 'verdict': 'available', 'failed': failed,
            'unknown': ['merge_gate'] if match[2] else []}


def bounded_bytes(path, limit=65536):
    """Read regular metadata, never sessions/env/journals, with a hard byte limit."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError('metadata is not a regular file')
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError('metadata exceeds read limit')
    return raw


def bounded_text(path, limit=65536):
    return bounded_bytes(path, limit).decode('utf-8')


LIFECYCLE_LIMIT = 200


def lifecycle_lines(path):
    try:
        return bounded_text(checked_path(path, 'lifecycle log'), limit=1024 * 1024).splitlines()
    except FileNotFoundError:
        return []


# Actions that turn scheduling on or off. `prune`, `set` and the non-activating helper
# `setup` keep scheduling as it is (public `/orbi setup` is recorded as `start`), so
# their records must not hide an earlier `stop` or `pause` from the installer refresh.
SCHEDULING_ACTIONS = frozenset({'start', 'update', 'stop', 'pause', 'resume'})


def last_lifecycle(target, actions=None):
    """Newest valid lifecycle record, or the newest whose action is in `actions`."""
    fields = ('timestamp', 'action', 'user', 'result')
    try:
        lines = lifecycle_lines(target.deploy_home / 'lifecycle.log')
        for line in reversed(lines if actions else lines[-1:]):
            try:
                entry = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not (isinstance(entry, dict) and all(isinstance(entry.get(key), str) for key in fields)
                    and isinstance(entry.get('argv'), list)
                    and all(isinstance(flag, str) for flag in entry['argv'])):
                continue
            # A failed scheduling-only request is audit evidence, not a change of intent.
            if actions and ((entry['action'] == 'pause' and entry['result'] != 'paused')
                            or (entry['action'] == 'resume' and entry['result'] != 'resumed')):
                continue
            if actions is None or entry['action'] in actions:
                return {key: entry[key] for key in (*fields, 'argv')}
    except (ControlError, OSError, ValueError, RecursionError):
        pass  # Missing or unreadable audit evidence must not break status.
    return None


def record_lifecycle(ctx, home, args, result):
    if home is None:
        return
    try:
        import pwd

        path = home / 'lifecycle.log'
        # Serialize appends across processes without leaving an extra lock file.
        # The directory must already exist; never create one just to log a failure.
        directory = os.open(checked_path(home, 'deploy home'), os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
        try:
            # Audit contention must not hang an already-completed command.
            for attempt in range(20):
                try:
                    fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if attempt == 19:
                        raise
                    time.sleep(0.05)
            # Record option names, not user-supplied paths, identifiers or values.
            argv = [args.action, *(['all'] if args.scope == 'all' else []), *(flag for flag in ACTIONS[args.action]['applies']
                                   if getattr(args, flag[2:].replace('-', '_'), None))]
            entry = {'timestamp': datetime.now(timezone.utc).isoformat(), 'action': args.action,
                     'argv': argv, 'user': pwd.getpwuid(os.getuid()).pw_name, 'result': result}
            lines = lifecycle_lines(path)[1 - LIFECYCLE_LIMIT:] + [json.dumps(entry)]
            atomic_publish(path, '\n'.join(lines) + '\n')
        finally:
            os.close(directory)
    except (ControlError, OSError, ValueError, KeyError):
        with contextlib.suppress(OSError):
            ctx.err.write('warning=lifecycle_log_unavailable fix=inspect deploy-home log access and contention\n')


def engine_summary(ctx, target, source, *, include_bootstrap=True):
    """Deployment-bound package metadata is not the bootstrap CLI's version."""
    result = {'state': 'unknown', 'version': None, 'revision': source.get('head'),
              'provenance': str(target.deploy_home / 'pyproject.toml'),
              'selected_source': source,
              'reason': 'deployment package/revision metadata is not verified'}
    try:
        manifest = bounded_text(target.deploy_home / 'pyproject.toml')
        project = tomllib.loads(manifest)['project']
        # Status can execute reviewed source after this check. Verify the real
        # pinned tree, not a local replacement, without changing version-only probes.
        env = {**ctx.env, 'GIT_NO_REPLACE_OBJECTS': '1'} if include_bootstrap else ctx.env
        committed = ctx.run(['git', '-C', str(target.deploy_home), 'show',
                             'HEAD:pyproject.toml'], env=env, allow_failure=True)
        # git diff's default autoRefreshIndex may otherwise write stat data.
        clean = ctx.run(['git', '-C', str(target.deploy_home), 'diff', '--quiet',
                         'HEAD', '--', 'pyproject.toml', 'src/orbi'],
                        env={**env, 'GIT_OPTIONAL_LOCKS': '0'}, allow_failure=True)
        if (source['state'] == 'verified' and clean.returncode == 0 and committed.returncode == 0
                and committed.stdout == manifest and project.get('name') in {'orbi', 'orbi-cli'}
                and isinstance(project.get('version'), str)
                and re.fullmatch(r'\d+\.\d+\.\d+(?:[a-zA-Z0-9.+-]*)', project['version'])):
            result.update(state='verified', version=project['version'])
            result.pop('reason')
    except (OSError, UnicodeError, ValueError, KeyError, TypeError, ControlError):
        pass
    if not include_bootstrap:
        return result
    path = home_dir(ctx) / '.local/bin/orbi'
    cli = {'state': 'unavailable', 'path': str(path), 'version': None,
           'provenance': 'bootstrap --version (not deployment release proof)'}
    try:
        proc = ctx.run([str(path), '--version'], env={**ctx.env, **DIAGNOSTIC_ENV},
                       allow_failure=True)
        match = re.fullmatch(r'orbi (\d+\.\d+\.\d+[a-zA-Z0-9.+-]*)\s*', proc.stdout)
        if proc.returncode == 0 and match:
            cli.update(state='unverified', version=match[1])
    except (ControlError, OSError, UnicodeError):
        pass
    cli['comparison'] = ('unknown' if not result['version'] or not cli['version'] else
                         'match' if cli['version'] == result['version'] else 'mismatch')
    result['bootstrap_cli'] = cli
    return result


def unique_json_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('duplicate JSON keys')
    return obj


def reject_json_constant(_value):
    raise ValueError('non-JSON constant')


def setting_text(value):
    return isinstance(value, str) and 0 < len(value) <= 255 and value.isprintable() and bool(value.strip())


def branch_value(value):
    # Check a literal branch name, without introducing another Git subprocess.
    return (setting_text(value) and not value.startswith(('-', '/')) and not value.endswith('.')
            and value != '@' and '..' not in value and '@{' not in value
            and not any(c in value for c in ' ~^:?*[\\')
            and all(part and not part.startswith('.') and not part.endswith('.lock') for part in value.split('/')))


def config_observation(proc, target, repo, version, *, extended=False):
    document = json.loads(proc.stdout, object_pairs_hook=unique_json_object, parse_constant=reject_json_constant)
    if type(document['version']) is not int or document['version'] != version:
        raise ValueError('unexpected config schema')
    rows = document['repositories']
    if document['config'] != str(target.config_path) or not isinstance(rows, list) or len(rows) != 1:
        raise ValueError('wrong config scope')
    row = rows[0]
    if row['repo'] != repo.full:
        raise ValueError('wrong repo scope')
    policy = row['policy']
    policy_state = policy['state']
    if proc.returncode != {'file': 0, 'absent': 0, 'invalid': 3, 'read_failed': 1}[policy_state]:
        raise ValueError('config exit does not match policy state')
    sha, reason = policy['sha'], policy['reason']
    if policy_state == 'file':
        if not isinstance(sha, str) or not re.fullmatch(r'[0-9a-f]{40}', sha):
            raise ValueError('malformed policy identity')
    elif sha is not None:
        raise ValueError('unexpected policy identity')
    failed = policy_state in ('invalid', 'read_failed')
    if failed:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError('missing policy failure reason')
    elif reason is not None:
        raise ValueError('unexpected policy failure reason')
    settings = {}
    for key, default, valid in (
            ('dispatch_label', orbi_policy.DEFAULT_QUEUE,
             lambda value: setting_text(value) and value.strip().casefold() not in orbi_policy.RESERVED),
            ('active_milestone', None, lambda value: value is None or setting_text(value)),
            ('base_branch', 'main', branch_value),
            ('max_concurrency', 1, lambda value: type(value) is int and 1 <= value <= MAX_INSTANCES)):
        entry = row['keys'][key]
        value, source = entry['value'], entry['source']
        if (source not in ('default', 'host', 'repository') or not valid(value)
                or (source == 'default' and value != default)
                or (source == 'host' and key == 'dispatch_label')
                or (source == 'repository' and (policy_state != 'file' or key == 'max_concurrency'))
                or (key == 'active_milestone' and value is None and source != 'default')):
            raise ValueError('malformed effective setting')
        settings[key] = {'value': value, 'source': source}
    if extended and not failed:
        for name, entry in settings.items():
            value = entry['value']
            if isinstance(value, str):
                entry['value'] = display_policy_name(value, branch=name == 'base_branch')
        flags = ('keep_failed_worktrees', 'human_review_gate', 'auto_next_milestone', 'steering_enabled')
        ids = ('pi_provider', 'pi_model', 'pi_thinking', 'review_pi_provider', 'review_pi_model', 'review_pi_thinking')
        for key in (*flags, *ids):
            if key not in row['keys']:
                continue
            item = row['keys'][key]
            value, source = item['value'], item['source']
            if source not in ('default', 'host', 'repository') or (source == 'repository' and policy_state != 'file'):
                raise ValueError('malformed setting source')
            if key in flags:
                if type(value) is not bool:
                    raise ValueError('malformed flag')
            elif (not explain_match(value, r'[a-zA-Z0-9][a-zA-Z0-9._:+/-]{0,127}')
                  or '//' in value or ':/' in value or '..' in value or EXPLAIN_SECRET.search(value)):
                continue
            settings[key] = {'value': value, 'source': source}
    # Upstream prints settings even on failure. Those defaults are not evidence.
    return {'policy_state': policy_state} if failed else {'policy_state': policy_state, 'settings': settings}


# v0.7.91 public-contracts.mdx: closed decision reasons and their facts.
EXPLAIN_CLAIM_FACTS = {
    'closed': (), 'not_queued': ('queue',), 'in_delivery': ('label',),
    'outside_active_milestone': ('milestone', 'active'), 'held_by_live_runner': ('slot',),
    'epic_not_claimed': (), 'release_milestone_incomplete': ('milestone', 'open_issues'),
    'blocked_by': ('issues',),
}
EXPLAIN_RESUME_REASONS = {
    'held_by_live_runner': ('running', ('slot',)),
    'closed': ('not_resumable', ()),
    'no_local_run_state': ('not_resumable', ()),
    'other_executor_live': ('not_resumable', ('by', 'run')),
    **{f'scene_{name}': ('not_resumable', ()) for name in (
        'fresh_claim', 'restart_in_flight', 'resume_review', 'external_takeover', 'release',
        'content_only', 'ops', 'blocked', 'not_claimable')},
    'waiting_for_idle_runner': ('waiting', ('slot',)),
    'checks_pending': ('waiting', ()), 'scene_human_review_wait': ('waiting', ()),
    'scene_pending': ('waiting', ()),
    'no_valid_run_state': ('to_dispatch_blocked', ()), 'repo_config_invalid': ('to_dispatch_blocked', ()),
    'scene_invalid': ('to_dispatch_blocked', ('branch',)), 'terminally_retained': ('not_resumable', ()),
}
# Historical reason_code is the failure marker vocabulary, not a decision reason.
EXPLAIN_FAILURE_CODES = frozenset({
    'github_transient', 'tests_failed', 'review_budget_exhausted', 'human_decision_required',
    'credential_missing', 'provider_balance', 'provider_quota', 'base_branch_missing', 'base_branch_changed',
    'base_ci_red', 'checks_permission_missing', 'release_failed', 'no_commit_delivered', 'no_file_change',
    'attachment_unavailable', 'pr_body_fixes_missing', 'unclassified',
})
# A credential can be pasted into a name next to other word characters.
EXPLAIN_SECRET = re.compile(r'\b(?:bearer |basic )|gh[pousr]_|github_pat_|sk-|gsk_|xox[abprs]-|AIza|AKIA|eyJ[\w-]+\.', re.I)
EXPLAIN_RESUME_STATE_ORDER = ('running', 'not_resumable', 'waiting', 'to_dispatch_blocked')


def positive_issue(number):
    return type(number) is int and 1 <= number <= sys.maxsize


def explain_match(value, pattern):
    """Missing facts stay null; suppress unsafe strings instead of quoting them."""
    if value is not None and not isinstance(value, str):
        raise ValueError('malformed explain string')
    return value if value is not None and re.fullmatch(pattern, value, flags=re.ASCII) else None


def explain_account(value):
    login = explain_match(value, r'[a-zA-Z0-9][a-zA-Z0-9-]{0,99}(?:\[bot\])?')
    return login if login and not EXPLAIN_SECRET.search(login) else None


def explain_pr(value, repo):
    # Accept only the exact GitHub HTTPS pull path, no userinfo, query, fragment,
    # controls or cross-repo links. Preserve the selected repo's canonical case.
    if value is not None and not isinstance(value, str):
        raise ValueError('malformed explain PR URL')
    match = re.fullmatch(rf'https://github\.com/{re.escape(repo.full)}/pull/([1-9][0-9]{{0,18}})',
                         value or '', flags=re.IGNORECASE | re.ASCII)
    return f'https://github.com/{repo.full}/pull/{match[1]}' if match else None


def display_policy_name(value, *, branch=False):
    punctuation = ' ._-()' + ('/' if branch else '')
    if (not 0 < len(value) <= 120 or not value.strip() or EXPLAIN_SECRET.search(value)
            or not all(c.isalnum() or c in punctuation for c in value)):
        return '[redacted]'
    return value


def explain_reason(row, *, resume):
    code = row['code']
    keys = EXPLAIN_RESUME_REASONS[code][1] if resume else EXPLAIN_CLAIM_FACTS[code]
    reason = {'code': code}
    for key in keys:
        value = row[key]
        if key == 'slot':
            # A live slot above current capacity still counts in upstream.
            valid = positive_issue(value)
        elif key == 'issues':
            valid = isinstance(value, list) and value and all(positive_issue(n) for n in value)
        elif key == 'open_issues':
            valid = type(value) is int and 0 <= value <= sys.maxsize
        elif key == 'branch':
            valid = value in ('blocked', 'external_route')
        elif key == 'run':
            value, valid = explain_match(value, r'[a-f0-9]{8}'), True
        elif key == 'by':
            valid = isinstance(value, str)
            value = explain_account(value)
        else:
            valid = isinstance(value, str) or (code == 'outside_active_milestone' and key == 'milestone' and value is None)
            # Policy/label names can be arbitrary text. Only relay short, plain
            # names, never path/URL/assignment punctuation or credential forms.
            if isinstance(value, str):
                value = display_policy_name(value)
        if not valid:
            raise ValueError('malformed explain reason fact')
        reason[key] = value
    if code == 'not_queued' and 'needs_detail' in row:
        if row['needs_detail'] != 'ai-needs-detail':
            raise ValueError('malformed needs_detail label')
        reason['needs_detail'] = 'ai-needs-detail'
    return reason


def explain_attempt(row, repo):
    started = explain_match(row['started_at'], r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}'
                                               r'(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})')
    ended, reason, rounds = row['ended'], row['reason_code'], row['review_rounds']
    if (ended not in (None, 'failed', 'merged', 'requeued', 'yielded')
            or (reason is not None and not isinstance(reason, str))
            or (rounds is not None and not (type(rounds) is int and 0 <= rounds <= sys.maxsize))):
        raise ValueError('malformed explain attempt')
    return {'by': explain_account(row['by']),
            'run_id': explain_match(row['run_id'], r'[a-f0-9]{8}'), 'started_at': started,
            'ended': ended, 'reason_code': reason if reason in EXPLAIN_FAILURE_CODES else None,
            'pr_url': explain_pr(row['pr_url'], repo), 'review_rounds': rounds}


def explain_observation(proc, repo, number, version):
    document = json.loads(proc.stdout, object_pairs_hook=unique_json_object, parse_constant=reject_json_constant)
    issue = document['issue']['number']
    if (type(document['version']) is not int or document['version'] != version
            or document['repo'] != repo.full or not positive_issue(issue) or issue != number):
        raise ValueError('wrong explain scope or version')
    claim, resume = document['claim'], document['resume']
    if (claim is None) == (resume is None):
        raise ValueError('expected exactly one explain decision')
    decision = claim if resume is None else resume
    if not isinstance(decision['reasons'], list) or not isinstance(document['attempts'], list):
        raise ValueError('malformed explain lists')
    reasons = [explain_reason(row, resume=resume is not None) for row in decision['reasons']]
    if resume is None:
        if claim['claimable'] is not (not reasons):
            raise ValueError('claim decision does not match its reasons')
        claim = {'claimable': claim['claimable'], 'reasons': reasons}
    else:
        states = [EXPLAIN_RESUME_REASONS[reason['code']][0] for reason in reasons]
        state = states[0] if states else 'resumable'
        keep = resume['keep']
        if (states != sorted(states, key=EXPLAIN_RESUME_STATE_ORDER.index)
                or resume['state'] != state or type(keep['worktree']) is not bool):
            raise ValueError('inconsistent resume decision')
        resume = {'state': state, 'reasons': reasons,
                  'keep': {'worktree': keep['worktree'], 'pr_url': explain_pr(keep['pr_url'], repo)}}
    return {'repo': repo.full, 'issue': {'number': issue}, 'claim': claim, 'resume': resume,
            'attempts': [explain_attempt(row, repo) for row in document['attempts']]}


def native_observation(ctx, target, repo, command, *, issue=None, extended=False):
    """Observe one reviewed deployment contract; never pass through command output."""
    def result(state, reason=None, *, version=None, data=None):
        return {'state': state, 'version': version, 'data': data, 'reason': reason}

    if command not in NATIVE_CONTRACTS:
        return result('unsupported', 'native command is not reviewed')
    config = str(target.config_path)
    valid_issue = positive_issue(issue) if command == 'explain' else issue is None
    if (not valid_issue or target.source_repos != (repo.full,)
            or not target.config_path.is_absolute() or not config.isprintable()
            or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}', repo.full)
            or repo.full.rsplit('/', 1)[-1] in ('.', '..')):
        return result('invalid', 'unsafe native observation scope')
    if command in ('explain', 'doctor', 'check'):
        # These commands inspect the checkout and deployment. Upstream
        # defaults repo_dir to the config's parent and
        # deploy_home to repo_dir. Refuse paths that native may expand
        # differently from Kit's literal deployment selection.
        native_repo = target.repo_dir or target.config_path.parent
        native_home = target.deploy_home if 'deploy_home' in target.data else native_repo
        if (native_repo != repo.path or native_home != target.deploy_home
                or any(re.search(r'^~|\$(?:\w|\{)', target.data.get(key, ''))
                       for key in ('repo_dir', 'deploy_home'))):
            return result('invalid', f'native {command} paths do not match the selected repository and deployment')
    summary = local_deployment_summary(ctx, target)
    engine = summary['engine']
    version = NATIVE_CONTRACTS[command].get((engine['version'], engine['revision']))
    if engine['state'] != 'verified' or version is None:
        return result('unsupported', 'deployment engine contract is not verified and reviewed')
    # Upstream check executes pi_executable --version. Only the selected pi
    # launcher is covered by the deployment harness verification.
    if command == 'check' and (target.data.get('pi_executable', 'pi') != 'pi'
                               or summary['harness']['state'] != 'verified'):
        return result('unavailable', 'prerequisite probe needs a verified pi launcher')
    if summary['bootstrap'] != 'compatible':
        return result('unavailable', 'deployment bootstrap or harness unavailable')
    try:
        # All probes for one request share the verified entry point and deadline.
        key = (target.config_path, target.deploy_home, engine['version'], engine['revision'])
        if key not in ctx.native_entries:
            env = scoped_env(ctx, target)
            bootstrap = home_dir(ctx) / '.local/bin/orbi'
            if not bootstrap.is_absolute() or not str(bootstrap).isprintable():
                return result('invalid', 'unsafe native bootstrap path')
            # uv's user-local entry points resolve into the tool environment's bin
            # directory. Reuse its Python runtime, but not its script or site imports:
            # a same-version CLI outside this checkout is not release proof.
            python = bootstrap.resolve(strict=True).with_name('python')
            src = checked_path(target.deploy_home / 'src', 'engine source')
            entry = checked_path(src / 'orbi/cli.py', 'engine entry point')
            if not python.is_file() or not os.access(python, os.X_OK) or not entry.is_file():
                return result('unavailable', 'deployment source or bootstrap Python unavailable')
            if not str(python).isprintable() or not str(src).isprintable():
                return result('invalid', 'unsafe native engine path')
            # engine_summary verifies tracked changes. Also refuse extra modules
            # (including ignored ones) and index entries whose changes Git can skip.
            # Full names keep a nested directory from posing as the checkout root.
            if {'GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE'} & ctx.env.keys():
                return result('unsupported', 'Git checkout overrides prevent native engine verification')
            files = ctx.run(['git', '-C', target.deploy_home, 'ls-files', '-v', '-z', '--full-name',
                             '--stage', '--others', '--', 'src', ':(exclude,glob)src/**/__pycache__/**'],
                            native='source', allow_failure=True)
            paths = [p for p in files.stdout.split('\0')[:-1] if p not in NATIVE_PACKAGING_FILES]
            if (files.returncode or not files.stdout.endswith('\0')
                    or not all(re.fullmatch(r'H 100(?:644|755) [0-9a-f]{40} 0\tsrc/orbi/.+', path)
                               for path in paths)
                    or not any(path.endswith('\tsrc/orbi/cli.py') for path in paths)):
                return result('unsupported', 'deployment contains unverified engine source paths')
            argv = [python, '-IBS', '-Xpycache_prefix=/dev/null', '-c', NATIVE_ENTRY, src]
            probe = ctx.run([*argv, '--version'], env=env, cwd=target.deploy_home,
                            native='--version', allow_failure=True)
            if probe.returncode or probe.stdout.strip() != f"orbi {engine['version']}":
                return result('unavailable', 'scoped engine did not confirm the deployed version')
            ctx.native_entries[key] = argv, env
        argv, env = ctx.native_entries[key]
        selector = [str(issue)] if command == 'explain' else []
        # Native policy and PR reads can inherit a different host or checkout.
        env = {**env, 'GH_HOST': 'github.com', 'GH_REPO': f'github.com/{repo.full}'}
        scope = [] if version == 'text' else ['--repo', repo.full, '--json']
        proc = ctx.run([*argv, command, *selector, '--config', config, *scope],
                       env=env, cwd=target.deploy_home, native=command, allow_failure=True)
    except ControlError as exc:
        if exc.code == 'capture_limit':
            return result('invalid', 'native observation capture limit exceeded')
        if exc.code == 'command_timeout':
            return result('invalid', 'native observation deadline exceeded')
        return result('unavailable', 'native observation could not run')
    except UnicodeError:
        return result('invalid', 'native observation output is not UTF-8')
    except (OSError, ValueError):
        return result('unavailable', 'native observation could not run')
    if proc.returncode and not proc.stdout and re.search(
            rb'\b(?:GraphQL|gh): (?:API |secondary )?rate limit (?:already )?exceeded\b', proc.stderr, re.I):
        return result('unavailable', 'GitHub API rate limit exceeded')
    if command == 'doctor':
        evidence = doctor_verdict(proc)
        if evidence['verdict'] != 'available':
            return result('unavailable', 'missing or inconsistent doctor verdict')
        return evidence
    if command == 'check':
        if proc.returncode:
            known = {'python', 'platform', 'commands', 'gh', 'gh_auth', 'pi', 'config', 'systemd_session', 'launchd_session',
                     'repo_access', 'transport', 'model_provider'}
            failures = CHECK_FAILED.findall(proc.stdout + '\n' + proc.stderr.decode('utf-8', 'replace'))
            failed = sorted(known.intersection(failures))
            return {'state': 'failed', 'failed': failed} if failed else result('unavailable', 'check did not complete')
        if re.fullmatch(r'prerequisites=ok checks=[1-9][0-9]{0,3}', proc.stdout.removesuffix('\n').rpartition('\n')[2]):
            return {'state': 'ok'}
        return result('invalid', 'missing final prerequisites verdict')
    if command == 'explain':
        if proc.returncode and not proc.stdout:
            return result('unavailable', 'native explain read failed')
        try:
            if proc.returncode:
                raise ValueError('explain exit does not match its document')
            data = explain_observation(proc, repo, issue, version)
        except (ValueError, TypeError, KeyError, RecursionError):
            return result('invalid', 'native explain document failed schema or scope validation')
        return result('ok', version=version, data=data)
    if proc.returncode not in (0, 3) and not proc.stdout:
        return result('unavailable', 'native config command failed without a document')
    try:
        data = config_observation(proc, target, repo, version, extended=extended)
    except (ValueError, TypeError, KeyError, RecursionError):
        return result('invalid', 'native config document failed schema or scope validation')
    state = data['policy_state']
    if state == 'invalid':
        return result('invalid', 'native repository policy is invalid', version=version, data=data)
    if state == 'read_failed':
        return result('unavailable', 'native repository policy could not be read', version=version, data=data)
    return result('ok', version=version, data=data)


def explain_issue(ctx, target, repo, number):
    if target is None:
        return {'state': 'unavailable', 'version': None, 'data': None,
                'reason': 'no deployment config owns this repository'}
    return native_observation(ctx, target, repo, 'explain', issue=number)


def check_effective_policy(target, policy, observation):
    if (not setting_text(policy['dispatch_label']) or
            (policy['active_milestone'] is not None and not setting_text(policy['active_milestone'])) or
            (policy['base_branch'] is not None and not branch_value(policy['base_branch']))):
        raise ControlError('repository_policy_invalid', 'Kit policy has an invalid effective setting',
                           fix='fix the repository and deployment policy, then rerun status')
    data = observation['data'] or {}
    if observation['state'] == 'ok':
        settings = data['settings']
        expected = {**policy, 'base_branch': policy['base_branch'] or 'main'}
        conflicts = [key for key in ('dispatch_label', 'active_milestone', 'base_branch')
                     if settings[key]['value'] != expected[key]]
        if not conflicts:
            return
        observation.update(state='invalid', data=None, origin=None,
                           reason='native and Kit policy disagree on ' + ', '.join(conflicts))
        fix = 'reconcile the repository and deployment policy, then rerun status'
    elif data.get('policy_state') == 'read_failed':
        fix = 'check gh auth status, repository access and connectivity, then rerun status'
    elif observation['state'] == 'invalid':
        fix = ('fix the repository policy and rerun status' if data.get('policy_state') == 'invalid'
               else 'inspect the deployed config and engine contract, then rerun status')
    else:
        # Independent Kit evidence may support the legacy queue, but it says
        # nothing about whether the native policy read found a file.
        settings = {key: {'value': policy[key], 'source': 'kit_policy'}
                    for key in ('dispatch_label', 'active_milestone', 'base_branch')}
        if policy['base_branch'] is None:
            settings['base_branch'] = {'value': 'main', 'source': 'default'}
        if type(target.max_concurrency) is int and 1 <= target.max_concurrency <= MAX_INSTANCES:
            settings['max_concurrency'] = {'value': target.max_concurrency,
                                           'source': 'host' if 'max_concurrency' in target.data else 'default'}
        observation.update(origin='kit_policy', data={'settings': settings})
        return
    raise ControlError('native_config_incomplete', observation['reason'], fix=fix)


def service_binding(ctx, unit, manager='user'):
    proc = ctx.run(['systemctl', '--' + manager, 'show', unit,
                    '-p', 'ActiveState', '-p', 'MainPID', '-p', 'InvocationID',
                    '-p', 'WorkingDirectory', '-p', 'FragmentPath', '-p', 'ExecStart',
                    '-p', 'Type', '-p', 'DropInPaths', '-p', 'NeedDaemonReload'], allow_failure=True)
    if proc.returncode or len(proc.stdout) > 16384:
        return {}
    return dict(line.split('=', 1) for line in proc.stdout.splitlines() if '=' in line)


def journal_worker(ctx, unit, manager, binding):
    """Bind journal PID to MainPID or the reviewed launcher's sole direct child."""
    pid = binding['MainPID']
    if 'orbi-cap' not in binding.get('ExecStart', ''):
        return pid, None
    if manager != 'user' or binding.get('NeedDaemonReload') != 'no':
        raise ValueError('unverified orbi-cap service')
    account = FleetManager('user', ('--user',), os.getuid(), home_dir(ctx))
    dropins = [Path(path) for path in shlex.split(binding.get('DropInPaths', ''))]
    template = user_unit_dir(ctx) / (unit.partition('@')[0] + '@.service')
    clean = []
    for path in dropins:
        if path.name == CLEAN_TARGETS_OVERRIDE:
            fleet_clean_targets_override(ctx, account, path, template=template)
            clean.append(path)
    # Reject unrelated overrides that could redirect the config or lock directory.
    override, = [path for path in dropins if not benign_vendor_dropin(path)
                 and path != fleet_cap_quota_path(account, unit) and path not in clean]
    wrapper = fleet_worker_cap(ctx, account, unit, binding, override)
    child, = bounded_text(HOST_PROC / pid / 'task' / pid / 'children', 256).split()
    if not re.fullmatch(r'[1-9][0-9]*', child):
        raise ValueError('invalid orbi-cap child')
    process = HOST_PROC / child
    fields = bounded_text(process / 'stat', 4096).split()
    argv = bounded_bytes(process / 'cmdline', 4096).split(b'\0')
    if (len(fields) < 22 or fields[:2] != [child, '(orbi)'] or fields[3] != pid
            or fields[2] in {'X', 'Z'} or process.stat().st_uid != account.uid
            or argv[1:] != [os.fsencode(account.home / '.local/bin/orbi'), b'']):
        raise ValueError('unverified orbi-cap child')
    return child, (wrapper, fields[21])  # child start time detects PID reuse


def current_run(ctx, target, repos, unit, *, manager='user', worker=None):
    """Only this live service invocation can establish identity, never newest files.

    Journal's PID + InvocationID bind a run_start scene to the current owned
    process. Read lifecycle scenes separately so normal command/activity volume
    cannot evict the start binding. Recheck after both bounded reads to reject
    exit/restart races. A start scene absent from retention remains unknown.
    """
    unknown = {'state': 'active/issue unknown',
               'reason': 'current invocation/deployment/run binding is missing or conflicting',
               'next_action': 'Inspect owned service invocation and deployment logs read-only; '
                              'restore readable bindings before attributing an issue. Do not requeue or restart.'}
    configured_names = {name.lower(): name for name in repos}
    try:
        binding_args = (ctx, unit) if manager == 'user' else (ctx, unit, manager)
        binding = service_binding(*binding_args)
        invocation, pid = binding.get('InvocationID', ''), binding.get('MainPID', '')
        fragment = binding.get('FragmentPath', '')
        if (binding.get('ActiveState') != 'active' or not re.fullmatch(r'[0-9a-f]{32}', invocation)
                or not pid.isdecimal() or int(pid) <= 0
                or binding.get('WorkingDirectory') != str(target.deploy_home)
                or not fragment or installed_config(fragment, home_dir(ctx)) != target.config_path
                or len(re.findall(r'\bORBI_CONFIG=', bounded_text(fragment))) != 1):
            return unknown
        pid, child = journal_worker(ctx, unit, manager, binding)
        if worker is not None:
            # Capture before explain, but never assign an issue from a lock alone.
            started = slot_process_start(pid)
            slot = host_slot_issue(HOST_PROC / pid, pid, worker['repo_dir'], unique=True)
            # A stale unit or override invalidates journal attribution too.
            # Retain lock evidence so conflicting workers remain ambiguous.
            verified = native_worker_config(ctx, target, binding, child)
            worker.update(binding=binding, pid=pid, child=child, slot=slot,
                          started=started if slot is not None and verified else None)
            if not verified:
                return unknown

        def journal_conflict():
            if worker is not None:
                worker['journal_conflict'] = True
            return unknown

        journal = ['journalctl', '--' + manager, '-u', unit,
                   '_SYSTEMD_INVOCATION_ID=' + invocation, '-n', '100', '-o', 'json',
                   '--output-fields=MESSAGE,_PID,_SYSTEMD_INVOCATION_ID', '--no-pager']
        lifecycle = ctx.run([*journal, '--grep=^(INFO|WARNING|ERROR) '
                             r'\[([0-9a-f]{8})\] (run_start|run_end|run_failed) '],
                            allow_failure=True)
        recent = ctx.run(journal, allow_failure=True)
        if any(proc.returncode or len(proc.stdout) > 524288 for proc in (lifecycle, recent)):
            return unknown
        identity, details, ended = None, {}, False
        # journalctl --grep with -n implies --reverse; the ordinary tail is
        # chronological. Reduce lifecycle boundaries oldest first as well.
        for line in [*reversed(lifecycle.stdout.splitlines()), *recent.stdout.splitlines()]:
            if not line.strip():
                continue
            row = json.loads(line)
            if (row.get('_PID') != pid or row.get('_SYSTEMD_INVOCATION_ID') != invocation
                    or not isinstance(row.get('MESSAGE'), str) or len(row['MESSAGE']) > 8192):
                continue
            # Upstream journal.RunIdFilter + pi_activity.format_run_scene.
            match = re.fullmatch(r'(?:INFO|WARNING|ERROR) \[([0-9a-f]{8})\] '
                                 r'(run_start|activity|heartbeat|run_end|run_failed) (.*)', row['MESSAGE'])
            if not match:
                continue
            fields = {}
            for token in shlex.split(match[3]):
                if '=' in token:
                    key, value = token.split('=', 1)
                    if key in fields:  # conflicting/torn scenes are not identity
                        return journal_conflict()
                    fields[key] = value
            name, _, number = fields.get('issue', '').rpartition('#')
            repo = configured_names.get(name.lower())
            if repo is None or not re.fullmatch(r'[1-9][0-9]*', number):
                return journal_conflict()
            run = fields.get('run', match[1])
            if run != match[1]:
                return journal_conflict()
            candidate = (repo, int(number), run)
            if identity is not None and identity != candidate:
                return journal_conflict()
            if match[2] == 'run_start':
                identity = candidate
                ended = False
            elif identity is None:
                continue
            if match[2] in {'run_end', 'run_failed'}:
                ended = True
            if match[2] == 'heartbeat':
                details['heartbeat'] = heartbeat_fields(fields)
            for key, pattern in (('phase', r'[a-z_]{1,40}'),
                                 ('last_activity', r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z')):
                value = fields.get(key, '')
                if re.fullmatch(pattern, value):
                    details[key] = value
        if (identity is None or ended or service_binding(*binding_args) != binding
                or journal_worker(ctx, unit, manager, binding) != (pid, child)):
            return unknown
        repo, number, run = identity
        if child:
            details['shared_worker_limit'] = 16
        source = 'verified orbi-cap child' if child else 'MainPID'
        return {'state': 'running', 'issue': {'number': number,
                'url': f'https://github.com/{repo}/issues/{number}'},
                'run_id': run, 'provenance': f'current owned service InvocationID + {source} journal run_start',
                **details}
    except (ControlError, OSError, UnicodeError, ValueError, TypeError, AttributeError):
        return unknown


def activity_linux(ctx, target, repo, snapshot, *, workers=None):
    slots, ticks = {}, {}
    for unit, service in snapshot.get('services', {}).items():
        state = service['state']
        if not service['owned'] or not service['installed']:
            item = {'state': 'unknown', 'reason': 'no verified owned service binding'}
        elif state == 'active':
            worker = None if workers is None else workers.setdefault(unit, {'repo_dir': repo.path})
            item = current_run(ctx, target, (repo.full,), unit, worker=worker)
            if item['state'] == 'running':
                item.update(source='journal', reason='verified current journal run_start')
            if worker is not None:
                slot = worker.get('slot')
                match = slot and re.fullmatch(re.escape(repo.full) + r'#([1-9][0-9]{0,19})', slot.identity)
                worker['lock_number'] = int(match[1]) if match and positive_issue(int(match[1])) else None
                worker['journal_number'] = item.get('issue', {}).get('number')
                if (slot and slot.identity and worker['journal_number'] is not None
                        and worker['lock_number'] != worker['journal_number']):
                    worker['journal_conflict'] = True
                    item = unknown_assignment({**item, 'health': state}, 'journal and locked slot identities conflict')
        elif state in {'activating', 'reloading', 'deactivating'}:
            item = {'state': 'draining' if state == 'deactivating' else 'starting'}
        elif state in INACTIVE_STATES:
            item = {'state': 'idle'}
        else:
            item = {'state': 'unknown', 'reason': 'service state unavailable'}
        item['health'] = 'failed' if state == 'failed' else 'unknown' if state == 'unavailable' else state
        slots[unit] = item
    for timer, item in snapshot.get('timers', {}).items():
        if not item['owned']:
            continue
        try:
            proc = ctx.run(['systemctl', '--user', 'show', timer, '-p', 'LastTriggerUSec',
                            '-p', 'NextElapseUSecRealtime'], allow_failure=True)
            values = dict(line.split('=', 1) for line in proc.stdout.splitlines() if '=' in line)
            ticks[timer] = {key: value for key, value in values.items()
                            if key in {'LastTriggerUSec', 'NextElapseUSecRealtime'}
                            and len(value) <= 100} if proc.returncode == 0 else {}
        except (ControlError, OSError, ValueError):
            ticks[timer] = {}
    return {'slots': slots, 'working': working_linux(snapshot, slots), 'ticks': ticks,
            'scope': 'local-target-prefix; outside scheduler scan unobserved'}


def working_linux(snapshot, slots):
    complete = (snapshot['state'] == 'ok' and bool(slots)
                and snapshot.get('inventory', {}).get('configured_slots_covered', False)
                and all(item['state'] in {'running', 'idle'} for item in slots.values()))
    return {'state': 'ok' if complete else 'unavailable',
            'value': sum(item['state'] == 'running' for item in slots.values()) if complete else None}


def local_deployment_summary(ctx, target, *, metadata_only=False):
    """Reusable local metadata; no queue, GitHub, doctor or repo-specific probes."""
    if not metadata_only and target.config_path in ctx.status_metadata:
        return ctx.status_metadata[target.config_path]
    try:
        source = source_evidence(ctx, target)
    except (ControlError, OSError, UnicodeError):
        source = {'state': 'unavailable'}
    if metadata_only:
        return {'config': str(target.config_path),
                'engine': engine_summary(ctx, target, source, include_bootstrap=False)}
    harness = harness_evidence(ctx, target)
    usable = harness['state'] == 'verified' or (harness['management'] == 'legacy' and harness['state'] == 'unknown')
    try:
        bootstrap = bootstrap_evidence(ctx, target)[0] if usable else 'unavailable'
    except (ControlError, OSError, UnicodeError):
        bootstrap = 'unavailable'
    provider = provider_evidence(target)
    if (provider_id := target.data.get('pi_provider')) and (model := target.data.get('pi_model')):
        provider.update(provider=provider_id, model=model,
                        metered=provider_metered(ctx, target, provider_id, model) is not False)
    summary = {'config': str(target.config_path), 'deploy_home': str(target.deploy_home),
               'unit_name': target.unit_name, 'pin': target.pin, 'source': source['state'],
               'bootstrap': bootstrap,
               'provider': provider, 'slots': target.max_concurrency,
               'harness': harness, 'engine': engine_summary(ctx, target, source),
               'last_lifecycle': last_lifecycle(target)}
    ctx.status_metadata[target.config_path] = summary
    return summary


def repository_status_evidence(ctx, repo, target, *, issue=None, known_indices=None):
    observation = native_observation(ctx, target, repo, 'config')
    observation['origin'] = 'native' if observation['state'] == 'ok' else None
    # A timer can fire while GitHub answers; observe the scheduler afterwards.
    queue = queue_evidence(ctx, repo, target, observation=observation)
    # The reviewed config and explain contracts currently share the same engine gate.
    supported = observation['state'] != 'unsupported'
    workers = {} if supported else None
    if ctx.platform == 'linux':
        snapshot = safe_scheduler_snapshot(ctx, target, known_indices=known_indices)
        activity = activity_linux(ctx, target, repo, snapshot, workers=workers)
    else:
        snapshot = None
        activity = activity_darwin(ctx, target)
    views, decisions, issues_checked = {}, {}, []
    explain_limit = 3

    def observe(number):
        if number not in views:
            prior_calls = len(ctx.native_calls)
            view = views[number] = explain_issue(ctx, target, repo, number)
            if 'explain' in ctx.native_calls[prior_calls:]:
                issues_checked.append(number)
            decisions[number] = apply_explanation(repo, activity, workers or {}, number, view)
        return views[number]

    # Prefer one live lock candidate (which can fill a missing journal), then a journal candidate.
    local = list(dict.fromkeys(number for key in ('lock_number', 'journal_number')
                               for worker in (workers or {}).values() if (number := worker.get(key))))
    issue_detail = {'issue_explanation': observe(issue)} if issue is not None else {}
    if local:
        observe(local[0])

    def rank():
        return next_ready(queue, enrich_activity(activity, queue), observations=decisions if supported else None)

    # Recompute precedence after each new fact: a native observation can invalidate
    # an earlier local mapping. Never probe beyond an undecided head.
    candidate = rank()
    for _ in range(explain_limit - len(views)):
        number = candidate.get('blocked_at')
        if number is None or number in views:
            break
        observe(number)
        candidate = rank()
    queue['next_ready'] = candidate
    # Recheck at the end of observation: a service can restart while explain
    # examines a successor. A lost mapping does not erase the native hold.
    for holder in activity.get('native_holders', ()):
        if (unit := holder['unit']) is not None and not slot_binding_still_current(ctx, target, unit, workers[unit]):
            reason = 'conflicting or changed service, process, or slot evidence'
            activity['slots'][unit] = unknown_assignment(activity['slots'][unit], reason)
            holder.update(unit=None, mapping_reason=reason)
    if snapshot is not None:
        activity['working'] = working_linux(snapshot, activity['slots'])
    # Keep native decisions distinct from the journal evidence used in ranking.
    # A failed explain or a resume preview does not remove the activity assignment.
    observations = dict(decisions)
    held = enrich_activity(activity, queue)
    for number, assignment in held.items():
        observations.setdefault(number, {'state': 'held', 'source': assignment['source'],
                                         'reason': assignment['reason']})
    conflicting = {worker.get(key) for worker in (workers or {}).values() if worker.get('journal_conflict')
                   for key in ('lock_number', 'journal_number')}
    for group, items in queue.get('pending', {}).items():
        for item in items:
            number = item['number']
            if number in observations:
                observations[number]['github_group'] = group
            if group == 'actionable_blocker' and (number in held or number in conflicting
                                                  or native_reports_ownership_gap(decisions.get(number, {}))):
                item['next_action'] = 'Inspect current ownership read-only; do not release or requeue.'
    if observations:
        queue['observations'] = observations
    ready = {item['number'] for item in queue.get('pending', {}).get('ready', ())}
    covered = {number for number, decision in decisions.items() if decision['state'] != 'unknown'
               and number in views and views[number]['state'] == 'ok'}
    coverage = {'complete': supported and queue['coverage']['readiness_complete']
                            and (ready | set(local) | views.keys()) <= covered
                            and activity['working']['state'] == 'ok'
                            and all(holder['unit'] is not None for holder in activity.get('native_holders', ())),
                'limit': explain_limit, 'issues_checked': issues_checked}
    if not coverage['complete']:
        coverage['reason'] = ('deployment engine contract unsupported; using Kit ranking' if not supported else
                              'bounded native observations do not cover all active and GitHub-ready candidates')
    return ({**local_deployment_summary(ctx, target), 'effective_config': observation,
             'native_coverage': {'calls': list(ctx.native_calls), 'timeout_seconds': PROBE_TIMEOUT,
                                 'capture_limit_bytes': NATIVE_CAPTURE_LIMIT, 'explain': coverage}},
            queue, issue_detail, activity, snapshot)


def native_worker_config(ctx, target, binding, child):
    """Verify the loaded command and the generated service's config binding."""
    try:
        if binding.get('NeedDaemonReload') != 'no':
            return False
        # journal_worker checks the effective command and drop-ins for the
        # reviewed cap launcher. Check the ordinary bootstrap here.
        if not child:
            bootstrap = str(home_dir(ctx) / '.local/bin/orbi')
            manager = FleetManager('user', ('--user',), os.getuid(), home_dir(ctx))

            def verified_dropin(path):
                if benign_vendor_dropin(path):
                    return True
                if path.name != CLEAN_TARGETS_OVERRIDE:
                    return False
                try:
                    fleet_clean_targets_override(ctx, manager, path, target=target)
                    return True
                except (ControlError, OSError, ValueError):
                    return False

            if (fleet_exec(binding) != ((bootstrap, bootstrap),)
                    or not all(verified_dropin(Path(path))
                               for path in shlex.split(binding.get('DropInPaths', '')))):
                return False
        settings = prune_settings(bounded_bytes(binding['FragmentPath']), '[Service]',
                                  ('Environment', 'EnvironmentFile', 'PassEnvironment', 'UnsetEnvironment'))
        config = str(target.config_path)
        home = str(home_dir(ctx))
        assignments = [token.partition('=')[2].replace('%h', home) for line in settings['Environment']
                       for token in shlex.split(line) if token.startswith('ORBI_CONFIG=')]
        if (assignments != [config] or '' in settings['Environment']
                or any('ORBI_CONFIG' in line for key in ('PassEnvironment', 'UnsetEnvironment')
                       for line in settings[key])):
            return False
        files = settings['EnvironmentFile']
        if not files:
            return True
        tokens = shlex.split(files[0].replace('%h', home))
        return (len(files) == 1 and tokens in ([str(target.env_path)], ['-' + str(target.env_path)])
                and persisted_env(target).get('ORBI_CONFIG', config) == config)
    except (ControlError, OSError, ValueError):
        return False


def slot_binding_still_current(ctx, target, unit, worker):
    binding, pid, child = (worker[key] for key in ('binding', 'pid', 'child'))
    try:
        return (service_binding(ctx, unit) == binding
                and journal_worker(ctx, unit, 'user', binding) == (pid, child)
                and native_worker_config(ctx, target, binding, child)
                and host_slot_issue(HOST_PROC / pid, pid, worker['repo_dir'], unique=True) == worker['slot']
                and slot_process_start(pid) == worker['started'])
    except (ControlError, OSError, ValueError):
        return False


def unknown_assignment(slot, reason):
    return {'state': 'active/issue unknown', 'health': slot['health'], 'reason': reason,
            'next_action': 'Inspect current service and slot evidence read-only. Do not release or requeue.'}


def apply_explanation(repo, activity, workers, number, view):
    source = 'native_explain'
    if view['state'] != 'ok':
        return {'state': 'unknown', 'source': source, 'reason': view['reason']}
    data = view['data']
    resume, claim = data['resume'], data['claim']
    reasons = (resume or claim)['reasons']
    native_slots = {reason['slot'] for reason in reasons if reason['code'] == 'held_by_live_runner'}
    if native_slots:
        index = next(iter(native_slots)) if len(native_slots) == 1 else None
        relevant = {unit: worker for unit, worker in workers.items()
                    if number in (worker.get('lock_number'), worker.get('journal_number'))
                    or (worker.get('slot') and worker['slot'].index in native_slots)}
        unit = None
        mapping_reason = 'no matching current service lock and owner proof'
        others = [holder for holder in activity.get('native_holders', ()) if holder['native_slot'] in native_slots]
        if relevant or others:
            mapping_reason = 'conflicting or changed service, process, or slot evidence'
            if len(relevant) == 1 and not others:
                name, worker = next(iter(relevant.items()))
                if (not worker.get('journal_conflict') and worker.get('journal_number') in (None, number)
                        and worker.get('lock_number') == number and worker['slot'].index == index
                        and worker['started'] is not None):
                    unit = name
            for name in relevant.keys() - {unit}:
                activity['slots'][name] = unknown_assignment(activity['slots'][name], mapping_reason)
                relevant[name]['journal_conflict'] = True
            for holder in others:
                holder.update(unit=None, mapping_reason=mapping_reason)
        holder = {'number': number, 'url': f'https://github.com/{repo.full}/issues/{number}',
                  'unit': unit, 'native_slot': index, 'source': source, 'reason': 'held_by_live_runner'}
        if unit is not None:
            slot = activity['slots'][unit]
            if slot.get('issue'):
                # Preserve journal provenance, phase and run ID when the proof agrees.
                slot['source'] = 'journal+native_explain'
            else:
                slot = activity['slots'][unit] = {'state': 'running', 'health': slot['health'],
                        'issue': {key: holder[key] for key in ('number', 'url')}, 'source': source,
                        'provenance': 'current owned service InvocationID + PID + locked native slot'}
                if workers[unit]['child']:
                    slot['shared_worker_limit'] = 16
            slot.update(native_slot=index, reason='held_by_live_runner')
        else:
            holder['mapping_reason'] = mapping_reason
        activity.setdefault('native_holders', []).append(holder)
        return {'state': 'held', 'source': source, 'reason': 'held_by_live_runner', 'reasons': reasons}
    if resume is not None:
        return {'state': 'resume', 'source': source,
                'reason': f"native resume state {resume['state']} (not a fresh claim)", 'reasons': reasons}
    if not claim['claimable']:
        return {'state': 'refused', 'source': source, 'reason': reasons[0]['code'], 'reasons': reasons}
    conflict = 'fresh claim conflicts with an observed current journal or slot identity'
    conflicts = [unit for unit, worker in workers.items()
                 if number in (worker.get('journal_number'), worker.get('lock_number'))]
    if conflicts:
        for unit in conflicts:
            activity['slots'][unit] = unknown_assignment(activity['slots'][unit], conflict)
            workers[unit]['journal_conflict'] = True
        return {'state': 'unknown', 'source': source, 'reason': conflict}
    return {'state': 'claimable', 'source': source, 'reason': 'fresh claimable'}


def enrich_activity(activity, queue):
    # Queue listing enriches titles only AFTER liveness/identity is proven.
    pending = {item['number']: item for group in queue.get('pending', {}).values() for item in group}
    held = {}
    for slot in activity['slots'].values():
        if issue := slot.get('issue'):
            number = issue['number']
            if number in pending:
                issue['title'] = pending[number]['title']
            held[number] = slot
    for holder in activity.get('native_holders', ()):
        number = holder['number']
        if number in pending:
            holder['title'] = pending[number]['title']
        held.setdefault(number, holder)
    return held


def worktree_usage(ctx, path):
    """Measure allocated space without making status wait on a large tree."""
    if path is None:
        return {'bytes': None, 'reason': 'deployment has no repo_dir'}
    try:
        checked_path(path, 'worktree directory')
        if not stat.S_ISDIR(path.stat().st_mode):
            return {'bytes': None, 'reason': 'worktree path is not a directory'}
        proc = ctx.run(['du', '-sk', str(path)], timeout=3)
        size = int(proc.stdout.split('\t', 1)[0])
        if size >= 0:
            return {'bytes': size * 1024}
    except FileNotFoundError:
        return {'bytes': 0}
    except ControlError as exc:
        if exc.code == 'command_timeout':
            return {'bytes': None, 'reason': 'du timed out after 3s'}
    except (OSError, ValueError):
        pass
    return {'bytes': None, 'reason': 'cannot measure worktree directory'}


def deployment_worktree_usage(ctx, target):
    return worktree_usage(ctx, target.repo_dir / '.worktrees' if target and target.repo_dir else None)


def host_load_evidence():
    try:
        with open('/proc/loadavg', encoding='ascii') as handle:
            load = float(handle.read().split()[0])
        cpus = os.cpu_count()
        if not cpus:
            raise ValueError('cpu count unavailable')
    except (OSError, ValueError, IndexError) as exc:
        return {'state': 'unknown', 'reason': type(exc).__name__}
    return {'state': 'high' if load > cpus else 'ok', 'load_1m': load, 'cpus': cpus}


def native_reports_ownership_gap(decision):
    # A wait on another slot does not identify its holder. It could be a
    # live lock with unreadable identity rather than a free issue.
    return any(reason['code'] in {'other_executor_live', 'waiting_for_idle_runner'}
               for reason in decision.get('reasons', ()))


def orphaned_claims_evidence(activity, queue, *, native=False):
    claimed = [item for items in (queue.get('pending') or {}).values() for item in items
               if 'ai-in-progress' in item.get('labels', [])]
    slots = (activity or {}).get('slots', {})
    holders = (activity or {}).get('native_holders', ())
    complete = (queue.get('state') == 'ok' and (activity or {}).get('working', {}).get('state') == 'ok'
                and not any(slot.get('state') == 'running' and not slot.get('issue') for slot in slots.values())
                and all(holder['unit'] is not None for holder in holders))
    held = {slot['issue']['number'] for slot in slots.values()
            if slot.get('state') == 'running' and slot.get('issue')}
    held.update(holder['number'] for holder in holders)
    rows = []
    for item in claimed:
        number = item['number']
        if number in held:
            continue
        decision = queue.get('observations', {}).get(number, {})
        # Native only returns a fresh-claim decision when the issue no longer
        # looks in delivery. That conflicts with the listed ai-in-progress.
        orphan = complete and (not native or (decision.get('state') == 'resume'
                                               and not native_reports_ownership_gap(decision)))
        rows.append({'number': number, 'url': item['url'], 'orphan': 'orphaned' if orphan else 'unknown',
                     'next_action': (f'Inspect the claim comment: a /orbi now session may hold it. To return it, '
                                     f'run orbi_now.py release {number} or use /unblock. Status changes no labels.'
                                     if orphan else 'Inspect ownership read-only; do not act on incomplete evidence.')})
    return {'state': 'ok' if complete and all(row['orphan'] == 'orphaned' for row in rows) else 'unknown',
            'issues': rows, 'scope': 'ai-in-progress issues with no observed journal or native holder'}


def status_linux(ctx, repo, target, *, issue=None):
    if target is None:
        return {'action': 'status', 'platform': 'linux', 'repo': repo.full,
                'repo_dir': str(repo.path),
                'deployment': {'state': 'absent', 'harness': harness_evidence(ctx, None)},
                'scheduler': {'state': 'unavailable',
                              'reason': 'no deployment config owns this repository',
                              'timers': {}, 'services': {}},
                'queue': queue_evidence(ctx, repo), 'doctor': {'state': 'skipped'}}
    return deployed_linux_status(ctx, repo, target, issue=issue)


def deployed_linux_status(ctx, repo, target, *, known_indices=None, issue=None):
    summary, queue, issue_detail, activity, snapshot = repository_status_evidence(
        ctx, repo, target, issue=issue, known_indices=known_indices)
    harness = summary['harness']
    document = {
        'action': 'status', 'platform': 'linux', 'repo': repo.full,
        'repo_dir': str(repo.path),
        'deployment': {'state': deployment_state(snapshot), **summary,
                       'worktree_usage': deployment_worktree_usage(ctx, target)},
        'activity': activity,
        'scheduler': snapshot,
        'queue': queue,
        'doctor': (doctor_evidence(ctx, target) if (harness['state'] == 'verified' or harness['management'] == 'legacy' and harness['state'] == 'unknown')
                   else {'state': 'skipped', 'reason': 'harness unavailable/drifted'}),
        'orphaned_claims': orphaned_claims_evidence(activity, queue,
                                                   native=summary['effective_config']['state'] != 'unsupported'),
        'host_load': host_load_evidence(),
        **issue_detail,
    }
    return document


def plist_labels(ctx, deployment):
    folder = home_dir(ctx) / 'Library/LaunchAgents'
    if not folder.is_dir():
        return []
    relative = f'org.orbi.{deployment.unit_name}.runner.' if deployment.unit_name else 'org.orbi.runner.'
    return sorted(path.stem for path in folder.glob('*.plist')
                  if path.stem.startswith(relative))


def activity_darwin(ctx, target):
    # launchd logs do not carry an invocation token/PID. Retained log scenes
    # cannot safely identify a live attempt; report that limitation explicitly.
    slots = {}
    labels = plist_labels(ctx, target)
    base = f'org.orbi.{target.unit_name}.runner' if target.unit_name else 'org.orbi.runner'
    labels = sorted(set(labels) | {f'{base}.{i}' for i in range(1, min(target.max_concurrency, MAX_INSTANCES) + 1)})
    for label in labels[:MAX_INSTANCES]:
        item = {'state': 'unknown', 'reason': 'loaded job ownership/state unavailable'}
        try:
            path = home_dir(ctx) / 'Library/LaunchAgents' / (label + '.plist')
            definition = plistlib.loads(bounded_text(path).encode('utf-8'))
            if (definition.get('Label') == label
                    and definition.get('EnvironmentVariables', {}).get('ORBI_CONFIG') == str(target.config_path)
                    and definition.get('WorkingDirectory') == str(target.deploy_home)):
                proc = ctx.run(['launchctl', 'print', f'gui/{os.getuid()}/{label}'], allow_failure=True)
                states = re.findall(r'^\s*state = ([a-z ]+)$', proc.stdout, re.M)
                pids = re.findall(r'^\s*pid = ([0-9]+)$', proc.stdout, re.M)
                if proc.returncode == 0 and len(states) == 1:
                    if states[0] == 'running':
                        item = {'state': 'active/issue unknown',
                                'reason': 'launchd retained logs lack current invocation/run binding',
                                'next_action': 'Inspect current owned process and attempt read-only; '
                                               'do not attribute newest retained logs or queue head.'}
                    elif states[0] == 'not running' and not pids:
                        item = {'state': 'idle'}
        except (OSError, UnicodeError, ValueError, plistlib.InvalidFileException,
                ExpatError, ControlError, AttributeError):
            pass
        slots[label] = item
    complete = bool(slots) and all(item['state'] == 'idle' for item in slots.values())
    return {'slots': slots, 'working': {'state': 'ok' if complete else 'unavailable',
                                       'value': 0 if complete else None},
            'scope': f'local launchd jobs; at most {MAX_INSTANCES}; other slots unobserved',
            'ticks': {'state': 'unavailable', 'reason': 'launchd exposes no next-fire time'}}


def status_darwin(ctx, repo, target, *, issue=None):
    if target is None:
        return {'action': 'status', 'platform': 'darwin', 'repo': repo.full,
                'repo_dir': str(repo.path),
                'deployment': {'state': 'absent', 'harness': harness_evidence(ctx, None)},
                'scheduler': {'state': 'launchd', 'labels': [],
                              'active': 'unavailable',
                              'reason': 'no deployment config owns this repository'},
                'queue': queue_evidence(ctx, repo), 'doctor': {'state': 'skipped'}}
    summary, queue, issue_detail, activity, _ = repository_status_evidence(ctx, repo, target, issue=issue)
    harness = summary['harness']
    return {
        'action': 'status', 'platform': 'darwin', 'repo': repo.full,
        'repo_dir': str(repo.path),
        'deployment': {'state': 'prepared', **summary, 'worktree_usage': deployment_worktree_usage(ctx, target)},
        'activity': activity,
        'scheduler': {'state': 'launchd', 'labels': plist_labels(ctx, target),
                      'active': 'unavailable',
                      'reason': 'macOS is read-only; active state needs launchctl'},
        'queue': queue,
        'doctor': (doctor_evidence(ctx, target) if (harness['state'] == 'verified' or harness['management'] == 'legacy' and harness['state'] == 'unknown')
                   else {'state': 'skipped', 'reason': 'harness unavailable/drifted'}),
        **issue_detail,
    }


def new_deployment_report(ctx, deployment, provider):
    return {'harness': harness_evidence(ctx, deployment),
            'config': str(deployment.config_path),
            'deploy_home': str(deployment.deploy_home),
            'unit_name': deployment.unit_name,
            'pin': deployment.pin,
            'source': 'verified',
            'provider': provider,
            'slots': deployment.max_concurrency,
            'git_transport': deployment.data.get('git_transport')}


def require_setup_transport(repo, target):
    if repo.git_transport is None:
        raise ControlError('transport_unsupported', 'the origin is not supported SSH or HTTPS',
                           fix='use a supported canonical checkout; never rewrite origin as a setup repair',
                           exit_code=2)
    configured = target.data.get('git_transport')
    if configured is not None and configured != repo.git_transport:
        raise ControlError('transport_mismatch', 'origin and native config transport disagree',
                           fix='inspect origin and deliberately repair deployment-local git_transport; '
                               'never run git remote set-url or activating upstream setup', exit_code=2)


def require_setup_idle(ctx, target, *, action='setup'):
    snapshot = scheduler_snapshot(ctx, target, scan_last=max(MAX_INSTANCES, target.max_concurrency))
    if snapshot.get('state') != 'ok':
        raise ControlError('scheduler_unavailable', f'{action} cannot verify inactive/no-worker evidence',
                           fix='restore read-only systemd user-session evidence; do not repair while '
                               'worker activity is unknown', evidence={'scheduler': snapshot})
    if (any(item.get('installed') and not item['owned']
            for item in snapshot['services'].values())
            or any(not item['owned'] for item in snapshot['timers'].values())):
        raise ControlError('unit_conflict', 'loaded scheduler units have unverifiable target ownership',
                           fix='inspect loaded unit fragments and repair deployment-local ownership '
                               'deliberately; never adopt foreign units', exit_code=2,
                           evidence={'scheduler': snapshot})
    if (any(item['state'] not in INACTIVE_STATES for item in snapshot['services'].values())
            or any(item['enabled'] or item['active'] not in INACTIVE_STATES
                   for item in snapshot['timers'].values())):
        raise ControlError('setup_busy' if action == 'setup' else 'update_busy',
                           f'{action} requires inactive scheduling and no live workers',
                           fix='request a separately authorized `/orbi stop` if interruption is intended, '
                               'then verify inactivity; preserve recovery inputs', evidence={'scheduler': snapshot})
    return snapshot


def resume_inputs(ctx, target, repo, args):
    fix = ('inspect and deliberately repair the deployment-local config/provider evidence; '
           'preserve all files, pin and origin; bounded --resume-setup cannot adopt this state')
    for valid, reason, repair in (
            (target.config_path == target.deploy_home / 'orbi.toml',
             'resume config is not deployment-local orbi.toml',
             'inspect config placement and use the owned deployment-local config'),
            (target.repo_dir == repo.path,
             'resume config does not name the canonical repo_dir',
             'deliberately repair the native repo_dir after verifying canonical ownership'),
            (target.pin == PIN_TRACK,
             'resume config does not retain the supported source pin',
             'inspect the saved pin; restoring or changing it requires deliberate owner repair'),
            (target.provider_file == target.deploy_home / '.orbi/pi-providers.json',
             'resume provider path is not deployment-local .orbi/pi-providers.json',
             'inspect the saved pi_providers path; external provider paths require deliberate repair')):
        if not valid:
            raise ControlError('resume_refused', reason,
                               fix=repair + '; preserve all evidence, selections and origin', exit_code=2)
    if (args.pi_provider != target.data.get('pi_provider')
            or args.pi_model != target.data.get('pi_model')
            or (args.pi_thinking is not None
                and args.pi_thinking != target.data.get('pi_thinking'))):
        raise ControlError('resume_refused', 'resume provider/model/reasoning differs from saved selection',
                           fix='supply the exact saved IDs and reasoning (or omit thinking to inherit); '
                               'never change the saved selection through resume', exit_code=2)
    if ensure_staging_path(ctx, target.deploy_home, SUPPORTED_PIN) != 'reused':
        raise ControlError('resume_refused', 'resume needs an existing official pinned staged checkout',
                           fix=fix, exit_code=2)
    selection = dataclasses.replace(target, data={**target.data,
        'pi_providers': str(checked_path(args.pi_providers, 'provider source'))})
    provider = require_provider(selection)
    provider['thinking'] = target.data.get('pi_thinking')
    metadata = sanitized_metadata(load_provider_metadata(selection))
    path = target.provider_file
    if path.exists() and path.read_bytes() != provider_text(metadata).encode('utf-8'):
        raise ControlError('resume_refused', 'present provider file differs from verified intended bytes',
                           fix='preserve the present provider file; inspect and repair it deliberately; '
                               '--resume-setup only fills an absent file or reuses identical bytes',
                           exit_code=2)
    return provider, metadata


def setup_file_identities(target):
    return {path: file_identity(path) for path in (
        target.deploy_home, target.config_path, target.deploy_home / '.orbi',
        target.env_path, launcher_path(target).parent, launcher_path(target),
        target.deploy_home / '.orbi/pi-providers.json',
        *([target.provider_file] if target.provider_file else []))}


def require_intended_files(ctx, target, metadata):
    intended = [(target.deploy_home / '.orbi/pi-providers.json', provider_text(metadata)),
                (target.env_path, render_env(ctx, target))]
    if target.harness_selection:
        intended.append((launcher_path(target), launcher_text(target.harness_selection['executable'])))
    for path, text in intended:
        if path == launcher_path(target) and path.exists() and not os.access(path, os.X_OK):
            raise ControlError('publication_conflict', 'unpublished launcher is not executable',
                               fix='preserve evidence and repair its mode deliberately', exit_code=2)
        if path == target.env_path and not has_managed_env_fields(target):
            continue
        if path.exists() and path.read_bytes() != text.encode('utf-8'):
            raise ControlError('publication_conflict', 'unpublished setup file differs from intended bytes',
                               fix='preserve the conflicting provider/env file and inspect it; '
                                   'repair deliberately or choose a fresh deployment path', exit_code=2)


def guard_bootstrap_override(ctx, target, args):
    path = str(checked_path(args.pi_providers, 'provider file'))
    candidate = dataclasses.replace(target, data={**target.data, 'pi_providers': path,
                                                  'pi_provider': args.pi_provider, 'pi_model': args.pi_model})
    guard_provider_selection(ctx, target, candidate, allow_metered=args.allow_metered, bootstrap=True)


def command_setup(ctx, args, *, prepared_binding=None):
    steps = []
    target = None
    target_path = args.config
    mutated = False
    current = 'resolve_repository'
    possible = False
    snapshot = {'state': 'unavailable', 'reason': 'scheduler not yet observed'}

    def step(name, operation, *, mutating=False):
        nonlocal current, possible, mutated
        current, possible = name, mutating
        mutated = mutated or mutating
        value = operation()
        steps.append({'step': name, 'status': 'ok',
                      **({'mutation': 'completed'} if mutating else {})})
        possible = False
        return value

    try:
        repo = step('resolve_repository', lambda: repo_identity(ctx, args.repo_dir or ctx.cwd))
        current = 'preflight_target'
        target_path = args.config or str(data_home(ctx) / f'orbi-{derive_unit_name(repo.full)}' / 'orbi.toml')
        deployments = load_deployments(ctx, repo.path, args.config)
        target = select_target(ctx, repo, args.config)
        new = target is None
        if not new:
            if args.setup_pair:
                raise ControlError('invalid_set_selection', 'model preparation requires an absent deployment',
                                   fix='use /orbi setup model VERSION VARIANT for an existing deployment', exit_code=2)
            if not args.resume_setup and any(getattr(args, key) is not None for key in
                   ('pi_providers', 'pi_provider', 'pi_model', 'pi_thinking')):
                guard_bootstrap_override(ctx, target, args)
                raise ControlError(
                    'provider_override_refused', 'bootstrap inputs cannot replace an existing selection',
                    fix='omit --pi-* bootstrap inputs to reuse the existing deployment; use `/orbi set` to change models; '
                        'for a legacy missing local provider use explicit --config --resume-setup '
                        'with the complete matching selectors; otherwise repair deliberately', exit_code=2)
            validate_target(target, repo)
            select_harness(ctx, target, args.harness, new=False)
            require_setup_transport(repo, target)
            require_unit_ownership(ctx, target)
            if args.resume_setup:
                provider, metadata = resume_inputs(ctx, target, repo, args)
            else:
                provider, metadata = require_provider(target), None
            source = require_source(ctx, target)
        else:
            if args.resume_setup:
                raise ControlError('resume_refused', 'resume requires an existing explicit native config',
                                   fix='use new setup without --resume-setup', exit_code=2)
            target, provider, metadata = plan_new_deployment(ctx, repo, deployments, args)
            source = {'state': 'unverified'}  # staging/verification has not run yet
            require_intended_files(ctx, target, metadata)
        identities = setup_file_identities(target)
        steps.append({'step': 'preflight_target', 'status': 'ok'})
        evidence = step('preflight_prerequisites', lambda: prerequisites(
            ctx, target, action='setup', provider=provider, metadata=metadata, allow_bootstrap_install=True))
        snapshot = step('preflight_activity', lambda: require_setup_idle(ctx, target))
        report = new_deployment_report(ctx, target, provider)
        report['source'] = source['state']
        planned = ['stage_checkout'] if new else ['reuse_existing_deployment']
        if new or args.resume_setup:
            planned.append('write_provider_metadata')
        if new:
            planned.append('write_harness_launcher')
        planned += ['write_isolation_env']
        if new:
            planned.append('write_config')
        if evidence['bootstrap'] == 'missing':
            planned.append('install_bootstrap')
        planned.append('validate_non_activating')
        if args.dry_run:
            return {'action': 'setup', 'platform': ctx.platform, 'status': 'planned',
                    'dry_run': True, 'repo': repo.full, 'deployment': report,
                    'prerequisites': evidence, 'scheduler': snapshot,
                    'steps': steps + [{'step': name, 'status': 'planned'} for name in planned],
                    'activated': False, 'warnings': []}
        current, possible, mutated = 'lock', True, True
        with locked(ctx, target.config_path):
            steps.append({'step': 'lock', 'status': 'ok', 'mutation': 'completed'})
            current, possible = 'recheck_target', False
            # Compare private file identities/bytes and rediscover ownership under lock.
            if setup_file_identities(target) != identities:
                raise ControlError('target_changed', 'deployment files changed after preflight',
                                   fix='inspect the concurrent changes; rerun preflight deliberately',
                                   exit_code=2)
            if repo_identity(ctx, repo.path) != repo:
                raise ControlError('target_changed', 'canonical repository identity changed after preflight',
                                   fix='inspect the canonical checkout and origin; never rewrite remotes',
                                   exit_code=2)
            selected = select_target(ctx, repo, args.config)
            if (new and selected is not None) or (not new and selected != target):
                raise ControlError('target_changed', 'deployment ownership changed after preflight',
                                   fix='inspect duplicate/concurrent deployment ownership', exit_code=2)
            if new:
                # Repeat all unit/ownership checks, without silently adopting new selectors.
                rechecked, selected_provider, catalog = plan_new_deployment(
                    ctx, repo, load_deployments(ctx, repo.path), args)
                if rechecked != target or (args.setup_pair and (selected_provider != provider or catalog != metadata)):
                    raise ControlError('target_changed', 'new deployment target changed',
                                       fix='inspect concurrent setup changes', exit_code=2)
                require_intended_files(ctx, target, metadata)
            else:
                validate_target(target, repo)
                require_unit_ownership(ctx, target)
                require_source(ctx, target)
                if args.resume_setup:
                    resume_inputs(ctx, target, repo, args)
                else:
                    require_provider(target)
            snapshot = require_setup_idle(ctx, target)
            bootstrap_state, _ = bootstrap_evidence(ctx, target)
            if bootstrap_state != evidence['bootstrap']:
                raise ControlError('target_changed', 'shared bootstrap changed after preflight',
                                   fix='inspect the shared launcher and rerun preflight deliberately; '
                                       'never replace another deployment launcher', exit_code=2)
            if bootstrap_state == 'missing':
                bootstrap_preflight(ctx)
            steps.append({'step': 'recheck_target', 'status': 'ok'})
            if new or args.resume_setup:
                ctx.lifecycle_home = target.deploy_home
            if new:
                step('stage_checkout', lambda: stage_checkout(ctx, target.deploy_home, SUPPORTED_PIN),
                     mutating=True)
                report['source'] = 'verified'
            if new or args.resume_setup:
                step('write_provider_metadata', lambda: write_provider_metadata(target, metadata),
                     mutating=True)
            if new:
                step('write_harness_launcher', lambda: write_launcher(target), mutating=True)
            if step('write_isolation_env', lambda: write_env(ctx, target, reuse_only=new), mutating=True):
                ctx.lifecycle_home = target.deploy_home
            if new:
                config_bytes = step('write_config', lambda: write_config(target, repo, provider), mutating=True)
            if evidence['bootstrap'] == 'missing':
                # Recheck conflict evidence before the later mutation-possible install.
                step('recheck_bootstrap', lambda: bootstrap_preflight(ctx))
                ctx.lifecycle_home = target.deploy_home
                step('install_bootstrap', lambda: install_bootstrap(ctx, target, evidence['python']),
                     mutating=True)
            require_harness(ctx, target)
            report['harness'] = harness_evidence(ctx, target)
            report['harness']['observed_version'] = evidence['harness']['observed_version']
            if prepared_binding is not None or args.setup_pair:
                # Bind the inputs actually submitted to validation, not later changed bytes.
                current, possible = 'verify_published_target', False
                validated_identities = setup_file_identities(target)
                if args.setup_pair:
                    intended = {target.config_path: config_bytes,
                                target.deploy_home / '.orbi/pi-providers.json': provider_text(metadata).encode('utf-8')}
                    for path, expected in intended.items():
                        identity = validated_identities[path]
                        if not identity or identity[-1] != expected:
                            raise ControlError('target_changed', 'published model selection changed before validation',
                                               fix='inspect the prepared config and provider catalog before retrying',
                                               exit_code=2)
                validated_target = deployment_from(target.config_path)
            step('validate_non_activating', lambda: run_orbi_check(ctx, target), mutating=True)
            if prepared_binding is not None or args.setup_pair:
                current, possible = 'recheck_validated_target', False
                if (deployment_from(target.config_path) != validated_target
                        or setup_file_identities(target) != validated_identities):
                    raise ControlError('target_changed', 'deployment files changed during validation',
                                       fix='inspect concurrent changes; preserve prepared files', exit_code=2)
            if prepared_binding is not None:
                # Private handoff retained through activation. Never render file bytes.
                prepared_binding.update(repo=repo, target=validated_target,
                                        identities=validated_identities)
            current, possible = 'release_lock', True
        return {'action': 'setup', 'platform': ctx.platform, 'status': 'prepared',
                'dry_run': False, 'repo': repo.full, 'deployment': report,
                'prerequisites': evidence, 'scheduler': snapshot,
                'steps': steps, 'activated': False, 'warnings': []}
    except (ControlError, OSError, UnicodeError) as error:
        if isinstance(error, ControlError):
            exc = error
        elif isinstance(error, UnicodeError):
            exc = ControlError(
                'file_encoding_invalid', 'setup input is not valid UTF-8 (details withheld)',
                fix='inspect the failed step and repair file encoding privately; '
                    'preserve original bytes and all recovery inputs')
        else:
            exc = ControlError(
                'filesystem_error', 'setup filesystem operation failed (details withheld)',
                fix='inspect deployment-local permissions and files privately; preserve recovery inputs '
                    'and repair the cause before rerunning setup')
        exc.mutated = exc.mutated or mutated
        exc.evidence = {**exc.evidence,
                        'deployment': {'harness': harness_evidence(ctx, target)} if target else None,
                        'target': str(target.config_path) if target else target_path,
                        'original_error': exc.code, 'activated': False,
                        'scheduler': exc.evidence.get('scheduler', snapshot),
                        'steps': [*steps, {'step': current, 'status': 'failed', 'error': exc.code,
                                          'mutation': 'possible' if possible else 'none'}]}
        if exc.code == 'config_invalid':
            exc.fix = 'inspect and deliberately repair the native config; preserve all recovery inputs '
        if not exc.fix:
            exc.fix = 'inspect the failed setup step and actual files; preserve all recovery inputs'
        raise exc from (error if exc is not error else None)


def start_plan(ctx, target):
    require_harness(ctx, target)
    source = require_source(ctx, target)
    provider = require_provider(target)
    prerequisites(ctx, target, action='start', provider=provider,
                  allow_bootstrap_install=False)
    return source, provider


def lifecycle_failure(ctx, target, error, *, target_path, steps, current, mutated, evidence,
                      snapshot_reader=safe_scheduler_snapshot):
    """Retain completed work; recovery is observation only, never compensation."""
    if isinstance(error, ControlError):
        exc = error
    elif isinstance(error, UnicodeError):
        exc = ControlError('file_encoding_invalid',
                           'lifecycle input is not valid UTF-8 (details withheld)',
                           fix='inspect and repair file encoding privately; preserve recovery inputs')
    elif isinstance(error, OSError):
        exc = ControlError('filesystem_error',
                           'lifecycle filesystem operation failed (details withheld)',
                           fix='inspect deployment-local permissions and files privately; '
                               'preserve recovery inputs and repair the cause')
    else:
        exc = ControlError('command_failed', 'lifecycle subprocess failed (details withheld)',
                           fix='inspect the failed command privately and repair the cause')
    exc.mutated = exc.mutated or mutated
    snapshot = exc.evidence.get('scheduler', {'state': 'unavailable'})
    if mutated and target:
        try:
            snapshot = snapshot_reader(ctx, target)
        except (ControlError, OSError, UnicodeError, subprocess.SubprocessError) as observation_error:
            snapshot = (observation_error.evidence.get('scheduler', unavailable_scheduler(
                target, 'scheduler evidence could not be read'))
                if isinstance(observation_error, ControlError) else
                unavailable_scheduler(target, 'scheduler evidence could not be read'))
    exc.evidence = {**exc.evidence, **evidence,
                    'target': str(target.config_path) if target else target_path,
                    'deployment': ({'config': str(target.config_path),
                                    'unit_name': target.unit_name, 'pin': target.pin,
                                    'harness': harness_evidence(ctx, target)}
                                   if target else None),
                    'original_error': exc.code, 'scheduler': snapshot,
                    'steps': [*steps, {**current, 'status': 'failed', 'error': exc.code}]}
    if evidence.get('activation') == 'possible':
        exc.message += '; timers may already be activated and workers may be running'
    exc.fix = (exc.fix + '; ' if exc.fix else '') + (
        'inspect `/orbi status` and the failed step before deliberate recovery; '
        'do not repeat activation or a timeout unchanged, or stop workers outside the lifecycle helper')
    return exc


def run_upstream_step(ctx, target, command, *args, timeout=CHECK_TIMEOUT, current=None):
    proc = orbi(ctx, target, command, '--config', str(target.config_path),
                *args, timeout=timeout, allow_failure=True)
    if proc.returncode != 0:
        step = command
        fix = None
        if command == 'setup' and current is not None:
            # The engine can install/activate timers before subsequent setup checks.
            # Classify its fixed reason prefixes; never echo child stderr or checkout paths.
            setup_steps = {
                'required path missing:': 'load_config',
                'config_not_found': 'load_config',
                'example config unavailable for': 'load_config',
                'config creation failed for': 'load_config',
                '--repo must be one of:': 'select_repo',
                'label definitions invalid:': 'load_labels',
                'required command missing:': 'check_commands',
                'systemd user session unavailable': 'check_commands',
                'gh auth status failed': 'check_auth',
                'repo not accessible:': 'check_repo',
                'insufficient permission for': 'check_repo',
                'installation token cannot manage labels in': 'check_repo',
                'installation token label probe cleanup failed for': 'check_repo',
                'cannot parse gh repo view output': 'check_repo',
                'label alignment failed': 'align_labels',
                'cannot parse gh label list output': 'align_labels',
                'editable tool install failed': 'install_cli',
                'systemd units install failed': 'install_units',
                'systemd status query failed': 'observe_installed_timers',
                'checkout check failed': 'check_checkout',
                'checkout is not clean:': 'check_checkout',
            }
            reason = next((line.removeprefix('setup_failed reason=') for line in proc.stderr.splitlines()
                           if line.startswith('setup_failed reason=')), '')
            step = next((name for prefix, name in setup_steps.items() if reason.startswith(prefix)), command)
            if reason.startswith('checkout is not clean:'):
                fix = 'inspect git status in the configured repo_dir and preserve the local changes before starting'
            elif re.match(r'^/.+ must be a git checkout of ', reason):
                step = 'check_checkout'
            current['step'] = step
        detail = f' at {step}' if step != command else ''
        raise ControlError(command.replace('-', '_') + '_failed',
                           f'upstream `orbi {command}` failed{detail}',
                           fix=fix or f'inspect the failed {command}{detail} privately')


def first_tick_after_timer_failure(ctx, args, repo, target, identities):
    """Called under the config lock only after a definite timer-enable exit.

    This is one normal systemd request, not a retry or a scheduling repair.
    Its receipt must never replace the original timer error.
    """
    service = f'{target.prefix}@1.service'
    evidence = {'unit': service, 'mutation': 'none',
                'scheduler': unavailable_scheduler(target, 'recovery not yet verified')}
    outcome = 'blocked'
    try:
        if (repo_identity(ctx, repo.path) != repo
                or select_target(ctx, repo, args.config, require=True) != target
                or setup_file_identities(target) != identities):
            raise ControlError('target_changed', 'activation target changed after timer failure')
        validate_target(target, repo)
        require_unit_ownership(ctx, target)
        require_harness(ctx, target)
        snapshot = update_observation(ctx, target)
        evidence['scheduler'] = snapshot
        # A missing configured unit or transitioning timer leaves the failed
        # enable unbounded. Active timers are allowed: a failed enable may have
        # partially applied, but workers and pending jobs must still be idle.
        if (any(f'{target.prefix}@{i}.timer' not in snapshot['timers']
                for i in range(1, target.max_concurrency + 1))
                or not snapshot['services'].get(service, {}).get('owned')
                or any(item['active'] not in INACTIVE_STATES | {'active'}
                       for item in snapshot['timers'].values())):
            raise ControlError('scheduler_unavailable', 'timer failure lacks stable owned unit evidence')
        if update_pending(snapshot):
            raise ControlError('scheduler_busy', 'workers or pending scheduler jobs are not idle')
        outcome = 'unverified'
        evidence['mutation'] = 'possible'
        proc = ctx.run(['systemctl', '--user', 'start', service], timeout=MUTATION_TIMEOUT,
                       allow_failure=True)
        if proc.returncode != 0:
            evidence['error'] = 'command_failed'
            evidence['reason'] = f'first-tick request exited with {proc.returncode}'
            outcome = 'failed' if proc.returncode > 0 else 'unverified'
        else:
            outcome = 'requested'
            evidence['mutation'] = 'completed'
    except (ControlError, OSError, UnicodeError, subprocess.SubprocessError) as error:
        evidence['error'] = error.code if isinstance(error, ControlError) else 'observation_failed'
        evidence['reason'] = (error.message if isinstance(error, ControlError)
                              else 'first-tick evidence or request could not be verified')
        if isinstance(error, ControlError) and 'scheduler' in error.evidence:
            evidence['scheduler'] = error.evidence['scheduler']
    return {'first_tick': outcome, 'first_tick_evidence': evidence}


def activate_existing_locked(ctx, args, repo, target, identities, steps, current, activated,
                             *, first_tick_request=True):
    """Reuse start's gates/actions with the caller already holding the target lock."""
    current.clear()
    current.update({'step': 'recheck_paths', 'mutation': 'none'})
    if (repo_identity(ctx, repo.path) != repo
            or select_target(ctx, repo, args.config, require=True) != target
            or setup_file_identities(target) != identities):
        raise ControlError('target_changed', 'activation target changed after preflight',
                           fix='inspect concurrent config, ownership and selection changes; '
                               'preserve all recovery inputs', exit_code=2)
    validate_target(target, repo)
    require_unit_ownership(ctx, target)
    start_plan(ctx, target)
    final_extension_env(ctx, target)
    ctx.lifecycle_home = target.deploy_home
    current.clear()
    current.update(step='setup', mutation='possible')
    run_upstream_step(ctx, target, 'setup', '--repo', repo.full, '--json', current=current)
    steps.append({'step': 'upstream_setup', 'status': 'ok'})
    current.clear()
    current.update({'step': 'install-units', 'mutation': 'possible'})
    run_upstream_step(ctx, target, 'install-units', timeout=MUTATION_TIMEOUT)
    steps.append({'step': 'install_units', 'status': 'ok'})
    current.clear()
    current.update({'step': 'observe_scheduler', 'mutation': 'none'})
    scan_last = max(MAX_INSTANCES, target.max_concurrency) if first_tick_request else MAX_INSTANCES
    snapshot = scheduler_snapshot(ctx, target, scan_last=scan_last)
    if snapshot['state'] != 'ok':
        raise ControlError('scheduler_unavailable',
                           f"cannot read the target scheduler: {snapshot.get('reason')}",
                           fix='verify the systemd user session')
    for index in range(1, target.max_concurrency + 1):
        timer = f'{target.prefix}@{index}.timer'
        item = snapshot['timers'].get(timer)
        if item and item['active'] == 'active' and item['enabled']:
            steps.append({'step': 'activate_timer', 'unit': timer,
                          'status': 'already-active'})
            continue
        current.clear()
        current.update({'step': 'activate_timer', 'unit': timer, 'mutation': 'possible'})
        try:
            proc = ctx.run(['systemctl', '--user', 'enable', '--now', timer],
                           timeout=MUTATION_TIMEOUT, allow_failure=True)
        except ControlError as error:
            error.evidence.update(first_tick='not-requested', recurring_scheduling='incomplete')
            raise
        if proc.returncode != 0:
            error = ControlError(
                'command_failed', f"'systemctl --user' failed with exit {proc.returncode}",
                fix='inspect the command output manually',
                evidence={'first_tick': 'not-requested', 'recurring_scheduling': 'incomplete'})
            if proc.returncode > 0 and first_tick_request:
                error.evidence.update(first_tick_after_timer_failure(
                    ctx, args, repo, target, identities))
            raise error
        activated.append(timer)
        steps.append({'step': 'activate_timer', 'unit': timer, 'status': 'enabled'})
    live = [name for name, item in snapshot['services'].items()
            if item['state'] in ACTIVE_STATES]
    if not first_tick_request:
        first_tick, state = 'not-requested', 'started'
    elif live:
        first_tick = 'already-active'
        state = 'already-running'
        steps.append({'step': 'first_tick', 'status': 'already-active'})
    else:
        service = f'{target.prefix}@1.service'
        current.clear()
        current.update({'step': 'first_tick', 'unit': service, 'mutation': 'possible'})
        ctx.run(['systemctl', '--user', 'start', service], timeout=MUTATION_TIMEOUT)
        first_tick = 'requested'
        state = 'started'
        steps.append({'step': 'first_tick', 'status': 'requested'})
    return snapshot, state, first_tick


def require_start_config_binding(target):
    # Upstream setup/install-units render deploy_home/orbi.toml into the service.
    # Its EnvironmentFile can override that value for the tick and its source sync.
    unit_config = target.deploy_home / 'orbi.toml'
    if (target.config_path != unit_config
            or persisted_env(target).get('ORBI_CONFIG', str(unit_config)) != str(unit_config)):
        raise ControlError('config_mismatch', 'the installed units would not run the selected config',
                           fix=f'verify that {unit_config} owns this deployment and remove any conflicting '
                               f'ORBI_CONFIG in {target.env_path} before starting', exit_code=2)


def start_receipt(ctx, repo, target, state, report, *, known_indices=None, **fields):
    receipt = {'action': 'start', 'platform': ctx.platform, 'status': state,
               'dry_run': False, 'repo': repo.full, 'deployment': report, **fields}
    if state != 'already-running':
        return receipt
    status = deployed_linux_status(ctx, repo, target, known_indices=known_indices)
    return {**status, **receipt, 'deployment': {**report, **status['deployment']}}


def command_start(ctx, args):
    target = None
    try:
        repo = repo_identity(ctx, args.repo_dir or ctx.cwd)
        target = select_target(ctx, repo, args.config)
        selectors = any(getattr(args, key) is not None for key in
                        ('pi_providers', 'pi_provider', 'pi_model', 'pi_thinking', 'harness'))
        if target is not None and selectors:
            if args.pi_provider is not None:
                guard_bootstrap_override(ctx, target, args)
            raise ControlError('bootstrap_override_refused', 'start selectors are only for absent preparation',
                               fix='omit --pi-* and --harness to reuse the saved selection; use `/orbi set` to change models; '
                                   'use deliberate setup/repair for partial deployments', exit_code=2)
        if target is not None and not args.setup_pair:
            require_start_config_binding(target)
    except (ControlError, OSError, UnicodeError, subprocess.SubprocessError) as error:
        exc = lifecycle_failure(ctx, target, error, target_path=args.config, steps=[],
                                current={'step': 'preflight', 'mutation': 'none'}, mutated=False,
                                evidence={'preparation': {'state': 'skipped'}, 'activation': 'none'})
        raise exc from (error if exc is not error else None)
    if target is not None and args.setup_pair:
        # A model choice never starts an existing deployment, even when stopped.
        args.action = 'set'
        args.operands = ['.', 'model', *args.setup_pair]
        return command_set(ctx, args, current=(repo, target))
    if target is not None and not args.dry_run:
        return maintain_existing(ctx, args, repo, target, start=True)
    return prepare_or_preview_start(ctx, args, repo, target)


def prepare_or_preview_start(ctx, args, repo, target):
    steps, activated = [], []
    mutated, activation = False, 'none'
    preparation = {'state': 'skipped'}
    binding = {}
    current = {'step': 'preflight', 'mutation': 'none'}
    try:
        if target is None:
            # A foreign config in either target location is not an absent deployment.
            for path in (repo.path / 'orbi.toml',
                         data_home(ctx) / f'orbi-{derive_unit_name(repo.full)}' / 'orbi.toml'):
                if path.exists():
                    raise ControlError('config_mismatch', 'an existing target config does not own this repository',
                                       fix='inspect the native config and repair ownership deliberately; '
                                           'preserve the config, pin and attempts', exit_code=2)
            current = {'step': 'prepare_deployment', 'mutation': 'none'}
            try:
                prepared = command_setup(ctx, args, prepared_binding=binding)
            except ControlError as exc:
                preparation = {'state': 'failed', **exc.evidence}
                raise
            preparation = {'state': 'planned' if args.dry_run else 'prepared',
                           'target': prepared['deployment']['config'],
                           **{key: prepared[key] for key in
                              ('deployment', 'steps', 'prerequisites', 'scheduler')}}
            if args.dry_run:
                return {**prepared, 'action': 'start', 'preparation': preparation,
                        'activation': 'planned', 'first_tick': 'deferred',
                        'steps': [*prepared['steps'],
                                  {'step': 'activation_preflight', 'status': 'deferred',
                                   'reason': 'requires staged source, published config/provider/harness and validation'},
                                  {'step': 'activate_deployment', 'status': 'planned'}]}
            mutated = True  # successful setup includes lock and publication writes
            current = {'step': 'rebind_prepared_target', 'mutation': 'none'}
            target = select_target(ctx, repo, args.config, require=True)
            if repo_identity(ctx, repo.path) != binding['repo'] or target != binding['target']:
                raise ControlError('target_changed', 'prepared repository or deployment binding changed',
                                   fix='inspect concurrent changes; preserve prepared files', exit_code=2)
            if setup_file_identities(target) != binding['identities']:
                raise ControlError('target_changed', 'prepared deployment files changed',
                                   fix='inspect concurrent changes; preserve prepared files', exit_code=2)
        validate_target(target, repo)
        require_unit_ownership(ctx, target)
        # A newly prepared target keeps its validated baseline across both preflights.
        identities = binding['identities'] if binding else setup_file_identities(target)
        _source, provider = start_plan(ctx, target)
        report = new_deployment_report(ctx, target, provider)
        report['source'] = _source['state']
        if args.dry_run:
            snapshot = scheduler_snapshot(ctx, target, scan_last=max(MAX_INSTANCES, target.max_concurrency))
            if snapshot['state'] != 'ok':
                raise ControlError('scheduler_unavailable',
                                   f"cannot read the target scheduler: {snapshot.get('reason')}",
                                   fix='verify the systemd user session, then rerun')
            pending = [f'{target.prefix}@{index}.timer'
                       for index in range(1, target.max_concurrency + 1)
                       if snapshot['timers'].get(f'{target.prefix}@{index}.timer', {}).get('active')
                       != 'active']
            live = [name for name, item in snapshot['services'].items()
                    if item['state'] in ACTIVE_STATES]
            steps = [{'step': 'reuse_existing_deployment', 'status': 'ok'},
                     {'step': 'release_update', 'status': 'conditional',
                      'reason': 'resolve the newest release on apply; no-op if current and scheduling active, '
                                'otherwise quiesce as needed, sync, pin and check'},
                     {'step': 'activate_timers', 'status': 'conditional',
                      'timers': pending},
                     {'step': 'first_tick', 'status': 'conditional',
                      'mode': 'only after activation if no worker is active'}]
            return {'action': 'start', 'platform': ctx.platform, 'status': 'planned',
                    'dry_run': True, 'repo': repo.full, 'deployment': report,
                    'steps': steps, 'activated': False, 'scheduler': snapshot,
                    'first_tick': 'already-active' if live else 'planned',
                    'preparation': preparation}
        steps = [{'step': 'reuse_existing_deployment', 'status': 'ok'}]
        current, mutated = {'step': 'lock', 'mutation': 'possible'}, True
        with locked(ctx, target.config_path):
            steps.append({'step': 'lock', 'status': 'ok', 'mutation': 'completed'})
            activation = 'possible'
            _, state, first_tick = activate_existing_locked(
                ctx, args, repo, target, identities, steps, current, activated)
            current = {'step': 'release_lock', 'mutation': 'possible'}
        return start_receipt(ctx, repo, target, state, report, steps=steps,
                             activated=bool(activated) or state == 'started',
                             first_tick=first_tick, preparation=preparation)
    except (ControlError, OSError, UnicodeError, subprocess.SubprocessError) as error:
        if current['step'] == 'recheck_paths':
            activation = 'none'  # shared preflight failed before any activation action
        if preparation['state'] == 'failed':
            # Keep setup's exact original failed operation, target and mutation evidence.
            error.evidence = {**error.evidence, 'preparation': preparation, 'activation': 'none'}
            raise
        exc = lifecycle_failure(ctx, target, error, target_path=preparation.get('target', args.config),
                                steps=steps, current=current, mutated=mutated,
                                evidence={'activation': activation, 'activated_timers': activated,
                                          'preparation': preparation})
        raise exc from (error if exc is not error else None)


def owned_timers(snapshot):
    return [name for name, item in sorted(snapshot['timers'].items())
            if item['installed'] and item['owned']]


def disable_owned_timers(ctx, target, snapshot, disabled, steps, current, *, scheduled_only=False):
    for timer in owned_timers(snapshot):
        item = snapshot['timers'][timer]
        if scheduled_only and not item['enabled'] and item['active'] in INACTIVE_STATES:
            continue
        current.clear()
        current.update(step='verify_timer_ownership', unit=timer, mutation='none')
        require_quiesce_unit(ctx, target, timer)
        current.clear()
        current.update(step='disable_timer', unit=timer, mutation='possible')
        # Do not reload between verifying the loaded timer and --now stopping it.
        ctx.run(['systemctl', '--user', 'disable', '--now', '--no-reload', timer],
                timeout=MUTATION_TIMEOUT)
        if item['enabled']:
            # A persistent disable does not remove runtime enablement links.
            enabled = ctx.run(['systemctl', '--user', 'is-enabled', timer], allow_failure=True)
            if enabled.returncode == 0 and enabled.stdout.strip() == 'enabled-runtime':
                current.update(step='disable_runtime_timer')
                ctx.run(['systemctl', '--user', 'disable', '--runtime', '--no-reload', timer],
                        timeout=MUTATION_TIMEOUT)
        disabled.append(timer)
        steps.append({'step': 'disable_timer', 'unit': timer, 'status': 'disabled'})


def timers_to_resume(target, snapshot):
    timers = []
    for index in range(1, target.max_concurrency + 1):
        name = f'{target.prefix}@{index}.timer'
        item = snapshot['timers'].get(name)
        if not item:
            raise ControlError('resume_unavailable', f'configured timer {name} is not installed',
                               fix='use /orbi start to install the missing units', exit_code=2)
        if not item['enabled'] or item['active'] != 'active':
            timers.append(name)
    return timers


def command_schedule(ctx, args):
    action = args.action
    target = None
    steps, disabled, stopped, activated = [], [], [], []
    evidence = {'activated_timers': activated} if action == 'resume' else {'disabled_timers': disabled}
    if action == 'stop':
        evidence['stopped_services'] = stopped
    current = {'step': 'preflight', 'mutation': 'none'}

    def receipt(status):
        return {'action': action, 'platform': ctx.platform, 'status': status,
                'dry_run': args.dry_run, 'repo': repo.full,
                'deployment': {'config': str(target.config_path),
                               'unit_name': target.unit_name, 'pin': target.pin,
                               'harness': harness_evidence(ctx, target)},
                **evidence, 'steps': steps}

    try:
        repo_dir = args.repo_dir or ctx.cwd
        repo = repo_identity(ctx, repo_dir)
        target = select_target(ctx, repo, args.config, require=True)
        validate_target(target, repo)
        require_unit_ownership(ctx, target, symlink_error='unit_conflict')
        snapshot = update_observation(ctx, target)
        if action == 'resume':
            timers = timers_to_resume(target, snapshot)
        if args.dry_run:
            if action == 'resume':
                require_start_config_binding(target)
                require_source(ctx, target)
                require_clean_checkout(ctx, target)
                activated.extend(timers)
                for timer in activated:
                    steps.append({'step': 'restore_timer', 'unit': timer, 'status': 'planned'})
                if activated:
                    steps.append({'step': 'reload_user_manager', 'status': 'planned'})
                steps.append({'step': 'verify_restored_scheduling', 'status': 'planned'})
            else:
                disabled.extend(owned_timers(snapshot))
                evidence['pending_services'] = update_pending(snapshot)
                steps.extend(quiesce_plan_steps(pause=action == 'pause'))
            return receipt('planned')
        current = {'step': 'lock', 'mutation': 'possible'}
        with locked(ctx, target.config_path):
            steps.append({'step': 'lock', 'status': 'ok', 'mutation': 'completed'})
            current = {'step': 'revalidate_target', 'mutation': 'none'}
            fresh_repo = repo_identity(ctx, repo_dir)
            fresh_target = select_target(ctx, fresh_repo, args.config, require=True)
            # Update may republish the config; scheduling binds to ownership, not its contents.
            if ((fresh_repo.path, fresh_repo.full) != (repo.path, repo.full)
                    or (fresh_target.config_path, fresh_target.prefix) != (target.config_path, target.prefix)):
                raise ControlError('target_changed', f'{action} target changed after preflight',
                                   fix='inspect concurrent changes; preserve recovery inputs', exit_code=2)
            validate_target(fresh_target, fresh_repo)
            require_unit_ownership(ctx, fresh_target, symlink_error='unit_conflict')
            target = fresh_target
            current = {'step': 'observe_scheduler', 'mutation': 'none'}
            snapshot = update_observation(ctx, target)
            ctx.lifecycle_home = target.deploy_home
            # Stop verifies effective worker bindings in its service loop. Timer-only
            # actions skip that loop, but a loaded override can redirect a timer's work.
            if action in ('pause', 'resume'):
                for unit, item in snapshot['services'].items():
                    if item['installed']:
                        current = {'step': 'verify_service_ownership', 'unit': unit, 'mutation': 'none'}
                        require_quiesce_unit(ctx, target, unit)
            if action == 'resume':
                current = {'step': 'verify_resume', 'mutation': 'none'}
                timers = timers_to_resume(target, snapshot)
                require_start_config_binding(target)
                require_source(ctx, target)
                require_clean_checkout(ctx, target)
                for timer in timers:
                    restore_timer(ctx, target, timer, steps, current)
                    activated.append(timer)
                if activated:
                    reload_user_manager(ctx, activated, steps, current, change='enabled')
                current = {'step': 'verify_restored_scheduling', 'mutation': 'none'}
                verify_restored_scheduling(ctx, target, snapshot['inventory']['additional_instances'])
                steps.append({'step': 'verify_restored_scheduling', 'status': 'ok'})
                status = 'resumed'
            else:
                after = quiesce_locked(ctx, target, snapshot, disabled, stopped, steps, current, action=action)
                if action == 'pause':
                    evidence['finishing_services'] = [name for name, item in after['services'].items()
                                                      if item['owned'] and item['state'] not in INACTIVE_STATES]
                    status = 'paused'
                else:
                    evidence['pending_services'] = []
                    status = 'stopped'
            current = {'step': 'release_lock', 'mutation': 'possible'}
        return receipt(status)
    except (ControlError, OSError, UnicodeError, subprocess.SubprocessError) as error:
        # A successful lock alone does not count as a scheduling mutation.
        mutated = (current['mutation'] == 'possible' or bool(disabled or stopped or activated)
                   or any(step['step'] == 'cancel_start' for step in steps))
        exc = lifecycle_failure(ctx, target, error, target_path=args.config, steps=steps,
                                current=current, mutated=mutated, evidence=evidence,
                                snapshot_reader=update_observation)
        exc.evidence.setdefault('pending_services', update_pending(exc.evidence['scheduler']))
        raise exc from (error if exc is not error else None)


UPDATE_TRACK = 'release'
UPDATE_WAIT_MINUTES = 30
FLEET_UPDATE_WAIT_MINUTES = 120


def quiesce_plan_steps(*, wait=False, pause=False):
    if pause:
        return [{'step': step, 'status': 'planned'} for step in (
            'pause_owned_timers', 'cancel_start', 'reload_user_manager')]
    return [{'step': step, 'status': 'planned'} for step in (
        'pause_owned_timers', 'cancel_start',
        *(('reload_user_manager', 'wait_for_workers') if wait else ('stop_service', 'reload_user_manager')),
        'verify_quiescent')]


def update_plan_steps(*, stop=False, wait=False):
    return [
        *quiesce_plan_steps(wait=wait),
        {'step': 'sync_engine_source', 'status': 'conditional',
         'reason': 'only after confirmed idle: sync release, pin exact commit and validate'},
        {'step': 'refresh_units', 'status': 'deferred' if stop else 'conditional',
         'reason': 'leave stopped' if stop else 'only after successful validation'},
        {'step': 'observe_scheduler', 'status': 'conditional'},
        {'step': 'activate_deployment', 'status': 'deferred' if stop else 'conditional',
         'reason': 'leave stopped' if stop else 'after engine validation and existing-target technical checks'},
    ]


def checkout_head(ctx, deployment):
    proc = ctx.run(['git', '-C', str(deployment.deploy_home), 'rev-parse', 'HEAD'],
                   allow_failure=True)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise ControlError('source_unavailable',
                           f'cannot read the checkout at {deployment.deploy_home}',
                           fix='repair the deployment checkout, then rerun')
    return proc.stdout.strip()


def require_clean_checkout(ctx, deployment):
    """Tracked changes fail closed: update never discards or force-checks-out work."""
    proc = ctx.run(['git', '-C', str(deployment.deploy_home), 'status', '--porcelain',
                    '--untracked-files=no'], allow_failure=True,
                   env={**ctx.env, 'GIT_OPTIONAL_LOCKS': '0'})
    if proc.returncode != 0:
        raise ControlError('source_unavailable',
                           f'cannot read the tracked state of {deployment.deploy_home}',
                           fix='repair the deployment checkout, then rerun', exit_code=2)
    if proc.stdout.strip():
        raise ControlError(
            'source_dirty',
            'the deployment checkout has tracked changes; update never discards them',
            fix='inspect and preserve those changes in a separate operation; never force a '
                'checkout over them', exit_code=2)
    return {'step': 'require_clean_checkout', 'status': 'ok'}


def engine_track_replacement(path, track):
    """Render only the engine_source_track literal; preserve every other byte."""
    text = path.read_bytes().decode('utf-8')
    pattern = re.compile(r'''^([ \t]*engine_source_track[ \t]*=[ \t]*)(["'])[^"'\r\n]*\2(?=[ \t]*(?:#|\r?$))''',
                         re.MULTILINE)
    if len(pattern.findall(text)) == 1:
        replacement = pattern.sub(lambda match: match[1] + (
            toml_literal(track) if match[2] == '"' else "'" + track + "'"), text, count=1)
        try:
            previous = tomllib.loads(text).get('engine_source_track')
            # If the value is already right, do not change a lookalike elsewhere.
            if previous == track:
                return text, text
            if tomllib.loads(replacement).get('engine_source_track') == track:
                return text, replacement
        except tomllib.TOMLDecodeError:
            pass
    raise ControlError('config_invalid', f'{path}: engine_source_track is not writable at the top level',
                       fix='declare one unambiguous top-level engine_source_track line; preserve recovery inputs',
                       exit_code=2)


def rewrite_engine_track(deployment, track):
    path = checked_path(deployment.config_path, 'config')
    text, replacement = engine_track_replacement(path, track)
    if replacement == text:
        return 'unchanged'
    atomic_publish(path, replacement)
    return 'updated'


def scheduler_jobs(ctx):
    proc = ctx.run(['systemctl', '--user', 'list-jobs', '--no-legend', '--no-pager', '--full'],
                   allow_failure=True)
    if proc.returncode != 0:
        raise ControlError('scheduler_unavailable', 'cannot read scheduler list-jobs',
                           fix='restore complete systemd user-session inventory before retrying')
    try:
        return parse_list_jobs(proc.stdout)
    except ValueError as error:
        raise ControlError('scheduler_unavailable', 'pending scheduler jobs are unreadable',
                           fix='restore systemctl --user list-jobs evidence') from error


def parse_list_jobs(text, limit=None):
    """`systemctl list-jobs --no-legend` rows as {job id: (unit, type)}.

    Blank lines are skipped. A row needs a positive job id (no leading zero),
    a unit, a type and a state; a short row, a repeated id, or more than `limit`
    rows raises ValueError.
    """
    jobs = {}
    for line in text.splitlines():
        fields = line.split()
        if not fields:
            continue
        if (len(fields) < 4 or not re.fullmatch(r'[1-9][0-9]*', fields[0]) or fields[0] in jobs
                or (limit is not None and len(jobs) >= limit)):
            raise ValueError(f'unreadable list-jobs row: {line!r}')
        jobs[fields[0]] = tuple(fields[1:3])
    return jobs


def scheduler_units(ctx, prefix, command):
    """Read loaded or installed units for one deployment, including templates."""
    argv = ['systemctl', '--user', command, '--no-legend', '--no-pager', '--full', '--all']
    loaded = command == 'list-units'
    if loaded:
        argv.extend(('--plain', prefix + '@*'))
    else:
        # A list-unit-files glob with no matches can exit 1 just like a failed read.
        argv.append('--type=service,timer')
    proc = ctx.run(argv, allow_failure=True)
    if proc.returncode or len(proc.stdout) > 4 * 1024 * 1024:
        raise ControlError('scheduler_unavailable', f'cannot read scheduler {command}',
                           fix='restore complete systemd user-session inventory before retrying')
    names = set()
    for line in proc.stdout.splitlines():
        fields = line.split()
        if not fields:
            continue
        unit = fields[0]
        matches = unit.startswith(prefix + '@')
        if (len(fields) < (4 if loaded else 2) or not FLEET_UNIT_NAME.fullmatch(unit)
                or (loaded and not matches)):
            raise ControlError('scheduler_unavailable', f'invalid scheduler {command} inventory',
                               fix='restore complete systemctl unit inventory before retrying')
        if matches:
            names.add(unit)
    return names


def update_observation(ctx, target, *, known_indices=()):
    """Discover all relevant loaded/installed instances and queued jobs, not just slots."""
    scan_last = max(MAX_INSTANCES, target.max_concurrency)
    indices = set(range(1, scan_last + 1)) | set(known_indices)
    pattern = re.compile(re.escape(target.prefix) + r'@([1-9][0-9]*)\.(?:timer|service)')
    discovered = scheduler_units(ctx, target.prefix, 'list-units')
    discovered.update(scheduler_units(ctx, target.prefix, 'list-unit-files'))
    discovered.difference_update({target.prefix + '@.timer', target.prefix + '@.service'})
    jobs = [{'id': job_id, 'unit': name, 'state': 'queued', 'job': verb}
            for job_id, (name, verb) in scheduler_jobs(ctx).items()
            if name.startswith(target.prefix + '@')]
    discovered.update(job['unit'] for job in jobs)
    for name in sorted(discovered):
        match = pattern.fullmatch(name)
        if not match:
            raise ControlError('scheduler_unavailable', 'unrecognized target scheduler instance',
                               fix='inspect target instance inventory; do not adopt unknown units')
        indices.add(int(match.group(1)))
    snapshot = scheduler_snapshot(ctx, target, indices=sorted(indices), scan_last=scan_last)
    snapshot['inventory']['additional_instances'] = sorted(i for i in indices if i > MAX_INSTANCES)
    snapshot['pending_jobs'] = jobs
    if snapshot['state'] != 'ok':
        raise ControlError('scheduler_unavailable', 'cannot verify target scheduler state',
                           fix='restore readable scheduler evidence before deliberately retrying',
                           evidence={'scheduler': snapshot})
    if (any((item['installed'] or item['state'] not in INACTIVE_STATES) and not item['owned']
            for item in snapshot['services'].values())
            or any(not item['owned'] for item in snapshot['timers'].values())):
        raise ControlError('unit_conflict', 'loaded units have unknown or foreign ownership',
                           fix='inspect loaded fragments; never adopt foreign units', exit_code=2,
                           evidence={'scheduler': snapshot})
    if (any(item['fragment_kind'] == 'unknown' for item in snapshot['services'].values())
            or any(item['fragment_kind'] == 'unknown' or item['active'] not in DRAIN_STATES | INACTIVE_STATES
                   for item in snapshot['timers'].values())):
        raise ControlError('scheduler_unavailable', 'target unit evidence is incomplete',
                           fix='restore complete target fragment/state evidence', evidence={'scheduler': snapshot})
    if any(item['state'] != 'ok' for item in snapshot['inventory']['counts'].values()):
        raise ControlError('scheduler_unavailable', 'target ownership/state counts are incomplete',
                           fix='inspect ambiguous fragments and scheduler evidence',
                           evidence={'scheduler': snapshot})
    # Enumerated instances need ownership evidence, including those outside the fixed scan.
    for name in discovered:
        item = (snapshot['timers'] if name.endswith('.timer') else
                snapshot['services']).get(name)
        if not item or not item['owned']:
            raise ControlError('unit_conflict', 'enumerated unit ownership is unverified',
                               fix='inspect pending jobs and loaded fragments before retrying',
                               evidence={'scheduler': snapshot})
    return snapshot


def paused_observation(ctx, target, *, known_indices=()):
    snapshot = update_observation(ctx, target, known_indices=known_indices)
    if any(item['enabled'] or item['active'] not in INACTIVE_STATES
           for item in snapshot['timers'].values()):
        raise ControlError('scheduler_unavailable', 'timer disable readback did not prove scheduling stopped',
                           fix='inspect disabled timers and user-session evidence before retrying',
                           evidence={'scheduler': snapshot})
    return snapshot


def update_pending(snapshot):
    return ([{'unit': name, 'state': item['state']} for name, item in snapshot.get('services', {}).items()
             if item['state'] not in INACTIVE_STATES] + snapshot.get('pending_jobs', []))


def insights_pending(ctx, target):
    """Running or queued weekly Insights work: it uses the engine but takes no worker slot."""
    prefix = target.prefix + '-insights@'
    proc = ctx.run(['systemctl', '--user', 'list-units', '--no-legend', '--no-pager', '--full',
                    '--all', '--plain', prefix + '*.service'], allow_failure=True)
    rows = [line.split() for line in proc.stdout.splitlines() if line.strip()]
    if proc.returncode or any(len(row) < 4 or not row[0].startswith(prefix) for row in rows):
        raise ControlError('scheduler_unavailable', 'cannot read the Insights service inventory',
                           fix='restore complete systemd user-session inventory before retrying')
    return ([{'unit': row[0], 'state': row[2]} for row in rows if row[2] not in INACTIVE_STATES]
            + [{'id': job_id, 'unit': name, 'state': 'queued', 'job': verb}
               for job_id, (name, verb) in scheduler_jobs(ctx).items()
               if name.startswith(prefix) and name.endswith('.service')])


def require_insights_idle(ctx, target, action):
    pending = insights_pending(ctx, target)
    if pending:
        raise ControlError('update_busy', f'{action} not applied: a weekly Insights run is using this engine',
                           fix=f'wait for {pending[0]["unit"]} to finish before rerunning /orbi {action}'
                               + (', or add --wait' if action == 'update' else ''),
                           evidence={'pending_services': pending})


# Distribution-wide drop-ins that only change how a stop/start timeout fails
# (Fedora's systemd ships TimeoutStopFailureMode=abort for every service).
VENDOR_DROPIN_DIRS = (Path('/usr/lib/systemd/system/service.d'), Path('/usr/lib/systemd/user/service.d'))
VENDOR_DROPIN_KEYS = {'TimeoutStopFailureMode', 'TimeoutStartFailureMode'}


def benign_vendor_dropin(path):
    """True only for a root-owned vendor type-wide drop-in limited to timeout failure modes."""
    path = Path(path)
    if path.parent not in VENDOR_DROPIN_DIRS or path.suffix != '.conf':
        return False
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            return False
        lines = bounded_text(path).splitlines()
    except (OSError, ValueError):
        return False
    section = None
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith(('#', ';')):
            continue
        if line.startswith('['):
            section = line
            continue
        key, sep, _ = line.partition('=')
        if raw.rstrip().endswith('\\') or section != '[Service]' or not sep or key.strip() not in VENDOR_DROPIN_KEYS:
            return False
    return True


def reviewed_cap_override(ctx, unit, values, dropins, *, ignore=()):
    """True only for the exact orbi-cap override that the installer also preserves."""
    account = FleetManager('user', ('--user',), os.getuid(), home_dir(ctx))
    skipped = {Path(path) for path in ignore}
    try:
        override, = [path for path in map(Path, dropins) if not benign_vendor_dropin(path)
                     and path != fleet_cap_quota_path(account, unit) and path not in skipped]
        fleet_worker_cap(ctx, account, unit, values, override)
    except (ControlError, OSError, ValueError):
        return False
    return True


def require_quiesce_unit(ctx, target, unit):
    """Verify the loaded target and refuse stop transactions with unowned effects."""
    side_effects = ('DropInPaths', 'ConsistsOf', 'BoundBy', 'RequiredBy', 'RequisiteOf',
                    'PropagatesStopTo', 'OnFailure', 'OnSuccess')
    timer = unit.endswith('.timer')
    # Verify effective properties, not NeedDaemonReload: disabling a timer's
    # links marks that flag for all units, even with no change to their bindings.
    props = ('Id', 'LoadState', 'FragmentPath', *side_effects)
    props += ('Triggers',) if timer else ('WorkingDirectory', 'Environment', 'EnvironmentFiles',
                                          'UnsetEnvironment', 'ExecStart', 'ExecStop', 'ExecStopPost',
                                          'KillMode', 'Type')
    proc = ctx.run(['systemctl', '--user', 'show', '--all', *('-p' + p for p in props), unit],
                   allow_failure=True)
    values = {}
    for line in proc.stdout.splitlines():
        key, sep, value = line.partition('=')
        if sep:
            values[key] = values[key] + '\n' + value if key in values else value
    # systemctl omits empty arrays of structs even with show --all.
    # Type is read only to verify the reviewed cap override.
    optional = {'EnvironmentFiles', 'ExecStop', 'ExecStopPost', 'Type'}
    if proc.returncode or set(props) - values.keys() - optional:
        raise ControlError('scheduler_unavailable', f'cannot verify loaded unit evidence for {unit}',
                           fix='restore readable systemd user-session evidence')
    conflict = ControlError('unit_conflict', f'cannot verify a scoped stop of {unit}',
                            fix='inspect the loaded unit binding, overrides and stop dependencies before retrying',
                            exit_code=2)
    fragment = values['FragmentPath']
    try:
        dropins = shlex.split(values['DropInPaths'])
    except ValueError:
        raise conflict from None
    account = FleetManager('user', ('--user',), os.getuid(), home_dir(ctx))
    clean_markers = {}
    for path in map(Path, dropins):
        if path.name != CLEAN_TARGETS_OVERRIDE:
            continue
        try:
            clean_markers[str(path)] = fleet_clean_targets_override(ctx, account, path, target=target)
        except (ControlError, OSError, ValueError):
            continue
    benign = all(benign_vendor_dropin(path) or path in clean_markers for path in dropins)
    # The capped launcher keeps the same config, checkout and stop scope as the plain worker.
    capped = (not timer and not benign
              and reviewed_cap_override(ctx, unit, values, dropins, ignore=clean_markers))
    if benign or capped:
        values['DropInPaths'] = ''
    if (values['Id'] != unit or values['LoadState'] != 'loaded'
            or any(values[p] for p in side_effects)
            or fragment_kind(fragment, unit) not in {'instance', 'template'}):
        raise conflict
    if timer:
        # disable --now reaches the timer and its [Install] links, not just ActiveState.
        if (values['Triggers'] != unit.removesuffix('.timer') + '.service'
                or re.search(r'^[ \t]*(Also|Alias)[ \t]*=', Path(fragment).read_text(), re.M)):
            raise conflict
        return
    clean_exec = None
    if clean_markers:
        if (len(clean_markers) != 1 or unit.partition('@')[0] != target.prefix
                or Path(fragment) != user_unit_dir(ctx) / (target.prefix + '@.service')):
            raise conflict
        helper = home_dir(ctx) / CLEAN_TARGETS_SCRIPT
        expected = (('/usr/bin/timeout',
                     f'/usr/bin/timeout 75 {helper} {target.repo_dir} {target.source_repos[0]}'),)
        if (fleet_exec(values, 'ExecStopPost') != expected
                or values.get('ExecStopPost', '').count('ignore_errors=yes') != len(expected)):
            raise conflict
        clean_exec = expected
    if (installed_config(fragment, home_dir(ctx)) != target.config_path
            or len(re.findall(r'\bORBI_CONFIG=', Path(fragment).read_text())) != 1
            or values.get('ExecStop') or (values.get('ExecStopPost') and not clean_exec)
            or values['KillMode'] not in {'control-group', 'mixed'}):
        raise conflict
    try:
        configs = [entry.partition('=')[2] for entry in shlex.split(values['Environment'])
                   if entry.startswith('ORBI_CONFIG=')]
        unset = shlex.split(values['UnsetEnvironment'])
    except ValueError:
        raise conflict from None
    env_file = values.get('EnvironmentFiles')
    bootstrap = str(home_dir(ctx) / '.local/bin/orbi')
    if (configs != [str(target.config_path)]
            or values['WorkingDirectory'] != str(target.deploy_home)
            or (not capped and fleet_exec(values) != ((bootstrap, bootstrap),))
            or any(entry.partition('=')[0] == 'ORBI_CONFIG' for entry in unset)
            or (env_file and (not re.fullmatch(re.escape(str(target.env_path)) +
                                               r' \(ignore_errors=(?:yes|no)\)', env_file)
                              or persisted_env(target).get('ORBI_CONFIG', str(target.config_path))
                              != str(target.config_path)))):
        raise conflict


def require_quiescent(ctx, target, *, known_indices=()):
    snapshot = paused_observation(ctx, target, known_indices=known_indices)
    pending = update_pending(snapshot)
    if pending:
        raise ControlError('scheduler_unavailable', 'target workers or jobs remain after quiescing',
                           fix='inspect systemd user-service states and pending jobs before retrying',
                           evidence={'scheduler': snapshot, 'pending_services': pending})


def wait_for_workers(ctx, target, snapshot, *, action='update', deadline=None):
    fleet = deadline is not None
    if deadline is None:
        deadline = time.monotonic() + UPDATE_WAIT_MINUTES * 60
    while pending := update_pending(snapshot) + (insights := insights_pending(ctx, target)):
        workers = sum(item['state'] not in INACTIVE_STATES for item in snapshot['services'].values())
        jobs = len(snapshot['pending_jobs'])
        finishing = (f'{workers} worker(s)' + (f' and {jobs} scheduler job(s)' if jobs else '')
                     + (f' and {len(insights)} Insights run(s)' if insights else ''))
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            limit = 'the fleet drain deadline' if fleet else f'{UPDATE_WAIT_MINUTES} minutes'
            raise ControlError('update_busy',
                               f'{action.capitalize()} not applied: {finishing} still finishing after '
                               f'{limit}.' + ('' if fleet else ' Scheduling remains paused.'),
                               fix=('wait for the remaining work to finish' if fleet else
                                    f'wait for the remaining work to finish before rerunning /orbi {action}'),
                               evidence={'scheduler': snapshot, 'pending_services': pending})
        # Progress is best-effort and must not corrupt a JSON receipt on stdout.
        with contextlib.suppress(OSError):
            label = f'{action} ({target.config_path})' if fleet else action
            print(f'Orbi {label}: Scheduling paused; {finishing} still finishing.', file=ctx.err, flush=True)
        snapshot_indices = snapshot['inventory']['additional_instances']
        time.sleep(min(60, remaining))
        snapshot = paused_observation(ctx, target, known_indices=snapshot_indices)


def reload_user_manager(ctx, timers, steps, current, *, change):
    current.clear()
    current.update(step='reload_user_manager', mutation='possible')
    proc = ctx.run(['systemctl', '--user', 'daemon-reload'], timeout=MUTATION_TIMEOUT, allow_failure=True)
    if proc.returncode == 0:
        proc = ctx.run(['systemctl', '--user', 'show', '-p', 'NeedDaemonReload', '--value', *timers],
                       allow_failure=True)
    if proc.returncode or proc.stdout.split() != ['no'] * len(timers):
        raise ControlError('daemon_reload_unverified', f'timers {change} but user manager reload is unverified',
                           fix='inspect the user manager and pending unit edits; when safe, run '
                               'systemctl --user daemon-reload before retrying the lifecycle action')
    steps.append({'step': 'reload_user_manager', 'status': 'ok'})


def restore_timer(ctx, target, timer, steps, current):
    current.clear()
    current.update(step='restore_timer', unit=timer, mutation='none')
    require_quiesce_unit(ctx, target, timer)
    current['mutation'] = 'possible'
    ctx.run(['systemctl', '--user', 'enable', '--now', '--no-reload', timer], timeout=MUTATION_TIMEOUT)
    steps.append({'step': 'restore_timer', 'unit': timer, 'status': 'restored'})


def verify_restored_scheduling(ctx, target, known_indices):
    after = update_observation(ctx, target, known_indices=known_indices)
    if fleet_scheduling(target, after) != 'running':
        raise ControlError('activation_unverified', 'could not verify restored timer scheduling',
                           fix='inspect the timers before restoring scheduling deliberately',
                           evidence={'scheduler': after})
    return after


def quiesce_locked(ctx, target, snapshot, disabled, stopped, steps, current, *,
                   wait=False, action='update', deadline=None):
    """The caller holds the config lock and supplied fresh ownership evidence."""
    disable_owned_timers(ctx, target, snapshot, disabled, steps, current, scheduled_only=deadline is not None)
    current.clear()
    current.update(step='verify_timers_disabled', mutation='none')
    known_indices = snapshot['inventory']['additional_instances']
    snapshot = paused_observation(ctx, target, known_indices=known_indices)
    known_indices = snapshot['inventory']['additional_instances']
    starts = [job for job in snapshot['pending_jobs'] if job['job'] in START_JOB_TYPES]
    for job in starts:
        unit, job_id = job['unit'], job['id']
        current.update(step='verify_pending_start', unit=unit, job=job_id, mutation='none')
        require_quiesce_unit(ctx, target, unit)
        actual = scheduler_jobs(ctx).get(job_id)
        if actual is None:
            # A job may complete while we inspect it; read worker states again below.
            continue
        if actual != (unit, job['job']):
            raise ControlError('scheduler_unavailable', f'pending start changed for {unit}',
                               fix='inspect systemd user-session job evidence before retrying')
        # A running ExecStartPre still has a start job. Recheck immediately
        # before cancellation, not just in the earlier scheduler snapshot.
        if action == 'pause' and unit.endswith('.service'):
            state = systemctl_state(ctx, unit)
            if state not in DRAIN_STATES | INACTIVE_STATES:
                raise ControlError('scheduler_unavailable', f'cannot verify pending start state for {unit}',
                                   fix='inspect the worker state and pending job before retrying')
            if state != 'inactive':
                continue
        current.update(step='cancel_start', mutation='possible')
        ctx.run(['systemctl', '--user', 'cancel', job_id], timeout=MUTATION_TIMEOUT)
        steps.append({'step': 'cancel_start', 'unit': unit, 'job': job_id, 'status': 'cancelled'})
    if starts:
        current.clear()
        current.update(step='observe_workers', mutation='none')
        snapshot = paused_observation(ctx, target, known_indices=known_indices)
        known_indices = snapshot['inventory']['additional_instances']
    if not wait and action != 'pause':
        for unit, item in snapshot['services'].items():
            if not item['installed']:
                continue
            current.clear()
            current.update(step='verify_service_ownership', unit=unit, mutation='none')
            require_quiesce_unit(ctx, target, unit)
            if item['state'] not in DRAIN_STATES:
                continue
            current.update(step='stop_service', mutation='possible')
            ctx.run(['systemctl', '--user', 'stop', unit], timeout=MUTATION_TIMEOUT)
            stopped.append(unit)
            steps.append({'step': 'stop_service', 'unit': unit, 'status': 'stopped'})
    if disabled:
        # Only reload after scoped stops: removing timer wants links with
        # --no-reload can otherwise leave the whole user fleet stale.
        reload_user_manager(ctx, disabled, steps, current, change='disabled')
    if action == 'pause':
        return snapshot
    if wait:
        current.clear()
        current.update(step='wait_for_workers', mutation='none')
        wait_for_workers(ctx, target, snapshot, action=action, deadline=deadline)
        steps.append({'step': 'wait_for_workers', 'status': 'ok'})
        return
    current.clear()
    current.update(step='verify_quiescent', mutation='none')
    require_quiescent(ctx, target, known_indices=known_indices)
    steps.append({'step': 'verify_quiescent', 'status': 'ok'})


def apply_release_locked(ctx, target, read_target, steps, current, progress, *,
                         repo=None, source_track=None, verify_head=None):
    """Shared release transaction; the caller owns the lock and idle checks."""
    def stage(name):
        current.update(step=name, mutation='possible')

    source_track = source_track or UPDATE_TRACK
    stage('set_release_track')
    track_state = rewrite_engine_track(target, source_track)
    steps.append({'step': 'set_release_track', 'status': track_state,
                  'track': source_track, 'mutation': 'completed'})
    release_target = deployment_from(target.config_path)
    if verify_head is not None and release_target.pin != source_track:
        raise ControlError('target_changed', 'release track was not applied to the top-level deployment config')
    release_identities = setup_file_identities(release_target)
    stage('sync_engine_source')
    # A nonzero exit or timeout can follow a partially applied source sync.
    progress['engine_update'] = 'sync_unverified'
    run_upstream_step(ctx, target, 'sync-engine-source', timeout=MUTATION_TIMEOUT)
    head = checkout_head(ctx, target)
    progress['engine_update'] = 'synced_unvalidated'
    steps.append({'step': 'sync_engine_source', 'status': 'synced', 'head': head,
                  'mutation': 'completed'})
    if ((repo is not None and repo_identity(ctx, repo.path) != repo)
            or read_target() != release_target
            or setup_file_identities(release_target) != release_identities):
        raise ControlError('target_changed', 'deployment changed during source sync',
                           fix='inspect concurrent changes; preserve recovery inputs', exit_code=2)
    stage('pin_release')
    if verify_head is not None:
        verify_head(head)
    pin_state = rewrite_engine_track(target, 'sha:' + head)
    target = read_target()
    progress['target'] = target
    steps.append({'step': 'pin_release', 'status': pin_state,
                  'track': 'sha:' + head, 'mutation': 'completed'})
    stage('validate_non_activating')
    if verify_head is not None and target.pin != 'sha:' + head:
        raise ControlError('target_changed', 'deployment config does not contain the verified exact release pin')
    validated_identities = setup_file_identities(target)
    run_orbi_check(ctx, target)
    if verify_head is not None:
        require_source(ctx, target)
    if (read_target() != target
            or setup_file_identities(target) != validated_identities):
        raise ControlError('target_changed', 'deployment files changed during update validation',
                           fix='inspect concurrent changes; preserve recovery inputs', exit_code=2)
    steps.append({'step': 'validate_non_activating', 'status': 'ok',
                  'mutation': 'completed'})
    return target, head, validated_identities


def configured_timers_active(target, snapshot):
    return all((item := snapshot['timers'].get(f'{target.prefix}@{i}.timer', {})).get('enabled')
               and item.get('active') == 'active' for i in range(1, target.max_concurrency + 1))


def fleet_scheduling(target, snapshot):
    if (snapshot.get('state') != 'ok'
            or any(item['state'] != 'ok' for item in snapshot['inventory']['counts'].values())):
        return 'unknown'
    enabled_or_active = [item for item in snapshot['timers'].values()
                         if item['enabled'] or item['active'] not in INACTIVE_STATES]
    if not enabled_or_active:
        return 'stopped'
    if all(item['configured'] for item in enabled_or_active) and configured_timers_active(target, snapshot):
        return 'running'
    return 'mixed'


def command_update(ctx, args):
    if args.scope == 'all':
        return command_update_all(ctx, args)
    return maintain_existing(ctx, args)


SET_USAGE = ('/orbi set DEPLOYMENT slots N', '/orbi set DEPLOYMENT model PROVIDER/MODEL [THINKING] [--allow-metered]')
THINKING_LEVELS = ('off', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max')


def resolve_set_target(ctx, selector):
    path = ctx.cwd / Path(selector).expanduser()
    if path.is_file() or Path(selector).expanduser().is_absolute():
        return deployment_from(explicit_config_file(path))
    matches = [target for target in load_deployments(ctx, ctx.cwd)
               if selector and (target.prefix.startswith(selector)
                                or (target.unit_name or '').startswith(selector)
                                or any(selector.lower() in (repo.lower(), repo.split('/')[-1].lower())
                                       for repo in target.source_repos))]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise ControlError('ambiguous_deployment', 'deployment matches multiple configs: '
                           + ', '.join(str(target.config_path) for target in matches),
                           fix='use the exact deployment config path', exit_code=2)
    if path.suffix == '.toml':
        return deployment_from(explicit_config_file(path))
    raise ControlError('not_prepared', 'no local deployment matches the selector',
                       fix='use a unit prefix or repository from `/orbi status all`, or pass its config path',
                       exit_code=2)


def numeric_limits(value):
    """Pi cost tiers and input limits contain numbers, never arbitrary strings."""
    if isinstance(value, dict):
        return all(numeric_limits(item) for item in value.values())
    if isinstance(value, list):
        return all(numeric_limits(item) for item in value)
    return type(value) in (float, int) and 0 <= value < float('inf')


def extended_model_catalog(ctx, target, candidate):
    """Stage one missing Codex model in memory. Never repair an existing entry or shared file."""
    provider = candidate.data['pi_provider']
    model = candidate.data['pi_model']
    if (provider != 'openai-codex' or target.data.get('pi_provider') != provider
            or target.provider_file != target.deploy_home / '.orbi/pi-providers.json'):
        return None
    metadata = load_provider_metadata(target)
    route = (metadata or {}).get('providers', {}).get(provider, {})
    models = route.get('models')
    if (not models or any(row['id'] == model for row in models)
            or route.get('api') != 'openai-codex-responses'
            or set(route) != {'models', 'api', 'baseUrl'}):
        return None
    entry = codex_store_entry(ctx, model, route['baseUrl'])
    if entry is None:
        return None
    path = target.provider_file
    if (path.stat().st_nlink != 1 or any(
            item.config_path != target.config_path and item.provider_file == path
            for item in load_deployments(ctx, target.repo_dir or target.config_path.parent))):
        raise ControlError('shared_catalog', 'another path or deployment shares the model catalog',
                           fix='provision a private deployment catalog before selecting a missing model')
    models.append(entry)
    return sanitized_metadata(metadata)


def codex_store_entry(ctx, model, endpoint):
    """Read one published Codex model, without copying auth or unrelated catalog entries."""
    provider = 'openai-codex'
    path = checked_path(home_dir(ctx) / '.pi/agent/models-store.json', 'Pi model catalog')
    try:
        if (not path.is_file() or path.stat().st_uid != os.getuid()
                or path.stat().st_mode & 0o022):
            return None
        store = json.loads(bounded_text(path, limit=8 * 1024 * 1024))
        rows = store[provider]['models']
        if not isinstance(rows, list):
            return None
        matches = [row for row in rows if isinstance(row, dict) and row.get('id') == model]
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return None
    if len(matches) != 1:
        return None
    row = matches[0]
    fields = {'id', 'name', 'api', 'baseUrl', 'reasoning', 'input', 'cost', 'contextWindow',
              'maxTokens', 'thinkingLevelMap', 'compat', 'inputLimits'}
    thinking = row.get('thinkingLevelMap', {})
    compat = row.get('compat', {})
    inputs = row.get('input')
    if (row.get('provider') != provider or row.get('api') != 'openai-codex-responses'
            or row.get('baseUrl') != endpoint or not isinstance(row.get('name'), str)
            or any(type(row.get(key)) is not int or row[key] <= 0 for key in ('contextWindow', 'maxTokens'))
            or not isinstance(row.get('reasoning'), bool)
            or not isinstance(inputs, list) or 'text' not in inputs
            or any(item not in ('text', 'image') for item in inputs)
            or not isinstance(compat, dict) or not all(isinstance(v, bool) for v in compat.values())
            or not isinstance(thinking, dict) or any(k not in THINKING_LEVELS or
                (v is not None and v not in THINKING_LEVELS) for k, v in thinking.items())
            or any(not isinstance(row[key], dict) or not numeric_limits(row[key])
                   for key in ('cost', 'inputLimits') if key in row)
            or not row['name'].strip() or set(row) - fields - {'provider', 'type'}):
        return None
    return {key: value for key, value in row.items() if key in fields}


def codex_selection(pair):
    version, variant = pair
    return {'pi_provider': 'openai-codex', 'pi_model': f'gpt-{version}-{variant.lower()}'}


def new_codex_selection(ctx, deployment, pair):
    selection = codex_selection(pair)
    entry = codex_store_entry(ctx, selection['pi_model'], 'https://chatgpt.com/backend-api')
    if entry is None:
        raise ControlError('provider_unavailable',
                           f"cannot verify openai-codex/{selection['pi_model']} in the local Pi catalog",
                           fix='check the exact model in ~/.pi/agent/models-store.json or supply '
                               '--pi-providers PATH --pi-provider ID --pi-model ID without the shorthand')
    route = {'api': entry['api'], 'baseUrl': entry['baseUrl'], 'models': [entry]}
    metadata = {'providers': {selection['pi_provider']: route}}
    candidate = dataclasses.replace(deployment, data={**deployment.data, **selection})
    guard_provider_selection(ctx, deployment, candidate, allow_metered=False)
    provider = require_provider(candidate, metadata=metadata)
    provider['provider_file'] = str(deployment.deploy_home / '.orbi/pi-providers.json')
    return provider, metadata


MODEL_VERSION = r'[0-9]+(?:\.[0-9]+)?'
MODEL_VARIANT = r'[a-zA-Z][a-zA-Z0-9-]*'


def model_shorthand(values):
    """Return the (VERSION, VARIANT) pair a Codex model shorthand names, or None.

    Accepts `6.3 astra` plus the spellings people type for the same model:
    `v6.3 astra`, `gpt 6.3 astra`, `gpt-6.3 astra`, `6.3-astra`, `gpt-6.3-astra`
    and `openai-codex/gpt-6.3-astra`. Anything else (extra words, a missing
    variant) is not a shorthand, so callers keep their exact refusals.
    """
    values = list(values)
    if len(values) == 3 and values[0].lower() == 'gpt':
        values = values[1:]
    if len(values) == 2:
        match = re.fullmatch(rf'(?i:gpt-?|v)?({MODEL_VERSION})', values[0])
        if match and re.fullmatch(MODEL_VARIANT, values[1]):
            return [match[1], values[1]]
        return None
    if len(values) == 1:
        match = re.fullmatch(rf'(?i:openai-codex/)?(?i:gpt-?|v)?({MODEL_VERSION})-({MODEL_VARIANT})', values[0])
        if match:
            return [match[1], match[2]]
    return None


def command_set(ctx, args, *, current=None):
    if args.config is not None or (current is None and (args.repo_dir is not None or args.dry_run)):
        raise ControlError('invalid_set_selection', 'set takes a positional deployment and does not support --dry-run',
                           fix='use ' + ' or '.join(SET_USAGE), exit_code=2)
    operands = args.operands
    pair = model_shorthand(operands[2:]) if operands[:2] == ['.', 'model'] else None
    if pair:
        operands = args.operands = ['.', 'model', *pair]
    if len(operands) not in (3, 4) or operands[1] not in ('slots', 'model'):
        raise ControlError('invalid_set_selection', 'set requires a deployment and either slots or model',
                           fix='use ' + ' or '.join(SET_USAGE), exit_code=2)
    selector, key, value, *thinking = operands
    shorthand = selector == '.' and key == 'model'
    if shorthand:
        if not pair or args.allow_metered:
            raise ControlError('invalid_set_value', 'expected a GPT version and variant',
                               fix='use /orbi setup model 6.3 astra or ' + SET_USAGE[1], exit_code=2)
        changes = codex_selection(pair)
        # Like setup VERSION VARIANT: a matching selection is reported unchanged.
        args.setup_pair = pair
    elif key == 'slots':
        if args.allow_metered:
            raise ControlError('invalid_metered_selection', '--allow-metered does not apply to slots',
                               fix='omit --allow-metered', exit_code=2)
        try:
            slots = int(value) if re.fullmatch(r'[+]?[0-9]+', value) else 0
        except ValueError:
            slots = 0
        # Supported Orbi engines reject counts above MAX_RUNNER_INSTANCES in
        # both config loading and unit installation. Refuse before pausing/writing.
        if not 1 <= slots <= MAX_INSTANCES or thinking:
            raise ControlError('invalid_set_value', f'slots requires one positive integer from 1 to {MAX_INSTANCES}',
                               fix=f'choose a slot count from 1 to {MAX_INSTANCES}: ' + SET_USAGE[0], exit_code=2)
        changes = {'max_concurrency': slots}
    else:
        provider, _, model = value.partition('/')
        if not provider.strip() or not model.strip():
            raise ControlError('invalid_set_value', 'model requires PROVIDER/MODEL',
                               fix='use a provider and model ID from the deployment catalog', exit_code=2)
        changes = {'pi_provider': provider, 'pi_model': model}
        if thinking:
            if thinking[0] not in THINKING_LEVELS:
                raise ControlError('invalid_set_value', 'unsupported Pi thinking level',
                                   fix='omit it to keep the saved value, or use a thinking level: '
                                       + ', '.join(THINKING_LEVELS), exit_code=2)
            changes['pi_thinking'] = thinking[0]
    try:
        if shorthand:
            if current is None:
                repo = repo_identity(ctx, ctx.cwd)
                target = select_target(ctx, repo, None, require=True)
            else:
                repo, target = current
            if target.data.get('pi_provider') != changes['pi_provider']:
                raise ControlError('invalid_set_value', 'model shorthand requires a saved openai-codex provider',
                                   fix='select the provider explicitly with ' + SET_USAGE[1], exit_code=2)
            args.operands = [str(target.config_path), 'model', 'openai-codex/' + changes['pi_model']]
        else:
            target = resolve_set_target(ctx, selector)
            repo = repo_identity(ctx, target.repo_dir or target.config_path.parent)
        if select_target(ctx, repo, str(target.config_path), require=True) != target:
            raise ControlError('target_changed', 'set target changed during discovery',
                               fix='inspect the selected config and retry with its exact path', exit_code=2)
    except (OSError, UnicodeError) as error:
        raise ControlError('config_invalid', 'cannot read local deployment files (details withheld)',
                           fix='inspect the deployment files privately and use the exact config path') from error
    args.config, args.wait = str(target.config_path), True
    return maintain_existing(ctx, args, repo, target, changes=changes)


def setting_replacement(target, text, changes):
    """Edit single-line literals without reserializing unrelated TOML."""
    data = target.data.copy()
    newline = '\r\n' if '\r\n' in text else '\n'
    for key, value in changes.items():
        if type(data.get(key)) is type(value) and data[key] == value:
            continue
        literal = toml_literal(value)
        if key not in data:
            text = f'{key} = {literal}{newline}' + text
            data[key] = value
            continue
        data[key] = value
        # Try only assignment values, preserving indent, comments and quotes on keys.
        # TOML readback distinguishes top-level assignments from lookalikes in tables
        # or multiline strings and proves no other setting was changed.
        pattern = re.compile(rf"""^[ \t]*(?:{key}|"{key}"|'{key}')[ \t]*=[ \t]*("(?:[^"\\\r\n]|\\[^\r\n])*"|'[^'\r\n]*'|[+\-\w]+)(?=[ \t]*(?:#|\r?$))""",
                             re.MULTILINE)
        for match in pattern.finditer(text):
            start, end = match.span(1)
            candidate = text[:start] + literal + text[end:]
            try:
                if tomllib.loads(candidate) == data:
                    text = candidate
                    break
            except tomllib.TOMLDecodeError:
                continue
        else:
            raise ControlError('config_invalid', f'{key} is not writable as a top-level literal',
                               fix=f'declare one top-level {key} assignment on a single line; preserve recovery inputs',
                               exit_code=2)
    return text


def maintain_existing(ctx, args, repo=None, target=None, *, start=False, changes=None,
                      fleet_row=None, release=None, deadline=None):
    """Quiesce as needed, update, and activate only after validation."""
    fleet = fleet_row is not None
    setting = changes is not None
    catalog = None
    action = 'set' if setting else ('start' if start else 'update')
    change = None
    symlink_error = 'unknown_target' if start else 'unit_conflict'
    steps, disabled, stopped = [], [], []
    mutated = False
    resume = None
    start_fields = {'preparation': {'state': 'skipped'}} if start else {}
    previous = {'track': None, 'head': None}
    engine_result, activation = 'not_applied', 'none'
    activated = []
    activation_reason = 'not evaluated'
    current = {'step': 'preflight', 'mutation': 'none'}
    try:
        if target is None or fleet:  # resolve the scoped target, including fleet duplicate checks
            discovered = target
            repo_dir = args.repo_dir
            if args.config and repo_dir is None:
                config = deployment_from(explicit_config_file(args.config))
                if config.repo_dir is None:
                    raise ControlError('config_invalid', f'{config.config_path} does not name a repo_dir',
                                       fix='set repo_dir to the canonical checkout or pass --repo-dir', exit_code=2)
                repo_dir = config.repo_dir
            repo = repo_identity(ctx, repo_dir or ctx.cwd)
            target = select_target(ctx, repo, args.config, require=True)
            if fleet and target != discovered:
                raise ControlError('target_changed', 'deployment changed since fleet discovery',
                                   fix='inspect the config and rerun /orbi update all after verifying ownership')
        validate_target(target, repo)
        require_unit_ownership(ctx, target, symlink_error=symlink_error)
        require_setup_transport(repo, target)
        require_harness(ctx, target)
        if setting:
            require_start_config_binding(target)
            candidate = deployment_from(target.config_path, {**target.data, **changes})
            if 'pi_provider' in changes:
                guard_provider_selection(ctx, target, candidate, allow_metered=args.allow_metered)
                catalog = extended_model_catalog(ctx, target, candidate)
            try:
                provider = require_provider(candidate, metadata=catalog)
            except ControlError as error:
                if 'pi_model' in changes and error.code == 'provider_unavailable':
                    error.fix = 'choose a provider/model with verified metadata in the deployment catalog, then retry set'
                raise
        else:
            candidate = target
            provider = require_provider(target)
        if start or fleet:
            current = {'step': 'verify_engine_checkout', 'mutation': 'none'}
            require_engine_checkout(ctx, target, source_repo=repo.path)
            current = {'step': 'preflight', 'mutation': 'none'}
        source = require_source(ctx, target)
        if setting and source['state'] != 'verified':
            raise ControlError('source_unverified', 'set requires a verified existing engine pin',
                               fix='pin the deployment in a separate operation; set never moves the engine pin')
        require_clean_checkout(ctx, target)
        previous = {'track': target.pin, 'head': source['head'] if setting else checkout_head(ctx, target)}
        identities = setup_file_identities(target)
        if setting:
            config_identity = identities[target.config_path]
            config_bytes = config_identity[-1] if config_identity else None
            original = config_bytes.decode('utf-8') if config_bytes is not None else None
            try:
                matches_config = original is not None and tomllib.loads(original) == target.data
            except tomllib.TOMLDecodeError:
                matches_config = False
            if not matches_config:
                raise ControlError('target_changed', 'deployment config changed during set preflight',
                                   fix='inspect concurrent changes before retrying')
            replacement = setting_replacement(target, original, changes)
            change = {'old': {key: (target.max_concurrency if key == 'max_concurrency' else target.data.get(key))
                              for key in changes}, 'new': changes, 'backup': None}
        evidence = prerequisites(ctx, candidate, action=action, provider=provider, metadata=catalog,
                                 allow_bootstrap_install=False)
        bound_selectors = (' --repo-dir ' + shlex.quote(str(repo.path))
                           + ' --config ' + shlex.quote(str(target.config_path)))
        start_command = '/orbi start' + bound_selectors
        resume = ('/orbi set ' + shlex.join([str(target.config_path), *args.operands[1:]])
                  + (' --allow-metered' if args.allow_metered else '') if setting else
                  '/orbi ' + action + bound_selectors + (' --stop' if args.stop else '')
                  + (' --wait' if args.wait else ''))
        if fleet:
            resume = None  # Do not suggest activation until the locked snapshot proves prior intent.
        report = new_deployment_report(ctx, target, provider)
        report['source'] = source_evidence(ctx, target)['state']
        if start:
            current = {'step': 'resolve_release', 'mutation': 'none'}
            tag, expected = official_latest_release(ctx)
            current = {'step': 'observe_scheduler', 'mutation': 'none'}

        def preserve_scheduling(snapshot):
            state = fleet_scheduling(target, snapshot)
            if fleet:
                fleet_row['scheduling_before'] = state
            if state not in {'running', 'stopped'}:
                raise ControlError('scheduling_unverified', 'cannot preserve mixed or unknown timer scheduling',
                                   fix=('inspect enabled/active timers with /orbi status; restore consistently '
                                        'running or stopped scheduling before retrying /orbi set' if setting else
                                        'inspect enabled/active timers with /orbi status before updating'),
                                   evidence={'scheduler': snapshot})
            args.stop = state == 'stopped'
            if not args.stop:
                require_start_config_binding(target)

        snapshot = update_observation(ctx, target)
        # `set` changes configuration, not scheduling: a stopped deployment stays stopped.
        if fleet or setting:
            preserve_scheduling(snapshot)
        if setting and args.setup_pair:
            needs_change = change['old'] != change['new'] or catalog is not None
            if args.dry_run or not needs_change:
                return {'action': 'set', 'platform': ctx.platform, 'repo': repo.full,
                        'status': 'planned' if args.dry_run else 'unchanged', 'dry_run': args.dry_run,
                        'deployment': report, 'change': change, 'needs_change': needs_change,
                        'catalog_import': catalog is not None, 'scheduler': snapshot,
                        'scheduler_confirmation': 'stopped' if args.stop else 'enabled_active',
                        'activation': 'none', 'activated': False, 'engine_update': 'unchanged',
                        'disabled_timers': [], 'stopped_services': [], 'steps': [], 'warnings': []}
        if args.dry_run:
            return {'action': 'update', 'platform': ctx.platform, 'status': 'planned',
                    'dry_run': True, 'repo': repo.full, 'deployment': report,
                    'previous': previous, 'prerequisites': evidence,
                    'scheduler': snapshot, 'steps': update_plan_steps(stop=args.stop, wait=args.wait),
                    'activation': 'none' if args.stop else 'conditional',
                    'activated': False, 'warnings': []}
        source_track = verify_head = None
        if start:
            if (target.pin == 'sha:' + expected and previous['head'] == expected
                    and configured_timers_active(target, snapshot)):
                if (repo_identity(ctx, repo.path) != repo
                        or select_target(ctx, repo, args.config, require=True) != target
                        or setup_file_identities(target) != identities
                        or checkout_head(ctx, target) != expected):
                    raise ControlError('target_changed', 'start target changed during release discovery',
                                       fix='inspect concurrent changes; preserve recovery inputs', exit_code=2)
                live = any(item['state'] in ACTIVE_STATES for item in snapshot['services'].values())
                steps.append({'step': 'release_update', 'status': 'not-needed',
                              'reason': 'current release and configured timers enabled and active'})
                return start_receipt(ctx, repo, target, 'already-running',
                                     {**report, 'deployed_commit': expected},
                                     known_indices=snapshot['inventory']['additional_instances'],
                                     steps=steps, activated=False, engine_update='up_to_date',
                                     first_tick='already-active' if live else 'not-requested', **start_fields)

        if start or fleet:
            if fleet:
                tag, expected = release
            # The release channel also considers local tags. Sync the exact
            # official tag we resolved, then verify its peeled commit.
            source_track = 'tag:' + tag
            current = {'step': 'preflight_release_track', 'mutation': 'none'}
            engine_track_replacement(target.config_path, source_track)

            def verify_head(head):
                if head != expected:
                    raise ControlError('release_unverified',
                                       f'synced HEAD does not match the verified official release {tag}',
                                       fix='inspect the official release and deployment source before retrying')

        steps.append({'step': 'reuse_existing_deployment' if start else 'preflight_target',
                      'status': 'ok'})
        current, mutated = {'step': 'lock', 'mutation': 'possible'}, True
        with locked(ctx, target.config_path, **({'nonblocking': True} if fleet else {})):
            steps.append({'step': 'lock', 'status': 'ok', 'mutation': 'completed'})
            current = {'step': 'recheck_target', 'mutation': 'none'}
            if (repo_identity(ctx, repo.path) != repo
                    or select_target(ctx, repo, args.config, require=True) != target
                    or setup_file_identities(target) != identities):
                raise ControlError('target_changed', f'{action} target changed after preflight',
                                   fix='inspect concurrent config, ownership and selection changes; '
                                       'preserve all recovery inputs', exit_code=2)
            validate_target(target, repo)
            require_unit_ownership(ctx, target, symlink_error=symlink_error)
            if start:
                require_start_config_binding(target)
            if start or fleet:
                require_engine_checkout(ctx, target, source_repo=repo.path)
            locked_source = require_source(ctx, target)
            require_clean_checkout(ctx, target)
            require_setup_transport(repo, target)
            require_harness(ctx, target)
            if setting and 'pi_provider' in changes:
                guard_provider_selection(ctx, target, candidate, allow_metered=args.allow_metered)
                if extended_model_catalog(ctx, target, candidate) != catalog:
                    raise ControlError('target_changed', 'model metadata changed during preflight',
                                       fix='verify the Pi and deployment catalogs before retrying')
            provider = require_provider(candidate, metadata=catalog)
            evidence = prerequisites(ctx, candidate, action=action, provider=provider, metadata=catalog,
                                     allow_bootstrap_install=False)
            snapshot = update_observation(ctx, target)
            if fleet or setting:
                preserve_scheduling(snapshot)
            if fleet:
                old = engine_summary(ctx, target, locked_source, include_bootstrap=False)
                previous = {'track': target.pin, 'head': locked_source.get('head') or checkout_head(ctx, target)}
                fleet_row.update(old_version=old['version'], old_revision=previous['head'])
                resume = '/orbi update' + bound_selectors + (' --stop' if args.stop else '') + ' --wait'
            known_indices = snapshot['inventory']['additional_instances'] if setting or fleet else ()
            ctx.lifecycle_home = target.deploy_home
            activation = 'held' if args.stop else 'pending'
            if not args.wait:
                # Refuse before pausing: stopping workers must not kill an Insights run.
                current = {'step': 'verify_insights_idle', 'mutation': 'none'}
                require_insights_idle(ctx, target, action)
            if args.stop:
                activation_reason = 'scheduling was already stopped' if setting else 'explicit --stop'
            else:
                activation_reason = 'maintenance scheduling request'
            pending = None
            if (not start or update_pending(snapshot)
                    or any(item['enabled'] or item['active'] not in INACTIVE_STATES
                           for item in snapshot['timers'].values())):
                try:
                    quiesce_locked(ctx, target, snapshot, disabled, stopped, steps, current,
                                   wait=args.wait, action=action, deadline=deadline)
                except ControlError as error:
                    if not fleet or error.code != 'update_busy' or current['step'] != 'wait_for_workers':
                        raise
                    pending = error
            current = {'step': 'recheck_target', 'mutation': 'none'}
            if (repo_identity(ctx, repo.path) != repo
                    or select_target(ctx, repo, args.config, require=True) != target
                    or setup_file_identities(target) != identities):
                raise ControlError('target_changed', f'{action} target changed while quiescing',
                                   fix='inspect concurrent changes; preserve recovery inputs', exit_code=2)
            validate_target(target, repo)
            require_unit_ownership(ctx, target, symlink_error=symlink_error)
            require_source(ctx, target)
            require_clean_checkout(ctx, target)
            if pending is not None:
                # No source or config was changed by this update. Restore only the
                # previously running timers, not setup or an immediate worker tick.
                if not args.stop:
                    if checkout_head(ctx, target) != previous['head']:
                        raise ControlError('target_changed', 'engine checkout changed while waiting for workers',
                                           fix='verify the engine and restore scheduling deliberately')
                    activation = 'possible'
                    for timer in disabled:
                        restore_timer(ctx, target, timer, steps, current)
                    current = {'step': 'verify_restored_scheduling', 'mutation': 'none'}
                    after = verify_restored_scheduling(ctx, target, known_indices)
                    activation = 'started'
                    pending.message += ' Original scheduling was restored.'
                    pending.evidence['scheduler'] = after
                else:
                    pending.message += ' Scheduling remains stopped.'
                current = {'step': 'wait_for_workers', 'mutation': 'none'}
                raise pending
            require_quiescent(ctx, target, known_indices=known_indices)
            require_insights_idle(ctx, target, action)
            steps.append({'step': 'recheck_target', 'status': 'ok'})

            def read_target():
                return select_target(ctx, repo, args.config, require=True)

            if setting:
                if replacement != original or catalog is not None:
                    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
                if catalog is not None:
                    path = target.provider_file
                    if extended_model_catalog(ctx, target, candidate) != catalog:
                        raise ControlError('target_changed', 'model metadata changed during drain',
                                           fix='verify the catalogs before retrying')
                    current = {'step': 'backup_catalog', 'mutation': 'possible'}
                    backup = path.with_name(path.name + '.bak-' + stamp)
                    atomic_publish(backup, identities[path][-1].decode('utf-8'), reuse_only=True)
                    change['catalog_backup'] = str(backup)
                    steps.append({'step': 'backup_catalog', 'status': 'ok', 'mutation': 'completed'})
                    current = {'step': 'write_catalog', 'mutation': 'possible'}
                    if file_identity(path) != identities[path]:
                        raise ControlError('target_changed', 'deployment catalog changed during backup',
                                           fix='inspect the changed file and preserve the backup')
                    atomic_publish(path, provider_text(catalog))
                    steps.append({'step': 'write_catalog', 'status': 'ok', 'mutation': 'completed'})
                if replacement != original:
                    backup = target.config_path.with_name(target.config_path.name + '.bak-' + stamp)
                    current = {'step': 'backup_config', 'mutation': 'possible'}
                    atomic_publish(backup, original, reuse_only=True)
                    change['backup'] = str(backup)
                    steps.append({'step': 'backup_config', 'status': 'ok', 'mutation': 'completed'})
                    current = {'step': 'write_config', 'mutation': 'possible'}
                    if file_identity(target.config_path) != identities[target.config_path]:
                        raise ControlError('target_changed', 'deployment config changed during backup',
                                           fix='inspect concurrent changes; preserve the backup', exit_code=2)
                    atomic_publish(target.config_path, replacement)
                    steps.append({'step': 'write_config', 'status': 'ok', 'mutation': 'completed'})
                current = {'step': 'validate_non_activating', 'mutation': 'none'}
                target = read_target()
                validated_identities = setup_file_identities(target)
                if target != candidate or (catalog is not None and load_provider_metadata(target) != catalog):
                    raise ControlError('target_changed', 'deployment did not retain the requested setting',
                                       fix='inspect concurrent changes; preserve recovery inputs', exit_code=2)
                run_orbi_check(ctx, target)
                head = checkout_head(ctx, target)
                if (read_target() != target or head != previous['head']
                        or setup_file_identities(target) != validated_identities):
                    raise ControlError('target_changed', 'deployment changed during set validation',
                                       fix='inspect concurrent changes; preserve recovery inputs', exit_code=2)
                steps.append({'step': 'validate_non_activating', 'status': 'ok'})
                engine_result = 'unchanged'
            else:
                progress = {'engine_update': engine_result}
                current = {}
                try:
                    target, head, validated_identities = apply_release_locked(
                        ctx, target, read_target, steps, current, progress, repo=repo,
                        source_track=source_track, verify_head=verify_head)
                finally:
                    target = progress.get('target', target)
                    engine_result = progress['engine_update']
                engine_result = 'up_to_date' if head == previous['head'] else 'updated'
            current = {'step': 'refresh_units', 'mutation': 'none'}
            if args.stop:
                steps.append({'step': 'refresh_units', 'status': 'deferred',
                              'reason': 'next authorized start installs units; installer activates timers'})
            current = {'step': 'observe_scheduler', 'mutation': 'none'}
            after = paused_observation(ctx, target, known_indices=known_indices)
            if update_pending(after):
                raise ControlError('update_busy', f'work appeared during {action}',
                                   fix='inspect pending work and source state before retrying',
                                   evidence={'scheduler': after, 'pending_services': update_pending(after)})
            if after['state'] != 'ok':
                raise ControlError('scheduler_unavailable',
                                   f"cannot read the target scheduler: {after.get('reason')}",
                                   fix='verify the systemd user session, then rerun')
            if not args.stop:
                activation = 'possible'
                _, _, first_tick = activate_existing_locked(
                    ctx, args, repo, target, validated_identities, steps, current, activated,
                    first_tick_request=start)
                current = {'step': 'verify_activation', 'mutation': 'none'}
                after = update_observation(ctx, target, known_indices=known_indices)
                if not configured_timers_active(target, after):
                    raise ControlError('activation_unverified', 'engine validated but configured timers are not enabled/active',
                                       fix='inspect partial timer state before deliberate start recovery',
                                       evidence={'scheduler': after})
                if (setting or fleet) and any(not item['configured'] and
                                   (item['enabled'] or item['active'] not in INACTIVE_STATES)
                                   for item in after['timers'].values()):
                    raise ControlError('activation_unverified', 'surplus timers are still enabled or active',
                                       fix=('inspect the scheduler before deliberate recovery' if fleet else
                                            'inspect the scheduler and backup before deliberate recovery'),
                                       evidence={'scheduler': after})
                activation = 'started'
            current = {'step': 'release_lock', 'mutation': 'possible'}
        report = new_deployment_report(ctx, target, provider)
        report['source'] = source_evidence(ctx, target)['state']
        report['deployed_commit'] = head
        if start:
            return {'action': action, 'platform': ctx.platform, 'status': 'started',
                    'dry_run': False, 'repo': repo.full, 'deployment': report,
                    'steps': steps, 'activated': True, 'activation': activation,
                    'first_tick': first_tick, 'scheduler': after, 'engine_update': engine_result,
                    'disabled_timers': disabled, 'stopped_services': stopped, **start_fields}
        return {'action': action, 'platform': ctx.platform,
                'status': 'applied' if setting else engine_result,
                **({'change': change} if setting else {}),
                'dry_run': False, 'repo': repo.full, 'deployment': report,
                'previous': previous, 'prerequisites': evidence,
                'scheduler': after, 'disabled_timers': disabled, 'stopped_services': stopped,
                'pending_services': update_pending(after),
                'engine_update': engine_result,
                'unit_refresh': 'deferred' if args.stop else 'refreshed',
                'unit_refresh_reason': 'next authorized start installs units' if args.stop else 'existing start actions',
                'scheduler_confirmation': 'stopped' if args.stop else 'enabled_active',
                'activation': activation, 'activation_reason': activation_reason,
                'next_action': 'Leave scheduling stopped.' if args.stop else 'None.',
                'steps': steps, 'activated': not args.stop,
                'warnings': []}
    except (ControlError, OSError, UnicodeError, subprocess.SubprocessError) as error:
        if not start and not mutated and not steps and (not setting or isinstance(error, ControlError)):
            # A preflight refusal changed nothing; keep its own precise fix text.
            if isinstance(error, ControlError):
                error.evidence.setdefault('target', str(target.config_path) if target else args.config)
                error.evidence.setdefault('engine_update', engine_result)
                error.evidence.setdefault('activation', 'none')
            raise
        if activation == 'pending' or current['step'] == 'recheck_paths':
            activation = 'none'
        exc = lifecycle_failure(ctx, target, error, target_path=args.config, steps=steps,
                                current=current, mutated=mutated,
                                evidence={'previous': previous, 'disabled_timers': disabled,
                                          'stopped_services': stopped,
                                          'resume_command': resume, 'activation': activation,
                                          'activated_timers': activated, 'engine_update': engine_result,
                                          'activation_reason': activation_reason, **start_fields,
                                          **({'change': change} if setting and change else {})},
                                snapshot_reader=update_observation)
        if engine_result in {'updated', 'up_to_date'}:
            exc.evidence['engine_revision'] = head
        repair = (start_command if engine_result in {'updated', 'up_to_date'} and not args.stop and not fleet
                  else resume)
        if repair:
            exc.fix += '; after repairing the cause, run ' + repair
            exc.evidence['repair_command'] = repair
        raise exc from (error if exc is not error else None)


def flatten(value, prefix=''):
    lines = []
    if isinstance(value, dict):
        for key, item in value.items():
            lines.extend(flatten(item, f'{prefix}{key}.'))
    elif isinstance(value, (list, tuple)):
        if value and isinstance(value[0], dict):
            rendered = ','.join(
                '|'.join(f'{key}={item}' for key, item in entry.items())
                for entry in value)
            lines.append(f'{prefix.rstrip(".")}={rendered}')
        else:
            lines.append(f'{prefix.rstrip(".")}={",".join(str(item) for item in value)}')
    else:
        lines.append(f'{prefix.rstrip(".")}={value}')
    return lines


def lifecycle_text(entry):
    return (f"Last lifecycle: {entry['timestamp']} /orbi {' '.join(entry['argv'])} "
            f"user={entry['user']} result={entry['result']}")


def work_count_text(count):
    if count is None:
        return 'unknown'
    return f'{count}+' if count == HOST_WORK_LIMIT else str(count)


def worktree_usage_text(usage):
    return f"{usage['bytes']} bytes" if usage['bytes'] is not None else f"unavailable ({usage['reason']})"


def render_issue_status(ctx, document):
    def issue_text(issue):
        return f"#{issue['number']} {issue.get('title', '')} {issue['url']}"

    activity = document.get('activity', {})
    slots = activity.get('slots', {})
    active = []
    for unit, slot in slots.items():
        index = unit.partition('@')[2].removesuffix('.service')
        name = f'slot {index}' if index.isdecimal() else unit
        if slot.get('native_slot') is not None:
            name = f"unit {index}, native slot {slot['native_slot']}" if index.isdecimal() else (
                f"{unit}, native slot {slot['native_slot']}")
        if slot.get('issue'):
            phase = f", {slot['phase']}" if slot.get('phase') else ''
            active.append(f"{issue_text(slot['issue'])} ({name}{phase})")
        elif slot['state'] == 'active/issue unknown':
            active.append(f'{name} issue unknown')
    for holder in activity.get('native_holders', ()):
        if holder['unit'] is None:
            index = holder['native_slot'] if holder['native_slot'] is not None else 'unknown'
            active.append(f"{issue_text(holder)} (native slot {index}; worker mapping unknown: {holder['mapping_reason']})")
    if not active and activity.get('working', {}).get('value') is None:
        active.append('unknown')
    ctx.out.write(f"Active: {' | '.join(active) or 'none'}\n")
    queue = document.get('queue', {})
    candidate = queue.get('next_ready', {})
    label = candidate.get('state', 'unknown')
    if label == 'candidate':
        label = f"{issue_text(candidate['issue'])} ({candidate['priority']}, candidate)"
    elif candidate.get('reason'):
        head = f"#{candidate['blocked_at']}: " if 'blocked_at' in candidate else ''
        label += f" ({head}{candidate['reason']})"
    ctx.out.write(f"Next ready: {label}\n")
    for number, observation in queue.get('observations', {}).items():
        if observation['state'] == 'claimable':
            if observation.get('github_group') not in (None, 'ready'):
                ctx.out.write(f"  #{number} native claimable; Kit GitHub group: {observation['github_group']}\n")
            continue
        reasons = observation.get('reasons', ())
        detail = '; '.join(map(explain_reason_text, reasons))
        if not detail or observation['state'] == 'resume':
            detail = ': '.join(filter(None, (observation['reason'], detail)))
        ctx.out.write(f"  #{number} {observation['state']} ({observation['source']}): {detail}\n")
    explain = document.get('deployment', {}).get('native_coverage', {}).get('explain')
    if explain and not explain['complete']:
        ctx.out.write(f"Native issue coverage incomplete: {explain['reason']}\n")
    if limit := next((s['shared_worker_limit'] for s in slots.values() if 'shared_worker_limit' in s), None):
        ctx.out.write(f"Shared worker limit: {limit} across this user's capped deployments\n")


def explain_reason_text(reason):
    code = reason['code']
    if code == 'blocked_by':
        facts = ', '.join(f'#{n}' for n in reason['issues'])
    else:
        facts = ' '.join(f"{key}={value if value is not None else '-'}"
                         for key, value in reason.items() if key != 'code')
    return f'{code}: {facts}' if facts else code


def render_issue_explanation(ctx, view):
    if view['state'] != 'ok':
        ctx.out.write(f"Issue detail unavailable: {view['reason']}. "
                      "Check the selected deployment and GitHub access; status made no repairs.\n")
        return
    data = view['data']
    ctx.out.write(f"Issue #{data['issue']['number']} (native explain v{view['version']}):\n")
    if (claim := data['claim']) is not None:
        ctx.out.write('  claim: ' + ('claimable' if claim['claimable'] else 'not claimable') + '\n')
        reasons = claim['reasons']
    else:
        resume = data['resume']
        ctx.out.write(f"  resume: {resume['state']}\n")
        reasons = resume['reasons']
    for reason in reasons:
        ctx.out.write(f'    {explain_reason_text(reason)}\n')
    if data['resume'] is not None:
        keep = data['resume']['keep']
        worktree = 'present' if keep['worktree'] else 'absent'
        ctx.out.write(f"  keep: worktree={worktree} pr={keep['pr_url'] or '-'}\n")
    render_attempts(ctx, data['attempts'])


def render_attempts(ctx, attempts):
    if not attempts:
        ctx.out.write('  Recorded attempts: none\n')
        return
    ctx.out.write('  Recorded attempts (oldest first; PR links are not ownership or merge proof):\n')
    for row in attempts:
        line = (f"    by={row['by'] or '-'} run={row['run_id'] or '-'} "
                f"started={row['started_at'] or '-'} ended={row['ended'] or 'open'}")
        for key, label in (('reason_code', 'reason'), ('pr_url', 'pr'), ('review_rounds', 'review_rounds')):
            if row[key] is not None:
                line += f' {label}={row[key]}'
        ctx.out.write(line + '\n')


def render(ctx, document, json_mode, *, verbose=False):
    if json_mode:
        ctx.out.write(json.dumps(document, indent=2) + '\n')
        return
    if document.get('action') in READ_ACTIONS:
        return render_read(ctx, document)
    if document.get('action') == 'prune':
        if not document['candidates']:
            ctx.out.write('No verified stale user unit templates.\n')
        for row in document['candidates']:
            verb = 'Would remove' if document['dry_run'] else 'Removed'
            ctx.out.write(f"{verb} {', '.join(row['units'])} ({row['reason']}: {row['config']})\n")
        for repo in document['worktrees']:
            size = repo['bytes_freed'] if repo['bytes_freed'] is not None else 'unknown'
            ctx.out.write(f"{repo['repo']} ({repo['repo_dir']!r}): {len(repo['candidates'])} candidates, "
                          f"{len(repo['removed'])} removed, {len(repo['kept'])} kept; estimated bytes freed: {size}\n")
            if repo.get('reason'):
                ctx.out.write(f"  {repo['reason']}\n")
            for label, items in (('Would remove', repo['candidates'] if document['dry_run'] else []),
                                 ('Removed', repo['removed']), ('Kept', repo['kept'])):
                for item in items:
                    reason = item.get('reason') or item.get('size_reason')
                    note = f' ({reason})' if reason else ''
                    ctx.out.write(f"  {label} {item['path']!r} (#{item['issue']}){note}\n")
        if document['dry_run'] and (document['candidates'] or any(repo['candidates'] for repo in document['worktrees'])):
            ctx.out.write('Preview only. Use /orbi prune --apply to remove verified candidates.\n')
        return
    if document.get('action') == 'update' and document.get('scope') == 'host':
        ctx.out.write(f"Orbi update all: {document['status']}; coverage={document['coverage']['state']}\n")
        for row in document['deployments']:
            old = row['old_version'] or row['old_revision'] or 'unknown'
            new = row['new_version'] or row['new_revision'] or 'unknown'
            ctx.out.write(f"{row['config']}: {row['status']}; version {old} -> {new}; scheduling "
                          f"{row['scheduling_before']} -> {row['scheduling_after']}; "
                          f"version drift={row['version_drift']}\n")
            if error := row.get('error'):
                step = f" at {row['failed_step']}" if row['failed_step'] else ''
                ctx.out.write(f"  Error {error['code']}{step}: {error['message']}\n  Next: {error['fix']}\n")
        if document['coverage']['state'] != 'ok':
            ctx.out.write('Inspect /orbi status all --verbose for discovery gaps.\n')
        return
    if document.get('action') in ('set', 'update'):
        target = document.get('deployment', {}).get('config', document.get('target', 'unknown'))
        ctx.out.write(f"{document.get('repo', 'Orbi')}: {target}\n")
        if document['action'] == 'set' and 'needs_change' in document:
            choice = document['change']['new']
            result = 'Would select' if document['needs_change'] else 'Already selected'
            ctx.out.write(f"{result} {choice['pi_provider']}/{choice['pi_model']}. "
                          f"Scheduling unchanged ({document['scheduler_confirmation']}).\n")
            return
        if document.get('dry_run'):
            workers = ('wait for workers to finish' if any(step['step'] == 'wait_for_workers'
                       for step in document['steps']) else 'stop workers')
            ctx.out.write(f'Engine unchanged (preview). Disable timers, cancel queued starts, '
                          f'{workers}, then conditional sync/validation.\n')
            ctx.out.write('Scheduling: ' + ('leave stopped.' if document['activation'] == 'none' else
                                          'conditional activation after engine validation and existing-target technical checks.') + '\n')
            ctx.out.write('Next: Run the requested update without --dry-run when ready.\n')
        else:
            if change := document.get('change'):
                for key, value in change['new'].items():
                    ctx.out.write(f'{key}: {json.dumps(change["old"][key])} -> {json.dumps(value)}\n')
                if change['backup']:
                    ctx.out.write(f"Backup: {change['backup']}\n")
                if change.get('catalog_backup'):
                    ctx.out.write(f"Catalog backup: {change['catalog_backup']}\n")
            if document['stopped_services']:
                ctx.out.write("Stopped workers: " + ', '.join(document['stopped_services']) + '\n')
            ctx.out.write(f"Engine {document['engine_update']}: {document['deployment']['deployed_commit']}\n")
            ctx.out.write(f"Scheduling: {document['scheduler_confirmation']} (activation={document['activation']}).\n")
            ctx.out.write(f"Next: {document['next_action']}\n")
        return
    if document.get('scope') == 'host':
        if verbose:
            ctx.out.write(f"Host Orbi: coverage={document['coverage']['state']}; observed workers="
                          f"{document['totals']['observed_workers']} (not an absolute host total)\n")
            for row in document['rows']:
                model = (f" model={row['provider']}/{row['model']}" + (' (metered)' if row.get('metered') else '')
                         if row.get('provider') and row.get('model') else '')
                ctx.out.write(f"{row['manager'] or 'local-config'} {row['unit'] or row['binding']['config']} "
                              f"repo={row['repo'] or 'unknown'} Orbi={row['engine'].get('version') or 'unknown'} "
                              f"{row['kind']} timers={','.join(row.get('timers', {})) or 'none'} "
                              f"loaded={row['loaded']} installed={row['installed']} "
                              f"state={row['state']} scheduler={row['scheduler']} worker={row['worker']['state']} "
                              f"issue={row['worker'].get('issue', {}).get('url', 'unknown')} "
                              f"next={row['next_trigger'] or 'unknown'} binding={row['binding']['state']}{model}")
                if usage := row.get('worktree_usage'):
                    ctx.out.write(f' worktrees={worktree_usage_text(usage)}')
                ctx.out.write('\n')
                if row.get('last_lifecycle'):
                    ctx.out.write(lifecycle_text(row['last_lifecycle']) + '\n')
            for line in flatten(document['coverage'], 'coverage.'):
                ctx.out.write(line + '\n')
            for repo, count in document.get('work', {}).items():
                ctx.out.write(f"Work {' '.join(repo.splitlines())}: {work_count_text(count)}\n")
        else:
            render_host_compact(ctx, document)
        budget = document['github_budget']
        parts = []
        for key in ('graphql', 'rest'):
            value = budget[key]
            name = 'GraphQL' if key == 'graphql' else 'REST'
            parts.append(f"{name} {value['remaining']}/{value['limit']} (resets {value['reset']})"
                         if value is not None else f'{name} unknown')
        ctx.out.write('GitHub API budget: ' + '; '.join(parts) + '\n')
        if None in budget.values() or None in document.get('work', {}).values():
            ctx.out.write('For unavailable GitHub data, check gh auth status, repository access and connectivity.\n')
        for error in document.get('work_errors', {}).values():
            ctx.out.write(f"Work unknown: {error['message']}. Next: {error['fix']}.\n")
        for suggestion in document.get('suggestions', ()):
            ctx.out.write(suggestion + '\n')
        return
    if document.get('action') == 'version':
        engine = document['deployment']['engine']
        ctx.out.write(f"Repository: {document['repo']}\n")
        ctx.out.write(f"Orbi: {engine.get('version') or 'unknown'} "
                      f"revision={engine.get('revision') or 'unknown'} "
                      f"({engine['state']}; {engine.get('reason', engine.get('provenance'))})\n")
    already_running = document.get('status') == 'already-running'
    if (document.get('action') == 'status' or already_running) and 'repo' in document:
        if already_running:
            ctx.out.write('Already running\n')
        deployment = document['deployment']
        engine = deployment.get('engine', {})
        ctx.out.write(f"Repository: {document['repo']}\n")
        render_issue_status(ctx, document)
        if explanation := document.get('issue_explanation'):
            render_issue_explanation(ctx, explanation)
            document = {key: value for key, value in document.items() if key != 'issue_explanation'}
        ctx.out.write(f"Orbi: {engine.get('version') or 'unknown'} "
                      f"revision={engine.get('revision') or 'unknown'} "
                      f"({engine.get('state', 'unknown')}; {engine.get('provenance', 'no deployment metadata')})\n")
        if usage := deployment.get('worktree_usage'):
            ctx.out.write(f'Worktrees: {worktree_usage_text(usage)}\n')
        provider = deployment.get('provider', {})
        if provider.get('metered'):
            ctx.out.write(f"Model: {provider['provider']}/{provider['model']} (metered)\n")
        cli = engine.get('bootstrap_cli', {})
        ctx.out.write(f"Bootstrap CLI: {cli.get('version') or 'unknown'} "
                      f"({cli.get('state', 'unavailable')}; {cli.get('comparison', 'unknown')})\n")
        if effective := deployment.get('effective_config'):
            settings = (effective['data'] or {}).get('settings', {})
            values = '; '.join(f"{key}={entry['value'] if entry['value'] is not None else '-'} ({entry['source']})"
                               for key, entry in settings.items())
            provenance = (f"native config v{effective['version']}" if effective['origin'] == 'native'
                          else f"Kit fallback; {effective['state']}" if effective['origin'] == 'kit_policy'
                          else effective['state'])
            if effective['reason']:
                provenance += ': ' + effective['reason']
            ctx.out.write(f"Effective config ({provenance})" + (f": {values}" if values else '') + '\n')
            # The compact line owns these settings; do not print them again below.
            document = {**document, 'deployment': {k: v for k, v in deployment.items() if k != 'effective_config'}}
        inventory = document.get('scheduler', {}).get('inventory', {})
        counts = inventory.get('counts', {})
        working = document.get('activity', {}).get('working', {}).get('value')
        ctx.out.write(f"Scheduler: {document.get('deployment', {}).get('state', 'unavailable')} "
                      f"configured={document.get('deployment', {}).get('slots', 'unknown')} "
                      f"enabled={counts.get('enabled_timers', {}).get('value', 'unknown')} "
                      f"active={counts.get('active_timers', {}).get('value', 'unknown')} "
                      f"working={working if working is not None else 'unknown'}\n")
        if doctor := document.get('doctor'):
            verdict = doctor.get('verdict')
            if verdict == 'available':
                detail = [f"Doctor: {doctor['state']}"]
                for key, label in (('failed', 'failed'), ('unknown', 'unverified')):
                    if names := doctor[key]:
                        detail.append(f'{label}: ' + ', '.join(names))
                ctx.out.write('; '.join(detail) + '\n')
            elif verdict == 'unavailable':
                ctx.out.write(f"Doctor: {doctor['state']}; details unavailable\n")
            # Keep the existing flattened health fields without repeating the details.
            document = {**document, 'doctor': {key: doctor[key] for key in ('state', 'reason') if key in doctor}}
        if document.get('deployment', {}).get('last_lifecycle'):
            ctx.out.write(lifecycle_text(document['deployment']['last_lifecycle']) + '\n')
        for unit, slot in document.get('activity', {}).get('slots', {}).items():
            issue = slot.get('issue', {})
            identity = (f" #{issue['number']} {issue.get('title', '')} {issue['url']} "
                        f"run_id={slot.get('run_id', 'unknown')} phase={slot.get('phase', 'unknown')} "
                        f"last_activity={slot.get('last_activity', 'unknown')}" if issue else '')
            ctx.out.write(f"Slot {unit}: {slot['state']}{identity}\n")
        queue = document.get('queue', {})
        ctx.out.write(f"Queue: ready={len(queue['ready']) if 'ready' in queue else 'unknown'} "
                      f"pending={queue.get('pending_count', 'unknown')} "
                      f"({queue.get('state', 'unavailable')}; GitHub classifications)\n")
        orphans = document.get('orphaned_claims')
        if orphans:
            count = len(orphans['issues']) if orphans['state'] == 'ok' else 'unknown'
            ctx.out.write(f"Orphaned claims: {count}\n")
            for row in orphans['issues']:
                ctx.out.write(f"  #{row['number']} {row['url']} ({row['orphan']}): {row['next_action']}\n")
        load = document.get('host_load')
        if load:
            ctx.out.write(f"Host load: {load.get('load_1m', 'unknown')}/{load.get('cpus', 'unknown')} cpus "
                          f"({load['state']})\n")
    for line in flatten(document):
        ctx.out.write(line + '\n')


def render_host_compact(ctx, document):
    groups = {}
    unbound = []
    for row in document['rows']:
        if config := row['binding']['config']:
            groups.setdefault(config, []).append(row)
        elif row['kind'] == 'runner':
            unbound.append(row)
    coverage = document['coverage']
    manager_unavailable = any(item['state'] != 'ok' for item in coverage['managers'].values())
    unbound_busy = any(row['scheduler'] in DRAIN_STATES for row in unbound)
    header = (f"Host Orbi: coverage={coverage['state']}; "
              f"{len(groups)} deployments, {document['totals']['observed_workers']} observed workers")
    if unbound:
        header += f'; workers without a config: {len(unbound)} (--verbose to list)'
    ctx.out.write(header + '\n')
    for config, rows in sorted(groups.items()):
        first = rows[0]
        workers = [row for row in rows if row['kind'] == 'runner']
        busy = [row for row in workers if row['scheduler'] in DRAIN_STATES]
        timers = [timer for row in workers for timer in row.get('timers', {}).values()]
        scheduled = [timer for timer in timers if timer['state'] in ACTIVE_STATES]
        if busy:
            state = 'running'
        elif scheduled or any(row['state'] == 'idle' for row in workers):
            state = 'idle'
        elif (first['binding']['state'] != 'verified' or (not workers and (manager_unavailable or unbound_busy))
              or any(row['scheduler'] == 'unknown' for row in workers)
              or any(timer['state'] == 'unknown' for timer in timers)):
            state = 'unknown'
        else:
            state = 'stopped'
        issues = {row['worker'].get('issue', {}).get('number') for row in busy}
        numbers = [f'#{number}' for number in sorted(issues - {None})]
        if None in issues:
            numbers.append('unknown')
        # systemd's printed calendar timestamps start with a weekday; sort by date/time.
        next_run = min((timer['next_trigger'] for timer in scheduled
                        if re.match(r'^\S+ \d{4}-\d\d-\d\d ', timer['next_trigger'] or '')),
                       key=lambda stamp: stamp.split(' ', 1)[1], default='unknown')
        selection = '/'.join(first.get(key) or 'unknown' for key in ('provider', 'model', 'thinking'))
        if first.get('metered'):
            selection += ' (metered)'
        repos = first.get('repos', [])
        line = (f"{','.join(repos) or config} slots={len(busy)}/{first.get('max_concurrency', '?')} {selection} "
                f"state={state} issues={','.join(numbers) or '-'} next={next_run}")
        if usage := first.get('worktree_usage'):
            line += f' worktrees={worktree_usage_text(usage)}'
        if 'work' in document:
            counts = ','.join(work_count_text(document['work'].get(repo)) for repo in repos)
            line += f" work={counts or 'unknown'}"
        ctx.out.write(' '.join(line.splitlines()) + '\n')
    problems = coverage['problems']
    other = [p for p in problems if not p.get('non_orbi')]
    if count := len(problems) - len(other):
        ctx.out.write(f"coverage {coverage['state']}: {count} non-Orbi units unreadable (--verbose to list)\n")
    if other:
        first = other[0]
        reason, manager = first['reason'], first['manager']
        subject = f'{manager}: ' if manager and not reason.startswith(f'{manager}:') else ''
        detail = ' '.join((subject + reason).splitlines())
        more = f' (+{len(other) - 1} more)' if len(other) > 1 else ''
        ctx.out.write(f"coverage {coverage['state']}: {detail}{more} (--verbose for details and repair)\n")


def render_error(ctx, action, exc, json_mode):
    document = {'action': action,
                'error': {'code': exc.code, 'message': exc.message,
                          'fix': exc.fix, 'mutated': exc.mutated}, **exc.evidence}
    if json_mode:
        ctx.out.write(json.dumps(document, indent=2) + '\n')
    elif action in ('set', 'update'):
        ctx.err.write(f"Orbi {action}: {exc.evidence.get('target', 'unbound target')}\n")
        if action == 'set' and (backup := exc.evidence.get('change', {}).get('backup')):
            ctx.err.write(f'Backup: {backup}\n')
        if action == 'set' and (backup := exc.evidence.get('change', {}).get('catalog_backup')):
            ctx.err.write(f'Catalog backup: {backup}\n')
        if exc.evidence.get('engine_update') in {'updated', 'up_to_date'}:
            ctx.err.write('Engine validated; ' + (
                'start failed or remains unverified.\n'
                if exc.evidence.get('activation') in {'possible', 'started'} else
                'scheduling remains stopped or unverified.\n'))
        ctx.err.write(f"Engine: {exc.evidence.get('engine_update', 'not_applied')} "
                      f"revision={exc.evidence.get('engine_revision', 'unverified')}; "
                      f"activation: {exc.evidence.get('activation', 'none')}.\n")
        if exc.evidence.get('disabled_timers'):
            ctx.err.write("Disabled timers: " + ', '.join(exc.evidence['disabled_timers']) + '\n')
        if exc.evidence.get('stopped_services'):
            ctx.err.write("Stopped workers: " + ', '.join(exc.evidence['stopped_services']) + '\n')
        failed = exc.evidence.get('steps', [{}])[-1]
        if failed.get('unit'):
            ctx.err.write(f"Failed step: {failed['step']} ({failed['unit']}).\n")
        elif action == 'set' and failed.get('step'):
            ctx.err.write(f"Failed step: {failed['step']}.\n")
        ctx.err.write(f"Error {exc.code}: {exc.message}\nNext: {exc.fix}\n")
    else:
        ctx.err.write(f'error={exc.code} message={exc.message} fix={exc.fix} '
                      f'mutated={exc.mutated}\n')
        for line in flatten(exc.evidence):
            ctx.err.write(line + '\n')


# Host inventory is deliberately separate from repository selection and mutations.
HOST_DETAIL_LIMIT = 256
# Every installed/loaded unit gets one bounded probe to decide whether it is
# Orbi's; ordinary hosts have hundreds of unrelated units in the system manager.
FLEET_CLASSIFY_LIMIT = 2048
HOST_LIST_LIMIT = 8192
HOST_PROC = Path('/proc')
HOST_CGROUP = Path('/sys/fs/cgroup')


def host_read_failure(proc):
    # Classify, never relay scheduler stderr (it may contain private commands).
    return 'denied' if re.search(r'permission denied|access denied|not permitted',
                                 proc.stderr or '', re.I) else 'failed'


def host_problem(coverage, manager, reason, *, non_orbi=False,
                 fix='restore read access to local scheduler/config evidence and rerun status all; no sudo'):
    coverage['state'] = 'partial'
    problem = {'manager': manager, 'reason': reason, 'fix': fix}
    if non_orbi:
        problem['non_orbi'] = True  # No observed Orbi evidence, not proof of absence.
    coverage['problems'].append(problem)


def host_definition_dirs(ctx, manager):
    if manager == 'user':
        return [user_unit_dir(ctx), data_home(ctx) / 'systemd/user',
                Path('/etc/systemd/user'), Path('/run/systemd/user'), Path('/usr/lib/systemd/user')]
    return [Path('/etc/systemd/system'), Path('/run/systemd/system'),
            Path('/usr/local/lib/systemd/system'), Path('/usr/lib/systemd/system')]


def host_orbi_command(args):
    """Identify direct CLI/module execution without executing or exposing argv."""
    if not isinstance(args, list) or not args or not all(isinstance(a, str) for a in args):
        return {'orbi': False, 'runner': False, 'configs': []}
    if Path(args[0].lstrip('-+!:@')).name == 'orbi':
        tail = args[1:]
    elif len(args) >= 3 and Path(args[0]).name.startswith('python') and args[1] == '-m' and args[2] in {'orbi', 'orbi.runner'}:
        tail = args[3:]
    else:
        return {'orbi': False, 'runner': False, 'configs': []}
    refs, positionals = [], []
    index = 0
    while index < len(tail):
        arg = tail[index]
        if arg == '--config' and index + 1 < len(tail):
            index += 1
            refs.append(tail[index])
        elif arg.startswith('--config='):
            refs.append(arg.split('=', 1)[1])
        elif not arg.startswith('-'):
            positionals.append(arg)
        index += 1
    # Bare orbi is the delivery tick. Subcommands are not workers.
    return {'orbi': True, 'runner': not positionals and not any(a in {'--help', '-h', '--version'} for a in tail), 'configs': refs}


def host_resolve_configs(references, cwd=None, *, verify_paths=False):
    resolved = set()
    for value in references:
        if not value or '%' in value or '$' in value:
            continue  # unsupported expansion is not a verified binding
        candidate = Path(value)
        if not candidate.is_absolute():
            if not cwd or not Path(cwd).is_absolute():
                continue
            candidate = Path(cwd) / candidate
        if verify_paths:
            candidate = checked_path(candidate, 'unit config')
        try:
            resolved.add(str(candidate.resolve()))
        except (OSError, RuntimeError):
            # Retain an unreadable identity for host_configs instead of losing
            # healthy rows to a denied parent or a broken symlink chain.
            resolved.add(str(candidate.absolute()))
    return sorted(resolved)


def systemd_logical_lines(text):
    """Fold systemd.syntax(7) continuations, ignoring intervening comments."""
    lines, pending = [], []
    for line in text.removesuffix('\n').split('\n'):
        line = line.removesuffix('\r')
        if line.lstrip().startswith(('#', ';')):
            continue
        if (len(line) - len(line.rstrip('\\'))) % 2:
            pending.append(line[:-1])
        else:
            lines.append(' '.join([*pending, line]))
            pending.clear()
    if pending:
        # systemd still replaces the continuation marker at EOF.
        lines.append(' '.join(pending) + ' ')
    return '\n'.join(lines)


class UnitParseError(ValueError):
    """A tokenization failure, distinct from an unreadable metadata file."""


def host_definition(ctx, path, *, working_directory=None, instance=None, manager='user', user_home=None,
                    verify_paths=False, template=False, text=None):
    """Extract config references only; never return commands or environment contents."""
    text = systemd_logical_lines(bounded_text(path) if text is None else text)
    references = []
    try:
        for assignment in re.findall(r'^Environment=(.*)$', text, re.M):
            references.extend(token.partition('=')[2] for token in shlex.split(assignment)
                              if token.startswith('ORBI_CONFIG='))
        commands = [host_orbi_command(shlex.split(command))
                    for command in re.findall(r'^ExecStart=(.+)$', text, re.M)]
    except ValueError:
        raise UnitParseError('unit definition is unparsable') from None
    for command in commands:
        references.extend(command['configs'])
    runner = any(command['runner'] for command in commands)
    orbi = any(command['orbi'] for command in commands)
    directories = re.findall(r'^WorkingDirectory=(.+)$', text, re.M)
    cwd = working_directory or (directories[0].strip().strip('"\x27') if len(directories) == 1 else None)
    if not references and orbi and cwd and (Path(cwd) / 'orbi.toml').is_file():
        references.append(str(Path(cwd) / 'orbi.toml'))
    expanded = []
    for value in references:
        if template and re.search(r'%[iI]', str(Path(cwd or '.') / value)):
            continue  # A bare template has no instance-specific config to verify.
        # %h belongs to the manager, not the invoking user. Do not attribute a
        # system unit to the caller's home when the manager home is unobserved.
        if manager == 'user':
            value = value.replace('%h', str(user_home or home_dir(ctx)))
        if instance is not None:
            value = value.replace('%i', instance)
        expanded.append(value)
    return {'configs': host_resolve_configs(expanded, cwd, verify_paths=verify_paths), 'referenced': bool(expanded),
            'runner': runner, 'orbi': orbi, 'command': bool(commands)}


def host_plist(data):
    """Use the same config/worker evidence for installed and observable jobs."""
    command = host_orbi_command(data.get('ProgramArguments', [data.get('Program', '')]))
    references = list(command['configs'])
    config = data.get('EnvironmentVariables', {}).get('ORBI_CONFIG')
    if isinstance(config, str):
        references.append(config)
    cwd = data.get('WorkingDirectory')
    if not references and command['orbi'] and cwd and (Path(cwd) / 'orbi.toml').is_file():
        references.append(str(Path(cwd) / 'orbi.toml'))
    refs = host_resolve_configs(references, cwd)
    binding = ('conflicting' if len(refs) > 1 else 'verified' if refs else
               'unreadable' if references else 'unknown')
    return {'config': refs[0] if binding == 'verified' else None, 'configs': refs,
            'binding': binding, 'runner': command['runner'], 'orbi': command['orbi'],
            'command': bool(data.get('ProgramArguments') or data.get('Program'))}


def host_config_paths(ctx, coverage, *, include_cwd=True):
    paths = set()
    for folder in (data_home(ctx), config_home(ctx) / 'orbi'):
        try:
            if folder.is_dir():
                for index, child in enumerate(folder.iterdir()):
                    if index >= HOST_LIST_LIMIT:
                        host_problem(coverage, None, 'deployment config discovery truncated')
                        break
                    try:
                        path = child / 'orbi.toml'
                        if child.is_dir() and path.is_file():
                            paths.add(path)
                    except OSError:
                        host_problem(coverage, None, 'deployment config discovery unreadable: ' + str(child))
        except OSError:
            host_problem(coverage, None, 'deployment config discovery unreadable: ' + str(folder))
    for path in ((ctx.cwd / 'orbi.toml',) if include_cwd else ()) + (config_home(ctx) / 'orbi/orbi.toml',):
        try:
            if path.is_file():
                paths.add(path)
        except OSError:
            host_problem(coverage, None, 'deployment config discovery unreadable: ' + str(path))
    if ctx.env.get('ORBI_CONFIG'):
        paths.add(Path(ctx.env['ORBI_CONFIG']))
    return paths


def host_configs(ctx, paths, coverage):
    deployments = {}
    for candidate in sorted({Path(p) for p in paths}, key=str):
        key = str(candidate.absolute())
        try:
            path = candidate.resolve()
            key = str(path)
            if key in deployments:
                continue
            target = deployment_from(path, tomllib.loads(bounded_text(path)))
            summary = local_deployment_summary(ctx, target, metadata_only=True)
            provider, model = target.data.get('pi_provider'), target.data.get('pi_model')
            deployments[key] = {'binding': {'state': 'verified', 'config': key},
                                'last_lifecycle': last_lifecycle(target),
                                'repo': target.source_repos[0] if len(target.source_repos) == 1 else None,
                                'repos': list(target.source_repos), 'target': target, 'engine': summary['engine'],
                                'provider': provider, 'model': model,
                                'metered': bool(provider and model and
                                                provider_metered(ctx, target, provider, model) is not False),
                                'thinking': target.data.get('pi_thinking'), 'max_concurrency': target.max_concurrency}
        except (OSError, ValueError, UnicodeError, RuntimeError, ControlError):
            deployments[key] = {'binding': {'state': 'unreadable', 'config': key},
                                'repo': None, 'engine': {'state': 'unknown', 'version': None}}
            host_problem(coverage, None, 'unreadable or invalid deployment config: ' + key)
    return deployments


def host_linux(ctx, coverage, *, bindings=None):
    records, paths, worker_bindings = [], host_config_paths(ctx, coverage), {}
    for manager in ('user', 'system'):
        flag = '--' + manager
        evidence = {'state': 'ok', 'lists': {}, 'failures': {},
                    'fix': 'restore read access to this local manager and rerun status all; no sudo'}
        coverage['managers'][manager] = evidence
        loaded, installed, definitions = {}, {}, {}
        for command, destination, key in (('list-units', loaded, 'unit'),
                                           ('list-unit-files', installed, 'unit_file')):
            failure = 'invalid'
            try:
                proc = ctx.run(['systemctl', flag, command, '--type=service', '--type=timer',
                                '--all', '--no-pager', '--output=json'], allow_failure=True)
                if proc.returncode:
                    failure = host_read_failure(proc)
                    raise ValueError('unavailable listing')
                if len(proc.stdout) > 4 * 1024 * 1024:
                    raise ValueError('oversized listing')
                items = json.loads(proc.stdout)
                if not isinstance(items, list):
                    raise ValueError('invalid listing')
                if len(items) > HOST_LIST_LIMIT:
                    host_problem(coverage, manager, f'{command} exceeds {HOST_LIST_LIMIT} entries; truncated')
                for item in items[:HOST_LIST_LIMIT]:
                    name = item[key]
                    if not isinstance(name, str) or not name.endswith(('.service', '.timer')):
                        raise ValueError('invalid unit identity')
                    destination[Path(name).name] = item
                    if command == 'list-unit-files' and Path(name).is_absolute():
                        definitions[Path(name).name] = Path(name)
                evidence['lists'][command] = 'ok'
            except (ControlError, ValueError, KeyError, TypeError) as exc:
                if isinstance(exc, ControlError):
                    failure = exc.code
                evidence['state'] = 'denied' if failure == 'denied' else 'unavailable'
                evidence['lists'][command] = 'unavailable'
                evidence['failures'][command] = failure
                host_problem(coverage, manager, command + ' ' + failure + '; inventory unavailable, not empty')
        # Installed definitions can exist even when a manager is inaccessible.
        count = 0
        for folder in host_definition_dirs(ctx, manager):
            try:
                if not folder.exists():
                    continue
                for path in sorted(folder.iterdir()):
                    if path.suffix not in ('.service', '.timer'):
                        continue
                    count += 1
                    if count > HOST_LIST_LIMIT:
                        break
                    definitions.setdefault(path.name, path)
            except OSError:
                host_problem(coverage, manager, 'installed definition directory unreadable: ' + str(folder))
        if count > HOST_LIST_LIMIT:
            host_problem(coverage, manager, 'installed definition scan truncated')
        masked_templates = {name for name, item in installed.items()
                            if name.endswith(('@.service', '@.timer')) and item.get('state') in {'masked', 'masked-runtime'}}
        metadata = {}
        unparsable = set()
        for name, path in definitions.items():
            if name in masked_templates:
                continue
            try:
                item = host_definition(ctx, path, manager=manager, template=name.endswith(('@.service', '@.timer')))
                if 'orbi' in name.lower() or item['configs'] or item['orbi']:
                    metadata[name] = item
                    installed.setdefault(name, {'state': 'unknown'})
                    paths.update(item['configs'])
            except (UnitParseError, UnicodeError):
                unparsable.add(name)
                if 'orbi' in name.lower():
                    metadata[name] = {'configs': [], 'unreadable': True}
            except (OSError, ValueError):
                if 'orbi' in name.lower():
                    metadata[name] = {'configs': [], 'unreadable': True}
                    if not name.endswith(('@.service', '@.timer')):
                        host_problem(coverage, manager, 'installed definition unreadable: ' + name)
        for name in definitions:
            if name.endswith('.timer') and name[:-6] + '.service' in metadata:
                metadata.setdefault(name, {'configs': [], 'runner': False})
        # Detail listed loaded/installed units (also arbitrary names), and local
        # definitions. Only Orbi/config-evidenced units survive the output filter.
        # An `alias` unit file is a second name for a unit already listed; `show`
        # reports the real unit's Id for it, so it is not a unit of its own.
        aliases = {n for n, item in installed.items() if isinstance(item, dict) and item.get('state') == 'alias'}
        names = sorted(set(loaded) | (set(installed) - aliases) | set(metadata))
        templates = {n for n in names if n.endswith(('@.service', '@.timer'))}
        query_names = [n for n in names if n not in templates]
        # The same per-manager cap as the fleet refresh: a normal host has a few hundred units.
        if len(query_names) > FLEET_CLASSIFY_LIMIT:
            host_problem(coverage, manager, f'unit detail limit {FLEET_CLASSIFY_LIMIT}; remaining identities unobserved')
            query_names = sorted(query_names, key=lambda n: ('orbi' not in n.lower() and n not in metadata, n))[:FLEET_CLASSIFY_LIMIT]
        # A bare template has no runtime properties; inspect its fragment instead.
        details = {name: {} for name in names if name in templates}
        failures = {}
        for name in query_names:
            values = {}
            failure = 'invalid'
            try:
                proc = ctx.run(['systemctl', flag, 'show', name,
                                *[arg for prop in ('Id', 'LoadState', 'ActiveState', 'SubState', 'Result',
                                                  'MainPID', 'InvocationID', 'ControlGroup', 'WorkingDirectory', 'FragmentPath',
                                                  'DropInPaths', 'UnitFileState', 'Unit', 'Triggers',
                                                  'LastTriggerUSec', 'NextElapseUSecRealtime') for arg in ('-p', prop)]],
                               allow_failure=True)
                if proc.returncode or len(proc.stdout) > 65536:
                    failure = host_read_failure(proc) if proc.returncode else 'oversized'
                    raise ValueError('unavailable details')
                values = dict(line.split('=', 1) for line in proc.stdout.splitlines() if '=' in line)
                if values.get('Id') != name:
                    raise ValueError('missing unit identity')
            except (ControlError, ValueError) as exc:
                failures[name] = exc.code if isinstance(exc, ControlError) else failure
            details[name] = values
        names = sorted(details)
        for name, values in details.items():
            # Read actual fragments/drop-ins; do not trust basename or unit_name.
            refs, unreadable, runner, referenced, command, orbi = set(), False, False, False, False, False
            fragment = values.get('FragmentPath') or definitions.get(name)
            masked_template = name in masked_templates
            sources = [str(fragment)] if fragment and not masked_template else []
            try:
                sources.extend(shlex.split(values.get('DropInPaths', '')))
            except ValueError:
                unparsable.add(name)
                unreadable = True
            for source in sources:
                try:
                    instance = name.split('@', 1)[1].rsplit('.', 1)[0] if '@' in name and '@.' not in name else None
                    item = host_definition(ctx, source, working_directory=values.get('WorkingDirectory'),
                                           instance=instance, manager=manager, template=name in templates)
                    refs.update(item['configs'])
                    runner |= item['runner']
                    command |= item['command']
                    orbi |= item['orbi']
                    referenced |= item['referenced']
                except (UnitParseError, UnicodeError):
                    unparsable.add(name)
                    unreadable = True
                except (OSError, ValueError):
                    unreadable = True
            if not sources and name in metadata and not masked_template:
                refs.update(metadata[name]['configs'])
                unreadable = metadata[name].get('unreadable', False)
            if name in templates and not masked_template and (not sources or unreadable):
                if name not in unparsable:
                    failures[name] = 'template fragment unreadable'
                unreadable = True
            paths.update(refs)
            metadata[name] = {'configs': sorted(refs), 'unreadable': unreadable,
                              'runner': runner, 'referenced': referenced, 'command': command, 'orbi': orbi}
        for name in sorted(unparsable):
            host_problem(coverage, manager, f'{manager}:{name}: unit definition is unparsable',
                         fix='inspect and correct the named unit definition, then rerun status all')
        relevant = {n for n in names if 'orbi' in n.lower() or metadata[n]['configs'] or metadata[n]['orbi']}
        relevant.update(n for n in names if n.endswith('.timer') and
                        (details[n].get('Unit') or details[n].get('Triggers') or n[:-6] + '.service') in relevant)
        for name, failure in failures.items():
            # An unreadable arbitrary unit still cannot certify complete coverage.
            reason = failure if name in templates else 'unit details ' + failure
            host_problem(coverage, manager, reason + ': ' + name, non_orbi=name not in relevant)
        # Pair by exact service identity/explicit timer target, not slot number.
        pairs = {}
        for name in sorted(relevant):
            if name.endswith('.timer'):
                target = details[name].get('Unit') or details[name].get('Triggers') or name[:-6] + '.service'
                if not re.fullmatch(r'[^\s/]+\.service', target):
                    target = name
            else:
                target = name
            pairs.setdefault(target, []).append(name)
        for unit, members in pairs.items():
            service = details.get(unit, {})
            timer_names = [n for n in members if n.endswith('.timer')]
            timer = next((n for n in timer_names if
                          (details[n].get('ActiveState') or loaded.get(n, {}).get('active')) in ACTIVE_STATES),
                         next(iter(timer_names), None))
            timer_values = details.get(timer, {})
            refs = sorted({p for n in members for p in metadata[n]['configs']})
            unreadable = any(metadata[n].get('unreadable') for n in members)
            unresolved = any(metadata[n].get('referenced') and not metadata[n]['configs'] for n in members)
            binding = 'conflicting' if len(refs) > 1 else 'unreadable' if unreadable or unresolved else 'verified' if refs else 'unknown'
            # Template fragment failures already have a per-unit diagnostic above.
            if binding == 'conflicting' or unresolved or any(
                    metadata[n]['unreadable'] for n in members if n not in templates):
                host_problem(coverage, manager, binding + ' config binding: ' + unit)
            kind = ('template' if '@.' in unit else 'timer' if unit.endswith('.timer') else
                    'runner' if metadata.get(unit, {}).get('runner') or
                    (not metadata.get(unit, {}).get('command') and
                     re.fullmatch(r'orbi(?:-[^@]+)?@[^.]+\.service', unit)) else 'nonrunner')
            state = service.get('ActiveState') or loaded.get(unit, {}).get('active')
            # show can load an installed definition as a side effect of inspection.
            # The bulk snapshot, not LoadState from that later read, establishes presence.
            is_loaded = (unit in loaded if evidence['lists'].get('list-units') == 'ok' else
                         True if unit in loaded else None)
            if not state:
                state = 'unloaded' if evidence['lists'].get('list-units') == 'ok' else 'unknown'
            worker = {'state': ('active/issue unknown' if state == 'active' else
                                'starting' if state in {'activating', 'reloading'} else
                                'draining' if state == 'deactivating' else
                                'idle' if state in INACTIVE_STATES else 'unknown')}
            timer_state = timer_values.get('ActiveState') or loaded.get(timer, {}).get('active', 'unknown')
            scheduled = timer_state in ACTIVE_STATES
            observed_state = ('running' if state == 'active' else worker['state'] if state in {'activating', 'reloading', 'deactivating'}
                              else 'idle' if state == 'inactive' and scheduled else
                              'stopped' if state == 'inactive' and (not timer or timer_state == 'inactive') else state)
            if kind != 'runner':
                worker = {'state': 'not a worker'}
            elif state == 'active':
                worker_bindings[manager, unit] = service
            timers = {n: {'state': details[n].get('ActiveState') or loaded.get(n, {}).get('active', 'unknown'),
                          'enabled': details[n].get('UnitFileState', 'unknown'),
                          'next_trigger': details[n].get('NextElapseUSecRealtime') or None}
                      for n in members if n.endswith('.timer')}
            record = {'manager': manager, 'unit': unit, 'timer': timer, 'timers': timers, 'kind': kind,
                      'state': observed_state,
                      'loaded': is_loaded, 'installed': any(n in installed or n in definitions for n in members),
                      'scheduler': state, 'timer_state': timer_state,
                      'timer_enabled': timer_values.get('UnitFileState', 'unknown'),
                      'next_trigger': timer_values.get('NextElapseUSecRealtime') or None,
                      'binding': {'state': binding, 'config': refs[0] if binding == 'verified' else None},
                      'worker': worker}
            records.append(record)
            if bindings is not None:
                for config in refs:
                    bindings.setdefault(config, []).append(record)
    return records, paths, worker_bindings


def host_darwin(ctx, coverage):
    rows, paths = [], host_config_paths(ctx, coverage)
    for manager, folders in ((f'gui/{os.getuid()}', [Path(ctx.env['ORBI_UNIT_DIR']) if ctx.env.get('ORBI_UNIT_DIR') else home_dir(ctx) / 'Library/LaunchAgents', Path('/Library/LaunchAgents')]),
                             (f'user/{os.getuid()}', []),
                             ('system', [Path('/Library/LaunchDaemons')])):
        evidence = {'state': 'ok', 'fix': 'restore read access to the local launchd domain and rerun status all; no sudo'}
        coverage['managers'][manager] = evidence
        labels, definitions, listed_labels = set(), {}, set()
        try:
            proc = ctx.run(['launchctl', 'print', manager], allow_failure=True)
            if proc.returncode:
                evidence['state'] = host_read_failure(proc)
                raise ValueError('domain unavailable')
            if len(proc.stdout) > 4 * 1024 * 1024:
                raise ValueError('oversized domain')
            # launchctl print is human output, not a stable machine schema. Only
            # accept label-shaped rows from its services table; malformed tables
            # leave coverage unknown rather than proving an empty manager.
            tables = re.findall(r'^\s*services = \{\n(.*?)^\s*\}', proc.stdout, re.M | re.S)
            if len(tables) != 1:
                raise ValueError('domain table unavailable')
            for line in tables[0].splitlines():
                fields = line.split()
                if fields and re.fullmatch(r'[\w.-]+', fields[-1]):
                    listed_labels.add(fields[-1])
                    if 'orbi' in fields[-1].lower():
                        labels.add(fields[-1])
        except (ControlError, ValueError):
            if evidence['state'] != 'denied':
                evidence['state'] = 'unavailable'
            host_problem(coverage, manager, 'launchd domain listing ' + evidence['state'])
        for folder in folders:
            try:
                if not folder.exists():
                    continue
                installed_paths = sorted(p for p in folder.iterdir() if p.suffix == '.plist')
                if len(installed_paths) > HOST_LIST_LIMIT:
                    host_problem(coverage, manager, 'installed plist discovery truncated')
                for path in installed_paths[:HOST_LIST_LIMIT]:
                    try:
                        data = plistlib.loads(bounded_bytes(path))
                        label = data.get('Label')
                        item = host_plist(data)
                        if not isinstance(label, str) or not ('orbi' in label.lower() or item['configs'] or item['orbi']):
                            continue
                        definitions[label] = item
                        labels.add(label)
                        paths.update(item['configs'])
                        if item['binding'] in {'conflicting', 'unreadable'}:
                            host_problem(coverage, manager, item['binding'] + ' plist config binding: ' + label)
                    except (OSError, ValueError, ExpatError, TypeError, AttributeError):
                        if 'orbi' in path.name.lower():
                            host_problem(coverage, manager, 'unreadable plist: ' + str(path))
                            rows.append({'manager': manager, 'unit': str(path), 'timer': None,
                                         'kind': 'definition', 'loaded': None, 'installed': True,
                                         'scheduler': 'unknown', 'state': 'unknown', 'next_trigger': None,
                                         'binding': {'state': 'unreadable', 'config': None},
                                         'worker': {'state': 'unknown'}})
            except OSError:
                host_problem(coverage, manager, 'installed plist directory unreadable: ' + str(folder))
        candidates = labels | listed_labels
        if len(candidates) > HOST_DETAIL_LIMIT:
            host_problem(coverage, manager, 'launchd detail limit; remaining jobs unobserved')
        for label in sorted(candidates, key=lambda label: (label not in labels, label))[:HOST_DETAIL_LIMIT]:
            state, loaded = 'unknown', True if label in listed_labels else None
            definition = definitions.get(label, {})
            config, binding = definition.get('config'), definition.get('binding', 'unknown')
            runner = definition.get('runner', False) or (not definition.get('command') and '.runner.' in label)
            try:
                proc = ctx.run(['launchctl', 'print', manager + '/' + label], allow_failure=True)
                if proc.returncode == 0 and len(proc.stdout) <= 65536:
                    loaded = True
                    # The loaded job can come from a different plist with the same
                    # label. Only its observed definition can bind the live repo.
                    job_paths = re.findall(r'^\s*path = (.+)$', proc.stdout, re.M)
                    if len(job_paths) != 1:
                        config, binding = None, 'unknown'
                    else:
                        try:
                            actual = plistlib.loads(bounded_bytes(job_paths[0]))
                            item = host_plist(actual)
                            runner = item['runner'] or (not item['command'] and '.runner.' in label)
                            paths.update(item['configs'])
                            if actual.get('Label') != label:
                                config, binding = None, 'unknown'
                            elif config and item['config'] and config != item['config']:
                                config, binding = None, 'conflicting'
                            else:
                                config, binding = item['config'], item['binding']
                            if binding in {'conflicting', 'unreadable'}:
                                host_problem(coverage, manager, binding + ' loaded/installed plist binding: ' + label)
                        except (OSError, ValueError, ExpatError, TypeError, AttributeError):
                            config, binding = None, 'unreadable'
                            host_problem(coverage, manager, 'loaded plist unreadable: ' + label)
                    states = re.findall(r'^\s*state = ([a-z ]+)$', proc.stdout, re.M)
                    if len(states) == 1:
                        state = ('active' if states[0] == 'running' else
                                 'inactive' if states[0] in {'not running', 'waiting'} else 'unknown')
                    exits = re.findall(r'^\s*last exit code = ([0-9]+)$', proc.stdout, re.M)
                    if state == 'inactive' and len(exits) == 1 and int(exits[0]) != 0:
                        state = 'failed'
                elif evidence['state'] == 'ok' and label not in listed_labels:
                    # Domain listing succeeded and this job is absent there.
                    loaded = False
                    state = 'unloaded'
                else:
                    host_problem(coverage, manager, 'job state unavailable: ' + label, non_orbi=label not in labels)
            except ControlError:
                host_problem(coverage, manager, 'job state unavailable: ' + label, non_orbi=label not in labels)
            if label not in labels and not config:
                continue
            if loaded is not False and state == 'unknown':
                host_problem(coverage, manager, 'job state unknown: ' + label)
            rows.append({'manager': manager, 'unit': label, 'timer': None,
                         'kind': 'runner' if runner else 'nonrunner',
                         'loaded': loaded, 'installed': label in definitions, 'scheduler': state,
                         'state': 'running' if state == 'active' else 'idle' if state == 'inactive' else state,
                         'next_trigger': None, 'binding': {'state': binding,
                                                         'config': str(Path(config).resolve()) if config else None},
                         'worker': {'state': 'not a worker' if not runner else 'active/issue unknown' if state == 'active' else
                                    'idle' if state in INACTIVE_STATES else 'unknown'}})
    return rows, paths


# Installer-only inventory is stricter than the observational `status all`.
# Never interpret incomplete evidence as an empty fleet; disclose any offline
# non-lingering accounts whose definition folders could not be read.
@dataclasses.dataclass(frozen=True)
class FleetManager:
    name: str
    flags: tuple
    uid: int
    home: Path

    def call(self, ctx, verb, *args, probe_greeter=False):
        env = {key: value for key, value in ctx.env.items() if not key.startswith(
            ('DBUS_', 'SYSTEMD_'))}
        env.update(LC_ALL='C', XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}')
        # Unlike a probe, start waits for unit startup including Orbi's bounded
        # ExecStartPre steps; stop waits for the manager's termination sequence.
        timeout = MUTATION_TIMEOUT if verb in {'start', 'stop', 'enable', 'disable'} else PROBE_TIMEOUT
        proc = ctx.run(['systemctl', *self.flags, '--no-ask-password', verb, *args],
                       env=env, timeout=timeout, allow_failure=True)
        if proc.returncode:
            if (probe_greeter and verb == 'list-units' and not proc.stdout.strip()
                    and host_read_failure(proc) == 'denied'):
                return None
            subject = ' '.join(str(arg) for arg in args if not str(arg).startswith('-'))
            fleet_refuse(f'{self.name}: {verb} {host_read_failure(proc)}'
                         + (f' ({subject})' if subject else ''))
        return proc.stdout


def fleet_refuse(message, *, fix=None):
    raise ControlError('installer_fleet_hold', message, fix=fix)


def fleet_managers(ctx):
    uid, home = os.getuid(), home_dir(ctx)
    managers = [FleetManager('system', ('--system',), 0, Path('/root')),
                FleetManager('user', ('--user',), uid, home)]
    # The caller bus alone is not coverage. Check local accounts for installed
    # evidence and /run/user for live managers, including users with custom XDG paths.
    accounts = ctx.run(['getent', '-s', 'files', 'passwd']).stdout.splitlines()
    try:
        active = {int(p.name) for p in Path('/run/user').iterdir() if p.name.isdecimal()}
    except FileNotFoundError:
        active = set()
    except (OSError, ValueError) as error:
        fleet_refuse(f'cannot verify running user managers ({type(error).__name__})')
    if len(accounts) > HOST_LIST_LIMIT or len(active) > HOST_DETAIL_LIMIT:
        fleet_refuse('local account coverage exceeds the inventory limit')
    known = {uid}
    not_checked = []
    lingering = None
    for row in accounts:
        fields = row.split(':')
        if len(fields) != 7 or not fields[2].isdecimal() or not Path(fields[5]).is_absolute():
            fleet_refuse('local account inventory is unreadable')
        name, other_uid, other_home, shell = fields[0], int(fields[2]), Path(fields[5]), fields[6]
        if other_uid == uid:
            continue
        if other_uid in known or not re.fullmatch(r'[a-zA-Z0-9_.-]+', name):
            fleet_refuse('ambiguous local account identity')
        known.add(other_uid)
        manager = FleetManager(f'user:{name}', ('--user', f'--machine={name}@.host'),
                               other_uid, other_home)
        live = other_uid in active
        evidence = fleet_offline_user_evidence(ctx, manager, live=live)
        # Some greeters have a readable system directory as their home, but a
        # private bus. Only empty or absent unit directories qualify here.
        if (live and evidence is False and 0 < other_uid < login_uid_min() and shell in NOLOGIN_SHELLS
                and manager.call(ctx, 'list-units', '--no-pager', '--no-legend', '--type=service,timer',
                                 probe_greeter=True) is None):
            not_checked.append((name, True, True))
            continue
        if evidence is None:
            system = other_uid < login_uid_min()
            if not live:
                if lingering is None:
                    try:
                        lingering = {p.name for p in Path('/var/lib/systemd/linger').iterdir()}
                    except (OSError, ValueError) as error:
                        fleet_refuse(f'{manager.name}: cannot verify linger state ({type(error).__name__})')
                if name not in lingering:
                    not_checked.append((name, system, False))
                    continue
            elif system and other_uid != 0 and shell in NOLOGIN_SHELLS:
                # A display-manager greeter (sddm, gdm, lightdm) runs a user manager under a
                # non-login service account whose home is private. Nobody signs in there to
                # install Orbi, and it cannot be inspected without root: disclose, do not hold.
                not_checked.append((name, system, True))
                continue
            fleet_refuse(f'{manager.name}: cannot verify installed definitions (PermissionError)')
        if live or evidence:
            managers.append(manager)
    if active - known:
        fleet_refuse('unidentified local user managers: ' + ', '.join(map(str, sorted(active - known))))
    return tuple(managers), tuple(sorted(not_checked))


NOLOGIN_SHELLS = frozenset({'/usr/sbin/nologin', '/sbin/nologin', '/usr/bin/nologin',
                            '/bin/false', '/usr/bin/false'})


def login_uid_min():
    """The first login UID (login.defs UID_MIN); accounts below it are system accounts."""
    try:
        for line in Path('/etc/login.defs').read_text().splitlines():
            fields = line.split()
            if fields[:1] == ['UID_MIN'] and len(fields) > 1 and fields[1].isdecimal():
                return int(fields[1])
    except OSError:
        pass
    return 1000


def fleet_offline_user_evidence(ctx, manager, *, live):
    """True for installed evidence (any entry if live), False for none, None for denied listing."""
    unreadable = False
    for relative in ('.config/systemd/user.control', '.config/systemd/user', '.local/share/systemd/user'):
        folder = manager.home / relative
        try:
            paths = folder.iterdir()
            if live:
                if next(paths, None) is not None:
                    return True  # Include drop-ins and links. Inspect through the live manager.
                continue
            for index, path in enumerate(paths):
                if index >= HOST_LIST_LIMIT:
                    fleet_refuse(f'{manager.name}: installed definitions exceed inventory limit')
                if path.suffix not in {'.timer', '.service'}:
                    continue
                try:
                    if path.is_symlink() and path.resolve() == Path('/dev/null'):
                        continue
                    item = host_definition(ctx, path, manager='user', user_home=manager.home)
                except ValueError:
                    fleet_refuse(f'{manager.name}:{path.name}: unit definition is unparsable')
                except FileNotFoundError:
                    continue  # missing unit or dangling symlink, not an empty folder
                except PermissionError:
                    fleet_refuse(f'{manager.name}: cannot verify installed definitions (PermissionError)')
                if item['orbi'] or item['referenced']:
                    if unreadable:
                        fleet_refuse(f'{manager.name}: cannot verify installed definitions (PermissionError)')
                    return True
        except FileNotFoundError:
            continue
        except PermissionError:
            unreadable = True  # still look for readable Orbi evidence in the other folders
        except (OSError, ValueError) as error:
            fleet_refuse(f'{manager.name}: cannot verify installed definitions ({type(error).__name__})')
    return None if unreadable else False


def fleet_jobs(ctx, manager):
    text = manager.call(ctx, 'list-jobs', '--no-legend', '--no-pager', '--full')
    try:
        return parse_list_jobs(text, limit=HOST_LIST_LIMIT)
    except ValueError:
        fleet_refuse(f'{manager.name}: pending jobs are unreadable or exceed the limit')


def fleet_listing(ctx, manager, verb):
    text = manager.call(ctx, verb, '--type=service,timer', '--all', '--no-pager',
                        '--no-legend', '--full', '--plain')
    # Use the full-width UNIT column; the rest of list-units includes a free-text
    # description. No legend or state glyphs are part of an inventory row.
    names = set()
    if len(text) > 4 * 1024 * 1024:
        fleet_refuse(f'{manager.name}: {verb} inventory exceeds the limit')
    for line in text.splitlines():
        fields = line.split()
        if not fields:
            continue
        if (len(fields) < (4 if verb == 'list-units' else 2) or len(names) >= HOST_LIST_LIMIT
                or not FLEET_UNIT_NAME.fullmatch(fields[0]) or fields[0] in names):
            fleet_refuse(f'{manager.name}: {verb} returned invalid or oversized inventory')
        names.add(fields[0])
    return names


FLEET_UNIT_NAME = re.compile(r'(?!-)[a-zA-Z0-9_.:@\\-]+\.(?:service|timer)')
FLEET_UNIT_PROPS = ('Id', 'Names', 'LoadState', 'ActiveState', 'SubState', 'FragmentPath', 'DropInPaths', 'NeedDaemonReload',
                    'WorkingDirectory', 'User', 'DynamicUser', 'Environment', 'EnvironmentFiles',
                    'UnsetEnvironment', 'PassEnvironment', 'ExecCondition', 'ExecStartPre', 'ExecStart', 'ExecStartPost',
                    'ExecStop', 'ExecStopPost',
                    'UnitFileState', 'Unit', 'Triggers', 'TriggeredBy', 'Type', 'Result',
                    'ExecMainStartTimestampMonotonic', 'ExecMainStatus', 'ConditionResult',
                    'CanStart', 'CanStop', 'KillMode', 'SendSIGKILL', 'PartOf', 'ConsistsOf', 'BoundBy', 'RequiredBy',
                    'PropagatesStopTo', 'OnFailure', 'OnSuccess', 'Upholds', 'UpheldBy',
                    'Requires', 'Requisite', 'Wants', 'WantedBy', 'BindsTo', 'Conflicts', 'ConflictedBy')


FLEET_UNIT_LIST_PROPS = frozenset({
    'PartOf', 'ConsistsOf', 'BoundBy', 'RequiredBy', 'PropagatesStopTo', 'OnFailure', 'OnSuccess',
    'Upholds', 'UpheldBy', 'Requires', 'Requisite', 'Wants', 'WantedBy', 'BindsTo', 'Conflicts',
    'ConflictedBy', 'DropInPaths', 'Names', 'TriggeredBy'})


def fleet_unit(ctx, manager, name):
    if not FLEET_UNIT_NAME.fullmatch(name):
        fleet_refuse(f'{manager.name}: invalid installed or queued unit identity')
    text = manager.call(ctx, 'show', '--all', *('-p' + prop for prop in FLEET_UNIT_PROPS), name)
    values = {}
    for line in text.splitlines():
        key, sep, value = line.partition('=')
        if sep:
            values[key] = values[key] + '\n' + value if key in values else value
    if (len(text) > 65536 or not FLEET_UNIT_NAME.fullmatch(values.get('Id', ''))
            or not values.get('LoadState')):
        fleet_refuse(f'{manager.name}: cannot verify identity of {name}')
    return values


# The reviewed nonblocking, 16-slot launcher is reproduced in tests/fixtures/orbi-cap.
# Never execute a discovered wrapper to establish its identity.
FLEET_CAP_SHA256 = 'cec64e91eb6f50d105fda6f158206fdd89efef8628c2e5ba80d249defc6896a8'
FLEET_RUNTIME_ROOT = Path('/run/user')
FLEET_CAP_HEADER = (b'[Service]\nExecStart=\nExecStart=%h/.local/libexec/orbi-cap %h/.local/bin/orbi\n')
FLEET_CAP_DROPIN = FLEET_CAP_HEADER + b'CPUQuota=150%\nMemoryHigh=12G\n'


def fleet_cap_dropin(data):
    """Return the configured CPU quota only for a verified launcher and limits."""
    if not data.startswith(FLEET_CAP_HEADER):
        return False
    rest = data[len(FLEET_CAP_HEADER):]
    if not rest.endswith(b'\n'):
        return False
    limits = {}
    for line in rest.splitlines():
        key, sep, value = line.partition(b'=')
        if not sep or key in limits or key not in {b'CPUQuota', b'MemoryHigh'}:
            return False
        limits[key] = value
    if (set(limits) != {b'CPUQuota', b'MemoryHigh'}
            or not re.fullmatch(rb'[1-9][0-9]{0,3}%', limits[b'CPUQuota'])
            or not re.fullmatch(rb'[1-9][0-9]*(?:\.[0-9]+)?[KMGT]?', limits[b'MemoryHigh'])):
        return False
    return limits[b'CPUQuota']


def fleet_worker_cap(ctx, manager, name, values, path):
    """Bind a single, exact user worker override to the normal Orbi bootstrap."""
    home = home_dir(ctx)
    template = user_unit_dir(ctx) / (name.partition('@')[0] + '@.service')
    wrapper = home / '.local/libexec/orbi-cap'
    bootstrap = home / '.local/bin/orbi'
    label = f'{manager.name}:{name}'
    if (manager.flags != ('--user',) or manager.uid != os.getuid() or manager.home != home
            or not re.fullmatch(r'orbi-[a-z0-9-]+@[1-9][0-9]*\.service', name)
            or values.get('Type') != 'simple' or values.get('FragmentPath') != str(template)
            or path != template.with_suffix('.service.d') / '90-local-load-limit.conf'
            or fleet_exec(values) != ((str(wrapper), f'{wrapper} {bootstrap}'),)
            or re.findall(r'^ExecStart=(.*)$', bounded_text(template), re.M) != ['%h/.local/bin/orbi']):
        fleet_refuse(f'{label}: unverified orbi-cap worker command or template')
    override = fleet_owned_fragment(path, manager.uid)
    quota = fleet_cap_dropin(override[-1])
    if override[3] != manager.uid or not quota:
        fleet_refuse(f'{label}: unverified orbi-cap load-limit override')
    runtime = fleet_cap_quota_path(manager, name)
    if runtime in map(Path, shlex.split(values.get('DropInPaths', ''))):
        # systemctl set-property --runtime may repeat, but not change, this worker's quota.
        binding = fleet_owned_fragment(runtime, manager.uid)
        lines = [line for line in binding[-1].split(b'\n') if line and not line.startswith(b'#')]
        if (binding[3] != manager.uid or b'\\' in binding[-1]
                or lines != [b'[Service]', b'CPUQuota=' + quota]):
            fleet_refuse(f'{label}: unverified orbi-cap runtime quota')
    try:
        with fleet_open_repair_fragment(wrapper) as fd:
            info = os.fstat(fd)
            if (stat.S_ISREG(info.st_mode) and info.st_uid == manager.uid and info.st_nlink == 1
                    and stat.S_IMODE(info.st_mode) == 0o700 and info.st_size <= 4096
                    and hashlib.sha256(os.read(fd, 4097)).hexdigest() == FLEET_CAP_SHA256):
                return (wrapper, info.st_dev, info.st_ino)
    except OSError:
        pass
    fleet_refuse(f'{label}: orbi-cap launcher is missing, unsafe or differs from the reviewed version')


def fleet_cap_quota_path(manager, name):
    return FLEET_RUNTIME_ROOT / str(manager.uid) / 'systemd/user.control' / f'{name}.d/50-CPUQuota.conf'


INSIGHTS_OVERRIDE = '90-kit-insights.conf'
CLEAN_TARGETS_OVERRIDE = '95-clean-targets.conf'
CLEAN_TARGETS_SCRIPT = '.local/libexec/orbi-clean-targets'
INSIGHTS_SERVICE = (b'[Service]\nExecStart=\n'
                    b'ExecStart=/usr/bin/python3 -I %h/.local/libexec/orbi-insights.py\n')


def fleet_insights_override(ctx, manager, name, values, path):
    """Recognize only the per-user weekly calendar or the exact shipped launcher."""
    home = home_dir(ctx)
    template = user_unit_dir(ctx) / (name.partition('@')[0] + '@' + Path(name).suffix)
    label = f'{manager.name}:{name}'
    if (manager.flags != ('--user',) or manager.uid != os.getuid() or manager.home != home
            or not re.fullmatch(r'orbi(?:-[a-z0-9-]+)?-insights@[1-9][0-9]*\.(?:timer|service)', name)
            or values.get('FragmentPath') != str(template)
            or path != template.with_name(template.name + '.d') / INSIGHTS_OVERRIDE):
        fleet_refuse(f'{label}: unverified Insights override path')
    data = fleet_owned_fragment(path, manager.uid)[-1]
    if name.endswith('.timer'):
        if (not re.fullmatch(rb'\[Timer\]\nOnCalendar=\nOnCalendar=Mon \*-\*-\* (?:[01][0-9]|2[0-3]):[0-5][0-9]:00\n', data)
                or values.get('Unit') != name.removesuffix('.timer') + '.service'):
            fleet_refuse(f'{label}: unverified Insights calendar')
        return 'calendar'
    wrapper = home / '.local/libexec/orbi-insights.py'
    command = ('/usr/bin/python3', f'/usr/bin/python3 -I {wrapper}')
    if (data != INSIGHTS_SERVICE or values.get('Type') != 'oneshot' or fleet_exec(values) != (command,)
            or re.findall(r'^ExecStart=(.*)$', bounded_text(template), re.M) != ['%h/.local/bin/orbi insights']):
        fleet_refuse(f'{label}: unverified Insights command')
    binding = fleet_owned_fragment(wrapper, manager.uid)
    if (binding[3] != manager.uid or wrapper.stat().st_nlink != 1
            or binding[-1] != bounded_bytes(Path(__file__).with_name('orbi_insights.py'))):
        fleet_refuse(f'{label}: installed Insights launcher differs from Kit')
    return binding


def fleet_clean_targets_override(ctx, manager, path, *, template=None, target=None):
    """Recognize the exact optional post-run Cargo target cleanup hook."""
    home = home_dir(ctx)
    if manager.flags != ('--user',) or manager.uid != os.getuid() or manager.home != home:
        fleet_refuse(f'{manager.name}:{path.name}: cleanup override is not a user deployment hook')
    if template is None and target is not None:
        template = user_unit_dir(ctx) / (target.prefix + '@.service')
    if template is not None:
        expected = template.with_name(template.name + '.d') / CLEAN_TARGETS_OVERRIDE
        if path != expected:
            fleet_refuse(f'{manager.name}:{path.name}: unverified cleanup override path')
    binding = fleet_owned_fragment(path, manager.uid)
    try:
        text = binding[-1].decode('utf-8')
    except UnicodeError:
        fleet_refuse(f'{manager.name}:{path.name}: cleanup override is unparsable')
    lines = [line.strip() for line in systemd_logical_lines(text).splitlines() if line.strip()]
    match = re.fullmatch(
        r'\[Service\]\nExecStopPost=-/usr/bin/timeout 75 %h/\.local/libexec/orbi-clean-targets '
        r'(/\S+) ([A-Za-z0-9-]+/[A-Za-z0-9_.-]+)', '\n'.join(lines))
    if not match:
        fleet_refuse(f'{manager.name}:{path.name}: unverified cleanup override')
    repo_dir, slug = match.groups()
    script = home / CLEAN_TARGETS_SCRIPT
    try:
        script_binding = fleet_owned_fragment(script, manager.uid)
    except OSError:
        fleet_refuse(f'{manager.name}:{path.name}: cleanup helper is unreadable')
    if script_binding[3] != manager.uid or not script_binding[4] & stat.S_IXUSR:
        fleet_refuse(f'{manager.name}:{path.name}: cleanup helper is unverified')
    if target is not None and (target.repo_dir is None or Path(repo_dir) != target.repo_dir
                               or target.source_repos != (slug,)):
        fleet_refuse(f'{manager.name}:{path.name}: cleanup override does not match the deployment')
    return {'repo_dir': repo_dir, 'source': slug, 'binding': script_binding}


def fleet_fragments(ctx, manager, name, values):
    label = f'{manager.name}:{name}'
    try:
        fragments = [values.get('FragmentPath'), *shlex.split(values.get('DropInPaths', ''))]
    except ValueError:
        fleet_refuse(f'{label}: unit definition is unparsable')
    if fragments == ['/dev/null'] and values.get('LoadState') == 'masked':
        return []
    items = []
    for fragment in filter(None, fragments):
        instance = name.split('@', 1)[1].rsplit('.', 1)[0] if '@' in name else None
        try:
            item = host_definition(ctx, fragment, working_directory=values.get('WorkingDirectory'),
                                   instance=instance or None, manager=manager.flags[0][2:],
                                   user_home=manager.home, verify_paths=True)
        except ValueError:
            fleet_refuse(f'{label}: unit definition is unparsable')
        except OSError as error:
            fleet_refuse(f'{label}: unit fragment is unreadable ({type(error).__name__})')
        path = Path(fragment)
        if path.name == '90-local-load-limit.conf':
            item['worker_cap'] = fleet_worker_cap(ctx, manager, name, values, path)
        if path.name == INSIGHTS_OVERRIDE:
            item['insights_override'] = fleet_insights_override(ctx, manager, name, values, path)
        if path.name == CLEAN_TARGETS_OVERRIDE:
            template = user_unit_dir(ctx) / (name.partition('@')[0] + '@.service')
            item['clean_targets'] = fleet_clean_targets_override(ctx, manager, path, template=template)
        items.append((path, item))
    if not items and values.get('LoadState') != 'not-found':
        fleet_refuse(f'{label}: no readable unit fragment')
    return items


@contextlib.contextmanager
def fleet_open_repair_fragment(path):
    # Anchor each lookup to a non-symlink directory; the initial path check
    # alone cannot prevent a parent from being replaced before chmod.
    with contextlib.ExitStack() as stack:
        directory = None
        for parent in reversed(path.parents):
            directory = os.open(parent.name or parent.anchor, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW,
                                dir_fd=directory)
            stack.callback(os.close, directory)
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        stack.callback(os.close, fd)
        yield fd


def fleet_owned_fragment(path, uid, *, repaired=None):
    path = checked_path(path, 'unit fragment')
    info = path.stat()
    mode = stat.S_IMODE(info.st_mode)
    writable = mode & 0o022
    regular = stat.S_ISREG(info.st_mode)
    trusted_uid = info.st_uid in {0, uid, os.getuid()}
    if writable:
        who = 'group' if writable == 0o020 else 'other' if writable == 0o002 else 'group- and other'
        bits = ','.join(bit for flag, bit in ((0o020, 'g-w'), (0o002, 'o-w')) if writable & flag)
        fix = f'Have the file owner verify the unit binding, then run: chmod {bits} {shlex.quote(str(path))}'
        message = f'unit fragment ownership is unverified: {path}: mode {mode:o} is {who}-writable'
        # Only the initial inventory can opt in for an owned file.
        # Use the verified inode so chmod cannot follow a replaced fragment.
        if repaired is not None and regular and info.st_uid == uid == os.getuid() and info.st_nlink == 1:
            try:
                with fleet_open_repair_fragment(path) as fd:
                    if os.fstat(fd) != info:
                        fleet_refuse(f'unit fragment changed before permission repair: {path}')
                    os.fchmod(fd, mode & ~0o022)
                    repaired.append(str(path))
                    info = os.fstat(fd)
            except OSError as error:
                raise ControlError('installer_fleet_hold', message, fix=fix) from error
        else:
            if not regular or not trusted_uid:
                fix = 'Verify the fragment is a regular file with a trusted owner first. ' + fix
            elif repaired is not None and info.st_nlink != 1:
                fix = 'Replace the multiply linked fragment with an unshared file before changing its mode. ' + fix
            raise ControlError('installer_fleet_hold', message, fix=fix)
    if not regular or not trusted_uid or info.st_mode & 0o022:
        fleet_refuse(f'unit fragment ownership is unverified: {path} (mode {stat.S_IMODE(info.st_mode):o}); '
                     'verify the fragment is a regular file with a trusted owner')
    return (path, info.st_dev, info.st_ino, info.st_uid, info.st_mode, bounded_bytes(path))


def fleet_exec(values, prop='ExecStart'):
    return tuple(re.findall(r'\{ path=([^;]+?) ; argv\[\]=(.*?) ;', values.get(prop, '')))


# Manager-reported values that carry every form of Orbi evidence fleet_service
# accepts: the orbi executable or module, the exporter, ORBI_CONFIG and the
# fragment/drop-in/checkout paths. Values are the manager's parsed result.
FLEET_CANDIDATE_PROPS = ('ExecStart', 'ExecStartPre', 'Environment', 'EnvironmentFiles', 'PassEnvironment',
                         'UnsetEnvironment', 'WorkingDirectory', 'FragmentPath', 'DropInPaths')


# The one Orbi subcommand an engine-rendered unit runs on a timer (Orbi 0.7.87+).
FLEET_SCHEDULED_SUBCOMMAND = ('insights',)


def fleet_candidate(values):
    """Only units the manager reports with Orbi evidence get strict fragment checks."""
    return any('orbi' in values.get(prop, '').lower() for prop in FLEET_CANDIDATE_PROPS)


def fleet_service(ctx, manager, name, values, fragments):
    label = f'{manager.name}:{name}'
    refs = {config for _, item in fragments for config in item['configs']}
    clean = [item['clean_targets'] for _, item in fragments if 'clean_targets' in item]
    commands = fleet_exec(values)
    # systemctl prints service argv for humans, not as an escaped argv vector.
    if not (any(Path(exe).name == 'orbi' or '/orbi-exporter.py' in argv or ' -m orbi' in argv
                for exe, argv in commands) or any(item['orbi'] or item['referenced'] for _, item in fragments)):
        return None
    capped = any('worker_cap' in item for _, item in fragments)
    guarded = any('insights_override' in item for _, item in fragments)
    if capped or guarded:
        # The binding retains the real ExecStart and the verified wrapper inode.
        bootstrap = str(home_dir(ctx) / '.local/bin/orbi')
        commands = ((bootstrap, bootstrap + (' insights' if guarded else '')),)
    argv = shlex.split(commands[0][1]) if len(commands) == 1 else []
    command = host_orbi_command(argv)
    cwd = Path(values.get('WorkingDirectory', ''))
    exporter = (cwd.is_absolute() and len(argv) == 2 and Path(argv[0]).name.startswith('python')
                and Path(argv[1]) == cwd / '3rd/monitoring/prometheus/orbi-exporter.py')
    if not (exporter or command['orbi'] or any(item['orbi'] or item['referenced'] for _, item in fragments)):
        return None  # A similar basename without Orbi evidence is not ownership.
    # Orbi's own weekly `orbi insights` oneshot (engine template orbi-insights@.service):
    # not a worker, but the fleet stops and restores its timer like a worker's.
    insights = (command['orbi'] and argv[1:] == list(FLEET_SCHEDULED_SUBCOMMAND)
                and values.get('Type') == 'oneshot')
    if (not (command['runner'] or exporter or insights) or any(
            re.search(r'^\s*ExecStart\s*=\s*[-:@]*[+!]', systemd_logical_lines(bounded_text(path)), re.M)
            for path, _ in fragments)):
        fleet_refuse(f'{label}: effective worker/exporter command is unverified; refusing Orbi subcommands')
    if exporter and not refs:
        refs.add(str(cwd / 'orbi.toml'))
    if (len(refs) != 1 or any(item['referenced'] and not item['configs'] for _, item in fragments)
            or any(path.suffix == '.conf' and 'worker_cap' not in item and 'insights_override' not in item
                   and 'clean_targets' not in item
                   and not benign_vendor_dropin(path)
                   and not (capped and path == fleet_cap_quota_path(manager, name))
                   for path, item in fragments)):
        fleet_refuse(f'{label}: config binding or drop-in overrides are ambiguous')
    config = Path(next(iter(refs)))
    file_identity(config)
    target = deployment_from(config)
    if clean and (len(clean) != 1 or not command['runner'] or target.repo_dir is None
                  or name.partition('@')[0] != target.prefix
                  or values.get('FragmentPath') != str(user_unit_dir(ctx) / (target.prefix + '@.service'))
                  or Path(clean[0]['repo_dir']) != target.repo_dir
                  or target.source_repos != (clean[0]['source'],)):
        fleet_refuse(f'{label}: cleanup override does not match the configured deployment')
    # A config parsed from the fragment is not evidence that the manager's
    # loaded ExecStart points at the same deployment.
    effective_env = [token.partition('=')[2] for token in shlex.split(values.get('Environment', ''))
                     if token.startswith('ORBI_CONFIG=')]
    for ref in [*command['configs'], *effective_env]:
        if ('%' in ref or '$' in ref or not ref or not cwd.is_absolute()
                or checked_path(cwd / ref, 'effective config') != config):
            fleet_refuse(f'{label}: effective worker config disagrees with its unit fragment')
    exec_post = values.get('ExecStopPost', '')
    if clean:
        helper = home_dir(ctx) / CLEAN_TARGETS_SCRIPT
        expected_clean = (('/usr/bin/timeout',
                           f'/usr/bin/timeout 75 {helper} {target.repo_dir} {target.source_repos[0]}'),)
        if (fleet_exec(values, 'ExecStopPost') != expected_clean
                or exec_post.count('ignore_errors=yes') != len(expected_clean)):
            fleet_refuse(f'{label}: cleanup override does not match the loaded service')
    if (any(token.partition('=')[0] == 'ORBI_CONFIG' for prop in ('PassEnvironment', 'UnsetEnvironment')
            for token in shlex.split(values.get(prop, '')))
            or any(values.get(prop) for prop in ('ExecCondition', 'ExecStartPost', 'ExecStop'))
            or (exec_post and not clean)):
        fleet_refuse(f'{label}: unverified config environment or lifecycle hooks')
    user = values.get('User', '')
    expected_uid = manager.uid
    if manager.name == 'system' and user:
        import pwd
        try:
            expected_uid = int(user) if user.isdecimal() else pwd.getpwnam(user).pw_uid
        except KeyError:
            fleet_refuse(f'{label}: unverified service user')
    if expected_uid != os.getuid() or values.get('DynamicUser') != 'no' or (user and manager.name != 'system'):
        fleet_refuse(f'{label}: engine execution and file owner must match the installing account')
    if guarded and (name.partition('@')[0] != target.prefix + '-insights'
                    or str(config) not in effective_env):
        fleet_refuse(f'{label}: Insights launcher does not match the configured deployment')
    if capped and name.partition('@')[0] != target.prefix:
        fleet_refuse(f'{label}: orbi-cap template does not match the configured deployment')
    if cwd != target.deploy_home:
        fleet_refuse(f'{label}: working directory does not match deployment checkout')
    if exporter:
        file_identity(argv[1])
        if not Path(argv[1]).is_file():
            fleet_refuse(f'{label}: deployment exporter is missing')
    elif Path(commands[0][0]) != home_dir(ctx) / '.local/bin/orbi':
        fleet_refuse(f'{label}: executable is not the verified deployment bootstrap')
    env_files = values.get('EnvironmentFiles', '')
    if env_files and not re.fullmatch(re.escape(str(target.env_path)) + r' \(ignore_errors=(?:yes|no)\)', env_files):
        fleet_refuse(f'{label}: unverified service environment file')
    file_env = persisted_env(target) if env_files else {}
    if capped:
        keys = {entry.partition('=')[0] for prop in ('Environment', 'PassEnvironment', 'UnsetEnvironment')
                for entry in shlex.split(values.get(prop, ''))}
        if (keys | file_env.keys()) & {'BASH_ENV', 'XDG_RUNTIME_DIR'}:
            fleet_refuse(f'{label}: orbi-cap shell or lock directory environment is overridden')
    env_config = file_env.get('ORBI_CONFIG')
    if env_config is not None and env_config != str(config):
        fleet_refuse(f'{label}: the deployment env overrides its config binding')
    # Without an explicit config, an ambient service-manager environment could
    # redirect a bare worker to a different checkout.
    if command['runner'] and not (command['configs'] or effective_env or env_config):
        fleet_refuse(f'{label}: no effective worker config binding')
    if values.get('ExecStartPre'):
        # Native templates run bounded bootstrap/source checks before the tick.
        # Do not activate arbitrary local hooks (including an unrelated unit
        # start) just because the main command is a bound Orbi worker.
        pattern = r'^[ \t]*ExecStartPre[ \t]*=(.*)$'
        fragment_hooks = re.findall(pattern, bounded_text(fragments[0][0]), re.M)
        if not command['runner'] or not fragment_hooks:
            fleet_refuse(f'{label}: unverified ExecStartPre hooks')
        native = ctx.run(['git', '-C', target.deploy_home, 'show', 'HEAD:systemd/orbi@.service'],
                         allow_failure=True)
        native_hooks = re.findall(pattern, native.stdout.replace('{{ORBI_REPO_DIR}}', str(cwd)), re.M)
        if native.returncode or fragment_hooks != native_hooks or len(fleet_exec(values, 'ExecStartPre')) != len(native_hooks):
            fix = ''
            if not native.returncode and fragment_hooks != native_hooks:
                # A mismatch alone does not distinguish release drift from a local hook.
                fix = (f'If this is a stale Orbi-rendered user unit, run '
                       f'/orbi update --config {shlex.quote(str(config))} to re-render it. '
                       'For a custom or system unit, inspect and repair the named unit in its manager.')
            raise ControlError('installer_fleet_hold',
                               f'{label}: ExecStartPre differs from the pinned engine template', fix=fix)
    return target, command['runner'], insights


@dataclasses.dataclass(frozen=True)
class FleetUnit:
    manager: FleetManager
    name: str
    config: Path
    binding: tuple
    active: str
    enabled: str
    triggers: str = ''
    runner: bool = False
    service_type: str = ''
    triggered_by: frozenset = frozenset()

    @property
    def label(self):
        return f'{self.manager.name}:{self.name}'


def fleet_bound_unit(manager, name, target, values, fragments, *, triggers='', runner=False,
                     repair_path=None, repaired=None):
    label = f'{manager.name}:{name}'
    if values.get('NeedDaemonReload') == 'yes' and values['Id'] == name and values['LoadState'] == 'loaded':
        # The manager runs an older definition than the unit files on disk. Reloading is
        # the owner's decision: another session may be editing these units right now.
        reload = shlex.join(['systemctl', *manager.flags, 'daemon-reload'])
        if manager.name == 'system':
            reload = 'sudo ' + reload
        raise ControlError('installer_fleet_hold',
                           f'{label}: unit files changed on disk since systemd last loaded them '
                           '(NeedDaemonReload=yes)',
                           fix=f'When no other session is editing Orbi units, run {reload}, '
                               'then rerun ./install.sh --only orbi')
    if (values['Id'] != name or values['LoadState'] != 'loaded' or values.get('NeedDaemonReload') != 'no'
            or values.get('ActiveState') not in DRAIN_STATES | INACTIVE_STATES
            or values.get('CanStart') != 'yes' or values.get('CanStop') != 'yes'):
        fleet_refuse(f'{label}: loaded unit identity/state cannot be verified; inspect daemon reload and unit state')
    if any(values.get(prop) for prop in ('PartOf', 'ConsistsOf', 'BoundBy', 'RequiredBy', 'PropagatesStopTo',
                                         'OnFailure', 'OnSuccess', 'Upholds', 'UpheldBy')):
        fleet_refuse(f'{label}: unit lifecycle could affect other units')
    # systemctl quotes escaped names, e.g. "app-orbi\x2dname.slice".
    try:
        dependencies = set(shlex.split(' '.join(values.get(prop, '') for prop in ('Requires', 'Requisite', 'Wants', 'BindsTo'))))
        conflicts = set(shlex.split(values.get('Conflicts', '') + ' ' + values.get('ConflictedBy', '')))
    except ValueError:
        fleet_refuse(f'{label}: unit dependencies are unreadable')
    default_targets = {'basic.target', 'sysinit.target', 'network-online.target', 'timers.target'}
    if (any(dep not in default_targets and not dep.endswith('.slice') for dep in dependencies)
            or conflicts - {'shutdown.target'}):
        fleet_refuse(f'{label}: start could affect unrelated units through dependencies')
    if name.endswith('.service') and (values.get('KillMode') not in {'control-group', 'mixed'}
                                      or values.get('SendSIGKILL') != 'yes'):
        fleet_refuse(f'{label}: service manager cannot verify a full worker stop')
    if name.endswith('.timer'):
        calendar = len(fragments) == 2 and fragments[1][1].get('insights_override') == 'calendar'
        if (values.get('UnitFileState') not in {'enabled', 'enabled-runtime', 'disabled'}
                or (len(fragments) != 1 and not calendar)):
            fleet_refuse(f'{label}: timer enablement or fragment binding is unverified')
        definition = bounded_text(fragments[0][0])
        install_targets = {target for line in re.findall(r'^[ \t]*WantedBy[ \t]*=(.*)$', definition, re.M)
                           for target in shlex.split(line)}
        if (values.get('Names', '').split() != [name] or set(values.get('WantedBy', '').split()) - {'timers.target'}
                or install_targets != {'timers.target'}
                or re.search(r'^\s*(Also|Alias|RequiredBy|UpheldBy)\s*=', definition, re.M)):
            fleet_refuse(f'{label}: timer enable/disable may change other unit bindings')
    def bound_value(prop):
        # A daemon reload (for example, from disabling a timer) may reorder
        # dependency lists; their membership, not their order, is the binding.
        value = values.get(prop)
        if prop == 'ExecStopPost' and value and any('clean_targets' in item for _, item in fragments):
            # A worker stop fills in the cleanup result. Keep the command and
            # ignore_errors flag bound, not the timestamps, PID or exit status.
            return re.sub(r'(?<=ignore_errors=yes) ; start_time=[^{}]*\}$', ' ; }', value)
        if prop in FLEET_UNIT_LIST_PROPS and value is not None:
            try:
                return tuple(sorted(set(shlex.split(value))))
            except ValueError:
                fleet_refuse(f'{label}: unit dependencies are unreadable')
        return value

    binding = (tuple(fleet_owned_fragment(path, manager.uid, repaired=repaired if path == repair_path else None)
                     for path, _ in fragments),
               tuple(bound_value(prop) for prop in FLEET_UNIT_PROPS if prop not in {
                   'ActiveState', 'SubState', 'UnitFileState', 'Result', 'ExecMainStartTimestampMonotonic',
                   'ExecMainStatus', 'ConditionResult', 'Names', 'TriggeredBy', 'WantedBy', 'ExecStart', 'ExecStartPre'}))
    # Execution status fields change when a service stops. Keep just the executable/argv.
    binding += (fleet_exec(values), fleet_exec(values, 'ExecStartPre')),
    binding += tuple(item['worker_cap'] for _, item in fragments if 'worker_cap' in item)
    binding += tuple(item['insights_override'] for _, item in fragments if 'insights_override' in item)
    binding += tuple(item['clean_targets']['binding'] for _, item in fragments if 'clean_targets' in item)
    return FleetUnit(manager, name, target, binding, values['ActiveState'], values.get('UnitFileState', ''),
                     triggers, runner, values.get('Type', ''), frozenset(values.get('TriggeredBy', '').split()))


def fleet_inventory(ctx, managers, *, known_units=(), repaired=None):
    units, targets, jobs = [], {}, {}

    def bind(manager, target, values, fragments, *, triggers='', runner=False):
        name = values['Id']
        repair_path = None
        if (repaired is not None and manager.flags == ('--user',)
                and re.fullmatch(re.escape(target.prefix) + r'@[1-9][0-9]*\.(?:service|timer)', name)
                and (not triggers or triggers == name.removesuffix('.timer') + '.service')):
            directory = user_unit_dir(ctx)
            template = directory / (target.prefix + '@' + Path(name).suffix)
            if values.get('FragmentPath') == str(template):
                repair_path = template
            # A local polling schedule can shadow the template for one slot.
            # Only its exact timer may be repaired, never an instance service.
            elif (triggers and values.get('FragmentPath') == str(directory / name)
                  and values.get('Triggers', '').split() == [triggers]):
                repair_path = directory / name
        return fleet_bound_unit(manager, name, target.config_path, values, fragments,
                                triggers=triggers, runner=runner, repair_path=repair_path, repaired=repaired)

    for manager in managers:
        loaded = fleet_listing(ctx, manager, 'list-units')
        installed = fleet_listing(ctx, manager, 'list-unit-files')
        pending = fleet_jobs(ctx, manager)
        jobs[manager] = pending
        names = (installed | loaded | {name for name, _ in pending.values() if name.endswith(('.service', '.timer'))}
                 | {unit.name for unit in known_units if unit.manager == manager})
        if len(names) > FLEET_CLASSIFY_LIMIT:
            fleet_refuse(f'{manager.name}: installed/loaded units exceed {FLEET_CLASSIFY_LIMIT}')
        templates = {name for name in names if '@.' in name}
        names -= templates
        # A disabled configured timer instance may be absent from both lists.
        # Discover installable instances from the actual installed templates.
        if templates:
            search = shlex.split(manager.call(ctx, 'show', '-p', 'UnitPath', '--value'))
            if not search or any(not Path(path).is_absolute() for path in search):
                fleet_refuse(f'{manager.name}: installed template search path is unverified')
            def template_path(template):
                for folder in search:
                    path = Path(folder) / template
                    try:
                        mode = path.stat().st_mode
                    except FileNotFoundError:
                        continue
                    if path.resolve() == Path('/dev/null'):
                        return None  # masked at the highest-priority path
                    if stat.S_ISREG(mode):
                        return path
                    fleet_refuse(f'{manager.name}:{template}: installed template is not a regular file')
                fleet_refuse(f'{manager.name}:{template}: installed template not found')

            for template in sorted(t for t in templates if t.endswith('.service')):
                path = template_path(template)
                if path is None:
                    continue
                try:
                    definition = bounded_text(path)
                    if 'orbi' not in definition.lower():
                        continue
                    item = host_definition(ctx, path, instance='1', manager=manager.flags[0][2:],
                                           user_home=manager.home, verify_paths=True, text=definition)
                except ValueError:
                    fleet_refuse(f'{manager.name}:{template}: unit definition is unparsable')
                if not (item['orbi'] or item['referenced']):
                    continue
                if len(item['configs']) != 1:
                    fleet_refuse(f'{manager.name}:{template}: unverified template config')
                target = deployment_from(item['configs'][0])
                if target.max_concurrency > HOST_DETAIL_LIMIT:
                    fleet_refuse(f'{manager.name}:{template}: configured slots exceed inventory limit')
                for index in range(1, target.max_concurrency + 1):
                    names.add(template.replace('@.', f'@{index}.'))
            # Infer an unloaded timer instance only from an explicit one-to-one
            # template binding (or the same-name default). A fixed Unit= does
            # not configure a timer instance for every unrelated worker slot.
            service_instances = {name for name in names if '@' in name and name.endswith('.service')}
            for template in sorted(t for t in templates if t.endswith('.timer')):
                path = template_path(template)
                if path is None:
                    continue
                definition = bounded_text(path)
                target_units = re.findall(r'^[ \t]*Unit[ \t]*=[ \t]*(\S+)[ \t]*$', definition, re.M)
                default_instances = re.findall(r'^[ \t]*DefaultInstance[ \t]*=[ \t]*(\S+)[ \t]*$', definition, re.M)
                if len(default_instances) == 1:
                    names.add(template.replace('@.', f'@{default_instances[0]}.'))
                if len(target_units) > 1:
                    continue  # concrete installed/loaded instances still use the effective manager binding
                service_pattern = target_units[0] if target_units else template.removesuffix('.timer') + '%i.service'
                if not re.fullmatch(r'[A-Za-z0-9_.:\\-]+@%i\.service', service_pattern):
                    continue
                prefix = service_pattern.split('%i')[0]
                for name in service_instances:
                    if name.startswith(prefix):
                        slot = name[len(prefix):-len('.service')]
                        names.add(template.replace('@.', f'@{slot}.'))
                if len(names) > FLEET_CLASSIFY_LIMIT:
                    fleet_refuse(f'{manager.name}: configured units exceed {FLEET_CLASSIFY_LIMIT}')
        if len(names) > FLEET_CLASSIFY_LIMIT:
            fleet_refuse(f'{manager.name}: configured units exceed {FLEET_CLASSIFY_LIMIT}')
        services, timers = {}, {}
        insights_services = set()
        for name in sorted(names):
            values = fleet_unit(ctx, manager, name)
            if name.endswith('.timer'):
                timers[name] = values
                continue
            if not fleet_candidate(values):
                continue  # Unrelated unit: never parse or refuse on its fragments.
            fragments = fleet_fragments(ctx, manager, name, values)
            service = fleet_service(ctx, manager, name, values, fragments)
            if service is None:
                continue
            target, runner, insights = service
            targets[target.config_path] = target
            unit = bind(manager, target, values, fragments, runner=runner)
            if insights and unit.name.partition('@')[0] == target.prefix + '-insights':
                insights_services.add(unit.name)
            services[unit.name] = unit  # canonical Id, not an alias
            if len(services) > HOST_DETAIL_LIMIT:
                fleet_refuse(f'{manager.name}: Orbi unit detail exceeds {HOST_DETAIL_LIMIT}')
        bound_timers = {}
        for name, values in timers.items():
            service = values.get('Unit') or values.get('Triggers')
            if service not in services:
                continue
            fragments = fleet_fragments(ctx, manager, name, values)
            if (any(item.get('insights_override') == 'calendar' for _, item in fragments)
                    and service not in insights_services):
                fleet_refuse(f'{manager.name}:{name}: Insights calendar requires a verified Insights service')
            unit = bind(manager, targets[services[service].config], values, fragments, triggers=service)
            bound_timers[unit.name] = unit
            if len(services) + len(bound_timers) > HOST_DETAIL_LIMIT:
                fleet_refuse(f'{manager.name}: Orbi unit detail exceeds {HOST_DETAIL_LIMIT}')
        for service in services.values():
            # A disabled timer may first appear in TriggeredBy after enable
            # reloads systemd. Freeze only timers verified for this exact service.
            verified = frozenset(t.name for t in bound_timers.values() if t.triggers == service.name)
            if service.triggered_by - verified:
                fleet_refuse(f'{service.label}: service has an unverified scheduler trigger')
            units.append(dataclasses.replace(service, triggered_by=verified))
        units.extend(bound_timers.values())
    return tuple(units), targets, jobs


def fleet_recheck_key(units, targets, jobs, *, preserve=()):
    """What must not change between the frozen plan and the first stop.

    The stop phase re-reads live jobs and worker states, and cancels or stops
    only Orbi units. Unrelated units' jobs and the activity of a oneshot service
    or a timer-started worker are therefore not plan changes. Activity of timers and persistent
    services decides what is restored, and system-manager Orbi jobs decide the
    cancel permission checked before the plan, so those stay compared.
    """
    # Units excluded from all actions must remain idle and job-free too.
    names = {(unit.manager, unit.name) for unit in units
             if unit.manager.name == 'system' or unit.config in preserve}
    # A timer worker's restore uses the live interruption seen while stopping.
    worker_timers = {(unit.manager, unit.triggers) for unit in units if unit.triggers}

    def transient(unit):
        return not unit.triggers and (unit.service_type == 'oneshot'
                                      or ((unit.manager, unit.name) in worker_timers and unit.runner))

    return (
        tuple(dataclasses.replace(unit, active='') if unit.config not in preserve and transient(unit)
              else unit for unit in units),
        targets,
        {manager: {job: entry for job, entry in pending.items()
                   if (manager, entry[0]) in names}
         for manager, pending in jobs.items()},
    )


def fleet_check_permissions(ctx, units, jobs):
    user_timers = [unit for unit in units if unit.manager.flags == ('--user',) and unit.triggers]
    if user_timers:
        # Bus access allows the caller to start/stop in their own manager,
        # but enable/disable also need writable unit-file configuration.
        manager = user_timers[0].manager
        paths = set(shlex.split(manager.call(ctx, 'show', '-p', 'UnitPath', '--value')))
        config = config_home(ctx) / 'systemd/user'
        runtime = Path(f'/run/user/{manager.uid}/systemd/user')
        for directory in {runtime if unit.enabled == 'enabled-runtime' else config for unit in user_timers}:
            if str(directory) not in paths:
                fleet_refuse(f'{manager.name}: cannot verify enablement directory {directory} in the manager unit path')
            links = checked_path(directory / 'timers.target.wants', 'user manager enablement directory')
            parent = next(path for path in (links, *links.parents) if path.exists())
            if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
                fleet_refuse(f'{manager.name}: enablement directory is not writable: {parent}')
    systems = [unit for unit in units if unit.manager.name == 'system']
    if not systems or os.geteuid() == 0:
        return
    actions = set()
    if any(unit.triggers for unit in systems):
        actions.update({('manage-unit-files',), ('reload-daemon',)})
    system_names = {unit.name for unit in systems}
    if (any(unit.triggers for unit in systems) or
            any(name in system_names and verb in START_JOB_TYPES
                for name, verb in jobs[systems[0].manager].values())):
        actions.add(('manage-units',))  # CancelJob uses generic manage-units authorization.
    for unit in systems:
        actions.update(('manage-units', '--detail', 'unit', unit.name, '--detail', 'verb', verb)
                       for verb in ('start', 'stop'))
    # /proc stat field 22 is the start time; field 2 (comm) is parenthesized
    # and may contain spaces or parentheses. Bind the polkit subject to all
    # three identifiers instead of a bare, reusable process ID.
    start_time = Path('/proc/self/stat').read_text().rsplit(')', 1)[1].split()[19]
    subject = f'{os.getpid()},{start_time},{os.getuid()}'
    env = {key: value for key, value in ctx.env.items() if not key.startswith('DBUS_')}
    for action, *details in sorted(actions):
        proc = ctx.run(['pkcheck', '--action-id', 'org.freedesktop.systemd1.' + action,
                        '--process', subject, *details], env=env, allow_failure=True)
        if proc.returncode:
            fleet_refuse('system: noninteractive write access denied for ' + ' '.join((action, *details)))


RELEASE_VERSION = r'v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)'


def official_release_tags(ctx):
    # Resolve official tags independently of checkout Git config and URL rewrites.
    env = {key: value for key, value in ctx.env.items() if not key.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0')
    refs = ctx.run(['git', 'ls-remote', '--tags', OFFICIAL_ORIGIN, 'refs/tags/v*'], cwd='/', env=env).stdout
    tags = {}
    for line in refs.splitlines():
        match = re.fullmatch(r'([0-9a-f]{40})\trefs/tags/(' + RELEASE_VERSION + r'(?:\+[a-zA-Z0-9.-]+)?)(\^\{\})?', line)
        if match:
            head, tag, major, minor, patch, peeled = match.groups()
            tags.setdefault((int(major), int(minor), int(patch)), {})[tag, bool(peeled)] = head
    return tags


def latest_release(tags):
    if not tags:
        raise ControlError('release_unverified', 'cannot resolve an official stable Orbi release')
    latest = tags[max(tags)]
    names = {tag for tag, _ in latest}
    if len(names) != 1:
        raise ControlError('release_unverified', 'latest official release tag is ambiguous')
    tag = next(iter(names))
    if '+' in tag:
        raise ControlError('release_unverified',
                           f'{tag}: newest official stable tag is not supported by the engine tag selector')
    return tag, latest.get((tag, True)) or latest[tag, False]


def official_release_source(ctx, directory, tag, expected):
    """Check out the verified release engine for a non-activating preflight check.

    A release can raise host prerequisites (such as the minimum gh). Checking
    only each deployment's current engine lets the installer stop the fleet
    and then fail validation after sync, leaving everything stopped.
    """
    env = {key: value for key, value in ctx.env.items() if not key.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0')
    checkout = Path(directory) / 'engine'
    ctx.run(['git', 'clone', '--quiet', '--depth', '1', '--branch', tag, OFFICIAL_ORIGIN, str(checkout)],
            cwd='/', env=env, timeout=MUTATION_TIMEOUT)
    if ctx.run(['git', '-C', str(checkout), 'rev-parse', 'HEAD'], env=env).stdout.strip() != expected:
        fleet_refuse(f'release preview HEAD does not match the verified official release {tag}')
    return checkout / 'src'


def official_latest_release(ctx):
    return latest_release(official_release_tags(ctx))


def require_engine_checkout(ctx, target, *, source_repo):
    def refuse(message):
        raise ControlError('source_unavailable', message,
                           fix='verify deploy_home names the separate deployment checkout and '
                               'remove Git checkout redirects before retrying', exit_code=2)

    # `git -C` by itself can discover the parent repository or operate on a
    # different worktree via ambient or deployment-persisted Git overrides.
    local_keys = set(ctx.run(['git', 'rev-parse', '--local-env-vars']).stdout.splitlines())
    if not {'GIT_DIR', 'GIT_WORK_TREE'} <= local_keys:
        refuse('cannot verify Git checkout-local environment keys')
    if local_keys & (ctx.env.keys() | persisted_env(target).keys()):
        refuse(f'{target.config_path}: Git environment redirects checkout state')
    root = ctx.run(['git', '-C', target.deploy_home, 'rev-parse', '--show-toplevel']).stdout.strip()
    if root != str(target.deploy_home):
        refuse(f'{target.deploy_home}: engine directory is not its own Git checkout root')
    if target.deploy_home == source_repo:
        refuse(f'{target.deploy_home}: engine checkout must be separate from the source repository')
    git_dir = Path(ctx.run(['git', '-C', target.deploy_home, 'rev-parse',
                            '--path-format=absolute', '--git-common-dir']).stdout.strip())
    if (not git_dir.is_absolute() or not checked_path(git_dir, 'engine Git directory').resolve().is_relative_to(target.deploy_home)
            or not git_dir.is_dir()):
        refuse(f'{target.deploy_home}: Git state is not contained in the engine checkout')
    file_identity(git_dir)


def fleet_preflight_target(ctx, target, *, resume_tracks=(), check=True, checkout_owner=None):
    """resume_tracks: official tag tracks an interrupted refresh could have left behind."""
    validate_deployment_paths(target)
    identities = setup_file_identities(target)
    if len(target.source_repos) != 1 or not target.deploy_home.is_dir():
        fleet_refuse(f'{target.config_path}: deployment identity is unverified')
    require_engine_checkout(ctx, target, source_repo=target.repo_dir)
    if target.repo_dir is not None:
        repo = repo_identity(ctx, target.repo_dir)
        validate_target(checkout_owner or target, repo)
    remote = ctx.run(['git', '-C', target.deploy_home, 'remote', 'get-url', 'origin']).stdout.strip()
    if remote not in OFFICIAL_ORIGINS:
        fleet_refuse(f'{target.deploy_home}: engine origin is not official')
    if not os.access(target.config_path.parent, os.W_OK) or not os.access(target.deploy_home, os.W_OK):
        fleet_refuse(f'{target.config_path}: deployment files are not writable')
    # Test the exact rewrite without touching the config.
    engine_track_replacement(target.config_path, 'tag:installer-preflight')
    if target.pin in resume_tracks:
        # A failed refresh may have left the current or an older official tag
        # before pinning HEAD. Re-sync to the newest release and pin its commit.
        source = {'head': checkout_head(ctx, target)}
    else:
        source = require_source(ctx, target)
        if source['state'] != 'verified':
            fix = None
            if re.fullmatch('tag:' + RELEASE_VERSION, target.pin):
                fix = 'Run /orbi update --config ' + shlex.quote(str(target.config_path))
            fleet_refuse(f'{target.config_path}: current engine is not pinned to its exact checkout commit', fix=fix)
    if not re.fullmatch(r'[0-9a-f]{40}', source['head'] or ''):
        fleet_refuse(f'{target.config_path}: current engine is not pinned to its exact checkout commit')
    require_clean_checkout(ctx, target)
    require_harness(ctx, target)
    bootstrap = fleet_bootstrap_identity(ctx)
    state, _ = bootstrap_evidence(ctx, target)
    if state != 'compatible':
        fleet_refuse(f'{target.config_path}: deployment bootstrap is {state}')
    if check:
        run_orbi_check(ctx, target)
    return identities, source['head'], bootstrap


def kept_stopped(target, owned):
    """True when the owner stopped this deployment through Kit and it is still stopped:
    the last scheduling record is `stop`, `pause` or `update --stop` (later `prune` or `set`
    records do not count), and no owned timer is on."""
    last = last_lifecycle(target, SCHEDULING_ACTIONS) or {}
    asked = (last.get('action'), last.get('result')) in {('stop', 'stopped'), ('pause', 'paused')} or (
        last.get('action') == 'update' and '--stop' in last.get('argv', ()))
    timers = [unit for unit in owned if unit.triggers]
    return bool(asked and timers) and all(
        unit.enabled not in {'enabled', 'enabled-runtime'} and unit.active not in ACTIVE_STATES
        for unit in timers)


def fleet_current(target, head, expected, owned):
    """True when the exact release is pinned and every owned timer is already on."""
    timers = [unit for unit in owned if unit.triggers]
    return (head == expected and target.pin == 'sha:' + expected and bool(timers)
            and all(unit.enabled in {'enabled', 'enabled-runtime'} and unit.active == 'active'
                    for unit in timers))


def fleet_recheck_files(ctx, target, before):
    """True when the deployment's files, checkout HEAD or the shared bootstrap
    changed since `before` = (file identities, HEAD, bootstrap identity)."""
    identities, head, bootstrap = before
    return (setup_file_identities(target) != identities or checkout_head(ctx, target) != head
            or fleet_bootstrap_identity(ctx) != bootstrap)


def fleet_bootstrap_identity(ctx):
    path = home_dir(ctx) / '.local/bin/orbi'
    if not path.is_file():
        fleet_refuse(f'{path}: deployment bootstrap is missing or unverified')
    return fleet_owned_fragment(path.resolve(strict=True), os.getuid())


def fleet_verify_units(ctx, units, *, idle=False):
    states = {}
    for unit in units:
        values = fleet_unit(ctx, unit.manager, unit.name)
        fragments = fleet_fragments(ctx, unit.manager, unit.name, values)
        observed = fleet_bound_unit(unit.manager, unit.name, unit.config, values, fragments)
        if observed.binding != unit.binding or observed.triggered_by - unit.triggered_by:
            fleet_refuse(f'{unit.label}: unit identity or scheduler changed after preflight')
        states[unit.label] = observed.active
        if idle and (observed.active not in INACTIVE_STATES or (unit.triggers and observed.enabled != 'disabled')):
            fleet_refuse(f'{unit.label}: unit did not quiesce')
    return states


def fleet_no_jobs(ctx, units):
    for manager in {unit.manager for unit in units}:
        names = {unit.name for unit in units if unit.manager == manager}
        if any(name in names for name, _ in fleet_jobs(ctx, manager).values()):
            fleet_refuse(f'{manager.name}: owned units still have pending jobs')


def installer_fleet(ctx, *, report_progress=None):
    """Return a receipt even on partial failure; do not auto-retry or roll back."""
    receipt = {'status': 'no_deployments', 'deployments': []}
    rows, current = {}, {}

    def report_stage():
        if report_progress is not None:
            report_progress({**receipt, 'error': {**current, 'message': 'fleet refresh did not return a terminal receipt'},
                             'recovery': 'The last request may have taken effect. Inspect the named units and configs; no rollback was attempted.'})

    try:
        if ctx.platform != 'linux':
            coverage = {'state': 'ok', 'managers': {}, 'problems': []}
            if ctx.platform != 'darwin':
                fleet_refuse(f'{ctx.platform}: no supported Orbi deployment manager')
            units, configs = host_darwin(ctx, coverage)
            if units or configs or coverage['problems']:
                subject = (str(min(configs)) if configs else units[0]['unit'] if units
                           else coverage['problems'][0]['reason'])
                fleet_refuse(f'macOS: deployment coverage or launchd mutation unsupported ({subject}); '
                             'no deployment upgraded')
            return receipt
        manager_coverage = fleet_managers(ctx)
        managers, not_checked = manager_coverage
        if not_checked:
            receipt['not_checked'] = [name for name, _, _ in not_checked]
            if system := [name for name, is_system, _ in not_checked if is_system]:
                receipt['not_checked_system'] = system
            if running := [name for name, _, live in not_checked if live]:
                receipt['not_checked_running'] = running
        repaired = []
        try:
            units, targets, jobs = fleet_inventory(ctx, managers, repaired=repaired)
        finally:
            # Preserve completed permission repairs even if another fragment holds the fleet.
            if repaired:
                receipt['repaired_unit_fragments'] = repaired
        coverage = {'state': 'ok', 'problems': []}
        configs = host_config_paths(ctx, coverage)
        installed = host_config_paths(ctx, coverage, include_cwd=False)
        if coverage['problems']:
            fleet_refuse(coverage['problems'][0]['reason'])
        for config in sorted(configs):
            if checked_path(config, 'deployment config').resolve() not in targets:
                if config not in installed:
                    # An orbi.toml in the caller's directory with no unit is a draft or
                    # template, not an installed deployment; report it instead of holding.
                    receipt.setdefault('ignored_configs', []).append(str(config))
                    continue
                fleet_refuse(f'{config}: configured deployment has no verified service binding')
        if not targets:
            return receipt
        bootstrap = home_dir(ctx) / '.local/bin/orbi'
        if bootstrap.is_file():
            # uv writes the CLI with the caller's umask; under a common 002 umask the
            # executable every unit runs is group-writable. Repair the caller's own
            # file the same way as its unit templates instead of holding the fleet.
            fleet_owned_fragment(bootstrap.resolve(strict=True), os.getuid(), repaired=repaired)
            if repaired:
                receipt['repaired_unit_fragments'] = repaired
        for config, target in sorted(targets.items()):
            owned = tuple(unit for unit in units if unit.config == config)
            row = {'config': str(config), 'repo': target.source_repos[0], 'slots': target.max_concurrency,
                   'deploy_home': str(target.deploy_home), 'units': [unit.label for unit in owned], 'status': 'untouched', 'steps': [],
                   'before': [{'unit': unit.label, 'active': unit.active, 'enablement': unit.enabled,
                               'trigger': unit.triggers or None,
                               'jobs': [{'id': job, 'verb': verb} for job, (name, verb) in jobs[unit.manager].items()
                                        if name == unit.name]} for unit in owned],
                   'recovery': 'Inspect ' + shlex.quote(str(config)) + ' and the named manager/units before deliberate repair; '
                               'after repair, use ./install.sh --only orbi to re-evaluate the fleet. '
                               'If a previously active persistent service is now stopped, check its exact release pin and '
                               'run orbi check --config ' + shlex.quote(str(config)) +
                               ' before deliberately restoring that service through its named manager.'}
            rows[config] = row
            receipt['deployments'].append(row)
        if (len({target.deploy_home for target in targets.values()}) != len(targets)
                or len({target.source_repos[0].casefold() for target in targets.values()}) != len(targets)):
            fleet_refuse('multiple configs claim the same deployment checkout or repository')
        fragments = {}
        for unit in units:
            path = unit.binding[0][0][0]
            if fragments.setdefault((unit.manager, path), unit.config) != unit.config:
                fleet_refuse(f'{unit.label}: a shared fragment binds different deployment configs')
        worker_timers = {(unit.manager, unit.triggers) for unit in units if unit.triggers}
        scheduled = {unit.config for unit in units if unit.triggers}
        standalone = {unit.label for unit in units if not unit.triggers and unit.config not in scheduled
                      and '@' not in unit.name and unit.runner and unit.service_type != 'oneshot'}
        for config in targets:
            if config not in scheduled and not any(u.config == config and
                    (u.label in standalone or (u.active in ACTIVE_STATES and u.service_type != 'oneshot'))
                    for u in units):
                fleet_refuse(f'{config}: no verified scheduling or persistent worker to restore')
        fleet_check_permissions(ctx, units, jobs)
        release_tags = official_release_tags(ctx)
        tag, expected = latest_release(release_tags)
        resume_tracks = {f'tag:{name}' for refs in release_tags.values() for name, _ in refs if '+' not in name}
        receipt['release'] = {'tag': tag, 'head': expected}

        def verify_head(head):
            if head != expected:
                fleet_refuse(f'synced HEAD does not match the verified official release {tag}')

        with contextlib.ExitStack() as locks:
            for config in sorted(targets):
                locks.enter_context(locked(ctx, config, nonblocking=True))
            # A deployment the owner stopped through Kit stays stopped: the refresh
            # neither updates nor starts it, and it does not force the full path.
            kept = {config for config, target in targets.items()
                    if kept_stopped(target, [unit for unit in units if unit.config == config])}
            # After a rename an idle, explicitly stopped installation can still
            # reference the checkout now bound to the replacement deployment.
            owners = {t.repo_dir: t for c, t in targets.items() if c not in kept and t.repo_dir}
            superseded = {c for c in kept if targets[c].repo_dir in owners
                          and all(u['active'] in INACTIVE_STATES and not u['jobs'] for u in rows[c]['before'])}
            before = {}
            for config, target in sorted(targets.items()):
                current = {'step': 'preflight_deployment', 'config': str(config)}
                owner = owners[target.repo_dir] if config in superseded else None
                before[config] = fleet_preflight_target(ctx, target, resume_tracks=resume_tracks,
                                                        check=False, checkout_owner=owner)
            current = {}
            for config in kept:
                rows[config].update(status='kept_stopped', engine_update='not_applied')
            if all(config in kept or fleet_current(target, before[config][1], expected,
                                                   [unit for unit in units if unit.config == config])
                   for config, target in targets.items()):
                # Like `start` on a current deployment: stop nothing, so running
                # workers finish their issues. Nothing is activated, so no check.
                for config, row in rows.items():
                    if config not in kept:
                        row.update(status='current', engine_update='up_to_date')
                receipt['status'] = 'completed'
                return receipt
            # Check each deployment with the engine it will be activated under,
            # before any downtime, so a new release prerequisite holds the fleet.
            preview = locks.enter_context(tempfile.TemporaryDirectory(prefix='orbi-release-'))
            current = {'step': 'preflight_release'}
            release_src = official_release_source(ctx, preview, tag, expected)
            for config, target in sorted(targets.items()):
                if config in superseded:
                    continue
                current = {'step': 'preflight_release', 'config': str(config)}
                run_orbi_check(ctx, target, engine_src=release_src, fix=(
                    f'Orbi {tag} needs a host prerequisite the failed check names (for example a newer gh); '
                    'repair it, then rerun ./install.sh --only orbi'))
            current = {}
            planned = fleet_recheck_key(units, targets, jobs, preserve=superseded)
            if (fleet_managers(ctx) != manager_coverage
                    or fleet_recheck_key(*fleet_inventory(ctx, managers), preserve=superseded) != planned):
                fleet_refuse('fleet inventory or jobs changed after preflight')
            for config, target in targets.items():
                if fleet_recheck_files(ctx, target, before[config]):
                    fleet_refuse(f'{config}: deployment files changed after preflight')
                require_engine_checkout(ctx, target, source_repo=target.repo_dir)
                require_clean_checkout(ctx, target)
            receipt['status'] = 'incomplete'

            def action(unit, step, verb, *args):
                nonlocal current
                if unit.config in superseded:
                    fleet_refuse(f'{unit.label}: superseded deployment no longer idle')
                row = rows[unit.config]
                current = {'step': step, 'unit': unit.label}
                row['status'] = 'in_progress'
                report_stage()
                unit.manager.call(ctx, verb, *args)
                row['steps'].append({**current, 'status': 'ok'})
                current = {}
                report_stage()

            for unit in units:
                if not unit.triggers:
                    continue
                current = {'step': 'recheck_trigger', 'unit': unit.label}
                fleet_verify_units(ctx, (unit,))
                if unit.enabled != 'disabled':
                    action(unit, 'disable_trigger', 'disable',
                           *(['--runtime'] if unit.enabled == 'enabled-runtime' else []), unit.name)
                current = {'step': 'recheck_trigger_before_stop', 'unit': unit.label}
                if fleet_verify_units(ctx, (unit,))[unit.label] not in INACTIVE_STATES:
                    action(unit, 'stop_trigger', 'stop', unit.name)
            current = {'step': 'verify_triggers_quiescent'}
            fleet_verify_units(ctx, (u for u in units if u.triggers), idle=True)

            # Discover newly queued jobs after quiescing triggers, rather than
            # cancelling by an id from the frozen plan. Other units are untouched.
            interrupted, previously_active = set(), set()
            for manager in managers:
                for job, (name, verb) in fleet_jobs(ctx, manager).items():
                    unit = next((u for u in units if u.manager == manager and u.name == name), None)
                    if unit and verb in START_JOB_TYPES:
                        current = {'step': 'recheck_pending_start', 'unit': unit.label}
                        fleet_verify_units(ctx, (unit,))
                        if fleet_jobs(ctx, manager).get(job) != (name, verb):
                            fleet_refuse(f'{unit.label}: pending start changed before cancellation')
                        action(unit, 'cancel_start', 'cancel', job)
                        interrupted.add(unit.label)
            for unit in units:
                if unit.triggers:
                    continue
                current = {'step': 'recheck_service', 'unit': unit.label}
                active = fleet_verify_units(ctx, (unit,))[unit.label]
                if active in ACTIVE_STATES or unit.active in ACTIVE_STATES:
                    previously_active.add(unit.label)
                if active in DRAIN_STATES or unit.label in interrupted:
                    action(unit, 'stop_service', 'stop', unit.name)
                    interrupted.add(unit.label)
                elif unit.label in previously_active:
                    interrupted.add(unit.label)  # ran at entry but finished during trigger shutdown
            current = {'step': 'verify_fleet_quiescent'}
            if fleet_managers(ctx) != manager_coverage:
                fleet_refuse('local manager coverage changed while stopping')
            stopped, bound, _ = fleet_inventory(ctx, managers, known_units=units)
            if ([(u.manager, u.name, u.config, u.binding) for u in stopped] !=
                    [(u.manager, u.name, u.config, u.binding) for u in units] or bound != targets):
                fleet_refuse('fleet bindings changed while stopping')
            fleet_verify_units(ctx, units, idle=True)
            fleet_no_jobs(ctx, units)
            for config, row in rows.items():
                row['status'] = 'kept_stopped' if config in kept else 'stopped'

            # Do not activate a deployment until its exact stable release is
            # pinned and check has passed. Stop on the first failure; later
            # deployments remain quiescent rather than resuming speculatively.
            for config, target in sorted(targets.items()):
                if config in kept:
                    continue
                row = rows[config]
                owned = tuple(unit for unit in units if unit.config == config)
                current = {'step': 'recheck_before_update', 'config': str(config)}
                fleet_verify_units(ctx, owned, idle=True)
                fleet_no_jobs(ctx, owned)
                if fleet_recheck_files(ctx, target, before[config]):
                    fleet_refuse(f'{config}: deployment changed while stopping')
                require_engine_checkout(ctx, target, source_repo=target.repo_dir)
                require_clean_checkout(ctx, target)
                progress = {}
                current['step'] = 'apply_release'
                report_stage()
                try:
                    target, head, identities = apply_release_locked(
                        ctx, target, lambda: deployment_from(config), row['steps'], current, progress,
                        source_track='tag:' + tag, verify_head=verify_head)
                finally:
                    row['engine_update'] = progress.get('engine_update', 'not_applied')
                row['engine_update'] = 'up_to_date' if head == before[config][1] else 'updated'
                row['status'] = 'validated'
                current = {'step': 'recheck_before_start', 'config': str(config)}
                report_stage()
                fleet_verify_units(ctx, owned, idle=True)
                fleet_no_jobs(ctx, owned)
                if fleet_recheck_files(ctx, target, (identities, head, before[config][2])):
                    fleet_refuse(f'{config}: validated pin or file identity changed before activation')
                worker_requested = False
                for unit in sorted((u for u in owned if not u.triggers),
                                   key=lambda u: (u.label not in previously_active, u.label)):
                    timer_worker = (unit.manager, unit.name) in worker_timers and unit.runner
                    if timer_worker:
                        if unit.label not in interrupted or worker_requested:
                            continue
                    elif (unit.label not in standalone and
                          (unit.label not in previously_active or unit.service_type == 'oneshot')):
                        continue  # only restore persistent services outside the timer-worker path
                    current = {'step': 'recheck_service_before_start', 'unit': unit.label}
                    fleet_verify_units(ctx, (unit,), idle=True)
                    baseline = fleet_unit(ctx, unit.manager, unit.name).get('ExecMainStartTimestampMonotonic', '')
                    action(unit, 'start_service_requested', 'start', unit.name)
                    current = {'step': 'verify_service_start', 'unit': unit.label}
                    values = fleet_unit(ctx, unit.manager, unit.name)
                    timestamp = values.get('ExecMainStartTimestampMonotonic', '')
                    if (values.get('Result') != 'success' or values.get('ConditionResult') != 'yes'
                            or not baseline.isdecimal() or not timestamp.isdecimal() or int(timestamp) <= int(baseline)
                            or not (values['ActiveState'] == 'active' or
                                    (timer_worker or unit.service_type == 'oneshot') and
                                    values['ActiveState'] == 'inactive' and values.get('ExecMainStatus') == '0')):
                        fleet_refuse(f'{unit.label}: requested service start not verified')
                    row['steps'].append({**current, 'status': 'ok'})
                    worker_requested |= timer_worker
                workers = {(u.manager, u.name): u for u in owned if not u.triggers}
                for unit in (u for u in owned if u.triggers):
                    slot = re.fullmatch(r'.+@([0-9]+)\.timer', unit.name)
                    if slot and int(slot[1]) > target.max_concurrency:
                        continue  # A failed worker from a removed slot can still have an inventoried timer.
                    current = {'step': 'recheck_trigger_before_enable', 'unit': unit.label}
                    fleet_verify_units(ctx, (unit,))
                    action(unit, 'enable_trigger', 'enable',
                           *(['--runtime'] if unit.enabled == 'enabled-runtime' else []), unit.name)
                    # Enable may reload both the timer and the worker it can start immediately.
                    current = {'step': 'recheck_trigger_before_start', 'unit': unit.label}
                    fleet_verify_units(ctx, (unit, workers[unit.manager, unit.triggers]))
                    action(unit, 'start_trigger_requested', 'start', unit.name)
                    current = {'step': 'verify_scheduling', 'unit': unit.label}
                    values = fleet_unit(ctx, unit.manager, unit.name)
                    if (values.get('ActiveState') != 'active' or values.get('SubState') not in {'waiting', 'running'}
                            or values.get('UnitFileState') not in {'enabled', 'enabled-runtime'}):
                        fleet_refuse(f'{unit.label}: timer not confirmed enabled and scheduling')
                    row['steps'].append({**current, 'status': 'ok'})
                if any(s['step'] in {'verify_service_start', 'verify_scheduling'} for s in row['steps']):
                    row['status'] = 'started'
                current = {}
        receipt['status'] = 'completed'
    except (ControlError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        if receipt['status'] != 'incomplete':
            receipt['status'] = 'held'
        message = error.message if isinstance(error, ControlError) else type(error).__name__
        if isinstance(error, OSError) and error.filename:
            message += f': {error.filename}'
        receipt['error'] = {**current, 'message': message}
        if isinstance(error, ControlError) and error.fix:
            receipt['error']['fix'] = error.fix
        for row in rows.values():
            if (current.get('config') == row['config'] or current.get('unit') in row['units']):
                row['failed_step'] = current.get('step', 'preflight')
                row['status'] = 'failed'
        receipt['recovery'] = ('No deployment was stopped. Fix the cause above and rerun ./install.sh --only orbi, '
                               'or use ./install.sh --skip orbi to leave the fleet untouched.' if receipt['status'] == 'held'
                               else 'Inspect the named manager, unit and config states before deliberate repair. No rollback attempted.')
    return receipt


@dataclasses.dataclass(frozen=True)
class HostSlot:
    descriptor: str
    index: int
    owner: str
    identity: str
    inode: tuple[int, int] | None


def slot_process_start(pid):
    """Linux /proc stat field 22; the comm field may contain spaces and parentheses."""
    try:
        process = HOST_PROC / pid
        head, _, tail = bounded_text(process / 'stat', 4096).rpartition(')')
        fields = tail.split()
        if (head.startswith(pid + ' (') and len(fields) >= 20 and fields[0] not in {'X', 'Z'}
                and fields[19].isdecimal() and process.stat().st_uid == os.getuid()):
            return fields[19]
    except (OSError, ValueError):
        pass
    return None


def host_slot_issue(main, pid, repo_dir, *, unique=False):
    """Read a slot record locked by this service PID, not a stale file."""
    found = None
    try:
        for i, fd in enumerate(islice((main / 'fd').iterdir(), HOST_DETAIL_LIMIT + int(unique))):
            if i == HOST_DETAIL_LIMIT:
                return None  # a truncated descriptor scan cannot establish uniqueness
            try:
                path = fd.readlink()
            except OSError:
                continue  # descriptors can close during inspection
            match = re.fullmatch(r'slot-([1-9][0-9]{0,19})', path.name)
            if path.parent != repo_dir / '.orbi/slots' or not match:
                continue
            try:
                info = fd.stat() if unique else None
                lock = bounded_text(main / 'fdinfo' / fd.name, 4096)
                pattern = rf'^lock:\s+[0-9]+: FLOCK\s+ADVISORY\s+WRITE\s+{pid}\s+'
                if unique:
                    # Compare the inode number; fdinfo's superblock device is
                    # not necessarily the file's st_dev (e.g. Btrfs subvolumes).
                    pattern += rf'[0-9a-f]+:[0-9a-f]+:{info.st_ino}\s'
                if not re.search(pattern, lock, re.M):
                    continue
                owner, _, identity = bounded_text(fd, 1024).partition('\n')
                if unique and (owner != pid or found is not None or not os.path.samestat(info, fd.stat())
                               or not os.path.samestat(info, path.stat())):
                    return None
                if owner == pid:
                    inode = (info.st_dev, info.st_ino) if unique else None
                    found = HostSlot(fd.name, int(match[1]), owner, identity.strip(), inode)
                    if not unique:
                        return found
            except (OSError, ValueError):
                if unique:
                    return None
    except OSError:
        return None
    return found


def host_process_cwd(pid):
    return (HOST_PROC / pid / 'cwd').readlink()


def host_worktree_branches(ctx, repo_dir, group, pid):
    """Only worktrees in use by processes of this unit are candidate evidence."""
    try:
        pids = bounded_text(HOST_CGROUP / group.relative_to('/') / 'cgroup.procs', 4096).splitlines()
    except (OSError, ValueError):
        return set()
    if pid not in pids:
        return set()
    root = repo_dir / '.worktrees'
    worktrees = set()
    for child in pids:
        if not re.fullmatch(r'[1-9][0-9]*', child):
            continue
        try:
            parts = host_process_cwd(child).relative_to(root).parts
            if parts:
                worktree = root / parts[0]
                if (worktree / '.git').is_file():
                    worktrees.add(worktree)
        except (OSError, ValueError):
            continue
    branches = set()
    for worktree in sorted(worktrees)[:HOST_DETAIL_LIMIT]:
        try:
            proc = ctx.run(['git', '-C', str(worktree), 'symbolic-ref', '--quiet', 'HEAD'],
                           env={k: v for k, v in ctx.env.items() if not k.startswith('GIT_')}, allow_failure=True)
        except (ControlError, OSError, UnicodeError):
            continue
        if not proc.returncode and len(proc.stdout) <= 1024 and proc.stdout.startswith('refs/heads/'):
            branches.add(proc.stdout.removeprefix('refs/heads/').rstrip('\n'))
    return branches


def host_worker_issue(ctx, row, target, binding):
    pid = binding.get('MainPID', '')
    invocation = binding.get('InvocationID', '')
    if not re.fullmatch(r'[1-9][0-9]*', pid) or not re.fullmatch(r'[0-9a-f]{32}', invocation):
        return None
    repo_dir = target.repo_dir or target.config_path.parent
    slot = host_slot_issue(HOST_PROC / pid, pid, repo_dir)
    identities = [(repo, m[1]) for repo in target.source_repos
                  if slot and (m := re.fullmatch(re.escape(repo) + r'#([1-9][0-9]{0,19})', slot.identity))]
    provenance = 'current service PID + locked Orbi slot'
    if not identities:
        group = Path(binding.get('ControlGroup', ''))
        if not group.is_absolute() or '..' in group.parts or group.name != row['unit']:
            return None
        branches = host_worktree_branches(ctx, repo_dir, group, pid)
        identities = [(repo, m[1]) for repo in target.source_repos for branch in branches
                      if (m := re.fullmatch(re.escape(f"orbi/{repo.replace('/', '-')}-issue-")
                                            + r'([1-9][0-9]{0,19})', branch))]
        provenance = 'current service cgroup + Orbi worktree branch'
    if len(identities) != 1:
        return None
    try:
        current = service_binding(ctx, row['unit'], row['manager'])
    except (ControlError, OSError, UnicodeError):
        return None
    if (current.get('ActiveState') != 'active'
            or any(current.get(key) != binding.get(key) for key in
                   ('MainPID', 'InvocationID', 'WorkingDirectory', 'FragmentPath'))):
        return None
    repo, number = identities[0]
    return {'state': 'running', 'issue': {'number': int(number),
            'url': f'https://github.com/{repo}/issues/{number}'}, 'provenance': provenance}


def prune_settings(raw, section, keys):
    """Accept simple generated directives, not ambiguous systemd quoting or continuations."""
    current, values = None, {key: [] for key in keys}
    for line in raw.decode('utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith(('#', ';')):
            continue
        if line.endswith('\\'):
            raise ValueError('continued directive')
        if line.startswith('['):
            current = line
        elif current == section:
            key, sep, value = line.partition('=')
            if sep and key.strip() in values:
                if '\\' in value:
                    raise ValueError('escaped directive')
                values[key.strip()].append(value.strip())
    return values


def prune_config_path(ctx, value):
    path = Path(value.replace('%h', str(home_dir(ctx))))
    if not path.is_absolute() or '%' in str(path) or '$' in str(path):
        raise ValueError('unverified config path')
    return checked_path(path, 'prune config').resolve()


def prune_candidate(ctx, service, *, configs=None):
    """Use an explicit generated service binding, not its name or a pin mismatch."""
    prefix = service.name.removesuffix('@.service')
    timer = service.with_suffix('.timer')
    try:
        identities = []
        for path in (service, timer):
            checked_path(path, 'prune unit')
            try:
                info = path.stat()
            except FileNotFoundError:
                if path == timer:
                    continue
                return None
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                    or info.st_mode & 0o022):
                return None
            identities.append((path, info.st_dev, info.st_ino, bounded_bytes(path)))
        raw = identities[0][-1]
        settings = prune_settings(raw, '[Service]', ('ExecStart', 'Environment', 'EnvironmentFile',
                                                     'PassEnvironment', 'UnsetEnvironment'))
        if len(settings['ExecStart']) != 1 or '' in settings['Environment']:
            return None
        command = host_orbi_command(shlex.split(settings['ExecStart'][0]))
        if not command['runner']:
            return None
        refs = {prune_config_path(ctx, value) for value in command['configs']}
        refs.update(prune_config_path(ctx, token.partition('=')[2])
                    for raw_env in settings['Environment'] for token in shlex.split(raw_env)
                    if token.startswith('ORBI_CONFIG='))
        if len(refs) != 1 or any('ORBI_CONFIG' in raw_env for raw_env in
                                 settings['PassEnvironment'] + settings['UnsetEnvironment']):
            return None
        config, = refs
        for item in identities:
            install = prune_settings(item[-1], '[Install]', ('Alias', 'Also'))
            if install['Alias'] or install['Also']:
                return None
        if len(identities) == 2:
            targets = prune_settings(identities[1][-1], '[Timer]', ('Unit',))['Unit']
            if targets and targets != [prefix + '@%i.service']:
                return None
        for raw_env in settings['EnvironmentFile']:
            values = shlex.split(raw_env)
            if len(values) != 1 or re.search(r'[*?\[\]]', values[0]):
                return None
            value, = values
            env_file = prune_config_path(ctx, value.removeprefix('-'))
            try:
                if 'ORBI_CONFIG' in bounded_text(env_file):
                    return None  # The apparent config may not be the one this unit uses.
            except FileNotFoundError:
                if not value.startswith('-'):
                    return None
        try:
            mode = checked_path(config, 'prune config').stat().st_mode
        except FileNotFoundError:
            return ({'prefix': prefix, 'config': str(config), 'reason': 'config_missing',
                     'units': [str(item[0]) for item in identities]}, None, identities)
        if not stat.S_ISREG(mode):
            return None
        target = deployment_from(config, tomllib.loads(bounded_text(config)))
        if target.prefix != prefix or target.repo_dir is None or len(target.source_repos) != 1:
            return None
        if configs is not None:
            configs.add(config)
        try:
            target.repo_dir.stat()
        except FileNotFoundError:
            return ({'prefix': prefix, 'config': str(config), 'reason': 'repo_missing',
                     'units': [str(item[0]) for item in identities]}, target, identities)
    except (ControlError, OSError, ValueError, RuntimeError):
        pass  # No positive stale/ownership evidence: leave the files alone.
    return None


def prune_has_overrides(ctx, template):
    """Check the manager's actual search paths for systemd drop-ins."""
    try:
        proc = ctx.run(['systemctl', '--user', 'show', '-p', 'UnitPath', '--value'], allow_failure=True)
        search = [Path(path) for path in shlex.split(proc.stdout)]
        if proc.returncode or not search or any(not path.is_absolute() for path in search):
            raise ValueError('missing unit search path')
        for suffix in ('.service', '.timer'):
            prefix = template.name.removesuffix('@.service')
            dropins = [prefix + '@' + suffix + '.d', suffix[1:] + '.d']
            dropins.extend(prefix[:index + 1] + suffix + '.d'
                           for index, char in enumerate(prefix) if char == '-')
            for folder in {template.parent, *search}:
                for name in dropins:
                    try:
                        (folder / name).lstat()
                    except FileNotFoundError:
                        continue
                    return True
    except (OSError, ValueError) as exc:
        raise ControlError('scheduler_unavailable', 'cannot verify user unit search paths or overrides',
                           fix='restore systemctl --user UnitPath and read access before retrying prune') from exc
    return False


def prune_has_instances(ctx, prefix):
    """Do not probe names with `show`: that can load an otherwise unloaded unit."""
    if any(name.startswith(prefix + '@') for name, _ in scheduler_jobs(ctx).values()):
        return True
    installed = scheduler_units(ctx, prefix, 'list-unit-files')
    return bool(installed - {prefix + '@.timer', prefix + '@.service'}
                or scheduler_units(ctx, prefix, 'list-units'))


def registered_worktrees(git):
    """NUL-delimited paths and fields also preserve spaces/newlines in checkout names."""
    records = git('worktree', 'list', '--porcelain', '-z').stdout.split('\0\0')
    worktrees = {}
    for record in filter(None, records):
        fields = dict(field.partition(' ')[::2] for field in record.split('\0'))
        worktrees[Path(fields['worktree'])] = fields
    return worktrees


def prune_fetch_base(git, repo_dir, base):
    # Share Orbi's lock when writing its shared origin tracking ref.
    lock = checked_path(repo_dir / '.orbi/base-sync.lock', 'Orbi base sync lock')
    lock.parent.mkdir(exist_ok=True)
    if lock.exists() and not lock.is_file():
        return None, 'Orbi base sync lock is not a regular file; check the deployment and preview again'
    with lock.open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return None, 'Orbi base sync is busy; wait for it to finish and preview again'
        try:
            git('fetch', '--no-tags', '--no-prune', '--no-prune-tags', '--no-recurse-submodules',
                '--no-auto-maintenance', '--no-write-fetch-head', '--refmap=', 'origin',
                f'refs/heads/{base}:refs/remotes/origin/{base}')
            return git('rev-parse', '--verify', f'refs/remotes/origin/{base}^{{commit}}').stdout.strip(), None
        except (ControlError, OSError, ValueError):
            return None, 'base fetch failed; check origin and access, then preview again'


def prune_issue_reason(ctx, repo, number):
    issue = github_read(ctx, ['issue', 'view', str(number), '--repo', f'github.com/{repo}', '--json', 'number,state'])
    if (not isinstance(issue, dict) or type(issue.get('number')) is not int
            or issue['number'] != number or issue.get('state') not in ('OPEN', 'CLOSED')):
        return 'issue state unavailable; check gh auth status and repository access'
    return 'issue open' if issue['state'] == 'OPEN' else None


def prune_worktree_local_reason(git, path, branch, fields, worktrees, base, base_tip):
    try:
        checked_path(path / '.git', 'registered worktree')
    except ControlError:
        return 'worktree path traverses a symlink'
    if 'locked' in fields or 'prunable' in fields:
        return 'worktree is locked or prunable'
    if (not (path / '.git').is_file() or path.resolve() != path
            or any(other != path and (other.is_relative_to(path) or info.get('branch') == branch)
                   for other, info in worktrees.items())):
        return 'worktree path or branch ownership is ambiguous'
    ancestor = git('merge-base', '--is-ancestor', branch, base_tip, allow_failure=True)
    if ancestor.returncode == 1:
        return f'branch not merged into origin/{base}'
    if ancestor.returncode:
        return 'branch ancestry unavailable'
    if git('status', '--porcelain', '--untracked-files=all', '--ignore-submodules=none', cwd=path).stdout:
        return 'worktree dirty'
    return None


def prune_worktree_live_reason(repo_dir, path, identity):
    # A worker can still own delivery while between commands in its worktree.
    # Check the same locked-slot record consulted by host_worker_issue.
    try:
        slots = checked_path(repo_dir / '.orbi/slots', 'Orbi slots')
        try:
            entries = list(slots.iterdir())
        except FileNotFoundError:
            entries = []
        for slot in entries:
            if not re.fullmatch(r'slot-[1-9][0-9]*', slot.name):
                continue
            checked_path(slot, 'Orbi slot')
            if not stat.S_ISREG(slot.stat().st_mode):
                return 'Orbi slot inventory unavailable'
            with slot.open() as handle:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    owner, _, delivery = handle.read(1024).partition('\n')
                    delivery = delivery.strip()
                    if delivery.casefold() == identity.casefold():
                        return 'worktree issue has a live Orbi slot'
                    if not (re.fullmatch(r'[1-9][0-9]*', owner)
                            and re.fullmatch(r'[^/\s]+/[^/\s]+#[1-9][0-9]*', delivery)):
                        return 'live Orbi slot has no verifiable issue; wait for the worker and preview again'
    except (ControlError, OSError, ValueError):
        return 'Orbi slot inventory unavailable; check the deployment and preview again'

    # Unlike status attribution, examine every visible cwd, including non-systemd workers.
    try:
        host_process_cwd('self')  # An unavailable procfs cannot prove a worktree idle.
        for process in HOST_PROC.iterdir():
            if not re.fullmatch(r'[1-9][0-9]*', process.name):
                continue
            try:
                cwd = host_process_cwd(process.name)
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue  # exited, no userspace cwd, or outside local process visibility
            if cwd.is_relative_to(path) or Path(str(cwd).removesuffix(' (deleted)')).is_relative_to(path):
                return 'process cwd in worktree'
    except OSError:
        return 'process cwd inventory unavailable; check local procfs and preview again'
    return None


def prune_repo_worktrees(ctx, row, target, apply):
    repo_dir = target.repo_dir
    root = repo_dir / '.worktrees'
    # Do not inherit checkout redirects or allow Git to refresh the worktree index on status.
    env = {k: v for k, v in ctx.env.items() if not k.startswith('GIT_')}
    env.update(GIT_NO_REPLACE_OBJECTS='1', GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0',
               GIT_ASKPASS='/bin/false', SSH_ASKPASS_REQUIRE='never')

    def git(*argv, cwd=repo_dir, **kwargs):
        return ctx.run(['git', '-C', cwd, *argv], env=env, cwd=cwd, **kwargs)

    checked_path(root, 'worktree directory')
    if not root.is_dir():
        return
    worktrees = registered_worktrees(git)
    if next(iter(worktrees), None) != repo_dir or 'bare' in worktrees[repo_dir]:
        row['reason'] = 'repo_dir is not the canonical checkout'
        return
    repo = row['repo']
    prefix = re.escape(f"refs/heads/orbi/{repo.replace('/', '-')}-issue-")
    entries = [(path, fields, int(match[1])) for path, fields in worktrees.items()
               if path != root and path.is_relative_to(root)
               and (match := re.fullmatch(prefix + r'([1-9][0-9]{0,19})', fields.get('branch', '')))]
    if not entries:
        return
    base = target.data.get('base_branch', 'main')
    urls = git('config', '--get-all', 'remote.origin.url', allow_failure=True).stdout.splitlines()
    url = urls[0] if len(urls) == 1 else ''
    origin = parse_github_remote(url) if url.startswith(('https://github.com/', 'git@github.com:', 'ssh://git@github.com/')) else None
    if not origin or origin.casefold() != repo.casefold():
        base_tip, reason = None, 'origin does not match deployment source_repo; check the deployment config'
    elif (not isinstance(base, str) or not base or base.startswith('-')
          or git('check-ref-format', f'refs/heads/{base}', allow_failure=True).returncode):
        base_tip, reason = None, 'invalid base_branch; correct the deployment config'
    else:
        base_tip, reason = prune_fetch_base(git, repo_dir, base)
    for path, fields, number in entries:
        branch = fields['branch']
        item = {'path': str(path), 'branch': branch.removeprefix('refs/heads/'), 'issue': number}
        keep = reason
        identity = f'{repo}#{number}'
        try:
            if base_tip:
                keep = (prune_issue_reason(ctx, repo, number)
                        or prune_worktree_local_reason(git, path, branch, fields, worktrees, base, base_tip)
                        or prune_worktree_live_reason(repo_dir, path, identity))
            if not keep and apply:
                usage = worktree_usage(ctx, path)
                # A checkout can change, a worker can start, or the issue can reopen during measurement.
                keep = prune_issue_reason(ctx, repo, number)
                if not keep:
                    current = registered_worktrees(git)
                    if current.get(path) != fields:
                        keep = 'worktree registration changed; preview again'
                    else:
                        keep = (prune_worktree_local_reason(git, path, branch, fields, current, base, base_tip)
                                or prune_worktree_live_reason(repo_dir, path, identity))
        except (ControlError, OSError, ValueError):
            keep = 'Git or filesystem check failed; inspect the worktree and preview again'
        if keep:
            row['kept'].append({**item, 'reason': keep})
            continue
        row['candidates'].append(item)
        if not apply:
            continue
        try:
            git('worktree', 'remove', '--', path, timeout=MUTATION_TIMEOUT)
        except (ControlError, OSError, ValueError):
            row['kept'].append({**item, 'reason': 'git worktree remove did not complete; inspect the checkout and registration'})
            continue
        removed = {**item, 'branch_deleted': False, 'bytes_freed': usage['bytes']}
        row['removed'].append(removed)
        if row['bytes_freed'] is not None:
            row['bytes_freed'] = (row['bytes_freed'] + usage['bytes'] if usage['bytes'] is not None else None)
        try:
            # Make -d check the fetched base even if local HEAD is stale or the PR upstream is gone.
            # Git takes the first branch.merge value, so remap that ref for this command only.
            key = f"branch.{item['branch']}"
            upstream = git('config', '--get-all', f'{key}.merge', allow_failure=True).stdout.splitlines()
            merge = upstream[0] if upstream else f'refs/heads/{base}'
            if git('check-ref-format', merge, allow_failure=True).returncode:
                raise ValueError('invalid branch merge ref')
            if git('merge-base', '--is-ancestor', branch, base_tip, allow_failure=True).returncode:
                raise ValueError('branch changed')
            git('-c', f'{key}.remote=kit-orbi-prune', '-c', f'{key}.merge={merge}',
                '-c', f'remote.kit-orbi-prune.fetch={merge}:refs/remotes/origin/{base}', 'branch', '-d', '--', item['branch'])
            removed['branch_deleted'] = True
        except (ControlError, OSError, ValueError):
            removed['reason'] = 'local branch kept; inspect its tip and upstream before deleting it'
        if usage['bytes'] is None:
            removed['size_reason'] = usage['reason']


def prune_worktrees(ctx, apply, audit, configs):
    coverage = {'state': 'ok', 'problems': []}
    targets = {}
    for config in sorted(configs | host_config_paths(ctx, coverage)):
        try:
            path = checked_path(config, 'deployment config')
            target = deployment_from(path, tomllib.loads(bounded_text(path)))
        except (ControlError, OSError, ValueError, RuntimeError):
            continue
        if (target.repo_dir and len(target.source_repos) == 1
                and re.fullmatch(r'[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+', target.source_repos[0])):
            targets.setdefault(target.repo_dir, []).append(target)
    rows = []
    for repo_dir, deployments in sorted(targets.items()):
        target = deployments[0]
        row = {'repo': target.source_repos[0], 'repo_dir': str(repo_dir),
               'candidates': [], 'removed': [], 'kept': [], 'bytes_freed': 0}
        rows.append(row)
        if any(t.source_repos != target.source_repos or t.data.get('base_branch', 'main') != target.data.get('base_branch', 'main')
               for t in deployments[1:]):
            row['reason'] = 'conflicting deployment configs; correct the bindings and preview again'
            continue
        try:
            prune_repo_worktrees(ctx, row, target, apply)
        except (ControlError, OSError, ValueError, KeyError, RuntimeError):
            row['reason'] = 'worktree inventory unavailable; check checkout paths, Git and base sync lock, then preview again'
        if row['removed']:
            audit.add(target.deploy_home)
    return rows


def command_prune(ctx, args):
    candidates, removed, audit, configs = [], [], set(), set()
    error = None
    try:
        folder = checked_path(user_unit_dir(ctx), 'user unit directory')
        try:
            files = sorted(folder.iterdir())
        except FileNotFoundError:
            files = []
        for service in files:
            if not re.fullmatch(r'orbi(?:-[a-zA-Z0-9_.-]+)?@\.service', service.name):
                continue
            entry = prune_candidate(ctx, service, configs=configs)
            if (entry is not None and not prune_has_overrides(ctx, service)
                    and not prune_has_instances(ctx, entry[0]['prefix'])):
                candidates.append(entry)
        if args.apply:
            for entry in candidates:
                row, target, identities = entry
                service = identities[0][0]
                with locked(ctx, row['config'], nonblocking=True):
                    if (prune_has_overrides(ctx, service)
                            or prune_candidate(ctx, service) != entry
                            or prune_has_instances(ctx, row['prefix'])):
                        raise ControlError('prune_target_changed', f"prune target changed: {row['prefix']}",
                                           fix='inspect the deployment and rerun /orbi prune without --apply')
                    if target:
                        audit.add(target.deploy_home)
                    # There is no concrete unit to stop. Stopping a template
                    # is invalid and stopping an instance could interrupt work.
                    for path, *_ in reversed(identities):
                        path.unlink()
                        removed.append(str(path))
    except ControlError as exc:
        error = exc
    except UnicodeError:
        error = ControlError('scheduler_unavailable', 'cannot decode the user manager inventory',
                             fix='restore readable systemd user-session inventory before retrying prune')
    except OSError:
        error = ControlError('filesystem_error', 'could not read or remove a user unit template',
                             fix='inspect user unit-directory access and rerun /orbi prune without --apply')
    if removed:
        try:
            ctx.run(['systemctl', '--user', 'daemon-reload'])
        except (ControlError, OSError, UnicodeError):
            fix = 'restore the user manager and run systemctl --user daemon-reload'
            if error:
                error.fix += '; ' + fix
            else:
                error = ControlError('daemon_reload_unverified', 'templates removed but user reload unverified',
                                     fix=fix)
    worktrees = prune_worktrees(ctx, args.apply, audit, configs) if not error else []
    for home in sorted(audit):
        record_lifecycle(ctx, home, args, error.code if error else 'pruned')
    if error:
        error.mutated = bool(removed)
        error.evidence['removed'] = removed
        raise error
    return {'action': 'prune', 'platform': ctx.platform, 'dry_run': not args.apply,
            'candidates': [row for row, _, _ in candidates], 'removed': removed, 'worktrees': worktrees}


def github_budget(ctx):
    data = github_read(ctx, ['api', 'rate_limit'])
    budget = {}
    for name, resource in (('graphql', 'graphql'), ('rest', 'core')):
        budget[name] = None
        try:
            info = data['resources'][resource]
            remaining, limit, reset = (info[key] for key in ('remaining', 'limit', 'reset'))
            if not all(type(value) is int and value >= 0 for value in (remaining, limit, reset)):
                continue
            stamp = datetime.fromtimestamp(reset, timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            budget[name] = {'remaining': remaining, 'limit': limit, 'reset': stamp}
        except (KeyError, TypeError, OverflowError, OSError, ValueError):
            continue  # A missing resource must not hide the other one or the inventory.
    return budget


def host_work_count(ctx, repo):
    if not re.fullmatch(r'[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+', repo):
        return None
    label = repository_policy(ctx, repo)['dispatch_label']
    # --label filters are ANDed. The comma in the search qualifier means OR.
    quoted = label if re.fullmatch(r'[\w-]+', label) else json.dumps(label, ensure_ascii=False)
    issues = github_read(ctx, ['issue', 'list', '--repo', repo, '--state', 'open',
                               '--search', f'label:{quoted},ai-fix-needed',
                               '--limit', str(HOST_WORK_LIMIT), '--json', 'number'])
    if isinstance(issues, list) and all(isinstance(issue, dict) and
                                        type(issue.get('number')) is int and issue['number'] > 0
                                        for issue in issues):
        return len({issue['number'] for issue in issues})
    return None


def host_coverage():
    return {'state': 'ok', 'managers': {}, 'problems': [],
            'scope': 'observed local managers only; other users, namespaces, containers and remote hosts unobserved'}


def command_update_all(ctx, args):
    coverage = host_coverage()
    bindings = {}
    _, paths, _ = host_linux(ctx, coverage, bindings=bindings)
    deployments = host_configs(ctx, paths, coverage)
    checkout_owners = Counter(item['target'].deploy_home for item in deployments.values() if 'target' in item)
    release, release_error = None, None
    # Scoped quiesce checks cannot see a second worker in an unobserved manager.
    managers_unavailable = any(item['state'] != 'ok' for item in coverage['managers'].values())
    if deployments and not args.dry_run and not managers_unavailable:
        try:
            release = official_latest_release(ctx)
        except ControlError as error:
            release_error = error
    wait_minutes = args.wait_minutes if args.wait_minutes is not None else FLEET_UPDATE_WAIT_MINUTES
    deadline = time.monotonic() + wait_minutes * 60
    results = []
    for config, item in deployments.items():
        target = item.get('target')
        before = item['engine']
        row = {'config': config, 'repo': item['repo'],
               'deploy_home': str(target.deploy_home) if target else None,
               'old_version': before['version'], 'old_revision': before.get('revision'),
               'scheduling_before': 'unknown'}
        version, revision = before['version'], before.get('revision')
        verified_revision = revision if before['state'] == 'verified' else None
        snapshot, failed_step = {}, 'verify_discovery'
        child = Context(env=ctx.env, platform=ctx.platform, cwd=target.repo_dir if target else ctx.cwd,
                        stdout=ctx.out, stderr=ctx.err, noninteractive=True)
        try:
            if target is None or target.repo_dir is None:
                raise ControlError('config_invalid', 'cannot bind this config to a repo_dir',
                                   fix='verify the native config and its canonical repo_dir before updating')
            if checkout_owners[target.deploy_home] > 1:
                raise ControlError('config_conflict', 'multiple configs share this deployment engine checkout',
                                   fix='verify that each config has its own deploy_home before updating')
            # Orbi installs a weekly `-insights` service beside each deployment's workers.
            if any(unit['manager'] != 'user' or unit['binding']['state'] != 'verified' or not re.fullmatch(
                    re.escape(target.prefix) + r'(?:-insights)?@(?:[1-9][0-9]*)?\.service', unit['unit'])
                   or (unit['kind'] == 'runner' and unit['unit'].startswith(target.prefix + '-insights@'))
                   or any(timer != unit['unit'].removesuffix('.service') + '.timer'
                          for timer in unit['timers'])
                   for unit in bindings.get(config, ())):
                raise ControlError('unit_conflict', 'deployment has units outside its supported user timer/service scope',
                                   fix='inspect /orbi status all --verbose; update only after verifying ownership')
            if managers_unavailable:
                raise ControlError('scheduler_unavailable', 'a local manager inventory is unavailable; fleet ownership cannot be verified',
                                   fix='restore manager read access and inspect /orbi status all --verbose before updating')
            if release_error is not None:
                failed_step = 'resolve_release'
                raise ControlError(release_error.code, release_error.message,
                                   fix=release_error.fix or 'verify connectivity and the official Orbi release tags before retrying')
            failed_step = 'preflight'
            child_args = argparse.Namespace(**{**vars(args), 'config': config, 'repo_dir': str(target.repo_dir),
                                               'wait': True})
            receipt = maintain_existing(child, child_args, target=target, fleet_row=row,
                                        release=release, deadline=deadline)
            snapshot = receipt['scheduler']
            row['status'] = receipt['status']
        except (ControlError, OSError, UnicodeError, subprocess.SubprocessError) as error:
            exc = error if isinstance(error, ControlError) else lifecycle_failure(
                child, target, error, target_path=config, steps=[],
                current={'step': 'preflight', 'mutation': 'none'}, mutated=False, evidence={})
            evidence = exc.evidence
            snapshot = evidence.get('scheduler', {})
            failed = (evidence.get('steps') or [{'step': failed_step}])[-1]['step']
            row.update(status='pending' if exc.code == 'update_busy' and failed == 'wait_for_workers' else 'failed',
                       failed_step=failed,
                       error={'code': exc.code, 'message': exc.message, 'fix': exc.fix, 'mutated': exc.mutated})
            for key in ('steps', 'repair_command', 'pending_services', 'disabled_timers', 'engine_update', 'activation'):
                if key in evidence:
                    row[key] = evidence[key]
        if child.lifecycle_home is not None:
            try:
                after = local_deployment_summary(child, deployment_from(target.config_path), metadata_only=True)['engine']
                version = after['version']
                revision = after['revision'] or (row['old_revision'] if row['status'] == 'pending' else None)
                verified_revision = revision if after['state'] == 'verified' else None
            except (ControlError, OSError, UnicodeError, subprocess.SubprocessError):
                version = revision = verified_revision = None
        row.update(new_version=version, new_revision=revision,
                   scheduling_after=fleet_scheduling(target, snapshot),
                   version_drift=('unknown' if not release or not verified_revision else
                                  'none' if verified_revision == release[1] else 'remaining'))
        record_lifecycle(child, child.lifecycle_home, args, row.get('error', {}).get('code', row['status']))
        results.append(row)
    incomplete = any(row['status'] in {'failed', 'pending'} for row in results) or any(
        not problem.get('non_orbi') for problem in coverage['problems'])
    return {'action': 'update', 'scope': 'host', 'platform': ctx.platform,
            'status': 'incomplete' if incomplete else 'planned' if args.dry_run else 'complete',
            'dry_run': args.dry_run, 'coverage': coverage,
            'release': {'tag': release[0], 'revision': release[1]} if release else None,
            'wait_minutes': wait_minutes, 'deployments': results}


def host_status_snapshot(ctx):
    """Share local deployment and worker evidence without GitHub reads."""
    coverage = host_coverage()
    worker_bindings = {}
    if ctx.platform == 'linux':
        rows, paths, worker_bindings = host_linux(ctx, coverage)
    else:
        rows, paths = host_darwin(ctx, coverage)
    deployments = host_configs(ctx, paths, coverage)
    for item in deployments.values():
        item['worktree_usage'] = deployment_worktree_usage(ctx, item.get('target'))
    config_fields = ('repos', 'provider', 'model', 'metered', 'thinking', 'max_concurrency')
    bound = set()
    for row in rows:
        config = row['binding']['config']
        deployment = deployments.get(config)
        row.update(repo=None, engine={'state': 'unknown', 'version': None})
        if deployment:
            bound.add(config)
            row.update(repo=deployment['repo'], engine=deployment['engine'], worktree_usage=deployment['worktree_usage'],
                       last_lifecycle=deployment.get('last_lifecycle'))
            row['binding'] = deployment['binding']
            target = deployment.get('target')
            if target:
                row.update({key: deployment[key] for key in config_fields})
                binding = worker_bindings.get((row['manager'], row['unit']))
                if binding is not None:
                    row['worker'] = current_run(ctx, target, target.source_repos, row['unit'], manager=row['manager'])
                    if row['worker']['state'] == 'active/issue unknown':
                        if worker := host_worker_issue(ctx, row, target, binding):
                            row['worker'] = worker
    for config, item in deployments.items():
        if config not in bound:
            rows.append({'manager': None, 'unit': None, 'timer': None, 'kind': 'config-only',
                         'loaded': False, 'installed': False, 'scheduler': 'prepared-only', 'state': 'prepared-only',
                         'repo': item['repo'], 'engine': item['engine'], 'binding': item['binding'],
                         'last_lifecycle': item.get('last_lifecycle'), 'worktree_usage': item['worktree_usage'],
                         'worker': {'state': 'not observed'}, 'next_trigger': None,
                         **{key: item[key] for key in config_fields if key in item}})
    document = {'action': 'status', 'scope': 'host', 'platform': ctx.platform, 'coverage': coverage,
                'totals': {'observed_workers': sum(r['kind'] == 'runner' and r['loaded'] is True for r in rows),
                           'observed_running_services': sum(r['kind'] == 'runner' and r['scheduler'] in ACTIVE_STATES for r in rows),
                           'discoverable_configs': len(deployments)}, 'rows': rows}
    return document, deployments


def command_status_all(ctx, *, work):
    document, deployments = host_status_snapshot(ctx)
    if work:
        rows = document['rows']
        # GitHub repo names are case-insensitive; retain the config spelling in the receipt.
        repos = sorted({repo for item in deployments.values() for repo in item.get('repos', [])})
        repo_counts, errors = {}, {}
        for repo in sorted({repo.lower() for repo in repos}):
            try:
                repo_counts[repo] = host_work_count(ctx, repo)
            except ControlError as exc:
                repo_counts[repo] = None
                errors[repo] = {'message': exc.message, 'fix': exc.fix}
        counts = {repo: repo_counts[repo.lower()] for repo in repos}
        if errors:
            document['work_errors'] = errors
        scheduled_or_busy = {row['binding']['config'] for row in rows if row['kind'] == 'runner'
                             and (row['scheduler'] in ACTIVE_STATES or any(
                                 timer['state'] in ACTIVE_STATES for timer in row.get('timers', {}).values()))}
        document['work'] = counts
        document['suggestions'] = [f'no work: consider /orbi stop {repo} or set {repo} slots 1'
                                   for config, item in deployments.items() if config in scheduled_or_busy
                                   and (repo := item['repo']) and counts[repo] == 0]
    # Report what remains after any opt-in issue lookups have consumed budget.
    document['github_budget'] = github_budget(ctx)
    return document


READ_ACTIONS = {
    'explain': ('explain N', 'Show claim or resume reasons and attempts for one issue.'),
    'config': ('config', 'Show effective non-secret settings and their sources.'),
    'health': ('health', 'Check deployment prerequisites, doctor verdict and host load without repairs.'),
    'workers': ('workers', 'Inspect configured local worker slots without reading the queue.'),
    'history': ('history N', 'List recorded attempts for one issue, oldest first.'),
    'events': ('events', 'Read recent repository-scoped lifecycle events from the Linux user journal.'),
    'insights': ('insights --dry-run', 'Count cached delivery judgments without fetching, judging or writing.'),
}


def cached_insights(target, repo):
    path = target.deploy_home / '.orbi/insights' / (repo.full.replace('/', '-') + '.json')
    deliveries = dict.fromkeys(('judged', 'failed', 'unclear'), 0)
    categories = dict.fromkeys(('spec_gap', 'delivery_defect', 'evolution', 'unclear'), 0)
    try:
        raw = bounded_text(checked_path(path, 'insights cache'), limit=NATIVE_CAPTURE_LIMIT)
        cache = json.loads(raw, object_pairs_hook=unique_json_object, parse_constant=reject_json_constant)
        if type(cache['version']) is not int or cache['version'] != 1 or not isinstance(cache['deliveries'], dict):
            raise ValueError
        for pr, row in cache['deliveries'].items():
            if (not re.fullmatch(r'[1-9][0-9]{0,18}', pr) or not positive_issue(int(pr))
                    or not isinstance(row['verdicts'], list)):
                raise ValueError
            deliveries[row['status']] += 1
            for verdict in row['verdicts']:
                category = verdict['category']
                categories['evolution' if category == 'requirement_change' else category] += 1
    except OSError:
        return {'state': 'unavailable', 'reason': 'no readable local Insights cache'}
    except (ControlError, ValueError, TypeError, KeyError, RecursionError):
        return {'state': 'invalid', 'reason': 'unsafe or invalid Insights v1 cache'}
    return {'state': 'ok', 'data': {'source': 'local cache', 'deliveries': deliveries, 'categories': categories}}


def configured_services(ctx, target):
    """Bound only the configured service instances. Timer state cannot identify a worker."""
    services = {}
    for index in range(1, min(target.max_concurrency, MAX_INSTANCES) + 1):
        unit = f'{target.prefix}@{index}.service'
        if not re.fullmatch(r'orbi[-a-zA-Z0-9_.]*@[0-9]+\.service', unit):
            raise ControlError('invalid_unit_name', 'unrecognized service name', fix='verify unit_name')
        owned, state = False, 'unavailable'
        try:
            probe = systemctl_show(ctx, unit, 'FragmentPath')
            path = probe.stdout.strip()
            if (not probe.returncode and path and Path(path).is_absolute()
                    and len(re.findall(r'\bORBI_CONFIG=', bounded_text(checked_path(path, 'service')))) == 1
                    and fragment_kind(path, unit) in ('instance', 'template')
                    and installed_config(path, home_dir(ctx)) == target.config_path):
                owned = True
                observed = systemctl_state(ctx, unit)
                if observed in DRAIN_STATES | INACTIVE_STATES:
                    state = observed
        except (ControlError, OSError, ValueError):
            pass
        services[unit] = {'owned': owned, 'installed': owned, 'state': state}
    return services


EVENT_PATTERN = r'^(INFO|WARNING|ERROR) \[([0-9a-f]{8})\] (picked|run_start|heartbeat|run_failed|run_end) '
DURATION = r'[0-9]{1,8}(?:h[0-9]{1,2}m|m|(?:\.[0-9])?s)'


def heartbeat_fields(fields):
    return {key: fields[key] for key, pattern in (
        ('elapsed', DURATION), ('idle', DURATION), ('state', 'model_wait(_slow)?'))
        if re.fullmatch(pattern, fields.get(key, ''))}


def journal_event(line, units, repo):
    row = json.loads(line, object_pairs_hook=unique_json_object)
    unit, message = row['_SYSTEMD_USER_UNIT'], row['MESSAGE']
    if unit not in units or not isinstance(message, str) or len(message) > 8192:
        return None
    match = re.fullmatch(EVENT_PATTERN + '(.*)', message)
    if not match:
        return None
    fields = unique_json_object([token.split('=', 1) for token in shlex.split(match[4]) if '=' in token])
    kind, run = match[3], match[2]
    if kind == 'picked':
        name, number = fields['repo'], fields['issue']
    else:
        name, _, number = fields['issue'].rpartition('#')
        if fields.get('run', run if kind == 'heartbeat' else None) != run:
            return None
    if (name.casefold() != repo.full.casefold() or not re.fullmatch(r'[1-9][0-9]{0,18}', number)
            or not positive_issue(int(number))):
        return None
    event = {'event': kind, 'unit': unit, 'issue': int(number),
             'tick_id' if kind == 'picked' else 'run_id': run}
    stamp = row.get('__REALTIME_TIMESTAMP')
    if isinstance(stamp, str) and re.fullmatch('[0-9]{1,17}', stamp):
        event['timestamp_us'] = int(stamp)
    if kind == 'heartbeat':
        event.update(heartbeat_fields(fields))
    elif kind == 'run_end':
        if re.fullmatch('pr_opened|issue_closed|ops_delivered|ticket_only', fields.get('result', '')):
            event['result'] = fields['result']
        if re.fullmatch(DURATION, fields.get('elapsed', '')):
            event['elapsed'] = fields['elapsed']
    return event


def recent_events(ctx, services, repo, configured):
    units = [unit for unit, item in services.items() if item['owned']]
    if not units:
        return {'state': 'unavailable', 'reason': 'no verified local service bindings'}
    options = [part for unit in units for part in ('-u', unit)]
    try:
        proc = ctx.run(['journalctl', '--user', *options, '--grep=' + EVENT_PATTERN, '-n', '50',
                        '--no-pager', '-o', 'json', '--output-fields=MESSAGE,_SYSTEMD_USER_UNIT'],
                       allow_failure=True, native='journal')
    except (ControlError, OSError, ValueError):
        return {'state': 'unavailable', 'reason': 'journal read failed or exceeded its limit'}
    if proc.returncode:
        return {'state': 'unavailable', 'reason': 'no readable matching journal evidence'}
    events = []
    lines = proc.stdout.splitlines()[:50]
    for line in lines:
        try:
            event = journal_event(line, units, repo)
        except (KeyError, TypeError, ValueError, RecursionError):
            continue
        if event:
            events.append(event)
    return {'state': 'ok', 'data': {'events': events, 'skipped': len(lines) - len(events),
                                    'units_read': len(units), 'configured': configured}}


def command_read(ctx, args):
    repo = repo_identity(ctx, args.repo_dir or ctx.cwd)
    target = select_target(ctx, repo, args.config, require=True)
    validate_target(target, repo)
    action = args.action
    if action in ('explain', 'history'):
        view = explain_issue(ctx, target, repo, args.number)
        if action == 'history' and view['state'] == 'ok':
            view['data'] = {key: view['data'][key] for key in ('issue', 'attempts')}
    elif action == 'config':
        view = native_observation(ctx, target, repo, 'config', extended=True)
    elif action == 'health':
        local = local_deployment_summary(ctx, target)
        checks = native_observation(ctx, target, repo, 'check')
        doctor = native_observation(ctx, target, repo, 'doctor')
        load = host_load_evidence()
        state = 'ok'
        if 'failed' in (checks['state'], doctor['state']) or load['state'] == 'high':
            state = 'attention'
        elif checks['state'] != 'ok' or doctor['state'] != 'ok' or doctor.get('unknown'):
            state = 'unknown'
        view = {'state': state, 'data': {
            'engine': local['engine']['state'], 'version': local['engine']['version'],
            'bootstrap': local['bootstrap'], 'harness': local['harness']['state'],
            'prerequisites': checks, 'doctor': doctor, 'host_load': load}}
    elif action == 'insights':
        view = cached_insights(target, repo)
    elif action == 'events':
        view = recent_events(ctx, configured_services(ctx, target), repo, target.max_concurrency)
    else:
        if ctx.platform == 'linux':
            snapshot = {'state': 'ok', 'services': configured_services(ctx, target),
                        'inventory': {'configured_slots_covered': target.max_concurrency <= MAX_INSTANCES}}
            activity = activity_linux(ctx, target, repo, snapshot, workers={})
        else:
            activity = activity_darwin(ctx, target)
        view = {'state': 'ok', 'data': {'slots': activity['slots'], 'working': activity['working'],
                                       'configured': target.max_concurrency}}
    return {'action': action, 'repo': repo.full, 'platform': ctx.platform, **view}


def render_read(ctx, view):
    action = view['action']
    ctx.out.write(f"{view['repo']} {action}\n")
    if view['state'] != 'ok' and action != 'health':
        ctx.out.write(f"  {view['state']} — {view['reason']}\n")
        return
    data = view['data']
    if action == 'explain':
        render_issue_explanation(ctx, view)
    elif action == 'history':
        ctx.out.write(f"Issue #{data['issue']['number']}\n")
        render_attempts(ctx, data['attempts'])
    elif action == 'config':
        ctx.out.write(f"  Repository policy {data['policy_state']}\n")
        for key, entry in data['settings'].items():
            ctx.out.write(f"  {key}={entry['value']} ({entry['source']})\n")
    elif action == 'health':
        ctx.out.write(f"  {view['state']} — Engine {data['version'] or 'unknown'} ({data['engine']})  "
                      f"bootstrap={data['bootstrap']}  harness={data['harness']}\n")
        for key in ('prerequisites', 'doctor', 'host_load'):
            item = data[key]
            details = [item['state']]
            if item.get('failed'):
                details.append(', '.join(item['failed']))
            if item.get('unknown'):
                details.append('unverified ' + ', '.join(item['unknown']))
            if item.get('reason'):
                details.append(item['reason'])
            if 'load_1m' in item:
                details.append(f"1m load {item['load_1m']} across {item['cpus']} CPUs")
            ctx.out.write(f"  {key} " + ' — '.join(details) + '\n')
    elif action == 'workers':
        ctx.out.write(f"  Configured slots {data['configured']}\n")
        for unit, slot in data['slots'].items():
            detail = ' '.join(f'{k}={slot[k]}' for k in ('health', 'run_id', 'phase', 'last_activity') if k in slot)
            if slot.get('heartbeat'):
                detail += '  last heartbeat ' + ' '.join(f'{k}={v}' for k, v in slot['heartbeat'].items())
            issue = f" #{slot['issue']['number']}" if 'issue' in slot else ''
            ctx.out.write(f"  {unit} {slot['state']}{issue} {detail}\n")
    elif action == 'events':
        ctx.out.write(f"  Read {data['units_read']}/{data['configured']} services, skipped {data['skipped']} records\n")
        for event in data['events']:
            stamp = event.get('timestamp_us')
            when = datetime.fromtimestamp(stamp // 1000000, timezone.utc).isoformat() if stamp else 'time unknown'
            facts = ' '.join(f'{k}={v}' for k, v in event.items() if k not in ('timestamp_us', 'event', 'issue'))
            ctx.out.write(f"  {when} {event['event']} #{event['issue']} {facts}\n")
    elif action == 'insights':
        for group in ('deliveries', 'categories'):
            ctx.out.write(f'  cached {group} ' + ' '.join(f'{k}={v}' for k, v in data[group].items()) + '\n')


def command_status(ctx, args):
    if args.scope == 'all':
        return command_status_all(ctx, work=args.work)
    repo = repo_identity(ctx, args.repo_dir or ctx.cwd)
    target = select_target(ctx, repo, args.config)
    if target is not None:
        validate_target(target, repo)
    status = status_linux if ctx.platform == 'linux' else status_darwin
    document = status(ctx, repo, target, issue=args.issue)
    if target is None and args.issue is not None:
        document['issue_explanation'] = explain_issue(ctx, target, repo, args.issue)
    return document


def command_version(ctx, args):
    """Bind one deployment and read its engine evidence, without full status."""
    repo = repo_identity(ctx, args.repo_dir or ctx.cwd)
    target = select_target(ctx, repo, args.config)
    if target is None:
        deployment = {'state': 'absent', 'engine': {
            'state': 'unconfigured', 'version': None, 'revision': None,
            'reason': 'no deployment config owns this repository'}}
    else:
        validate_target(target, repo)
        deployment = {'state': 'configured', 'deploy_home': str(target.deploy_home),
                      'unit_name': target.unit_name,
                      **local_deployment_summary(ctx, target, metadata_only=True)}
    return {'action': 'version', 'platform': ctx.platform, 'repo': repo.full,
            'repo_dir': str(repo.path), 'deployment': deployment}


def action_usage():
    prefix = 'python3 -B orbi_control.py '
    return (prefix + '[' + '|'.join(name for name in ACTIONS if name != 'set') + '] [all | N] '
            '[--repo-dir PATH] [--config PATH] [--issue N] [--dry-run] [--json] [--verbose] [--work] '
            '[--pi-providers PATH --pi-provider ID --pi-model ID [--pi-thinking LEVEL] [--allow-metered]] '
            '[--resume-setup] [--harness {pi-bolt,pi}] [--stop] [--wait] [--wait-minutes MINUTES] [--apply]\n'
            + '\n'.join('  ' + prefix + command.removeprefix('/orbi ') + ' [--json]' for command in SET_USAGE))


def command_help(ctx, args):
    options = {
        '--harness': 'new setup or absent start: pi-bolt (new default) or pi; existing start rejects selectors; no migration',
        '--repo-dir': 'canonical repository checkout (default: current directory)',
        '--config': 'explicit native Orbi config; update binds its repo_dir if --repo-dir is omitted',
        '--dry-run': 'preview without locking, writing, installing or activating. Required for cached insights.',
        '--json': 'print one JSON document',
        '--verbose': 'status all only: print per-unit rows and full coverage details in text',
        '--work': 'status all only: count open issues with the repository queue label (default ai-ready) or ai-fix-needed per repo and suggest where to cut idle capacity',
        '--issue': 'repository status only: add the claim or resume decision and recorded attempts for one positive issue number',
        '--stop': 'update only: compatibility opt-out: quiesce, update and leave stopped',
        '--wait': f'update only: wait up to {UPDATE_WAIT_MINUTES} minutes for workers to finish; leave paused on timeout',
        '--wait-minutes': f'update all only: shared drain deadline in minutes (default: {FLEET_UPDATE_WAIT_MINUTES})',
        '--apply': 'prune only: remove verified finished task worktrees and stale user unit templates',
        '--resume-setup': 'setup only: fill a legacy missing local provider; requires explicit '
                          '--config and complete matching --pi-* inputs; never overwrite',
        '--pi-providers': 'regular Pi metadata JSON for new setup/absent start or explicit bounded setup resume (no credentials)',
        '--pi-provider': 'explicit provider ID; requires --pi-providers and --pi-model',
        '--pi-model': 'model ID with verified metadata; requires --pi-providers and --pi-provider',
        '--pi-thinking': 'reasoning for new setup/absent start; setup resume must match saved value (omission inherits)',
        '--allow-metered': 'confirm explicit metered bootstrap or a model switch from subscription to metered; '
                           'does not override allowed_providers or replace a saved selection during setup/start',
    }
    return {
        'action': 'help',
        'platform': ctx.platform,
        'mutations_supported': ctx.platform == 'linux',
        'actions': {name: {key: entry[key] for key in
                           ('effect', 'mutates', 'platforms', 'when')}
                    for name, entry in ACTIONS.items()},
        'options': {flag: {'effect': effect,
                           'applies_to': [name for name, entry in ACTIONS.items()
                                          if flag in entry['applies']]}
                    for flag, effect in options.items()},
        'quickstart': [
            '/orbi now [#N | fix #P] [--max N] [--no-repair] [--dry-run] delivers issues or repairs PRs '
            'from this session. Use /orbi now help for options or add --dry-run to preview the next action '
            'without claiming work (skills/orbi/references/now.md, scripts/orbi_now.py).',
            '/orbi status all shows local deployments and the GitHub CLI account API budget. '
            'No checkout required; local inventory survives unavailable GitHub data. '
            'Add --work for per-repo labeled issue counts; use --verbose for per-unit text or --json for structured inventory. '
            'Preserve literal status all in one helper call; never inject --repo-dir or --config. '
            'Other lifecycle/mutation selectors conflict and are refused before probes. Coverage and totals are observed, not an absolute host census.',
            'Bare /orbi or status inspects only. For a genuinely absent deployment with no explicit --config, '
            'authorized start prepares, validates non-activating, then activates in one invocation; '
            'no separate setup or repeated approval. Missing explicit configs, partial and foreign targets are not absent.',
            'Existing-target start is unchanged if the exact pin is the newest official release and all '
            'configured timers are enabled and active. Otherwise, quiesce owned units as needed, sync, '
            'pin and run orbi check under the config lock before repairing units and starting scheduling. '
            'The helper runs orbi check --config PATH with the bound deployment bootstrap and scoped environment. '
            'Saved provider and harness stay selected. On sync or validation failure, start nothing and report '
            'the bound recovery command. Dry-run defers release resolution and makes no changes.',
            'Explicit /orbi start, plain /orbi update, and install.sh with Orbi selected authorize activation; '
            'install.sh leaves scheduling off after /orbi stop or /orbi pause. '
            'Require verified unit and file ownership, a validated release pin and a passing orbi check. '
            'Do not start if validation fails or is unknown. No separate approval is required.',
            'Public skill syntax: run the helper with --public and the /orbi arguments unchanged. /orbi setup '
            'starts by default (helper start); /orbi setup --prepare-only is the non-activating helper setup. '
            '--prepare-only is accepted only with --public setup. Public setup --resume-setup requires '
            '--prepare-only; otherwise it is refused before any read with the corrected command. '
            'Default setup --dry-run previews start; prepare-only --dry-run previews preparation only.',
            'Direct Python helper syntax: setup prepares without scheduling. New preparation defaults to Pi-Bolt; --harness pi '
            'selects stock Pi. Existing selections stay unchanged. A missing binary is a prerequisite, '
            'not an automatic installation or fallback.',
            '/orbi setup 6.3 astra --dry-run previews openai-codex/gpt-6.3-astra. Without --dry-run, '
            'a new deployment uses the verified Pi catalog and starts after checks. Use --prepare-only '
            'for a new deployment without scheduling. Existing Codex deployments preserve scheduling '
            'and skip unchanged selections. /orbi start 6.3 astra is the same request, and gpt-6.3-astra '
            'or v6.3 astra also work. /orbi setup model 6.3 astra (or /orbi model 6.3 astra) requires '
            'an existing deployment.',
            'Use published provider/model IDs and a credential-free metadata path; omitted selectors '
            'reuse verified donor metadata, or report the exact missing input. No donor creation needed.',
            'Planned is a write-free preview; prepared is non-activating validation; activated is '
            'scheduling requested, not live-qualified delivery. Absent-start preview defers source, '
            'published-file validation and activation checks until preparation; it does not pass them.',
            'Status separates configured harness from running-process evidence (not observed), and '
            'configured slots from enabled/active observed units. With an enabled/active owned timer, '
            'scheduling is active but no worker was observed if running-service reads show none; '
            'not stopped or setup needed. Missing evidence or activity outside the scan is unknown, not zero. '
            'Template rows are not enabled capacity.',
            'Plain update starts scheduling after validation, even after an earlier stop; --stop leaves stopped. '
            'Bind the unique matching deployment, disable owned timers and cancel verified queued starts. '
            'Use update --wait to let workers finish instead of stopping them. '
            'After idle readback, sync-engine-source, pin sha:<commit> and check. No separate status, stop or start command. '
            'No direct kill, restart or background continuation.',
        ],
        'examples': [
            {'command': '/orbi status all --json',
             'outcome': 'Read-only host overview: distinct deployments/services, installed and loaded evidence, partial coverage; no queue or doctor fan-out.'},
            {'command': '/orbi version --json',
             'outcome': 'Identify one deployment engine read-only; no bootstrap, scheduler or network probes.'},
            *({'command': '/orbi ' + syntax.replace(' N', ' 47') + ' --json', 'outcome': effect}
              for syntax, effect in READ_ACTIONS.values()),
            {'command': '/orbi status --json', 'outcome': 'Inspect only; bare /orbi is equivalent.'},
            {'command': '/orbi status --issue 47 --json',
             'outcome': 'Keep the repository summary and add the verified deployment’s explanation and recorded attempts for issue #47, when available.'},
            {'command': '/orbi setup --dry-run --pi-providers /path/to/models.json '
                        '--pi-provider PUBLISHED_PROVIDER_ID --pi-model PUBLISHED_MODEL_ID',
             'outcome': 'Preview default start without writes; staged validation/activation checks remain deferred. '
                        'Replace paths/IDs with verified published metadata.'},
            {'command': '/orbi setup --harness pi --pi-providers /path/to/models.json '
                        '--pi-provider PUBLISHED_PROVIDER_ID --pi-model PUBLISHED_MODEL_ID',
             'outcome': 'Prepare a new stock Pi target, then activate if technical checks pass.'},
            {'command': '/orbi setup --prepare-only --dry-run --pi-providers /path/to/models.json '
                        '--pi-provider PUBLISHED_PROVIDER_ID --pi-model PUBLISHED_MODEL_ID',
             'outcome': 'Preview preparation only; remove --dry-run to prepare without scheduling.'},
            {'command': '/orbi setup --prepare-only --resume-setup --config /path/to/orbi.toml '
                        '--pi-providers /path/to/models.json --pi-provider SAVED_PROVIDER_ID '
                        '--pi-model SAVED_MODEL_ID --dry-run',
             'outcome': 'Preview bounded missing-local-provider recovery with exact saved selectors; '
                        'never activate.'},
            {'command': '/orbi start --pi-providers /path/to/models.json '
                        '--pi-provider PUBLISHED_PROVIDER_ID --pi-model PUBLISHED_MODEL_ID',
             'outcome': 'Prepare absent target with Pi-Bolt, then activate if technical checks pass. '
                        'Omit selectors on subsequent starts.'},
            {'command': '/orbi start --dry-run',
             'outcome': 'Preview existing activation, or absent preparation using donor metadata; '
                        'without a donor, add the complete first-deployment selectors above.'},
            {'command': '/orbi pause', 'outcome': 'Pause scheduling and list workers still finishing.'},
            {'command': '/orbi resume', 'outcome': 'Restore scheduling without updating the engine.'},
            {'command': '/orbi stop', 'outcome': 'Disable owned timers, cancel verified queued starts and stop owned workers through systemd; verify stopped.'},
            {'command': '/orbi update --dry-run',
             'outcome': 'Preview timer disable, queued-start cancellation, worker stop, release update and conditional scheduling; no writes or lock.'},
            {'command': '/orbi update --config /path/to/orbi.toml --wait',
             'outcome': 'Use the configured checkout from any directory and wait for workers to finish before syncing.'},
            {'command': '/orbi update all --dry-run',
             'outcome': 'Preview a fleet update without writes or waiting; omit --dry-run to apply and preserve scheduling.'},
            {'command': '/orbi set my-repo slots 1',
             'outcome': 'Wait for workers, back up the config and apply one slot without changing the engine pin.'},
            {'command': '/orbi set my-repo model PUBLISHED_PROVIDER_ID/PUBLISHED_MODEL_ID high',
             'outcome': 'Select a verified model and optional thinking level. Omission keeps saved thinking.'},
            {'command': '/orbi update --stop',
             'outcome': 'Quiesce owned units and update after idle readback; leave stopped. Unit refresh waits for authorized start.'},
            {'command': '/orbi update',
             'outcome': 'Quiesce owned units, sync/pin/check the release, then start configured scheduling; no separate start.'},
        ],
        'recovery': {
            'harness': 'prerequisite_missing/harness_unavailable: provision the exact selected pi-bolt or pi '
                       'separately; inspect saved routing/launcher drift deliberately. No install/fallback here.',
            'provider': 'provider_unavailable/auth_unverified: supply --pi-providers PATH --pi-provider ID '
                        '--pi-model ID for absent preparation, or provision the exact named existing catalog/auth '
                        'or service reference separately; never invent capabilities or copy credentials. '
                        'metered_confirmation_required: keep a subscription provider or explicitly pass --allow-metered. '
                        'provider_not_allowed: choose a provider permitted by allowed_providers in orbi.toml.',
            'config_missing': '--config must name an existing native config. Correct the path; omit --config '
                              'only for genuinely absent preparation, not to bypass partial/foreign state.',
            'partial_setup': 'Preserve config, pin, provider, env, launcher and attempts. Inspect the failed step; '
                             'repair deliberately and use public setup --prepare-only (direct helper setup) without bootstrap selectors. Only a legacy missing '
                             'local provider permits public setup --prepare-only --resume-setup --config PATH '
                             '(direct helper setup --resume-setup) with complete matching '
                             'selectors. Start never performs legacy repair or changes a saved harness.',
            'activation': 'Name the failed technical check and the next safe read-only check or exact repair. '
                          'GitHub unprotected main is an observed branch state; protection/rules HTTP 403 means '
                          'access denied for that endpoint and unknown details, not absent rules. Both can coexist; '
                          'they are informational, not scheduling blockers. Branch protection is not a Kit '
                          'setup/start prerequisite. Do not require a protection read/repair, PR-only mode, special '
                          'opt-in, no-base-write engine proof, paid GitHub plan, engine release or second approval '
                          'on that basis. Authentication, repository access and ownership still apply. '
                          'Status doctor.state=failed is diagnostic, not itself a scheduling gate. '
                          'Existing protections, CI, review and merge requirements remain unchanged; startup is '
                          'not successful merge or live qualification. A preview is not approval. '
                          'See skills/orbi/references/lifecycle.md#activation-evidence.',
            'setup_busy': 'Preparation requires verified inactivity. Cite observed timer/worker state from '
                          'status or the error scheduler evidence. Offer authorized stop only when '
                          'interruption is intended; use pause to let workers finish. Never stop workers to pass a preview. '
                          'Existing valid start skips preparation.',
            'platform': 'unsupported_platform: use Linux for authorized mutations; macOS supports read-only actions except events; '
                        'other platforms support help only.',
            'update': 'update_busy/source_dirty/sync_engine_source_failed: inspect concurrent work, preserve tracked '
                      'checkout changes, and inspect the failed fetch or channel privately. Update never '
                      'discards work or rewrites origin. Failed timer disable, job cancellation, worker stop or scheduler '
                      'readback blocks sync. Inspect the failed step and scheduler, repair the cause and deliberately '
                      'retry; no timer re-enable rollback.',
            'stale_helper': 'Report the Loaded helper path and available Kit revision; request a separately '
                            'authorized Kit update/reload. Do not change origin, upgrade an engine pin, run bare '
                            'upstream Orbi or stop workers as a workaround.',
        },
        'errors': {
            'exit': 'Exit 0 means success or help; a nonzero exit reports an error, '
                    'not whether a write occurred.',
            'mutated': 'error.mutated, not the exit code, reports actual or possible writes, '
                       'including locks (text: mutated=True/False). Start/update/stop/pause/resume errors retain '
                       'completed/failed steps, target units and a read-only scheduler snapshot '
                       '(or unavailable); inspect status and actual files before deliberate recovery.',
            'code': 'error.code classifies the failure; codes are owned by the raising code.',
            'fix': 'error.fix gives the repair action; unknown actions point to /orbi help.',
        },
        'boundaries': [
            'Direct Python helper syntax (not public skill syntax): ' + action_usage(),
            'Minimum Python 3.11; the Python floor guard also applies to help.',
            'Linux supports mutations; macOS supports read-only actions except events; other platforms '
            'support help only.',
            'Help needs no repository or deployment and reads no deployment, config, '
            'environment values or scheduler; it runs no subprocess and performs no writes.',
            'Help accepts and ignores --repo-dir, --config, --dry-run and all setup inputs.',
            'Loaded helper: ' + str(Path(__file__).resolve()) + '. If flags are missing in an '
            'older installed helper, report its path and available Kit revision, then request '
            'a separately authorized Kit update/reload; never rewrite project origin.',
            'Direct helper setup supports new preparation, existing valid reuse without selectors, or explicit '
            'bounded --resume-setup for a legacy missing local provider with matching selectors. '
            'Other incomplete/changed states require deliberate repair preserving evidence.',
            'Setup activated=false means no activation invoked here, not proof an existing '
            'scheduler is inactive. Scheduler observations are separate. A killed process cannot '
            'emit a receipt; infer retry safety from actual files. Never retry a timeout unchanged.',
            'Start/update/stop/pause/resume can fail after partial application. A failed mutation is possible, '
            'not completed; confirmed timer lists exclude failed attempts. Start activation=possible '
            'means timers or workers may already run; activation=none can still include lock writes. '
            'Never retry unchanged, compensate with enable/disable, or stop workers after failure.',
            'Start (also public default setup) may request one first tick after a definite timer-enable '
            'nonzero exit, only after successful upstream setup/install and scheduler readback. Under '
            'the config lock it revalidates target identity and fresh owned units, stable timer states, '
            'all workers idle and no pending target jobs. No later timer configuration or enable retry. '
            'Timeout, unavailable/unknown evidence, ownership drift or active/draining workers block '
            'this recovery. The original timer error and nonzero exit remain: recurring_scheduling=incomplete; '
            'first_tick is requested, blocked, failed, unverified or not-requested. first_tick_evidence '
            'separates the decision snapshot/request mutation from the later scheduler observation. '
            'Requested means only systemd accepted the request, not worker completion or live delivery.',
            'Status is read-only. Setup (including absent-start preparation) stages source/config; '
            'start, update, stop, pause and resume touch the scheduler. Update and stop report disabled timers and stopped workers. '
            'Update separately reports engine and '
            'verified enabled/active scheduling; --stop leaves stopped. Dry-run performs no writes or wait.',
            'Not an executor or scheduler: no tick, issue claim, review or merge.',
            'Not /unblock, /git-commit-push, /plan-with-me, /plan-for-me.',
            'Local visibility only: no cross-machine lock or capacity guarantee.',
            'Next steps: use status to inspect; public setup --prepare-only (helper setup) to prepare; '
            'public setup or start authorizes activation after technical checks. Update quiesces before '
            'sync and starts scheduling after validation (--stop leaves stopped); stop quiesces without updating.',
        ],
    }


# One ordered inventory owns dispatch, argparse action names and help metadata.
ACTIONS = {
    'status': {
        'handler': command_status,
        'effect': 'Inspect deployment release/revision with provenance, worktree disk use, scheduler and per-slot running issues; '
                  'queue order is not pickup. Missing live bindings mean active/issue unknown, not idle. '
                  'Use --issue N for one issue’s claim/resume decision and recorded attempts. '
                  'Literal status all inspects accessible local host services and GitHub API budget without repository binding.',
        'mutates': 'none',
        'platforms': ['linux', 'darwin'],
        'applies': ['--repo-dir', '--config', '--json', '--verbose', '--work', '--issue'],
        'when': 'Run by default to inspect a canonical GitHub checkout; no deployment is required '
                '(an absent deployment is reported as absent). Use status all for host inventory from any directory; '
                'only --json, --verbose and --work may accompany all.',
    },
    'version': {
        'handler': command_version,
        'effect': 'Inspect one deployment identity, verified engine release and observed revision, '
                  'with verification state and provenance or reason; no bootstrap or full status probes.',
        'mutates': 'none',
        'platforms': ['linux', 'darwin'],
        'applies': ['--repo-dir', '--config', '--json'],
        'when': 'Run to identify the selected deployment without scheduler, queue, authentication or network reads. '
                'Absent is unconfigured; unverifiable release metadata is unknown, never the global CLI version.',
    },
    **{name: {
        'handler': command_read, 'effect': effect, 'mutates': 'none',
        'platforms': ['linux'] if name == 'events' else ['linux', 'darwin'],
        'applies': ['--repo-dir', '--config', '--json'] + (['--dry-run'] if name == 'insights' else []),
        'when': f'Use /orbi {syntax} to inspect one configured repository.',
    } for name, (syntax, effect) in READ_ACTIONS.items()},
    'setup': {
        'handler': command_setup,
        'effect': 'Stage pinned source/config and provider metadata; validate without activation.',
        'mutates': 'staging',
        'platforms': ['linux'],
        'applies': ['--repo-dir', '--config', '--dry-run', '--json',
                    '--pi-providers', '--pi-provider', '--pi-model', '--pi-thinking', '--allow-metered', '--resume-setup', '--harness'],
        'when': 'Run to prepare one unambiguous repository deployment with verified '
                'prerequisites, preserving existing pins and active workers.',
    },
    'start': {
        'handler': command_start,
        'effect': 'Prepare if absent or update an existing target, then repair and start scoped scheduling.',
        'mutates': 'scheduler',
        'platforms': ['linux'],
        'applies': ['--repo-dir', '--config', '--dry-run', '--json',
                    '--pi-providers', '--pi-provider', '--pi-model', '--pi-thinking', '--allow-metered', '--harness'],
        'when': 'Prepare only if genuinely absent with no explicit --config. Existing targets quiesce as needed '
                'and sync, pin and validate before activation. No changes if current with configured timers enabled '
                'and active. Already-running deployments return full status including worker assignments and queue. '
                'On failure report the specific check and next safe action.',
    },
    'update': {
        'handler': command_update,
        'effect': 'Disable owned timers, cancel queued starts, stop owned workers (or wait with --wait), update and start scheduling; --stop leaves stopped.',
        'mutates': 'scheduler',
        'platforms': ['linux'],
        'applies': ['--repo-dir', '--config', '--dry-run', '--json', '--stop', '--wait', '--wait-minutes'],
        'when': 'Run for a prepared deployment: quiesce owned units under lock, then pin the newest official '
                'release as sha:<commit> after fresh idle evidence. Plain update authorizes starting configured scheduling '
                'after engine validation, even after an earlier stop. Explicit --stop leaves stopped. '
                'Literal update all discovers local configs, waits without stopping workers, and restores '
                'verified running/stopped scheduling after success or a drain timeout. No repo/config selectors. '
                'No direct kill, restart or background continuation.',
    },
    'set': {
        'handler': command_set,
        'effect': 'Change slots or catalog model, back up the config and wait for workers; preserve verified scheduling and the engine pin.',
        'mutates': 'scheduler',
        'platforms': ['linux'],
        'applies': ['--json', '--allow-metered'],
        'when': 'Use a unique local unit prefix, repository name, or config path. '
                f'Slots must be a positive integer from 1 to {MAX_INSTANCES}. '
                'Public setup 6.3 astra and setup model 6.3 astra select openai-codex/gpt-6.3-astra on the current Codex deployment. '
                'A missing Codex model can be imported from the local Pi catalog after verification and backup. '
                'An unknown provider/model is refused before writes.',
    },
    'stop': {
        'handler': command_schedule,
        'effect': 'Disable owned timers, cancel verified queued starts, stop owned workers and verify inactivity.',
        'mutates': 'scheduler',
        'platforms': ['linux'],
        'applies': ['--repo-dir', '--config', '--dry-run', '--json'],
        'when': 'Run to stop scheduling and interrupt workers for a prepared, unambiguous deployment with '
                'verified unit ownership; recovery inputs are preserved. An installer refresh keeps it stopped.',
    },
    'pause': {
        'handler': command_schedule,
        'effect': 'Disable owned timers and cancel queued starts without stopping or waiting for workers.',
        'mutates': 'scheduler',
        'platforms': ['linux'],
        'applies': ['--repo-dir', '--config', '--dry-run', '--json'],
        'when': 'Let current work finish. A worker already starting can still take one issue.',
    },
    'resume': {
        'handler': command_schedule,
        'effect': 'Enable and verify configured timers without changing the engine or interrupting workers.',
        'mutates': 'scheduler',
        'platforms': ['linux'],
        'applies': ['--repo-dir', '--config', '--dry-run', '--json'],
        'when': 'Restore scheduling with installed timers. Use /orbi start if a configured timer is missing.',
    },
    'prune': {
        'handler': command_prune,
        'effect': 'Preview finished task worktrees and stale unloaded user unit templates; --apply removes verified candidates.',
        'mutates': 'worktrees and scheduler with --apply (base fetch in both modes)',
        'platforms': ['linux'],
        'applies': ['--dry-run', '--json', '--apply'],
        'when': 'No checkout selector needed. Fetch each candidate repository base and keep open, unmerged, dirty or in-use worktrees. '
                'Keep loaded or installed instances, queued jobs and configs; reload the user manager only after removing stale templates.',
    },
    'help': {
        'handler': command_help,
        'effect': 'Print this authoritative command reference without deployment reads.',
        'mutates': 'none',
        'platforms': ['all'],
        'applies': ['--json'],
        'when': 'Run first for help or an action inventory; no repository or deployment needed.',
    },
}


def render_help(ctx, document, json_mode):
    if json_mode:
        render(ctx, document, True)
        return
    ctx.out.write(document['boundaries'][0] + '\n')
    ctx.out.write(f"Platform: {document['platform']}; "
                  f"mutations_supported={document['mutations_supported']}\nQuickstart:\n")
    for text in document['quickstart']:
        ctx.out.write('  ' + text + '\n')
    ctx.out.write('Actions (direct Python helper syntax):\n')
    for name, entry in document['actions'].items():
        ctx.out.write(f"  {name} [{entry['mutates']}] {entry['effect']} "
                      f"Platforms: {', '.join(entry['platforms'])}. {entry['when']}\n")
    ctx.out.write('Examples:\n')
    for example in document['examples']:
        ctx.out.write(f"  {example['command']}\n    {example['outcome']}\n")
    ctx.out.write('Recovery:\n')
    for code, text in document['recovery'].items():
        ctx.out.write(f'  {code}: {text}\n')
    ctx.out.write('Options:\n')
    for flag, entry in document['options'].items():
        ctx.out.write(f"  {flag}: {entry['effect']}; "
                      f"applies to {', '.join(entry['applies_to'])}.\n")
    ctx.out.write('Errors:\n')
    for text in document['errors'].values():
        ctx.out.write('  ' + text + '\n')
    ctx.out.write('Limits and next steps:\n')
    for text in document['boundaries'][1:]:
        ctx.out.write('  ' + text + '\n')


# Refusals that keep their established error code, message and fix.
FLAG_REFUSALS = {
    '--stop': ('invalid_stop_selection', '--stop requires update',
               'omit --stop or explicitly invoke update --stop'),
    '--wait': ('invalid_wait_selection', '--wait requires update',
               'omit --wait or explicitly invoke update --wait'),
    '--harness': ('invalid_harness_selection', '--harness requires setup or absent start',
                  'omit the selector to inspect the persisted selection'),
}
ACTION_REFUSAL_CODES = {'version': 'invalid_version_selection', 'set': 'invalid_set_selection'}


def given_flags(args):
    """Each optional flag the caller passed, by its command-line spelling."""
    values = {'--repo-dir': args.repo_dir, '--config': args.config, '--dry-run': args.dry_run,
              '--verbose': args.verbose, '--work': args.work, '--issue': args.issue,
              '--apply': args.apply, '--stop': args.stop,
              '--wait': args.wait, '--wait-minutes': args.wait_minutes, '--resume-setup': args.resume_setup,
              '--harness': args.harness, '--pi-providers': args.pi_providers, '--pi-provider': args.pi_provider,
              '--pi-model': args.pi_model, '--pi-thinking': args.pi_thinking, '--allow-metered': args.allow_metered}
    return [flag for flag, value in values.items() if value not in (None, False)]


def unsupported_flag(action, flag):
    if flag in FLAG_REFUSALS:
        code, message, fix = FLAG_REFUSALS[flag]
    else:
        accepted = ' '.join(ACTIONS[action]['applies'])
        code = ACTION_REFUSAL_CODES.get(action, 'invalid_flag_selection')
        message = f'{flag} does not apply to {action}'
        fix = f'omit {flag}; {action} accepts {accepted}; see /orbi help'
    return ControlError(code, message, fix=fix, exit_code=2)


def issue_number(values, selector, fix):
    if len(values) != 1 or not re.fullmatch(r'[0-9]{1,19}', values[0]) or not positive_issue(int(values[0])):
        raise ControlError('invalid_issue_selection', f'{selector} requires one positive integer', fix=fix, exit_code=2)
    return int(values[0])


def parse_args(argv, *, public=False):
    public_setup = public and next((argv[i] for i in positional_indices(argv)), None) in ('setup', 'start')
    if public:
        argv = public_argv(argv)
    parser = argparse.ArgumentParser(
        prog='orbi_control.py', allow_abbrev=False,
        usage=action_usage() + ' [-h]',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description='Direct Python helper syntax (setup is non-activating). With --public, the /orbi skill '
                    'arguments are mapped first: setup runs start; setup --prepare-only runs helper setup.'
                    '\nOrbi lifecycle controls:\n'
                    + '\n'.join(f"{name} [{entry['mutates']}]: {entry['effect']}"
                                for name, entry in ACTIONS.items())
                    + ' Default: status. Linux mutates; macOS supports read-only actions except events; '
                    'help works everywhere; minimum Python 3.11.')
    parser.add_argument('action', nargs='?', default='status',
                        metavar='[' + '|'.join(ACTIONS) + ']')
    parser.add_argument('operands', nargs='*', help='issue number for explain/history, all for status/update, or set deployment and values')
    parser.add_argument('--repo-dir', default=None,
                        help='canonical repository checkout (default: current directory)')
    parser.add_argument('--config', default=None,
                        help='explicit native Orbi config; update uses its repo_dir if --repo-dir is omitted')
    parser.add_argument('--dry-run', action='store_true',
                        help='show the plan without locking, writing, installing or activating')
    parser.add_argument('--json', action='store_true', help='print one JSON document')
    parser.add_argument('--verbose', action='store_true', help='status all only: show per-unit text and coverage details')
    parser.add_argument('--work', action='store_true',
                        help='status all only: count open issues with the repository queue label (default ai-ready) or ai-fix-needed')
    parser.add_argument('--issue', action='append', metavar='N',
                        help='repository status only: explain claim/resume and recorded attempts for one issue')
    parser.add_argument('--apply', action='store_true', help='prune only: remove verified worktrees and stale unit templates')
    parser.add_argument('--stop', action='store_true',
                        help='update only: compatibility opt-out: quiesce, update and leave stopped')
    parser.add_argument('--wait', action='store_true',
                        help=f'update only: wait up to {UPDATE_WAIT_MINUTES} minutes for workers to finish; '
                             'leave paused on timeout')
    parser.add_argument('--wait-minutes', type=int, metavar='MINUTES',
                        help=f'update all only: shared drain deadline in minutes (default: {FLEET_UPDATE_WAIT_MINUTES})')
    parser.add_argument('--resume-setup', action='store_true',
                        help='setup only: resume legacy missing provider with explicit --config '
                             'and complete matching --pi-* inputs')
    parser.add_argument('--harness', choices=('pi-bolt', 'pi'), help='new setup or absent start: default pi-bolt; explicit stock pi supported; no legacy migration')
    parser.add_argument('--pi-providers', help='new setup/absent start or bounded setup resume: Pi metadata JSON')
    parser.add_argument('--pi-provider', help='new setup/absent start or bounded setup resume: explicit provider ID')
    parser.add_argument('--pi-model', help='new setup/absent start or bounded setup resume: model ID with verified metadata')
    parser.add_argument('--pi-thinking', help='new setup/absent start reasoning level, or exact saved setup resume value; '
                        'omitted resume thinking inherits the saved value')
    parser.add_argument('--allow-metered', action='store_true',
                        help='confirm an explicit metered provider selection for model set or new setup/start')
    args = parser.parse_intermixed_args(argv)
    args.scope = None
    args.setup_pair = None
    pair = model_shorthand(args.operands) if public_setup and args.action in ('setup', 'start') else None
    if pair:
        if args.allow_metered:
            raise ControlError('invalid_set_value', 'model shorthand selects subscription Codex only',
                               fix='omit --allow-metered or specify the full provider selection', exit_code=2)
        if set(given_flags(args)) - {'--repo-dir', '--dry-run'}:
            raise ControlError('invalid_set_selection', 'incompatible flags for setup VERSION VARIANT',
                               fix='use /orbi setup VERSION VARIANT [--repo-dir PATH] [--dry-run] [--prepare-only]',
                               exit_code=2)
        args.setup_pair, args.operands = pair, []
    if args.action not in ('set', 'history', 'explain') and args.operands:
        if args.operands != ['all']:
            fix = ('use /orbi setup VERSION VARIANT (start accepts the same words; gpt-6.3-astra also works), '
                   '/orbi setup model VERSION VARIANT, or ' + SET_USAGE[1]
                   if args.action in ('setup', 'start') else 'see /orbi help; only status and update accept all')
            raise ControlError('invalid_operands', f'unexpected operands: {shlex.join(args.operands)}',
                               fix=fix, exit_code=2)
        args.scope = 'all'
    return args


# Helper options that take a value: their value is never the action.
VALUE_OPTIONS = frozenset({'--repo-dir', '--config', '--issue', '--wait-minutes', '--harness', '--pi-providers',
                           '--pi-provider', '--pi-model', '--pi-thinking'})


def positional_indices(argv):
    index = 0
    while index < len(argv):
        token = argv[index]
        if token in VALUE_OPTIONS:
            index += 2
            continue
        if token == '--':
            yield from range(index + 1, len(argv))
            return
        # -h is the only short option. Count '-' and negative operands too.
        if not token.startswith('--') and token != '-h':
            yield index
        index += 1


def public_argv(argv):
    """Map public setup to start, non-activating preparation, or a model-only set.

    `start model VERSION VARIANT` and `model VERSION VARIANT` are the same
    model-only change as `setup model VERSION VARIANT`.
    """
    argv = list(argv)
    positions = positional_indices(argv)
    position = next(positions, None)
    action = argv[position] if position is not None else 'status'
    prepare_only = '--prepare-only' in argv
    if prepare_only and action != 'setup':
        raise ControlError('invalid_prepare_only_selection', '--prepare-only applies only to public setup',
                           fix='omit --prepare-only, or use /orbi setup --prepare-only', exit_code=2)
    if action not in ('setup', 'start', 'model'):
        return argv
    operands = [argv[i] for i in positions]
    explicit_model = action == 'model' or argv[position + 1:position + 2] == ['model']
    words = operands[1:] if explicit_model and action != 'model' else operands
    if model_shorthand(words):
        if (explicit_model and prepare_only) or '--resume-setup' in argv:
            raise ControlError('invalid_set_selection', 'setup model changes an existing deployment',
                               fix='omit preparation flags or use /orbi setup --prepare-only', exit_code=2)
        if explicit_model:
            skip = 1 if action == 'model' else 2
            return [*argv[:position], 'set', '.', 'model', *argv[position + skip:]]
    if action != 'setup':
        return argv
    rest = [token for token in argv if token != '--prepare-only']
    if prepare_only:
        return rest
    if '--resume-setup' in rest:
        options = [token for i, token in enumerate(rest) if i != position]
        corrected = ' '.join(shlex.quote(token) for token in ['setup', '--prepare-only', *options])
        raise ControlError('invalid_resume_selection',
                           'public setup --resume-setup requires --prepare-only',
                           fix=f'use /orbi {corrected}', exit_code=2)
    rest[position] = 'start'
    return rest


def main(argv=None, *, env=None, platform=None, cwd=None, stdout=None, stderr=None, clock=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    public = '--public' in argv
    if public:
        argv.remove('--public')
    try:
        args = parse_args(argv, public=public)
    except ControlError as exc:
        if exc.code == 'invalid_operands':
            # Report the requested action, not a translation such as setup -> start.
            action = next((argv[i] for i in positional_indices(argv)), 'help')
        else:
            # Preserve the public setup/help receipts for flag refusals.
            action = 'setup' if 'setup' in argv else 'help'
        render_error(Context(env={}, platform=platform, cwd='.', stdout=stdout, stderr=stderr),
                     action, exc, '--json' in argv)
        return exc.exit_code
    # Help binds nothing, including the caller's environment and working directory.
    ctx = Context(env={} if args.action == 'help' else env, platform=platform,
                  cwd='.' if args.action == 'help' else cwd, stdout=stdout, stderr=stderr, clock=clock)
    if sys.version_info < MIN_PYTHON:
        exc = ControlError(
            'python_unsupported',
            f'orbi_control.py requires Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer',
            fix='run it with the documented compatible Python before any mutation')
        if args.action == 'setup':
            exc.evidence = {'target': args.config, 'original_error': exc.code, 'activated': False,
                            'scheduler': {'state': 'unavailable'},
                            'steps': [{'step': 'validate_request', 'status': 'failed',
                                       'error': exc.code, 'mutation': 'none'}]}
        if args.action == 'start':
            exc.evidence = {'preparation': {'state': 'skipped'}, 'activation': 'none',
                            'target': args.config, 'original_error': exc.code,
                            'steps': [{'step': 'validate_request', 'status': 'failed',
                                       'error': exc.code, 'mutation': 'none'}]}
        render_error(ctx, args.action, exc, args.json)
        return exc.exit_code
    try:
        if args.action not in ACTIONS:
            raise ControlError(
                'unknown_action', f"unknown action '{args.action}'", exit_code=2,
                fix='run /orbi help for the supported actions and their effects')
        if args.issue is not None:
            fix = 'use /orbi status --issue N with one positive issue number, or omit --issue'
            if args.action != 'status' or args.scope is not None or args.work:
                raise ControlError('invalid_issue_selection', '--issue requires repository status without all or --work',
                                   fix=fix, exit_code=2)
            args.issue = issue_number(args.issue, '--issue', fix)
        if args.action in ('explain', 'history'):
            args.number = issue_number(args.operands, args.action, f'use /orbi {args.action} N')
        if args.action == 'insights' and not args.dry_run:
            raise ControlError('invalid_insights_selection', 'insights requires --dry-run',
                               fix='use /orbi insights --dry-run for cached counts', exit_code=2)
        fleet_update = args.action == 'update' and args.scope == 'all'
        host_status = args.action == 'status' and args.scope == 'all'
        if args.scope is not None and (not (fleet_update or host_status) or any(
                (args.repo_dir is not None, args.config is not None, args.dry_run and not fleet_update,
                 args.stop, args.wait, args.apply, args.resume_setup, args.harness is not None,
                 args.pi_providers is not None, args.pi_provider is not None, args.pi_model is not None,
                 args.pi_thinking is not None, args.allow_metered))):
            raise ControlError('invalid_host_selection',
                               ('update all does not accept target or conflicting selectors' if fleet_update else
                                'literal all requires status with no repo/config or mutation selectors'),
                               fix=('use /orbi update all without conflicting selectors' if fleet_update else
                                    'use /orbi status all without selectors'), exit_code=2)
        if args.wait_minutes is not None and (not fleet_update or not 1 <= args.wait_minutes <= sys.maxsize):
            raise ControlError('invalid_wait_selection', '--wait-minutes requires update all and a positive integer',
                               fix='use /orbi update all [--wait-minutes MINUTES]', exit_code=2)
        if args.verbose and not host_status:
            raise ControlError('invalid_host_selection', '--verbose requires status all',
                               fix='use /orbi status all --verbose, or omit --verbose', exit_code=2)
        if args.work and not host_status:
            raise ControlError('invalid_host_selection', '--work requires status all',
                               fix='use /orbi status all --work, or omit --work', exit_code=2)
        if args.apply and args.action != 'prune':
            raise ControlError('invalid_apply_selection', '--apply requires prune',
                               fix='use /orbi prune to preview before applying', exit_code=2)
        if args.action == 'prune' and (args.repo_dir is not None or args.config is not None
                                       or (args.dry_run and args.apply)):
            raise ControlError('invalid_prune_selection', 'prune is host-scoped and --apply conflicts with --dry-run',
                               fix='use /orbi prune to preview or /orbi prune --apply without selectors', exit_code=2)
        selectors = (args.pi_providers, args.pi_provider, args.pi_model, args.pi_thinking)
        if args.action != 'help' and args.resume_setup and (
                args.action != 'setup' or not args.config or not all(selectors[:3])):
            raise ControlError('invalid_resume_selection',
                               '--resume-setup requires setup, explicit --config and complete --pi-* inputs',
                               fix='use public `/orbi setup --prepare-only --resume-setup --config PATH '
                                   '--pi-providers PATH --pi-provider ID --pi-model ID`, matching the saved selection '
                                   '(direct Python helper: setup --resume-setup with the same inputs)', exit_code=2)

        if args.action != 'help' and any(value is not None for value in selectors):
            if ('--pi-providers' not in ACTIONS[args.action]['applies'] or not all(selectors[:3])
                    or any(value is not None and not value.strip() for value in selectors)):
                raise ControlError(
                    'invalid_provider_selection',
                    'bootstrap requires setup or absent start with --pi-providers, --pi-provider and --pi-model',
                    fix='supply all three selectors and optionally --pi-thinking for a new '
                        'deployment, or omit all bootstrap inputs to reuse existing metadata',
                    exit_code=2)
        if args.allow_metered and args.action not in ('set', 'help') and (
                args.action not in ('setup', 'start') or args.pi_provider is None):
            raise ControlError('invalid_metered_selection',
                               '--allow-metered requires set model or explicit setup/start provider inputs',
                               fix='omit --allow-metered unless selecting a model or bootstrap provider', exit_code=2)
        entry = ACTIONS[args.action]
        if args.action != 'help':  # help binds nothing and ignores selectors
            # The specific rules above give a flag that needs a companion its own code;
            # any other flag outside this action's `applies` is refused here.
            for flag in given_flags(args):
                if flag not in entry['applies']:
                    raise unsupported_flag(args.action, flag)
        if 'all' not in entry['platforms'] and ctx.platform not in entry['platforms']:
            if ctx.platform == 'darwin':
                raise ControlError(
                    'unsupported_platform',
                    'macOS supports status and other read-only actions except journal events. '
                    'This action requires Linux.',
                    fix='use /orbi status on macOS or run the requested action on Linux',
                    exit_code=2)
            raise ControlError(
                'unsupported_platform',
                f'platform {ctx.platform} is unsupported; Linux mutates and macOS is '
                'read-only (events require Linux)',
                fix='run status on a supported host', exit_code=2)
        document = entry['handler'](ctx, args)
        record_lifecycle(ctx, ctx.lifecycle_home, args, document.get('status'))
        if args.action == 'help':
            render_help(ctx, document, args.json)
        else:
            render(ctx, document, args.json, verbose=args.verbose)
        return 1 if fleet_update and document.get('status') == 'incomplete' else 0
    except ControlError as exc:
        record_lifecycle(ctx, ctx.lifecycle_home, args, exc.code)
        if args.action in ('setup', 'start') and 'steps' not in exc.evidence:
            exc.evidence = {**exc.evidence, 'target': args.config, 'original_error': exc.code,
                            'activated': False, 'scheduler': {'state': 'unavailable'},
                            'steps': [{'step': 'validate_request', 'status': 'failed',
                                       'error': exc.code, 'mutation': 'none'}]}
            if args.action == 'start':
                exc.evidence.update(preparation={'state': 'skipped'}, activation='none')
        render_error(ctx, args.action, exc, args.json)
        return exc.exit_code


if __name__ == '__main__':
    sys.exit(main())
