#!/usr/bin/env python3
"""Remove interface leftovers from derived conversation text.

The archive HTML, raw transcripts, full-text pages, and llms-full.txt stay
verbatim. This module is applied when the structured reading copy is built.
It only deletes spans that match the leftover patterns below. Every other
character is kept, in order.

Patterns
- <grok:render ...>...</grok:render>, including inner <argument> lines, in every collection.
- ChatGPT only: a :::writing{...} line and its matching closing ::: line (the text
  between them stays); <Cite refs={...}/>; <Link url={...}> tags. A self-closing
  Link keeps its title attribute, which is the link text in this export. A paired
  Link keeps the text between the tags.
- Claude only: private-use icon characters (U+E000–U+F8FF and the supplementary
  private-use planes); a line that is only Copy, v1, or Searched the web; a line
  that is a "Claude responded: ..." summary; a short date line such as "Feb 9"
  that sits between messages next to those icon characters.

Grok "[image]" placeholders, lines that are only "You said:", and fenced code
blocks (``` or ~~~) are not edited. Ordinary HTML and JSON that do not match
these patterns are not edited.
"""
import os
import re
import sys

# Names are the totals printed by tools/test_cleanup.py.
GROK_RENDER = 'grok:render'
WRITING_OPEN = 'writing-open'
WRITING_CLOSE = 'writing-close'
CITE = 'cite'
LINK = 'link'
CLAUDE_PUA = 'claude-pua'
CLAUDE_COPY = 'claude-copy'
CLAUDE_V1 = 'claude-v1'
CLAUDE_SEARCHED = 'claude-searched'
CLAUDE_RESPONDED = 'claude-responded'
CLAUDE_DATE = 'claude-date'

PATTERN_ORDER = (
    GROK_RENDER, WRITING_OPEN, WRITING_CLOSE, CITE, LINK,
    CLAUDE_PUA, CLAUDE_COPY, CLAUDE_V1, CLAUDE_SEARCHED,
    CLAUDE_RESPONDED, CLAUDE_DATE,
)

RENDER_RE = re.compile(r'<grok:render\b[^>]*>.*?</grok:render>', re.S)
CITE_RE = re.compile(r'<Cite\b[^>]*/>')
LINK_SELF_RE = re.compile(r'<Link\b[^>]*/>')
# The character before '>' must not be '/', so a self-closing <Link .../> is not an opening tag.
LINK_PAIRED_RE = re.compile(r'<Link\b[^>]*[^/]>(.*?)</Link>', re.S)
LINK_TITLE_RE = re.compile(r'\btitle="([^"]*)"')
WRITING_OPEN_RE = re.compile(r'^:::writing\{.*\}$')
DATE_RE = re.compile(r'^(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+\d{1,2}$')
PART_RE = re.compile(r'^Part\s+\d+\s+of\s+\d+$')
FENCE_RE = re.compile(r'^[ ]{0,3}(`{3,}|~{3,})(.*)$')
EXACT_LINES = {
    'Copy': CLAUDE_COPY,
    'v1': CLAUDE_V1,
    'Searched the web': CLAUDE_SEARCHED,
}
UI_SKIP = frozenset(EXACT_LINES)


def is_pua(ch):
    o = ord(ch)
    return (0xE000 <= o <= 0xF8FF) or (0xF0000 <= o <= 0xFFFFD) or (0x100000 <= o <= 0x10FFFD)


def is_pua_only(text):
    return bool(text) and all(is_pua(ch) or ch.isspace() for ch in text)


def line_bounds(text):
    """Yield (start, end, content). end includes the line's newline when it has one."""
    offset = 0
    length = len(text)
    while offset < length:
        nl = text.find('\n', offset)
        if nl == -1:
            yield offset, length, text[offset:]
            return
        yield offset, nl + 1, text[offset:nl]
        offset = nl + 1


def fence_ranges(text):
    """Byte ranges of fenced code blocks, including the fence lines. Unclosed fences run to the end."""
    ranges = []
    open_start = None
    fence_char = None
    fence_len = 0
    for start, end, content in line_bounds(text):
        match = FENCE_RE.match(content)
        if not match:
            continue
        token, rest = match.group(1), match.group(2)
        if open_start is None:
            open_start = start
            fence_char = token[0]
            fence_len = len(token)
        elif token[0] == fence_char and len(token) >= fence_len and rest.strip() == '':
            ranges.append((open_start, end))
            open_start = None
    if open_start is not None:
        ranges.append((open_start, len(text)))
    return ranges


def overlaps(start, end, ranges):
    for left, right in ranges:
        if start < right and end > left:
            return True
    return False


def _classify_line(line):
    """Speaker-label test from the structured build. Imported lazily to avoid a cycle."""
    structured = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'structured')
    if structured not in sys.path:
        sys.path.insert(0, structured)
    from build import classify_line
    return classify_line(line)


def _meaningful(lines, index, step):
    """Next or previous line that is not blank and not Claude UI chrome. None at the edge."""
    i = index + step
    while 0 <= i < len(lines):
        stripped = lines[i].strip()
        if stripped == '' or is_pua_only(stripped) or stripped in UI_SKIP or stripped.startswith('Claude responded:'):
            i += step
            continue
        return stripped
    return None


def _is_ui_date(lines, index):
    """A Claude date stamp between messages, sitting next to the icon characters."""
    if not DATE_RE.match(lines[index].strip()):
        return False
    if not is_pua_only(_neighbor_pua(lines, index) or ''):
        # _neighbor_pua returns the nearby pua line, or None.
        return False
    nxt = _meaningful(lines, index, 1)
    if nxt is None:
        return True
    if PART_RE.match(nxt) or nxt.startswith('Artifact:'):
        return True
    # The published speaker line for the human is Alexomata. It is the same
    # boundary the cleaner already accepted when the line read Alex.
    if nxt == 'Alexomata':
        return True
    hit = _classify_line(nxt)
    return bool(hit) and hit[1] == 'label'


def _neighbor_pua(lines, index):
    """The private-use line just above this date, skipping blanks and other UI lines."""
    i = index - 1
    while i >= 0:
        stripped = lines[i].strip()
        if stripped == '' or stripped in UI_SKIP or stripped.startswith('Claude responded:'):
            i -= 1
            continue
        if is_pua_only(stripped):
            return stripped
        return None
    return None


def collection_of(article_key):
    """'archive-chatgpt-whatsapp-12.html#anchor' -> 'chatgpt-whatsapp'."""
    filename = article_key.split('#', 1)[0]
    if filename.startswith('archive-') and filename.endswith('.html'):
        stem = filename[len('archive-'):-len('.html')]
    else:
        stem = filename
    parts = stem.split('-')
    while parts and parts[-1].isdigit():
        parts.pop()
    return '-'.join(parts)


def find_removals(text, collection):
    """Return (start, end, pattern, counts) spans. They do not overlap and skip fenced code.

    counts is false for the second slice of a Link tag, so a tag is counted once.
    """
    if not text:
        return []
    protected = fence_ranges(text)
    # (start, end, pattern, count_me). A Link tag is two slices and only the first counts.
    chosen = []

    def add(start, end, name, count=True):
        if end <= start:
            return False
        if overlaps(start, end, protected) or overlaps(start, end, [(s, e) for s, e, _n, _c in chosen]):
            return False
        chosen.append((start, end, name, count))
        return True

    for match in RENDER_RE.finditer(text):
        add(match.start(), match.end(), GROK_RENDER)

    if collection == 'chatgpt':
        for match in CITE_RE.finditer(text):
            add(match.start(), match.end(), CITE)
        for match in LINK_SELF_RE.finditer(text):
            title = LINK_TITLE_RE.search(match.group(0))
            if title:
                value_start = match.start() + title.start(1)
                value_end = match.start() + title.end(1)
                if add(match.start(), value_start, LINK, True):
                    add(value_end, match.end(), LINK, False)
            else:
                add(match.start(), match.end(), LINK, True)
        for match in LINK_PAIRED_RE.finditer(text):
            inner = match.group(1)
            inner_start = match.start(1)
            if add(match.start(), inner_start, LINK, True):
                add(inner_start + len(inner), match.end(), LINK, False)
        pending = None
        for start, end, content in line_bounds(text):
            if overlaps(start, end, protected):
                continue
            stripped = content.strip()
            if WRITING_OPEN_RE.match(stripped):
                pending = (start, end)
            elif stripped == ':::' and pending is not None:
                add(pending[0], pending[1], WRITING_OPEN)
                add(start, end, WRITING_CLOSE)
                pending = None

    if collection == 'claude':
        contents = [(start, end, content) for start, end, content in line_bounds(text)]
        raw_lines = [content for _s, _e, content in contents]
        for index, (start, end, content) in enumerate(contents):
            stripped = content.strip()
            name = EXACT_LINES.get(stripped)
            if name:
                add(start, end, name)
            elif stripped.startswith('Claude responded:'):
                add(start, end, CLAUDE_RESPONDED)
            elif _is_ui_date(raw_lines, index):
                add(start, end, CLAUDE_DATE)
        for index, ch in enumerate(text):
            if is_pua(ch):
                add(index, index + 1, CLAUDE_PUA)

    chosen.sort(key=lambda item: (item[0], item[1]))
    return [(start, end, name, count) for start, end, name, count in chosen]


def apply_spans(text, spans):
    for start, end, _name, _count in sorted(spans, key=lambda item: item[0], reverse=True):
        text = text[:start] + text[end:]
    return text


def clean_text(text, collection):
    """Return (cleaned_text, removals). cleaned_text is text with exactly those spans deleted."""
    removals = find_removals(text, collection)
    return apply_spans(text, removals), removals


def counts_from(removals):
    """One count per leftover. A Link tag is two slices and the second slice does not count."""
    counts = {name: 0 for name in PATTERN_ORDER}
    for _start, _end, name, count in removals:
        if count:
            counts[name] += 1
    return counts
