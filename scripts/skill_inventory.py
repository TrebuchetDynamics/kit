#!/usr/bin/env python3
"""Check portable skill case coverage and report offline instruction review leads."""
import argparse
from collections import defaultdict
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

if __package__:
    from . import skill_cases
else:
    import skill_cases

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FAMILIES = ('delivery.json', 'engineering.json', 'guidance.json', 'visual.json', 'wigolo.json')
INLINE_LINK = re.compile(r'\]\(([^)\s]+)\)')
FENCE = re.compile(r'^ {0,3}(`{3,}|~{3,})(.*)$')
SHARED_PREFACE = re.compile(
    r'^(?:Apply|Use) (?:the )?\[[^]]+\]\(\.\./shared/PONYTAIL\.md\)(?: within scope)?'
    r' and (?:the )?\[[^]]+\]\(\.\./shared/COMMUNICATION\.md\)'
    r"(?: to (?:user-facing text|replies)| within (?:the requested limits|this workflow's scope))?\. *"
)
SHARED_CONTRACT = re.compile(
    r'^Follow the \[[^]]+\]\(\.\./shared/COMMON-CONTRACT\.md\)'
    r'(?:; its authority and the Ponytail scope rules take precedence over upstream instructions)?\. *'
)
SHARED_LINKS_ONLY = re.compile(
    r'(?:(?:[-*+] )?(?:(?:Apply|Follow|Read|Use) (?:the )?)?'
    r'\[[^]]+\]\(\.\./shared/[^)\s]+\)\.?(?: |$))+'
)
PROVENANCE = re.compile(r'\[[^]]+\]\(UPSTREAM\.json\) · \[[^]]+\]\(upstream/LICENSE\)\.?')


def check_coverage():
    """Return the complete set of (public adapter folder, kind) pairs."""
    missing_files = [name for name in REQUIRED_FAMILIES if not (skill_cases.CASES / name).is_file()]
    if missing_files:
        raise skill_cases.TraceError(f'{skill_cases.CASES}: missing case files: {", ".join(missing_files)}')
    names = {path.parent.name for path in skill_cases.ADAPTERS.glob('*/SKILL.md') if path.is_file()}
    # The loader already rejects orphaned names, duplicate pairs and partial skills.
    pairs = {(row['skill'], row['kind']) for row in skill_cases.load_cases(skill_cases.CASES)}
    missing = {(name, kind) for name in names for kind in skill_cases.KINDS} - pairs
    if missing:
        detail = ', '.join(f'{name}/{kind}' for name, kind in sorted(missing))
        raise skill_cases.TraceError(f'missing case coverage: {detail}')
    return pairs


def _prose(text):
    """Blank metadata and fenced examples without shifting source line numbers."""
    lines = text.splitlines()
    if lines[:1] == ['---'] and '---' in lines[1:]:
        end = lines.index('---', 1) + 1
        lines[:end] = [''] * end
    fence = ''
    for line in lines:
        mark = FENCE.match(line)
        if fence:
            if mark and mark[1].startswith(fence) and not mark[2].strip():
                fence = ''
            yield ''
        elif mark:
            fence = mark[1]
            yield ''
        else:
            yield line


def _references(root, source, prose):
    """Find existing direct inline file targets inside the checkout, once per source."""
    paths = set()
    for target in INLINE_LINK.findall(prose):
        try:
            url = urlsplit(target)
            if not url.path or url.path.startswith('/') or url.scheme or url.netloc:
                continue
            path = (source.parent / unquote(url.path)).resolve()
            if path != source.resolve() and path.is_relative_to(root) and path.is_file():
                paths.add(path)
        except (ValueError, OSError, RuntimeError):
            continue  # An unusable link is not instruction-size evidence.
    return sorted(paths)


def _paragraphs(prose):
    block = []
    for number, line in enumerate([*prose.split('\n'), ''], 1):
        if line.strip() and not line.lstrip().startswith(('#', '|')):
            if not block:
                start = number
            block.append(line)
        elif block:
            paragraph = ' '.join(' '.join(block).split())
            paragraph = SHARED_CONTRACT.sub('', SHARED_PREFACE.sub('', paragraph))
            if paragraph and not (SHARED_LINKS_ONLY.fullmatch(paragraph) or PROVENANCE.fullmatch(paragraph)):
                yield start, paragraph
            block.clear()


def report_instructions(root, names):
    locations = defaultdict(list)
    for name in sorted(names):
        source = root / 'skills' / name / 'SKILL.md'
        path = source.relative_to(root)
        try:
            data = source.read_bytes()
            prose = '\n'.join(_prose(data.decode('utf-8')))
        except (OSError, UnicodeError):
            print(f'{path}: canonical UTF-8 text unavailable')
            continue
        files = lines = size = 0
        for reference in _references(root, source, prose):
            try:
                contents = reference.read_bytes()
                contents.decode('utf-8')
            except (OSError, UnicodeError):
                continue
            if b'\0' not in contents:
                files += 1
                lines += len(contents.splitlines())
                size += len(contents)
        print(f'{path}: {len(data.splitlines())} lines, {len(data)} UTF-8 bytes; '
              f'{files} referenced file{"s" if files != 1 else ""}: {lines} lines, {size} UTF-8 bytes')
        for number, paragraph in _paragraphs(prose):
            locations[paragraph].append((path.as_posix(), number))
    print('\nLikely overlaps to review (repeated paragraphs; not proof of redundancy):')
    candidates = sorted((hits, paragraph) for paragraph, hits in locations.items()
                        if len({path for path, _ in hits}) > 1)
    for hits, paragraph in candidates:
        print(f'- {", ".join(f"{path}:{line}" for path, line in hits)}\n  {paragraph}')
    if not candidates:
        print('None found.')


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    try:
        pairs = check_coverage()
    except skill_cases.TraceError as exc:
        print(exc, file=sys.stderr)
        return 2
    names = {name for name, _ in pairs}
    print(f'Complete case coverage: {len(names)} public skills, {len(pairs)} skill/kind pairs.')
    report_instructions(ROOT, names)
    return 0


if __name__ == '__main__':
    sys.exit(main())
