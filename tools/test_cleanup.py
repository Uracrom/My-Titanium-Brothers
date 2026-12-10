#!/usr/bin/env python3
"""Prove the leftover cleaner only deletes the spans it claims to delete.

Runs the cleaner over every archive conversation and checks, for each message,
that the cleaned text is the original with those spans removed and no other
character changed. Prints a total for each pattern.

  python3 tools/test_cleanup.py
"""
import json
import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'structured'))

from cleanup import (  # noqa: E402
    CLAUDE_COPY, CLAUDE_DATE, CLAUDE_PUA, CLAUDE_RESPONDED, CLAUDE_SEARCHED,
    CLAUDE_V1, CITE, GROK_RENDER, LINK, PATTERN_ORDER, WRITING_CLOSE,
    WRITING_OPEN, clean_text, counts_from, is_pua,
)
from build import load_articles, parse_segments  # noqa: E402


def delete_spans(text, spans):
    """Independent of cleanup.apply_spans. Overlaps and out-of-range spans fail."""
    mask = bytearray(b'\x01') * len(text)
    for start, end, _name, _count in spans:
        if not (0 <= start <= end <= len(text)):
            raise AssertionError('span out of range %s:%s len %s' % (start, end, len(text)))
        for i in range(start, end):
            if mask[i] == 0:
                raise AssertionError('overlapping span at %s' % i)
            mask[i] = 0
    return ''.join(ch for ch, bit in zip(text, mask) if bit)


def span_matches(text, start, end, name):
    snippet = text[start:end]
    if name == GROK_RENDER:
        return snippet.startswith('<grok:render') and snippet.endswith('</grok:render>') and '<argument' in snippet or (
            snippet.startswith('<grok:render') and snippet.endswith('</grok:render>')
        )
    if name == CITE:
        return snippet.startswith('<Cite') and snippet.endswith('/>')
    if name == LINK:
        return snippet.startswith('<Link') or snippet.endswith('/>') or snippet.endswith('</Link>') or snippet.endswith('>')
    if name == WRITING_OPEN:
        body = snippet[:-1] if snippet.endswith('\n') else snippet
        return body.strip().startswith(':::writing{') and body.strip().endswith('}')
    if name == WRITING_CLOSE:
        body = snippet[:-1] if snippet.endswith('\n') else snippet
        return body.strip() == ':::'
    if name == CLAUDE_PUA:
        return snippet != '' and all(is_pua(ch) for ch in snippet)
    if name == CLAUDE_COPY:
        return _line(snippet) == 'Copy'
    if name == CLAUDE_V1:
        return _line(snippet) == 'v1'
    if name == CLAUDE_SEARCHED:
        return _line(snippet) == 'Searched the web'
    if name == CLAUDE_RESPONDED:
        return _line(snippet).startswith('Claude responded:')
    if name == CLAUDE_DATE:
        import re
        return re.match(r'^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}$', _line(snippet)) is not None
    return False


def _line(snippet):
    if snippet.endswith('\n'):
        snippet = snippet[:-1]
    return snippet.strip()


def assert_only_spans(text, collection, where):
    cleaned, removals = clean_text(text, collection)
    deleted = delete_spans(text, removals)
    if deleted != cleaned:
        raise AssertionError('%s: cleaner changed a character outside the leftover spans' % where)
    for start, end, name, _count in removals:
        if not span_matches(text, start, end, name):
            raise AssertionError('%s: span %s is not that pattern: %r' % (where, name, text[start:end][:180]))
    return cleaned, removals


class Synthetic(unittest.TestCase):
    def test_grok_render_inline_and_argument_block(self):
        text = 'shared.<grok:render card_id="z" card_type="citation_card" type="render_inline_citation"><argument name="citation_id">4</argument></grok:render> tail'
        cleaned, removals = assert_only_spans(text, 'grok', 'inline')
        self.assertEqual(cleaned, 'shared. tail')
        self.assertEqual(counts_from(removals)[GROK_RENDER], 1)
        block = 'before\n<grok:render type="render_inline_citation">\n<argument name="citation_id">9</argument>\n</grok:render>\nafter\n'
        cleaned, _removals = assert_only_spans(block, 'claude', 'block')
        self.assertEqual(cleaned, 'before\n\nafter\n')
        self.assertIn('[image]', assert_only_spans('keep [image] here\n', 'grok', 'image')[0])

    def test_fenced_code_html_and_json_stay(self):
        fenced = '```\n<grok:render type="render_inline_citation"></grok:render>\nCopy\n:::\n```\noutside <grok:render type="x"></grok:render>\n'
        cleaned, removals = assert_only_spans(fenced, 'claude', 'fence')
        self.assertIn('<grok:render type="render_inline_citation"></grok:render>', cleaned)
        self.assertIn('\nCopy\n', cleaned)
        self.assertNotIn('outside <grok:render', cleaned)
        self.assertEqual(counts_from(removals)[GROK_RENDER], 1)
        untouched = '<p>Hello</p>\n{"html": "<b>no</b>", "n": 1}\nYou said:\n'
        cleaned, removals = assert_only_spans(untouched, 'chatgpt', 'html-json')
        self.assertEqual(cleaned, untouched)
        self.assertEqual(sum(counts_from(removals).values()), 0)

    def test_chatgpt_markers_keep_inner_text(self):
        text = (
            'intro\n'
            ':::writing{variant="document" id="1" title="Note"}\n'
            'kept body\n'
            ':::\n'
            'end <Cite refs={["turn1"]}/>\n'
            'see <Link url={turn1.url.uri} title="Official export instructions"/>.\n'
            'pair <Link url={turn2.url.uri}>visible words</Link> done\n'
        )
        cleaned, removals = assert_only_spans(text, 'chatgpt', 'chatgpt')
        self.assertIn('kept body', cleaned)
        self.assertNotIn(':::writing', cleaned)
        self.assertNotIn('\n:::\n', cleaned)
        self.assertNotIn('<Cite', cleaned)
        self.assertIn('Official export instructions.', cleaned)
        self.assertIn('pair visible words done', cleaned)
        self.assertNotIn('<Link', cleaned)
        counts = counts_from(removals)
        self.assertEqual(counts[WRITING_OPEN], 1)
        self.assertEqual(counts[WRITING_CLOSE], 1)
        self.assertEqual(counts[CITE], 1)
        self.assertEqual(counts[LINK], 2)
        # The same markers in a Claude conversation are someone else's words, not Claude chrome.
        kept, removals = assert_only_spans(text, 'claude', 'not-chatgpt')
        self.assertIn(':::writing{variant="document" id="1" title="Note"}', kept)
        self.assertEqual(counts_from(removals)[WRITING_OPEN], 0)

    def test_claude_chrome_and_the_lines_that_stay(self):
        icon = '\ue056'
        text = (
            'Alex\n\nHello\n\n'
            + icon + '\n' + icon + '\nFeb 9\n\n'
            'Claude\n\n'
            'Claude responded: Hello there\n\n'
            'Hello there\n'
            'Searched the web\n'
            'Searched the web, read a page\n'
            + '\ue09c\nCopy\n\ue027\nv1\n'
            'You said:\n'
            '[image]\n'
        )
        cleaned, removals = assert_only_spans(text, 'claude', 'claude')
        self.assertNotIn('Claude responded:', cleaned)
        self.assertIn('Hello there', cleaned)
        self.assertNotIn('\nSearched the web\n', cleaned)
        self.assertIn('Searched the web, read a page', cleaned)
        self.assertNotIn('\nCopy\n', cleaned)
        self.assertNotIn('\nv1\n', cleaned)
        self.assertNotIn('Feb 9', cleaned)
        self.assertNotIn(icon, cleaned)
        self.assertIn('You said:', cleaned)
        self.assertIn('[image]', cleaned)
        counts = counts_from(removals)
        self.assertEqual(counts[CLAUDE_RESPONDED], 1)
        self.assertEqual(counts[CLAUDE_SEARCHED], 1)
        self.assertEqual(counts[CLAUDE_COPY], 1)
        self.assertEqual(counts[CLAUDE_V1], 1)
        self.assertEqual(counts[CLAUDE_DATE], 1)
        self.assertGreater(counts[CLAUDE_PUA], 0)
        # A date inside a sentence, and the same chrome in a Grok conversation, stay.
        prose = 'The note was\nFeb 9\nand then more.\n'
        self.assertEqual(assert_only_spans(prose, 'claude', 'prose-date')[0], prose)
        self.assertIn('Copy', assert_only_spans('Copy\nFeb 9\n', 'grok', 'grok-keeps-copy')[0])


def run_archive():
    os.chdir(ROOT)
    article = load_articles()
    index = json.load(open(os.path.join(ROOT, 'index.json'), encoding='utf-8'))
    totals = {name: 0 for name in PATTERN_ORDER}
    articles = {name: set() for name in PATTERN_ORDER}
    entries = {name: set() for name in PATTERN_ORDER}
    messages = 0
    segments = 0
    image_before = image_after = 0
    you_said_before = you_said_after = 0
    stable_cleaned = False
    for entry in index['conversations']:
        col = entry['collection']
        for url in entry['parts']:
            filename, anchor, text = article(url)
            where = '%s#%s' % (filename, anchor)
            segments += 1
            cleaned, removals = assert_only_spans(text, col, where)
            counts = counts_from(removals)
            for name, count in counts.items():
                totals[name] += count
                if count:
                    articles[name].add(where)
                    entries[name].add(entry['id'])
            image_before += sum(1 for line in text.split('\n') if line.strip() == '[image]')
            image_after += sum(1 for line in cleaned.split('\n') if line.strip() == '[image]')
            you_said_before += sum(1 for line in text.split('\n') if line.strip() == 'You said:')
            you_said_after += sum(1 for line in cleaned.split('\n') if line.strip() == 'You said:')
            msgs, _segs, _flags = parse_segments([text], col, True)
            msgs_cleaned, _segs2, _flags2 = parse_segments([cleaned], col, True)
            if [m['spk'] for m in msgs] != [m['spk'] for m in msgs_cleaned]:
                raise AssertionError('%s: cleanup changed speaker boundaries' % where)
            if len(msgs) != len(msgs_cleaned):
                raise AssertionError('%s: cleanup changed the message count' % where)
            part_total = {name: 0 for name in PATTERN_ORDER}
            for msg, msg_cleaned in zip(msgs, msgs_cleaned):
                if len(msg['parts']) != len(msg_cleaned['parts']):
                    raise AssertionError('%s: cleanup split a message' % where)
                for part, part_cleaned in zip(msg['parts'], msg_cleaned['parts']):
                    messages += 1
                    original = '\n'.join(part['lines'])
                    part_cleaned_text, part_removals = assert_only_spans(original, col, where + ' message')
                    if part_cleaned_text != '\n'.join(part_cleaned['lines']):
                        raise AssertionError('%s: message cleanup does not match cleaning the segment' % where)
                    for name, count in counts_from(part_removals).items():
                        part_total[name] += count
            if part_total != counts:
                raise AssertionError('%s: leftover spans fell outside message text %s vs %s' % (where, part_total, counts))
            if anchor == '2026-08-29-stable-vs-equilibrio-origins':
                if 'grok:render' in cleaned:
                    raise AssertionError('Stable vs Equilíbrio Origins cleaned text still has grok:render')
                disk = open(os.path.join(ROOT, filename), encoding='utf-8').read()
                if 'grok:render' not in disk and '&lt;grok:render' not in disk:
                    raise AssertionError('archive page lost its grok:render text')
                stable_cleaned = True
    if not stable_cleaned:
        raise AssertionError('did not find Stable vs Equilíbrio Origins')
    if image_before != image_after:
        raise AssertionError('[image] placeholders changed: %s -> %s' % (image_before, image_after))
    if you_said_before != you_said_after:
        raise AssertionError('"You said:" lines changed: %s -> %s' % (you_said_before, you_said_after))
    print('Checked %d archive segments, %d message parts.' % (segments, messages))
    print('pattern\tcount\tarticles\tindex entries')
    for name in PATTERN_ORDER:
        print('%s\t%d\t%d\t%d' % (name, totals[name], len(articles[name]), len(entries[name])))
    print('[image] lines kept: %d' % image_after)
    print('"You said:" lines kept: %d' % you_said_after)
    return totals


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Synthetic)
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    if not result.wasSuccessful():
        return 1
    run_archive()
    return 0


if __name__ == '__main__':
    sys.exit(main())
