"""The wording of every verse in every superseded edition, stored once: data/edition-history.json.

Up to v0.4.72 each verse carried a copy of its text from every earlier edition (decision_trace.previous_editions). Nearly
all copies were equal, yet the data grew with verses x editions. Now a wording is stored once, with the editions it stood
in, and a verse shows only the wordings that differ from its present one (decision_trace.edition_history).
The ledger adds nothing of its own: it is computed from data/releases/, which stays the complete, immutable source.

  python tools/edition_history.py          # rebuild the ledger from data/releases; stops if an edition it lists is gone
  python tools/edition_history.py --check  # change nothing: recompute and compare, read every wording of every edition
                                           # back from the ledger, repeat what each edition said about its own past

Wording: translations, basis and decision together. Run: unbroken editions in which a verse had one wording, with "from"
and "to"; without "to" it reaches the newest superseded edition, so a new edition touches only the verses it changed.
"""
import argparse, json, os, pathlib, re, sys, time

R = pathlib.Path(__file__).resolve().parents[1]
FORMAT = 'original-bible-edition-history/1'
NOTE = ('Computed from data/releases, never edited by hand; a run without "to" reaches the newest edition listed here, '
        'and python tools/edition_history.py --check compares every wording of every edition with its source.')
COMPACT_SINCE = '0.4.73'  # First edition published with edition_history; older snapshots keep previous_editions for ever.
WORDING = 'translations', 'basis', 'decision'
REPAIR = ('After an interrupted adoption first repeat the same tools/adopt.py command; only then run python tools/edition_history.py. '
          'In the Pages job a file is missing in the commit: data/edition-history.json or the new file in data/releases. Commit it.')


def key(version): return tuple(map(int, version.split('.')))
def exact(x): return json.dumps(x, ensure_ascii=False)  # Compare as text: == would overlook key order and 1 == 1.0 == true.
def encode(x): return (json.dumps(x, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
def wording(item): return tuple(item[k] for k in WORDING)
def clone(x): return {k: clone(v) for k, v in x.items()} if isinstance(x, dict) else [clone(v) for v in x] if isinstance(x, list) else x
def run(bounds, item): return {**bounds, **{k: clone(item[k]) for k in WORDING}}
def covers(r, version): return key(r['from']) <= key(version) <= key(r.get('to', version))


def read(name):
    try: return json.loads((R/name).read_bytes())
    except ValueError as exc: raise ValueError(f'{name} is damaged ({exc}): restore it from Git') from exc


def ledger():
    if not (R/'data/edition-history.json').exists(): raise ValueError('data/edition-history.json is missing: run python tools/edition_history.py')
    book = read('data/edition-history.json')
    if book['format'] != FORMAT: raise ValueError(f'data/edition-history.json has the format {book["format"]}, not {FORMAT}')
    return book


def lost():
    """Files that the ledger lists and data/releases no longer has: a rebuild without them would silently drop their history."""
    if not (R/'data/edition-history.json').exists(): return []
    return [name for name in map('data/releases/v{}.json'.format, ledger()['editions']) if not (R/name).exists()]


def save(ledger):
    """All or nothing: a full disk, a crash or a power cut leaves the old file as it was."""
    path = R/'data/edition-history.json'; temp = path.with_suffix('.tmp')
    try:  # as update_log.replace_file, but edition_store.py has to work with this module alone
        with temp.open('wb') as f: f.write(encode(ledger)); f.flush(); os.fsync(f.fileno())
        os.replace(temp, path)
    finally: temp.unlink(missing_ok=True)


def extend(ledger, version, records):
    """A new ledger with one more superseded edition; the given one stays as it is."""
    newest = ledger['editions'][-1] if ledger['editions'] else None
    if newest and key(version) <= key(newest): raise ValueError(f'v{version} is not newer than v{newest}, the newest edition in the history')
    present = {r['id']: r for r in records}; verses = {}
    if len(present) != len(records): raise ValueError(f'v{version} contains a verse twice')
    for vid, runs in ledger['verses'].items():
        now = present.pop(vid, None); last = runs[-1]
        if 'to' not in last:
            if now and exact(wording(now)) == exact(wording(last)): verses[vid] = runs; continue
            runs = [*runs[:-1], run({'from': last['from'], 'to': newest}, last)]
        verses[vid] = [*runs, run({'from': version}, now)] if now else runs
    verses.update({vid: [run({'from': version}, r)] for vid, r in present.items()})
    return {**ledger, 'editions': [*ledger['editions'], version], 'verses': verses}


def build(editions_iter):
    """The ledger of all superseded editions, given as (version, records) with the oldest first."""
    book = {'format': FORMAT, 'note': NOTE, 'editions': [], 'verses': {}}
    for version, records in editions_iter: book = extend(book, version, records)
    return book


def history(runs, content, current_version, newest_superseded):
    """What a verse says about its past. runs: its part of the ledger ([] if new); content: (translations, basis, decision) now.

    Every edition from COMPACT_SINCE on is published in this form for ever, and false_claims() compares all of them with it:
    do not change the form (here, in expand() or in compact_records()) without a plan for the editions that have the old one.
    """
    runs = clone(list(runs)); first = runs[0]['from'] if runs else current_version; since = current_version
    if runs and 'to' not in runs[-1]:
        last = runs.pop()
        if exact(wording(last)) == exact(content): since = last['from']
        else: runs.append(run({'from': last['from'], 'to': newest_superseded}, last))
    return {'first_edition': first, 'wording_since': since, 'earlier_wordings': runs}


def for_verse(ledger, verse_id, translations, basis, decision, current_version):
    """The same for one verse of the edition that follows the newest one in the ledger."""
    newest = ledger['editions'][-1] if ledger['editions'] else None
    if newest and key(current_version) <= key(newest): raise ValueError(f'The history reaches v{newest}; it cannot be the past of v{current_version}. {REPAIR}')
    return history(ledger['verses'].get(verse_id, []), (translations, basis, decision), current_version, newest)


def expand(history, record, editions):
    """The list previous_editions as it was published before COMPACT_SINCE: a full entry per edition, in the order of the file names.
    A published form as well, see history()."""
    if 'version' in record and any(key(e) >= key(record['version']) for e in editions): raise ValueError(f'Not all of these editions are older than v{record["version"]}. {REPAIR}')
    entries = []
    for version in sorted(editions, key='v{}.json'.format):  # v0.4.10.json came before v0.4.2.json
        if key(version) >= key(history['wording_since']): source = record
        else: source = next((w for w in history['earlier_wordings'] if covers(w, version)), None)
        if source: entries.append({**run({'version': version}, source), 'archive_path': f'/data/releases/v{version}.json'})
    return entries


def part(record, name): return (record.get('decision_trace') or {}).get(name)


def swap(record, old, new, value):
    """A copy of the record with `new` in the place of decision_trace[old]."""
    trace = {new if k == old else k: value if k == old else clone(v) for k, v in record['decision_trace'].items()}
    return {k: trace if k == 'decision_trace' else clone(v) for k, v in record.items()}


def expand_records(records, editions):
    """Copies in the old form. editions: all superseded ones; the records belong to the edition after them."""
    return [clone(r) if part(r, 'edition_history') is None else
            swap(r, 'edition_history', 'previous_editions', expand(part(r, 'edition_history'), r, editions)) for r in records]


def compact_records(records, version, editions=()):
    """Copies in compact form, from what the records themselves say; refuses whatever expand_records could not restore exactly.

    editions is needed only if a superseded edition shares no verse with these records: they cannot name it, and a run
    would seem to go on through it. The result is a published form, see history().
    """
    named = {e: [] for e in editions}; result = []
    for r in records:
        for p in part(r, 'previous_editions') or []: named.setdefault(p['version'], []).append({**p, 'id': r['id']})
    past = build((v, named[v]) for v in sorted(named, key=key))
    for r in records:
        previous = part(r, 'previous_editions')
        if previous is None: result.append(clone(r)); continue
        h = for_verse(past, r['id'], *wording(r), version)
        if exact(expand(h, r, past['editions'])) != exact(previous): raise ValueError(f'{r["id"]}: previous_editions of v{version} would not come back exactly')
        result.append(swap(r, 'previous_editions', 'edition_history', h))
    return result


def editions_in(folder):
    """The versions in a folder, oldest first. The pattern of edition_store.versions(): "v0.4.72 - Copy.json" is no edition."""
    names = (p.stem[1:] for p in (R/folder).glob('v*.json'))
    return sorted((v for v in names if re.fullmatch(r'\d+(\.\d+)+', v)), key=key)


def superseded():
    """(version, records) of every edition in data/releases, oldest first, one file at a time. For reading only."""
    for version in editions_in('data/releases'):
        edition = read(f'data/releases/v{version}.json')
        if 'format' in edition or 'own_sha256' in edition:  # only the changes against the edition before; either key tells it, one may be damaged
            import edition_store  # opened() checks the file; load() would also encode the whole edition again
            edition = edition_store.rebuild(edition_store.opened(version))
        if edition['version'] != version: raise ValueError(f'data/releases/v{version}.json contains v{edition["version"]}')
        yield version, edition['records']


def newest_old_form():
    """The last snapshot published with previous_editions; until it is superseded only dist/ has it."""
    files = [R/folder/f'v{v}.json' for folder in ('data/releases', 'dist/data/releases') for v in editions_in(folder) if key(v) < key(COMPACT_SINCE)]
    return max(files, key=lambda p: key(p.stem[1:]), default=None)


def false_claims(known, version, records):
    """Differences between what an edition published about its past and the ledger of the editions before it."""
    compact = compact_records(records, version, known['editions']); old = key(version) < key(COMPACT_SINCE)
    for r in compact:
        h = part(r, 'edition_history')
        if h is None and old: continue  # v0.1.0 had no decision_trace
        if exact(h) != exact(for_verse(known, r['id'], *wording(r), version)): yield f'v{version} {r["id"]}: published another past'
    if old: yield from (f'v{version} {r["id"]}: the old form does not come back' for r, back in zip(records, expand_records(compact, known['editions'])) if exact(r) != exact(back))


def check():
    """Every difference between the ledger, the editions, and what those editions published about their past."""
    book = ledger(); again = build([]); wrong = []
    for version, records in superseded():
        wrong += false_claims(again, version, records); again = extend(again, version, records)
        if version not in book['editions']: wrong.append(f'v{version} is not in the ledger'); continue
        want = {r['id']: [exact(wording(r))] for r in records}; got = {}
        for vid, runs in book['verses'].items():
            for r in runs:
                if covers(r, version): got.setdefault(vid, []).append(exact(wording(r)))
        wrong += [f'v{version} {vid}: the ledger gives back something else' for vid in {**want, **got} if want.get(vid) != got.get(vid)]
    if encode(again) != (R/'data/edition-history.json').read_bytes(): wrong.append('data/edition-history.json differs from a rebuild')
    path = newest_old_form()
    if path:
        raw = path.read_bytes(); edition = read(path); version = edition['version']; before = [e for e in again['editions'] if key(e) < key(version)]
        if version not in again['editions']: wrong += false_claims(again, version, edition['records'])
        if encode({**edition, 'records': expand_records(compact_records(edition['records'], version, before), before)}) != raw: wrong.append(f'{path.name}: the published bytes do not come back')
    return wrong


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--check', action='store_true')
    start = time.perf_counter(); only_check = p.parse_args(argv).check; gone = lost(); wrong = []
    for name in gone: print(f'{name} is missing, but the history lists this edition: restore it from Git. Nothing was written.')
    if gone: return 1
    if only_check: wrong = check()
    else: save(build(superseded()))
    book = ledger(); runs = sum(map(len, book['verses'].values())); size = (R/'data/edition-history.json').stat().st_size
    print(f'{len(book["editions"])} editions, {len(book["verses"])} verses, {runs} runs, {size:,} bytes, {time.perf_counter()-start:.1f} s')
    for line in wrong[:30]: print(line)
    if wrong: print(f'{len(wrong)} differences. {REPAIR}')
    return 1 if wrong else 0


if __name__ == '__main__':
    try: sys.exit(main())
    except ValueError as exc: sys.exit(str(exc))
