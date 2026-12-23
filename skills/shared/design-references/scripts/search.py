"""Find design references offline using the bundled v1 index."""
import argparse
import json
from pathlib import Path
import re


LIBRARY = Path(__file__).resolve().parents[1]
FACETS = {'category', 'style', 'density', 'typography', 'color', 'components', 'appearance', 'use_cases'}


def tokens(text):
    return tuple(re.findall(r'[^\W_]+', text.casefold()))


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate JSON key')
    return result


def load_catalog():
    index = json.loads((LIBRARY / 'index.json').read_text(encoding='utf-8'), object_pairs_hook=unique_keys)
    if type(index['version']) is not int or index['version'] != 1:
        raise ValueError('expected catalog version 1')
    if not isinstance(index['entries'], list) or not index['entries']:
        raise ValueError('expected nonempty entries')
    vocabulary = index['vocabulary']
    if not isinstance(vocabulary, dict) or vocabulary.keys() != FACETS:
        raise ValueError('expected all eight facets')
    for key, values in vocabulary.items():
        if (not isinstance(values, list) or values != sorted(set(values))
                or not all(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', v) for v in values)):
            raise ValueError(f'invalid vocabulary for {key}')

    slugs = set()
    names = {}
    for entry in index['entries']:
        slug = entry['slug']
        if (not re.fullmatch(r'[a-z0-9]+(?:[.-][a-z0-9]+)*', slug) or slug in slugs
                or entry['path'] != f'references/{slug}/DESIGN.md'):
            raise ValueError(f'invalid slug or path: {slug}')
        slugs.add(slug)
        if not isinstance(entry['aliases'], list):
            raise ValueError(f'invalid aliases: {slug}')
        for name in [entry['name'], *entry['aliases']]:
            key = tokens(name) if isinstance(name, str) else ()
            if not key or names.setdefault(key, slug) != slug:
                raise ValueError(f'invalid or ambiguous name or alias: {slug}')
        facets, evidence = entry['facets'], entry['evidence']
        if not isinstance(facets, dict) or facets.keys() != FACETS:
            raise ValueError(f'invalid facets: {slug}')
        claims = set()
        for key, values in facets.items():
            if (not isinstance(values, list) or values != sorted(set(values))
                    or not set(values) <= set(vocabulary[key])):
                raise ValueError(f'invalid {key}: {slug}')
            claims.update(f'{key}/{value}' for value in values)
        if not isinstance(evidence, dict) or not claims or evidence.keys() != claims:
            raise ValueError(f'incomplete evidence: {slug}')
        for citation in evidence.values():
            lines = re.fullmatch(r'L([1-9]\d*)(?:-L([1-9]\d*))?', citation)
            if not lines or (lines[2] and int(lines[2]) < int(lines[1])):
                raise ValueError(f'invalid evidence: {slug}')
    return index


def search(entries, words, exact, filters):
    matches = []
    wanted = set(words)
    for i, entry in enumerate(entries):
        if not filters <= entry['evidence'].keys():
            continue
        matched = set()
        evidence = {}
        for j, name in enumerate([entry['name'], *entry['aliases']]):
            parts = tokens(name)
            if exact and parts != words:
                continue
            overlap = wanted.intersection(parts)
            if overlap:
                matched.update(overlap)
                trait, field = ('name', 'name') if j == 0 else ('alias', f'aliases/{j - 1}')
                evidence[f'{trait}/{name}'] = f'index.json#/entries/{i}/{field}'
                if exact:
                    break
        for claim, line in entry['evidence'].items():
            value = claim.split('/')[1]
            overlap = set() if exact else wanted.intersection(tokens(value))
            if overlap or claim in filters:
                matched.update(overlap)
                evidence[claim] = line
        if matched:
            matches.append({'slug': entry['slug'], 'path': entry['path'], 'matched_tokens': sorted(matched),
                            'matched_traits': list(evidence), 'evidence': evidence})
    matches.sort(key=lambda m: (-len(m['matched_tokens']), m['slug']))
    return matches[:3]


def check_reference(match):
    path = LIBRARY / match['path']
    if not path.is_file() or path.resolve() != path:
        raise ValueError('missing or unsafe reference')
    # Only the returned facet citations point into DESIGN.md. Check both
    # endpoints of ranges and stop as soon as the last one is accounted for.
    required = {line for citation in match['evidence'].values() if citation.startswith('L')
                for line in citation.split('-')}
    if not required:
        return
    with path.open(encoding='utf-8') as source:
        for number, text in enumerate(source, 1):
            if text.strip():
                required.discard(f'L{number}')
            if not required:
                return
    raise ValueError(f'missing or blank evidence at {min(required)}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--query', action='append', metavar='TEXT', help='rank by distinct name and facet value tokens')
    mode.add_argument('--name', action='append', help='match a complete product name or alias')
    parser.add_argument('--facet', action='append', default=[], metavar='KEY=VALUE',
                        help='require this catalog value (repeat to require all)')
    args = parser.parse_args()
    terms = args.name or args.query
    if len(terms) != 1:
        parser.error('provide only one name or query')
    words = tokens(terms[0])
    if not words:
        parser.error('provide a name or query containing letters or numbers')
    try:
        index = load_catalog()
    except (OSError, ValueError, TypeError, KeyError) as exc:
        parser.error(f'invalid index.json: {exc}')
    filters = set()
    for facet in args.facet:
        key, _, value = facet.partition('=')
        if value not in index['vocabulary'].get(key, []):
            parser.error(f'invalid facet {facet!r}; use KEY=VALUE from index.json vocabulary')
        filters.add(f'{key}/{value}')
    matches = search(index['entries'], words, args.name is not None, filters)
    for match in matches:
        try:
            check_reference(match)
        except (OSError, ValueError) as exc:
            parser.error(f"{match['path']}: {exc}")
    print(json.dumps({'matches': matches}))


if __name__ == '__main__':
    main()
