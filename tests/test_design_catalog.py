"""Check the pinned design references both in Git and in the unpacked package."""
from hashlib import sha256
import json
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
NOTICE = Path('skills/shared/design-references/LICENSE')
FACETS = {'category', 'style', 'density', 'typography', 'color', 'components', 'appearance', 'use_cases'}
EXCLUDED = '''
algolia anthropic arc basecamp bitbucket character chase circleci databricks deepseek
deloitte docker dribbble gamma gemini ghost gitbook github gitlab huggingface jenkins
langchain loom mckinsey midjourney mixpanel monday netlify nuxt openai palantir paypal
perplexity planetscale prisma ramp replit retool sketch snowflake squareup storybook
suno svelte tailwindcss threads todoist v0 vite ysl
'''.split()


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('duplicate JSON key in design catalog')
    return result


def check_catalog(test, root):
    library = root / NOTICE.parent
    test.assertTrue(library.is_dir(), library)
    test.assertEqual(library.resolve(), root.resolve() / NOTICE.parent)
    for path in library.rglob('*'):
        test.assertFalse(path.is_symlink(), path)

    pin = json.loads((library / 'UPSTREAM.json').read_bytes(), object_pairs_hook=unique_keys)
    test.assertEqual(pin['repository'], 'https://github.com/VoltAgent/awesome-design-md')
    test.assertEqual(pin['revision'], '990a5dcc995de6690a4af28ad65c2cad0b2eb475')
    test.assertEqual(pin['license'], 'MIT')
    test.assertEqual(pin['excluded'], [
        {'slug': slug, 'source_path': f'design-md/{slug}/DESIGN.md',
         'license': 'getdesign.md License — https://getdesign.md/license'}
        for slug in EXCLUDED
    ])
    notice_hash = sha256((root / NOTICE).read_bytes()).hexdigest()
    test.assertEqual(notice_hash, '6d4bdc9a9cf30e7beb593475fdcdbf29f981ea6bd7923f202866145409f87b44')
    test.assertEqual(pin['files']['LICENSE'], {'path': 'LICENSE', 'sha256': notice_hash})

    raw = (library / 'index.json').read_bytes()
    index = json.loads(raw, object_pairs_hook=unique_keys)
    test.assertEqual(index['version'], 1)
    vocabulary = index['vocabulary']
    test.assertEqual(set(vocabulary), FACETS)
    for values in vocabulary.values():
        test.assertEqual(values, sorted(set(values)))
        for value in values:
            test.assertRegex(value, r'^[a-z0-9]+(?:-[a-z0-9]+)*$')

    entries = index['entries']
    slugs = [entry['slug'] for entry in entries]
    test.assertEqual(len(slugs), 84)
    test.assertEqual(slugs, sorted(set(slugs)))
    test.assertEqual(set(slugs).intersection(EXCLUDED), set())
    by_name = {entry['name']: entry['slug'] for entry in entries}
    for brand in ('Linear', 'Stripe', 'Vercel', 'Apple', 'Spotify', 'Notion'):
        test.assertEqual(by_name[brand], 'linear.app' if brand == 'Linear' else brand.lower())
    sources = {f'design-md/{slug}/DESIGN.md' for slug in slugs}
    test.assertEqual(set(pin['files']), sources | {'LICENSE'})
    test.assertEqual({p.relative_to(library).as_posix() for p in library.rglob('*') if p.is_file()},
                     {'LICENSE', 'UPSTREAM.json', 'index.json', 'GUIDE.md', 'scripts/search.py',
                      *(f'references/{slug}/DESIGN.md' for slug in slugs)})

    names = {}
    inventory = sha256()
    for entry in entries:
        slug = entry['slug']
        test.assertRegex(slug, r'^[a-z0-9]+(?:[.-][a-z0-9]+)*$')
        test.assertIsInstance(entry['aliases'], list)
        for name in [slug, entry['name'], *entry['aliases']]:
            test.assertTrue(name.strip(), slug)
            test.assertEqual(names.setdefault(name.casefold(), slug), slug, name)
        path = f'references/{slug}/DESIGN.md'
        test.assertEqual(entry['path'], path)
        data = (library / path).read_bytes()
        text = data.decode('utf-8')
        for declaration in re.findall(r'(?im)^\s*license\s*:(.*)$', text):
            test.assertEqual(declaration.strip().strip('"\''), 'MIT', f'{path}: non-MIT license')
        digest = sha256(data).hexdigest()
        test.assertEqual(pin['files'][f'design-md/{slug}/DESIGN.md'],
                         {'path': path, 'sha256': digest}, f'{path}: pin or SHA-256 mismatch')
        inventory.update(f'{slug} {digest}\n'.encode())

        test.assertEqual(set(entry['facets']), FACETS, slug)
        claims = set()
        for facet, values in entry['facets'].items():
            test.assertEqual(values, sorted(set(values)), (slug, facet))
            for value in values:
                test.assertIn(value, vocabulary[facet], (slug, facet))
                claims.add(f'{facet}/{value}')
        test.assertTrue(claims, slug)
        test.assertEqual(set(entry['evidence']), claims, slug)
        lines = text.splitlines()
        for claim, citation in entry['evidence'].items():
            context = (slug, claim, citation)
            match = re.fullmatch(r'L([1-9]\d*)(?:-L([1-9]\d*))?', citation)
            test.assertIsNotNone(match, context)
            start, end = int(match[1]), int(match[2] or match[1])
            test.assertTrue(start <= end <= len(lines), context)
            test.assertTrue(lines[start - 1].strip() and lines[end - 1].strip(), context)

    # Independent digest of sorted slug/hash lines from the approved Git blobs.
    # Updating a file and its manifest together must not change the source pin.
    test.assertEqual(inventory.hexdigest(),
                     'ff15b8405b080e44e632d14185cf1bf995bbb4da7742e6a549ca08659dd09352')
    test.assertEqual(pin['index'], {'path': 'index.json', 'sha256': sha256(raw).hexdigest()})


class DesignCatalogTests(unittest.TestCase):
    def test_pinned_catalog(self):
        check_catalog(self, ROOT)
