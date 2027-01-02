"""install.sh's component menu against fake host CLIs in a throwaway HOME.

Orbi runs against a fake systemd fleet; no real host CLI, unit or network is touched.
"""
import contextlib
import errno
import fcntl
import hashlib
import io
import json
import os
import pty
import shutil
import shlex
import time
import re
import stat
from types import SimpleNamespace
import selectors
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / 'install.sh'
sys.path.insert(0, str(ROOT / "scripts"))
import checkout_lock  # noqa: E402
import install_menu  # noqa: E402
NEW = 'git:github.com/TrebuchetDynamics/kit'
# The fake official tag list; tests move it to show the installer follows any newer release.
ORBI_TAG, ORBI_HEAD = 'v3.4.5', '7' * 40
ORBI_VERSION = 'orbi ' + ORBI_TAG[1:]


def orbi_uv(head=ORBI_HEAD):
    return f'uv tool install --force --python 3.14 git+https://github.com/orbi-build/orbi.git@{head}'


ORBI_UV = orbi_uv()
# The fixture's root account is uid 0 (a system account) unless the suite itself runs as root.
LADYBIRD_VERSION = '3.4.5'  # any release; the installer follows the index
# `--appimage-extract` unpacks the listed launchers; each logs its call and reports its version.
LADYBIRD_APPIMAGE = '''#!/bin/sh
echo "appimage $*" >> "$FAKE_LOG"
[ "$1" = --appimage-extract ] || exit 2
mkdir -p squashfs-root/usr/bin
for name in BINARY_NAMES; do
  printf '#!/bin/sh\\necho "%s $*" >> "$FAKE_LOG"\\necho "Version VERSION"\\n' "$name" > squashfs-root/usr/bin/$name
  chmod 755 squashfs-root/usr/bin/$name
done
'''
ROOT_ACCOUNT = '1 system account' if os.getuid() else 'root'
# Default output counts system accounts only with --verbose: as root, the fixture's account is a person.
DEFAULT_ROOT = '' if os.getuid() else ', root'

# A fake Pi-Bolt: `pi-bolt list` reads installed sources from a file; install, update and remove edit it,
# and install and update materialise the skill folders the checkout under test ships.
PI = r'''#!/usr/bin/env bash
echo "pi-bolt $*" >> "$FAKE_LOG"
db=$FAKE_HOME/pi-installed
touch "$db"
materialise() {
  pkg=$FAKE_HOME/pkg/${1##*/}
  mkdir -p "$pkg/adapters/skills"
  for skill in "$FAKE_KIT_CHECKOUT"/adapters/skills/*/; do
    [[ -f $skill/SKILL.md ]] || continue
    mkdir -p "$pkg/adapters/skills/$(basename "$skill")"
    cp "$skill/SKILL.md" "$pkg/adapters/skills/$(basename "$skill")/SKILL.md"
  done
}
case $1 in
  --version) echo 1.4.0 ;;
  list) echo "User packages:"; while read -r src; do [[ -n $src ]] && { echo "  $src"; echo "    $FAKE_HOME/pkg/${src##*/}"; }; done < "$db" ;;
  install|update) if [[ -n $FAKE_PI_UPDATE_FAIL && $1 = update ]]; then
      echo "fatal: unable to access the source: network is unreachable" >&2; exit 3; fi
    if [[ $1 = install ]]; then echo "$2" >> "$db"; fi
    pkg=$FAKE_HOME/pkg/${2##*/}; mkdir -p "$pkg/adapters/skills"
    for skill in "$FAKE_KIT_CHECKOUT"/adapters/skills/*/; do
      [[ -f $skill/SKILL.md ]] && mkdir -p "$pkg/adapters/skills/$(basename "$skill")" \
        && cp "$skill/SKILL.md" "$pkg/adapters/skills/$(basename "$skill")/SKILL.md"
    done ;;
  remove) grep -vxF "$2" "$db" > "$db.new"; mv "$db.new" "$db" ;;
esac
'''
LOGGING = '#!/usr/bin/env bash\necho "$(basename "$0") $*" >> "$FAKE_LOG"\n'


# Native mutations, persisted across installer invocations. List schemas match the
# documented CLI contracts; Codex config/read shape is from an isolated real call.
HOST_MUTATIONS = 'python3 -c ' + shlex.quote(r'''
import json, os, pathlib, sys
home = pathlib.Path(os.environ['FAKE_HOME'])
host = pathlib.Path(sys.argv[1]).name
args = sys.argv[2:]
def read(path, default):
    return json.loads(path.read_text()) if path.exists() else default
def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))
if host == 'claude':
    path = pathlib.Path(os.environ.get('CLAUDE_CONFIG_DIR', home / '.claude')) / 'plugins/known_marketplaces.json'
    registry = read(path, {})
    plugins_path = home / 'claude-installed.json'
    plugins = read(plugins_path, [])
    scope = args[args.index('--scope') + 1] if '--scope' in args else 'user'
    if args[:3] == ['plugin', 'marketplace', 'add']:
        if any(r.get('source', {}).get('repo') == 'TrebuchetDynamics/kit' for r in registry.values()):
            print('marketplace already present')
        else:
            registry['kit'] = {'source': {'source': 'github', 'repo': 'TrebuchetDynamics/kit'}}
    elif args[:3] == ['plugin', 'marketplace', 'remove']:
        name = args[3]
        registry.pop(name, None)
        plugins = [p for p in plugins if not p['id'].endswith('@' + name)]
        for settings in (home / '.claude/settings.json', pathlib.Path.cwd() / '.claude/settings.json', pathlib.Path.cwd() / '.claude/settings.local.json'):
            if settings.exists():
                data = read(settings, {})
                data.get('extraKnownMarketplaces', {}).pop(name, None)
                data['enabledPlugins'] = {k:v for k,v in data.get('enabledPlugins', {}).items() if not k.endswith('@' + name)}
                write(settings, data)
    elif args[:2] == ['plugin', 'install']:
        plugins.append({'id': args[2], 'scope': scope, 'enabled': True, 'projectPath': str(pathlib.Path.cwd())})
    write(path, registry)
    write(plugins_path, plugins)
else:
    path = home / 'codex-marketplaces.json'
    registry = read(path, {'marketplaces': []})
    plugins_path = home / 'codex-plugins.json'
    plugins = read(plugins_path, {})
    if args == ['app-server']:
        effective_home = pathlib.Path(os.environ.get('CODEX_HOME', home / '.codex'))
        layers_path = home / 'codex-layers.json'
        entries = {r['name']: {'source_type': r['marketplaceSource']['sourceType'], 'source': r['marketplaceSource']['source']} for r in registry['marketplaces']}
        layers = read(layers_path, [{'name': {'type': 'user', 'file': str(effective_home / 'config.toml'), 'profile': None}, 'config': {'marketplaces': entries}}])
        for line in sys.stdin:
            req = json.loads(line)
            result = {'codexHome': str(effective_home)} if req['method'] == 'initialize' else {'config': {'marketplaces': entries}, 'origins': {}, 'layers': layers}
            print(json.dumps({'id': req['id'], 'result': result}), flush=True)
        sys.exit()
    if args[:3] == ['plugin', 'marketplace', 'add']:
        if any(r['marketplaceSource']['source'].endswith('/kit.git') for r in registry['marketplaces']):
            print('marketplace already present')
        else:
            registry['marketplaces'].append({'name': 'kit-marketplace', 'root': str(home / 'kit-marketplace'), 'marketplaceSource': {'sourceType': 'git', 'source': 'https://github.com/TrebuchetDynamics/kit.git'}})
    elif args[:3] == ['plugin', 'marketplace', 'remove']:
        registry['marketplaces'] = [r for r in registry['marketplaces'] if r['name'] != args[3]]
    elif args[:2] == ['plugin', 'remove']:
        name = args[2].split('@')[1]
        plugins[name]['installed'] = [p for p in plugins[name]['installed'] if p['pluginId'] != args[2]]
    elif args[:2] == ['plugin', 'add']:
        plugin, name = args[2].split('@')
        row = next(r for r in registry['marketplaces'] if r['name'] == name)
        plugins[name] = {'installed': [{'name': plugin, 'pluginId': args[2], 'marketplaceName': name, 'installed': True, 'enabled': True, 'source': {'source': 'local', 'path': row['root']}, 'marketplaceSource': row['marketplaceSource']}], 'available': []}
    write(path, registry)
    write(plugins_path, plugins)
''') + ' \"$0\" \"$@\"\n'


class InstallMenuTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        (self.home / '.codex').mkdir()
        self.project = self.home / 'project'
        self.project.mkdir()
        self.bin = self.home / 'fakebin'
        self.bin.mkdir()
        self.log = self.home / 'calls.log'
        self.log.touch()
        self.bolt = self.home / '.local/bin/pi-bolt'
        self.fake_bolt(PI)
        (self.home / 'pi-bolt-fixture').write_text(PI)
        self.fake('uv', LOGGING + f'''
if [[ "$*" != "tool install --force --python 3.14 git+https://github.com/orbi-build/orbi.git@$FAKE_ORBI_HEAD" ]]; then exit 91; fi
if [[ -n "$ORBI_INSTALL_FAIL" ]]; then exit 17; fi
mkdir -p "$UV_TOOL_BIN_DIR"
printf '#!/bin/sh\\necho "orbi $*" >> "$FAKE_LOG"\\necho orbi %s\\n' "${{FAKE_ORBI_TAG#v}}" > "$UV_TOOL_BIN_DIR/orbi"
chmod 755 "$UV_TOOL_BIN_DIR/orbi"
''')
        # Release resolution lists official tags; every other git call is real.
        self.fake('git', f'''#!/usr/bin/env bash
if [[ $1 == ls-remote ]]; then
    echo "git $*" >> "$FAKE_LOG"
    printf '{'1' * 40}\\trefs/tags/v0.0.1\\n%s\\trefs/tags/%s\\n' "$FAKE_ORBI_HEAD" "$FAKE_ORBI_TAG"
    exit 0
fi
exec /usr/bin/git "$@"
''')
        self.upstream = self.home / 'upstream-pi-bolt-install.sh'
        self.upstream.write_text('''#!/bin/sh
set -eu
printf 'pi-bolt-installer %s|%s|%s\n' "$PIBOLT_BIN_DIR" "$PIBOLT_YES" "$PIBOLT_EXTENSIONS" >> "$FAKE_LOG"
case "${PI_BOLT_FIXTURE_STAGE:-}" in
  install) echo 'release signature verification failed' >&2; exit 9 ;;
esac
mkdir -p "$PIBOLT_BIN_DIR"
cp "$FAKE_HOME/pi-bolt-fixture" "$PIBOLT_BIN_DIR/pi-bolt"
chmod 755 "$PIBOLT_BIN_DIR/pi-bolt"
''')
        self.fake('curl', '''#!/usr/bin/env python3
import os, pathlib, shutil, stat, sys
args = sys.argv[1:]
with open(os.environ['FAKE_LOG'], 'a') as log:
    log.write('curl ' + ' '.join(args) + '\\n')
if args[-1].startswith('https://api.github.com/repos/opensec-git/Pi-Bolt/releases'):
    if os.environ.get('FAKE_RELEASE_FAIL'):
        print('release API unavailable', file=sys.stderr)
        raise SystemExit(22)
    dest = pathlib.Path(args[args.index('--output') + 1])
    dest.write_text((pathlib.Path(os.environ['FAKE_HOME']) / 'release.json').read_text())
    raise SystemExit(0)
if args[-1].startswith('https://download.ladybird.org/'):
    if os.environ.get('FAKE_LADYBIRD_FAIL'):
        print('ladybird download unavailable', file=sys.stderr)
        raise SystemExit(22)
    source = 'ladybird-releases.json' if args[-1].endswith('/releases.json') else 'ladybird.AppImage'
    dest = pathlib.Path(args[args.index('--output') + 1])
    shutil.copyfile(pathlib.Path(os.environ['FAKE_HOME']) / source, dest)
    raise SystemExit(0)
if args[-1] != 'https://pi-bolt.opensec.in/install.sh':
    raise SystemExit('unexpected network request (stock Pi downloads forbidden)')
dest = pathlib.Path(args[args.index('--output') + 1])
assert stat.S_IMODE(dest.parent.stat().st_mode) == 0o700
assert stat.S_IMODE(dest.stat().st_mode) == 0o600
shutil.copyfile(pathlib.Path(os.environ['FAKE_HOME']) / 'upstream-pi-bolt-install.sh', dest)
if os.environ.get('PI_BOLT_FIXTURE_STAGE') == 'download-empty':
    dest.write_bytes(b'')
''')
        (self.home / 'release.json').write_text(json.dumps({'tag_name': 'bolt-v1.4.0', 'draft': False, 'prerelease': False}))
        self.ladybird_release(LADYBIRD_VERSION)
        self.fake('systemctl', LOGGING)
        self.fake('getent', '#!/bin/sh\nexit 0\n')
        self.claude_host()
        self.codex_registry()
        self.env = {'PATH': f'{self.bin}:/usr/bin:/bin', 'HOME': str(self.home), 'FAKE_LOG': str(self.log),
                    'FAKE_HOME': str(self.home), 'XDG_CONFIG_HOME': str(self.home / '.config'),
                    'KIT_SYSTEMCTL': str(self.bin / 'systemctl'), 'LANG': 'C.UTF-8',
                    'FAKE_KIT_CHECKOUT': str(ROOT),
                    'TMPDIR': str(self.home), 'KIT_INSTALL_NO_PULL': '1',
                    'FAKE_ORBI_TAG': ORBI_TAG, 'FAKE_ORBI_HEAD': ORBI_HEAD}  # never pull the checkout under test
        # Installer subprocesses must not see the host's running user managers either (a login-screen
        # greeter such as sddm runs one): every Python child loads this sitecustomize first.
        self.env['PYTHONPATH'] = str(self.site_imports('host-isolation'))
        # In-process installer tests must also never discover the real host fleet.
        self.environment = patch.dict(os.environ, self.env)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        # Module constants were loaded before this throwaway HOME was selected.
        destination = patch.object(install_menu, 'BIN', self.home / '.local/bin')
        destination.start()
        self.addCleanup(destination.stop)

    def ladybird_release(self, version, sha256=None, *, names=('ladybird', 'ladybird-driver')):
        """Publish a fake AppImage that unpacks a Ladybird reporting this version."""
        image = self.home / 'ladybird.AppImage'
        image.write_text(LADYBIRD_APPIMAGE.replace('VERSION', version).replace('BINARY_NAMES', shlex.join(names)))
        image.chmod(0o755)
        data = image.read_bytes()
        downloads = [{'platform': 'Linux', 'architecture': arch, 'name': f'ladybird-{version}-Linux-{arch}.AppImage',
                      'url': f'https://download.ladybird.org/linux/{version}/ladybird-{version}-Linux-{arch}.AppImage',
                      'size': len(data), 'sha256': sha256 or hashlib.sha256(data).hexdigest()}
                     for arch in ('x86_64', 'aarch64')]
        (self.home / 'ladybird-releases.json').write_text(json.dumps({'format': 1, 'releases': [
            {'version': version, 'downloads': downloads},
            {'version': '1.0.0', 'downloads': []}]}))

    def site_imports(self, name, code=''):
        """A PYTHONPATH folder whose sitecustomize hides the host's /run/user, then runs ``code``.

        It lives outside HOME: preview tests snapshot HOME, and Python caches bytecode beside the module.
        """
        if not hasattr(self, 'sites'):
            sites = tempfile.TemporaryDirectory()
            self.addCleanup(sites.cleanup)
            self.sites = Path(sites.name).resolve()
        imports = self.sites / name
        imports.mkdir()
        (imports / 'sitecustomize.py').write_text('''
from pathlib import Path as _Path
_host_iterdir = _Path.iterdir

def _isolated_iterdir(path):
    if path == _Path('/run/user'):
        return iter(())
    return _host_iterdir(path)

_Path.iterdir = _isolated_iterdir
''' + code)
        return imports

    def fake(self, name, body):
        path = self.bin / name
        path.write_text(body)
        path.chmod(0o755)

    def install(self, *args, stdin=None, env=None, umask=-1, cwd=None):
        return subprocess.run(['bash', str(INSTALL), *args], env={**self.env, **(env or {})}, input=stdin,
                              capture_output=True, text=True, timeout=120, cwd=cwd or self.project, umask=umask)

    def calls(self, prefix=''):
        return [c for c in self.log.read_text().splitlines() if c.startswith(prefix)]

    def installed_package(self, only=None):
        """A package directory Pi reports as installed, shipping the named skill folders.

        ``only=None`` copies every skill folder this checkout ships; a subset stands
        for a checkout older than this one.
        """
        shipped = sorted(p.name for p in (ROOT / 'adapters/skills').iterdir()
                         if (p / 'SKILL.md').is_file())
        package = self.home / 'pkg/kit'
        for name in shipped if only is None else only:
            skill = package / 'adapters/skills' / name
            skill.mkdir(parents=True, exist_ok=True)
            (skill / 'SKILL.md').write_text(f'---\nname: {name}\n---\n')
        (self.home / 'pi-installed').write_text(NEW + '\n')  # what the fake `pi-bolt list` reports
        return package

    def test_pi_package_found_when_pi_lists_the_source_with_dot_git(self):
        package = self.installed_package()
        (self.home / 'pi-installed').write_text(NEW + '.git\n')  # Pi lists the source as typed
        (self.home / 'pkg/kit.git').symlink_to(package)
        self.assertEqual(install_menu.pi_package(binary=self.bolt), self.home / 'pkg/kit.git')
        self.log.write_text('')
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('pi-bolt '), ['pi-bolt --version', 'pi-bolt list',
                                                  f'pi-bolt update {NEW}', 'pi-bolt list'])
        self.assertEqual(self.calls('pi-bolt install'), [])

    def fake_bolt(self, body):
        self.bolt.parent.mkdir(parents=True, exist_ok=True)
        self.bolt.write_text(body)
        self.bolt.chmod(0o755)

    def claude_host(self, installed=(), mutation=''):
        (self.home / 'claude-installed.json').write_text(json.dumps(installed))
        self.fake('claude', LOGGING + '''
if [[ "$*" == "plugin list --json" ]]; then
  cat "$FAKE_HOME/claude-installed.json"
else
  :
''' + mutation + '\n' + HOST_MUTATIONS + '\nfi\n')

    def codex_registry(self, marketplaces=(), installed=None, mutation=''):
        """Pinned Codex CLI JSON contract, not private config emulation."""
        (self.home / 'codex-marketplaces.json').write_text(json.dumps({'marketplaces': list(marketplaces)}))
        (self.home / 'codex-plugins.json').write_text(json.dumps(installed or {}))
        self.fake('codex', LOGGING + r'''
if [[ "$*" == "plugin marketplace list --json" ]]; then
  cat "$FAKE_HOME/codex-marketplaces.json"
elif [[ "$1 $2" == "plugin list" ]]; then
  python3 -c 'import json,os,sys; print(json.dumps(json.load(open(os.environ["FAKE_HOME"]+"/codex-plugins.json")).get(sys.argv[1], {"installed":[],"available":[]})))' "$4"
else
  :
''' + mutation + '\n' + HOST_MUTATIONS + '\nfi\n')

    def marketplace(self, name):
        return {'name': name, 'root': str(self.home / name),
                'marketplaceSource': {'sourceType': 'git',
                                      'source': 'https://github.com/TrebuchetDynamics/kit.git'}}

    def claude_registry(self, names, source=None):
        folder = self.home / '.claude/plugins'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'known_marketplaces.json').write_text(json.dumps({
            name: {'source': source or {'source': 'github', 'repo': 'TrebuchetDynamics/kit'}}
            for name in names}))

    def test_wrong_name_source_replacement_converges_and_repeat_is_nondestructive(self):
        for host, canonical in (('claude', 'kit'), ('codex', 'kit-marketplace')):
            with self.subTest(host=host):
                self.log.write_text('')
                self.wrong_source(host)
                result = self.install('--only', host)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                calls = self.calls(host)
                remove = next(i for i,c in enumerate(calls) if 'marketplace remove neutral-source' in c)
                add = next(i for i,c in enumerate(calls) if 'marketplace add TrebuchetDynamics/kit' in c)
                self.assertLess(remove, add)
                self.assert_canonical(host)
                self.log.write_text('')
                repeated = self.install('update', '--only', host)
                self.assertEqual(repeated.returncode, 0, repeated.stdout + repeated.stderr)
                self.assertFalse(any(' remove ' in c or ' uninstall ' in c for c in self.calls(host)))

    def test_add_success_without_canonical_readback_never_updates_missing_name(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                self.log.write_text('')
                if host == 'claude':
                    self.claude_registry([])
                    self.claude_host(mutation='echo "added successfully"; exit 0')
                else:
                    self.codex_registry(mutation='echo "already present"; exit 0')
                result = self.install('--only', host)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertFalse(any('marketplace update' in c or 'marketplace upgrade' in c for c in self.calls(host)))
                self.assertIn('partial state', result.stdout)

    def wrong_source(self, host, names=('neutral-source',), plugin='kit', scope='user', mutation=''):
        if host == 'claude':
            self.claude_registry(names)
            self.claude_host([{'id': f'{plugin}@{names[0]}', 'scope': scope, 'enabled': False,
                               'projectPath': str(self.project)}] if plugin else [], mutation)
        else:
            rows = [self.marketplace(name) for name in names]
            row = rows[0]
            self.codex_registry(rows, {names[0]: {'installed': [{
                'name': plugin, 'pluginId': f'{plugin}@{names[0]}', 'marketplaceName': names[0],
                'installed': True, 'enabled': False, 'source': {'source': 'local', 'path': row['root']},
                'marketplaceSource': row['marketplaceSource']}] if plugin else [], 'available': []}}, mutation)

    def assert_canonical(self, host):
        if host == 'claude':
            registry = json.loads((self.home / '.claude/plugins/known_marketplaces.json').read_text())
            self.assertEqual(list(registry), ['kit'])
            self.assertEqual(registry['kit']['source'], {'source': 'github', 'repo': 'TrebuchetDynamics/kit'})
            plugins = json.loads((self.home / 'claude-installed.json').read_text())
            self.assertEqual([p['id'] for p in plugins], ['kit@kit'])
        else:
            registry = json.loads((self.home / 'codex-marketplaces.json').read_text())
            self.assertEqual(registry['marketplaces'], [self.marketplace('kit-marketplace')])
            plugins = json.loads((self.home / 'codex-plugins.json').read_text())
            self.assertEqual([p['pluginId'] for p in plugins['kit-marketplace']['installed']], ['kit@kit-marketplace'])
            self.assertEqual(plugins.get('neutral-source', {}).get('installed', []), [])

    def test_add_discovers_wrong_name_success_or_already_present_then_replaces(self):
        for host in ('claude', 'codex'):
            for code in (0, 4):
                with self.subTest(host=host, add_exit=code):
                    self.log.write_text('')
                    marker = self.home / 'first-add'
                    marker.unlink(missing_ok=True)
                    if host == 'claude':
                        self.claude_registry([])
                        destination = self.home / '.claude/plugins/known_marketplaces.json'
                        observed = {'neutral-source': {'source': {'source': 'github', 'repo': 'TrebuchetDynamics/kit'}}}
                    else:
                        destination = self.home / 'codex-marketplaces.json'
                        observed = {'marketplaces': [self.marketplace('neutral-source')]}
                    fixture = self.home / 'discovered.json'
                    fixture.write_text(json.dumps(observed))
                    mutation = f'''if [[ "$2 $3" == "marketplace add" && ! -e "$FAKE_HOME/first-add" ]]; then
  touch "$FAKE_HOME/first-add"
  cp "$FAKE_HOME/discovered.json" {shlex.quote(str(destination))}
  echo 'source already registered (not identity evidence)'
  exit {code}
fi'''
                    if host == 'claude':
                        self.claude_host(mutation=mutation)
                    else:
                        self.codex_registry(mutation=mutation)
                    result = self.install('--only', host)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    calls = self.calls(host)
                    first_add = next(i for i,c in enumerate(calls) if 'marketplace add' in c)
                    remove = next(i for i,c in enumerate(calls) if 'marketplace remove neutral-source' in c)
                    last_add = max(i for i,c in enumerate(calls) if 'marketplace add' in c)
                    update = next(i for i,c in enumerate(calls) if 'marketplace update' in c or 'marketplace upgrade' in c)
                    self.assertLess(first_add, remove)
                    self.assertLess(remove, last_add)
                    self.assertLess(last_add, update)
                    self.assertTrue(any(' list ' in c for c in calls[last_add+1:update]))
                    self.assert_canonical(host)

    def test_replacement_interrupted_after_remove_resumes_from_observed_state(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                self.log.write_text('')
                mutation = 'if [[ "$2 $3" == "marketplace add" ]]; then echo "fixture network unavailable"; exit 23; fi'
                self.wrong_source(host, mutation=mutation)
                result = self.install('--only', host)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn('partial state', result.stdout)
                self.assertIn('canonical=False', result.stdout)
                self.assertIn('rerun', result.stdout)
                self.assertFalse(any('marketplace update' in c or 'marketplace upgrade' in c for c in self.calls(host)))
                # Keep persisted state; remove only the injected transient failure.
                path = self.bin / host
                path.write_text(path.read_text().replace(mutation, ':'))
                self.log.write_text('')
                retry = self.install('--only', host)
                self.assertEqual(retry.returncode, 0, retry.stdout)
                self.assertFalse(any(' remove ' in c or ' uninstall ' in c for c in self.calls(host)))
                self.assert_canonical(host)

    def test_replacement_unsafe_source_or_effects_holds_before_any_mutation(self):
        for host in ('claude', 'codex'):
            for case in ('other-plugin', 'duplicate-source', 'foreign-canonical', 'unknown-installed'):
                with self.subTest(host=host, case=case):
                    self.log.write_text('')
                    names = ('neutral-source', 'second-source') if case == 'duplicate-source' else ('neutral-source',)
                    self.wrong_source(host, names, plugin='other' if case == 'other-plugin' else 'kit')
                    if case == 'foreign-canonical':
                        if host == 'claude':
                            path = self.home / '.claude/plugins/known_marketplaces.json'
                            data = json.loads(path.read_text())
                            data['kit'] = {'source': {'source': 'github', 'repo': 'foreign/kit'}}
                        else:
                            path = self.home / 'codex-marketplaces.json'
                            data = json.loads(path.read_text())
                            row = self.marketplace('kit-marketplace')
                            row['marketplaceSource']['source'] = 'foreign/kit'
                            data['marketplaces'].append(row)
                        path.write_text(json.dumps(data))
                    if case == 'unknown-installed':
                        path = self.home / ('claude-installed.json' if host == 'claude' else 'codex-plugins.json')
                        path.write_text('[null]' if host == 'claude' else '{"neutral-source":{"installed":[null],"available":[]}}')
                    result = self.install('--only', host)
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertTrue(all(' list ' in c for c in self.calls(host)), self.calls(host))

    def test_claude_replacement_preserves_single_scope_and_holds_cross_scope(self):
        for scope in ('project', 'local', 'managed', 'multiple'):
            with self.subTest(scope=scope):
                self.log.write_text('')
                self.wrong_source('claude', scope='user' if scope == 'multiple' else scope)
                settings = self.project / '.claude/settings.json'
                settings.parent.mkdir(exist_ok=True)
                if scope == 'multiple':
                    settings.write_text(json.dumps({'extraKnownMarketplaces': {'neutral-source': {
                        'source': {'source': 'github', 'repo': 'TrebuchetDynamics/kit'}}}}))
                result = self.install('--only', 'claude')
                if scope in ('managed', 'multiple'):
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertFalse(any(' remove ' in c for c in self.calls('claude')))
                else:
                    self.assertEqual(result.returncode, 0, result.stdout)
                    self.assertIn(f'claude plugin marketplace remove neutral-source --scope {scope}', self.calls())
                    self.assertIn(f'claude plugin marketplace add TrebuchetDynamics/kit --scope {scope}', self.calls())
                    self.assertIn(f'claude plugin install kit@kit --scope {scope}', self.calls())

    def test_claude_project_replacement_from_a_subfolder_matches_the_project_root(self):
        (self.project / '.git').mkdir(exist_ok=True)
        sub = self.project / 'sub'
        sub.mkdir(exist_ok=True)
        for cwd in (self.project, sub):
            with self.subTest(cwd=cwd.name):
                self.log.write_text('')
                self.wrong_source('claude', scope='project')
                (self.project / '.claude').mkdir(exist_ok=True)
                result = self.install('--only', 'claude', cwd=cwd)
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertNotIn('outside the current project', result.stdout)
                self.assertIn('claude plugin marketplace remove neutral-source --scope project', self.calls())
                self.assertIn('claude plugin install kit@kit --scope project', self.calls())

    def test_codex_replacement_requires_base_user_layer_and_kit_only_config(self):
        for kind in ('system', 'project', 'profile', 'shadowed', 'other-plugin', 'managed-plugin', 'missing'):
            with self.subTest(kind=kind):
                self.log.write_text('')
                self.wrong_source('codex')
                entry = {'source_type': 'git', 'source': self.marketplace('neutral-source')['marketplaceSource']['source']}
                user = {'name': {'type': 'user', 'file': str(self.home / '.codex/config.toml'), 'profile': None},
                        'config': {'marketplaces': {'neutral-source': entry}}}
                layers = [user]
                if kind in ('system', 'project'):
                    user['name']['type'] = kind
                elif kind == 'profile':
                    user['name']['profile'] = 'work'
                elif kind == 'shadowed':
                    layers.append({'name': {'type': 'system', 'file': '/etc/codex/config.toml'},
                                   'config': {'marketplaces': {'neutral-source': entry}}})
                elif kind == 'other-plugin':
                    user['config']['plugins'] = {'other@neutral-source': {'enabled': False}}
                elif kind == 'managed-plugin':
                    layers.append({'name': {'type': 'system', 'file': '/etc/codex/config.toml'},
                                   'config': {'plugins': {'kit@neutral-source': {'enabled': True}}}})
                else:
                    layers = []
                path = self.home / 'codex-layers.json'
                path.write_text(json.dumps(layers))
                result = self.install('--only', 'codex')
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertFalse(any(' remove ' in c for c in self.calls('codex')), self.calls())
                path.unlink()

    def test_final_installed_id_must_be_read_back(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                self.log.write_text('')
                mutation = 'if [[ "$1 $2" == "plugin install" || "$1 $2" == "plugin add" ]]; then echo "installed"; exit 0; fi'
                if host == 'claude':
                    self.claude_registry(['kit'])
                    self.claude_host(mutation=mutation)
                else:
                    self.codex_registry([self.marketplace('kit-marketplace')], mutation=mutation)
                result = self.install('--only', host)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn('expected installed ID', result.stdout)

    def test_replacement_attempt_is_bounded_and_checks_removed_plugin(self):
        for host in ('claude', 'codex'):
            for case in ('remove-noop', 'plugin-remains', 'add-wrong-again', 'remove-fails'):
                with self.subTest(host=host, case=case):
                    self.log.write_text('')
                    if case == 'remove-noop':
                        mutation = 'if [[ "$2 $3" == "marketplace remove" ]]; then exit 0; fi'
                    elif case == 'plugin-remains':
                        if host == 'claude':
                            mutation = 'if [[ "$2 $3" == "marketplace remove" ]]; then echo "{}" > "$FAKE_HOME/.claude/plugins/known_marketplaces.json"; exit 0; fi'
                        else:
                            mutation = 'if [[ "$1 $2" == "plugin remove" ]]; then exit 0; fi'
                    elif case == 'remove-fails':
                        mutation = 'if [[ "$2 $3" == "marketplace remove" ]]; then echo "fixture remove denied"; exit 27; fi'
                    else:
                        mutation = 'if [[ "$2 $3" == "marketplace add" ]]; then cp "$FAKE_HOME/again.json" "$FAKE_HOME/' + ('.claude/plugins/known_marketplaces.json' if host == 'claude' else 'codex-marketplaces.json') + '"; exit 0; fi'
                    self.wrong_source(host, mutation=mutation)
                    registry_path = self.home / ('.claude/plugins/known_marketplaces.json' if host == 'claude' else 'codex-marketplaces.json')
                    (self.home / 'again.json').write_bytes(registry_path.read_bytes())
                    result = self.install('--only', host)
                    self.assertNotEqual(result.returncode, 0, result.stdout)
                    self.assertIn('partial state', result.stdout)
                    self.assertEqual(sum('marketplace remove neutral-source' in c for c in self.calls(host)), 1)
                    self.assertFalse(any('marketplace update' in c or 'marketplace upgrade' in c for c in self.calls(host)))

    def test_replacement_preserves_unrelated_marketplaces_and_canonical_plugin(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                self.log.write_text('')
                self.wrong_source(host, plugin='')
                if host == 'claude':
                    path = self.home / '.claude/plugins/known_marketplaces.json'
                    data = json.loads(path.read_text())
                    other = {'source': {'source': 'github', 'repo': 'other/plugins'}}
                    data.update(kit={'source': {'source': 'github', 'repo': 'TrebuchetDynamics/kit'}}, unrelated=other)
                    path.write_text(json.dumps(data))
                    self.claude_host([{'id': 'kit@kit', 'scope': 'user', 'enabled': False},
                                      {'id': 'other@unrelated', 'scope': 'user', 'enabled': True}])
                else:
                    path = self.home / 'codex-marketplaces.json'
                    data = json.loads(path.read_text())
                    other = {**self.marketplace('unrelated'), 'marketplaceSource': {'sourceType': 'git', 'source': 'other/plugins'}}
                    data['marketplaces'].extend([self.marketplace('kit-marketplace'), other])
                    path.write_text(json.dumps(data))
                result = self.install('--only', host)
                self.assertEqual(result.returncode, 0, result.stdout)
                calls = self.calls(host)
                self.assertFalse(any('marketplace add' in c for c in calls))
                self.assertFalse(any('unrelated' in c for c in calls))
                after = json.loads(path.read_text())
                self.assertEqual(after['unrelated'] if host == 'claude' else next(r for r in after['marketplaces'] if r['name'] == 'unrelated'), other)

    def test_replacement_uses_effective_host_config_home(self):
        for host, key in (('claude', 'CLAUDE_CONFIG_DIR'), ('codex', 'CODEX_HOME')):
            with self.subTest(host=host):
                self.log.write_text('')
                self.wrong_source(host)
                effective = self.home / (host + '-alternate')
                effective.mkdir()
                if host == 'claude':
                    shutil.move(str(self.home / '.claude/plugins'), str(effective / 'plugins'))
                    self.claude_registry(['kit'], {'source': 'github', 'repo': 'foreign/kit'})
                    untouched = (self.home / '.claude/plugins/known_marketplaces.json').read_bytes()
                result = self.install('--only', host, env={key: str(effective)})
                self.assertEqual(result.returncode, 0, result.stdout)
                self.assertTrue(any('marketplace remove neutral-source' in c for c in self.calls(host)))
                if host == 'claude':
                    self.assertEqual((self.home / '.claude/plugins/known_marketplaces.json').read_bytes(), untouched)
                    self.assertEqual(list(json.loads((effective / 'plugins/known_marketplaces.json').read_text())), ['kit'])

    def test_codex_config_probe_failure_holds_and_timeout_is_bounded(self):
        for output in ('malformed', '{"id":1,"error":{"message":"unsupported"}}'):
            with self.subTest(output=output):
                self.wrong_source('codex')
                path = self.bin / 'codex'
                body = path.read_text()
                path.write_text(body.replace('else\n  :', 'elif [[ "$1" == "app-server" ]]; then\n  echo ' + shlex.quote(output) + '\nelse\n  :'))
                result = self.install('--only', 'codex')
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn('cannot qualify writable config layers', result.stdout)
                self.assertFalse(any(' remove ' in c for c in self.calls('codex')))
        # The unresponsive stdio path has a termination guard: never actually wait
        # for the 30-second deadline in a test, and require one bounded select.
        self.codex_registry()
        from unittest.mock import MagicMock
        selector = MagicMock()
        selector.__enter__.return_value = selector
        selector.select.return_value = []
        with patch.object(install_menu.selectors, 'DefaultSelector', return_value=selector):
            with self.assertRaisesRegex(OSError, 'timed out or closed'):
                install_menu.codex_config_layers(install_menu.Output(verbosity=0))
        selector.select.assert_called_once()
        self.assertLessEqual(selector.select.call_args.args[0], 30)

    def test_claude_replacement_requires_writable_registry_parent(self):
        self.wrong_source('claude')
        folder = self.home / '.claude/plugins'
        folder.chmod(0o555)
        try:
            result = self.install('--only', 'claude')
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertIn('unwritable', result.stdout)
            self.assertFalse(any(' remove ' in c for c in self.calls('claude')))
        finally:
            folder.chmod(0o755)

    def test_replacement_readback_failure_reports_partial_state(self):
        for host in ('claude', 'codex'):
            with self.subTest(host=host):
                target = '.claude/plugins/known_marketplaces.json' if host == 'claude' else 'codex-marketplaces.json'
                mutation = 'if [[ "$2 $3" == "marketplace remove" ]]; then echo "{" > "$FAKE_HOME/' + target + '"; exit 0; fi'
                self.wrong_source(host, mutation=mutation)
                result = self.install('--only', host)
                self.assertNotEqual(result.returncode, 0, result.stdout)
                self.assertIn('partial state', result.stdout)
                self.assertIn('readback failed', result.stdout)
                self.assertIn('rerun', result.stdout)

    def test_marketplace_fresh_and_canonical_traces(self):
        for canonical in (False, True):
            with self.subTest(canonical=canonical):
                self.log.write_text('')
                self.codex_registry([self.marketplace('kit-marketplace')] if canonical else [])
                self.claude_registry(['kit'] if canonical else [])
                self.claude_host()
                result = self.install('--only', 'claude,codex')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                calls = self.calls()
                self.assertIn('claude plugin install kit@kit', calls)
                self.assertIn('codex plugin add kit@kit-marketplace', calls)
                self.assertFalse(any(' remove ' in c or ' uninstall ' in c for c in calls))
                self.assertEqual('claude plugin marketplace add TrebuchetDynamics/kit' in calls,
                                 not canonical)
                self.assertEqual('codex plugin marketplace add TrebuchetDynamics/kit --ref main' in calls,
                                 not canonical)

    def test_canonical_installed_updates_preserve_scope_source_and_disabled_state(self):
        for scope in ('user', 'project', 'local'):
            with self.subTest(scope=scope):
                self.log.write_text('')
                self.claude_registry(['kit'], {'source': 'directory', 'path': str(ROOT)})
                plugin = {'id': 'kit@kit', 'scope': scope, 'enabled': False,
                          'version': '1.0', 'installPath': str(self.home / 'cache'),
                          'projectPath': str(self.project)}
                self.claude_host([plugin])
                registration = self.marketplace('kit-marketplace')
                codex_plugin = {'pluginId': 'kit@kit-marketplace', 'name': 'kit',
                                'marketplaceName': 'kit-marketplace', 'installed': True,
                                'enabled': False, 'source': {'source': 'local', 'path': registration['root']},
                                'marketplaceSource': registration['marketplaceSource']}
                self.codex_registry([registration], {'kit-marketplace': {
                    'installed': [codex_plugin], 'available': []}})
                settings = self.home / '.claude/settings.json'
                settings.write_text(json.dumps({'enabledPlugins': {'other@elsewhere': True},
                                                'permissions': {'deny': ['keep-me']}}))
                snapshot = {p: p.read_bytes() for p in (settings,
                    self.home / '.claude/plugins/known_marketplaces.json',
                    self.home / 'codex-marketplaces.json', self.home / 'codex-plugins.json')}
                result = self.install('update', '--only', 'claude,codex')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.calls('claude'), ['claude plugin list --json',
                    'claude plugin marketplace update kit', f'claude plugin update kit@kit --scope {scope}',
                    'claude plugin list --json'])
                self.assertEqual(self.calls('codex'), ['codex plugin marketplace list --json',
                    'codex plugin list --marketplace kit-marketplace --json',
                    'codex plugin marketplace upgrade kit-marketplace',
                    'codex plugin marketplace list --json',
                    'codex plugin list --marketplace kit-marketplace --json'])
                self.assertEqual({p: p.read_bytes() for p in snapshot}, snapshot)

    def test_claude_settings_scope_selection(self):
        self.claude_registry(['kit'])
        settings = self.project / '.claude/settings.json'
        settings.parent.mkdir()
        settings.write_text(json.dumps({'enabledPlugins': {'kit@kit': True, 'other@elsewhere': False}}))
        before = settings.read_bytes()
        result = self.install('--only', 'claude')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('claude plugin install kit@kit --scope project', self.calls('claude'))
        self.assertEqual(settings.read_bytes(), before)
    def test_claude_disabled_project_declaration_never_selects_project_scope(self):
        self.claude_registry(['kit'])
        settings = self.project / '.claude/settings.json'
        settings.parent.mkdir()
        settings.write_text(json.dumps({'enabledPlugins': {'kit@kit': False}}))
        before = settings.read_bytes()
        result = self.install('--only', 'claude')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        install = [call for call in self.calls('claude') if call.startswith('claude plugin install kit@kit')]
        self.assertEqual(len(install), 1, self.calls('claude'))
        self.assertNotIn('--scope project', install[0])
        self.assertEqual(settings.read_bytes(), before)

    def test_claude_foreign_unknown_conflicting_and_failed_reads_hold(self):
        cases = (
            ({'source': 'github', 'repo': 'foreign/kit'}, 'foreign'),
            ({'source': 'git', 'url': 'https://example.com/kit.git'}, 'foreign'),
            ({'source': 'url', 'url': 'https://example.com/catalog'}, 'unknown'),
            ({}, 'source'),
            (None, 'metadata'),
        )
        for source, reason in cases:
            with self.subTest(source=source):
                self.claude_registry(['kit'])
                registry = self.home / '.claude/plugins/known_marketplaces.json'
                registry.write_text(json.dumps({'kit': {'source': source}}))
                self.log.write_text('')
                result = self.install('--only', 'claude')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(reason, result.stdout)
                self.assertEqual(self.calls('claude'), ['claude plugin list --json'])
        self.claude_registry(['kit'])
        settings = self.home / '.claude/settings.json'
        settings.write_text(json.dumps({'extraKnownMarketplaces': {'kit': {
            'source': {'source': 'git', 'url': 'https://github.com/TrebuchetDynamics/kit.git'}}}}))
        self.log.write_text('')
        result = self.install('--only', 'claude')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('conflicting', result.stdout)
        self.assertEqual(self.calls('claude'), ['claude plugin list --json'])
        for content in ('{', '[]', '{"extraKnownMarketplaces":[]}'):
            with self.subTest(content=content):
                settings.write_text(content)
                self.log.write_text('')
                result = self.install('--only', 'claude')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(self.calls('claude'), [])
        settings.unlink()
        for installed in ({}, [None], [{'id': 'kit'}], [{'id': 'kit@kit', 'scope': 'unknown'}]):
            with self.subTest(installed=installed):
                self.claude_host(installed)
                self.log.write_text('')
                result = self.install('--only', 'claude')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(self.calls('claude'), ['claude plugin list --json'])

    def test_claude_malformed_installed_list_holds(self):
        (self.home / 'claude-installed.json').write_text('{')
        result = self.install('--only', 'claude')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('malformed JSON', result.stdout)
        self.assertEqual(self.calls('claude'), ['claude plugin list --json'])

    def test_codex_unknown_marketplace_and_plugin_output_refuses_all_modification(self):
        canonical = self.marketplace('kit-marketplace')
        plugin = {'pluginId': 'kit@kit-marketplace', 'name': 'kit',
                  'marketplaceName': 'kit-marketplace', 'installed': True, 'enabled': True,
                  'source': {'source': 'local', 'path': canonical['root']},
                  'marketplaceSource': canonical['marketplaceSource']}
        cases = [
            ('malformed', '{', None, 'malformed JSON'),
            ('unknown', json.dumps([]), None, 'unsupported marketplaces'),
            ('wrong rows', json.dumps({'marketplaces': {}}), None, 'unsupported marketplaces'),
            ('unknown identity', json.dumps({'marketplaces': [None]}), None, 'identity'),
            ('duplicate name', json.dumps({'marketplaces': [canonical, canonical]}), None, 'ambiguous'),
            ('missing source', {'name': 'kit-marketplace', 'root': canonical['root']}, None, 'metadata'),
            ('missing root', {'name': 'kit-marketplace', 'marketplaceSource': canonical['marketplaceSource']}, None, 'root'),
            ('foreign', {**canonical, 'marketplaceSource': {'sourceType': 'git', 'source': 'foreign/kit'}}, None, 'foreign'),
            ('unknown source kind', {**canonical, 'marketplaceSource': {'sourceType': 'remote', 'source': 'kit'}}, None, 'unknown'),
            ('stale directory', {**canonical, 'marketplaceSource': {'sourceType': 'local', 'source': canonical['root']}}, None, 'stale'),
            ('unknown plugin output', canonical, [], 'unsupported installed'),
            ('missing available', canonical, {'installed': []}, 'unsupported filtered'),
            ('duplicate plugin', canonical, {'installed': [plugin, plugin], 'available': []}, 'ambiguous'),
            ('malformed plugin JSON', canonical, 'invalid-json', 'unsupported installed'),
            ('unresolved plugin', canonical, {'installed': [{**plugin, 'pluginId': 'kit'}], 'available': []}, 'identity'),
            ('missing enabled', canonical, {'installed': [{**plugin, 'enabled': None}], 'available': []}, 'identity'),
            ('missing plugin source', canonical, {'installed': [{**plugin, 'source': {}}], 'available': []}, 'source'),
            ('missing plugin marketplace source', canonical, {'installed': [{**plugin, 'marketplaceSource': None}], 'available': []}, 'source'),
            ('mismatched plugin marketplace source', canonical, {'installed': [{**plugin, 'marketplaceSource': {'sourceType': 'local', 'source': '/elsewhere'}}], 'available': []}, 'source'),
            ('mismatched plugin path', canonical, {'installed': [{**plugin, 'source': {'source': 'local', 'path': '/elsewhere'}}], 'available': []}, 'source'),
            ('installed without registry', None, {'installed': [plugin], 'available': []}, 'source'),
        ]
        for label, registration, output, reason in cases:
            with self.subTest(case=label):
                self.codex_registry([registration] if isinstance(registration, dict) else [],
                                    {'kit-marketplace': output} if output is not None else {})
                if isinstance(registration, str):
                    (self.home / 'codex-marketplaces.json').write_text(registration)
                self.log.write_text('')
                before = (self.home / 'codex-marketplaces.json').read_bytes()
                result = self.install('--only', 'codex,tx', '--quiet')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(reason, result.stdout)
                self.assertIn('manual migration required', result.stdout)
                self.assertRegex(result.stdout, r'tx\s+(?:installed|current|updated)')
                self.assertTrue(all(' list ' in call for call in self.calls('codex')))
                self.assertNotIn('codex plugin list --json', self.calls('codex'))
                self.assertEqual((self.home / 'codex-marketplaces.json').read_bytes(), before)
        self.codex_registry([canonical])
        self.fake('codex', (self.bin / 'codex').read_text().replace(
            '  python3 -c', '  echo "filtered list unavailable" >&2; exit 3\n  python3 -c'))
        self.log.write_text('')
        result = self.install('--only', 'codex')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('filtered list unavailable', result.stdout)
        self.assertTrue(all(' list ' in call for call in self.calls('codex')))

    def test_codex_local_source_reused(self):
        canonical = self.marketplace('kit-marketplace')
        canonical.update(root=str(ROOT), marketplaceSource={'sourceType': 'local', 'source': str(ROOT)})
        self.codex_registry([canonical])
        result = self.install('--only', 'codex')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('codex')[-3:], ['codex plugin add kit@kit-marketplace',
            'codex plugin marketplace list --json', 'codex plugin list --marketplace kit-marketplace --json'])
        self.assertFalse(self.calls('codex plugin marketplace upgrade'))
        self.assertFalse(self.calls('codex plugin marketplace add'))
    def test_marketplace_dry_run_is_not_checked_and_invokes_no_hosts(self):
        self.claude_registry(['kit'])
        self.codex_registry([self.marketplace('kit-marketplace')])
        before = {p: p.read_bytes() for p in self.home.rglob('*.json')}
        self.log.write_text('')
        result = self.install('--only', 'claude,codex', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('NOT_CHECKED', result.stdout)
        self.assertIn('codex plugin marketplace list --json', result.stdout)
        self.assertEqual(self.calls(), [])
        self.assertEqual({p: p.read_bytes() for p in before}, before)

    def test_opencode_item_installs_skills_and_planning_commands(self):
        self.fake('opencode', LOGGING + 'exit 0\n')
        shipped = sorted(p.name for p in (ROOT / 'adapters/skills').iterdir()
                         if p.is_dir() and (p / 'SKILL.md').is_file())
        result = self.install('--only', 'opencode')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        config = self.home / '.config/opencode'
        self.assertEqual(sorted(p.name for p in (config / 'skills').iterdir()), shipped)
        for name in ('plan-for-me', 'plan-with-me'):
            self.assertTrue((config / 'commands' / f'{name}.md').is_file())
        for name in (shipped[0], 'plan-with-me'):
            adapter = ROOT / 'adapters/skills' / name / 'SKILL.md'
            adapter_text = adapter.read_text(encoding='utf-8')
            header = adapter_text[:adapter_text.find('\n---\n', 4) + 5]
            text = (config / 'skills' / name / 'SKILL.md').read_text(encoding='utf-8')
            self.assertTrue(text.startswith(header + '\n'), name)
            self.assertIn(json.dumps(str(adapter)), text)
            self.assertIn(f"Run Kit's {name} workflow", text)
        summary = result.stdout.split('\nSummary:', 1)[1]
        row = next(line for line in summary.splitlines() if line.startswith('  opencode'))
        self.assertRegex(row, rf'^  opencode\s+installed\s+{len(shipped)} skills and 2 planning commands in ~/.config/opencode$')
        self.assertEqual(self.calls('opencode'), [])
        repeated = self.install('--only', 'opencode')
        self.assertEqual(repeated.returncode, 0, repeated.stdout + repeated.stderr)
        repeated_row = next(line for line in repeated.stdout.split('\nSummary:', 1)[1].splitlines()
                            if line.startswith('  opencode'))
        self.assertRegex(repeated_row, rf'^  opencode\s+current\s+{len(shipped)} skills and 2 planning commands')
        conflict = config / 'skills' / shipped[0] / 'SKILL.md'
        conflict.write_text('Custom skill\n')
        failed = self.install('--only', 'opencode')
        self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
        self.assertIn('Existing OpenCode skill differs', failed.stdout)
        self.assertEqual(conflict.read_text(), 'Custom skill\n')
        other = self.home / 'other-config'
        preview = self.install('--only', 'opencode', '--dry-run', env={'XDG_CONFIG_HOME': str(other)})
        self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
        self.assertIn(str(ROOT / 'adapters/opencode/install.py'), preview.stdout)
        self.assertFalse(other.exists())
        snapshot = {p.relative_to(config): p.read_bytes() for p in config.rglob('*') if p.is_file()}
        (self.bin / 'opencode').unlink()
        missing = self.install('--only', 'opencode')
        self.assertEqual(missing.returncode, 1, missing.stdout + missing.stderr)
        self.assertRegex(missing.stdout, r'opencode\s+failed.*opencode not found')
        self.assertEqual({p.relative_to(config): p.read_bytes() for p in config.rglob('*') if p.is_file()}, snapshot)

    def test_missing_pi_bolt_installs_and_enables_package_then_refreshes(self):
        self.bolt.unlink()
        banner = 'Pi-Bolt 1.5.0, Pi 1.10.0, linux-x64, JIT off'
        (self.home / 'pi-bolt-fixture').write_text(PI.replace('echo 1.4.0', f'echo "{banner}"'))
        settings = self.home / '.pi/agent/settings.json'
        settings.parent.mkdir(parents=True)
        original = {'packages': [{'source': NEW, 'skills': [], 'extensions': []},
                                 {'source': 'npm:other', 'skills': []}], 'model': 'keep-me'}
        settings.write_text(json.dumps(original))
        profile = self.home / '.profile'
        profile.write_text('# keep my profile\n')
        result = self.install('--no-pull', '--only', 'pi-bolt,pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(banner, result.stdout)
        self.assertRegex(result.stdout, r'pi-bolt\s+(?:installed|current|updated)')
        self.assertRegex(result.stdout, r'pi\s+(?:installed|current|updated)')
        calls = self.calls()
        self.assertLess(next(i for i, c in enumerate(calls) if c.startswith('pi-bolt-installer')),
                        calls.index(f'pi-bolt install {NEW}'))
        self.assertEqual(self.calls('pi-bolt install'), [f'pi-bolt install {NEW}'])
        self.assertEqual(len(self.calls('curl')), 1)
        original['packages'][0] = NEW
        self.assertEqual(json.loads(settings.read_text()), original)
        self.log.write_text('')
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f'refreshing {self.home / "pkg/kit"}', result.stdout)
        self.assertEqual(self.calls('pi-bolt '), ['pi-bolt --version', 'pi-bolt list',
                                              f'pi-bolt update {NEW}', 'pi-bolt list'])
        self.assertEqual(self.calls('curl'), [])
        self.assertEqual(json.loads(settings.read_text()), original)
        self.assertEqual(profile.read_text(), '# keep my profile\n')
        self.assertFalse(self.calls('systemctl --user try-restart'))

    def test_pi_requires_usable_destination_pi_bolt_without_download_or_path_fallback(self):
        self.fake('pi', LOGGING + 'exit 97\n')
        self.fake('pi-bolt', LOGGING + 'exit 98\n')
        for state in ('missing', 'nonexec', 'wrong-version', 'failed'):
            with self.subTest(state=state):
                self.fake_bolt(PI)
                if state == 'missing':
                    self.bolt.unlink()
                elif state == 'nonexec':
                    self.bolt.chmod(0o644)
                else:
                    self.fake_bolt('#!/bin/sh\necho wrong-tool\n' + ('exit 3\n' if state == 'failed' else ''))
                self.log.write_text('')
                result = self.install('--only', 'pi', '--quiet')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertRegex(result.stdout, r'pi\s+failed')
                self.assertIn('./install.sh --only pi-bolt,pi', result.stdout)
                self.assertIn(str(self.bolt), result.stdout)
                self.assertEqual(self.calls('curl'), [])
                self.assertEqual(self.calls('pi '), [])
                self.assertEqual(self.calls('pi-bolt '), [])
                self.assertFalse((self.home / '.pi/agent/settings.json').exists())
        result = self.install('--full', '--skip', 'pi-bolt')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'pi\s+failed')
        self.assertFalse([call for call in self.calls('curl') if 'download.ladybird.org' not in call])

    def test_pi_package_uses_only_selected_destination_and_never_stock_pi(self):
        self.fake('pi', LOGGING + 'echo "stock Pi must not run" >&2; exit 97\n')
        self.fake('pi-bolt', LOGGING + 'echo "PATH Pi-Bolt must not run" >&2; exit 98\n')
        destination = self.home / 'custom bin'
        for args in ((), ('update',), ('--dry-run',)):
            result = self.install(*args, env={'KIT_BIN_DIR': str(destination)})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(str(destination / 'pi-bolt'), result.stdout)
            self.assertEqual(self.calls('pi '), [])
        self.assertEqual(self.calls('pi-bolt install'), [f'pi-bolt install {NEW}'])
        self.assertEqual(self.calls('pi-bolt update'), [f'pi-bolt update {NEW}'])

    def test_host_plugin_rows_name_the_installed_kit_commit(self):
        state = install_menu.MarketplaceState
        # Claude Code caches each plugin version in a folder named after the commit.
        old, new = self.home / 'cache/kit/1111111111aa', self.home / 'cache/kit/2222222222bb'
        self.assertEqual(install_menu.revision_note(install_menu.payload_revision(state(True, True, paths=[old])),
                                                    state(True, True, paths=[new])), ' at 22222222 (was 11111111)')
        self.assertEqual(install_menu.revision_note('22222222', state(True, True, paths=[new])), ' at 22222222')
        # Codex keeps a Git checkout that moves in place.
        checkout = self.home / 'marketplace'
        subprocess.run(['git', 'init', '-q', str(checkout)], check=True)
        subprocess.run(['git', '-C', str(checkout), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid',
                        'commit', '-q', '--allow-empty', '-m', 'x'], check=True)
        head = subprocess.run(['git', '-C', str(checkout), 'rev-parse', '--short=8', 'HEAD'],
                              capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(install_menu.payload_revision(state(True, True, paths=[checkout])), head)
        # No proof of a commit, or no installed plugin: say nothing rather than guess.
        self.assertEqual(install_menu.revision_note(None, state(True, True, paths=[self.home / 'plain'])), '')
        self.assertIsNone(install_menu.payload_revision(state(True, False, paths=[new])))

    def test_summary_writes_the_home_folder_as_a_tilde(self):
        result = self.install('--only', 'tx')
        summary = result.stdout.split('\nSummary:', 1)[1]
        self.assertIn('  tx        installed ~/.local/bin/tx written', summary)
        self.assertNotIn(str(self.home), summary)
        self.assertIn(str(self.home / '.local/bin/tx'), result.stdout.split('\nSummary:', 1)[0])  # progress keeps it
        verbose = self.install('--only', 'tx', '--verbose').stdout.split('\nSummary:', 1)[1]
        self.assertIn(str(self.home / '.local/bin/tx'), verbose)
        with patch.dict(os.environ, {'HOME': '/home/me'}):
            self.assertEqual(install_menu.home_relative('/home/me/a; /home/me2/b; /data/home/me/c (/home/me)'),
                             '~/a; /home/me2/b; /data/home/me/c (~)')

    def test_help_examples_line_up_in_one_column(self):
        result = subprocess.run(['bash', str(ROOT / 'install.sh'), '--help'], capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [line for line in result.stdout.splitlines() if line.startswith('    install.sh')]
        self.assertGreaterEqual(len(rows), 8, result.stdout)
        # Each description starts after the widest example plus two spaces.
        columns = {re.match(r'    install\.sh(?: \S+)*  +', row).end() for row in rows}
        self.assertEqual(len(columns), 1, rows)
        self.assertTrue(all(len(row) <= 100 for row in rows), rows)

    def test_each_item_closes_with_one_done_line_unless_verbose(self):
        self.installed_package()
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(re.findall(r'(?m)^  Done in \d+\.\ds$', result.stdout)), 1, result.stdout)
        # --verbose times each numbered step of the Pi item: package refresh and settings.
        verbose = self.install('--only', 'pi', '--verbose')
        self.assertEqual(verbose.returncode, 0, verbose.stdout + verbose.stderr)
        self.assertEqual(len(re.findall(r'(?m)^  Done in \d+\.\ds$', verbose.stdout)), 2, verbose.stdout)

    def test_list_rows_wrap_under_the_description_column(self):
        with patch.object(install_menu.shutil, 'get_terminal_size', return_value=os.terminal_size((80, 24))):
            row = install_menu.list_row('orbi', 'available', 'word ' * 30)
        lines = row.splitlines()
        self.assertGreater(len(lines), 1)
        self.assertTrue(lines[0].startswith('  orbi      available    word'))
        self.assertTrue(all(len(line) <= 80 for line in lines), lines)
        self.assertTrue(all(line.startswith(' ' * 25 + 'word') for line in lines[1:]), lines)

    def test_reminder_names_each_changed_host(self):
        self.assertEqual(install_menu.session_reminder(['Pi']),
                         'Start a new Pi session to use this Kit; sessions already open keep the old skills.')
        self.assertEqual(install_menu.session_reminder(['Claude Code', 'Codex', 'Pi']),
                         'Start new Claude Code, Codex and Pi sessions to use this Kit; '
                         'sessions already open keep the old skills.')

    def test_pi_row_leads_with_the_skills_pi_now_has(self):
        package = self.installed_package()
        shipped = len([p for p in (ROOT / 'adapters/skills').iterdir() if (p / 'SKILL.md').is_file()])
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        summary = result.stdout.split('\nSummary:', 1)[1]
        row = next(line for line in summary.splitlines() if line.startswith('  pi '))
        self.assertRegex(row, rf'^  pi\s+(?:current|updated) +{shipped} skills in ~/pkg/kit$')
        # Progress keeps the helper command that refreshed the package.
        self.assertIn(f'(pi-bolt update {NEW})', result.stdout.split('\nSummary:', 1)[0])

    def test_pi_row_names_the_kit_commit_like_the_plugin_rows(self):
        package = self.installed_package()
        git = ['git', '-C', str(package), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid']
        subprocess.run([*git, 'init', '-q'], check=True)
        subprocess.run([*git, 'add', '-A'], check=True)
        subprocess.run([*git, 'commit', '-qm', 'kit'], check=True)
        head = subprocess.run([*git, 'rev-parse', '--short=8', 'HEAD'], check=True,
                              capture_output=True, text=True).stdout.strip()
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        row = next(line for line in result.stdout.split('\nSummary:', 1)[1].splitlines()
                   if line.startswith('  pi '))
        self.assertRegex(row, rf'^  pi\s+(?:installed|current|updated) +\d+ skills at {head} in ~/pkg/kit$')
        self.assertEqual(install_menu.commit_note('b0cbec1a', '6aa2981a'), ' at 6aa2981a (was b0cbec1a)')
        self.assertEqual(install_menu.commit_note('6aa2981a', '6aa2981a'), ' at 6aa2981a')
        self.assertEqual(install_menu.commit_note('6aa2981a', None), '')

    def test_pi_destination_version_probe_is_bounded_and_actionable(self):
        with patch.object(install_menu.subprocess, 'run',
                          side_effect=subprocess.TimeoutExpired('/fake/pi-bolt', 30)) as run:
            with self.assertRaisesRegex(OSError, r'timed out.*--only pi-bolt,pi'):
                install_menu.install_pi_package(install_menu.Output(verbosity=0))
        self.assertEqual(run.call_args.args[0], [str(install_menu.BIN.absolute() / 'pi-bolt'), '--version'])
        self.assertEqual(run.call_args.kwargs['timeout'], 30)
        self.assertEqual(run.call_args.kwargs['stdin'], subprocess.DEVNULL)

    def test_pi_command_timeouts_stop_descendants_and_bound_silent_or_busy_hosts(self):
        marker = self.home / 'orphan-write'
        for script in ('sleep 30', 'exec 1>&- 2>&-; sleep 30',
                       'while :; do printf busy; done',
                       f'(sleep 0.5; touch "{marker}") & wait'):
            with self.subTest(script=script):
                # The outer timeout guards this regression even if the inner bound breaks.
                probe = subprocess.run([sys.executable, '-c',
                    'import json, sys; sys.path.insert(0, sys.argv[1]); import install_menu; '
                    'print(json.dumps(install_menu.run_command(["sh", "-c", sys.argv[2]], '
                    'install_menu.Output(verbosity=0), timeout=0.1)))',
                    str(ROOT / 'scripts'), script], capture_output=True, text=True,
                    env=self.env, timeout=5)
                self.assertEqual(probe.returncode, 0, probe.stdout + probe.stderr)
                self.assertIn('124,', probe.stdout)
                self.assertIn('timed out after 0.1 seconds', probe.stdout)
        time.sleep(0.6)
        self.assertFalse(marker.exists(), 'timed-out installer left a running descendant')

    def test_pi_timeout_failure_names_stage_and_repair(self):
        output = install_menu.Output(verbosity=0)
        with patch.object(install_menu, 'pi_bolt_version', return_value='1.4.0'), \
             patch.object(install_menu, 'pi_package', return_value=None), \
             patch.object(install_menu, 'run_command', return_value=(124, 'command timed out')) as run:
            with self.assertRaisesRegex(OSError, r'package install failed.*timed out.*--only pi'):
                install_menu.install_pi_package(output)
            self.assertEqual(run.call_args.kwargs['timeout'], 600)

    def test_pi_package_failure_does_not_enable_or_claim_success(self):
        self.fake_bolt(PI.replace('  install|update)',
            '  install|update) echo "Git transport denied" >&2; exit 23 ;;\n  unused)'))
        settings = self.home / '.pi/agent/settings.json'
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({'packages': [{'source': NEW, 'skills': []}]}))
        before = settings.read_bytes()
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'pi\s+failed.*Git transport denied')
        self.assertIn('exit 23', result.stdout)
        self.assertIn('--only pi', result.stdout)
        self.assertEqual(settings.read_bytes(), before)
        self.assertNotIn('sessions already open keep the old skills', result.stdout)

    def test_malformed_pi_settings_fail_only_pi(self):
        settings = self.home / '.pi/agent/settings.json'
        settings.parent.mkdir(parents=True)
        malformed = '{"packages": [,]}'
        settings.write_text(malformed)

        result = self.install('--only', 'pi,tx')
        self.assertNotIn('Traceback', result.stdout + result.stderr)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        summary = result.stdout.split('\nSummary:', 1)[1]
        self.assertRegex(summary, r'  pi\s+failed .*cannot read ~/\.pi/agent/settings\.json: Expecting value')  # summary writes home as ~
        self.assertRegex(summary, r'  tx\s+(?:installed|current|updated) ')
        self.assertRegex(summary, r'  services\s+checked .*repair and rerun ./install\.sh --only pi')
        self.assertTrue((self.home / '.local/bin/tx').is_file())
        self.assertEqual(settings.read_text(), malformed)

        settings.write_text(json.dumps({'packages': [NEW]}))
        repaired = self.install('--only', 'pi')
        self.assertEqual(repaired.returncode, 0, repaired.stdout + repaired.stderr)
        self.assertRegex(repaired.stdout, r'  pi\s+(?:installed|current|updated) ')

    def test_missing_pi_bolt_preview_skip_and_menu_do_not_execute_or_write(self):
        self.bolt.unlink()
        report = self.home / 'preview.jsonl'
        for args, stdin, env in (
            (('--no-pull', '--dry-run'), None, {'KIT_INSTALL_REPORT': str(report)}),
            (('--list',), None, {}),
            (('--only', 'pi', '--skip', 'pi'), None, {}),
            (('--menu', '--dry-run'), '\n', {'KIT_INSTALL_UI': 'text'}),
            (('--menu',), 'q\n', {'KIT_INSTALL_UI': 'text'}),
        ):
            with self.subTest(args=args):
                before = sorted(str(p) for p in self.home.rglob('*'))
                result = self.install(*args, stdin=stdin, env=env)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(sorted(str(p) for p in self.home.rglob('*')), before)
                self.assertEqual(self.calls(), [])
                self.assertNotIn('pi.dev', result.stdout)
                if '--dry-run' in args or '--list' in args:
                    self.assertLess(result.stdout.index('Pi-Bolt native'), result.stdout.index('Kit package for Pi'))
                if '--menu' in args:
                    self.assertIn('[x] 1 Pi-Bolt native', result.stdout)
                    self.assertIn('[x] 2 Kit package for Pi', result.stdout)
        self.assertNotIn('pi.dev', (ROOT / 'scripts/install_menu.py').read_text())

    def recording_services(self):
        self.fake('systemctl', LOGGING + r'''
case "$*" in
  *--no-ask-password*) exit 0 ;;
  *list-units*)
    printf '%s\n' 'kit-bolt.service loaded active running Bolt' 'kit-other.service loaded active running Other' 'kit-stopped.service loaded inactive dead Stopped' 'orbi-kit@1.service loaded active running Paused' 'foreign-gateway.service loaded active running Foreign' ;;
  *show*kit-bolt.service*)
    printf 'ExecStart={ path=%s ; argv[]=%s ; }\n' "$FAKE_HOME/.local/bin/pi-bolt" "$FAKE_HOME/.local/bin/pi-bolt"
    printf 'Environment=PI_CODING_AGENT_DIR=%s/.pi/agent\n' "$FAKE_HOME" ;;
  *show*kit-other.service*) echo 'ExecStart={ path=/unrelated/bin/server ; argv[]=/unrelated/bin/server ; }' ;;
esac
''')

    def test_paired_entrypoints_check_every_time_restart_only_changed_consumer(self):
        self.recording_services()
        for command in ((), ('update',)):
            with self.subTest(command=command):
                self.log.write_text('')
                self.bolt.write_text(PI + '# previous release\n')
                first = self.install(*command, '--only', 'pi-bolt')
                second = self.install(*command, '--only', 'pi-bolt')
                self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
                self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
                self.assertEqual(len(self.calls('pi-bolt-installer')), 2)
                self.assertEqual(self.calls('systemctl --user try-restart'),
                                 ['systemctl --user try-restart kit-bolt.service'])
                self.assertRegex(second.stdout, r'\n  \S+ +current +\S')

    def test_skip_orbi_excludes_its_kit_named_units_from_consumer_restarts(self):
        self.recording_services()
        body = (self.bin / 'systemctl').read_text().replace(
            'PI_CODING_AGENT_DIR=%s/.pi/agent\\n', 'PI_CODING_AGENT_DIR=%s/.pi/agent ORBI_CONFIG=/orbi/orbi.toml\\n')
        self.fake('systemctl', body)
        self.bolt.write_text(PI + '# previous release\n')
        result = self.install('--only', 'pi-bolt,orbi', '--skip', 'orbi', '--verbose')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('kit-bolt.service: skipped (Orbi lifecycle is separate)', result.stdout)
        self.assertEqual(self.calls('systemctl --user try-restart'), [])
        self.assertFalse(any('--no-ask-password' in call for call in self.calls('systemctl')))

    def test_tx_without_consumer_and_failed_or_preview_payloads_never_restart(self):
        self.recording_services()
        for args, env, code in ((('--only', 'tx'), {}, 0),
                                (('--only', 'pi-bolt'), {'PI_BOLT_FIXTURE_STAGE': 'install'}, 1),
                                (('--only', 'pi-bolt', '--dry-run'), {}, 0)):
            with self.subTest(args=args, env=env):
                result = self.install(*args, env=env)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'), [])

    def test_unavailable_restarts_are_reported_once_on_darwin(self):
        imports = self.site_imports('imports', "import platform\nplatform.system = lambda: 'Darwin'\n")
        env = {'PYTHONPATH': str(imports)}
        args = ('--no-pull', '--only', 'tx')
        state = self.bolt.parent.with_name('bin.kit-install-restarts.json')

        first = self.install(*args, env=env)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertRegex(first.stdout,
                         r'services\s+checked\s+service restarts unavailable \(requires Linux user systemd\)')
        self.assertFalse(state.exists(), state)

        second = self.install(*args, env=env)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertRegex(second.stdout, r'services\s+checked\s+no restarts needed\n')
        # Only the one selected component counts; the service decision does not.
        self.assertIn('\n1 current, 7 skipped, 0 failed — ', second.stdout)
        self.assertEqual(self.calls('systemctl'), [])

    def test_interrupted_install_restarts_changed_consumer_on_rerun(self):
        self.recording_services()
        uv = (self.bin / 'uv').read_text()
        self.fake('uv', LOGGING + 'kill -INT "$PPID"\n')
        self.bolt.write_text(PI + '# previous release\n')
        args = ('--only', 'pi-bolt,orbi')
        interrupted = self.install(*args)
        self.assertEqual(interrupted.returncode, 130, interrupted.stdout + interrupted.stderr)
        self.assertIn('Installation interrupted; completed steps remain installed.', interrupted.stderr)
        self.assertEqual(self.bolt.read_text(), PI)
        self.assertEqual(self.calls('systemctl --user try-restart'), [])

        self.fake('uv', uv)
        rerun = self.install(*args)
        self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)
        self.assertIn('kit-bolt.service: restarted', rerun.stdout)
        restart = 'systemctl --user try-restart kit-bolt.service'
        self.assertEqual(self.calls('systemctl --user try-restart'), [restart])
        third = self.install(*args)
        self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'), [restart])
        # Orbi's CLI bootstrap must not leave debt for the separate consumer pass.
        self.assertFalse(self.bolt.parent.with_name('bin.kit-install-restarts.json').exists())

    def test_restart_failure_makes_install_fail(self):
        self.recording_services()
        original = (self.bin / 'systemctl').read_text()
        self.fake('systemctl', original + '\nif [[ "$*" == *try-restart* ]]; then exit 17; fi\n')
        self.bolt.write_text(PI + '# previous release\n')
        result = self.install('--only', 'pi-bolt')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('service restart failed: kit-bolt.service', result.stdout)
        self.assertIn('restart failed (exit 17)', result.stdout)
        restart = 'systemctl --user try-restart kit-bolt.service'
        self.assertEqual(self.calls('systemctl --user try-restart'), [restart])

        self.fake('systemctl', original)
        for args in (('--list',), ('--only', 'pi-bolt', '--dry-run'), ('--only', 'tx')):
            skipped = self.install(*args)
            self.assertEqual(skipped.returncode, 0, skipped.stdout + skipped.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'), [restart])
        rerun = self.install('--only', 'pi-bolt')
        self.assertEqual(rerun.returncode, 0, rerun.stdout + rerun.stderr)
        self.assertIn('kit-bolt.service: restarted', rerun.stdout)
        self.assertEqual(self.calls('systemctl --user try-restart'), [restart, restart])
        third = self.install('--only', 'pi-bolt')
        self.assertEqual(third.returncode, 0, third.stdout + third.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'), [restart, restart])

    def test_interrupted_restart_pass_keeps_successful_units_completed(self):
        self.fake('systemctl', LOGGING + r'''
case "$*" in
  *list-units*) printf '%s\n' 'kit-bolt.service loaded active running Bolt' 'kit-other.service loaded active running Other' ;;
  *show*) printf 'ExecStart={ path=%s ; }\n' "$FAKE_HOME/.local/bin/pi-bolt" ;;
  *try-restart*kit-other.service) if [[ -n "$INTERRUPT_RESTART" ]]; then kill -INT "$PPID"; fi ;;
esac
''')
        self.bolt.write_text(PI + '# previous release\n')
        args = ('--only', 'pi-bolt')
        interrupted = self.install(*args, env={'INTERRUPT_RESTART': '1'})
        self.assertEqual(interrupted.returncode, 130, interrupted.stdout + interrupted.stderr)
        bolt = 'systemctl --user try-restart kit-bolt.service'
        other = 'systemctl --user try-restart kit-other.service'
        self.assertEqual(self.calls('systemctl --user try-restart'), [bolt, other])

        for _ in range(2):
            result = self.install(*args)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'), [bolt, other, other])

    def test_retry_keeps_owed_restart_when_unit_references_are_temporarily_unavailable(self):
        self.fake('systemctl', LOGGING + r'''
case "$*" in
  *list-units*) printf '%s\n' 'kit-bolt.service loaded active running Bolt' 'kit-other.service loaded active running Other' ;;
  *show*)
    if [[ "$*" == *kit-other.service* && -n "$FAIL_SHOW" ]]; then exit 1; fi
    printf 'ExecStart={ path=%s ; }\n' "$FAKE_HOME/.local/bin/pi-bolt" ;;
  *try-restart*kit-other.service) if [[ -n "$FAIL_RESTART" ]]; then exit 17; fi ;;
esac
''')
        self.bolt.write_text(PI + '# previous release\n')
        args = ('--only', 'pi-bolt')
        failed = self.install(*args, env={'FAIL_RESTART': '1'})
        self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
        self.assertIn('service restart failed: kit-other.service', failed.stdout)
        bolt = 'systemctl --user try-restart kit-bolt.service'
        other = 'systemctl --user try-restart kit-other.service'
        self.assertEqual(self.calls('systemctl --user try-restart'), [bolt, other])

        held = self.install(*args, env={'FAIL_SHOW': '1'})
        self.assertEqual(held.returncode, 0, held.stdout + held.stderr)
        self.assertIn('kit-other.service: held (unverified executable/config references', held.stdout)
        self.assertEqual(self.calls('systemctl --user try-restart'), [bolt, other])

        recovered = self.install(*args)
        self.assertEqual(recovered.returncode, 0, recovered.stdout + recovered.stderr)
        self.assertIn('kit-other.service: restarted', recovered.stdout)
        unchanged = self.install(*args)
        self.assertEqual(unchanged.returncode, 0, unchanged.stdout + unchanged.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'), [bolt, other, other])

    def test_restart_timeout_does_not_drop_independent_changed_consumer(self):
        path = str(self.bolt)
        observation = {'pi-bolt': {'status': 'installed', 'change': 'changed',
                                  'changed_inputs': [path],
                                  'before': {'inputs': {path: 'old'}},
                                  'after': {'inputs': {path: 'new'}}}}
        listed = subprocess.CompletedProcess([], 0,
            'kit-first.service loaded active running First\n'
            'kit-next.service loaded active running Next\n', '')
        shown = subprocess.CompletedProcess([], 0, f'ExecStart={{ path={path} ; }}\n', '')
        with patch.object(install_menu.platform, 'system', return_value='Linux'), \
                patch.object(install_menu.shutil, 'which', return_value='/bin/systemctl'), \
                patch.object(install_menu.subprocess, 'run', side_effect=[listed, shown, shown]), \
                patch.object(install_menu, 'run_command', side_effect=[
                    subprocess.TimeoutExpired(['systemctl'], 30), (0, '')]) as run:
            with self.assertRaisesRegex(RuntimeError, 'kit-first.service'):
                install_menu.restart_services(install_menu.Output(verbosity=0), observation)
        self.assertEqual([call.args[0][-1] for call in run.call_args_list],
                         ['kit-first.service', 'kit-next.service'])
        with patch.object(install_menu.platform, 'system', return_value='Linux'), \
                patch.object(install_menu.shutil, 'which', return_value='/bin/systemctl'), \
                patch.object(install_menu.subprocess, 'run', side_effect=[
                    listed, subprocess.TimeoutExpired(['systemctl'], 30), shown]), \
                patch.object(install_menu, 'run_command', return_value=(0, '')) as run:
            decision = install_menu.restart_services(install_menu.Output(verbosity=0), observation)
        self.assertIn('kit-first.service: held', decision)
        self.assertIn('inspect systemctl --user show kit-first.service', decision)
        self.assertIn('kit-next.service: restarted', decision)
        self.assertEqual([call.args[0][-1] for call in run.call_args_list], ['kit-next.service'])

    def test_same_version_package_and_settings_repairs_restart_once_then_skip(self):
        self.recording_services()
        package = self.installed_package()
        settings = self.home / '.pi/agent/settings.json'
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({'packages': [{'source': NEW, 'skills': []}]}))
        report = self.home / 'report.jsonl'
        for command in ((), ('update',)):
            with self.subTest(command=command):
                (package / 'adapters/skills/update-kit/SKILL.md').write_text('damaged same-version skill')
                self.log.write_text('')
                first = self.install(*command, '--only', 'pi', env={'KIT_INSTALL_REPORT': str(report)})
                self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
                rows = {r['item']: r for r in map(json.loads, report.read_text().splitlines())}
                self.assertEqual(rows['pi']['change'], 'changed')
                self.assertNotEqual(rows['pi']['evidence']['before']['inputs'][str(package)],
                                    rows['pi']['evidence']['after']['inputs'][str(package)])
                settings.write_text(json.dumps(json.loads(settings.read_text()), indent=4))
                second = self.install(*command, '--only', 'pi', env={'KIT_INSTALL_REPORT': str(report)})
                self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
                self.assertEqual(len(self.calls('pi-bolt update')), 2)
                rows = {r['item']: r for r in map(json.loads, report.read_text().splitlines())}
                self.assertEqual(rows['pi']['change'], 'unchanged')
                self.assertEqual(self.calls('systemctl --user try-restart'),
                                 ['systemctl --user try-restart kit-bolt.service'])

    def test_pending_pi_settings_change_is_not_replayed_for_another_profile(self):
        args = ('--only', 'pi')
        initial = self.install(*args)
        self.assertEqual(initial.returncode, 0, initial.stdout + initial.stderr)
        settings = self.home / '.pi/agent/settings.json'
        other = self.home / 'other-profile'
        other.mkdir()
        (other / 'settings.json').write_text(json.dumps({'packages': [NEW]}))
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({'packages': [{'source': NEW, 'skills': []}]}))
        self.recording_services()
        systemctl = (self.bin / 'systemctl').read_text()
        self.fake('systemctl', systemctl + '\nif [[ "$*" == *try-restart* ]]; then exit 17; fi\n')
        failed = self.install(*args)
        self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
        restart = 'systemctl --user try-restart kit-bolt.service'
        self.assertEqual(self.calls('systemctl --user try-restart'), [restart])

        self.fake('systemctl', systemctl.replace('/.pi/agent', '/other-profile'))
        unrelated = self.install(*args, env={'PI_CODING_AGENT_DIR': str(other)})
        self.assertEqual(unrelated.returncode, 0, unrelated.stdout + unrelated.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'), [restart])

        self.fake('systemctl', systemctl)
        original = self.install(*args)
        self.assertEqual(original.returncode, 0, original.stdout + original.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'), [restart, restart])

    def test_failed_payload_holds_shared_consumer_but_not_independent_success(self):
        self.recording_services()
        self.installed_package()
        self.bolt.write_text(PI + '# previous release\n')
        failed = self.install('--only', 'pi-bolt,pi', env={'FAKE_PI_UPDATE_FAIL': '1'})
        self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'), [])
        self.assertIn('kit-bolt.service: held (incomplete/unverified pi)', failed.stdout)
        self.bolt.write_text(PI + '# previous release\n')
        self.claude_host(mutation='exit 23')
        independent = self.install('--only', 'pi-bolt,claude')
        self.assertEqual(independent.returncode, 1, independent.stdout + independent.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'),
                         ['systemctl --user try-restart kit-bolt.service'])

    def test_failed_pi_package_does_not_hold_a_proven_different_profile(self):
        self.recording_services()
        self.installed_package()
        body = (self.bin / 'systemctl').read_text().replace(
            'PI_CODING_AGENT_DIR=%s/.pi/agent', 'PI_CODING_AGENT_DIR=%s/other-profile')
        self.fake('systemctl', body)
        self.bolt.write_text(PI + '# previous release\n')
        result = self.install('--only', 'pi-bolt,pi', env={'FAKE_PI_UPDATE_FAIL': '1'})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(self.calls('systemctl --user try-restart'),
                         ['systemctl --user try-restart kit-bolt.service'])

    def test_unknown_pi_profile_holds_even_with_a_changed_executable(self):
        self.recording_services()
        package = self.installed_package()
        original = (self.bin / 'systemctl').read_text()
        for replacement in ('', 'OTHER_PI_CODING_AGENT_DIR'):
            with self.subTest(environment=replacement):
                self.log.write_text('')
                body = original.replace('PI_CODING_AGENT_DIR', replacement) if replacement else original.replace(
                    "    printf 'Environment=PI_CODING_AGENT_DIR=%s/.pi/agent\\n' \"$FAKE_HOME\"", ':')
                self.fake('systemctl', body)
                (package / 'adapters/skills/update-kit/SKILL.md').write_text('damaged package')
                self.bolt.write_text(PI + '# previous release\n')
                result = self.install('--only', 'pi-bolt,pi')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.calls('systemctl --user try-restart'), [])
                self.assertIn('kit-bolt.service: held (unverified Pi profile', result.stdout)

    def test_unverified_service_references_hold_with_manual_action(self):
        self.fake('systemctl', LOGGING + r'''
if [[ "$*" == *list-units* ]]; then echo 'kit-unknown.service loaded active running Unknown'; fi
''')
        self.bolt.write_text(PI + '# previous release\n')
        result = self.install('--only', 'pi-bolt')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('kit-unknown.service: held (unverified executable/config references for pi-bolt)', result.stdout)
        self.assertIn('inspect systemctl --user show kit-unknown.service', result.stdout)
        self.assertEqual(self.calls('systemctl --user try-restart'), [])

    def test_symlink_target_repair_is_change_even_when_version_and_bytes_match(self):
        self.recording_services()
        old = self.home / 'old-bolt'
        old.write_text(PI)
        old.chmod(0o755)
        self.bolt.unlink()
        self.bolt.symlink_to(old)
        self.upstream.write_text(self.upstream.read_text().replace(
            'cp "$FAKE_HOME', 'rm -f "$PIBOLT_BIN_DIR/pi-bolt"\ncp "$FAKE_HOME'))
        result = self.install('--only', 'pi-bolt')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(self.bolt.is_symlink())
        self.assertEqual(self.calls('systemctl --user try-restart'),
                         ['systemctl --user try-restart kit-bolt.service'])

    def test_marketplace_payload_repairs_at_same_identity_restart_only_own_consumer(self):
        for host, command in (('claude', ()), ('codex', ('update',))):
            with self.subTest(host=host):
                self.log.write_text('')
                payload = self.home / ('payload-' + host)
                payload.mkdir()
                skill = payload / 'SKILL.md'
                skill.write_text('stale')
                self.fake('systemctl', LOGGING + f'''
if [[ "$*" == *list-units* ]]; then
  echo 'kit-{host}.service loaded active running Host'
  echo 'kit-unrelated.service loaded active running Other'
elif [[ "$*" == *show*kit-{host}.service* ]]; then
  echo 'ExecStart={{ path=/usr/bin/host ; argv[]=/usr/bin/host --plugin {payload} ; }}'
elif [[ "$*" == *show* ]]; then echo 'ExecStart={{ path=/unrelated ; }}'; fi
''')
                mutation = f'printf current > {shlex.quote(str(skill))}'
                if host == 'claude':
                    self.claude_registry(['kit'])
                    self.claude_host([{'id': 'kit@kit', 'scope': 'user', 'enabled': True,
                                       'version': 'same', 'installPath': str(payload)}], mutation=mutation)
                else:
                    registration = {**self.marketplace('kit-marketplace'), 'root': str(payload)}
                    self.codex_registry([registration], {'kit-marketplace': {'available': [], 'installed': [{
                        'pluginId': 'kit@kit-marketplace', 'name': 'kit', 'marketplaceName': 'kit-marketplace',
                        'installed': True, 'enabled': True, 'source': {'source': 'local', 'path': str(payload)},
                        'marketplaceSource': registration['marketplaceSource']}]}}, mutation=mutation)
                first = self.install(*command, '--only', host)
                second = self.install(*command, '--only', host)
                self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
                self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
                self.assertEqual(skill.read_text(), 'current')
                self.assertRegex(second.stdout, r'\n  \S+ +current +\S')
                name = 'Claude Code' if host == 'claude' else 'Codex'
                self.assertIn(f'Start a new {name} session to use this Kit; sessions already open keep the old skills.',
                              first.stdout)
                # Nothing changed, so no new host session is needed.
                self.assertNotIn('sessions already open keep the old skills', second.stdout)
                freshness = ('claude plugin marketplace update' if host == 'claude'
                             else 'codex plugin marketplace upgrade')
                self.assertEqual(len(self.calls(freshness)), 2)
                self.assertEqual(self.calls('systemctl --user try-restart'),
                                 [f'systemctl --user try-restart kit-{host}.service'])

    def test_missing_installed_payload_is_unverified_not_unchanged(self):
        self.recording_services()
        self.claude_registry(['kit'])
        self.claude_host([{'id': 'kit@kit', 'scope': 'user', 'enabled': True, 'version': 'same',
                           'installPath': str(self.home / 'unavailable-payload')}])
        report = self.home / 'report.jsonl'
        result = self.install('--only', 'claude', env={'KIT_INSTALL_REPORT': str(report)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        row = next(r for r in map(json.loads, report.read_text().splitlines()) if r['item'] == 'claude')
        self.assertEqual(row['change'], 'unverified')
        self.assertIn('~/unavailable-payload', result.stdout)  # the summary writes the home folder as ~
        self.assertIn('Inspect named inputs', result.stdout)
        self.assertEqual(self.calls('systemctl --user try-restart'), [])

    def test_partial_marketplace_removal_blocks_shared_changed_consumer(self):
        self.recording_services()
        self.claude_registry(['kit'])
        payload = self.home / 'claude-payload'
        payload.mkdir()
        (payload / 'SKILL.md').write_text('installed')
        self.claude_host([{'id': 'kit@kit', 'scope': 'user', 'enabled': True,
                           'version': 'same', 'installPath': str(payload)}], mutation=f'''
printf '[]' > "$FAKE_HOME/claude-installed.json"
rm -r {shlex.quote(str(payload))}
exit 23
''')
        body = (self.bin / 'systemctl').read_text().replace(
            'argv[]=%s ; }', f'argv[]=%s --plugin {payload}/SKILL.md ; }}')
        self.fake('systemctl', body)
        self.bolt.write_text(PI + '# previous release\n')
        result = self.install('--only', 'pi-bolt,claude')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('kit-bolt.service: held (incomplete/unverified claude)', result.stdout)
        self.assertEqual(self.calls('systemctl --user try-restart'), [])

    def test_unverified_pi_profile_does_not_infer_package_consumer_from_executable(self):
        self.recording_services()
        self.installed_package()
        body = (self.bin / 'systemctl').read_text().replace(
            "    printf 'Environment=PI_CODING_AGENT_DIR=%s/.pi/agent\\n' \"$FAKE_HOME\"", ':')
        self.fake('systemctl', body)
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('kit-bolt.service: held (unverified Pi profile', result.stdout)
        self.assertEqual(self.calls('systemctl --user try-restart'), [])

    def test_every_host_includes_bundled_ponytail_without_a_second_plugin(self):
        result = self.install('--only', 'pi,claude,codex', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.count('bundled Ponytail'), 3)
        self.assertNotIn('DietrichGebert/ponytail', result.stdout)
        self.assertFalse(self.calls('pi-bolt install'))
        self.assertFalse(self.calls('claude plugin install'))
        self.assertFalse(self.calls('codex plugin add'))

    def test_list_marks_missing_hosts(self):
        (self.bin / 'claude').unlink()
        out = self.install('--list').stdout
        for key in ('pi', 'pi-bolt', 'tx', 'codex'):
            self.assertRegex(out, rf'{key}\s+available')
        self.assertRegex(out, r'claude\s+unavailable.*claude not found')
        self.assertNotIn('hermes', out)

    def test_summary_totals_match_component_rows_across_output_modes(self):
        args = ('--only', 'pi-bolt,tx')
        preview = self.install(*args, '--dry-run')
        self.assertIn('\n2 planned, 6 skipped, 0 failed — ', preview.stdout)

        self.bolt.write_text(PI + '# previous release\n')
        first = self.install(*args)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertIn('\n1 installed, 1 updated, 6 skipped, 0 failed — ', first.stdout)
        for flag in ('--quiet', '--verbose'):
            with self.subTest(flag=flag):
                again = self.install(*args, flag)
                self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
                summary = again.stdout.split('\nSummary:', 1)[1]
                self.assertRegex(summary, r'\n  pi-bolt +current ')
                self.assertRegex(summary, r'\n  tx +current ')
                self.assertIn('\n2 current, 6 skipped, 0 failed — ', summary)

        self.bolt.write_text(PI + '# previous release\n')
        failed = self.install(*args, env={'PI_BOLT_FIXTURE_STAGE': 'install'})
        self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
        self.assertIn('\n1 current, 6 skipped, 1 failed — ', failed.stdout)

    def test_summary_recaps_each_item_in_one_short_row(self):
        self.assertEqual(self.install('--only', 'tx').returncode, 0)
        again = self.install('--only', 'tx')
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        summary = again.stdout.split('\nSummary:', 1)[1]
        row = next(line for line in summary.splitlines() if line.startswith('  tx '))
        self.assertRegex(row, r'^  tx +current +~/\.local/bin/tx$')
        self.assertNotIn('completions kept', summary)  # the progress above already said so
        progress = again.stdout.split('\nSummary:', 1)[0]
        self.assertIn('bash, zsh and fish completions kept; kept your existing .tmux.conf and ~/.tmux helpers',
                      progress)
        verbose = self.install('--only', 'tx', '--verbose').stdout.split('\nSummary:', 1)[1]
        self.assertIn('completions kept', verbose)
        self.assertIn('checked; contents unchanged', verbose)

    def ladybird_row(self, result):
        summary = result.stdout.split('\nSummary:', 1)[1]
        return next(line for line in summary.splitlines() if line.startswith('  ladybird '))

    @unittest.skipUnless(install_menu.ladybird_arch(), 'Ladybird ships AppImages for Linux x86-64 and ARM64 only')
    def test_ladybird_installs_lowercase_layout(self):
        links = self.home / '.local/bin'
        release = self.home / '.local/share/kit/ladybird' / LADYBIRD_VERSION
        result = self.install('--only', 'ladybird')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(self.ladybird_row(result), rf'^  ladybird +installed +\S*ladybird: Ladybird {LADYBIRD_VERSION}$')
        self.assertEqual((links / 'ladybird').readlink(), release / 'usr/bin/ladybird')
        self.assertEqual((links / 'ladybird-driver').readlink(), release / 'usr/bin/ladybird-driver')

    @unittest.skipUnless(install_menu.ladybird_arch(), 'Ladybird ships AppImages for Linux x86-64 and ARM64 only')
    def test_ladybird_installs_the_newest_verified_release_and_follows_new_ones(self):
        browser, driver = self.home / '.local/bin/ladybird', self.home / '.local/bin/ladybird-driver'
        store = self.home / '.local/share/kit/ladybird'
        self.ladybird_release(LADYBIRD_VERSION, names=('Ladybird', 'WebDriver'))
        first = self.install('--only', 'ladybird')
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertRegex(self.ladybird_row(first), rf'^  ladybird +installed +\S*ladybird: Ladybird {LADYBIRD_VERSION}$')
        self.assertEqual(os.readlink(browser), str(store / LADYBIRD_VERSION / 'usr/bin/Ladybird'))
        self.assertEqual(os.readlink(driver), str(store / LADYBIRD_VERSION / 'usr/bin/WebDriver'))
        self.assertEqual(self.calls('appimage'), ['appimage --appimage-extract'])

        again = self.install('--only', 'ladybird')
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertRegex(self.ladybird_row(again), r'^  ladybird +current +\S*ladybird: Ladybird [\d.]+$')
        self.assertEqual(len(self.calls('appimage')), 1)  # the index was read; nothing was downloaded
        self.assertEqual(len(self.calls('curl --disable')), 3)

        self.ladybird_release('3.4.6')
        newer = self.install('--only', 'ladybird')
        self.assertEqual(newer.returncode, 0, newer.stdout + newer.stderr)
        self.assertIn(f'Ladybird 3.4.6 (was {LADYBIRD_VERSION})', newer.stdout)
        self.assertEqual(os.readlink(browser), str(store / '3.4.6/usr/bin/ladybird'))
        self.assertEqual(os.readlink(driver), str(store / '3.4.6/usr/bin/ladybird-driver'))
        self.assertEqual(sorted(p.name for p in store.iterdir()), ['3.4.6'])  # only the linked one is kept

    @unittest.skipUnless(install_menu.ladybird_arch(), 'Ladybird ships AppImages for Linux x86-64 and ARM64 only')
    def test_ladybird_repairs_mixed_links_and_prefers_lowercase_layout(self):
        links = self.home / '.local/bin'
        binaries = self.home / '.local/share/kit/ladybird' / LADYBIRD_VERSION / 'usr/bin'
        self.ladybird_release(LADYBIRD_VERSION, names=('ladybird', 'ladybird-driver', 'Ladybird', 'WebDriver'))
        first = self.install('--only', 'ladybird')
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        self.assertEqual((links / 'ladybird').readlink(), binaries / 'ladybird')
        driver = links / 'ladybird-driver'
        driver.unlink()
        driver.symlink_to(binaries / 'WebDriver')

        repaired = self.install('--only', 'ladybird')
        self.assertEqual(repaired.returncode, 0, repaired.stdout + repaired.stderr)
        self.assertEqual(self.calls('appimage'), ['appimage --appimage-extract'] * 2)
        self.assertEqual((links / 'ladybird').readlink(), binaries / 'ladybird')
        self.assertEqual(driver.readlink(), binaries / 'ladybird-driver')

    @unittest.skipUnless(install_menu.ladybird_arch(), 'Ladybird ships AppImages for Linux x86-64 and ARM64 only')
    def test_ladybird_reports_expected_paths_when_appimage_has_no_complete_layout(self):
        self.ladybird_release(LADYBIRD_VERSION, names=('ladybird', 'WebDriver'))
        result = self.install('--only', 'ladybird')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        row = self.ladybird_row(result)
        self.assertRegex(row, r'^  ladybird +failed ')
        for path in ('usr/bin/ladybird', 'usr/bin/ladybird-driver', 'usr/bin/Ladybird', 'usr/bin/WebDriver'):
            self.assertIn(path, row)
        self.assertNotIn('command failed', row)
        self.assertTrue(row.endswith('nothing was replaced'), row)
        self.assertFalse(os.path.lexists(self.home / '.local/bin/ladybird'))
        self.assertFalse(os.path.lexists(self.home / '.local/bin/ladybird-driver'))
        self.assertEqual(list((self.home / '.local/share/kit/ladybird').iterdir()), [])

    @unittest.skipUnless(install_menu.ladybird_arch(), 'Ladybird ships AppImages for Linux x86-64 and ARM64 only')
    def test_ladybird_rejects_a_download_that_does_not_match_the_index(self):
        self.ladybird_release(LADYBIRD_VERSION, sha256='0' * 64)
        result = self.install('--only', 'ladybird')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(self.ladybird_row(result), r'failed .*does not match the size and SHA-256')
        self.assertEqual(self.calls('appimage'), [])  # never run
        self.assertFalse(os.path.lexists(self.home / '.local/bin/ladybird'))
        self.assertEqual([p.name for p in (self.home / '.local/share/kit/ladybird').iterdir()], [])

    @unittest.skipUnless(install_menu.ladybird_arch(), 'Ladybird ships AppImages for Linux x86-64 and ARM64 only')
    def test_malformed_ladybird_downloads_fail_the_release_check(self):
        (self.home / 'ladybird-releases.json').write_text(json.dumps({'format': 1, 'releases': [
            {'version': LADYBIRD_VERSION, 'downloads': 3}]}))

        result = self.install('--only', 'ladybird')
        self.assertNotIn('Traceback', result.stdout + result.stderr)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        row = self.ladybird_row(result)
        self.assertRegex(row, r'failed .*Ladybird release check failed')
        self.assertIn('retry ./install.sh --only ladybird', row)
        self.assertRegex(result.stdout, r'  services\s+checked ')

    @unittest.skipUnless(install_menu.ladybird_arch(), 'Ladybird ships AppImages for Linux x86-64 and ARM64 only')
    def test_ladybird_keeps_the_install_when_the_release_check_fails_and_backs_up_foreign_files(self):
        browser = self.home / '.local/bin/ladybird'
        browser.write_text('#!/bin/sh\necho mine\n')
        self.assertEqual(self.install('--only', 'ladybird').returncode, 0)
        backups = list((self.home / '.local/state/kit/backups').glob('ladybird.bak*'))
        self.assertEqual([p.read_text() for p in backups], ['#!/bin/sh\necho mine\n'])
        installed = os.readlink(browser)
        failed = self.install('--only', 'ladybird', env={'FAKE_LADYBIRD_FAIL': '1'})
        self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
        self.assertIn('Ladybird release check failed', failed.stdout)
        self.assertIn('retry ./install.sh --only ladybird', failed.stdout)
        self.assertEqual(os.readlink(browser), installed)

    def test_orbi_progress_groups_deployments_that_ended_the_same_way(self):
        def row(repo, engine='up_to_date', slots=1):
            return {'repo': repo, 'status': 'started', 'engine_update': engine, 'slots': slots,
                    'steps': [], 'config': f'/srv/{repo}/orbi.toml'}
        receipt = {'status': 'completed', 'deployments': [
            row('o/alpha'), row('o/beta'), row('o/gamma', 'updated'), row('o/delta'), row('o/wide', slots=3)]}
        self.assertEqual(install_menu.orbi_fleet_details(receipt).split('\n  '), [
            'Orbi fleet completed',
            '3 deployments started (up to date), 1 slot each: alpha, beta, delta',
            'gamma  started (updated), 1 slot',
            'wide  started (up to date), 3 slots'])
        verbose = install_menu.orbi_fleet_details(receipt, verbose=True)
        self.assertIn('alpha  started (up to date), 1 slot; /srv/o/alpha/orbi.toml', verbose)

    def test_hermes_is_no_longer_an_item(self):
        for flag in ('--only', '--skip'):
            result = self.install(flag, 'hermes,tx')
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertIn('Kit no longer supports Hermes', result.stderr)
        self.assertFalse((self.home / '.local/bin/tx').exists())

    def test_full_skips_a_stale_optional_host_launcher(self):
        self.fake('claude', f'#!/bin/sh\nexec {self.home}/missing-claude "$@"\n')
        result = self.install('--full')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'claude\s+skipped.*launcher target')
        self.assertIn('codex plugin add kit@kit-marketplace', self.calls('codex'))
        # A long reason wraps under the description column; read the row as one line.
        self.assertRegex(' '.join(self.install('--list').stdout.split()), r'claude unavailable .*launcher target')

    def test_an_explicit_stale_host_fails_without_stopping_other_components(self):
        self.fake('claude', f'#!/bin/sh\nexec {self.home}/missing-claude "$@"\n')
        result = self.install('--only', 'claude,tx')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'claude\s+failed.*launcher target')
        self.assertTrue((self.home / '.local/bin/tx').is_file())

    def test_dynamic_shell_targets_are_left_to_native_host_admission(self):
        self.fake('claude', '#!/bin/sh\nexec "/bin/${KIT_HOST:-sh}" "$@"\n')
        result = self.install('--full', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'claude\s+planned')

    def test_a_working_shell_wrapper_is_available_without_executing_it(self):
        target = self.home / 'real claude'
        marker = self.home / 'executed'
        target.write_text(f'#!/bin/sh\ntouch {marker}\n')
        target.chmod(0o755)
        self.fake('claude', f'#!/bin/sh\nexec "{target}" "$@"\n')
        result = self.install('--full', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'claude\s+planned')
        self.assertFalse(marker.exists())

    def test_orbi_installs_cli_only_and_verifies_version(self):
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('uv'), [ORBI_UV])
        self.assertEqual(self.calls('orbi'), ['orbi --version'])
        self.assertTrue((self.home / '.local/bin/orbi').is_file())
        self.assertIn(ORBI_VERSION, result.stdout)
        self.assertFalse(any('orbi-' in call for call in self.calls('systemctl')))
        self.assertFalse((self.home / 'orbi.toml').exists())

    def test_orbi_full_update_and_selection(self):
        for args in (('--dry-run',), ('update', '--dry-run'), ('--only', 'orbi', '--dry-run')):
            with self.subTest(args=args):
                result = self.install(*args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertRegex(result.stdout, r'orbi\s+planned')
                self.assertIn('uv tool install --force --python 3.14 git+https://github.com/orbi-build/orbi.git@<release commit>',
                              result.stdout)
        self.assertRegex(self.install('--list').stdout, r'orbi\s+available')
        self.assertIn('a fleet already pinned to that release with all', self.install('--only', 'orbi', '--dry-run').stdout)
        self.assertEqual(self.calls('orbi'), [])
        self.assertEqual(self.calls('uv'), [])
        self.assertEqual(self.calls('systemctl'), [])
        result = self.install('--skip', 'orbi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('uv'), [])
        self.assertEqual(self.calls('orbi'), [])

    def test_orbi_missing_git_refuses_pinned_install_without_side_effects(self):
        with patch.object(install_menu, 'HOME', self.home), \
                patch.object(install_menu, 'BIN', self.home / '.local/bin'), \
                patch.object(install_menu.shutil, 'which',
                             side_effect=lambda name: str(self.bin / 'uv') if name == 'uv' else None), \
                patch.object(install_menu, 'run_command') as run:
            with self.assertRaisesRegex(OSError, 'requires git'):
                install_menu.install_orbi(release=(ORBI_TAG, ORBI_HEAD))
        run.assert_not_called()
        self.assertFalse((self.home / '.local/bin/orbi').exists())

    def test_plain_install_holds_orbi_before_mutation_when_system_manager_is_denied(self):
        self.fake('systemctl', LOGGING + '''
case " $* " in
    *' --system '*' list-units '*) echo 'Access denied' >&2; exit 1 ;;
esac
''')
        receipt = self.home / 'install.jsonl'
        result = self.install(env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('system: list-units denied', result.stdout)
        self.assertRegex(result.stdout, r'pi\s+(?:installed|current|updated)')
        self.assertEqual(self.calls('uv'), [])
        self.assertFalse(any(f'--no-ask-password {verb} ' in call for call in self.calls('systemctl')
                             for verb in ('stop', 'disable', 'cancel', 'start', 'enable')))
        row = next(row for row in map(json.loads, receipt.read_text().splitlines()) if row['item'] == 'orbi')
        self.assertEqual(row['orbi_fleet']['status'], 'held')

    def orbi_fleet_fixture(self, extra_deployments=(), worker_type='oneshot'):
        receipt = self.home / 'install.jsonl'
        states = {'--system': {}, '--user': {}}
        head = 'a' * 40
        old = 'b' * 40
        bootstrap = self.home / '.local/bin/orbi'
        bootstrap.write_text(LOGGING + f'''
case "$1" in
  --version) echo orbi 1.2.3 ;;
  sync-engine-source) echo {head} > "$(dirname "$3")/head"
    touch "$(dirname "$3")/sync-attempted"
    if [[ "$3" == "$INTERRUPT_INSTALLER" ]]; then kill -TERM "$PPID"; fi
    test "$3" != "$FAIL_SYNC" ;;
  check) if [[ "$3" == "$FAIL_RELEASE_CHECK" ]] &&
            [[ "$PYTHONPATH" != "$(dirname "$3")/src" || -e "$(dirname "$3")/sync-attempted" ]]; then
      exit 1  # the newest release has a prerequisite the host does not meet
    fi
    test "$3" != "$FAIL_PREFLIGHT" &&
    {{ test "$3" != "$FAIL_CHECK" || test ! -e "$(dirname "$3")/sync-attempted"; }} ;;
  *) exit 99 ;;
esac
''')
        bootstrap.chmod(0o755)
        deployments = [('--system', 'working', 'working', head, 1), ('--user', 'paused', 'paused', old, 1)]
        deployments.extend(('--user', directory, repo, old, slots) for directory, repo, slots in extra_deployments)
        for manager, slug, repo, previous, slots in deployments:
            deploy = self.home / slug
            deploy.mkdir(exist_ok=True)
            (deploy / '.git').mkdir(exist_ok=True)
            config = deploy / 'orbi.toml'
            config.write_text(f'source_repos = ["example/{repo}"]\nengine_source_track = "sha:{previous}"\n'
                              + (f'max_concurrency = {slots}\n' if slots != 1 else ''))
            (deploy / 'head').write_text(previous)
            (deploy / 'sync-attempted').unlink(missing_ok=True)
            (deploy / 'units').mkdir(exist_ok=True)
            for kind, slot, active in (('service', 'worker', slug == 'working'),
                                       ('service', 'extra', slug == 'working'),
                                       ('service', 'queued', False),
                                       ('timer', 'worker', slug == 'working'), ('timer', 'queued', False)):
                if slug not in ('working', 'paused') and slot != 'worker':
                    continue
                name = f'{slug}-{slot}.{kind}'
                fragment = deploy / 'units' / name
                unit = f'{slug}-{slot}.service' if kind == 'timer' else ''
                fragment.write_text((f'[Service]\nWorkingDirectory={deploy}\nExecStart={bootstrap} --config {config}\n'
                                     if kind == 'service' else f'[Timer]\nUnit={unit}\n[Install]\nWantedBy=timers.target\n'))
                fragment.chmod(0o644)
                states[manager][name] = dict(Id=name, Names=name, LoadState='loaded', FragmentPath=str(fragment),
                    NeedDaemonReload='no', WorkingDirectory=str(deploy) if kind == 'service' else '',
                    ActiveState='active' if active else 'inactive', SubState='waiting' if unit and active else 'dead',
                    User=str(os.getuid()) if manager == '--system' else '',
                    DynamicUser='no', ExecStart=f'{{ path={bootstrap} ; argv[]={bootstrap} --config {config} ; }}' if not unit else '',
                    Unit=unit, Triggers=unit, TriggeredBy=f'{slug}-{slot}.timer' if slot in {'worker', 'queued'} and kind == 'service' else '',
                    UnitFileState=('enabled' if active else 'disabled') if unit else 'static',
                    Type='' if kind == 'timer' else worker_type if slot == 'worker' else 'simple', Result='success',
                    ExecMainStatus='0', ExecMainStartTimestampMonotonic='1', ConditionResult='yes',
                    CanStart='yes', CanStop='yes', KillMode='control-group', SendSIGKILL='yes')
        worker = states['--system']['working-worker.service']
        hook = "/usr/bin/timeout 90s /usr/bin/flock {{ORBI_REPO_DIR}}/.orbi/base-sync.lock -c 'orbi sync-engine-source'"
        (self.home / 'working/native-template').write_text('ExecStartPre=' + hook + '\n')
        hook = hook.replace('{{ORBI_REPO_DIR}}', str(self.home / 'working'))
        fragment = Path(worker['FragmentPath'])
        fragment.write_text(fragment.read_text() + 'ExecStartPre=' + hook + '\n')
        worker['ExecStartPre'] = '{ path=/usr/bin/timeout ; argv[]=' + hook + ' ; }'
        states['--system']['working-alias.service'] = worker
        state = self.home / 'fleet.json'
        state.write_text(json.dumps(states))
        self.fake('git', LOGGING + f'''
if [[ $1 == ls-remote ]]; then
    printf '{old}\\trefs/tags/v1.2.2\\n{old}\\trefs/tags/v1.2.3\\n{head}\\trefs/tags/v1.2.3^{{}}\\n{old}\\trefs/tags/v9.0.0-rc.1\\n'
    exit 0
fi
if [[ $1 == clone ]]; then
    [[ " $* " == *" --branch v1.2.3 https://github.com/orbi-build/orbi "* ]] || exit 96
    mkdir -p "${{@: -1}}/src" && echo {head} > "${{@: -1}}/head"
    exit 0
fi
if [[ $1 == rev-parse && $2 == --local-env-vars ]]; then
    printf 'GIT_DIR\\nGIT_WORK_TREE\\nGIT_INDEX_FILE\\n'
    exit 0
fi
[[ $1 == -C ]] || exit 98
case $3 in
    rev-parse)
        if [[ $4 == --show-toplevel ]]; then
            if [[ $2 == "$FAKE_PARENT_REPO" ]]; then dirname "$2"; else echo "$2"; fi
        elif [[ $4 == --path-format=absolute && $5 == --git-common-dir ]]; then
            if [[ $2 == "$FAKE_SHARED_REPO" ]]; then echo "$2/../working/.git"; else echo "$2/.git"; fi
        else
            cat "$2/head"
        fi ;;
    status) ;;
    show) [[ $4 == HEAD:systemd/orbi@.service ]] && cat "$2/native-template" ;;
    config) [[ $4 == --get && $5 == remote.origin.url ]] && echo "https://github.com/example/${{2##*/}}" ;;
    remote) echo https://github.com/orbi-build/orbi ;;
    *) exit 97 ;;
esac
''')
        self.fake('systemctl', '''#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
with open(os.environ['FAKE_LOG'], 'a') as log:
    log.write('systemctl ' + ' '.join(args) + '\\n')
if '--no-ask-password' in args:
    args.remove('--no-ask-password')
elif len(args) < 2 or args[0] != '--user' or 'kit-*.service' in args:
    sys.exit(0)  # ordinary Kit consumer restarts are a different path
if any(a.startswith('--machine=') for a in args):
    sys.exit('Access denied')
path = pathlib.Path(os.environ['FAKE_HOME']) / 'fleet.json'
state = json.loads(path.read_text())
manager, verb, *args = args
units = state[manager]
if verb in ('list-units', 'list-unit-files'):
    if verb == 'list-units':
        assert {'--plain', '--no-legend', '--full'} <= set(args)
    pattern = next((arg.removesuffix('*') for arg in args if arg.endswith('@*')), '')
    for n, u in units.items():
        if not n.startswith(pattern):
            continue
        if verb == 'list-unit-files':
            print(n, u.get('UnitFileState', 'static'), '-')
        elif '@.' not in n:
            print(n, 'loaded', u['ActiveState'], 'running', 'An example unit description')
elif verb == 'list-jobs':
    if 'working-queued.service' in units and not (path.parent / 'cancelled').exists():
        print('42 working-queued.service start waiting')
elif verb == 'cancel':
    assert args == ['42']
    (path.parent / 'cancelled').touch()
elif verb == 'show':
    if args == ['-p', 'UnitPath', '--value']:
        print(path.parent / ('.unknown-config' if os.environ.get('UNKNOWN_UNIT_PATH') else '.config') / 'systemd/user')
    elif '--value' in args:
        prop = args[args.index('-p') + 1]
        for name in (arg for arg in args if arg.endswith(('.timer', '.service'))):
            print(units.get(name, {}).get(prop, 'inactive' if prop == 'ActiveState' else ''))
    elif '-pId' in args:
        for prop in (arg[2:] for arg in args if arg.startswith('-p')):
            print(prop + '=' + units[args[-1]].get(prop, ''))
    else:
        for k, v in units[args[-1]].items():
            print(f'{k}={v}')
elif verb == 'is-enabled':
    enabled = units[args[-1]]['UnitFileState']
    print(enabled)
    sys.exit(int(enabled == 'disabled'))
elif verb == 'daemon-reload':
    for unit in units.values():
        unit['NeedDaemonReload'] = 'no'
    path.write_text(json.dumps(state))
elif verb in ('disable', 'stop', 'start', 'enable'):
    unit = units[args[-1]]
    if ((verb == 'enable' and os.environ.get('FAIL_START') == args[-1]) or
            (verb == 'stop' and os.environ.get('FAIL_STOP') == args[-1])):
        sys.exit(1)
    if verb in ('stop', 'start'):
        exits = verb == 'start' and args[-1] == os.environ.get('FAKE_START_EXITS')
        unit['ActiveState'] = 'inactive' if verb == 'stop' or exits or unit.get('Type') == 'oneshot' else 'active'
        if exits:
            unit['ExecMainStatus'] = '0'
        if args[-1].endswith('.timer'):
            unit['SubState'] = ('dead' if verb == 'stop' else
                                'elapsed' if os.environ.get('ELAPSED_TIMER') == args[-1] else 'waiting')
    if verb == 'start':
        unit['ExecMainStartTimestampMonotonic'] = '2'
    if verb in ('enable', 'disable'):
        if verb == 'disable' and '--no-reload' in args and unit['UnitFileState'] == 'enabled':
            for loaded in units.values():
                loaded['NeedDaemonReload'] = 'yes'
        unit['UnitFileState'] = 'enabled' if verb == 'enable' else 'disabled'
        if verb == 'enable' and os.environ.get('CHANGE_WORKER_ON_ENABLE') == args[-1]:
            units[unit['Unit']]['ExecStart'] = '{ path=/bin/false ; argv[]=/bin/false ; }'
        if verb == 'enable' and args[-1] == 'paused-worker.timer' and 'TRIGGERS_ON_ENABLE' in os.environ:
            units[unit['Unit']]['TriggeredBy'] = os.environ['TRIGGERS_ON_ENABLE']
    if verb == 'disable' and '--now' in args:
        unit.update(ActiveState='inactive', SubState='dead')
    path.write_text(json.dumps(state))
else:
    sys.exit(99)
''')
        self.fake('pkcheck', LOGGING)
        unrelated = self.home / 'orbi-lookalike.service'
        unrelated.write_text('[Service]\nExecStart=/bin/true\n')
        states['--user'][unrelated.name] = dict(Id=unrelated.name, LoadState='loaded',
                                               FragmentPath=str(unrelated), ActiveState='active')
        state.write_text(json.dumps(states))
        return receipt, state, head

    def unreadable_root_fixture(self, *, extra_account=False):
        uid = 0 if os.getuid() else 65533
        home = self.home / 'private-root-home'
        self.fake('getent', LOGGING + f'echo "root:x:{uid}:{uid}:Root:{home}:/bin/sh"\n'
                  + (f'echo "backup:x:65532:65532:Backup:{home}:/bin/sh"\n' if extra_account else ''))
        imports = self.site_imports('imports', f'''
import os
from pathlib import Path
original_iterdir = Path.iterdir

def iterdir(path):
    if path == Path('/run/user'):
        return iter([path / '{uid}'] if os.environ.get('FAKE_ROOT_ACTIVE') else [])
    if path == Path('/var/lib/systemd/linger'):
        return iter([path / 'operator'])
    if path.is_relative_to({str(home)!r}):
        raise PermissionError(13, 'private definition error', str(path))
    return original_iterdir(path)

Path.iterdir = iterdir
''')
        return {'PYTHONPATH': str(imports)}

    def test_plain_install_updates_and_restarts_the_verified_fleet(self):
        cache = ROOT / 'skills/orbi/scripts/__pycache__'

        def bytecode_snapshot():
            return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
                    for p in cache.glob('*.pyc')}

        receipt, state, head = self.orbi_fleet_fixture()
        vendor = self.home / '.config/systemd/user/vendor-shell@.service'
        vendor.parent.mkdir(parents=True)
        vendor.write_text('[Service]\nExecStart=/usr/bin/tmux unbind-key -a; \\\n  new-session\n')
        states = json.loads(state.read_text())
        states['--user'][vendor.name] = {'UnitFileState': 'static'}
        state.write_text(json.dumps(states))
        worker = Path(states['--system']['working-extra.service']['FragmentPath'])
        worker.write_text(worker.read_text().replace(' --config ', ' \\\n  --config '))
        before_bytecode = bytecode_snapshot()
        result = self.install(env={'KIT_INSTALL_REPORT': str(receipt), **self.unreadable_root_fixture()})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        summary = result.stdout.split('Summary:', 1)[1]
        self.assertEqual('not checked: root (home unreadable' in summary, not DEFAULT_ROOT == '', summary)
        self.assertEqual('system account' in summary, False, summary)
        fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'completed')
        self.assertEqual(fleet['not_checked'], ['root'])
        for private in ('private-root-home', 'private definition error', 'PermissionError'):
            self.assertNotIn(private, result.stdout + result.stderr + receipt.read_text())
        self.assertNotIn('--machine=root@.host', '\n'.join(self.calls('systemctl')))
        rows = fleet['deployments']
        self.assertEqual([(r['status'], r['engine_update']) for r in rows],
                         [('started', 'updated'), ('started', 'up_to_date')])
        self.assertEqual([r['step'] for r in rows[0]['steps'] if r['step'].startswith('verify_')],
                         ['verify_scheduling', 'verify_scheduling'])
        self.assertEqual([r['step'] for r in rows[1]['steps'] if r['step'].startswith('verify_')],
                         ['verify_service_start', 'verify_service_start', 'verify_scheduling', 'verify_scheduling'])
        calls = self.calls()
        mutations = [line for line in calls if (line.startswith('orbi sync-engine-source') or
                     line.startswith('orbi check') or ('--no-ask-password' in line and
                     any(f' {verb} ' in line for verb in ('disable', 'stop', 'cancel', 'enable', 'start'))))]
        verbs = [line.split()[line.split().index('--no-ask-password') + 1] if line.startswith('systemctl')
                 else line.split()[1] for line in mutations]
        self.assertEqual(verbs, ['check', 'check', 'disable', 'stop', 'cancel', 'stop', 'stop', 'stop',
                                 'sync-engine-source', 'check', 'enable', 'start', 'enable', 'start',
                                 'sync-engine-source', 'check', 'start', 'start', 'enable', 'start', 'enable', 'start'])
        self.assertNotIn('orbi-lookalike', '\n'.join(mutations))
        self.assertNotIn('working-alias', '\n'.join(mutations))
        self.assertFalse(any(' start working-queued.service' in line for line in mutations))
        self.assertIn('systemctl --system --no-ask-password start working-worker.service', mutations)
        self.assertTrue(all(f'"sha:{head}"' in (self.home / d / 'orbi.toml').read_text()
                            for d in ('paused', 'working')))
        self.assertEqual(json.loads(state.read_text())['--user']['paused-worker.timer']['ActiveState'], 'active')
        self.assertEqual(self.calls('uv'), [])
        self.assertEqual(bytecode_snapshot(), before_bytecode, f'Bytecode changed in {cache}')

    def test_fleet_refresh_verifies_a_simple_timer_worker_that_exits_at_once(self):
        # Installed workers are Type=simple; a tick with no work ends with exit status 0.
        receipt, state, _ = self.orbi_fleet_fixture(worker_type='simple')
        worker = 'working-worker.service'
        result = self.install(env={'KIT_INSTALL_REPORT': str(receipt), 'FAKE_START_EXITS': worker})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'completed')
        started = [step['status'] for row in fleet['deployments'] for step in row['steps']
                   if step['step'] == 'verify_service_start' and step['unit'] == f'system:{worker}']
        self.assertEqual(started, ['ok'])
        observed = json.loads(state.read_text())['--system'][worker]
        self.assertEqual((observed['Type'], observed['ActiveState'], observed['ExecMainStatus']),
                         ('simple', 'inactive', '0'))

    def test_a_release_that_changes_execstartpre_names_the_update_repair(self):
        receipt, _, _ = self.orbi_fleet_fixture()
        env = {'KIT_INSTALL_REPORT': str(receipt)}
        first = self.install(env=env)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'completed')
        template = self.home / 'working/native-template'
        repair = '/orbi update --config ' + shlex.quote(str(self.home / 'working/orbi.toml'))
        for change, new_template in (('modified hook', template.read_text().replace('timeout 90s', 'timeout 120s')),
                                     ('removed hook', '[Service]\nType=oneshot\n')):
            with self.subTest(change=change):
                template.write_text(new_template)
                receipt.unlink()
                result = self.install(env=env)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
                self.assertEqual(fleet['status'], 'held')
                self.assertIn('ExecStartPre differs from the pinned engine template', fleet['error']['message'])
                self.assertIn(repair, fleet['error'].get('fix', ''))
                self.assertIn(repair, result.stdout)

    def test_a_foreign_execstartpre_still_holds(self):
        receipt, state, _ = self.orbi_fleet_fixture()
        states = json.loads(state.read_text())
        worker = states['--system']['working-worker.service']
        fragment = Path(worker['FragmentPath'])
        text = fragment.read_text()
        hook = f'/usr/bin/true {self.home / "working/orbi"}'  # Naming the checkout does not make this a native hook.
        fragment.write_text(text[:text.index('ExecStartPre=')] + f'ExecStartPre={hook}\n')
        worker['ExecStartPre'] = '{ path=/usr/bin/true ; argv[]=' + hook + ' ; }'
        states['--system']['working-alias.service'] = worker
        state.write_text(json.dumps(states))
        result = self.install(env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'held')
        self.assertIn('ExecStartPre differs from the pinned engine template', fleet['error']['message'])
        self.assertFalse(any(f'--no-ask-password {verb} ' in call for call in self.calls('systemctl')
                             for verb in ('stop', 'disable', 'cancel', 'start', 'enable')))

    def test_refresh_never_schedules_a_slot_above_max_concurrency(self):
        receipt, state, head = self.orbi_fleet_fixture()
        states = json.loads(state.read_text())
        # Everything else is current. The stale timer must still be disabled,
        # not ignored by the current-fleet shortcut or restored after refresh.
        paused = self.home / 'paused'
        (paused / 'head').write_text(head)
        (paused / 'orbi.toml').write_text('source_repos = ["example/paused"]\n'
                                         f'engine_source_track = "sha:{head}"\nmax_concurrency = 1\n')
        for units in states.values():
            for name, unit in units.items():
                if name.endswith('.timer'):
                    unit.update(ActiveState='active', SubState='waiting', UnitFileState='enabled')
        user = states['--user']
        timer, service = 'paused-worker@2.timer', 'paused-worker@2.service'
        for kind, name in (('timer', timer), ('service', service)):
            unit = user[f'paused-worker.{kind}']
            fragment = paused / 'units' / name
            contents = Path(unit['FragmentPath']).read_text()
            fragment.write_text(contents.replace('Unit=paused-worker.service', f'Unit={service}'))
            fragment.chmod(0o644)
            user[name] = dict(unit, Id=name, Names=name, FragmentPath=str(fragment))
        user[timer].update(Unit=service, Triggers=service, ActiveState='inactive', SubState='dead')
        user[service].update(TriggeredBy=timer, ActiveState='failed', Result='exit-code')
        state.write_text(json.dumps(states))
        result = self.install('update', '--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'completed')
        calls = self.calls('systemctl')
        surplus_actions = [line for line in calls if line.endswith(f' {timer}')
                           and any(f' {verb} ' in line for verb in ('disable', 'enable', 'start'))]
        self.assertEqual(surplus_actions, [f'systemctl --user --no-ask-password disable {timer}'])
        self.assertIn('systemctl --user --no-ask-password start paused-worker.timer', calls)

    def test_refresh_leaves_a_deployment_the_owner_stopped_stopped(self):
        self.check_refresh_keeps_schedule_off('stop')

    def test_refresh_keeps_paused_deployment_off_after_stopping_finishing_worker(self):
        self.check_refresh_keeps_schedule_off('pause')

    def check_refresh_keeps_schedule_off(self, action):
        extra = [('outdated', 'outdated', 1)] if action == 'pause' else []
        receipt, state, _ = self.orbi_fleet_fixture(extra)
        paused = self.home / 'paused'
        config_path = paused / 'orbi.toml'
        config = config_path.read_text() + 'unit_name = "paused"\n'
        config_path.write_text(config)
        states = json.loads(state.read_text())
        user = states['--user']
        timer, service = 'orbi-paused@1.timer', 'orbi-paused@1.service'
        for kind, name in (('timer', timer), ('service', service)):
            unit = user.pop(f'paused-worker.{kind}')
            fragment = Path(unit['FragmentPath']).rename(paused / 'units' / name)
            fragment.write_text(fragment.read_text().replace('paused-worker.service', service)
                                .replace(f' --config {config_path}', ''))
            unit.update(Id=name, Names=name, FragmentPath=str(fragment))
            user[name] = unit
        bootstrap = self.home / '.local/bin/orbi'
        user[service].update(ExecStart=f'{{ path={bootstrap} ; argv[]={bootstrap} ; }}',
                             Environment=f'ORBI_CONFIG={config_path}', TriggeredBy=timer)
        fragment = Path(user[service]['FragmentPath'])
        fragment.write_text(fragment.read_text() + f'Environment="ORBI_CONFIG={config_path}"\n')
        user[timer].update(Unit=service, Triggers=service, UnitFileState='enabled', ActiveState='active',
                           SubState='waiting')
        if action == 'pause':
            user[service].update(ActiveState='active', SubState='running', Type='simple')
        state.write_text(json.dumps(states))
        result = subprocess.run([sys.executable, '-B', str(ROOT / 'skills/orbi/scripts/orbi_control.py'),
                                 action, '--json', '--config', str(config_path)],
                                env=self.env, cwd=paused, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        doc = json.loads(result.stdout)
        self.assertEqual(doc['status'], 'paused' if action == 'pause' else 'stopped')
        if action == 'pause':
            self.assertEqual(doc['finishing_services'], [service])
        result = self.install(env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'completed')
        rows = {Path(r['config']).parent.name: r for r in fleet['deployments']}
        self.assertEqual((rows['paused']['status'], rows['paused']['engine_update']), ('kept_stopped', 'not_applied'))
        self.assertEqual(rows['working']['status'], 'started')
        # Each row carries the deploy_home the refresh resolved, so the installer need not re-read it.
        self.assertTrue(all(Path(row['deploy_home']).is_absolute() for row in rows.values()), rows)
        self.assertEqual((self.home / 'paused/orbi.toml').read_text(), config)  # no new pin
        calls = self.calls('systemctl')
        reload = 'systemctl --user daemon-reload'
        self.assertEqual([c for c in calls if ' daemon-reload' in c], [reload])
        timer_disabled = calls.index(f'systemctl --user disable --now --no-reload {timer}')
        timer_read = calls.index(f'systemctl --user show -p ActiveState --value {timer}', timer_disabled)
        self.assertLess(timer_read, calls.index(reload))
        self.assertFalse([c for c in calls if any(f' {verb} {timer}' in c for verb in ('enable', 'start'))])
        after = json.loads(state.read_text())['--user'][timer]
        self.assertEqual((after['UnitFileState'], after['ActiveState'], after['NeedDaemonReload']),
                         ('disabled', 'inactive', 'no'))
        if action == 'pause':
            self.assertEqual(rows['outdated']['engine_update'], 'updated')
            self.assertIn(f'systemctl --user --no-ask-password stop {service}', calls)
        self.assertIn('stopped by /orbi stop or /orbi pause (left stopped)', result.stdout)
        self.assertIn('/orbi resume', result.stdout)
        self.assertIn('To start a stopped deployment again, run /orbi start in its repository.', result.stdout)

    def test_orbi_fleet_retains_stopped_deployment_after_checkout_rename(self):
        receipt, _, _ = self.orbi_fleet_fixture()
        checkout = self.home / 'repos/working'
        checkout.mkdir(parents=True)
        old = self.home / 'paused/orbi.toml'
        current = self.home / 'working/orbi.toml'
        base = current.read_text()
        old.write_text(old.read_text() + f'repo_dir = "{checkout}"\n')
        original = old.read_bytes()
        stop = old.parent / 'lifecycle.log'
        stop.write_text(json.dumps(dict(timestamp='2026-01-01', user='owner', action='stop',
                                        argv=['stop'], result='stopped')) + '\n')
        # A stopped deployment alone cannot vouch for a mismatched repository.
        held = self.install('--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(held.returncode, 1)
        self.assertIn('not exactly example/working', held.stdout)
        current.write_text(base + f'repo_dir = "{checkout}"\n')
        result = self.install('--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt),
                                                    'FAIL_RELEASE_CHECK': str(old)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('stopped by /orbi stop', result.stdout)
        self.assertEqual(old.read_bytes(), original)
        self.assertFalse(any(' start paused-' in call for call in self.calls('systemctl')))

    def test_rerun_on_a_current_fleet_leaves_it_running(self):
        receipt, state, head = self.orbi_fleet_fixture()
        first = self.install(env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        log = Path(self.env['FAKE_LOG'])
        log.write_text('')
        receipt.unlink()
        result = self.install(env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'completed')
        self.assertEqual([(r['status'], r['engine_update'], r['steps']) for r in fleet['deployments']],
                         [('current', 'up_to_date', [])] * 2)
        calls = self.calls()
        # No check, sync or unit change: running workers keep their issues.
        self.assertFalse([line for line in calls if line.startswith(('orbi check', 'orbi sync-engine-source'))])
        self.assertFalse([line for line in calls if '--no-ask-password' in line and
                          any(f' {verb} ' in line for verb in ('disable', 'stop', 'cancel', 'enable', 'start'))])
        summary = result.stdout.split('Summary:', 1)[1]
        self.assertIn('Orbi fleet completed: 2 already current (left running)', summary)
        self.assertIn('2 deployments already current (left running), 1 slot each: paused, working', result.stdout)

    def writable_orbi_templates(self, *, elsewhere=False, foreign_name=False):
        receipt, state, _ = self.orbi_fleet_fixture()
        config = self.home / 'paused/orbi.toml'
        with config.open('a') as stream:
            stream.write('unit_name = "paused"\n')
        states = json.loads(state.read_text())
        user = states['--user']
        for name in list(user):
            if name.startswith('paused-') and not name.startswith('paused-worker.'):
                del user[name]
        directory = self.home / ('paused/units' if elsewhere else '.config/systemd/user')
        directory.mkdir(parents=True, exist_ok=True)
        paths = []
        for kind, mode in (('service', 0o664), ('timer', 0o666)):
            unit = user.pop(f'paused-worker.{kind}')
            name = f'orbi-paused@1.{kind}'
            path = Path(unit['FragmentPath']).rename(
                directory / f'orbi-{"other" if foreign_name else "paused"}@.{kind}')
            paths.append(path)
            if kind == 'timer':
                path.write_text(path.read_text().replace('paused-worker.service', 'orbi-paused@1.service'))
            path.chmod(mode)
            unit.update(Id=name, Names=name, FragmentPath=str(path))
            for prop in ('Unit', 'Triggers', 'TriggeredBy'):
                unit[prop] = unit[prop].replace('paused-worker.', 'orbi-paused@1.')
            user[name] = unit
        state.write_text(json.dumps(states))
        return receipt, paths

    def test_orbi_fleet_repairs_and_reports_owned_writable_fragments_on_update(self):
        receipt, paths = self.writable_orbi_templates()
        contents = [path.read_bytes() for path in paths]
        result = self.install('update', '--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt)}, umask=0o002)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        fleet = next(row['orbi_fleet'] for row in map(json.loads, receipt.read_text().splitlines())
                     if row['item'] == 'orbi')
        for deployment in ('paused', 'working'):
            marker = self.home / deployment / 'sync-attempted'
            self.assertEqual(marker.stat().st_mode & 0o777, 0o644)
        self.assertEqual(fleet['status'], 'completed')
        self.assertCountEqual(fleet['repaired_unit_fragments'], list(map(str, paths)))
        for path, content in zip(paths, contents):
            self.assertIn(str(path), result.stdout)
            self.assertEqual(path.stat().st_mode & 0o777, 0o644)
            self.assertEqual(path.read_bytes(), content)

    def local_orbi_timer(self, filename='orbi-paused@1.timer', *, extra_trigger=False):
        receipt, (service, template) = self.writable_orbi_templates()
        service.chmod(0o644)
        template.chmod(0o644)
        timer = template.with_name(filename)
        timer.write_text(template.read_text().replace('[Timer]', '[Timer]\nOnCalendar=*-*-* *:00/2')
                         .replace('@1.service', '@%i.service'))
        timer.chmod(0o664)
        state = self.home / 'fleet.json'
        states = json.loads(state.read_text())
        unit = states['--user']['orbi-paused@1.timer']
        unit['FragmentPath'] = str(timer)
        if extra_trigger:
            unit['Triggers'] += ' other.service'
        state.write_text(json.dumps(states))
        return receipt, timer

    def test_orbi_fleet_repairs_only_the_bound_timer_instance_and_preserves_schedule(self):
        receipt, timer = self.local_orbi_timer()
        contents = timer.read_bytes()
        for expected in ([str(timer)], []):
            receipt.unlink(missing_ok=True)
            result = self.install('--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt)}, umask=0o002)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            fleet = next(row['orbi_fleet'] for row in map(json.loads, receipt.read_text().splitlines())
                         if row['item'] == 'orbi')
            self.assertEqual(fleet.get('repaired_unit_fragments', []), expected)
            self.assertEqual(timer.stat().st_mode & 0o777, 0o644)
            self.assertEqual(timer.read_bytes(), contents)

    def test_orbi_fleet_holds_writable_timer_instance_with_ambiguous_binding(self):
        for options in ({'filename': 'orbi-paused@2.timer'}, {'extra_trigger': True}):
            with self.subTest(**options):
                receipt, timer = self.local_orbi_timer(**options)
                result = self.install('--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt)})
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f'{timer}: mode 664 is group-writable', result.stdout)
                self.assertEqual(timer.stat().st_mode & 0o777, 0o664)
                self.assertEqual(self.calls('orbi'), [])

    def test_orbi_fleet_preserves_the_permission_repair_receipt_on_a_later_hold(self):
        receipt, (service, timer) = self.writable_orbi_templates()
        # A chmod would also change the mode of the file outside the unit directory.
        outside = self.home / 'unrelated.timer'
        os.link(timer, outside)
        result = self.install('update', '--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f'{timer}: mode 666 is group- and other-writable', result.stdout)
        self.assertIn('Replace the multiply linked fragment', result.stdout)
        self.assertIn(f'chmod g-w,o-w {timer}', result.stdout)
        fleet = next(row['orbi_fleet'] for row in map(json.loads, receipt.read_text().splitlines())
                     if row['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'held')
        self.assertEqual(fleet['repaired_unit_fragments'], [str(service)])
        self.assertEqual(service.stat().st_mode & 0o777, 0o644)
        for path in (timer, outside):
            self.assertEqual(path.stat().st_mode & 0o777, 0o666)
        self.assertEqual(self.calls('orbi'), [])

    def test_orbi_fleet_holds_writable_fragments_it_does_not_own(self):
        for scenario in ('wrong-owner', 'outside-unit-directory', 'wrong-unit-name'):
            with self.subTest(scenario=scenario):
                receipt, (path, timer) = self.writable_orbi_templates(
                    elsewhere=scenario == 'outside-unit-directory', foreign_name=scenario == 'wrong-unit-name')
                env = {'KIT_INSTALL_REPORT': str(receipt)}
                if scenario == 'wrong-owner':
                    # Exercise the real installer without requiring chown privileges.
                    imports = self.site_imports('foreign-owner-imports', f'''
import os
from pathlib import Path
original_stat = Path.stat

def stat(path, *args, **kwargs):
    info = original_stat(path, *args, **kwargs)
    if str(path) == {str(path)!r}:
        fields = list(info)
        fields[4] = 65533 if os.getuid() != 65533 else 65532
        return os.stat_result(fields)
    return info

Path.stat = stat
''')
                    env['PYTHONPATH'] = str(imports)
                result = self.install('update', '--only', 'orbi', env=env)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('Orbi fleet held: unit fragment ownership is unverified', result.stdout)
                self.assertIn('mode 664 is group-writable', result.stdout)
                self.assertIn(f'chmod g-w {path}', result.stdout)
                fleet = next(row['orbi_fleet'] for row in map(json.loads, receipt.read_text().splitlines())
                             if row['item'] == 'orbi')
                self.assertEqual(shlex.split(fleet['error']['fix'].split('then run: ', 1)[1]),
                                 ['chmod', 'g-w', str(path)])
                self.assertFalse(fleet.get('repaired_unit_fragments'))
                self.assertEqual(path.stat().st_mode & 0o777, 0o664)
                self.assertEqual(timer.stat().st_mode & 0o777, 0o666)
                self.assertEqual(self.calls('orbi'), [])
                path.unlink()
                timer.unlink()

    def test_orbi_full_install_prints_four_short_rows_and_only_counts_in_summary(self):
        self.orbi_fleet_fixture(extra_deployments=(('checkout-a', 'mobile-app', 3), ('checkout-b', 'web-app', 2)))
        # Exercise every stage from a copied checkout.
        source = self.home / 'suite-source'
        (source / 'scripts').mkdir(parents=True)
        for relative in ('install.sh', 'scripts/install_menu.py'):
            shutil.copy2(ROOT / relative, source / relative)
        for relative in ('skills', 'adapters', 'tmux', '.claude-plugin', '.codex-plugin', '.agents'):
            (source / relative).symlink_to(ROOT / relative)
        env = {**self.env, **self.unreadable_root_fixture(extra_account=True)}
        result = subprocess.run(['bash', str(source / 'install.sh')], env=env, cwd=self.project,
                                capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        progress, summary = result.stdout.split('\nSummary:', 1)
        _, heading, stage = progress.partition('\n[7/7] Orbi host deployment refresh / CLI bootstrap\n')
        self.assertTrue(heading, progress)
        self.assertEqual([line.split() for line in stage.splitlines() if ' started (' in line], [
            ['mobile-app', 'started', '(updated),', '3', 'slots'],
            ['web-app', 'started', '(updated),', '2', 'slots'],
            ['paused', 'started', '(updated),', '1', 'slot'],
            ['working', 'started', '(up', 'to', 'date),', '1', 'slot'],
        ])
        # Each deployment whose release is applied is named once, in order, while the fleet updates.
        updating = re.findall(r'(?m)^  updating (\S+) to (v\S+) \((\d+)/(\d+)\)$', stage)
        self.assertEqual(len({tag for _, tag, _, _ in updating}), 1, stage)  # one release for the fleet
        updating = [(name, n, total) for name, _, n, total in updating]
        self.assertEqual([n for _, n, _ in updating], [str(i) for i in range(1, len(updating) + 1)], stage)
        self.assertEqual({total for _, _, total in updating}, {'4'}, stage)
        self.assertEqual(sorted(name for name, _, _ in updating), ['mobile-app', 'paused', 'web-app', 'working'])
        self.assertNotIn('orbi.toml', stage)
        self.assertNotIn('completed:', stage)
        self.assertNotIn('verify_scheduling', stage)
        self.assertNotIn('not checked:', stage)
        self.assertNotIn('started (', summary)
        self.assertNotIn('orbi.toml', summary)
        self.assertNotIn('verify_scheduling', summary)
        self.assertRegex(summary, r'(?m)^  orbi\s+(?:installed|current|updated)\s+Orbi fleet completed: 4 started, 3 updated, 1 up to date; '
                         r'not checked: backup' + re.escape(DEFAULT_ROOT) + r' \(home unreadable, no running manager, no linger\).*$')

    def test_orbi_explicit_verbose_prints_steps_only_before_summary(self):
        self.orbi_fleet_fixture()
        result = self.install('--only', 'orbi', '--verbose')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        progress, summary = result.stdout.split('\nSummary:', 1)
        self.assertIn('[1/1] Orbi host deployment refresh', progress)
        self.assertRegex(progress, r'paused\s+started \(updated\), 1 slot')
        self.assertIn(f'{self.home}/paused/orbi.toml', progress)
        self.assertIn('completed: set_release_track, sync_engine_source', progress)
        self.assertIn('verify_scheduling user:paused-worker.timer', progress)
        self.assertNotIn('verify_scheduling', summary)
        self.assertNotIn('orbi.toml', summary)

    def test_plain_install_holds_for_an_unreadable_live_account(self):
        receipt, state, _ = self.orbi_fleet_fixture()
        original = state.read_bytes()
        result = self.install(env={'KIT_INSTALL_REPORT': str(receipt), 'FAKE_ROOT_ACTIVE': '1',
                                   **self.unreadable_root_fixture()})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        progress, summary = result.stdout.split('\nSummary:', 1)
        self.assertIn('FAILED: Orbi fleet held: user:root: cannot verify installed definitions (PermissionError)',
                      progress)
        self.assertIn('./install.sh --skip orbi', progress)
        self.assertRegex(summary, r'(?m)^  orbi\s+failed\s+Orbi fleet held$')
        self.assertNotIn('not checked:', result.stdout)
        self.assertNotIn('private definition error', result.stdout + result.stderr + receipt.read_text())
        self.assertNotIn('private-root-home', result.stdout + result.stderr + receipt.read_text())
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi'), [])

    def test_orbi_summary_counts_running_system_accounts_only_when_verbose(self):
        receipt = {'status': 'no_deployments', 'not_checked': ['alice', 'backup', 'sddm'],
                   'not_checked_system': ['backup', 'sddm'], 'not_checked_running': ['sddm']}
        reason = '(home unreadable, no running manager, no linger)'
        self.assertEqual(install_menu.orbi_fleet_summary(receipt),
                         f'No installed Orbi deployment verified; CLI only; not checked: alice {reason}')
        self.assertEqual(install_menu.orbi_fleet_summary(receipt, verbose=True),
                         'No installed Orbi deployment verified; CLI only; not checked: alice, 1 system account '
                         f'{reason}, 1 running system account (home or manager inaccessible, no login shell)')
        only_greeter = {'status': 'no_deployments', 'not_checked': ['sddm'],
                        'not_checked_system': ['sddm'], 'not_checked_running': ['sddm']}
        self.assertNotIn('not checked', install_menu.orbi_fleet_summary(only_greeter))

    def test_orbi_cli_only_summary_discloses_unchecked_accounts(self):
        fixture = self.unreadable_root_fixture()
        result = self.install('--only', 'orbi', '--verbose', env=fixture)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        summary = result.stdout.split('Summary:', 1)[1]
        self.assertIn(f'not checked: {ROOT_ACCOUNT} (home unreadable, no running manager, no linger)', summary)
        if DEFAULT_ROOT == '':
            quiet = self.install('--only', 'orbi', '--quiet', env=fixture)
            quiet_summary = quiet.stdout.split('Summary:', 1)[1]
            self.assertNotIn('not checked:', quiet_summary)
            self.assertNotIn('No installed Orbi deployment verified', quiet_summary)
            self.assertIn('CLI only, no deployment configured or started', quiet_summary)
        self.assertIn('CLI only, no deployment configured or started', summary)

    def test_orbi_holds_the_whole_fleet_for_an_inaccessible_other_local_account(self):
        receipt, state, _ = self.orbi_fleet_fixture()
        original = state.read_bytes()
        other = self.home / 'other-home'
        directory = other / '.config/systemd/user'
        directory.mkdir(parents=True)
        (directory / 'delivery.service').write_text(
            '[Service]\nExecStart=/bin/orbi --config /home/other/config.toml\n')
        uid = 65533 if os.getuid() != 65533 else 65532
        self.fake('getent', LOGGING + f'echo "other:x:{uid}:{uid}:Other:{other}:/bin/sh"\n')
        result = self.install('--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('user:other: list-units denied', result.stdout)
        self.assertEqual(self.calls('orbi'), [])
        self.assertEqual(state.read_bytes(), original)
        self.assertFalse(any(f'--no-ask-password {verb} ' in call for call in self.calls('systemctl')
                             for verb in ('stop', 'disable', 'cancel', 'start', 'enable')))

    def test_orbi_holds_before_downtime_if_the_current_deployment_fails_check(self):
        _, state, _ = self.orbi_fleet_fixture()
        original = state.read_bytes()
        config = str(self.home / 'working/orbi.toml')
        result = self.install('--only', 'orbi', env={'FAIL_PREFLIGHT': config})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        progress, summary = result.stdout.split('\nSummary:', 1)
        self.assertIn(config + ' preflight_release: orbi check failed', progress)
        self.assertIn('./install.sh --skip orbi', progress)
        self.assertRegex(summary, r'orbi\s+failed\s+Orbi fleet held: 1 untouched, 1 failed')
        self.assertNotIn('preflight_release', summary)
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi sync-engine-source'), [])
        self.assertFalse(any(f'--no-ask-password {verb} ' in call for call in self.calls('systemctl')
                             for verb in ('stop', 'disable', 'cancel', 'start', 'enable')))

    def test_orbi_holds_before_downtime_if_the_newest_release_fails_check(self):
        # A release can raise a host prerequisite (for example the minimum gh).
        # Check the release engine before stopping anything, not only after sync.
        _, state, _ = self.orbi_fleet_fixture()
        original = state.read_bytes()
        config = str(self.home / 'working/orbi.toml')
        result = self.install('--only', 'orbi', env={'FAIL_RELEASE_CHECK': config})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        progress, summary = result.stdout.split('\nSummary:', 1)
        self.assertIn(config + ' preflight_release: orbi check failed', progress)
        self.assertIn('v1.2.3', progress)
        self.assertRegex(summary, r'orbi\s+failed\s+Orbi fleet held: 1 untouched, 1 failed')
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi sync-engine-source'), [])
        self.assertFalse(any(f'--no-ask-password {verb} ' in call for call in self.calls('systemctl')
                             for verb in ('stop', 'disable', 'cancel', 'start', 'enable')))

    def test_orbi_hold_counts_untouched_deployments_instead_of_repeating_recovery(self):
        self.orbi_fleet_fixture(extra_deployments=(('checkout-a', 'mobile-app', 1), ('checkout-b', 'web-app', 1)))
        config = str(self.home / 'working/orbi.toml')
        result = self.install('--only', 'orbi', env={'FAIL_PREFLIGHT': config})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        progress = result.stdout.split('\nSummary:', 1)[0]
        self.assertIn('3 other deployments were not touched (left as they were; --verbose lists them)', progress)
        self.assertEqual(progress.count('before deliberate repair'), 1)
        for slug in ('checkout-a', 'checkout-b', 'paused'):
            self.assertNotIn(str(self.home / slug / 'orbi.toml'), progress)
        verbose = self.install('--only', 'orbi', '--verbose', env={'FAIL_PREFLIGHT': config})
        for slug in ('checkout-a', 'checkout-b', 'paused'):
            self.assertIn(str(self.home / slug / 'orbi.toml'), verbose.stdout)

    def test_orbi_resumes_a_deployment_an_interrupted_refresh_left_on_the_release_tag(self):
        # An older release tag is resumable too: a newer release may have
        # appeared since the failed refresh. A hand-set non-tag track still holds.
        for track, code in (('tag:v1.2.2', 0), ('tag:v1.2.3', 0), ('branch:main', 1),
                            ('tag:main', 1), ('tag:v9.0.0', 1), ('tag:v1.2.1', 1)):
            with self.subTest(track=track):
                _, state, head = self.orbi_fleet_fixture()
                (self.home / 'cancelled').unlink(missing_ok=True)
                original_state = state.read_bytes()
                config = self.home / 'paused/orbi.toml'
                stranded = config.read_text().replace(
                    'engine_source_track = "sha:' + 'b' * 40 + '"', f'engine_source_track = "{track}"')
                config.write_text(stranded)
                result = self.install('--only', 'orbi')
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                if code:
                    self.assertIn('current engine is not pinned to its exact checkout commit', result.stdout)
                    self.assertEqual(config.read_text(), stranded)
                    self.assertEqual(state.read_bytes(), original_state)
                    if track == 'tag:v1.2.1':  # The previously applied tag may no longer be advertised.
                        self.assertIn(f'/orbi update --config {config}', result.stdout)
                else:
                    self.assertIn(f'engine_source_track = "sha:{head}"', config.read_text())
                    timer = json.loads(state.read_text())['--user']['paused-worker.timer']
                    self.assertEqual((timer['UnitFileState'], timer['ActiveState']), ('enabled', 'active'))

    def test_orbi_hold_for_a_pending_daemon_reload_names_the_command(self):
        _, state, _ = self.orbi_fleet_fixture()
        states = json.loads(state.read_text())
        unit = next(name for name in states['--user'] if name.endswith('.timer'))
        fragment = Path(states['--user'][unit]['FragmentPath'])
        fragment.write_text(fragment.read_text().replace('[Timer]\n', '[Timer]\nOnBootSec=15min\n'))
        states['--user'][unit]['NeedDaemonReload'] = 'yes'
        state.write_text(json.dumps(states))
        original = state.read_bytes()
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f'user:{unit}: unit files changed on disk since systemd last loaded them '
                      '(NeedDaemonReload=yes)', result.stdout)
        self.assertIn('When no other session is editing Orbi units, run systemctl --user daemon-reload, '
                      'then rerun ./install.sh --only orbi', result.stdout)
        self.assertIn('No deployment was stopped.', result.stdout)
        self.assertEqual(state.read_bytes(), original)
        self.assertFalse(any(f'--no-ask-password {verb} ' in call for call in self.calls('systemctl')
                             for verb in ('stop', 'disable', 'cancel', 'start', 'enable', 'daemon-reload')))

    def test_orbi_repairs_a_group_writable_cli_instead_of_holding(self):
        receipt, _, _ = self.orbi_fleet_fixture()
        bootstrap = self.home / '.local/bin/orbi'
        bootstrap.chmod(0o775)  # what uv writes under a 002 umask
        result = self.install('--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(bootstrap.stat().st_mode & 0o777, 0o755)
        fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'completed')
        self.assertIn(str(bootstrap), fleet['repaired_unit_fragments'])

    def test_orbi_holds_before_downtime_for_unverified_user_enablement_path(self):
        _, state, _ = self.orbi_fleet_fixture()
        original = state.read_bytes()
        result = self.install('--only', 'orbi', env={'UNKNOWN_UNIT_PATH': '1'})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('user: cannot verify enablement directory', result.stdout)
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi sync-engine-source'), [])
        self.assertFalse(any(f'--no-ask-password {verb} ' in call for call in self.calls('systemctl')
                             for verb in ('stop', 'disable', 'cancel', 'start', 'enable')))

    def test_orbi_holds_before_downtime_if_pin_rewrite_would_change_a_table(self):
        _, state, _ = self.orbi_fleet_fixture()
        config = self.home / 'working/orbi.toml'
        text = config.read_text().replace('"sha:' + 'a' * 40 + '"', "'sha:" + 'a' * 40 + "'")
        text += '\n[unrelated]\nengine_source_track = "main"\n'
        config.write_text(text)
        original = state.read_bytes()
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f'{config}: engine_source_track is not writable at the top level', result.stdout)
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(config.read_text(), text)
        self.assertEqual(self.calls('orbi sync-engine-source'), [])

    def test_an_ignored_config_names_the_deployment_that_serves_its_repository(self):
        stale = self.project / 'orbi.toml'
        stale.write_text('source_repos = ["Example/Kit"]\n')
        receipt = {'deployments': [{'repo': 'example/kit', 'config': '/data/orbi-kit/orbi.toml'}]}
        self.assertEqual(install_menu.ignored_config_reason(str(stale), receipt),
                         'a stale copy: the kit deployment uses /data/orbi-kit/orbi.toml')
        draft = self.project / 'draft.toml'
        draft.write_text('source_repos = ["OWNER/PILOT-REPO"]\n')
        self.assertEqual(install_menu.ignored_config_reason(str(draft), receipt),
                         "an unedited copy of Orbi's example config; fill it in or delete it")
        other = self.project / 'other.toml'
        other.write_text('source_repos = ["example/other"]\n')
        self.assertEqual(install_menu.ignored_config_reason(str(other), receipt),
                         'no installed Orbi service uses it')
        self.assertEqual(install_menu.ignored_config_reason(str(self.project / 'missing.toml'), receipt),
                         'no installed Orbi service uses it')

    def test_orbi_ignores_an_unbound_orbi_toml_in_the_working_directory(self):
        draft = self.project / 'orbi.toml'
        draft.write_text('source_repos = ["OWNER/PILOT-REPO"]\nrepo_dir = "."\n')
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("ignored ~/project/orbi.toml (an unedited copy of Orbi's example config; "
                      'fill it in or delete it)', result.stdout)
        self.assertIn('CLI only, no deployment configured or started', result.stdout)
        self.assertEqual(self.calls('uv'), [ORBI_UV])
        self.assertEqual(draft.read_text(), 'source_repos = ["OWNER/PILOT-REPO"]\nrepo_dir = "."\n')

    def test_orbi_names_unchecked_people_and_counts_system_accounts_when_verbose(self):
        fixture = self.unreadable_root_fixture(extra_account=True)
        result = self.install('--only', 'orbi', '--quiet', env=fixture)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        summary = result.stdout.split('Summary:', 1)[1]
        self.assertIn(f'not checked: backup{DEFAULT_ROOT} (home unreadable', summary)
        verbose = self.install('--only', 'orbi', '--verbose', env=fixture)
        self.assertEqual(verbose.returncode, 0, verbose.stdout + verbose.stderr)
        self.assertIn(f'not checked: backup, {ROOT_ACCOUNT} (home unreadable', verbose.stdout.split('Summary:', 1)[1])

    def test_orbi_holds_for_configured_deployment_without_a_verified_unit(self):
        config = self.home / '.local/share/orphan/orbi.toml'
        config.parent.mkdir(parents=True)
        config.write_text('source_repos = ["example/orphan"]\n')
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f'{config}: configured deployment has no verified service binding', result.stdout)
        self.assertEqual(self.calls('orbi'), [])
        self.assertEqual(self.calls('uv'), [])

    def test_orbi_scheduling_failure_prints_steps_before_summary_even_in_quiet_mode(self):
        receipt, _, _ = self.orbi_fleet_fixture()
        result = self.install('--only', 'orbi', '--quiet', env={
            'KIT_INSTALL_REPORT': str(receipt), 'ELAPSED_TIMER': 'working-worker.timer',
        })
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(fleet['status'], 'incomplete')
        paused, working = fleet['deployments']
        self.assertEqual((paused['status'], working['status']), ('started', 'failed'))
        self.assertEqual(working['failed_step'], 'verify_scheduling')
        self.assertTrue(any(s['step'] == 'verify_service_start' for s in working['steps']))
        progress, summary = result.stdout.split('\nSummary:', 1)
        self.assertIn('system:working-worker.timer verify_scheduling: '
                      'system:working-worker.timer: timer not confirmed enabled and scheduling', progress)
        self.assertIn(working['config'], progress)
        self.assertRegex(progress, r'(?m)^  paused  started \(updated\), 1 slot$')
        self.assertNotIn(paused['config'], progress)
        self.assertIn('completed: disable_trigger system:working-worker.timer', progress)
        self.assertIn('start_trigger_requested system:working-worker.timer', progress)
        self.assertIn('No rollback attempted', progress)
        self.assertIn('./install.sh --only orbi to re-evaluate the fleet', progress)
        self.assertRegex(summary, r'orbi\s+failed\s+Orbi fleet incomplete: 1 started, 1 failed')
        self.assertNotIn('verify_scheduling', summary)
        self.assertNotIn('completed:', summary)

    def test_orbi_restores_a_paused_standalone_persistent_worker(self):
        _, state, _ = self.orbi_fleet_fixture()
        states = json.loads(state.read_text())
        worker = states['--user']['paused-extra.service']
        worker['UnitFileState'] = 'disabled'
        states['--user'] = {'paused-extra.service': worker}
        state.write_text(json.dumps(states))
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('systemctl --user --no-ask-password start paused-extra.service', self.calls())
        self.assertNotIn('systemctl --user --no-ask-password start paused-worker.service', self.calls())

    def test_orbi_holds_before_downtime_for_a_parent_git_checkout(self):
        _, state, _ = self.orbi_fleet_fixture()
        original = state.read_bytes()
        result = self.install('--only', 'orbi', env={'FAKE_PARENT_REPO': str(self.home / 'paused')})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('engine directory is not its own Git checkout root', result.stdout)
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi sync-engine-source'), [])

    def test_orbi_holds_before_downtime_for_shared_git_storage(self):
        _, state, _ = self.orbi_fleet_fixture()
        original = state.read_bytes()
        result = self.install('--only', 'orbi', env={'FAKE_SHARED_REPO': str(self.home / 'paused')})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('Git state is not contained in the engine checkout', result.stdout)
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi sync-engine-source'), [])

    def test_orbi_holds_before_downtime_for_nonworker_orbi_commands(self):
        _, state, _ = self.orbi_fleet_fixture()
        states = json.loads(state.read_text())
        service = states['--system']['working-extra.service']
        service['ExecStart'] = service['ExecStart'].replace(' --config ', ' setup --config ')
        fragment = Path(service['FragmentPath'])
        fragment.write_text(fragment.read_text().replace(' --config ', ' setup --config '))
        state.write_text(json.dumps(states))
        original = state.read_bytes()
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('working-extra.service: effective worker/exporter command is unverified', result.stdout)
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi sync-engine-source'), [])

    def add_insights_units(self, slug='working', manager='--system', command='insights', service_type='oneshot',
                           timer_active=True):
        """Orbi 0.7.87's weekly `orbi insights` oneshot and its timer, as the engine renders them."""
        state = self.home / 'fleet.json'
        states = json.loads(state.read_text())
        deploy, bootstrap = self.home / slug, self.home / '.local/bin/orbi'
        config = deploy / 'orbi.toml'
        service, timer = f'{slug}-insights@1.service', f'{slug}-insights@1.timer'
        fragment = deploy / 'units' / service
        fragment.write_text(f'[Service]\nType={service_type}\nWorkingDirectory={deploy}\n'
                            f'Environment="ORBI_CONFIG={config}"\nExecStart={bootstrap} {command}\n')
        timer_fragment = deploy / 'units' / timer
        timer_fragment.write_text(f'[Timer]\nUnit={service}\n[Install]\nWantedBy=timers.target\n')
        for path in (fragment, timer_fragment):
            path.chmod(0o644)
        base = dict(LoadState='loaded', NeedDaemonReload='no', DynamicUser='no', Result='success',
                    ExecMainStatus='0', ExecMainStartTimestampMonotonic='1', ConditionResult='yes',
                    CanStart='yes', CanStop='yes', KillMode='control-group', SendSIGKILL='yes',
                    User=str(os.getuid()) if manager == '--system' else '')
        states[manager][service] = dict(base, Id=service, Names=service, FragmentPath=str(fragment),
            WorkingDirectory=str(deploy), ActiveState='inactive', SubState='dead', Type=service_type,
            Environment=f'ORBI_CONFIG={config}',
            ExecStart=f'{{ path={bootstrap} ; argv[]={bootstrap} {command} ; }}',
            Unit='', Triggers='', TriggeredBy=timer, UnitFileState='static')
        states[manager][timer] = dict(base, Id=timer, Names=timer, FragmentPath=str(timer_fragment),
            WorkingDirectory='', ActiveState='active' if timer_active else 'inactive',
            SubState='waiting' if timer_active else 'dead', Type='', ExecStart='', Unit=service,
            Triggers=service, TriggeredBy='', UnitFileState='enabled' if timer_active else 'disabled')
        state.write_text(json.dumps(states))
        return service, timer

    def test_orbi_updates_a_deployment_with_the_engine_insights_timer(self):
        self.orbi_fleet_fixture()
        _, timer = self.add_insights_units()
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn('command is unverified', result.stdout)
        calls = self.calls()
        self.assertIn(f'systemctl --system --no-ask-password stop {timer}', calls)
        self.assertIn(f'systemctl --system --no-ask-password start {timer}', calls)

    def test_orbi_still_holds_for_other_orbi_subcommands_or_a_non_oneshot_insights_unit(self):
        for command, service_type in (('setup', 'oneshot'), ('insights --dry-run', 'oneshot'),
                                      ('insights', 'simple')):
            with self.subTest(command=command, service_type=service_type):
                self.orbi_fleet_fixture()
                service, _ = self.add_insights_units(command=command, service_type=service_type)
                original = (self.home / 'fleet.json').read_bytes()
                result = self.install('--only', 'orbi')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f'{service}: effective worker/exporter command is unverified', result.stdout)
                self.assertEqual((self.home / 'fleet.json').read_bytes(), original)

    def test_orbi_holds_for_an_unparsable_candidate_without_leaking_its_contents(self):
        receipt, state, _ = self.orbi_fleet_fixture()
        original = state.read_bytes()
        service = json.loads(original)['--system']['working-extra.service']
        fragment = Path(service['FragmentPath'])
        private = 'private-unit-definition-value'
        fragment.write_text(fragment.read_text().replace(' --config ', f' \\\n  --config "{private} '))
        result = self.install('--only', 'orbi', env={'KIT_INSTALL_REPORT': str(receipt)})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        message = 'system:working-extra.service: unit definition is unparsable'
        self.assertIn(f'Orbi fleet held: {message}', result.stdout)
        row = next(r for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
        self.assertEqual(row['orbi_fleet']['status'], 'held')
        self.assertEqual(row['orbi_fleet']['error']['message'], message)
        for hidden in (private, str(fragment), 'No closing quotation', 'No escaped character', 'ValueError'):
            self.assertNotIn(hidden, result.stdout + result.stderr + receipt.read_text())
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi'), [])

    def test_orbi_holds_before_downtime_for_a_continued_privileged_command(self):
        _, state, _ = self.orbi_fleet_fixture()
        original = state.read_bytes()
        service = json.loads(original)['--system']['working-extra.service']
        fragment = Path(service['FragmentPath'])
        fragment.write_text(fragment.read_text().replace('ExecStart=', 'ExecStart=\\\n  +'))
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('working-extra.service: effective worker/exporter command is unverified', result.stdout)
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi'), [])

    def test_orbi_holds_when_effective_worker_and_fragment_name_different_configs(self):
        _, state, _ = self.orbi_fleet_fixture()
        states = json.loads(state.read_text())
        service = states['--system']['working-extra.service']
        service['ExecStart'] = service['ExecStart'].replace('/working/orbi.toml', '/paused/orbi.toml')
        state.write_text(json.dumps(states))
        original = state.read_bytes()
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('working-extra.service: effective worker config disagrees with its unit fragment', result.stdout)
        self.assertEqual(state.read_bytes(), original)
        self.assertEqual(self.calls('orbi sync-engine-source'), [])

    def test_orbi_holds_before_downtime_for_unverified_start_hooks(self):
        _, state, _ = self.orbi_fleet_fixture()
        states = json.loads(state.read_text())
        service = states['--system']['working-extra.service']
        hook = '/usr/bin/systemctl start other.service'
        fragment = Path(service['FragmentPath'])
        definition = fragment.read_text()
        for prop, failure in (('ExecStartPre', 'ExecStartPre differs from the pinned engine template'),
                              ('ExecStartPost', 'unverified config environment or lifecycle hooks')):
            with self.subTest(prop=prop):
                fragment.write_text(f'{definition}{prop}={hook}\n')
                service[prop] = '{ path=/usr/bin/systemctl ; argv[]=' + hook + ' ; }'
                state.write_text(json.dumps(states))
                original = state.read_bytes()
                result = self.install('--only', 'orbi')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(f'working-extra.service: {failure}', result.stdout)
                self.assertEqual(state.read_bytes(), original)
                self.assertEqual(self.calls('orbi sync-engine-source'), [])
                del service[prop]

    def test_orbi_fleet_accepts_only_verified_timer_links_that_appear_on_enable(self):
        for links in ('paused-worker.timer', 'paused-worker.timer paused-queued.timer'):
            with self.subTest(links=links):
                _, state, _ = self.orbi_fleet_fixture()
                self.log.write_text('')
                units = json.loads(state.read_text())
                units['--user']['paused-worker.service']['TriggeredBy'] = ''
                state.write_text(json.dumps(units))
                result = self.install('--only', 'orbi', env={'TRIGGERS_ON_ENABLE': links})
                allowed = links == 'paused-worker.timer'
                self.assertEqual(result.returncode, 0 if allowed else 1, result.stdout + result.stderr)
                self.assertEqual(any(' start paused-worker.timer' in call for call in self.calls('systemctl')), allowed)
                if not allowed:
                    self.assertIn('unit identity or scheduler changed', result.stdout)

    def test_orbi_fleet_rechecks_worker_after_timer_enable(self):
        receipt, _, _ = self.orbi_fleet_fixture()
        result = self.install('update', '--only', 'orbi', env={
            'KIT_INSTALL_REPORT': str(receipt), 'CHANGE_WORKER_ON_ENABLE': 'paused-worker.timer'})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('unit identity or scheduler changed', result.stdout)
        self.assertFalse(any(' start paused-worker.timer' in call for call in self.calls('systemctl')))

    def test_orbi_partial_failures_keep_bound_receipts(self):
        for phase, failed_step in (('stop', 'stop_service'), ('sync', 'sync_engine_source'),
                                   ('check', 'validate_non_activating'), ('enable', 'enable_trigger')):
            with self.subTest(phase=phase):
                receipt, state, _ = self.orbi_fleet_fixture()
                self.log.write_text('')
                (self.home / 'cancelled').unlink(missing_ok=True)
                result = self.install('update', '--only', 'orbi', env={
                    'KIT_INSTALL_REPORT': str(receipt),
                    'FAIL_STOP': 'working-worker.service' if phase == 'stop' else '',
                    'FAIL_SYNC': str(self.home / 'working/orbi.toml') if phase == 'sync' else '',
                    'FAIL_CHECK': str(self.home / 'working/orbi.toml') if phase == 'check' else '',
                    'FAIL_START': 'working-worker.timer' if phase == 'enable' else '',
                })
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                fleet = next(r['orbi_fleet'] for r in map(json.loads, receipt.read_text().splitlines()) if r['item'] == 'orbi')
                paused, working = fleet['deployments']
                self.assertEqual((fleet['status'], paused['status'], working['status']),
                                 ('incomplete', 'untouched' if phase == 'stop' else 'started', 'failed'))
                self.assertEqual(working['failed_step'], failed_step)
                self.assertIn('No rollback attempted', result.stdout)
                self.assertIn(working['config'], working['recovery'])
                if phase != 'enable':
                    self.assertFalse(any(' start working-' in call for call in self.calls('systemctl')))
                if phase == 'stop':
                    self.assertEqual(self.calls('orbi sync-engine-source'), [])
                if phase == 'sync':
                    self.assertEqual(working['engine_update'], 'sync_unverified')
                    self.assertEqual(working['steps'][-1]['track'], 'tag:v1.2.3')

    def test_orbi_keeps_a_cli_already_on_the_newest_release(self):
        self.fake('orbi', LOGGING + f'echo {ORBI_VERSION}\n')
        before = (self.bin / 'orbi').read_bytes()
        for args in (('--only', 'orbi'), ('update', '--only', 'orbi')):
            result = self.install(*args)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(f'newest release {ORBI_TAG}; kept', result.stdout)
        self.assertEqual((self.bin / 'orbi').read_bytes(), before)
        self.assertEqual(self.calls('uv'), [])
        self.assertEqual(self.calls('orbi'), ['orbi --version', 'orbi --version'])

    def test_orbi_upgrades_an_older_cli_to_the_newest_release(self):
        local = self.home / '.local/bin'
        local.mkdir(parents=True, exist_ok=True)
        (local / 'orbi').write_text('#!/bin/sh\necho orbi 0.7.41\n')
        (local / 'orbi').chmod(0o755)
        self.env['PATH'] = f'{local}:{self.env["PATH"]}'
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('uv'), [ORBI_UV])
        self.assertIn(f'{ORBI_VERSION} (was 0.7.41); newest release {ORBI_TAG}', result.stdout)
        self.assertNotIn('comes first on PATH', result.stdout)

    def test_orbi_follows_each_new_release_without_a_pinned_version(self):
        self.assertEqual(self.install('--only', 'orbi').returncode, 0)
        for tag, head in (('v3.5.0', '8' * 40), ('v4.0.0', '9' * 40)):
            with self.subTest(tag=tag):
                self.log.write_text('')
                result = self.install('--only', 'orbi', env={'FAKE_ORBI_TAG': tag, 'FAKE_ORBI_HEAD': head})
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.calls('uv'), [orbi_uv(head)])
                self.assertIn(f'orbi {tag[1:]} (was ', result.stdout)
                self.assertIn(f'newest release {tag}', result.stdout)

    def test_orbi_reports_an_older_cli_that_shadows_the_upgrade_on_path(self):
        self.fake('orbi', LOGGING + 'echo orbi 0.7.41\n')
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('uv'), [ORBI_UV])
        self.assertIn(f'{self.bin / "orbi"} comes first on PATH and was not replaced', result.stdout)

    def test_fleet_checkouts_use_the_resolved_deploy_home(self):
        config = self.home / 'deploy/orbi.toml'
        config.parent.mkdir(parents=True)
        config.write_text('deploy_home = "home"\n')
        rows = [{'config': str(config), 'status': 'current'}]
        # Without the receipt field, a relative deploy_home is read from the config's folder.
        self.assertEqual(install_menu.fleet_checkouts({'deployments': rows}), [config.parent / 'home'])
        rows = [{'config': str(config), 'status': 'started', 'deploy_home': '/srv/orbi/kit'},
                {'config': str(config), 'status': 'kept_stopped', 'deploy_home': '/srv/orbi/other'}]
        self.assertEqual(install_menu.fleet_checkouts({'deployments': rows}), [Path('/srv/orbi/kit')])

    def test_orbi_keeps_an_editable_cli_that_follows_its_checkout(self):
        tool = self.home / '.local/share/uv/tools/orbi-cli'
        (tool / 'bin').mkdir(parents=True)
        (tool / 'bin/orbi').write_text('#!/bin/sh\necho orbi 0.7.65\n')
        (tool / 'bin/orbi').chmod(0o755)
        (tool / 'uv-receipt.toml').write_text(
            '[tool]\nrequirements = [{ name = "orbi-cli", editable = "/srv/orbi-deploy" }]\n')
        local = self.home / '.local/bin'
        local.mkdir(parents=True, exist_ok=True)
        (local / 'orbi').symlink_to(tool / 'bin/orbi')
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('uv'), [])
        self.assertIn('editable from /srv/orbi-deploy; follows that checkout, not replaced', result.stdout)

    def test_editable_cli_moves_off_a_checkout_the_refresh_left_behind(self):
        def checkout(name):
            path = self.home / name
            path.mkdir()
            git = ['git', '-C', str(path), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid']
            subprocess.run([*git, 'init', '-q'], check=True)
            subprocess.run([*git, 'commit', '-q', '--allow-empty', '-m', name], check=True)
            return path, subprocess.run([*git, 'rev-parse', 'HEAD'], check=True,
                                        capture_output=True, text=True).stdout.strip()
        stopped, _ = checkout('stopped-deploy')
        current, head = checkout('current-deploy')
        tool = self.home / '.local/share/uv/tools/orbi-cli'
        (tool / 'bin').mkdir(parents=True)
        cli = tool / 'bin/orbi'
        cli.write_text('#!/bin/sh\necho orbi 1.2.2\n')
        cli.chmod(0o755)
        (tool / 'uv-receipt.toml').write_text(
            f'[tool]\nrequirements = [{{ name = "orbi-cli", editable = "{stopped}" }}]\n')
        local = self.home / '.local/bin'
        local.mkdir(parents=True, exist_ok=True)
        (local / 'orbi').symlink_to(cli)
        uv = self.home / 'fake-uv'
        uv.write_text(f'#!/bin/sh\necho "$@" > {self.home}/uv-args\n'
                      f'printf "#!/bin/sh\\necho orbi 1.2.3\\n" > {cli}\n')
        uv.chmod(0o755)
        which = lambda name: str(uv) if name == 'uv' else (str(local / 'orbi') if name == 'orbi' else '/usr/bin/' + name)
        with patch.object(install_menu.shutil, 'which', side_effect=which):
            message = install_menu.install_orbi(install_menu.Output(verbosity=0), ('v1.2.3', head),
                                                checkouts=[stopped, current])
        self.assertIn(f'editable from {current} on v1.2.3', message)
        self.assertIn(f'the previous checkout {stopped} is not on it', message)
        self.assertEqual((self.home / 'uv-args').read_text().split(),
                         ['tool', 'install', '--force', '--reinstall', '--editable', '--python', '3.14', str(current)])
        # A checkout already on the release, or no current checkout at all, keeps it.
        with patch.object(install_menu.shutil, 'which', side_effect=which):
            kept = install_menu.install_orbi(install_menu.Output(verbosity=0), ('v1.2.4', 'f' * 40),
                                             checkouts=[stopped, current])
        self.assertIn('follows that checkout, not replaced', kept)

    def test_a_timed_out_marketplace_refresh_is_retried_once(self):
        output = install_menu.Output(verbosity=0)
        refresh = ['claude', 'plugin', 'marketplace', 'update', 'kit']
        with patch.object(install_menu, 'run_command', side_effect=[(124, 'timed out'), (0, '')]) as run:
            install_menu.host_commands([refresh], output)
        self.assertEqual([c.args[0] for c in run.call_args_list], [refresh, refresh])
        # A second timeout still fails, and an install is never rerun.
        with patch.object(install_menu, 'run_command', side_effect=[(124, 'x'), (124, 'x')]):
            with self.assertRaises(subprocess.CalledProcessError):
                install_menu.host_commands([refresh], output)
        install = ['claude', 'plugin', 'install', 'kit@kit']
        with patch.object(install_menu, 'run_command', side_effect=[(124, 'x')]) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                install_menu.host_commands([install], output)
        self.assertEqual(run.call_count, 1)

    def test_a_marketplace_refresh_that_hits_a_network_drop_is_retried_once(self):
        output = install_menu.Output(verbosity=0)
        refresh = ['codex', 'plugin', 'marketplace', 'upgrade', 'kit-marketplace']
        reset = "fatal: unable to access 'https://github.com/o/r/': Recv failure: Connection reset by peer"
        with patch.object(install_menu, 'run_command', side_effect=[(128, reset), (0, '')]) as run:
            install_menu.host_commands([refresh], output)
        self.assertEqual(run.call_count, 2)
        # Any other failure is reported at once.
        with patch.object(install_menu, 'run_command', side_effect=[(1, 'marketplace not found')]) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                install_menu.host_commands([refresh], output)
        self.assertEqual(run.call_count, 1)

    def test_a_pi_update_that_hits_a_network_drop_is_retried_once(self):
        self.installed_package()
        marker = self.home / 'dropped-once'
        self.fake_bolt(PI.replace('  install|update)',
            f'  update) if [ ! -e {marker} ]; then touch {marker}; '
            "echo \"fatal: unable to access 'https://github.com/o/r/': Recv failure: Connection reset by peer\" >&2; "
            'exit 1; fi; exec "$0" install "$2" ;;\n  install)'))
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('pi-bolt update hit a network error; retrying once', result.stdout)
        self.assertEqual(self.calls(f'pi-bolt update {NEW}'), [f'pi-bolt update {NEW}'] * 2)

    def test_orbi_release_resolution_failure_installs_nothing(self):
        self.fake('git', '#!/bin/sh\n[ "$1" = ls-remote ] && exit 128\nexec /usr/bin/git "$@"\n')
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(self.calls('uv'), [])
        self.assertFalse((self.home / '.local/bin/orbi').exists())

    def test_orbi_reuses_user_local_cli_off_path_without_uv(self):
        self.assertEqual(self.install('--only', 'orbi').returncode, 0)
        (self.bin / 'uv').unlink()
        self.log.write_text('')
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('uv'), [])
        self.assertEqual(self.calls('orbi'), ['orbi --version'])

    def test_orbi_verification_failure_after_install_is_reported(self):
        self.fake('uv', LOGGING + '''
mkdir -p "$UV_TOOL_BIN_DIR"
printf '#!/bin/sh\\necho invalid-version\\n' > "$UV_TOOL_BIN_DIR/orbi"
chmod 755 "$UV_TOOL_BIN_DIR/orbi"
''')
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('version verification failed', result.stdout)
        self.assertTrue((self.home / '.local/bin/orbi').is_file())

    def test_orbi_version_probe_is_bounded_and_unsupported_hosts_fail_closed(self):
        with patch.object(install_menu.subprocess, 'run',
                          side_effect=subprocess.TimeoutExpired('orbi', 30)) as run:
            with self.assertRaises(subprocess.TimeoutExpired):
                install_menu.orbi_version('/fake/orbi')
        self.assertEqual(run.call_args.args[0], ['/fake/orbi', '--version'])
        self.assertEqual(run.call_args.kwargs['timeout'], 30)
        with patch.object(install_menu.platform, 'system', return_value='Windows'):
            item = install_menu.orbi_item()
        self.assertFalse(item.available)
        self.assertIn('unsupported Orbi platform', item.missing)

    def test_orbi_failures_do_not_force_reinstall_or_stop_other_items(self):
        for body in ('exit 4\n', 'echo wrong-tool\n'):
            with self.subTest(body=body):
                self.fake('orbi', LOGGING + body)
                result = self.install('--only', 'orbi,tx')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertRegex(result.stdout, r'orbi\s+failed')
                self.assertRegex(result.stdout, r'tx\s+(?:installed|current|updated)')
                self.assertEqual(self.calls('uv'), [])
        (self.bin / 'orbi').unlink()
        result = self.install('--only', 'orbi', env={'ORBI_INSTALL_FAIL': '1'})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('17', result.stdout)
        self.assertFalse((self.home / '.local/bin/orbi').exists())
        (self.bin / 'uv').unlink()
        result = self.install('--only', 'orbi')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('requires uv', result.stdout)

    def test_orbi_preserves_dangling_launcher_and_respects_tool_bin_dir(self):
        destination = self.home / 'custom bin'
        destination.mkdir()
        launcher = destination / 'orbi'
        launcher.symlink_to(destination / 'missing')
        result = self.install('--only', 'orbi', env={'UV_TOOL_BIN_DIR': str(destination)})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertTrue(launcher.is_symlink())
        self.assertEqual(self.calls('uv'), [])
        launcher.unlink()
        result = self.install('--only', 'orbi', env={'UV_TOOL_BIN_DIR': str(destination)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(launcher.is_file())
        self.assertFalse((self.home / '.local/bin/orbi').exists())

    def assert_pi_bolt_stub(self):
        binary = self.home / '.local/bin/pi-bolt'
        self.assertTrue(binary.is_file())
        self.assertEqual(self.calls('pi-bolt-installer'),
                         [f'pi-bolt-installer {binary.parent}|1|no'])

    def test_pi_bolt_bootstraps_through_the_official_installer(self):
        self.bolt.unlink()
        result = self.install('--only', 'pi-bolt')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'pi-bolt\s+(?:installed|current|updated).*1\.4\.0')
        self.assert_pi_bolt_stub()
        curl = self.calls('curl')
        self.assertEqual(len(curl), 1)
        for flags in ('--proto =https', '--proto-redir =https', '--tlsv1.2',
                      '--connect-timeout 15', '--max-time 300', '--max-filesize 1048576'):
            self.assertIn(flags, curl[0])
        self.assertTrue(curl[0].endswith('https://pi-bolt.opensec.in/install.sh'))
        self.assertFalse(list(self.home.glob('kit-pi-bolt-*')))
        self.assertFalse((self.home / '.profile').exists())

    def native_bolt(self, version='1.4.0', variant='x64', root=None, system='linux',
                    pi_version='0.67.1', banner=None):
        """Layout/banner from upstream build-pi.sh and version-fast-path.ts."""
        root = root or self.home / '.pi-bolt'
        build = root / f'pi-bolt-{system}-{variant}'
        build.mkdir(parents=True, exist_ok=True)
        native_platform = f'{system}-{"arm64" if variant.startswith("arm64") else "x64"}'
        helper = 'darwin-platform.node' if system == 'darwin' else 'linux-platform-x11.node'
        target = f'{system}-{variant}, JIT {"on" if variant.endswith("-jit") else "off"}'
        banner = banner or f'{pi_version} (Pi-Bolt {version}, {target})'
        payload = PI.replace('echo 1.4.0', f'echo "{banner}"')
        (build / 'pi').write_text(payload)
        (build / 'pi').chmod(0o755)
        (build / 'pi-bolt.txt').write_text(f'Pi-Bolt {version} (Pi {pi_version}), {target}, built 2026-11-24\n')
        (build / 'package.json').write_text(json.dumps({'version': pi_version}))
        for name in ('README.md', 'photon_rs_bg.wasm', 'export-html/template.html',
                     'export-html/template.css', 'export-html/template.js',
                     'export-html/vendor/highlight.min.js', 'export-html/vendor/marked.min.js',
                     'export-html/vendor/marked-cjk-friendly.min.js',
                     'theme/dark.json', 'assets/logo.txt', 'docs/PLUGINS.md',
                     'examples/example.ts', f'native/{system}/prebuilds/{native_platform}/{helper}'):
            file = build / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text('fixture')
        if system == 'darwin':
            for name in ('pi-bin', 'pi-spawn'):
                (build / name).write_text('#!/bin/sh\nexit 0\n')
                (build / name).chmod(0o755)
        self.bolt.unlink(missing_ok=True)
        self.bolt.symlink_to(build / 'pi')
        return build

    def test_pi_bolt_version_first_banner_skips_reinstall_and_enables_pi(self):
        banner = 'Pi-Bolt 1.6.0, Pi 1.10.0, linux-x64, JIT off'
        self.native_bolt(version='1.6.0', pi_version='1.10.0', banner=banner)
        (self.home / 'release.json').write_text(json.dumps(
            {'tag_name': 'pi-bolt-v1.6.0', 'draft': False, 'prerelease': False}))
        for command, action in (((), 'install'), (('update',), 'update')):
            self.log.write_text('')
            result = self.install(*command, '--only', 'pi-bolt,pi', env={'PIBOLT_VARIANT': 'x64'})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(f'{banner}; current (release checked', result.stdout)
            self.assertEqual(self.calls('pi-bolt-installer'), [])
            self.assertEqual(self.calls(f'pi-bolt {action}'), [f'pi-bolt {action} {NEW}'])

    def test_pi_bolt_pins_follow_upstream_tag_transition(self):
        for version, canonical in (('1.5.0', 'bolt-v1.5.0'), ('1.5.1', 'pi-bolt-v1.5.1'),
                                   ('1.10.0', 'pi-bolt-v1.10.0')):
            self.native_bolt(version=version)
            (self.home / 'release.json').write_text(json.dumps(
                {'tag_name': canonical, 'draft': False, 'prerelease': False}))
            for prefix in ('bolt-v', 'pi-bolt-v'):
                with self.subTest(pin=prefix + version):
                    self.log.write_text('')
                    result = self.install('update', '--only', 'pi-bolt', env={
                        'PIBOLT_VARIANT': 'x64', 'PIBOLT_VERSION': prefix + version})
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn('current (release checked', result.stdout)
                    self.assertTrue(self.calls('curl')[0].endswith('/tags/' + canonical))
                    self.assertEqual(self.calls('pi-bolt-installer'), [])

    def test_pi_bolt_rejects_wrong_version_after_bootstrap(self):
        self.bolt.unlink()
        (self.home / 'pi-bolt-fixture').write_text(PI.replace(
            'echo 1.4.0', 'echo "Pi-Bolt 1.5.0, Pi 1.6.0, linux-x64, JIT off"'))
        result = self.install('--only', 'pi-bolt', env={'PIBOLT_VERSION': 'pi-bolt-v1.6.0'})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('expected Pi-Bolt 1.6.0', result.stdout)

    def test_pi_bolt_version_first_banner_must_match_build(self):
        banner = 'Pi-Bolt 1.5.0, Pi 1.10.0, linux-x64, JIT off'
        build = self.native_bolt(version='1.5.0', pi_version='1.10.0', banner=banner)
        with patch.dict(os.environ, {**self.env, 'PIBOLT_INSTALL': str(build.parent), 'PIBOLT_VARIANT': 'x64'}):
            self.assertEqual(install_menu.pi_bolt_current(self.bolt.parent, '1.5.0'), banner)
            self.assertIsNone(install_menu.pi_bolt_current(self.bolt.parent, '1.10.0'))
            for original, wrong in (('1.5.0', '1.4.0'), ('1.10.0', '1.9.0'),
                                    ('linux-x64', 'linux-x64-baseline'), ('off', 'on')):
                with self.subTest(original=original):
                    self.bolt.write_text(PI.replace('echo 1.4.0', f'echo "{banner.replace(original, wrong)}"'))
                    self.assertIsNone(install_menu.pi_bolt_current(self.bolt.parent, '1.5.0'))

    def test_pi_bolt_rejects_incomplete_or_multiline_version(self):
        for banner in ('Pi-Bolt 1.5.0', 'Pi-Bolt 1.5.0, Pi unknown, linux-x64, JIT off',
                       'Pi-Bolt 1.5.0, Pi 1.10.0, linux-x64, JIT off\nextra'):
            with self.subTest(banner=banner), patch.object(install_menu.subprocess, 'run',
                    return_value=SimpleNamespace(returncode=0, stdout=banner)):
                with self.assertRaisesRegex(OSError, 'version verification failed'):
                    install_menu.pi_bolt_version(self.bolt.parent)

    def test_pi_bolt_skips_current_build_on_install_and_update(self):
        build = self.native_bolt()
        self.recording_services()
        before = install_menu.installed_evidence([self.bolt])
        stats = [(path, path.lstat()) for path in (self.bolt, build, *build.rglob('*'))]
        for command in ((), ('update',)):
            self.log.write_text('')
            result = self.install(*command, '--only', 'pi-bolt', env={'PIBOLT_VARIANT': 'x64', 'PIBOLT_SOURCE': ''})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertRegex(result.stdout, r'pi-bolt[^\n]*0\.67\.1 \(Pi-Bolt 1\.4\.0, linux-x64, JIT off\); current')
            self.assertEqual(install_menu.installed_evidence([self.bolt]), before)
            self.assertEqual(self.bolt.resolve(), build / 'pi')
            for path, previous in stats:
                observed = path.lstat()
                self.assertEqual((observed.st_ino, observed.st_mtime_ns),
                                 (previous.st_ino, previous.st_mtime_ns), str(path))
            self.assertEqual(len(self.calls('curl')), 1)
            self.assertTrue(self.calls('curl')[0].endswith('/releases/latest'))
            self.assertEqual(self.calls('pi-bolt-installer'), [])
            self.assertEqual(self.calls('systemctl --user try-restart'), [])
            self.assertFalse(any('install.sh' in c for c in self.calls('curl')))

    def test_pi_bolt_default_platform_and_libc_selection(self):
        read_text = Path.read_text
        def cpuinfo(path, *args, **kwargs):
            if str(path) != '/proc/cpuinfo':
                return read_text(path, *args, **kwargs)
            if cpu_flags is None:
                raise FileNotFoundError(path)
            return f'flags: {cpu_flags}'
        # Upstream defaults: AVX2, baseline on missing CPU flags, musl, ARM64 and Apple silicon.
        for system, machine, variant, libc, cpu_flags in (
                ('Linux', 'x86_64', 'x64', 'glibc', 'avx2'),
                ('Linux', 'x86_64', 'x64-baseline', None, None),
                ('Linux', 'x86_64', 'x64-musl', 'musl', 'avx2'),
                ('Linux', 'aarch64', 'arm64', 'glibc', None),
                ('Darwin', 'arm64', 'arm64', '', None)):
            with self.subTest(system=system, variant=variant):
                build = self.native_bolt(variant=variant, system=system.lower())
                real_run = subprocess.run
                def run(argv, **kwargs):
                    if argv == ['ldd', '--version']:
                        if libc is None:
                            raise FileNotFoundError('ldd')
                        return SimpleNamespace(stdout=libc, stderr='', returncode=0)
                    return real_run(argv, **kwargs)
                with patch.dict(os.environ, {'PIBOLT_INSTALL': str(build.parent)}), \
                     patch.object(install_menu.platform, 'system', return_value=system), \
                     patch.object(install_menu.platform, 'machine', return_value=machine), \
                     patch.object(install_menu.subprocess, 'run', side_effect=run), \
                     patch.object(Path, 'read_text', cpuinfo):
                    self.assertIn('Pi-Bolt 1.4.0', install_menu.pi_bolt_current(self.bolt.parent, '1.4.0'))
                    if system == 'Darwin':
                        before = install_menu.pi_bolt_evidence()
                        (build / 'pi-spawn').chmod(0o644)
                        self.assertIsNone(install_menu.pi_bolt_current(self.bolt.parent, '1.4.0'))
                        change = install_menu.evidence_change(before, install_menu.pi_bolt_evidence())
                        self.assertIn(str(self.bolt), change[1])

    def test_pi_bolt_repairs_selected_build_once_then_skips(self):
        self.recording_services()
        self.upstream.write_text(self.upstream.read_text().replace(
            'cp "$FAKE_HOME/pi-bolt-fixture" "$PIBOLT_BIN_DIR/pi-bolt"',
            '''root=${PIBOLT_INSTALL:-$HOME/.pi-bolt}
mkdir -p "$root"
rm -rf "$root/pi-bolt-linux-x64"
cp -R "$FAKE_HOME/release-build" "$root/pi-bolt-linux-x64"
rm -f "$PIBOLT_BIN_DIR/pi-bolt" "$root/channel"
ln -s "$root/pi-bolt-linux-x64/pi" "$PIBOLT_BIN_DIR/pi-bolt"'''))
        for state in ('absent', 'stale', 'broken-link', 'wrong-link', 'wrong-platform',
                      'wrong-variant', 'wrong-root', 'aliased-build', 'missing-assets', 'missing-export-js',
                      'wrong-native', 'empty-native', 'bad-manifest', 'compiled', 'channel', 'invalid-channel-file'):
            with self.subTest(state=state):
                build = self.native_bolt()
                release_build = self.home / 'release-build'
                shutil.rmtree(release_build, ignore_errors=True)
                shutil.copytree(build, release_build)
                env = {'PIBOLT_VARIANT': 'x64', 'PIBOLT_CHANNEL': 'stable'}
                if state == 'absent':
                    self.bolt.unlink()
                elif state in ('broken-link', 'wrong-link'):
                    self.bolt.unlink()
                    self.bolt.symlink_to(self.home / 'missing' if state == 'broken-link' else release_build / 'pi')
                elif state == 'stale':
                    (build / 'pi').write_text((build / 'pi').read_text().replace('Pi-Bolt 1.4.0', 'Pi-Bolt 1.3.0'))
                elif state == 'wrong-platform':
                    (build / 'pi').write_text((build / 'pi').read_text().replace('linux-x64', 'darwin-arm64'))
                elif state == 'wrong-variant':
                    (build / 'pi').write_text((build / 'pi').read_text().replace('linux-x64', 'linux-x64-baseline'))
                elif state == 'wrong-root':
                    env['PIBOLT_INSTALL'] = str(self.home / 'selected root')
                elif state == 'aliased-build':
                    shutil.rmtree(build)
                    build.symlink_to(release_build, target_is_directory=True)
                elif state == 'missing-assets':
                    (build / 'export-html/template.html').unlink()
                elif state == 'missing-export-js':
                    # --version still works; Pi-Bolt's HTML export cannot read its template script.
                    (build / 'export-html/template.js').unlink()
                elif state == 'wrong-native':
                    native = build / 'native/linux/prebuilds/linux-x64'
                    native.rename(native.with_name('linux-arm64'))
                elif state == 'empty-native':
                    (build / 'native/linux/prebuilds/linux-x64/linux-platform-x11.node').write_bytes(b'')
                elif state == 'bad-manifest':
                    (build / 'pi-bolt.txt').write_text('Pi-Bolt 9.9.9 (Pi 0.67.1), linux-x64, JIT off, built today')
                elif state == 'compiled':
                    with (build / 'pi-bolt.txt').open('a') as manifest:
                        manifest.write('Extensions compiled in (pi-bolt compile, 2026-11-24): sample\n')
                elif state == 'channel':
                    (build.parent / 'channel').write_text('beta\n')
                elif state == 'invalid-channel-file':
                    os.mkfifo(build.parent / 'channel')
                self.log.write_text('')
                repaired = self.install('--only', 'pi-bolt', env=env)
                self.assertEqual(repaired.returncode, 0, repaired.stdout + repaired.stderr)
                self.assertEqual(len(self.calls('pi-bolt-installer')), 1)
                self.assertTrue(self.calls('pi-bolt-installer')[0].endswith('|1|no'))
                selected = Path(env.get('PIBOLT_INSTALL', build.parent)) / build.name / 'pi'
                self.assertEqual(self.bolt.resolve(), selected)
                self.assertIn('Pi-Bolt 1.4.0', repaired.stdout)
                self.log.write_text('')
                current = self.install('update', '--only', 'pi-bolt', env=env)
                self.assertEqual(current.returncode, 0, current.stdout + current.stderr)
                self.assertIn('current (release checked', current.stdout)
                self.assertEqual(self.calls('pi-bolt-installer'), [])
                self.assertFalse(any('install.sh' in call for call in self.calls('curl')))
                self.assertEqual(self.calls('systemctl --user try-restart'), [])

    def test_pi_bolt_release_failure_preserves_existing_installation(self):
        self.native_bolt()
        before = install_menu.installed_evidence([self.bolt])
        for metadata, env in ((None, {'FAKE_RELEASE_FAIL': '1'}), ('{', {}), ('[]', {}),
                              ('{}', {}), ('{"tag_name": "nope", "draft": false, "prerelease": false}', {}),
                              ('{"tag_name":"pi-bolt-v1.6.0-rc","draft":false,"prerelease":false}', {}),
                              ('{"tag_name":"pi-bolt-v1.6.0","draft":false,"prerelease":true}', {}),
                              ('{"tag_name":"pi-bolt-v1.6.0","draft":false,"prerelease":false}',
                               {'PIBOLT_VERSION': 'pi-bolt-v1.6.1'}),
                              (' ' * 1048577, {}), ('[' * 1100 + ']' * 1100, {})):
            for command in ((), ('update',)):
                with self.subTest(metadata=str(metadata)[:30], command=command):
                    if metadata is not None:
                        (self.home / 'release.json').write_text(metadata)
                    self.log.write_text('')
                    result = self.install(*command, '--only', 'pi-bolt', env=env)
                    self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                    self.assertIn('Pi-Bolt release check failed', result.stdout)
                    self.assertIn('retry ./install.sh --only pi-bolt', result.stdout)
                    self.assertNotIn('current (release checked', result.stdout)
                    self.assertNotIn('contents unchanged', result.stdout)
                    self.assertEqual(install_menu.installed_evidence([self.bolt]), before)
                    self.assertEqual(self.calls('pi-bolt-installer'), [])
                    self.assertFalse(any('install.sh' in call for call in self.calls('curl')))
                    self.assertEqual(self.calls('systemctl --user try-restart'), [])

    def test_pi_bolt_preserves_stored_channel_without_override(self):
        build = self.native_bolt()
        (build.parent / 'channel').write_text('beta\n')
        before = install_menu.installed_evidence([self.bolt, build.parent / 'channel'])
        # Upstream's unset channel selects latest stable for this install but leaves
        # the stored channel unchanged for future pi-bolt updates.
        for command in ((), ('update',)):
            self.log.write_text('')
            result = self.install(*command, '--only', 'pi-bolt', env={'PIBOLT_VARIANT': 'x64'})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('current (release checked', result.stdout)
            self.assertEqual(install_menu.installed_evidence([self.bolt, build.parent / 'channel']), before)
            self.assertTrue(self.calls('curl')[0].endswith('/releases/latest'))
            self.assertEqual(self.calls('pi-bolt-installer'), [])
            self.assertEqual(self.calls('systemctl --user try-restart'), [])

    def test_pi_bolt_upstream_release_overrides_and_channel(self):
        root = self.home / 'custom install'
        self.native_bolt(variant='x64-jit', root=root)
        env = {'PIBOLT_INSTALL': str(root), 'PIBOLT_VARIANT': 'jit'}
        cases = [({'PIBOLT_VERSION': 'bolt-v1.4.0'},
                  {'tag_name': 'bolt-v1.4.0', 'draft': False, 'prerelease': False}, '/tags/bolt-v1.4.0'),
                 ({'PIBOLT_CHANNEL': 'beta'},
                  [{'tag_name': 'bolt-v1.9.0', 'draft': False, 'prerelease': False},
                   {'tag_name': 'pi-bolt-v1.10.0', 'draft': False, 'prerelease': True,
                    # The real 30-row response including assets exceeds 1 MiB.
                    'assets': [{'name': 'pi-bolt-linux-x64-jit.tar.xz'}] * 29000},
                   {'tag_name': 'pi-bolt-v1.11.0', 'draft': True, 'prerelease': False},
                   {'tag_name': 'android-v9.9.9', 'draft': False, 'prerelease': False}], '?per_page=30')]
        for overrides, metadata, suffix in cases:
            with self.subTest(overrides=overrides):
                if overrides.get('PIBOLT_CHANNEL') == 'beta':
                    self.native_bolt(version='1.10.0', variant='x64-jit', root=root)
                    (root / 'channel').write_text('beta\n')
                (self.home / 'release.json').write_text(json.dumps(metadata))
                self.log.write_text('')
                result = self.install('--only', 'pi-bolt', env={**env, **overrides})
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('current (release checked', result.stdout)
                self.assertEqual(len(self.calls('curl')), 1)
                self.assertTrue(self.calls('curl')[0].endswith(suffix))
                max_bytes, rate = ((8388608, '512K') if overrides.get('PIBOLT_CHANNEL') == 'beta'
                                   else (1048576, '64K'))
                for flag in ('--proto =https', '--proto-redir =https', '--connect-timeout 10',
                             '--max-time 30', f'--max-filesize {max_bytes}', f'--limit-rate {rate}'):
                    self.assertIn(flag, self.calls('curl')[0])
                self.assertEqual(self.calls('pi-bolt-installer'), [])
        self.log.write_text('')
        result = self.install('--only', 'pi-bolt', '--dry-run', env={**env, 'FAKE_RELEASE_FAIL': '1'})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls(), [])

    def link_bolt_launcher(self, build, install_root):
        launcher = build.parent / (build.name + '.start')
        # Upstream embeds the literal override, including the trailing slash and escaped quotes.
        quoted = f'{install_root}/{build.name}'.replace("'", "'\\''")
        launcher.write_text(f"#!/bin/sh\ndir='{quoted}'\n"
                            'if [ -x "$dir/pi-start" ]; then exec "$dir/pi-start" "$@"; fi\n'
                            'exec "$dir/pi" "$@"\n')
        launcher.chmod(0o755)
        self.bolt.unlink()
        self.bolt.symlink_to(launcher)

    def test_pi_bolt_inherited_launcher_only_baseline_avoids_false_upgrade(self):
        self.recording_services()
        build = self.native_bolt()
        self.link_bolt_launcher(build, build.parent)
        for changed in (False, True):
            with tempfile.TemporaryFile(mode='w+') as stream:
                json.dump({'pi-bolt': install_menu.installed_evidence([self.bolt])}, stream)
                stream.seek(0)
                if changed:
                    self.bolt.unlink()
                    self.bolt.symlink_to(os.path.relpath(build.parent / (build.name + '.start'), self.bolt.parent))
                result = subprocess.run(['bash', str(INSTALL), '--only', 'pi-bolt'], pass_fds=(stream.fileno(),),
                                        env={**self.env, 'PIBOLT_VARIANT': 'x64',
                                             'KIT_INSTALL_BASELINE_FD': str(stream.fileno())},
                                        capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(len(self.calls('systemctl --user try-restart')), int(changed))
        self.assertEqual(self.calls('pi-bolt-installer'), [])

    def test_pi_bolt_upgrade_behind_unchanged_launcher_restarts_consumer_once(self):
        self.recording_services()
        build = self.native_bolt(version='1.5.0', pi_version='1.10.0',
                                 banner='Pi-Bolt 1.5.0, Pi 1.10.0, linux-x64, JIT off')
        self.link_bolt_launcher(build, build.parent)
        (self.home / 'release.json').write_text(json.dumps(
            {'tag_name': 'pi-bolt-v1.6.0', 'draft': False, 'prerelease': False}))
        self.upstream.write_text(self.upstream.read_text().replace(
            'cp "$FAKE_HOME/pi-bolt-fixture" "$PIBOLT_BIN_DIR/pi-bolt"',
            'cd "$HOME/.pi-bolt/pi-bolt-linux-x64"\nsed -i "s/1\\.5\\.0/1.6.0/g" pi pi-bolt.txt'))
        before = install_menu.installed_baseline(['pi-bolt'], install_menu.Output())['pi-bolt']
        for status in ('updated', 'current'):
            result = self.install('update', '--only', 'pi-bolt', env={'PIBOLT_VARIANT': 'x64'})
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertRegex(result.stdout, rf'pi-bolt\s+{status}\s+.*Pi-Bolt 1\.6\.0')
        after = install_menu.installed_baseline(['pi-bolt'], install_menu.Output())['pi-bolt']
        self.assertIn(str(self.bolt), install_menu.evidence_change(before, after)[1])
        (build / 'pi-start').write_text('#!/bin/sh\nexit 1\n')
        (build / 'pi-start').chmod(0o755)
        self.assertIn(str(self.bolt), install_menu.evidence_change(after, install_menu.pi_bolt_evidence())[1])
        self.assertEqual(len(self.calls('pi-bolt-installer')), 1)
        self.assertEqual(self.calls('systemctl --user try-restart'),
                         ['systemctl --user try-restart kit-bolt.service'])

    def test_pi_bolt_stable_start_launcher_and_ambiguous_overrides(self):
        build = self.native_bolt(root=self.home / "custom 'root'")
        install_root = f'{build.parent}/'
        self.link_bolt_launcher(build, install_root)
        result = self.install('--only', 'pi-bolt', env={'PIBOLT_VARIANT': 'x64', 'PIBOLT_INSTALL': install_root})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('current (release checked', result.stdout)
        self.assertEqual(self.calls('pi-bolt-installer'), [])
        for override in ({'PIBOLT_NO_PATH': '1'}, {'PIBOLT_DOWNLOAD_BASE': 'https://mirror.invalid'},
                         {'PIBOLT_LAUNCHER': '1'}, {'PIBOLT_PASEO': 'yes'},
                         {'PREFIX': '/data/user/0/com.termux/files/usr'}, {'PIBOLT_CHANNEL': 'unknown'},
                         {'PIBOLT_VARIANT': 'unknown'}):
            with self.subTest(override=override):
                self.native_bolt()
                self.log.write_text('')
                env = {'PIBOLT_VARIANT': 'x64', **override}
                direct = 'PIBOLT_VARIANT' not in override
                if direct:
                    env['FAKE_RELEASE_FAIL'] = '1'
                result = self.install('--only', 'pi-bolt', env=env)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(len(self.calls('pi-bolt-installer')), 1)
                self.assertEqual(len(self.calls('curl')), 1 if direct else 2)
                self.assertTrue(self.calls('curl')[-1].endswith('/install.sh'))
                self.assertNotIn('current (release checked', result.stdout)

    def test_pi_bolt_uses_the_selected_bin_directory(self):
        destination = self.home / 'custom bin'
        result = self.install('--only', 'pi-bolt', env={'KIT_BIN_DIR': str(destination)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f'{destination / "pi-bolt"}: 1.4.0', result.stdout)
        self.assertEqual(self.calls('pi-bolt-installer'),
                         [f'pi-bolt-installer {destination}|1|no'])

    def test_pi_bolt_failure_keeps_other_components(self):
        self.bolt.unlink()
        result = self.install('--only', 'pi-bolt,tx', env={'PI_BOLT_FIXTURE_STAGE': 'install'})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'pi-bolt\s+failed.*signature verification failed')
        self.assertRegex(result.stdout, r'tx\s+(?:installed|current|updated)')
        self.assertFalse((self.home / '.local/bin/pi-bolt').exists())

    def test_pi_bolt_empty_download_fails_without_running_the_installer(self):
        result = self.install('--only', 'pi-bolt', env={'PI_BOLT_FIXTURE_STAGE': 'download-empty'})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'pi-bolt\s+failed.*size limit')
        self.assertEqual(self.calls('pi-bolt-installer'), [])

    def test_pi_bolt_unsupported_platform_skips_or_fails(self):
        for system, machine, supported in (('Linux', 'x86_64', True), ('Linux', 'aarch64', True),
                                           ('Darwin', 'arm64', True), ('Darwin', 'x86_64', False),
                                           ('Windows', 'AMD64', False)):
            with self.subTest(system=system, machine=machine), \
                 patch.object(install_menu.platform, 'system', return_value=system), \
                 patch.object(install_menu.platform, 'machine', return_value=machine):
                item = install_menu.pi_bolt_item()
                self.assertEqual(item.available, supported)
                package = install_menu.items([])[1]
                self.assertEqual(package.key, 'pi')
                self.assertEqual(package.available, supported)
                if not supported:
                    self.assertIn('unsupported Pi-Bolt platform', item.missing)

    def test_unknown_component_refuses_and_preserves_private_state(self):
        state = self.home / '.local/state/unknown-runner'
        state.mkdir(parents=True)
        evidence = state / 'preserved-attempt.json'
        evidence.write_text('{"unfinished": true}\n')
        for args in (('--only', 'unknown-runner'), ('update', '--only', 'unknown-runner')):
            with self.subTest(args=args):
                result = self.install(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('unknown-runner', result.stdout + result.stderr)
                self.assertEqual(evidence.read_text(), '{"unfinished": true}\n')
        self.assertNotRegex(self.install('--list').stdout, r'(?m)^unknown-runner\s')

    def test_octet_install_is_removed(self):
        for args in (('--only', 'octet'), ('update', '--only', 'octet')):
            with self.subTest(args=args):
                result = self.install(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('unknown item', result.stdout + result.stderr)
        self.assertNotRegex(self.install('--list').stdout, r'(?m)^octet\s')
        self.assertFalse((self.home / '.octet').exists())

    def test_all_installs_every_available_item_in_order(self):
        self.bolt.unlink()
        (self.home / '.local/bin').rmdir()
        result = self.install('--all')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('pi-bolt install'), [f'pi-bolt install {NEW}'])
        self.assertEqual(self.calls('pi '), [])
        # Fresh registrations are qualified before any install, without removal.
        self.assertEqual(self.calls('claude'), ['claude plugin list --json',
                                                'claude plugin marketplace add TrebuchetDynamics/kit',
                                                'claude plugin list --json',
                                                'claude plugin marketplace update kit',
                                                'claude plugin install kit@kit',
                                                'claude plugin list --json'])
        self.assertEqual(self.calls('codex'), ['codex plugin marketplace list --json',
                                               'codex plugin list --marketplace kit-marketplace --json',
                                               'codex plugin marketplace add TrebuchetDynamics/kit --ref main',
                                               'codex plugin marketplace list --json',
                                               'codex plugin list --marketplace kit-marketplace --json',
                                               'codex plugin marketplace upgrade kit-marketplace',
                                               'codex plugin add kit@kit-marketplace',
                                               'codex plugin marketplace list --json',
                                               'codex plugin list --marketplace kit-marketplace --json'])
        self.assertEqual((self.home / '.local/bin/tx').read_bytes(), (ROOT / 'tmux/tx').read_bytes())
        self.assertTrue((self.home / '.local/share/bash-completion/completions/tx').is_file())
        for shell in ('bash', 'zsh', 'fish'):
            self.assertIn(f'{shell} completion written', result.stdout)
        self.assertTrue((self.home / '.tmux.conf').is_file())  # none existed
        self.assertNotIn('hermes', result.stdout)
        self.assertRegex(result.stdout, r'tx\s+(?:installed|current|updated)')
        self.assertRegex(result.stdout, r'pi-bolt\s+(?:installed|current|updated).*1\.4\.0')
        self.assertEqual(len(self.calls('pi-bolt-installer')), 1)
        self.assertRegex(result.stdout, r'pi\s+(?:installed|current|updated)')
        calls = self.calls()
        self.assertLess(next(i for i, c in enumerate(calls) if c.startswith('pi-bolt-installer')),
                        calls.index(f'pi-bolt install {NEW}'))
        self.assertRegex(result.stdout, r'orbi\s+(?:installed|current|updated).*' + re.escape(ORBI_VERSION))
        self.assertEqual(self.calls('uv'), [ORBI_UV])

    def test_codex_unsupported_registry_interface_refuses_without_fallback(self):
        self.fake('codex', LOGGING + "echo 'unrecognized subcommand list' >&2; exit 2\n")
        result = self.install('--only', 'codex')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('required capability codex plugin marketplace list --json', result.stdout)
        self.assertIn('unrecognized subcommand list', result.stdout)
        self.assertEqual(self.calls('codex'), ['codex plugin marketplace list --json'])
        self.assertRegex(result.stdout, r'codex\s+failed')

    def test_codex_failed_registry_read_stops_before_modification(self):
        self.fake('codex', LOGGING + "echo 'permission denied while reading marketplace' >&2; exit 1\n")
        result = self.install('--only', 'codex')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('permission denied', result.stdout)
        self.assertEqual(self.calls('codex'), ['codex plugin marketplace list --json'])
        self.assertRegex(result.stdout, r'codex\s+failed')

    def test_update_runs_the_same_items_as_a_full_install(self):
        result = self.install('update')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Kit suite update', result.stdout)
        self.assertRegex(result.stdout, r'pi-bolt\s+(?:installed|current|updated).*1\.4\.0')
        self.assertIn(f'pi-bolt install {NEW}', self.calls('pi-bolt '))
        self.assertIn('claude plugin install kit@kit', self.calls('claude'))
        self.assertIn('codex plugin add kit@kit-marketplace', self.calls('codex'))

    def test_pi_install_is_idempotent_and_stale_registration_is_repaired(self):
        (self.home / 'pi-installed').write_text(NEW + '\n')  # absent package directory
        first = self.install('--only', 'pi')
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        settings = self.home / '.pi/agent/settings.json'
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({'packages': [{'source': NEW, 'skills': [], 'extensions': []}]}))
        second = self.install('--only', 'pi')
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        self.assertEqual(self.calls('pi-bolt install'), [f'pi-bolt install {NEW}'])
        self.assertEqual(self.calls('pi-bolt update'), [f'pi-bolt update {NEW}'])  # never kept
        self.assertEqual(json.loads(settings.read_text())['packages'], [NEW])
        self.assertRegex(second.stdout, r'services\s+checked')
        self.assertNotIn('Service decisions', second.stdout)  # no restart ran, so no heading
        self.assertIn('Service decisions', self.install('--only', 'pi', '--verbose').stdout)

    def test_a_marketplace_from_a_configured_source_is_used_and_not_rewritten(self):
        self.claude_registry(['kit'], {'source': 'directory', 'path': str(ROOT)})
        registry = self.home / '.claude/plugins/known_marketplaces.json'
        before = registry.read_bytes()
        result = self.install('--only', 'claude')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('claude'), ['claude plugin list --json', 'claude plugin marketplace update kit',
                                               'claude plugin install kit@kit', 'claude plugin list --json'])
        self.assertEqual(registry.read_bytes(), before)
        self.assertRegex(result.stdout, r'claude\s+(?:installed|current|updated)')

    def test_an_unrelated_marketplace_failure_still_fails_the_item(self):
        self.claude_host(mutation='''
if [[ $2 == marketplace && $3 == add ]]; then
  echo 'Failed to add marketplace: network unavailable' >&2
  exit 1
fi
exit 0
''')
        result = self.install('--only', 'claude')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('network unavailable', result.stdout)
        self.assertRegex(result.stdout, r'claude\s+failed')
        self.assertNotIn('claude plugin install kit@kit', self.calls('claude'))

    def test_a_marketplace_recording_a_folder_this_host_lacks_is_not_deleted(self):
        for name in ('kit',):
            with self.subTest(name=name):
                self.log.write_text('')
                self.claude_registry([name], {'source': 'directory', 'path': str(self.home / 'gone')})
                result = self.install('--only', 'claude')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('manual migration required', result.stdout)
                self.assertEqual(self.calls('claude'), ['claude plugin list --json'])

    def test_a_recorded_marketplace_folder_that_exists_is_left_alone(self):
        self.claude_registry(['kit'], {'source': 'directory', 'path': str(ROOT)})
        result = self.install('--only', 'claude')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('claude'), ['claude plugin list --json', 'claude plugin marketplace update kit',
                                               'claude plugin install kit@kit', 'claude plugin list --json'])

    def test_no_arguments_installs_full_suite_with_live_output_and_commands(self):
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('pi-bolt install'), [f'pi-bolt install {NEW}'])
        self.assertIn('claude plugin install kit@kit', self.calls('claude'))
        self.assertIn('codex plugin add kit@kit-marketplace', self.calls('codex'))
        self.assertTrue((self.home / '.local/bin/tx').is_file())
        # Helper commands are audit detail, printed only with --verbose or --dry-run.
        self.assertNotIn('$ codex plugin add kit@kit-marketplace', result.stdout)
        self.assertRegex(result.stdout, r'pi-bolt\s+(?:installed|current|updated).*1\.4\.0')
        self.assertNotIn('hermes', result.stdout)

    def test_default_install_enables_the_pi_package_without_extra_flags(self):
        settings = self.home / '.pi/agent/settings.json'
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({'packages': [
            {'source': NEW, 'skills': [], 'extensions': []},
        ]}))
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(settings.read_text())['packages'], [NEW])
        self.assertIn('enabled', result.stdout)

    def test_dry_run_defaults_to_the_full_suite_without_installing(self):
        result = self.install('--dry-run')
        self.assertEqual(result.returncode, 0, result.stderr)
        for key in ('pi', 'pi-bolt', 'tx', 'claude', 'codex'):
            self.assertRegex(result.stdout, rf'{key}\s+planned')
        self.assertEqual(self.calls('pi-bolt install'), [])
        self.assertEqual(self.calls('codex'), [])
        self.assertFalse(self.calls('curl'))
        self.assertEqual(list((self.home / '.local/bin').iterdir()), [self.bolt])
        self.assertIn('enable the package skills and commands in Pi settings', result.stdout)

    def test_tx_installs_executable_clipboard_helper(self):
        result = self.install('--only', 'tx')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        helper = self.home / '.tmux/copy.sh'
        self.assertEqual(helper.read_bytes(), (ROOT / 'tmux/copy.sh').read_bytes())
        self.assertEqual(stat.S_IMODE(helper.stat().st_mode), 0o755)
        self.assertIn(str(helper), (self.home / '.tmux.conf').read_text())

    @unittest.skipUnless(shutil.which('tmux'), 'tmux is not installed')
    def test_tx_clipboard_command_works_with_spaces_in_home(self):
        home = self.home / 'desktop home'
        home.mkdir()
        env = {**self.env, 'HOME': str(home), 'DISPLAY': 'test-display',
               'TEST_CLIPBOARD': str(home / 'clipboard')}
        result = self.install('--only', 'tx', env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.fake('xsel', '#!/bin/sh\n/bin/cat > "$TEST_CLIPBOARD"\n')
        socket = str(self.home / 'clipboard-socket')
        self.addCleanup(lambda: subprocess.run(
            ['tmux', '-S', socket, 'kill-server'], env=env,
            capture_output=True, timeout=10))
        result = subprocess.run(
            ['tmux', '-S', socket, '-f', str(home / '.tmux.conf'),
             'new-session', '-d', '-s', 'test'],
            env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        result = subprocess.run(
            ['tmux', '-S', socket, 'show-options', '-sv', 'copy-command'],
            env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        copied = subprocess.run(['/bin/sh', '-c', result.stdout.strip()],
                                input=b'clipboard probe\n', env=env,
                                capture_output=True, timeout=10)
        self.assertEqual(copied.returncode, 0, copied.stderr)
        self.assertEqual((home / 'clipboard').read_bytes(), b'clipboard probe\n')

    def test_tx_keeps_an_existing_tmux_config(self):
        mine = b'set -g mouse on\n# mine\n'
        paths = ('.tmux.conf', '.tmux/style.tmux', '.tmux/git-status.sh', '.tmux/short-path.sh', '.tmux/copy.sh')
        for relative in paths:
            path = self.home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(mine)
        completion_paths = ('.local/share/bash-completion/completions/tx',
                            '.zsh/completions/_tx', '.config/fish/completions/tx.fish')
        link_target = self.home / 'my-completion'
        link_target.write_bytes(mine)
        for index, relative in enumerate(completion_paths):
            path = self.home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(link_target if index != 1 else self.home / 'missing-completion')
        preview = self.install('--full', '--skip', 'pi', '--dry-run')
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertFalse((self.home / '.local/bin/tx').exists())
        result = self.install('--only', 'tx')
        self.assertEqual(result.returncode, 0, result.stderr)
        for relative in paths:
            self.assertEqual((self.home / relative).read_bytes(), mine, relative)
        self.assertIn('kept your existing .tmux.conf', result.stdout)
        # A kept completion is reported as kept, never as written, and the summary
        # row does not repeat its own outcome word.
        for shell, relative in zip(('bash', 'zsh', 'fish'), completion_paths):
            path = self.home / relative
            self.assertTrue(path.is_symlink())
            self.assertFalse(path.with_name(path.name + '.bak').exists())
        self.assertIn('bash, zsh and fish completions kept', result.stdout)
        self.assertEqual(link_target.read_bytes(), mine)
        self.assertFalse((self.home / completion_paths[1]).exists())
        self.assertNotIn('completions for', result.stdout)
        self.assertNotRegex(result.stdout, r'installed\s+(?:installed|current|updated)')
        self.assertEqual(self.calls('pi-bolt install'), [])
        config = self.home / '.tmux.conf'
        config.unlink()
        config.symlink_to(self.home / 'absent-user-config')
        result = self.install('--only', 'tx')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(config.is_symlink())
        self.assertFalse(config.exists())

    def test_tx_refreshes_stale_regular_completions_with_backups(self):
        paths = {'bash': '.local/share/bash-completion/completions/tx',
                 'zsh': '.zsh/completions/_tx', 'fish': '.config/fish/completions/tx.fish'}
        for shell, relative in paths.items():
            path = self.home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'old {shell} completion\n')
            path.with_name(path.name + '.bak').write_text('earlier backup\n')
        result = self.install('--only', 'tx')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        command = self.home / '.local/bin/tx'
        for shell, relative in paths.items():
            generated = subprocess.run([str(command), 'completion', shell], env=self.env,
                                       capture_output=True, timeout=10, check=True).stdout
            self.assertTrue(generated)
            path = self.home / relative
            self.assertEqual(path.read_bytes(), generated)
            self.assertEqual(path.with_name(path.name + '.bak.1').read_text(),
                             f'old {shell} completion\n')
            self.assertEqual(path.with_name(path.name + '.bak').read_text(), 'earlier backup\n')
            self.assertIn(f'{shell} completion replaced', result.stdout)
        again = self.install('--only', 'tx')
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertIn('bash, zsh and fish completions kept', again.stdout)
        for shell, relative in paths.items():
            path = self.home / relative
            self.assertFalse(path.with_name(path.name + '.bak.2').exists())

    def test_an_ordinary_install_refreshes_a_package_missing_a_shipped_skill(self):
        # A registered checkout older than this one lacks the skills a later release
        # added (orbi). A kept package left Pi without `/skill:orbi` and `/orbi` entirely.
        self.installed_package(only=['plan-with-me'])
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('pi-bolt install'), [])
        self.assertEqual(self.calls('pi-bolt update'), [f'pi-bolt update {NEW}'])
        self.assertRegex(result.stdout, r'skills missing: .*\borbi\b')
        self.assertRegex(result.stdout, r'pi\s+(?:installed|current|updated)')

    def test_an_ordinary_install_refreshes_a_package_that_ships_every_skill(self):
        # Complete skill folders are not proof of current content: every install
        # refreshes, so edited or removed skills cannot stay live unnoticed.
        self.installed_package()
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('pi-bolt update'), [f'pi-bolt update {NEW}'])
        self.assertIn('every install refreshes the installed package', result.stdout)
        self.assertNotIn('already installed', result.stdout)

    def test_every_install_refreshes_the_package_and_update_does_too(self):
        self.installed_package(only=['plan-with-me'])
        for args in (('--only', 'pi'), ('--only', 'pi'), ('update', '--only', 'pi')):
            result = self.install(*args)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(len(self.calls('pi-bolt update')), 3)  # one refresh per run, never kept

    def test_a_refresh_that_cannot_reach_the_source_fails_the_item(self):
        # The package is installed but the suite's skills stay incomplete: report the
        # cause and a retry instead of claiming a complete install.
        self.installed_package(only=['plan-with-me'])
        result = self.install('--only', 'pi', env={'FAKE_PI_UPDATE_FAIL': '1'})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('network is unreachable', result.stdout)
        self.assertRegex(result.stdout, r'pi\s+failed')

    def test_successful_pi_exit_without_package_resources_is_not_installation_success(self):
        for action in ('install', 'update'):
            with self.subTest(action=action):
                if action == 'update':
                    package = self.installed_package(only=['plan-with-me'])
                else:
                    package = self.home / 'pkg/kit'
                self.fake_bolt(PI.replace('  install|update)',
                    '  install|update) echo "Skipped package updates (offline mode)"; exit 0 ;;\n  unused)'))
                settings = self.home / '.pi/agent/settings.json'
                settings.parent.mkdir(parents=True, exist_ok=True)
                settings.write_text(json.dumps({'packages': [{'source': NEW, 'skills': []}]}))
                before = settings.read_bytes()
                result = self.install('--only', 'pi')
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertRegex(result.stdout, rf'pi\s+failed.*package {action} did not complete')
                self.assertIn('PI_OFFLINE', result.stdout)
                self.assertEqual(settings.read_bytes(), before)
                self.assertFalse((package / 'adapters/skills/orbi/SKILL.md').exists())
                self.assertNotIn('sessions already open keep the old skills', result.stdout)

    def test_an_installed_package_is_updated_and_its_runners_move_onto_it(self):
        self.installed_package()
        result = self.install('update', '--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls('pi-bolt install'), [])
        self.assertEqual(self.calls('pi-bolt update'), [f'pi-bolt update {NEW}'])
        self.assertRegex(result.stdout, r'pi\s+(?:installed|current|updated)')

    def test_missing_pi_skill_reports_checkout_and_package_revisions(self):
        package = self.installed_package(only=['plan-with-me'])
        with patch.object(install_menu, 'pi_bolt_version'), patch.object(
                install_menu, 'pi_package', return_value=package), patch.object(
                install_menu, 'run_command', return_value=(0, '')), patch.object(
                install_menu, 'git_short_head', side_effect=lambda path: '12345678' if path == package else 'abcdef12'):
            with self.assertRaisesRegex(OSError, 'package at 12345678, installer at abcdef12.*upstream main'):
                install_menu.install_pi_package(install_menu.Output('never', 0))

    def test_unreadable_pi_inventory_permits_refresh_but_cannot_prove_success(self):
        with patch.object(install_menu, 'skill_folders', return_value=None):
            self.assertEqual(install_menu.missing_package_skills(self.home), [])
            with self.assertRaisesRegex(OSError, 'cannot verify Kit skill inventory'):
                install_menu.missing_package_skills(self.home, verify=True)

    def test_selection_never_widens_on_empty_repeated_or_menu_flags(self):
        for args in (('--only', ''), ('--skip', 'orbi,'), ('--only', 'tx,,pi'), ('--on', 'tx')):
            with self.subTest(args=args):
                result = self.install('--dry-run', *args)
                self.assertEqual(result.returncode, 2)
                self.assertNotIn('Selected:', result.stdout)
        for args in (('--only', 'tx', '--only', 'pi, codex', '--skip', 'codex'),
                     ('--only', 'tx,pi,orbi,codex', '--skip', 'orbi', '--skip', 'codex')):
            result = self.install('--dry-run', *args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Selected: pi, tx\n', result.stdout)
        result = self.install('--menu', '--dry-run', '--only', 'pi,tx', '--skip', 'pi',
                              stdin='a\n\n', env={'KIT_INSTALL_UI': 'text'})
        self.assertIn('Selected: tx\n', result.stdout)
        self.assertEqual(self.calls(), [])

    def test_lock_alias_does_not_truncate_another_file(self):
        target = self.home / 'existing'
        lock = self.home / '.local/bin.kit-install.lock'
        for kind in ('symlink', 'hardlink'):
            with self.subTest(kind=kind):
                target.write_text('keep')
                if kind == 'symlink':
                    lock.symlink_to(target)
                else:
                    lock.hardlink_to(target)
                result = self.install('--only', 'tx')
                lock.unlink()
                self.assertEqual(target.read_text(), 'keep')
                self.assertEqual(result.returncode, 1)
                self.assertIn('installer lock', result.stdout)
                self.assertNotIn('Traceback', result.stderr)

    def test_menu_toggles_items_and_needs_a_terminal(self):
        result = self.install('--dry-run', '--menu', stdin='3 5 6\n\n', env={'KIT_INSTALL_UI': 'text'})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('[x] 2 Kit package for Pi', result.stdout)
        self.assertRegex(result.stdout, r'tx\s+skipped\s+not chosen')
        self.assertRegex(result.stdout, r'pi\s+planned')
        self.assertEqual(self.calls('pi-bolt install'), [])  # a dry run runs nothing
        self.assertIn('no terminal for the menu', self.install('--menu').stderr)

    def test_menu_end_of_input_cancels_without_a_traceback(self):
        for stdin in ('', '3\n'):  # closed input at once, or after a toggle
            with self.subTest(stdin=stdin):
                result = self.install('--dry-run', '--menu', stdin=stdin, env={'KIT_INSTALL_UI': 'text'})
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('Nothing installed.', result.stdout)
                self.assertNotIn('Traceback', result.stdout + result.stderr)
        self.assertEqual(self.calls('pi-bolt install'), [])

    def test_previews_do_not_create_or_change_a_lock_or_receipt(self):
        binary_dir = self.home / '.local/bin'
        lock_path = binary_dir.with_name('bin.kit-install.lock')
        report = self.home / 'preview.jsonl'
        env = {'KIT_INSTALL_REPORT': str(report), 'KIT_INSTALL_UI': 'text'}

        def previews():
            before = {p.relative_to(self.home): p.read_bytes() if p.is_file() else None
                      for p in self.home.rglob('*')}
            for args, stdin in ((('--only', 'tx', '--dry-run'), None),
                                (('--list',), None),
                                (('--menu', '--dry-run', '--only', 'tx'), '\n'),
                                (('--menu',), 'q\n')):
                with self.subTest(args=args, held=lock_path.exists()):
                    result = self.install(*args, stdin=stdin, env=env)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            after = {p.relative_to(self.home): p.read_bytes() if p.is_file() else None
                     for p in self.home.rglob('*')}
            self.assertEqual(after, before)
            self.assertFalse(report.exists())

        previews()
        self.assertFalse(lock_path.exists())
        # Preview also succeeds while another writer actually owns the lock.
        with lock_path.open('w') as lock:
            lock.write(f'{os.getpid()}\n')
            lock.flush()
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            previews()

    def test_installer_lock_is_released_on_exception_and_old_metadata_is_not_ownership(self):
        import contextlib
        import io

        def interrupt():
            raise KeyboardInterrupt()

        item = install_menu.Item('fixture', 'Fixture', steps=[install_menu.Step('interrupt', run=interrupt)])
        output = install_menu.Output('never', 0)
        lock_path = (self.home / '.local/bin.kit-install.lock')
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(KeyboardInterrupt):
            install_menu.install([item], {'fixture'}, output=output)
        inode = lock_path.stat().st_ino
        # Model a dead installer's metadata without deleting its persistent inode.
        lock_path.write_text('999999999\n')
        item.steps = [install_menu.Step('finish', run=lambda: 'done')]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(install_menu.install([item], {'fixture'}, output=output), 0)
        self.assertEqual(lock_path.stat().st_ino, inode)
        self.assertEqual(lock_path.read_text(), f'{os.getpid()}\n')
        with lock_path.open() as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_a_second_install_run_does_not_share_the_receipt(self):
        self.claude_host(mutation='''
if [[ "$*" == "plugin marketplace add TrebuchetDynamics/kit" ]]; then
    printf 'installer holding: '
    read -r answer
    test "$answer" = continue || exit 9
fi
''')
        report = self.home / 'install.jsonl'
        # Exercise a custom destination too; the lock belongs to the deployment,
        # not the source checkout, selected component, or receipt filename.
        binary_dir = self.home / 'custom/bin'
        env = {**self.env, 'KIT_INSTALL_REPORT': str(report),
               'KIT_BIN_DIR': str(binary_dir)}
        with subprocess.Popen(['bash', str(INSTALL), '--only', 'claude'], env=env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT) as first:
            seen = b''
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(first.stdout, selectors.EVENT_READ)
                    deadline = time.monotonic() + 10
                    while b'installer holding: ' not in seen:
                        remaining = deadline - time.monotonic()
                        self.assertGreater(remaining, 0, seen.decode(errors='replace'))
                        self.assertTrue(selector.select(timeout=remaining), seen.decode(errors='replace'))
                        chunk = os.read(first.stdout.fileno(), 4096)
                        self.assertTrue(chunk, seen.decode(errors='replace'))
                        seen += chunk
                before = report.read_bytes()
                calls = self.calls()
                second = subprocess.run(['bash', str(INSTALL), '--only', 'tx', '--quiet'],
                                        env=env, capture_output=True, text=True, timeout=5)
                self.assertEqual(report.read_bytes(), before, 'second run changed the active receipt')
                self.assertEqual(second.returncode, 1, second.stdout + second.stderr)
                self.assertIn(f'PID {first.pid}', second.stdout + second.stderr)
                self.assertIn(str(binary_dir.with_name('bin.kit-install.lock')), second.stdout + second.stderr)
                self.assertEqual(self.calls(), calls)
                self.assertFalse((binary_dir / 'tx').exists())
                first.stdin.write(b'continue\n')
                first.stdin.flush()
                tail, _ = first.communicate(timeout=10)
                self.assertEqual(first.returncode, 0, (seen + tail).decode(errors='replace'))
                expected = b''.join((json.dumps({'item': key, 'status': status, 'exit': code}) + '\n').encode()
                                    for key, status, code in [
                                        ('pi-bolt', 'skipped', None), ('pi', 'skipped', None),
                                        ('tx', 'skipped', None), ('ladybird', 'skipped', None),
                                        ('claude', 'installed', 0), ('codex', 'skipped', None),
                                        ('opencode', 'skipped', None),
                                        ('orbi', 'skipped', None), ('services', 'installed', 0)])
                self.assertEqual(b''.join((json.dumps({k: row[k] for k in ('item', 'status', 'exit')}) + '\n').encode()
                                         for row in map(json.loads, report.read_text().splitlines())), expected)
                # The same entry point succeeds after the holder finishes.
                repaired = self.install('--only', 'tx', '--quiet', env=env)
                self.assertEqual(repaired.returncode, 0, repaired.stdout + repaired.stderr)
                self.assertTrue((binary_dir / 'tx').is_file())
            finally:
                if first.poll() is None:
                    first.kill()
                    first.wait(timeout=5)

    def test_failed_steps_remain_failures_even_when_output_says_already(self):
        self.fake('claude', LOGGING + 'echo "boom: no network" >&2; exit 1\n')
        self.fake('codex', LOGGING + 'echo "marketplace already added" >&2; exit 4\n')
        report = self.home / 'install.jsonl'
        result = self.install('--full', '--skip', 'pi', '-q',
                              env={'KIT_INSTALL_REPORT': str(report)})
        self.assertEqual(result.returncode, 1)
        import json
        rows = {r['item']: r for r in map(json.loads, report.read_text().splitlines())}
        self.assertEqual(rows['claude'], {'item': 'claude', 'status': 'failed', 'exit': 1})
        self.assertEqual(rows['codex'], {'item': 'codex', 'status': 'failed', 'exit': 4})
        self.assertEqual({k: rows['tx'][k] for k in ('item', 'status', 'exit')}, {'item': 'tx', 'status': 'installed', 'exit': 0})
        self.assertRegex(result.stdout, r'claude\s+failed.*boom: no network')
        self.assertRegex(result.stdout, r'codex\s+failed.*marketplace already added')
        self.assertIn('unknown item(s): nope', self.install('--only', 'nope').stderr)
        (self.bin / 'codex').unlink()
        self.install('--full', '--skip', 'pi', '-q',
                     env={'KIT_INSTALL_REPORT': str(report)})
        rows = {r['item']: r for r in map(json.loads, report.read_text().splitlines())}
        self.assertEqual(rows['codex'], {'item': 'codex', 'status': 'skipped', 'exit': None})

    def test_failed_marketplace_update_preserves_plugin_and_continues_other_hosts(self):
        self.claude_host(mutation='''
if [[ "$*" == "plugin marketplace update kit" ]]; then
    echo "fixture marketplace unavailable" >&2
    exit 23
fi
''')
        report = self.home / 'install.jsonl'
        result = self.install('--only', 'claude,codex', '-q',
                              env={'KIT_INSTALL_REPORT': str(report)})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(self.calls('claude'), [
            'claude plugin list --json',
            'claude plugin marketplace add TrebuchetDynamics/kit',
            'claude plugin list --json',
            'claude plugin marketplace update kit',
            'claude plugin list --json'])
        self.assertIn('codex plugin add kit@kit-marketplace', self.calls('codex'))
        import json
        rows = {row['item']: row for row in map(json.loads, report.read_text().splitlines())}
        self.assertEqual(rows['claude'], {'item': 'claude', 'status': 'failed', 'exit': 23})
        self.assertEqual({k: rows['codex'][k] for k in ('item', 'status', 'exit')}, {'item': 'codex', 'status': 'installed', 'exit': 0})

    def test_step_exceptions_stop_only_the_failed_component(self):
        import contextlib
        import io
        for failure in ('missing executable', 'callable OS error', 'callable subprocess error'):
            with self.subTest(failure=failure):
                dependent, independent = [], []
                def fail():
                    if failure == 'callable OS error':
                        raise OSError('fixture denied')
                    raise subprocess.CalledProcessError(7, 'fixture')
                step = (install_menu.Step('missing executable', [str(self.home / 'absent')])
                        if failure == 'missing executable' else install_menu.Step('failed callable', run=fail))
                items = [install_menu.Item('failed', 'Failed component', steps=[step,
                             install_menu.Step('dependent step', run=lambda: dependent.append('ran') or 'ok')]),
                         install_menu.Item('other', 'Independent component', steps=[
                             install_menu.Step('independent step', run=lambda: independent.append('ran') or 'ok')])]
                with contextlib.redirect_stdout(io.StringIO()):
                    code = install_menu.install(items, {'failed', 'other'}, output=install_menu.Output('never', 0))
                self.assertEqual(code, 1)
                self.assertEqual(dependent, [])
                self.assertEqual(independent, ['ran'])

    def test_a_failed_step_stops_dependent_steps_and_preserves_failure_receipt(self):
        import contextlib
        import io
        import json
        from unittest.mock import patch
        attempts = self.home / 'attempts'
        report = self.home / 'install.jsonl'
        continued = []
        script = (f'from pathlib import Path; p = Path({str(attempts)!r}); '
                  'p.write_text(p.read_text() + "x" if p.exists() else "x"); '
                  'print("changed since preflight"); raise SystemExit(23)')
        item = install_menu.Item('retry', 'Retry fixture', steps=[
            install_menu.Step('failing command', [sys.executable, '-c', script]),
            install_menu.Step('dependent step', run=lambda: continued.append('ran') or 'ok')])
        with patch.dict(os.environ, KIT_INSTALL_REPORT=str(report)), contextlib.redirect_stdout(io.StringIO()):
            code = install_menu.install([item], {'retry'}, output=install_menu.Output('never', 0))
        self.assertEqual(code, 1)
        self.assertEqual(attempts.read_text(), 'x')  # never retried
        self.assertEqual(continued, [])
        rows = [json.loads(line) for line in report.read_text().splitlines()]
        self.assertEqual(rows[0], {'item': 'retry', 'status': 'failed', 'exit': 23})
        self.assertEqual({k: rows[1][k] for k in ('item', 'status', 'exit')}, {'item': 'services', 'status': 'installed', 'exit': 0})

    def test_full_selects_all_hosts_and_bundled_skills(self):
        self.fake('opencode', LOGGING + 'exit 0\n')
        result = self.install('--full', '--dry-run')
        self.assertEqual(result.returncode, 0, result.stderr)
        for key in ('pi', 'tx', 'ladybird', 'claude', 'codex', 'opencode', 'orbi'):
            self.assertRegex(result.stdout, rf'{key}\s+planned')
        self.assertIn('codex plugin add kit@kit-marketplace', result.stdout)
        self.assertIn(str(ROOT / 'adapters/opencode/install.py'), result.stdout)
        self.assertEqual(self.calls('codex'), [])

    def test_explicit_missing_host_fails_but_other_items_continue(self):
        (self.bin / 'claude').unlink()
        result = self.install('--only', 'claude,tx')
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertRegex(result.stdout, r'claude\s+failed.*claude not found')
        self.assertTrue((self.home / '.local/bin/tx').is_file())

    def test_default_output_shows_both_child_streams(self):
        self.codex_registry(mutation='echo "skill stdout"; echo "skill stderr" >&2')
        result = self.install('--only', 'codex')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('skill stdout', result.stdout)
        self.assertIn('skill stderr', result.stdout)
        self.assertIn('[1/1]', result.stdout)
        self.assertNotIn('\x1b[', result.stdout)

    def test_verbose_prints_commands_and_quiet_keeps_failure_details(self):
        self.codex_registry(mutation='echo "registered skills"')
        result = self.install('--only', 'codex', '--verbose')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('$ codex plugin add', result.stdout)
        self.assertIn('registered skills', result.stdout)
        result = self.install('--only', 'codex', '--quiet')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('registered skills', result.stdout)
        self.assertNotIn('$ codex', result.stdout)
        self.assertRegex(result.stdout, r'codex\s+(?:installed|current|updated)')
        self.codex_registry(mutation='echo "failure context"; echo "failure cause" >&2; exit 4')
        result = self.install('--only', 'codex', '--quiet')
        self.assertEqual(result.returncode, 1)
        self.assertIn('failure context', result.stdout)
        self.assertIn('failure cause', result.stdout)
        self.assertIn('exit 4', result.stdout)

    def test_color_controls_and_no_color_environment(self):
        for args, env, colored in (
            (('--color', 'always'), {}, True),
            (('--color', 'never'), {}, False),
            ((), {'NO_COLOR': '1', 'TERM': 'xterm-256color'}, False),
            (('--color', 'always'), {'NO_COLOR': '1'}, True),
        ):
            with self.subTest(args=args, env=env):
                result = self.install('--full', '--dry-run', *args, env=env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual('\x1b[' in result.stdout, colored)

    def test_auto_color_uses_terminal_and_respects_opt_out(self):
        for env, colored in (({'TERM': 'xterm'}, True),
                             ({'TERM': 'dumb'}, False),
                             ({'TERM': 'xterm', 'NO_COLOR': '1'}, False)):
            with self.subTest(env=env):
                master, slave = pty.openpty()
                try:
                    result = subprocess.run(['bash', str(INSTALL), '--only', 'codex', '--dry-run'],
                                            env={**self.env, **env}, stdout=slave,
                                            stderr=subprocess.PIPE, timeout=10)
                    os.close(slave)
                    slave = None
                    chunks = []
                    while True:
                        try:
                            chunk = os.read(master, 4096)
                        except OSError:
                            break  # Linux PTY reports EIO when its writer closes.
                        if not chunk:
                            break
                        chunks.append(chunk)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(b'\x1b[' in b''.join(chunks), colored)
                finally:
                    os.close(master)
                    if slave is not None:
                        os.close(slave)

    def test_child_output_arrives_before_command_exits(self):
        # The child cannot finish until the parent receives its prompt.
        # A capture-until-exit implementation deadlocks this handshake.
        self.codex_registry(mutation='printf "waiting for input: "; read -r answer; '
                            'test "$answer" = continue || exit 9')
        with subprocess.Popen(['bash', str(INSTALL), '--only', 'codex'], env=self.env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
            seen = b''
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(proc.stdout, selectors.EVENT_READ)
                    # Only the fresh add, upgrade and plugin add prompt, not registry probes.
                    for _ in range(3):
                        pending = b''
                        while b'waiting for input: ' not in pending:
                            self.assertTrue(selector.select(timeout=5), seen.decode(errors='replace'))
                            chunk = os.read(proc.stdout.fileno(), 4096)
                            self.assertTrue(chunk, seen.decode(errors='replace'))
                            pending += chunk
                            seen += chunk
                        proc.stdin.write(b'continue\n')
                        proc.stdin.flush()
                tail, _ = proc.communicate(timeout=5)
                seen += tail
                self.assertEqual(proc.returncode, 0, seen.decode(errors='replace'))
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()

    def test_tx_moves_a_symlink_aside_instead_of_writing_through_it(self):
        elsewhere = self.home / 'other-checkout/tx'
        elsewhere.parent.mkdir()
        elsewhere.write_text('someone else\'s tx\n')
        (self.home / '.local/bin').mkdir(parents=True, exist_ok=True)
        (self.home / '.local/bin/tx').symlink_to(elsewhere)
        result = self.install('--only', 'tx')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(elsewhere.read_text(), 'someone else\'s tx\n')
        self.assertFalse((self.home / '.local/bin/tx').is_symlink())
        self.assertEqual((self.home / '.local/bin/tx').read_bytes(), (ROOT / 'tmux/tx').read_bytes())
        self.assertEqual(Path(os.readlink(self.home / '.local/state/kit/backups/tx.bak')), elsewhere)

    def test_tx_replacements_keep_only_the_newest_five_backups_off_path(self):
        command = self.home / '.local/bin/tx'
        command.parent.mkdir(parents=True, exist_ok=True)
        legacy = command.with_name('tx.bak')
        legacy.write_text('legacy backup\n')
        legacy.chmod(0o755)
        backups = self.home / '.local/state/kit/backups'
        # Continue past six to catch retention bugs when numbered slots disappear.
        for number in range(8):
            command.write_text(f'script {number}\n')
            command.chmod(0o755)
            result = self.install('--only', 'tx')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual({p.read_text() for p in backups.iterdir()},
                             {f'script {i}\n' for i in range(max(0, number - 4), number + 1)})
            self.assertEqual(list(command.parent.glob('tx.bak*')), [legacy])
            self.assertEqual(command.read_bytes(), (ROOT / 'tmux/tx').read_bytes())
        self.assertEqual(legacy.read_text(), 'legacy backup\n')
        self.assertTrue(os.access(legacy, os.X_OK))

    def test_tx_copy_failure_preserves_command_and_can_be_retried(self):
        command = self.home / '.local/bin/tx'
        old_tx = b'#!/bin/sh\necho old tx\n'
        command.write_bytes(old_tx)
        command.chmod(0o755)
        backup = self.home / '.local/state/kit/backups/tx.bak'
        args = ('--no-pull', '--only', 'tx', '--verbose')

        def fail_copy(_source, destination):
            destination.write_bytes(b'partial copy')
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

        output = io.StringIO()
        with patch.object(install_menu, 'HOME', self.home), \
             patch.object(install_menu.shutil, 'copy2', side_effect=fail_copy), \
             contextlib.redirect_stdout(output):
            code = install_menu.main(args)
        self.assertEqual(code, 1, output.getvalue())
        self.assertRegex(output.getvalue(), r'tx\s+failed')
        self.assertIn('[Errno 28] No space left on device', output.getvalue())
        self.assertEqual(command.read_bytes(), old_tx)
        self.assertTrue(os.access(command, os.X_OK))
        self.assertFalse(backup.exists())
        self.assertFalse(command.with_name('.tx.kit-new').exists())

        result = self.install(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'tx\s+(?:installed|current|updated)')
        self.assertIn(f'(the old one is {backup})', result.stdout.split('\nSummary:', 1)[1])
        self.assertEqual(backup.read_bytes(), old_tx)
        self.assertEqual(command.read_bytes(), (ROOT / 'tmux/tx').read_bytes())
        self.assertTrue(os.access(command, os.X_OK))

    def test_tx_backup_failure_preserves_command_and_can_be_repaired(self):
        command = self.home / '.local/bin/tx'
        command.parent.mkdir(parents=True, exist_ok=True)
        command.write_text('my old tx\n')
        blocker = self.home / '.local/state/kit/backups'
        blocker.parent.mkdir(parents=True)
        blocker.write_text('not a directory\n')
        result = self.install('--only', 'tx')
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'tx\s+failed')
        self.assertIn('File exists', result.stdout)
        self.assertIn(str(blocker), result.stdout)
        self.assertEqual(command.read_text(), 'my old tx\n')
        blocker.unlink()  # Repair the reported path and retry the same entry point.
        result = self.install('--only', 'tx')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(command.read_bytes(), (ROOT / 'tmux/tx').read_bytes())
        self.assertEqual((blocker / 'tx.bak').read_text(), 'my old tx\n')

    def test_tx_backups_support_cross_device_files_and_symlinks(self):
        for kind in ('file', 'symlink', 'dangling'):
            with self.subTest(kind=kind):
                folder = self.home / kind
                folder.mkdir()
                command, target = folder / 'tx', folder / 'target'
                if kind == 'file':
                    command.write_bytes(b'old command\n')
                    command.chmod(0o751)
                else:
                    if kind == 'symlink':
                        target.write_bytes(b'other checkout\n')
                    command.symlink_to(target)
                # Model the OS boundary, while exercising actual stdlib copy/link
                # and unlink operations on fixture files.
                cross_device = OSError(errno.EXDEV, 'cross-device link')
                with patch.object(install_menu.os, 'replace', side_effect=cross_device), \
                     patch.object(install_menu.os, 'rename', side_effect=cross_device):
                    backup = install_menu.set_aside(command, backup_dir=folder / 'backups')
                self.assertFalse(os.path.lexists(command))
                if kind == 'file':
                    self.assertEqual(backup.read_bytes(), b'old command\n')
                    self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o751)
                else:
                    self.assertTrue(backup.is_symlink())
                    self.assertEqual(os.readlink(backup), str(target))
                    if kind == 'symlink':
                        self.assertEqual(target.read_bytes(), b'other checkout\n')
                    else:
                        self.assertFalse(target.exists())

    def test_tx_failed_cross_device_copy_preserves_source_and_previous_backups(self):
        command = self.home / 'tx'
        command.write_bytes(b'original command\n')
        backups = self.home / 'backups'
        backups.mkdir()
        for number in range(5):
            (backups / f'tx.bak.{number}').write_text(f'previous {number}\n')
        before = {p.name: p.read_bytes() for p in backups.iterdir()}
        cross_device = OSError(errno.EXDEV, 'cross-device link')
        with patch.object(install_menu.os, 'replace', side_effect=cross_device), \
             patch.object(install_menu.os, 'rename', side_effect=cross_device), \
             patch.object(install_menu.shutil, 'copyfile', side_effect=OSError('copy failed')):
            with self.assertRaisesRegex(OSError, 'copy failed'):
                install_menu.set_aside(command, backup_dir=backups)
        self.assertEqual(command.read_bytes(), b'original command\n')
        self.assertEqual({p.name: p.read_bytes() for p in backups.iterdir()}, before)

    def test_a_filtered_pi_package_counts_as_installed(self):
        package = self.installed_package()
        self.fake_bolt(LOGGING + f'[ "$1" = --version ] && echo 1.4.0\n[ "$1" = list ] && printf "User packages:\\n  {NEW} (filtered)\\n    {package}\\n"\ntrue\n')
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls('pi-bolt install'), [])
        self.assertEqual(self.calls('pi-bolt update'), [f'pi-bolt update {NEW}'])

    def test_install_clears_empty_pi_filters_that_hide_skills_and_commands(self):
        settings = self.home / '.pi/agent/settings.json'
        settings.parent.mkdir(parents=True)
        other = {'source': 'npm:other', 'skills': []}
        settings.write_text(json.dumps({'packages': [
            {'source': NEW, 'skills': [], 'extensions': []},
            other,
        ]}))
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(settings.read_text())['packages'], [NEW, other])
        self.assertIn('enabled', result.stdout)

    def test_install_keeps_a_deliberate_partial_pi_filter(self):
        settings = self.home / '.pi/agent/settings.json'
        settings.parent.mkdir(parents=True)
        settings.write_text(json.dumps({'packages': [
            {'source': NEW, 'skills': ['+./adapters/skills'], 'extensions': []},
        ]}))
        result = self.install('--only', 'pi')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(settings.read_text())['packages'],
                         [{'source': NEW, 'skills': ['+./adapters/skills']}])

    def test_pi_agent_directory_override_is_honored(self):
        agent = self.home / 'custom-agent'
        agent.mkdir()
        settings = agent / 'settings.json'
        settings.write_text(json.dumps({'packages': [{'source': NEW, 'skills': []}]}))
        result = self.install('--only', 'pi', env={'PI_CODING_AGENT_DIR': str(agent)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(settings.read_text())['packages'], [NEW])
        self.assertFalse((self.home / '.pi/agent/settings.json').exists())

class PullCheckoutTests(unittest.TestCase):
    """install.sh first fast-forwards its own checkout (owner request 2026-10-21)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.origin, self.clone, self.other = base / 'origin.git', base / "clone with 'quote", base / 'other'
        run = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True, timeout=10)
        run('git', 'init', '-q', '--bare', '-b', 'main', str(self.origin))
        for repo in (self.clone, self.other):
            run('git', 'clone', '-q', str(self.origin), str(repo))
            run('git', '-C', str(repo), 'config', 'user.email', 'o@example.invalid')
            run('git', '-C', str(repo), 'config', 'user.name', 'O')
        (self.other / 'f').write_text('1')
        (self.other / 'g').write_text('base\n')
        (self.other / '.gitignore').write_text('ignored\n')
        run('git', '-C', str(self.other), 'add', '-A')
        run('git', '-C', str(self.other), 'commit', '-qm', 'one')
        run('git', '-C', str(self.other), 'push', '-q', 'origin', 'main')
        run('git', '-C', str(self.clone), 'pull', '-q')
        (self.other / 'f').write_text('2')
        run('git', '-C', str(self.other), 'commit', '-qam', 'two')
        run('git', '-C', str(self.other), 'push', '-q', 'origin', 'main')
        self.run_git = run

    def head(self, repo):
        return self.run_git('git', '-C', str(repo), 'rev-parse', 'HEAD').stdout

    def test_source_linked_codex_pull_restarts_once_for_both_entrypoints(self):
        # The supported local marketplace consumes this very checkout. Pull must
        # not erase its installed baseline, even when the installer re-executes.
        self.clone = Path(self.tmp.name) / 'source'
        self.run_git('git', 'clone', '-q', str(self.origin), str(self.clone))
        scripts = self.other / 'scripts'
        scripts.mkdir()
        shutil.copy2(ROOT / 'scripts/install_menu.py', scripts / 'install_menu.py')
        shutil.copy2(ROOT / 'scripts/checkout_lock.py', scripts / 'checkout_lock.py')
        shutil.copy2(INSTALL, self.other / 'install.sh')
        manifest = self.other / '.agents/plugins/marketplace.json'
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps({'name': 'kit-marketplace', 'plugins': [{'name': 'kit'}]}))
        (self.other / 'SKILL.md').write_text('old payload')
        self.run_git('git', '-C', str(self.other), 'add', '.')
        self.run_git('git', '-C', str(self.other), 'commit', '-qm', 'installed source')
        self.run_git('git', '-C', str(self.other), 'push', '-q')
        self.git('pull', '--ff-only')
        base = Path(self.tmp.name)
        home, binary = base / 'home', base / 'bin'
        home.mkdir()
        binary.mkdir()
        log, report = base / 'calls', base / 'report.jsonl'
        source = {'sourceType': 'local', 'source': str(self.clone)}
        marketplace = {'name': 'kit-marketplace', 'root': str(self.clone), 'marketplaceSource': source}
        plugin = {'pluginId': 'kit@kit-marketplace', 'name': 'kit', 'marketplaceName': 'kit-marketplace',
                  'installed': True, 'enabled': True, 'source': {'source': 'local', 'path': str(self.clone)},
                  'marketplaceSource': source}
        codex = binary / 'codex'
        codex.write_text('#!/usr/bin/env python3\nimport json, os, sys\n'
                         'with open(os.environ["CALLS"], "a") as f: f.write("codex " + " ".join(sys.argv[1:]) + "\\n")\n'
                         'if sys.argv[1:] == ["plugin", "marketplace", "list", "--json"]: print(' +
                         repr(json.dumps({'marketplaces': [marketplace]})) + ')\n'
                         'elif sys.argv[1:3] == ["plugin", "list"]: print(' +
                         repr(json.dumps({'available': [], 'installed': [plugin]})) + ')\n')
        codex.chmod(0o755)
        ctl = binary / 'systemctl'
        ctl.write_text('#!/usr/bin/env python3\nimport os, sys\n'
                       'with open(os.environ["CALLS"], "a") as f: f.write("systemctl " + " ".join(sys.argv[1:]) + "\\n")\n'
                       'if "list-units" in sys.argv: print("kit-codex.service loaded active running Codex")\n'
                       'elif "show" in sys.argv: print(' + repr(f'ExecStart={{ path=/usr/bin/codex ; argv[]=/usr/bin/codex --plugin {self.clone}/SKILL.md ; }}') + ')\n')
        ctl.chmod(0o755)
        env = {'PATH': str(binary) + os.pathsep + os.environ['PATH'], 'HOME': str(home),
               'KIT_BIN_DIR': str(binary), 'CALLS': str(log), 'KIT_INSTALL_REPORT': str(report)}
        for command in ([], ['update']):
            with self.subTest(command=command):
                before_head = self.head(self.clone).strip()
                (self.other / 'SKILL.md').write_text('new payload ' + repr(command))
                self.run_git('git', '-C', str(self.other), 'commit', '-qam', 'payload advance')
                self.run_git('git', '-C', str(self.other), 'push', '-q')
                log.write_text('')
                args = ['./install.sh', *command, '--only', 'codex', '--quiet']
                preview = subprocess.run([*args, '--dry-run'], cwd=self.clone, env=env,
                                         capture_output=True, text=True, timeout=30)
                self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
                self.assertEqual(log.read_text(), '')
                self.assertEqual(self.head(self.clone).strip(), before_head)
                for expected in ('changed', 'unchanged'):
                    result = subprocess.run(args, cwd=self.clone, env=env, capture_output=True,
                                            text=True, timeout=30)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    rows = {r['item']: r for r in map(json.loads, report.read_text().splitlines())}
                    self.assertEqual(rows['codex']['change'], expected, result.stdout)
                    evidence = rows['codex']['evidence']
                    if expected == 'changed':
                        self.assertNotEqual(evidence['before']['inputs'], evidence['after']['inputs'])
                    else:
                        self.assertEqual(evidence['before']['inputs'], evidence['after']['inputs'])
                self.assertEqual((self.clone / 'SKILL.md').read_text(), (self.other / 'SKILL.md').read_text())
                self.assertEqual(log.read_text().splitlines().count('systemctl --user try-restart kit-codex.service'), 1)
                self.assertEqual(log.read_text().splitlines().count('codex plugin marketplace list --json'), 6)
                self.assertEqual(self.git('status', '--porcelain'), '')
                # Stash-only source repair must also retain the consumed dirty bytes.
                log.write_text('')
                (self.clone / 'SKILL.md').write_text('local damaged content')
                for expected in ('changed', 'unchanged'):
                    repaired = subprocess.run(args, cwd=self.clone, env=env, capture_output=True,
                                              text=True, timeout=30)
                    self.assertEqual(repaired.returncode, 0, repaired.stdout + repaired.stderr)
                    rows = {r['item']: r for r in map(json.loads, report.read_text().splitlines())}
                    self.assertEqual(rows['codex']['change'], expected, repaired.stdout)
                self.assertEqual(log.read_text().splitlines().count('systemctl --user try-restart kit-codex.service'), 1)
                self.assertTrue(self.stashes())
                self.assertEqual(self.git('status', '--porcelain'), '')

    def test_ignored_collision_stops_before_install_and_preserves_local_bytes(self):
        self.installer_fixture()
        (self.other / 'ignored').write_bytes(b'upstream')
        for args in (('add', '-f', 'ignored'), ('commit', '-qm', 'start tracking'), ('push', '-q')):
            self.run_git('git', *args, cwd=self.other)
        before = self.head(self.clone)
        for dirty in (False, True):
            with self.subTest(dirty=dirty):
                if dirty:
                    self.dirty()
                (self.clone / 'ignored').write_bytes(b'local')
                self.trace.write_text('')
                result = self.entry('--only', 'tx', '--quiet')
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertEqual([e[0] for e in self.events()], ['load'])
                self.assertEqual(self.head(self.clone), before)
                self.assertEqual((self.clone / 'ignored').read_bytes(), b'local')
                self.assertIn('ignored', result.stdout)
                self.assertIn('retry', result.stdout)
                self.assertEqual(len(self.stashes()), int(dirty))
                if dirty:
                    saved, = self.stashes()
                    self.assertIn(saved, result.stdout)
                    self.assertEqual(self.git('show', saved + '^3:untracked'), 'saved')
                    self.assertEqual(self.git('show', saved + '^2:g'), 'staged')

    def test_follows_configured_remote_and_branch_with_harmless_ignored_file(self):
        self.git('remote', 'rename', 'origin', 'team')
        self.run_git('git', 'push', '-q', 'origin', 'HEAD:refs/heads/stable', cwd=self.other)
        self.git('fetch', '-q', 'team')
        self.git('branch', '--set-upstream-to=team/stable')
        (self.other / 'g').write_text('stable only')
        self.run_git('git', 'commit', '-qam', 'stable release', cwd=self.other)
        self.run_git('git', 'push', '-q', 'origin', 'HEAD:refs/heads/stable', cwd=self.other)
        (self.clone / 'ignored').write_text('kept')
        self.assertTrue(install_menu.pull_checkout(self.clone, write=lambda _: None))
        self.assertEqual(self.head(self.clone), self.head(self.other))
        self.assertEqual((self.clone / 'ignored').read_text(), 'kept')

    def test_mismatched_fetch_head_cannot_advance_the_checkout(self):
        before = self.head(self.clone)
        def run(args, **kwargs):
            result = subprocess.run(args, **kwargs)
            if args[3] == 'fetch':
                (self.clone / '.git/FETCH_HEAD').write_text(before)
            return result
        with self.assertRaisesRegex(RuntimeError, 'FETCH_HEAD'):
            install_menu.pull_checkout(self.clone, run=run)
        self.assertEqual(self.head(self.clone), before)

    def test_deleted_remote_branch_cannot_advance_from_stale_tracking_ref(self):
        before = self.head(self.clone)
        self.git('fetch', 'origin')
        self.assertNotEqual(self.git('rev-parse', '@{u}'), before.strip())
        self.run_git('git', '-C', str(self.origin), 'update-ref', '-d', 'refs/heads/main')
        with self.assertRaisesRegex(RuntimeError, 'fetch'):
            install_menu.pull_checkout(self.clone)
        self.assertEqual(self.head(self.clone), before)

    def test_a_clean_checkout_behind_its_upstream_is_fast_forwarded(self):
        self.record_writer(os.getppid())
        said, commands = [], []
        def run(args, **kwargs):
            commands.append(args[3:])
            return subprocess.run(args, **kwargs)
        self.assertTrue(install_menu.pull_checkout(self.clone, write=said.append, run=run))
        self.assertEqual(self.head(self.clone), self.head(self.other))
        self.assertIn('Updated this checkout', said[0])
        (self.clone / 'ignored').write_text('do not stash')
        self.assertFalse(install_menu.pull_checkout(self.clone, write=said.append, run=run))
        self.assertEqual(len(said), 1)
        updates = [cmd for cmd in commands if cmd[0] in ('pull', 'fetch', 'merge')]
        self.assertEqual([cmd[0] for cmd in updates], ['fetch', 'merge'] * 2)
        for merge in updates[1::2]:
            self.assertIn('--no-autostash', merge)
            self.assertIn('--ff-only', merge)
            self.assertIn('--no-overwrite-ignore', merge)
            self.assertEqual(merge[-1], self.head(self.other).strip())
        self.assertFalse(any(cmd[:2] == ['stash', 'push'] for cmd in commands))
        self.assertEqual(self.stashes(), [])
        self.assertEqual((self.clone / 'ignored').read_text(), 'do not stash')

    def git(self, *args):
        return self.run_git('git', '-C', str(self.clone), *args).stdout.strip()

    def dirty(self):
        (self.clone / 'g').write_text('staged\n')
        self.git('add', 'g')
        (self.clone / 'g').write_text('staged\nunstaged\n')
        (self.clone / 'untracked').write_text('saved\n')
        (self.clone / 'ignored').write_text('kept\n')

    def stashes(self):
        return self.git('stash', 'list', '--format=%H').splitlines()

    def record_writer(self, pid):
        _, started, _ = checkout_lock.process(pid)
        checkout_lock.write(self.clone / '.git', {'session': 'fixture-writer', 'pid': pid,
                                                   'started': started, 'files': ['g']})

    def test_live_writer_blocks_stash_but_dead_writer_allows_it(self):
        self.dirty()
        before = (self.head(self.clone), self.stashes(), self.git('status', '--porcelain'))
        owner = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
        try:
            self.record_writer(owner.pid)
            with self.assertRaisesRegex(RuntimeError, r'fixture-writer.*wait.*commit.*--no-pull'):
                install_menu.pull_checkout(self.clone)
            self.assertEqual((self.head(self.clone), self.stashes(), self.git('status', '--porcelain')), before)
            self.assertEqual((self.clone / 'g').read_text(), 'staged\nunstaged\n')
        finally:
            owner.terminate()
            owner.wait(timeout=5)

        self.assertTrue(install_menu.pull_checkout(self.clone, write=lambda _: None))
        self.assertEqual(len(self.stashes()), 1)
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.head(self.clone), self.head(self.other))

    def test_local_changes_are_kept_in_an_object_addressed_stash(self):
        self.record_writer(os.getpid())  # a record for the installer itself does not block it
        (self.clone / 'older').write_text('old')
        self.git('stash', 'push', '--include-untracked', '-m', 'older')
        older = self.stashes()
        self.git('config', 'rebase.autoStash', 'true')
        self.git('config', 'merge.autoStash', 'true')
        self.dirty()
        said = []
        self.assertTrue(install_menu.pull_checkout(self.clone, write=said.append))
        saved, *rest = self.stashes()
        self.assertEqual(rest, older)
        self.assertIn('Kit installer', self.git('log', '-1', '--format=%s', saved))
        self.assertEqual(self.head(self.clone), self.head(self.other))
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual((self.clone / 'g').read_text(), 'base\n')
        self.assertFalse((self.clone / 'untracked').exists())
        self.assertEqual((self.clone / 'ignored').read_text(), 'kept\n')
        self.assertIn(saved, '\n'.join(said))
        restore = next(line for line in said if ' stash apply --index ' in line)
        self.assertEqual(shlex.split(restore), ['git', '-C', str(self.clone),
                                             'stash', 'apply', '--index', saved])
        self.assertFalse(install_menu.pull_checkout(self.clone, write=said.append))
        self.assertEqual(self.stashes(), [saved, *older])  # no empty stash on repeat
        (self.clone / 'newer').write_text('new')
        self.git('stash', 'push', '--include-untracked', '-m', 'newer')
        entries = self.stashes()
        self.run_git(*shlex.split(restore))
        self.assertEqual(self.git('show', ':g'), 'staged')
        self.assertEqual((self.clone / 'g').read_text(), 'staged\nunstaged\n')
        self.assertEqual((self.clone / 'untracked').read_text(), 'saved\n')
        self.assertEqual(self.stashes(), entries)  # apply did not remove any stash

    def test_stashing_requires_reexec_even_when_head_is_current(self):
        self.git('pull', '--ff-only')
        before = self.head(self.clone)
        for count, kind in enumerate(('untracked', 'staged', 'unstaged'), 1):
            with self.subTest(kind=kind):
                (self.clone / ('untracked' if kind == 'untracked' else 'g')).write_text(kind)
                if kind == 'staged':
                    self.git('add', 'g')
                self.assertTrue(install_menu.pull_checkout(self.clone, write=lambda _: None))
                self.assertEqual(self.head(self.clone), before)
                self.assertEqual(len(self.stashes()), count)

    def test_missing_upstream_aborts_before_stashing(self):
        self.dirty()
        self.git('branch', '--unset-upstream')
        for state in ('local-only', 'missing-ref', 'detached'):
            with self.subTest(state=state):
                if state == 'missing-ref':
                    self.git('branch', '--set-upstream-to=origin/main')
                    self.git('update-ref', '-d', 'refs/remotes/origin/main')
                if state == 'detached':
                    self.git('checkout', '--detach')
                with self.assertRaisesRegex(RuntimeError, 'upstream'):
                    install_menu.pull_checkout(self.clone)
                self.assertEqual(self.stashes(), [])
                self.assertEqual((self.clone / 'g').read_text(), 'staged\nunstaged\n')

    def test_unpacked_release_does_not_discover_a_parent_repository(self):
        unpacked = self.clone / 'release'
        unpacked.mkdir()
        before = self.head(self.clone)
        self.assertFalse(install_menu.pull_checkout(unpacked))
        self.assertEqual(self.head(self.clone), before)
        self.assertEqual(self.stashes(), [])
        (unpacked / '.git').write_text('gitdir: missing\n')
        with self.assertRaisesRegex(RuntimeError, 'git'):
            install_menu.pull_checkout(unpacked)

    def test_failures_abort_before_components_and_services(self):
        real_run = subprocess.run
        original_pull_checkout = install_menu.pull_checkout
        for failure in ('status', 'stash', 'empty-stash', 'stash-cleanup', 'still-dirty', 'fetch', 'merge'):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as tmp:
                repo = Path(tmp) / 'repo'
                self.run_git('git', 'clone', '-q', str(self.origin), str(repo))
                self.run_git('git', '-C', str(repo), 'config', 'user.email', 'o@example.invalid')
                self.run_git('git', '-C', str(repo), 'config', 'user.name', 'O')
                (repo / 'untracked').write_text('save me')
                stashed = False
                def run(args, **kwargs):
                    nonlocal stashed
                    operation = args[3]
                    if ((operation == failure and operation != 'stash') or
                            (operation == 'stash' and args[4] == 'push' and failure in ('stash', 'empty-stash')) or
                            (operation == 'status' and stashed and failure == 'still-dirty')):
                        code = 0 if failure in ('empty-stash', 'still-dirty') else 1
                        return subprocess.CompletedProcess(args, code, '?? remains' if code == 0 else '',
                                                           'fixture ' + failure)
                    result = real_run(args, **kwargs)
                    if operation == 'stash' and args[4] == 'push':
                        stashed = True
                        if failure == 'stash-cleanup':
                            return subprocess.CompletedProcess(args, 1, '', 'fixture cleanup failure')
                    return result
                env = {k: v for k, v in os.environ.items()
                       if k not in ('KIT_INSTALL_NO_PULL', 'KIT_INSTALL_PULLED')}
                with patch.dict(os.environ, env, clear=True), patch.object(install_menu, 'ROOT', repo), \
                        patch.object(install_menu, 'BIN', Path(tmp) / 'bin'), \
                        patch.object(os, 'execvpe', side_effect=AssertionError('unexpected re-exec')), \
                        patch.object(install_menu, 'pull_checkout',
                                     side_effect=lambda *a, **kw: original_pull_checkout(*a, run=run, **kw)), \
                        patch.object(install_menu, 'items') as components, \
                        patch.object(install_menu, 'restart_services') as restart:
                    self.assertEqual(install_menu.main(['--quiet']), 1)
                    components.assert_not_called()
                    restart.assert_not_called()
                saved = self.run_git('git', '-C', str(repo), 'stash', 'list', '--format=%H').stdout.splitlines()
                self.assertEqual(len(saved), int(failure in ('fetch', 'merge', 'stash-cleanup', 'still-dirty')))

    def test_diverged_history_keeps_stash_and_refuses_install(self):
        self.git('config', 'pull.rebase', 'true')  # --ff-only must still refuse rewriting commits
        (self.clone / 'local-commit').write_text('local')
        self.git('add', 'local-commit')
        self.git('commit', '-qm', 'local commit')
        before = self.head(self.clone)
        self.dirty()
        said = []
        with self.assertRaisesRegex(RuntimeError, 'git merge'):
            install_menu.pull_checkout(self.clone, write=said.append)
        self.assertEqual(self.head(self.clone), before)
        saved, = self.stashes()
        self.assertIn(saved, '\n'.join(said))
        self.assertTrue(any('stash apply --index' in line for line in said))

    def test_pull_failure_after_stash_reports_recovery(self):
        self.dirty()
        self.git('remote', 'set-url', 'origin', str(self.clone / 'missing-origin'))
        said = []
        with self.assertRaisesRegex(RuntimeError, 'git fetch'):
            install_menu.pull_checkout(self.clone, write=said.append)
        saved, = self.stashes()
        self.assertIn(saved, '\n'.join(said))
        self.assertEqual(self.git('status', '--porcelain'), '')

    def installer_fixture(self):
        """Real shell/Python entry point and dispatcher; only components/services are fake."""
        scripts = self.other / 'scripts'
        scripts.mkdir()
        source = (ROOT / 'scripts/install_menu.py').read_text()
        fixture = r'''FIXTURE_VERSION = 'clean-v1'
def fixture_trace(event):
    with open(os.environ['FIXTURE_TRACE'], 'a') as stream:
        stream.write(json.dumps([event, FIXTURE_VERSION, sys.argv[1:],
                                 os.environ.get('KIT_INSTALL_PULLED', '')]) + '\n')
fixture_trace('load')
if os.environ.get('KIT_INSTALL_PULLED'):
    # Probe before main can reacquire a lock on the new revision.
    lock_path = BIN.with_name(BIN.name + '.kit-install.lock')
    with lock_path.open() as probe:
        try:
            fcntl.flock(probe, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            raise AssertionError('installer lock was not held across re-exec')
def fixture_component():
    fixture_trace('component')
    return 'fixture installed'
def installed_baseline(*args, **kwargs):
    return {}  # never query real host CLIs from this fixture
def items(*args, **kwargs):
    return [Item('tx', 'fixture', steps=[Step('fixture component', run=fixture_component)])]
def restart_services(output, observations=None, settled=None):
    fixture_trace('restart')
    return 'fixture restarted'

'''
        (scripts / 'install_menu.py').write_text(source.replace("if __name__ == '__main__':",
                                                              fixture + "if __name__ == '__main__':"))
        shutil.copy2(ROOT / 'scripts/checkout_lock.py', scripts / 'checkout_lock.py')
        shutil.copy2(INSTALL, self.other / 'install.sh')
        self.run_git('git', '-C', str(self.other), 'add', '.')
        self.run_git('git', '-C', str(self.other), 'commit', '-qm', 'installer fixture')
        self.run_git('git', '-C', str(self.other), 'push', '-q')
        self.git('pull', '--ff-only')
        base = Path(self.tmp.name)
        self.trace = base / 'trace.jsonl'
        self.entry_env = {'PATH': os.environ['PATH'], 'HOME': str(base / 'home'),
                          'KIT_BIN_DIR': str(base / 'bin'), 'FIXTURE_TRACE': str(self.trace),
                          'LANG': 'C.UTF-8',
                          # Identical edits can produce the same stash object within one second.
                          'GIT_AUTHOR_DATE': '2000-01-01T00:00:00+00:00',
                          'GIT_COMMITTER_DATE': '2000-01-01T00:00:00+00:00'}

    def entry(self, *args, env=None):
        return subprocess.run(['./install.sh', *args], cwd=self.clone, capture_output=True,
                              text=True, timeout=20, env={**self.entry_env, **(env or {})})

    def events(self):
        return [json.loads(line) for line in self.trace.read_text().splitlines()]

    def test_live_writer_allows_stash_after_recorded_files_are_clean(self):
        self.installer_fixture()
        (self.other / 'f').write_text('upstream advanced')
        self.run_git('git', '-C', str(self.other), 'commit', '-qam', 'advance')
        self.run_git('git', '-C', str(self.other), 'push', '-q')
        (self.clone / 'g').write_text('writer edit\n')
        (self.clone / 'untracked').write_text('unrelated edit\n')
        # This test process stays alive while the installer runs as a child.
        _, started, _ = checkout_lock.process(os.getpid())
        checkout_lock.write(self.clone / '.git', {'session': 'fixture-writer', 'pid': os.getpid(),
                                                   'started': started, 'files': ['g'],
                                                   'touched': time.time() - checkout_lock.GRACE - 1})
        before = (self.head(self.clone), self.stashes(), self.git('status', '--porcelain'))
        args = ('update', '--only', 'tx', '--quiet')
        blocked = self.entry(*args)
        self.assertEqual(blocked.returncode, 1, blocked.stdout + blocked.stderr)
        self.assertIn("interactive writer session 'fixture-writer' holds the checkout", blocked.stdout)
        self.assertIn('retry with --no-pull', blocked.stdout)
        self.assertEqual((self.head(self.clone), self.stashes(), self.git('status', '--porcelain')), before)
        self.assertEqual([event[0] for event in self.events()], ['load'])

        self.git('restore', 'g')
        self.trace.write_text('')
        result = self.entry(*args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        saved, = self.stashes()
        self.assertIn(f'Kept local changes in Kit installer stash {saved}', result.stdout)
        self.assertEqual(self.git('show', f'{saved}^3:untracked'), 'unrelated edit')
        self.assertEqual(self.head(self.clone), self.head(self.other))
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertIn('Summary:', result.stdout)
        self.assertEqual([event[0] for event in self.events()], ['load', 'load', 'component', 'restart'])

    def test_stash_report_is_silent_without_installer_stashes(self):
        self.installer_fixture()
        clean = self.entry('--only', 'tx', '--quiet')
        self.assertEqual(clean.returncode, 0, clean.stdout + clean.stderr)
        self.assertNotIn('stash', clean.stdout)
        (self.clone / 'f').write_text('manual edit')
        self.git('stash', 'push', '-m', 'manual note: Kit installer: local changes before pull (123)')
        manual = self.entry('--only', 'tx', '--quiet')
        self.assertEqual(manual.returncode, 0, manual.stdout + manual.stderr)
        self.assertNotIn('stash', manual.stdout)
        self.assertEqual(len(self.stashes()), 1)

    def test_stash_report_checks_post_pull_head_and_preserves_mixed_stash_list(self):
        self.installer_fixture()
        prefix = 'Kit installer: local changes before pull'
        contents = 'first\nsecond\nthird\nfourth\nfifth\n'
        (self.other / 'g').write_text(contents)
        self.run_git('git', '-C', str(self.other), 'commit', '-qam', 'shared starting point')
        self.run_git('git', '-C', str(self.other), 'push', '-q')
        self.git('pull', '--ff-only')

        (self.clone / 'f').write_text('unmerged change')
        self.git('stash', 'push', '-m', f'{prefix} (1)')
        saved = self.stashes()[0]
        (self.clone / 'f').write_text('manual edit')
        self.git('stash', 'push', '-m', 'manual stash')
        manual = self.stashes()[0]
        untracked = 'saved settings\nfile.json'
        (self.clone / untracked).write_text('{}\n')
        (self.clone / 'g').write_text(contents.replace('first', 'local first'))
        self.git('add', 'g')
        self.git('stash', 'push', '-u', '-m', f'{prefix} (2)')
        upstream = self.stashes()[0]
        (self.other / untracked).write_text('{}\n')
        (self.other / 'f').write_text('conflicting upstream change')
        (self.other / 'g').write_text(contents.replace('first', 'local first').replace('fifth', 'new fifth'))
        self.run_git('git', '-C', str(self.other), 'add', '-A')
        self.run_git('git', '-C', str(self.other), 'commit', '-qm', 'integrate with other edits')
        self.run_git('git', '-C', str(self.other), 'push', '-q')

        result = self.entry('update', '--only', 'tx', '--quiet')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        summary, heading, report = result.stdout.partition('Kept Kit installer stashes:')
        self.assertTrue(heading, result.stdout)
        self.assertIn('Summary:', summary)
        self.assertIn(f'stash@{{0}} {upstream} — already upstream', report)
        self.assertIn(f'stash@{{2}} {saved} — not upstream', report)
        self.assertNotIn(manual, report)
        drop = shlex.join(['git', '-C', str(self.clone), 'stash', 'drop', 'stash@{0}'])
        self.assertIn(drop, report)
        verify = shlex.join(['git', '-C', str(self.clone), 'stash', 'list', '--format=%gd %H'])
        self.assertIn(verify, report)
        self.assertIn(f'stash@{{0}} {upstream}', self.run_git(*shlex.split(verify)).stdout)
        self.assertEqual(report.count('stash drop'), 1)
        self.assertIn(shlex.join(['git', '-C', str(self.clone), 'stash', 'apply', '--index', saved]), report)
        show = shlex.join(['git', '-C', str(self.clone), 'stash', 'show', '--include-untracked', '--patch', upstream])
        self.assertIn(show, report)
        self.assertIn('+{}', self.run_git(*shlex.split(show)).stdout)
        self.assertEqual(self.head(self.clone), self.head(self.other))
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.stashes(), [upstream, manual, saved])

    def test_stash_report_does_not_ignore_untracked_or_staged_only_changes(self):
        self.installer_fixture()
        (self.clone / 'g').write_text('only in the stash index\n')
        self.git('add', 'g')
        (self.clone / 'g').write_text('base\n')
        self.git('stash', 'push', '-m', 'Kit installer: local changes before pull (1)')
        staged = self.stashes()[0]
        (self.clone / 'untracked').write_text('only in the stash untracked tree')
        self.git('stash', 'push', '-u', '-m', 'Kit installer: local changes before pull (2)')
        untracked = self.stashes()[0]
        self.dirty()  # --no-pull must compare HEAD, not this dirty index and worktree
        (self.clone / 'untracked').write_text('only in the stash untracked tree')
        preview = self.entry('--dry-run', '--only', 'tx')
        self.assertEqual(preview.returncode, 0, preview.stdout + preview.stderr)
        self.assertNotIn('Kept Kit installer stashes:', preview.stdout)
        before = [self.git('diff'), self.git('diff', '--cached'), self.git('status', '--porcelain')]

        result = self.entry('--no-pull', '--only', 'tx', '--quiet')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for oid in (staged, untracked):
            self.assertIn(f'{oid} — not upstream', result.stdout)
        self.assertNotIn('stash drop', result.stdout)
        self.assertEqual(before, [self.git('diff'), self.git('diff', '--cached'), self.git('status', '--porcelain')])
        self.assertEqual(self.stashes(), [untracked, staged])

    def test_stash_report_does_not_run_configured_merge_drivers_or_write_git_objects(self):
        self.installer_fixture()
        (self.clone / '.gitattributes').write_text('g merge=keep-ours\n')
        self.git('add', '.gitattributes')
        self.git('commit', '-qm', 'select a custom merge driver')
        self.git('config', 'merge.keep-ours.driver', 'echo ran > merge-driver-ran')
        (self.clone / 'g').write_text('only in the stash\n')
        self.git('stash', 'push', '-m', 'Kit installer: local changes before pull (1)')
        saved = self.stashes()[0]
        (self.clone / 'g').write_text('different upstream change\n')
        self.git('commit', '-qam', 'edit the same line independently')
        objects = self.git('count-objects', '-v')

        result = self.entry('--no-pull', '--only', 'tx', '--quiet')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertIn(f'{saved} — not upstream', result.stdout)
        self.assertNotIn('stash drop', result.stdout)
        self.assertEqual(self.git('count-objects', '-v'), objects)
        self.assertEqual(self.stashes(), [saved])

    def test_stash_report_git_failure_does_not_fail_install(self):
        self.installer_fixture()
        bin_dir = Path(self.entry_env['KIT_BIN_DIR'])
        bin_dir.mkdir()
        fake_git = bin_dir / 'git'
        fake_git.write_text('#!/bin/sh\nif [ "$3" = merge-tree ]; then\n'
                            '  echo "fixture: cannot read merge inputs" >&2; exit 128\nfi\n'
                            f'exec {shlex.quote(shutil.which("git"))} "$@"\n')
        fake_git.chmod(0o755)
        (self.clone / 'g').write_text('local edit\n')
        self.git('stash', 'push', '-m', 'Kit installer: local changes before pull (1)')
        saved = self.stashes()[0]

        result = self.entry('--no-pull', '--only', 'tx', '--quiet',
                            env={'PATH': str(bin_dir) + os.pathsep + os.environ['PATH']})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f'{saved} — upstream status unknown', result.stdout)
        self.assertIn('fixture: cannot read merge inputs', result.stdout)
        self.assertIn('stash show --include-untracked --patch', result.stdout)
        self.assertNotIn('stash drop', result.stdout)
        self.assertEqual(self.stashes(), [saved])

    def test_held_installer_lock_refuses_before_stashing_or_pulling(self):
        self.installer_fixture()
        self.dirty()
        (self.other / 'f').write_text('upstream advanced')
        self.run_git('git', '-C', str(self.other), 'commit', '-qam', 'advance')
        self.run_git('git', '-C', str(self.other), 'push', '-q')
        before = (self.head(self.clone), self.stashes(), self.git('status', '--porcelain'))
        report = Path(self.tmp.name) / 'install.jsonl'
        report.write_text('holder receipt\n')
        lock_path = Path(self.entry_env['KIT_BIN_DIR']).with_name('bin.kit-install.lock').resolve()
        with lock_path.open('a+') as lock:
            inode = lock_path.stat().st_ino
            lock.write(f'{os.getpid()}\n')
            lock.flush()
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result = self.entry(env={'KIT_INSTALL_REPORT': str(report)})
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn(f'installer lock {lock_path} held by PID {os.getpid()}', result.stdout)
            self.assertEqual((self.head(self.clone), self.stashes(), self.git('status', '--porcelain')),
                             before, result.stdout)
            self.assertEqual(report.read_text(), 'holder receipt\n')
            self.assertIn('let the holder finish, then retry; do not remove the lock file', result.stdout)
            self.assertEqual([event[0] for event in self.events()], ['load'])
        self.trace.write_text('')
        result = self.entry()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.head(self.clone), self.head(self.other))
        self.assertEqual(len(self.stashes()), 1)
        self.assertEqual(lock_path.stat().st_ino, inode)
        self.assertEqual([event[0] for event in self.events()], ['load', 'load', 'component', 'restart'])

    def test_checkout_preparation_does_not_stash_its_own_lock(self):
        self.installer_fixture()
        self.dirty()
        env = {'KIT_BIN_DIR': str(self.clone / 'bin')}
        lock_path = self.clone.resolve() / 'bin.kit-install.lock'
        before = (self.head(self.clone), self.stashes(), self.git('status', '--porcelain'))

        result = self.entry(env=env)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f'installer lock {lock_path} is inside the Git checkout', result.stdout)
        self.assertIn('--no-pull', result.stdout)
        self.assertFalse(lock_path.exists())
        self.assertEqual((self.head(self.clone), self.stashes(), self.git('status', '--porcelain')), before)

        result = self.entry('--no-pull', env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.head(self.clone), self.stashes()), before[:2])
        with lock_path.open('r+') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            inode, metadata = lock_path.stat().st_ino, f'{os.getpid()}\n'
            lock.write(metadata)
            lock.truncate()
            lock.flush()
            result = self.entry(env=env)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn(f'installer lock {lock_path} held by PID {os.getpid()}', result.stdout)
        result = self.entry(env=env)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('--no-pull', result.stdout)
        self.assertEqual((lock_path.stat().st_ino, lock_path.read_text()), (inode, metadata))
        self.assertEqual((self.head(self.clone), self.stashes()), before[:2])

    def test_checkout_preparation_refuses_a_bin_alias_that_stash_would_remove(self):
        self.installer_fixture()
        alias = self.clone / 'local-bin'
        alias.symlink_to(self.entry_env['KIT_BIN_DIR'], target_is_directory=True)
        before = (self.head(self.clone), self.stashes(), self.git('status', '--porcelain'))
        result = self.entry(env={'KIT_BIN_DIR': str(alias)})
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn(f'KIT_BIN_DIR alias {alias} is inside the Git checkout', result.stdout)
        self.assertIn('--no-pull', result.stdout)
        self.assertEqual((self.head(self.clone), self.stashes(), self.git('status', '--porcelain')), before)
        self.assertTrue(alias.is_symlink())
        self.assertFalse(Path(self.entry_env['KIT_BIN_DIR']).with_name('bin.kit-install.lock').exists())

    def test_invalid_or_empty_selection_leaves_checkout_alone(self):
        self.installer_fixture()
        self.dirty()
        before = (self.head(self.clone), self.stashes(), self.git('status', '--porcelain'))
        for args, code in ((('--menu',), 2), (('--only', ''), 2), (('--only', 'tx', '--skip', 'tx'), 0)):
            with self.subTest(args=args):
                result = self.entry(*args)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertEqual((self.head(self.clone), self.stashes(), self.git('status', '--porcelain')), before)

    def test_unknown_item_refuses_before_stashing_or_pulling(self):
        self.installer_fixture()
        self.dirty()
        (self.other / 'f').write_text('upstream advanced')
        self.run_git('git', '-C', str(self.other), 'commit', '-qam', 'advance')
        self.run_git('git', '-C', str(self.other), 'push', '-q')
        before = (self.head(self.clone), self.stashes(), self.git('status', '--porcelain'))
        for flag in ('--only', '--skip'):
            with self.subTest(flag=flag):
                result = self.entry(flag, 'nope')
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn('unknown item(s): nope', result.stderr)
                self.assertEqual((self.head(self.clone), self.stashes(), self.git('status', '--porcelain')),
                                 before, result.stdout)

    def test_unpacked_menu_cancellation_does_not_create_a_lock(self):
        self.installer_fixture()
        release = Path(self.tmp.name) / 'release'
        shutil.copytree(self.clone, release, ignore=shutil.ignore_patterns('.git'))
        report = release / 'install.jsonl'
        result = subprocess.run(['./install.sh', '--menu'], cwd=release, capture_output=True,
                                text=True, input='q\n', timeout=20,
                                env={**self.entry_env, 'KIT_INSTALL_UI': 'text', 'KIT_INSTALL_REPORT': str(report)})
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Nothing installed.', result.stdout)
        self.assertFalse(report.exists())
        self.assertFalse(Path(self.entry_env['KIT_BIN_DIR']).with_name('bin.kit-install.lock').exists())

    def test_entrypoint_runs_clean_disk_code_once_after_stashing(self):
        self.installer_fixture()
        for advanced in (False, True):
            with self.subTest(advanced=advanced):
                script = self.clone / 'scripts/install_menu.py'
                script.write_text(script.read_text().replace("FIXTURE_VERSION = 'clean-v1'",
                                                            "FIXTURE_VERSION = 'dirty'"))
                if advanced:
                    upstream_script = self.other / 'scripts/install_menu.py'
                    upstream_script.write_text(upstream_script.read_text().replace('clean-v1', 'clean-v2'))
                    self.run_git('git', '-C', str(self.other), 'commit', '-qam', 'new installer')
                    self.run_git('git', '-C', str(self.other), 'push', '-q')
                args = ['update', '--only', 'tx', '--quiet']
                result = self.entry(*args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                clean = 'clean-v2' if advanced else 'clean-v1'
                self.assertEqual(self.events(), [['load', 'dirty', args, ''],
                                                ['load', clean, args, '1'],
                                                ['component', clean, args, '1'],
                                                ['restart', clean, args, '1']])
                saved = self.stashes()
                self.assertEqual(len(saved), 2 if advanced else 1)
                self.assertIn(saved[0], result.stdout)
                self.assertIn('stash apply --index', result.stdout)
                self.assertEqual(self.git('status', '--porcelain'), '')
                self.trace.write_text('')
                result = self.entry(*args)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(self.events(), [[event, clean, args, '']
                                                for event in ('load', 'component', 'restart')])
                self.assertEqual(self.stashes(), saved)
                self.trace.write_text('')

    def test_entrypoint_bypasses_and_previews_leave_checkout_and_stashes_unchanged(self):
        self.installer_fixture()
        self.record_writer(os.getpid())  # live for the child installer
        (self.clone / 'older').write_text('older')
        self.git('stash', 'push', '-u', '-m', 'older')
        self.dirty()
        (self.other / 'f').write_text('upstream advanced')
        self.run_git('git', '-C', str(self.other), 'commit', '-qam', 'advance')
        self.run_git('git', '-C', str(self.other), 'push', '-q')
        def state():
            return (self.head(self.clone), self.git('status', '--porcelain'),
                    self.git('diff'), self.git('diff', '--cached'), self.stashes(),
                    (self.clone / 'untracked').read_text())
        before = state()
        for args, env in ((['--help'], {}), (['--list'], {}), (['--dry-run', '--only', 'tx'], {}),
                          (['--no-pull', '--only', 'tx'], {}),
                          (['--only', 'tx'], {'KIT_INSTALL_NO_PULL': '1'})):
            with self.subTest(args=args, env=env):
                result = self.entry(*args, env=env)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(state(), before)
                expected = ['load'] if args[0] in ('--help', '--list', '--dry-run') else ['load', 'component', 'restart']
                self.assertEqual([event[0] for event in self.events()], expected)
                self.trace.write_text('')

    def test_entrypoint_refuses_live_writer_before_component_and_restart(self):
        self.installer_fixture()
        self.record_writer(os.getpid())
        self.dirty()
        before = (self.head(self.clone), self.stashes(), self.git('status', '--porcelain'))
        args = ['--only', 'tx', '--quiet']
        result = self.entry(*args)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r'FAILED: checkout preparation: .*fixture-writer.*wait.*commit.*--no-pull')
        self.assertIn('Nothing installed or restarted', result.stdout)
        self.assertEqual(self.events(), [['load', 'clean-v1', args, '']])
        self.assertEqual((self.head(self.clone), self.stashes(), self.git('status', '--porcelain')), before)
        self.assertEqual((self.clone / 'g').read_text(), 'staged\nunstaged\n')

    def test_entrypoint_refuses_foreign_git_environment_before_mutation(self):
        self.installer_fixture()
        self.dirty()
        def state():
            return [(self.head(repo),
                     *[self.run_git('git', '-C', str(repo), *args).stdout for args in
                       (('status', '--porcelain'), ('diff',), ('diff', '--cached'),
                        ('stash', 'list', '--format=%H'))])
                    for repo in (self.clone, self.other)]
        before = state()
        for name, value in (('GIT_DIR', self.other / '.git'),
                            ('GIT_INDEX_FILE', self.other / '.git/index')):
            with self.subTest(name=name):
                # With GIT_DIR alone, even --show-toplevel reports the requested
                # -C directory, despite reading another repository's HEAD/index.
                if name == 'GIT_DIR':
                    result = subprocess.run(['git', '-C', str(self.clone), 'rev-parse', '--show-toplevel'],
                                            env={**self.entry_env, name: str(value)},
                                            capture_output=True, text=True, check=True, timeout=10)
                    self.assertEqual(Path(result.stdout.strip()), self.clone)
                result = self.entry('--quiet', env={name: str(value)})
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('unset ' + name, result.stdout)
                self.assertIn('Nothing installed or restarted', result.stdout)
                self.assertEqual([event[0] for event in self.events()], ['load'])
                self.assertEqual(state(), before)
                self.assertEqual((self.clone / 'g').read_text(), 'staged\nunstaged\n')
                self.assertEqual((self.clone / 'untracked').read_text(), 'saved\n')
                self.trace.write_text('')

    def test_entrypoint_divergence_stops_before_component_and_restart(self):
        self.installer_fixture()
        (self.clone / 'local').write_text('local')
        self.git('add', 'local')
        self.git('commit', '-qm', 'local')
        (self.other / 'f').write_text('upstream')
        self.run_git('git', '-C', str(self.other), 'commit', '-qam', 'diverge')
        self.run_git('git', '-C', str(self.other), 'push', '-q')
        self.dirty()
        args = ['--only', 'tx', '--quiet']
        result = self.entry(*args)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertEqual(self.events(), [['load', 'clean-v1', args, '']])
        saved, = self.stashes()
        self.assertIn(saved, result.stdout)
        self.assertIn('FAILED: checkout preparation: git merge', result.stdout)
        self.assertIn('Nothing installed or restarted', result.stdout)
        before_report, heading, report = result.stdout.partition('Kept Kit installer stashes:')
        self.assertTrue(heading, result.stdout)
        self.assertIn('stash apply --index', before_report)
        self.assertIn('Resolve the Git error and retry', before_report)
        self.assertIn(f'{saved} — not upstream', report)
        self.assertIn('stash apply --index', report)


if __name__ == '__main__':
    unittest.main()
