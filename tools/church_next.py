"""Church PC worker: pick and claim the next passage unit, freeze its pinned Hebrew packet.

Model-free. Reads automation/church-worker/queue.json; skips units that already have a dossier
(automation/church-prep/<unit>.json) or whose verses are all adopted on main (data/editorial.json);
resumes a claim older than STALE_HOURS; when the list runs out, appends the next chapter in
canonical order (chapter-bounded, at most MAX_UNIT verses per unit, split evenly).

  python tools/church_next.py            # show the next unit, change nothing
  python tools/church_next.py --claim    # write the packet + queue update for the next unit
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import pathlib
import urllib.request
import xml.etree.ElementTree as ET

R = pathlib.Path(__file__).resolve().parents[1]
KIT = R / 'automation/church-worker'
PREP = R / 'automation/church-prep'
CACHE = R / 'private/upstream_cache'
OSIS = '{http://www.bibletechnologies.net/2003/OSIS/namespace}'
BOOKS = ['Gen', 'Exod', 'Lev', 'Num', 'Deut']
MAX_UNIT = 25
STALE_HOURS = 6
UTC = dt.timezone.utc


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def unit_ids(unit):
    """'Gen.12.1-20' -> ['Gen.12.1', ..., 'Gen.12.20'] (verses that exist in the source)."""
    book, chapter, span = unit['range'].split('.')
    first, last = (int(x) for x in span.split('-'))
    return ['%s.%s.%d' % (book, chapter, v) for v in range(first, last + 1)]


def split_chapter(book, chapter, count, max_unit=MAX_UNIT):
    parts = max(1, math.ceil(count / max_unit))
    size = math.ceil(count / parts)
    units, start = [], 1
    while start <= count:
        end = min(count, start + size - 1)
        units.append({'id': '%s.%d.%d-%d' % (book.lower(), chapter, start, end),
                      'range': '%s.%d.%d-%d' % (book, chapter, start, end), 'kind': 'auto', 'auto': True})
        start = end + 1
    return units


def source(book, commit):
    url = 'https://raw.githubusercontent.com/openscriptures/morphhb/%s/wlc/%s.xml' % (commit, book)
    cached = CACHE / ('%s-%s.xml' % (commit, book))
    if cached.exists():
        raw = cached.read_bytes()
    else:
        raw = urllib.request.urlopen(url, timeout=60).read()
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    expected = {j['source_file_sha256'] for j in read(R / 'automation/cloud-queue.json') if j['source_url'] == url}
    if expected and digest not in expected:
        raise ValueError('%s: pinned XML hash %s differs from the recorded source' % (book, digest))
    return url, digest, ET.fromstring(raw)


def chapter_sizes(root):
    sizes = {}
    for verse in root.iter(OSIS + 'verse'):
        _, chapter, number = verse.get('osisID').split('.')
        sizes[int(chapter)] = max(sizes.get(int(chapter), 0), int(number))
    return sizes


def verse_record(el):
    words, pieces, complex_markup = [], [], False
    for child in el:
        tag = child.tag.rsplit('}', 1)[-1]
        if tag == 'w':
            if list(child):
                complex_markup = True
            text = ''.join(child.itertext()).replace('/', '')
            words.append({'hebrew': text, 'lemma': child.get('lemma'), 'morph': child.get('morph')})
            pieces.append(text)
        elif tag == 'seg' and child.get('type') not in ('x-pe', 'x-samekh', 'x-reversednun'):
            pieces.append(''.join(child.itertext()))
        elif tag != 'seg' and not (tag == 'note' and child.get('n') in ('c', 'p') and not list(child)):
            complex_markup = True
    hebrew = ' '.join(pieces).replace(' ־ ', '־').replace(' ׃', '׃')
    return {'id': el.get('osisID'), 'hebrew': hebrew, 'hebrew_sha256': hashlib.sha256(hebrew.encode('utf-8')).hexdigest(),
            'complex_markup': complex_markup, 'raw_xml': ET.tostring(el, encoding='unicode'), 'tokens': words}


def adopted():
    return {v['source'] for p in read(R / 'data/editorial.json')['passages'] for v in p['verses']}


def status_of(unit, now):
    if (PREP / (unit['id'] + '.json')).exists():
        return 'done'
    packet = PREP / (unit['id'] + '.packet.json')
    if packet.exists():
        claimed = dt.datetime.fromisoformat(read(packet)['claimed_at_utc'])
        return 'claimed' if now - claimed < dt.timedelta(hours=STALE_HOURS) else 'stale'
    return 'open'


def extend(queue, commit):
    last = queue['units'][-1]['range']
    book, chapter, _ = last.split('.')
    chapter = int(chapter)
    _, _, root = source(book, commit)
    sizes = chapter_sizes(root)
    if chapter + 1 in sizes:
        chapter += 1
    else:
        index = BOOKS.index(book) + 1
        if index >= len(BOOKS):
            return False
        book, chapter = BOOKS[index], 1
        _, _, root = source(book, commit)
        sizes = chapter_sizes(root)
    queue['units'] += split_chapter(book, chapter, sizes[chapter])
    return True


def pick(queue, now, done_on_main):
    for unit in queue['units']:
        state = status_of(unit, now)
        if state in ('done', 'claimed'):
            continue
        if set(unit_ids(unit)) <= done_on_main:
            continue
        return unit, state
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--claim', action='store_true')
    args = ap.parse_args()
    now = dt.datetime.now(UTC)
    commit = read(R / 'config.json')['source_commit']
    queue = read(KIT / 'queue.json')
    done_on_main = adopted()
    unit, state = pick(queue, now, done_on_main)
    extended = 0
    while unit is None and extended < 3:
        if not extend(queue, commit):
            print(json.dumps({'status': 'queue_exhausted'}))
            return
        extended += 1
        unit, state = pick(queue, now, done_on_main)
    if unit is None:
        print(json.dumps({'status': 'nothing_open_after_extension'}))
        return
    book = unit['range'].split('.')[0]
    url, digest, root = source(book, commit)
    wanted = unit_ids(unit)
    verses = [verse_record(v) for v in root.iter(OSIS + 'verse') if v.get('osisID') in wanted]
    verses = [v for v in verses if v['id'] not in done_on_main]
    summary = {'status': 'resume_stale_claim' if state == 'stale' else 'next', 'unit': unit['id'], 'kind': unit.get('kind'),
               'verses': len(verses), 'first': verses[0]['id'], 'last': verses[-1]['id'],
               'complex_markup': [v['id'] for v in verses if v['complex_markup']], 'queue_extended_by': extended}
    if args.claim:
        packet = {'unit_id': unit['id'], 'kind': unit.get('kind'), 'state': 'claimed_source_packet',
                  'claimed_at_utc': now.isoformat(), 'source': {'url': url, 'file_sha256': digest, 'commit': commit,
                  'rights': {'text': 'Westminster Leningrad Codex — public domain',
                             'morphology': 'Open Scriptures Hebrew Bible — CC BY 4.0'}},
                  'verse_ids': [v['id'] for v in verses], 'verses': verses}
        write(PREP / (unit['id'] + '.packet.json'), packet)
        write(KIT / 'queue.json', queue)
        summary['packet'] = 'automation/church-prep/%s.packet.json' % unit['id']
        summary['next_action'] = 'commit queue.json + packet, push church-worker, then translate'
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == '__main__':
    main()
