#!/usr/bin/env python3
"""Insert a large Home link at the top and bottom of every HTML page.

The link is navigation chrome. It is not inserted inside <pre>, so
conversation text stays byte-for-byte the same. The link uses the
absolute site URL, so it works from every folder.

Usage:
  python3 tools/home_nav_include.py           add the Home link to every HTML page
  python3 tools/home_nav_include.py --check   exit 1 if any page is missing it

tools/build_subject_map.py calls ensure() when it writes subject-map.html.
"""
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SKIP_DIRS = {'.git', 'node_modules'}
HOME_URL = 'https://uracrom.github.io/My-Titanium-Brothers/'
HEAD_RE = re.compile(r'</head\s*>', re.I)
BODY_OPEN_RE = re.compile(r'<body\b[^>]*>', re.I)
BODY_CLOSE_RE = re.compile(r'</body\s*>', re.I)

TOP_NAV = (
    '<nav class="site-home" aria-label="Home">'
    '<a class="site-home-btn" href="%s">Home</a>'
    '</nav>' % HOME_URL
)
BOTTOM_NAV = (
    '<nav class="site-home site-home-end" aria-label="Home">'
    '<a class="site-home-btn" href="%s">Home</a>'
    '</nav>' % HOME_URL
)


def css_tag(rel):
    """Stylesheet link whose path works from this page's directory."""
    prefix = '../' * rel.count('/')
    return '<link rel="stylesheet" href="%shome-nav.css">' % prefix


def page_problem(rel, text):
    """Return None if this page source includes the Home link, else a short reason."""
    css = '%shome-nav.css' % ('../' * rel.count('/'))
    if ('href="%s"' % css) not in text and ("href='%s'" % css) not in text:
        return 'missing %s' % css
    if TOP_NAV not in text:
        return 'missing the Home button at the top'
    if BOTTOM_NAV not in text:
        return 'missing the Home button at the bottom'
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
    """The top button is at the start of the page and the bottom button is at the end."""
    with open(path, 'rb') as handle:
        start = handle.read(65536)
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        if size > 65536:
            handle.seek(max(0, size - 16384))
            tail = handle.read()
            data = start + b'\n' + tail
        else:
            data = start
    return data.decode('utf-8', errors='replace')


def problems():
    bad = []
    for rel in html_pages():
        text = read_for_check(os.path.join(ROOT, rel))
        why = page_problem(rel, text)
        if why:
            bad.append((rel, why))
    return bad


def ensure(html, rel):
    """Return html with the stylesheet and both Home links inserted once."""
    if page_problem(rel, html) is None:
        return html
    if ('href="%shome-nav.css"' % ('../' * rel.count('/'))) not in html:
        match = HEAD_RE.search(html) or BODY_CLOSE_RE.search(html)
        snippet = css_tag(rel)
        if match:
            html = html[:match.start()] + snippet + html[match.start():]
        else:
            html = snippet + html
    if TOP_NAV not in html:
        match = BODY_OPEN_RE.search(html)
        if match:
            html = html[:match.end()] + TOP_NAV + html[match.end():]
        else:
            html = TOP_NAV + html
    if BOTTOM_NAV not in html:
        match = BODY_CLOSE_RE.search(html)
        if match:
            html = html[:match.start()] + BOTTOM_NAV + html[match.start():]
        else:
            html = html + BOTTOM_NAV
    return html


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
            print('%d page(s) missing the Home button. Run: python3 tools/home_nav_include.py' % len(bad))
            return 1
        print('Every HTML page has a Home button (%d pages).' % len(html_pages()))
        return 0
    changed, skipped = stamp()
    print('Updated %d HTML page(s).' % len(changed))
    for rel in skipped:
        print('Could not insert the Home button: %s' % rel)
    return 1 if skipped else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
