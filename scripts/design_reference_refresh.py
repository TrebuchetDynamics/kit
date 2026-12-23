"""Check Kit's pinned design catalog or stage a local commit for review offline."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / 'skills/shared/design-references'
DOCUMENT = re.compile(r'design-md/([a-z0-9]+(?:[.-][a-z0-9]+)*)/DESIGN\.md')
LICENSE_KEY = re.compile(r'''(?i)(^|^\s*[-*+>]\s|[{,])\s*["']?license["']?\s*:\s*''')


def checked_pin():
    # Use the same independent pin, inventory and citation checks as the package test.
    catalog = runpy.run_path(str(ROOT / 'tests/test_design_catalog.py'))
    catalog['check_catalog'](unittest.TestCase(), ROOT)
    return json.loads((LIBRARY / 'UPSTREAM.json').read_bytes())


def excluded(data):
    for line in data.decode('utf-8-sig').splitlines():
        # Declarations can also occur in lists and inline front-matter mappings.
        for match in LICENSE_KEY.finditer(line):
            value = line[match.end():]
            if match[1] in ('{', ','):
                value = re.split('[,}]', value, maxsplit=1)[0]
            if value.strip() not in ('MIT', '"MIT"', "'MIT'"):
                return True
    return False


def read_checkout(source, revision):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_ALLOW_PROTOCOL='', GIT_OPTIONAL_LOCKS='0')

    def git(*args):
        return subprocess.check_output(['git', '--no-replace-objects', *args], cwd=source,
                                       env=env, timeout=15)

    if Path(os.fsdecode(git('rev-parse', '--show-toplevel').removesuffix(b'\n'))) != source:
        raise ValueError('source must be the root of a local Git checkout')
    if (not re.fullmatch('[0-9a-f]{40}', revision)
            or git('rev-parse', '--verify', 'HEAD').strip() != revision.encode()):
        raise ValueError('revision must be the full commit SHA of the source HEAD')
    if git('status', '--porcelain', '--untracked-files=all', '--ignore-submodules=none'):
        raise ValueError('source checkout is dirty; use a clean checkout at the selected commit')

    # Read committed blobs, not ignored files, symlink targets or checkout conversions.
    tree = git('ls-tree', '-r', '-z', revision, '--', 'LICENSE', 'design-md')
    blobs = {}
    exclusions = []
    for record in tree.split(b'\0')[:-1]:
        info, path = record.decode().split('\t', 1)
        mode, _, oid = info.split()
        if mode not in ('100644', '100755'):
            raise ValueError(f'unsafe Git entry: {path!r}')
        if path == 'LICENSE':
            blobs[path] = git('cat-file', 'blob', oid)
        elif path.endswith('/DESIGN.md'):
            match = DOCUMENT.fullmatch(path)
            if not match:
                raise ValueError(f'unsafe design path: {path!r}')
            data = git('cat-file', 'blob', oid)
            if excluded(data):
                exclusions.append(match[1])
            else:
                blobs[path] = data
    notice = b' '.join(blobs.get('LICENSE', b'').split())
    if (not notice.startswith(b'MIT License ') or b'Copyright' not in notice
            or b'Permission is hereby granted, free of charge' not in notice):
        raise ValueError('source must include the root MIT LICENSE with copyright and permission notice')
    if len(blobs) == 1 and not exclusions:
        raise ValueError('source has no design-md/<slug>/DESIGN.md documents')
    return blobs, sorted(exclusions)


def document_hashes(files):
    return {Path(path).parent.name: item['sha256']
            for path, item in files.items() if path != 'LICENSE'}


def stage(pin, source, revision, output):
    source = source.resolve(strict=True)
    output = output.parent.resolve(strict=True) / output.name
    if (output.exists() or output.is_symlink() or output.is_relative_to(LIBRARY)
            or output.is_relative_to(source)):
        raise ValueError('output must be a new directory outside the live library and source')

    blobs, exclusions = read_checkout(source, revision)
    files = {path: {'path': path.replace('design-md/', 'references/', 1),
                    'sha256': sha256(data).hexdigest()} for path, data in blobs.items()}
    old = document_hashes(pin['files'])
    new = document_hashes(files)
    changed = {slug for slug in old.keys() & new.keys() if old[slug] != new[slug]}
    removed = old.keys() - new.keys()
    report = {
        'repository': pin['repository'], 'previous_revision': pin['revision'], 'revision': revision,
        'notice': 'unchanged' if files['LICENSE'] == pin['files']['LICENSE'] else 'changed',
        'added': sorted(new.keys() - old.keys()), 'removed': sorted(removed),
        'changed': sorted(changed), 'stale_evidence': sorted(changed | removed),
        'excluded': exclusions, 'files': files,
        'review_required': 'Review licenses and re-curate the index and evidence before promotion by PR.',
    }
    review = json.dumps(report, indent=2, sort_keys=True) + '\n'
    output.mkdir()
    for path, data in blobs.items():
        target = output / files[path]['path']
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (output / 'review.json').write_text(review, encoding='utf-8')
    print(review, end='')


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--check', action='store_true', help='validate shipped data without writing')
    parser.add_argument('--source', type=Path, metavar='DIR', help='clean local upstream checkout')
    parser.add_argument('--revision', metavar='SHA', help='full commit SHA at source HEAD')
    parser.add_argument('--output', type=Path, metavar='DIR', help='new review directory')
    args = parser.parse_args()
    staging = (args.source, args.revision, args.output)
    if args.check and any(value is not None for value in staging):
        parser.error('use --check alone')
    if not args.check and not all(staging):
        parser.error('supply --source, --revision and --output together')
    try:
        pin = checked_pin()
        if args.check:
            print(f"Design catalog OK: {pin['revision']}")
        else:
            stage(pin, *staging)
    except (AssertionError, KeyError, TypeError, ValueError, OSError, RuntimeError,
            subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
