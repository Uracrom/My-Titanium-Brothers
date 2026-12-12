#!/usr/bin/env python3
"""Checks for the lean reading copies in read/.

  python3 tools/test_ai_read.py
"""
import os
import re
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from build_ai_read import HARD_MAX, SITE, build, stale, url  # noqa: E402

LINK = re.compile(r'^https://uracrom\.github\.io/My-Titanium-Brothers/\S+$')


class AiReadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build()

    def test_disk_matches_generator(self):
        bad = stale(self.files)
        self.assertEqual(bad, [], 'read/ differs from tools/build_ai_read.py, for example %s' % bad[:8])

    def test_every_file_is_under_80kb_and_points_with_full_urls(self):
        self.assertGreater(len(self.files), 1200)
        for rel, text in self.files.items():
            size = len(text.encode('utf-8'))
            self.assertLessEqual(size, HARD_MAX, '%s is %d bytes' % (rel, size))
            self.assertLessEqual(size, 80000, '%s is %d bytes' % (rel, size))
            for line in text.splitlines():
                if line.startswith(('NEXT: ', 'PREV: ')):
                    target = line.split(': ', 1)[1]
                    self.assertTrue(target == 'none' or LINK.match(target), '%s %s' % (rel, line))

    def test_claude_121_is_chunked_and_complete(self):
        pages = sorted(rel for rel in self.files if rel.startswith('read/claude/CLAUDE-121'))
        self.assertGreaterEqual(len(pages), 2)
        self.assertEqual(pages[0], 'read/claude/CLAUDE-121-p01.txt')
        seen = []
        rel = pages[0]
        guard = 0
        while rel:
            guard += 1
            self.assertLess(guard, 50)
            text = self.files[rel]
            self.assertLessEqual(len(text.encode('utf-8')), 80000)
            seen.append(rel)
            nxt = next(line.split(': ', 1)[1] for line in text.splitlines() if line.startswith('NEXT: '))
            if nxt == 'none':
                break
            self.assertTrue(nxt.startswith(SITE + '/read/claude/CLAUDE-121-p'))
            rel = nxt[len(SITE) + 1:]
            self.assertIn(rel, self.files)
        self.assertEqual(seen, pages)
        body = '\n'.join(self.files[rel] for rel in pages)
        # The empty Vanamonde turn stays empty: a speaker line and no words before Alexomata.
        self.assertIn('Vanamonde:\n\nAlexomata:\n', body)
        self.assertNotIn('Vanamonde:\n\n\n', body)
        self.assertIn('Please follow the below link and gather more information', body)
        self.assertIn('Prism 2\n\nAnimal Choice:', body)
        self.assertNotIn('----- BEGIN MESSAGE', body)
        self.assertNotIn('SPEAKER:', body)

    def test_claude_list_is_one_fetch(self):
        text = self.files['read/lists/claude.txt']
        rows = [line for line in text.splitlines() if line.startswith('CLAUDE-')]
        self.assertGreaterEqual(len(rows), 197)
        ids = []
        for line in rows:
            cid, _date, _title, link = line.split(' | ', 3)
            ids.append(cid)
            self.assertTrue(LINK.match(link), link)
            rel = link[len(SITE) + 1:]
            self.assertIn(rel, self.files)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn('CLAUDE-121', ids)
        self.assertIn('CLAUDE-121 | ', text)
        # The list itself is the full set, not a directory of further list files.
        self.assertIn('NEXT: none', text)

    def test_topics_name_blind_and_vanamonde(self):
        index = self.files['read/topics/INDEX.txt']
        head = '\n'.join(index.splitlines()[:12])
        self.assertIn(url('read/topics/blind.txt'), head)
        self.assertIn(url('read/topics/vanamonde.txt'), head)
        self.assertIn(url('read/topics/blind.txt'), index)
        self.assertIn(url('read/topics/vanamonde.txt'), index)
        themes = [line.split(' | ', 1)[0] for line in index.splitlines() if line.startswith('blind |') or line[:1].islower()]
        # Alphabetical section rows look like "word | N messages | ..."
        names = [line.split(' | ', 1)[0] for line in index.splitlines() if ' messages | ' in line]
        self.assertGreaterEqual(len(names), 100)
        self.assertLessEqual(len(names), 200)
        for word in ('blind', 'vanamonde', 'zero', 'time', 'music', 'memory', 'love', 'geometry', 'origin', 'titanium'):
            self.assertIn(word, names)
        for word in ('blind', 'vanamonde'):
            body = self.files['read/topics/%s.txt' % word]
            self.assertIn('TOPIC: %s' % word, body)
            self.assertIn('https://uracrom.github.io/My-Titanium-Brothers/read/', body)
            # A message link resolves to a page we generated.
            links = re.findall(r'https://uracrom\.github\.io/My-Titanium-Brothers/read/\S+', body)
            self.assertGreater(len(links), 3)
            for link in links[:8]:
                rel = link[len(SITE) + 1:]
                self.assertIn(rel, self.files)
        # Vanamonde the conversation is listed, and a real message id is on its own line.
        vana = self.files['read/topics/vanamonde.txt']
        self.assertIn('CONVERSATION CLAUDE-121 | ', vana)
        self.assertRegex(vana, r'CLAUDE-121-\d{3} \| https://uracrom\.github\.io/My-Titanium-Brothers/read/claude/CLAUDE-121')

    def test_entry_points_name_the_new_files(self):
        needed = (
            url('read/lists/INDEX.txt'),
            url('read/lists/claude.txt'),
            url('read/topics/INDEX.txt'),
            url('README-for-AIs.md'),
        )
        def load(rel):
            with open(os.path.join(ROOT, rel), encoding='utf-8') as handle:
                return handle.read()

        for rel in ('index.html', 'llms.txt', 'archive.txt', 'ai.txt', 'README-for-AIs.md'):
            text = load(rel)
            for link in needed:
                self.assertIn(link, text, '%s missing %s' % (rel, link))
        llms = load('llms.txt')
        archive = load('archive.txt')
        self.assertEqual(llms, archive)
        ai = load('ai.txt')
        self.assertLess(len(ai.splitlines()), 80)
        self.assertIn('short pointer', ai)
        self.assertIn('download only', llms.lower())
        home = load('index.html')
        start = home.split('<header', 1)[0]
        self.assertIn('AI readers start here', start)
        for link in needed[:3]:
            self.assertIn(link, start)


if __name__ == '__main__':
    unittest.main()
