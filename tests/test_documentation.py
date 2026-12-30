"""Check the trial index and repository-local Markdown links without a game install."""
from collections import Counter
from pathlib import Path
import re
import unittest
from urllib.parse import unquote

from missions.trials import CASES


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
EXPERIMENTS = DOCS / 'experiments'


def anchors(text):
    # These docs use ATX headings. Keep the label of a link inside a heading.
    for title in re.findall(r'^#+ +(.+)$', text, re.M):
        title = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', title)
        yield re.sub(r'[^\w -]', '', title.lower().strip()).replace(' ', '-')


class DocumentationTest(unittest.TestCase):
    def test_every_trial_has_one_entry_and_record_linked_from_index(self):
        index = EXPERIMENTS / 'README.md'
        contents = index.read_text(encoding='utf-8')
        names = []
        for path in EXPERIMENTS.glob('*.md'):
            text = path.read_text(encoding='utf-8')
            for name in re.findall(r'^### ([a-z0-9]+)$', text, re.M):
                names.append(name)
                target = '' if path == index else path.name
                self.assertIn(f']({target}#{name})', contents, name)
                self.assertEqual(text.splitlines().count(f'#### {name} 记录'), 1, name)
        self.assertEqual(Counter(names), Counter(CASES.keys()))

    def test_local_links_and_headings(self):
        pages = {p: p.read_text(encoding='utf-8') for p in (*ROOT.glob('*.md'), *DOCS.rglob('*.md'))}
        titles = {p: set(anchors(body)) for p, body in pages.items()}
        for page, text in pages.items():
            for url in re.findall(r'\]\(([^)\n]+)\)', text):
                if ':' in url or url.startswith('//'):
                    continue
                name, _, heading = unquote(url).partition('#')
                target = (page.parent / name).resolve() if name else page
                with self.subTest(page=page.relative_to(ROOT), url=url):
                    self.assertTrue(target.is_relative_to(ROOT) and target.exists(), target)
                    if heading and target.suffix == '.md':
                        self.assertIn(heading, titles[target])
