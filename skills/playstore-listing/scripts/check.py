"""Read-only checks for local Google Play listing drafts and exported edit snapshots."""
import argparse
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys


LOCALES = (Path(__file__).resolve().parents[1] / 'locales.txt').read_text().split()
LIMITS = {'title': 30, 'short': 80, 'full': 4000}
FIELDS = {'title': 'title', 'short': 'shortDescription', 'full': 'fullDescription'}
GROUPS = {'icon': ('icon',), 'feature': ('featureGraphic',), 'phone': ('phoneScreenshots',),
          'tablet': ('sevenInchScreenshots', 'tenInchScreenshots')}
REQUIRED_GROUPS = {name for names in GROUPS.values() for name in names}


@lru_cache(maxsize=256)
def check_image(path, kind):
    try:
        from PIL import Image
    except ImportError:
        return 'Pillow unavailable, inspect the file separately'
    try:
        with Image.open(path, formats=['JPEG', 'PNG']) as image:
            size = path.stat().st_size
            if getattr(image, 'is_animated', False):
                return 'expected a still image'
            if kind == 'icon':
                if (image.format != 'PNG' or image.mode != 'RGBA' or
                        image.size != (512, 512) or size > 1024 * 1024):
                    return 'expected 512x512 RGBA PNG up to 1024 KB'
            else:
                if image.mode != 'RGB' or 'transparency' in image.info:
                    return 'expected RGB JPEG or PNG without transparency'
                if kind == 'feature' and image.size != (1024, 500):
                    return 'expected 1024x500'
                if kind in ('phone', 'tablet'):
                    short, long = sorted(image.size)
                    minimum, maximum = (320, 3840) if kind == 'phone' else (1080, 7680)
                    if short < minimum or long > maximum or 10 * long > 23 * short or size > 8 * 1024**2:
                        return 'check dimensions, aspect ratio and 8 MB limit'
            image.load()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        return str(exc)
    return None


def issues(root, locale, args):
    source = root / f'{locale}.json'
    if not source.is_file():
        yield 'missing draft'
        return
    if source.is_symlink():
        yield 'expected a local draft file'
        return
    try:
        draft = json.loads(source.read_text(encoding='utf-8'))
    except (ValueError, OSError) as exc:
        yield str(exc)
        return
    if not isinstance(draft, dict):
        yield 'expected a JSON object'
        return

    if not args.images_only:
        for field, limit in LIMITS.items():
            value = draft.get(field)
            if not isinstance(value, str) or not value.strip():
                yield f'{field}: missing text'
            elif len(value) > limit:
                yield f'{field}: {len(value)}/{limit} characters'
            elif field != 'full' and value.splitlines() != [value]:
                yield f'{field}: expected one line'
    if args.copy_only:
        return

    files = [('icon', draft.get('icon')), ('feature', draft.get('feature'))]
    for kind, minimum in [('phone', 2), ('tablet', 4)]:
        if kind == 'tablet' and kind not in draft:
            continue
        shots = draft.get(kind)
        if not isinstance(shots, list) or not minimum <= len(shots) <= 8:
            yield f'{kind}: expected {minimum}–8 screenshots'
        if isinstance(shots, list):
            files.extend((kind, item) for item in shots)
    descriptions = draft.get('alt')
    seen = set()
    for kind, name in files:
        if not isinstance(name, str) or not name or Path(name).is_absolute():
            yield f'{kind}: expected relative path'
            continue
        alt = descriptions.get(name) if isinstance(descriptions, dict) else None
        if not isinstance(alt, str) or not alt.strip():
            yield f'{kind}: missing alt text ({name})'
        try:
            path = (root / name).resolve()
        except (OSError, RuntimeError, ValueError):
            yield f'{kind}: invalid path'
            continue
        if root not in path.parents or not path.is_file():
            yield f'{kind}: missing or outside draft folder ({name})'
        elif path in seen:
            yield f'{kind}: repeated file ({name})'
        else:
            seen.add(path)
            problem = check_image(path, kind)
            if problem:
                yield f'{kind} ({name}): {problem}'


def snapshot(path):
    state = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(state['listings'], list) or not isinstance(state['images'], dict):
        raise ValueError('expected listings array and images object')
    listings = {item['language']: item for item in state['listings']}
    if len(listings) != len(state['listings']):
        raise ValueError('duplicate listing language')
    drift = set(listings) ^ set(state['images'])
    if drift:
        raise ValueError(f'locale mismatch: {sorted(drift)}')
    images = {}
    for code, groups in state['images'].items():
        if not all(isinstance(listings[code].get(k), str) for k in FIELDS.values()):
            raise ValueError(f'{code}: incomplete listing')
        if not isinstance(groups, dict) or not REQUIRED_GROUPS.issubset(groups):
            raise ValueError(f'{code}: missing image inventory')
        if not all(isinstance(items, list) for items in groups.values()):
            raise ValueError(f'{code}: expected an ordered list per image type')
        images[code] = {kind: [item['sha256'] for item in items] for kind, items in groups.items()}
        for hashes in images[code].values():
            if any(not isinstance(h, str) or len(h) != 64 or
                   any(char not in '0123456789abcdef' for char in h) for h in hashes):
                raise ValueError(f'{code}: invalid image digest')
    return listings, images


def differences(root, locale, args, before, after):
    draft = json.loads((root / f'{locale}.json').read_text(encoding='utf-8'))
    expected = before[0][locale].copy()
    if not args.images_only:
        expected.update({field: draft[key] for key, field in FIELDS.items()})
    for name in ('title', 'shortDescription', 'fullDescription', 'video'):
        if expected.get(name) != after[0][locale].get(name):
            yield f'{name}: readback mismatch'
    groups = before[1][locale].copy()
    if not args.copy_only:
        for key, names in GROUPS.items():
            if key in draft:
                paths = draft[key] if isinstance(draft[key], list) else [draft[key]]
                hashes = [sha256((root / p).read_bytes()).hexdigest() for p in paths]
                for name in names:
                    groups[name] = hashes
    for name in sorted(set(groups) | set(after[1][locale])):
        if groups.get(name) != after[1][locale].get(name):
            yield f'{name}: readback digest or order mismatch'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--copy-only', action='store_true')
    mode.add_argument('--images-only', action='store_true')
    parser.add_argument('--locales', nargs='+', choices=LOCALES, default=LOCALES)
    parser.add_argument('--before', type=Path)
    parser.add_argument('--readback', type=Path)
    args = parser.parse_args()
    targets = list(dict.fromkeys(args.locales))
    if bool(args.before) != bool(args.readback):
        parser.error('supply both --before and --readback')
    if args.readback:
        try:
            before = snapshot(args.before)
            after = snapshot(args.readback)
            drift = (set(before[0]) ^ set(after[0])) | (set(targets) - set(before[0]))
            if drift:
                raise ValueError(f'locale mismatch: {sorted(drift)}')
            for code in sorted(set(before[0]) - set(targets)):
                if before[0][code] != after[0][code] or before[1][code] != after[1][code]:
                    raise ValueError(f'{code}: changed outside requested scope')
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            print(f'Invalid snapshot: {exc}')
            return 1
    passed = 0
    root = args.folder.resolve()
    for locale in targets:
        problems = list(issues(root, locale, args))
        if args.readback and not problems:
            problems.extend(differences(root, locale, args, before, after))
        passed += not problems
        print(f"{locale}: {'; '.join(problems) if problems else 'ok'}")
    print(f'{passed}/{len(targets)} passed local checks')
    return int(passed != len(targets))


if __name__ == '__main__':
    sys.exit(main())
