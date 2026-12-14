#!/usr/bin/env python3
"""Prepare the Dec 13 Firestore updates. This does not write anything unless
you set FIRESTORE_APPLY=1 and point GOOGLE_APPLICATION_CREDENTIALS at a
Firebase Admin service account that can edit project my-titanium-brothers.

The public web API key cannot update documents (Firestore returns 403).
Anonymous sign-in is not configured. Do not run this until the owner says
Publish. Never print the credential file.

Live documents were synced to the code-name text after the Dec 12 backup.
The anchors in tools/firestore_update_dec13.json are the strings in that
synced text. A dry run (the default) only prints the plan. With credentials
and without FIRESTORE_APPLY, pass --read to report which anchors are present
and change nothing.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS_PATH = os.path.join(ROOT, 'tools', 'firestore_update_dec13.json')
MARK = '[\u2026]'
PROJECT = 'my-titanium-brothers'

# Exact strings for the one Review draft the spec changes. The longer
# sentence that merely contains "grandchildren" is left as written.
REVIEW = {
    'collection': 'chatgpt',
    'doc': 'BXBBPFoF1XU1G3G164nB',
    'replacements': [
        ('Luther', 'Hiding Champion'),
        ('Lennox', 'The Engineer'),
        ('Grandchildren. ', MARK + ' '),
    ],
}


def load():
    return json.load(open(OPS_PATH, encoding='utf-8'))


def plan(data):
    counts = {}
    for op in data['ops']:
        counts[op['action']] = counts.get(op['action'], 0) + 1
    print('Project: %s' % PROJECT)
    print('Operations: %d' % len(data['ops']))
    for key in sorted(counts):
        print('  %s: %d' % (key, counts[key]))
    print('Review draft %s/%s: Luther, Lennox, and the standalone sentence "Grandchildren."' % (REVIEW['collection'], REVIEW['doc']))
    print('Also check live Firestore for a Copilot document titled "The Pedra Bonita Threshold Memory" (or "The Rock 24 Threshold Memory") and rename Pedra Bonita to Rock 24 in its title and text. It was not in the Dec 12 backup.')
    missing = [op for op in data['ops'] if op['action'] == 'range-missing']
    for op in missing:
        print('Missing from backup: %s %s (%s)' % (op['conv'], op['title'], op['item']))
    print('No writes. Set FIRESTORE_APPLY=1 only after the owner says Publish.')


def client():
    cred = os.environ.get('GOOGLE_APPLICATION_CREDENTIALS')
    if not cred:
        sys.exit('Need GOOGLE_APPLICATION_CREDENTIALS pointing at a Firebase Admin service account for %s. The public web API key is read-only.' % PROJECT)
    import firebase_admin
    from firebase_admin import credentials, firestore
    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(cred), {'projectId': PROJECT})
    return firestore.client()


def apply_text(text, op):
    if op['action'] == 'span':
        old, count = op['old'], op.get('count', 1)
        found = text.count(old)
        if found < count:
            return None, 'found %d of %d' % (found, count)
        return text.replace(old, MARK, count), None
    if op['action'] == 'range':
        start, end = text.find(op['start']), text.find(op['end'])
        if start < 0 or end < 0 or end < start:
            return None, 'anchor missing'
        end = end + len(op['end'])
        return text[:start] + MARK + text[end:], None
    if op['action'] == 'pedra':
        if 'Pedra Bonita' not in text:
            return None, 'Pedra Bonita not found'
        return text.replace('Pedra Bonita', 'Rock 24'), None
    if op['action'] == 'mountain':
        new = text.replace(
            'we went to sleep on the a mountain rock, at the top,',
            'we went to sleep on the Rock 24 rock, at the top,',
        ).replace(
            'Four friends. a mountain rock. Cloud level. IMMINENT RAIN.',
            'Four friends. Rock 24. Cloud level. IMMINENT RAIN.',
        )
        if new == text:
            return None, 'mountain string not found'
        return new, None
    if op['action'] == 'kyler':
        new = text.replace('Kylers', 'Buggie Pals').replace('Kyler\u2019s', 'Buggie Pal\u2019s').replace("Kyler's", "Buggie Pal's").replace('Kyler', 'Buggie Pal')
        if new == text:
            return None, 'Kyler not found'
        return new, None
    return None, 'not a text op'


def main(argv):
    data = load()
    write = os.environ.get('FIRESTORE_APPLY') == '1' and '--write' in argv
    read = '--read' in argv or write
    if not read:
        plan(data)
        return 0
    db = client()
    problems = []
    for op in data['ops']:
        if op['action'] in ('range-missing',):
            problems.append('lookup by title still required: %s' % op.get('title'))
            continue
        ref = db.collection(op['collection']).document(op['doc'])
        snap = ref.get()
        if not snap.exists:
            problems.append('missing %s/%s' % (op['collection'], op['doc']))
            continue
        fields = snap.to_dict()
        if op['action'] == 'delete':
            print('DELETE', op['collection'], op['doc'])
            if write:
                ref.delete()
            continue
        if op['action'] == 'title':
            current = fields.get(op.get('field', 'title'))
            print('TITLE', op['doc'], current, '->', op['new'])
            if current != op['old']:
                problems.append('title mismatch %s' % op['doc'])
                continue
            if write:
                ref.update({op.get('field', 'title'): op['new']})
            continue
        new, err = apply_text(fields.get('text') or '', op)
        if err:
            problems.append('%s %s: %s' % (op['action'], op['doc'], err))
            continue
        print(op['action'], op['doc'], 'ok')
        if write:
            ref.update({'text': new})
    text = ''
    ref = db.collection(REVIEW['collection']).document(REVIEW['doc'])
    snap = ref.get()
    if snap.exists:
        text = snap.to_dict().get('text') or ''
        for old, new in REVIEW['replacements']:
            text = text.replace(old, new)
        print('REVIEW', REVIEW['doc'], 'ok')
        if write:
            ref.update({'text': text})
    else:
        problems.append('missing review draft')
    print('Problems: %d' % len(problems))
    for item in problems:
        print(' -', item)
    if not write:
        print('Read only. Nothing was written.')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
