"""Read-only preflight for local Google Play phone listing drafts."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import sys


LOCALES = (Path(__file__).resolve().parents[1] / 'locales.txt').read_text().split()
LIMITS = {'title': 30, 'short': 80, 'full': 4000}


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
                if kind == 'phone':
                    short, long = sorted(image.size)
                    if short < 320 or long > 3840 or 10 * long > 23 * short or size > 8 * 1024**2:
                        return 'check phone dimensions, aspect ratio and 8 MB limit'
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

    phone = draft.get('phone')
    if not isinstance(phone, list) or not 2 <= len(phone) <= 8:
        yield 'phone: expected 2–8 screenshots'
    files = [('icon', draft.get('icon')), ('feature', draft.get('feature'))]
    if isinstance(phone, list):
        files.extend(('phone', item) for item in phone)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--copy-only', action='store_true')
    mode.add_argument('--images-only', action='store_true')
    parser.add_argument('--locales', nargs='+', choices=LOCALES, default=LOCALES)
    args = parser.parse_args()
    targets = list(dict.fromkeys(args.locales))
    passed = 0
    root = args.folder.resolve()
    for locale in targets:
        problems = list(issues(root, locale, args))
        passed += not problems
        print(f"{locale}: {'; '.join(problems) if problems else 'ok'}")
    print(f'{passed}/{len(targets)} passed local checks')
    return int(passed != len(targets))


if __name__ == '__main__':
    sys.exit(main())
