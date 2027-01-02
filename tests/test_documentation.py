"""Audit project documentation against registered missions and experiments, offline."""
from collections import Counter
from pathlib import Path
import re
import unittest
from urllib.parse import unquote

from missions.registry import MISSIONS, lookup
from missions.trials import CASES


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
EXPERIMENTS = DOCS / 'experiments'
ENTRY_POINTS = (ROOT / 'README.md', ROOT / 'AGENTS.md', DOCS / 'ROADMAP.md')
LINK = re.compile(r'\]\(([^)\n]+)\)')
BOOKMARK = re.compile(r'<a name="([^"]+)"></a>')


def anchors(text):
    # These docs use ATX headings. Keep the label of a link inside a heading.
    for title in re.findall(r'^#+ +(.+)$', text, re.M):
        title = re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', title)
        yield re.sub(r'[^\w -]', '', title.lower().strip()).replace(' ', '-')


def local_links(page, text):
    for url in LINK.findall(text):
        if ':' in url or url.startswith('//'):
            continue
        name, _, heading = unquote(url).partition('#')
        target = (page.parent / name).resolve() if name else page
        yield url, target, heading


class DocumentationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {p: p.read_text(encoding='utf-8')
                     for p in (*ROOT.glob('*.md'), *DOCS.rglob('*.md'))}
        cls.titles = {p: set(anchors(body)) for p, body in cls.pages.items()}

    def test_every_trial_has_one_entry_and_record_linked_from_index(self):
        index = EXPERIMENTS / 'README.md'
        contents = self.pages[index]
        names = []
        for path in EXPERIMENTS.rglob('*.md'):
            text = self.pages[path]
            sections = re.split(r'^### ([a-z0-9]+)$', text, flags=re.M)
            record = re.compile(r'^#### ([a-z0-9]+) 记录$', re.M)
            self.assertFalse(record.search(sections[0]), path)
            for name, body in zip(sections[1::2], sections[2::2], strict=True):
                self.assertEqual(record.findall(body), [name], path)
                names.append(name)
                target = '' if path == index else path.relative_to(EXPERIMENTS).as_posix()
                self.assertIn(f']({target}#{name})', contents, name)
        self.assertEqual(Counter(names), Counter(CASES.keys()))

    def test_local_links_and_headings(self):
        for page, text in self.pages.items():
            for url, target, heading in local_links(page, text):
                with self.subTest(page=page.relative_to(ROOT), url=url):
                    self.assertTrue(target.is_relative_to(ROOT) and target.exists(), target)
                    if heading and target.suffix == '.md':
                        # Link directly to the record. Old bookmarks are for external readers.
                        self.assertIn(heading, self.titles[target])

    def test_bookmarks_point_to_moved_sections(self):
        for page, text in self.pages.items():
            # A legacy URL should land on a link to the same section in its new home.
            seen = set()
            for line in text.splitlines():
                for name in BOOKMARK.findall(line):
                    with self.subTest(page=page.name, name=name):
                        self.assertNotIn(name, self.titles[page] | seen)
                        seen.add(name)
                        tail = line.split(f'<a name="{name}"></a>', 1)[1]
                        link = next(local_links(page, tail), None)
                        self.assertIsNotNone(link)
                        _, target, anchor = link
                        self.assertNotEqual(target, page)
                        self.assertEqual(name, anchor)
                        self.assertIn(name, self.titles[target])

    def test_topics_are_listed_at_an_entry_point(self):
        linked = {target for page in ENTRY_POINTS
                  for _, target, _ in local_links(page, self.pages[page])}
        missing = set(self.pages) - linked - set(ENTRY_POINTS)
        self.assertFalse(missing, sorted(missing))

    def build_rows(self, text):
        rows = re.findall(
            r'^\| `python -m missions\.build (\d+)(?: --variant ([\w-]+))?` \| .*? \| `新关卡/([^`]+)/` \|$',
            text, re.M)
        listed = []
        for number, key, folder in rows:
            spec = lookup(int(number), key or 'default')
            self.assertEqual(spec.out.name, folder, spec.key)
            listed.append((int(number), spec.key))
        return listed

    def test_version_tables_follow_registry(self):
        home = self.build_rows(self.pages[ROOT / 'README.md'])
        bay = self.pages[DOCS / 'snow-echo.md']
        current, history = bay.split('### 历史实测与对照')
        featured = self.build_rows(current)
        self.assertEqual(len(featured), 2)
        self.assertEqual(featured[0], (1, lookup(1).key))
        self.assertCountEqual(featured + self.build_rows(history), [(1, k) for k in MISSIONS[1]])
        others = [(n, k) for n, group in MISSIONS.items() if n != 1 for k in group]
        self.assertCountEqual(home, featured + others)

    def test_no_duplicated_run_paragraphs(self):
        # A run can support many findings. Keep each detailed observation in one place.
        sources = {}
        for page, text in self.pages.items():
            for i, line in enumerate(text.splitlines(), 1):
                if not re.search(r'RA2-\d{8}-\d{6}', line) or len(line) < 100:
                    continue
                key = LINK.sub(']()', line.strip())
                here = f'{page.relative_to(ROOT)}:{i}'
                self.assertNotIn(key, sources, f'{here} repeats {sources.get(key)}')
                sources[key] = here
