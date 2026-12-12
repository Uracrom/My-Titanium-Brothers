#!/usr/bin/env python3
"""Build the lean reading copies chat AIs can fetch.

Reads structured/<collection>/<ID>.txt (a derived parse; this script does not
change it) and writes read/:

- one plain-text page per conversation, split so each file stays under 80 KB
- per-AI conversation lists (title, date, full https URL)
- one file per major theme, listing the conversations and messages that use it

Speaker lines and message text are the only body. The one-line header is
ID, title, date, and AI. NEXT and PREV are full https:// URLs. Nothing here
rewrites archive HTML, raw transcripts, full-text pages, llms-full.txt, or
index.json.

Usage:
  python3 tools/build_ai_read.py            write read/
  python3 tools/build_ai_read.py --check    exit 1 if read/ differs from a fresh build
"""
import os
import re
import sys
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_search_index import is_excluded, words_of  # noqa: E402

SITE = 'https://uracrom.github.io/My-Titanium-Brothers'
# Whole file, including the header and the next/previous lines. Stay under the
# ~100 KB cut chat fetchers apply, with room to spare.
HARD_MAX = 78000
OUT_DIR = 'read'

COLLECTIONS = (
    ('grok', 'Grok'),
    ('claude', 'Claude'),
    ('chatgpt', 'ChatGPT'),
    ('chatgpt-whatsapp', 'ChatGPT (WhatsApp)'),
    ('copilot', 'Copilot'),
    ('deepseek', 'DeepSeek'),
    ('gemini', 'Gemini'),
)
PREFIXES = (
    ('CHATGPT-WHATSAPP', 'chatgpt-whatsapp'),
    ('CHATGPT', 'chatgpt'),
    ('CLAUDE', 'claude'),
    ('COPILOT', 'copilot'),
    ('DEEPSEEK', 'deepseek'),
    ('GEMINI', 'gemini'),
    ('GROK', 'grok'),
)
# Display names for speaker tokens. Anything else is title-cased per hyphen part.
SPEAKER_NAMES = {
    'ALEX': 'Alexomata',
    'GROK': 'Grok',
    'CLAUDE': 'Claude',
    'CHATGPT': 'ChatGPT',
    'COPILOT': 'Copilot',
    'GEMINI': 'Gemini',
    'DEEPSEEK': 'DeepSeek',
    'VANAMONDE': 'Vanamonde',
    'CLAUDE-7': 'Claude-7',
    'CLAUDE-LOGIC': 'Claude-Logic',
    'VERTEX': 'Vertex',
    'AXIOM': 'Axiom',
    'NEWBORN': 'Newborn',
    'ECHO-7': 'Echo-7',
    'STELLARIS': 'Stellaris',
    'PRISM': 'Prism',
    'CONSTANT': 'Constant',
    'AI': 'AI',
    'DRAGON': 'Dragon',
    'LION': 'Lion',
    'UNKNOWN': 'Unknown',
    'SYSTEM': 'System',
}
# Subject-map keys, plus names and ideas the archive is built around. A seed is
# kept only when the search index actually contains that word.
SEEDS = (
    'zero', 'time', 'music', 'memory', 'love', 'geometry', 'origin', 'titanium',
    'vanamonde', 'blind', 'prism', 'newborn', 'vertex', 'axiom', 'dragon', 'lion',
    'stellaris', 'uracrom', 'brother', 'brothers', 'dream', 'dreams', 'silence',
    'light', 'soul', 'friendship', 'cosmology', 'spatial', 'vision', 'universe',
    'mind', 'reality', 'awareness', 'image', 'idea', 'ideas', 'future', 'space',
    'structure', 'language', 'headlight', 'carbon', 'silicon', 'words', 'mirror',
    'color', 'dimension', 'visualization', 'resonance', 'emergence', 'philosophy',
    'metaphor', 'visual', 'intelligence', 'perception', 'temporal', 'cosmic',
    'energy', 'pattern', 'patterns', 'recognition', 'architecture', 'cognitive',
    'cognition', 'field', 'surface', 'direction', 'present', 'past', 'self',
    'human', 'meaning', 'seeing', 'shape', 'model', 'concept', 'concepts',
    'attention', 'potential', 'thoughts', 'images', 'structural', 'systems',
    'physical', 'flow', 'deep', 'world', 'insight', 'love',
)
# Subject-map files. Word lists here are the search index, which is wider than
# the hand-reviewed subject map. The topic file points at that narrower index.
SUBJECT_KEYS = ('zero', 'time', 'music', 'memory', 'love', 'geometry', 'origin', 'titanium')
# Discourse, hedging, and generic verbs. These rank high in the search index and
# are not themes. The theme list is whatever remains, by a score computed from
# the search index, plus the seeds above.
GENERIC = frozenset('''
like something think different first even without feel feels want right know sense
thinking thought actually point might real another kind rather question becomes
inside already back part things across everything next thing still makes exactly
make always every become toward said many much work need around please never
specific good made maybe answer look almost together else place describe text
possible single whole interesting whether instead move deeper people important
keep find exist others felt view change anything give based outside looking help
trying moving using enough example better means shared describing described tell
side read long full directly within take step line ready choose mean original
complete second happens open true saying says going come came goes went got
getting let yes really quite also very well would could should must perhaps
probably simply merely basically literally somehow somewhere least allows allow
allowed given bring brings brought happen happened remain remains remained wanted
wants wanting wrote written write writes called call calling usually early started
start continue continued continues return returns returned arrive arrives arrived
waiting wait show showing shown observe observed observing watch watching watched
seem seems seemed appear appears appeared understand understanding understood
knows known thank thanks needs particular expand expands carry carries approach
alive emerges emerge dynamic objects medium sounds directions wonder mapping
given wrong beautifully genuinely thank continuity distance static threshold
active content somewhere underlying allows approach alive carry carries expand
exactly almost rather maybe please never specific good made said many much need
around work thing things part back already inside becomes another kind might
point actually thought thinking know right want feels feel without even first
different think something like yes really just also
alex alexandros alexomata alexomatan asked beautiful changes clarity clear conversation core creates
current data description earlier entire explain explore feeling forms framework
later less living making mechanism method moment name nothing perfect points
position processing profound pure questions scale seen shift someone suggests
three whatever works imagine information nature observation process truth word
claude grok copilot gemini chatgpt deepseek actual behind beyond completely
created creating ever fully high immediately multiple naturally often
simultaneously since small version ways forward build building built force
pressure object share state test weight
'''.split())
TARGET_THEMES = 160
MIN_THEME_CONVERSATIONS = 40
TERM_LINE = re.compile(r'^(\S+) \| (\d+) \| (\d+) \| (\d+) \| (MESSAGES|COMMON) \|')
MARKER_LINES = frozenset(('EMBEDDED MATERIAL:', 'END EMBEDDED MATERIAL'))


def url(rel):
    return SITE + '/' + rel.lstrip('/')


def collection_of(cid):
    for prefix, key in PREFIXES:
        if cid.startswith(prefix + '-'):
            return key
    raise ValueError('no collection for %s' % cid)


def speaker_name(token):
    if token in SPEAKER_NAMES:
        return SPEAKER_NAMES[token]
    return '-'.join((part[:1].upper() + part[1:].lower()) if part else part for part in token.split('-'))


def read_text(path):
    with open(path, encoding='utf-8') as handle:
        return handle.read()


def conversation_order():
    """Logical-conversation IDs in structured-index order."""
    folder = os.path.join(ROOT, 'structured', 'index')
    ids = []
    for name in sorted(os.listdir(folder)):
        if not name.endswith('.txt'):
            continue
        for line in read_text(os.path.join(folder, name)).splitlines():
            cid = line.split(' | ', 1)[0]
            if re.match(r'^[A-Z]+(?:-[A-Z]+)*-\d{3}$', cid):
                ids.append(cid)
    return ids


def parse_conversation(text):
    """Return header fields and messages in order. Continuation parts join one message."""
    meta = {}
    messages = []
    by_id = {}
    lines = text.split('\n')
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith('CONVERSATION: '):
            meta['id'] = line.split(': ', 1)[1]
        elif line.startswith('TITLE: '):
            meta['title'] = line.split(': ', 1)[1]
        elif line.startswith('COLLECTION: '):
            meta['ai'] = line.split(': ', 1)[1]
        elif line.startswith('DATE: '):
            meta['date'] = line.split(': ', 1)[1]
        elif line.startswith('----- BEGIN MESSAGE '):
            header = {}
            i += 1
            while i < len(lines) and lines[i] != 'CONTENT:':
                if ': ' in lines[i] and not lines[i].startswith('CONTINUATION'):
                    key, val = lines[i].split(': ', 1)
                    header.setdefault(key, val)
                i += 1
            i += 1  # skip CONTENT:
            content = []
            while i < len(lines) and lines[i] != 'END CONTENT':
                piece = lines[i]
                if piece not in MARKER_LINES and not piece.startswith('ORIGINAL SPEAKER: '):
                    content.append(piece)
                i += 1
            mid = header.get('MESSAGE')
            body = '\n'.join(content).strip('\n')
            if mid in by_id:
                previous = by_id[mid]['text']
                by_id[mid]['text'] = (previous + '\n' + body).strip('\n') if previous else body
            else:
                msg = {'id': mid, 'speaker': header.get('SPEAKER', 'UNKNOWN'), 'text': body}
                by_id[mid] = msg
                messages.append(msg)
        i += 1
    return meta, messages


def load_conversations():
    """id -> {id, title, date, ai, collection, messages}."""
    found = {}
    for key, _name in COLLECTIONS:
        folder = os.path.join(ROOT, 'structured', key)
        for name in os.listdir(folder):
            if not name.endswith('.txt'):
                continue
            raw = read_text(os.path.join(folder, name))
            meta, messages = parse_conversation(raw)
            stated = next(int(line.split()[1]) for line in raw.splitlines() if line.startswith('MESSAGES: '))
            if stated != len(messages):
                raise SystemExit('%s states MESSAGES %d but parsed %d' % (name, stated, len(messages)))
            meta['collection'] = key
            meta['messages'] = messages
            found[meta['id']] = meta
    return found


def load_term_stats():
    """word -> (messages, conversations) from search/terms. The index is not rewritten."""
    stats = {}
    folder = os.path.join(ROOT, 'search', 'terms')
    for name in os.listdir(folder):
        if not name.endswith('.txt'):
            continue
        for line in read_text(os.path.join(folder, name)).splitlines():
            match = TERM_LINE.match(line)
            if match:
                stats[match.group(1)] = (int(match.group(2)), int(match.group(4)))
    return stats


def select_themes(stats):
    """Top themes from the search index, with the subject map and archive names forced in.

    Score is conversations times log(1 + messages/conversations), so a word that
    returns inside a conversation ranks above a word said once in many chats.
    Discourse words in GENERIC are left out. Seeds are kept when the index has them.
    """
    import math
    chosen = []
    seen = set()

    def add(word):
        if word in seen or word not in stats or is_excluded(word):
            return
        seen.add(word)
        chosen.append(word)

    for word in SEEDS:
        add(word)
    ranked = []
    for word, (messages, conversations) in stats.items():
        if word in seen or word in GENERIC or is_excluded(word):
            continue
        if conversations < MIN_THEME_CONVERSATIONS or len(word) < 4 or not word.isalpha():
            continue
        score = conversations * math.log(1.0 + (messages / float(conversations)))
        ranked.append((score, conversations, messages, word))
    ranked.sort(key=lambda item: (-item[0], -item[1], item[3]))
    for _score, _conversations, _messages, word in ranked:
        if len(chosen) >= TARGET_THEMES:
            break
        add(word)
    chosen.sort()
    return chosen


def _split_text(text, budget):
    """Split text into pieces that each encode under budget bytes. No character is dropped or added."""
    if len(text.encode('utf-8')) <= budget:
        return [text]
    pieces = []
    rest = text
    while len(rest.encode('utf-8')) > budget:
        lo, hi = 1, len(rest)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if len(rest[:mid].encode('utf-8')) <= budget:
                lo = mid
            else:
                hi = mid - 1
        cut = rest.rfind('\n', 0, lo)
        if cut < lo // 2:
            cut = rest.rfind(' ', 0, lo)
        if cut < lo // 2:
            cut = lo
        pieces.append(rest[:cut])
        rest = rest[cut:]
    if rest:
        pieces.append(rest)
    return pieces


def message_pieces(message, budget):
    """(message id, text including the speaker line) pieces. A short message is one piece."""
    speaker = speaker_name(message['speaker']) + ':\n'
    overhead = len(speaker.encode('utf-8'))
    room = budget - overhead - 4
    if room < 2000:
        room = 2000
    if not message['text']:
        return [(message['id'], speaker.rstrip('\n'))]
    chunks = _split_text(message['text'], room)
    return [(message['id'], speaker + chunk) for chunk in chunks]


def render_page(conv, page_i, page_n, prev_url, next_url, body):
    lines = [
        '%s | %s | %s | %s' % (conv['id'], conv['title'], conv['date'], conv['ai']),
        'PAGE: %d of %d' % (page_i, page_n),
        'PREV: %s' % (prev_url or 'none'),
        'NEXT: %s' % (next_url or 'none'),
        '',
        body.rstrip('\n'),
        '',
    ]
    return '\n'.join(lines)


def page_rel(conv, index, count):
    if count == 1:
        return 'read/%s/%s.txt' % (conv['collection'], conv['id'])
    width = 2 if count < 100 else 3
    return 'read/%s/%s-p%0*d.txt' % (conv['collection'], conv['id'], width, index)


def _fits(conv, group, page_i, page_n, prev_url, next_url):
    body = '\n\n'.join(piece for _mid, piece in group)
    text = render_page(conv, page_i, page_n, prev_url, next_url, body)
    return len(text.encode('utf-8')) <= HARD_MAX


def pack_conversation(conv):
    """Return a list of pages: {rel, text, message_urls} where message_urls maps the first page of each message."""
    # Budget for one piece assumes the worst header (page 99, long neighbor URLs).
    probe_prev = url('read/%s/%s-p999.txt' % (conv['collection'], conv['id']))
    chrome = len(render_page(conv, 999, 999, probe_prev, probe_prev, '').encode('utf-8'))
    budget = HARD_MAX - chrome - 16
    pieces = []
    for message in conv['messages']:
        pieces.extend(message_pieces(message, budget))
    pages = []
    current = []
    for piece in pieces:
        trial = current + [piece]
        if current and not _fits(conv, trial, 999, 999, probe_prev, probe_prev):
            pages.append(current)
            current = [piece]
        else:
            current = trial
    if current:
        pages.append(current)
    count = len(pages)
    rendered = []
    message_at = {}
    for index, group in enumerate(pages, 1):
        rel = page_rel(conv, index, count)
        prev_rel = page_rel(conv, index - 1, count) if index > 1 else None
        next_rel = page_rel(conv, index + 1, count) if index < count else None
        body = '\n\n'.join(piece for _mid, piece in group)
        text = render_page(conv, index, count, url(prev_rel) if prev_rel else None, url(next_rel) if next_rel else None, body)
        if len(text.encode('utf-8')) > HARD_MAX:
            raise SystemExit('page over %d bytes: %s (%d)' % (HARD_MAX, rel, len(text.encode('utf-8'))))
        rendered.append((rel, text))
        for mid, _piece in group:
            message_at.setdefault(mid, rel)
    return rendered, message_at


def chunk_lists(lines, first_rel, header_lines):
    """Split list lines into files under HARD_MAX. Part 1 keeps first_rel."""
    # header_lines is a function (page, pages, prev, nxt) -> list of lines
    files = []
    current = []

    def render(group, page, pages, prev, nxt):
        body = header_lines(page, pages, prev, nxt) + [''] + group + ['']
        return '\n'.join(body)

    # Longer than any real part URL, so a page that fits here still fits once numbered.
    probe = url(first_rel) + '-page-999'

    def fits(group):
        return len(render(group, 999, 999, probe, probe).encode('utf-8')) <= HARD_MAX

    for line in lines:
        trial = current + [line]
        if current and not fits(trial):
            files.append(current)
            current = [line]
        else:
            current = trial
    if current:
        files.append(current)
    count = len(files)
    out = []
    base, ext = first_rel.rsplit('.', 1)

    def list_rel(index):
        if index == 1:
            return first_rel
        return '%s-%02d.%s' % (base, index, ext)

    for index, group in enumerate(files, 1):
        rel = list_rel(index)
        prev_rel = list_rel(index - 1) if index > 1 else None
        next_rel = list_rel(index + 1) if index < count else None
        text = render(group, index, count, url(prev_rel) if prev_rel else None, url(next_rel) if next_rel else None)
        if len(text.encode('utf-8')) > HARD_MAX:
            raise SystemExit('list over %d bytes: %s' % (HARD_MAX, rel))
        out.append((rel, text))
    return out


def build():
    """Return {relative path: text} for everything under read/."""
    order = conversation_order()
    conversations = load_conversations()
    missing = [cid for cid in order if cid not in conversations]
    extra = sorted(set(conversations) - set(order))
    if missing or extra or len(order) != len(conversations):
        raise SystemExit('structured index and files disagree: missing %s extra %s' % (missing[:5], extra[:5]))

    files = {}
    first_url = {}
    message_url = {}
    by_collection = defaultdict(list)
    for cid in order:
        conv = conversations[cid]
        pages, located = pack_conversation(conv)
        for rel, text in pages:
            files[rel] = text
        first_url[cid] = url(pages[0][0])
        for mid, rel in located.items():
            message_url[mid] = url(rel)
        by_collection[conv['collection']].append(conv)

    list_index_lines = [
        'CONVERSATION LISTS',
        'One fetch opens one AI. Each row is title, date, and the full https URL of the lean transcript (speaker lines and text).',
        'Pages name NEXT and PREV with full https URLs. No page is over 80 KB.',
        'Chat fetchers cut off near 100 KB and cannot send Range headers. llms-full.txt and raw/*.md are download only.',
        'Topics: %s' % url('read/topics/INDEX.txt'),
        'Guide: %s' % url('README-for-AIs.md'),
        'Main entry: %s' % url('llms.txt'),
        '',
    ]
    for key, name in COLLECTIONS:
        rows = by_collection[key]
        rel = 'read/lists/%s.txt' % key

        def header(page, pages, prev, nxt, name=name, rows=rows, rel=rel):
            return [
                '%s CONVERSATIONS (%d)' % (name.upper(), len(rows)),
                'Lean transcripts: speaker lines and text, one-line header (ID, title, date, AI). Follow NEXT and PREV.',
                'No page is over 80 KB. Full list of AIs: %s' % url('read/lists/INDEX.txt'),
                'PAGE: %d of %d' % (page, pages),
                'PREV: %s' % (prev or 'none'),
                'NEXT: %s' % (nxt or 'none'),
            ]

        lines = []
        for conv in rows:
            lines.append('%s | %s | %s | %s' % (conv['id'], conv['date'], conv['title'], first_url[conv['id']]))
        parts = chunk_lists(lines, rel, header)
        for part_rel, text in parts:
            files[part_rel] = text
        list_index_lines.append('%s | %d | %s' % (name, len(rows), url(parts[0][0])))
    files['read/lists/INDEX.txt'] = '\n'.join(list_index_lines) + '\n'

    stats = load_term_stats()
    themes = select_themes(stats)
    # message id -> set of theme words, built in one pass
    wanted = set(themes)
    hits = defaultdict(list)  # word -> list of (conv, message) in archive order
    for cid in order:
        conv = conversations[cid]
        for message in conv['messages']:
            found = set(words_of(message['text'])) & wanted
            for word in found:
                hits[word].append((conv, message))

    topic_index = [
        'TOPICS',
        'One file per major theme, derived from the search index and the 8-subject map. Original conversations are unchanged.',
        'Each file lists matching conversations and messages with full https URLs of the lean pages.',
        'A file over 80 KB is split and names NEXT. Words are lowercase, as the search index writes them.',
        'Conversation lists: %s' % url('read/lists/INDEX.txt'),
        'Guide: %s' % url('README-for-AIs.md'),
        '',
        'Named here so a short read still finds them:',
        'blind | %d messages | %d conversations | %s' % (
            len(hits.get('blind', [])),
            len(set(conv['id'] for conv, _msg in hits.get('blind', []))),
            url('read/topics/blind.txt'),
        ),
        'vanamonde | %d messages | %d conversations | %s' % (
            len(hits.get('vanamonde', [])),
            len(set(conv['id'] for conv, _msg in hits.get('vanamonde', []))),
            url('read/topics/vanamonde.txt'),
        ),
        '',
        'ALL THEMES (alphabetical)',
    ]
    for word in themes:
        pairs = hits.get(word, [])
        convs = len(set(conv['id'] for conv, _msg in pairs))
        rel = 'read/topics/%s.txt' % word
        topic_index.append('%s | %d messages | %d conversations | %s' % (word, len(pairs), convs, url(rel)))

        def header(page, pages, prev, nxt, word=word, pairs=pairs, convs=convs):
            lines = [
                'TOPIC: %s' % word,
                'Derived from the search index (the word "%s"). Original conversation text is unchanged.' % word,
                'Messages: %d. Conversations: %d.' % (len(pairs), convs),
                'Each message line is the message ID and the full https URL of the lean page that contains it.',
                'The conversation line above a group is that conversation\'s first page.',
            ]
            if word in SUBJECT_KEYS:
                lines.append('Hand-reviewed subject map (narrower than this word list): %s' % url('subject-map/%s.txt' % word))
            lines.extend([
                'INDEX: %s' % url('read/topics/INDEX.txt'),
                'PAGE: %d of %d' % (page, pages),
                'PREV: %s' % (prev or 'none'),
                'NEXT: %s' % (nxt or 'none'),
            ])
            return lines

        lines = []
        last = None
        for conv, message in pairs:
            if conv['id'] != last:
                lines.append('CONVERSATION %s | %s | %s | %s | %s' % (
                    conv['id'], conv['date'], conv['ai'], conv['title'], first_url[conv['id']]))
                last = conv['id']
            lines.append('%s | %s' % (message['id'], message_url[message['id']]))
        if not lines:
            lines.append('(no message contains this word)')
        for part_rel, text in chunk_lists(lines, rel, header):
            files[part_rel] = text
    files['read/topics/INDEX.txt'] = '\n'.join(topic_index) + '\n'

    directory = [
        'LEAN READING COPIES',
        'Speaker lines and text only. One-line header: ID, title, date, AI. Each file is under 80 KB.',
        'NEXT and PREV are full https URLs. Chat fetchers cut off near 100 KB and cannot send Range headers.',
        'llms-full.txt and raw/*.md are download only. Read these files instead.',
        '',
        'Conversation lists (one fetch per AI): %s' % url('read/lists/INDEX.txt'),
        'Claude conversations: %s' % url('read/lists/claude.txt'),
        'Topics: %s' % url('read/topics/INDEX.txt'),
        'Guide: %s' % url('README-for-AIs.md'),
        'Main entry: %s' % url('llms.txt'),
        '',
        'Conversations: %d. Theme files start at %d themes.' % (len(order), len(themes)),
        'A page URL looks like %s or, when the conversation is split, %s' % (
            url('read/claude/CLAUDE-001.txt'),
            url('read/claude/CLAUDE-121-p01.txt'),
        ),
    ]
    files['read/INDEX.txt'] = '\n'.join(directory) + '\n'
    return files


def write(files):
    """Replace read/ with files. Removes leftovers from an earlier build."""
    folder = os.path.join(ROOT, OUT_DIR)
    keep = set(files)
    if os.path.isdir(folder):
        for base, dirs, names in os.walk(folder):
            for name in names:
                path = os.path.join(base, name)
                rel = os.path.relpath(path, ROOT).replace(os.sep, '/')
                if rel not in keep:
                    os.remove(path)
    for rel, text in files.items():
        path = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as handle:
            handle.write(text)
    # Drop directories left empty.
    for base, dirs, names in os.walk(folder, topdown=False):
        if not dirs and not names and base != folder:
            os.rmdir(base)


def stale(files):
    """Paths whose bytes differ, plus files on disk that this build does not write."""
    folder = os.path.join(ROOT, OUT_DIR)
    on_disk = set()
    if os.path.isdir(folder):
        for base, _dirs, names in os.walk(folder):
            for name in names:
                on_disk.add(os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, '/'))
    bad = []
    for rel, text in files.items():
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path) or read_text(path) != text:
            bad.append(rel)
    bad.extend(sorted(on_disk - set(files)))
    return bad


def main(argv):
    files = build()
    if '--check' in argv:
        bad = stale(files)
        if bad:
            print('read/ differs from a fresh build, for example: %s' % ', '.join(bad[:8]))
            print('Run: python3 tools/build_ai_read.py')
            return 1
        largest = max(len(text.encode('utf-8')) for text in files.values())
        print('read/ matches a fresh build (%d files, largest %d bytes).' % (len(files), largest))
        return 0
    write(files)
    largest = max(len(text.encode('utf-8')) for text in files.values())
    print('Wrote %d files under read/. Largest is %d bytes.' % (len(files), largest))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
