#!/usr/bin/env python3
"""Insert the shared read-aloud stylesheet and script into HTML pages.

The tags are the only markup added to a page. Play, Pause, and Stop are
created by read-aloud.js when the page runs, so they are not part of the
static text an AI reader sees.

Usage:
  python3 tools/read_aloud_include.py           add the tags to every HTML page
  python3 tools/read_aloud_include.py --check   exit 1 if any page is missing them

tools/build_subject_map.py calls tags() when it writes subject-map.html.
"""
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SKIP_DIRS = {'.git', 'node_modules'}
HEAD_RE = re.compile(r'</head\s*>', re.I)
BODY_RE = re.compile(r'</body\s*>', re.I)


def tags(rel):
    """Link and script tags whose paths work from this page's directory."""
    prefix = '../' * rel.count('/')
    return (
        '<link rel="stylesheet" href="%sread-aloud.css">'
        '<script src="%sread-aloud.js" defer></script>'
        % (prefix, prefix)
    )


def page_problem(rel, text):
    """Return None if this page source includes the tags, else a short reason."""
    depth = rel.count('/')
    src = '%sread-aloud.js' % ('../' * depth)
    css = '%sread-aloud.css' % ('../' * depth)
    if ('src="%s"' % src) not in text and ("src='%s'" % src) not in text:
        return 'missing %s' % src
    if ('href="%s"' % css) not in text and ("href='%s'" % css) not in text:
        return 'missing %s' % css
    return None


def html_pages():
    found = []
    for base, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith('.')]
        for name in names:
            if name.endswith('.html'):
                found.append(os.path.relpath(os.path.join(base, name), ROOT).replace(os.sep, '/'))
    found.sort()
    return found


def read_for_check(path):
    """The include sits in the head, which is at the start of every page."""
    with open(path, encoding='utf-8', errors='replace') as handle:
        return handle.read(65536)


def problems():
    bad = []
    for rel in html_pages():
        text = read_for_check(os.path.join(ROOT, rel))
        why = page_problem(rel, text)
        if why:
            bad.append((rel, why))
    return bad


def ensure(html, rel):
    """Return html with the tags inserted once, before </head> when it exists."""
    if page_problem(rel, html) is None:
        return html
    snippet = tags(rel)
    match = HEAD_RE.search(html) or BODY_RE.search(html)
    if not match:
        return html + snippet
    return html[:match.start()] + snippet + html[match.start():]


def stamp():
    changed = []
    skipped = []
    for rel in html_pages():
        path = os.path.join(ROOT, rel)
        with open(path, encoding='utf-8', newline='') as handle:
            original = handle.read()
        updated = ensure(original, rel)
        if updated == original:
            if page_problem(rel, updated):
                skipped.append(rel)
            continue
        with open(path, 'w', encoding='utf-8', newline='') as handle:
            handle.write(updated)
        changed.append(rel)
    return changed, skipped


def main(argv):
    if '--check' in argv:
        bad = problems()
        for rel, why in bad:
            print('%s: %s' % (rel, why))
        if bad:
            print('%d page(s) missing the read-aloud include. Run: python3 tools/read_aloud_include.py' % len(bad))
            return 1
        print('Every HTML page includes the read-aloud tags (%d pages).' % len(html_pages()))
        return 0
    changed, skipped = stamp()
    print('Updated %d HTML page(s).' % len(changed))
    for rel in skipped:
        print('Could not insert tags (no </head> or </body>): %s' % rel)
    return 1 if skipped else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
