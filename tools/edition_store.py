"""Store superseded editions as what changed since the edition before; rebuild the published file byte for byte.

Up to v0.4.73 (COMPACT_SINCE in edition_history.py) every file in data/releases/ is a full copy of all verses. After it
a file holds only new and changed verses. An edition that would not come back exactly from such a file is stored as a
full copy: more bytes, never less data.

  python tools/edition_store.py --rebuild 0.4.74 OUT.json  # one edition exactly as it was published
  python tools/edition_store.py --check [N]                # rebuild the newest N change-only editions (default: all)

A change-only file stays as it is for ever, so it says itself how it is to be read. To rebuild an edition without this
tool, take the edition named in "base". Leave out the verses in "removed", put each group of "inserted" behind the verse
named in "after" (null: at the beginning) and take every verse that is in "records" from there. In all other verses the
version number of the base becomes the new one at the places in "stamps" (keys joined by dots, * for every key): "="
where the whole value is the base version, "v" for each v<base> inside a text unless a digit or .digit follows.
"header" plus "records" is the edition: JSON, indent 2, UTF-8, final newline. "full" has the sha256 of that file,
"own_sha256" that of the change-only file while this field is empty. "chapters" names the passages with stored or
removed verses; "sha256" there is that of the passage's records in the full edition, as JSON with sorted keys and
without spaces.
"""
import argparse, functools, hashlib, json, os, pathlib, re, sys
import edition_history

R = pathlib.Path(__file__).resolve().parents[1]
KIND = 'original-bible-edition-changes/'
FORMAT = KIND+'1'
# What every file of this format has. Files of it stay for ever: whoever needs another form adds a format and keeps this one readable.
PARTS = {'format', 'version', 'base', 'own_sha256', 'note', 'stamps', 'full', 'header', 'chapters', 'removed', 'inserted', 'records'}
# Where an unchanged verse names its edition. Only new files get this list, so it may grow; a stored file is read with its own.
STAMPS = {'version': '=', 'decision_trace.selection.version': '=', 'citations.*': 'v'}
WRONG_DATA = ValueError, KeyError, TypeError, AttributeError  # no memory, a locked file or a full disk say nothing about the data
_last = (), None  # files of the edition rebuilt last, and that edition: the next one is usually one step further


def sha(data): return hashlib.sha256(data).hexdigest()
def file(version): return R/'data/releases'/f'v{version}.json'
def encode(obj): return (json.dumps(obj, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
def exact(obj): return json.dumps(obj, ensure_ascii=False)  # unlike == it tells key order, 1, 1.0 and true apart
def older(a, b): return edition_history.key(a) < edition_history.key(b)
def reason(exc): return (str(exc) if isinstance(exc, ValueError) else repr(exc)).encode('ascii', 'backslashreplace').decode()  # for any console


def is_changes(obj):
    """Either key tells it, so that a file with a damaged first line does not pass for a full copy."""
    return isinstance(obj, dict) and ('own_sha256' in obj or str(obj.get('format')).startswith(KIND))


def versions():
    """Superseded editions, oldest first (0.4.9 before 0.4.10)."""
    names = (p.stem[1:] for p in (R/'data/releases').glob('v*.json'))
    return sorted((v for v in names if re.fullmatch(r'\d+(\.\d+)+', v)), key=edition_history.key)


def restamp(old, new, stamps):
    """Turns an unchanged verse of one edition into that of the next. Stored files rely on what the marks do; another kind of replacement gets a new mark."""
    number = re.compile('v'+re.escape(old)+r'(?!\.?[0-9])')  # v0.4.7 is not a part of v0.4.73
    marks = {'=': lambda x: new if x == old else x, 'v': lambda x: number.sub('v'+new, x) if isinstance(x, str) else x}
    def at(keys, change):
        if not keys: return change
        first, inner = keys[0], at(keys[1:], change)
        def inside(x):
            if not isinstance(x, dict): return x
            if first == '*': return {k: inner(v) for k, v in x.items()}
            return {**x, first: inner(x[first])} if first in x else x
        return inside
    places = [at(place.split('.'), marks[mark]) for place, mark in stamps.items()]
    def one(record):
        for change in places: record = change(record)
        return record
    return one


def full_facts(snapshot, raw): return {'sha256': sha(raw), 'bytes': len(raw), 'records': len(snapshot['records'])}


def passage_facts(records, passage):
    part = [r for r in records if r.get('passage') == passage]
    return {'passage': passage, 'sha256': sha(json.dumps(part, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')), 'records': len(part)}


def checked(raw, version):
    """The contents of one file; a change-only file has to be exactly as it was written."""
    obj = json.loads(raw)
    if is_changes(obj):
        own = str(obj.get('own_sha256'))
        if sha(raw.replace(own.encode(), b'', 1)) != own: raise ValueError('it was altered after it was written; restore it from Git')
        if obj['format'] != FORMAT or not PARTS <= set(obj) or not set(obj['stamps'].values()) <= {'=', 'v'}: raise ValueError(f'unknown or incomplete format {obj["format"]}')
        if not older(obj['base'], version): raise ValueError(f'its base v{obj["base"]} is not older')
    if obj.get('version', version) != version: raise ValueError(f'it contains v{obj["version"]}')
    return obj


@functools.lru_cache(maxsize=None)
def parsed(path, mark): return checked(path.read_bytes(), path.stem[1:])


def opened(version):
    """The contents of one file. They stay in the cache: for reading only."""
    path = file(version)
    try: s = path.stat(); return parsed(path, (s.st_mtime_ns, s.st_size))
    except FileNotFoundError: raise ValueError(f'data/releases/v{version}.json is missing') from None
    except WRONG_DATA as exc: raise ValueError(f'data/releases/v{version}.json is damaged: {reason(exc)}') from exc


def small(version):
    """The contents of a change-only file; None for a full copy."""
    with file(version).open('rb') as f: head = f.read(200)
    if head.startswith(b'{\n  "version"') and b'"own_sha256"' not in head: return None  # so starts every full copy; no need to parse 30 MB
    c = opened(version)
    return c if is_changes(c) else None


def chain(c):
    """The files an edition is made of, oldest first: a full copy, then one change-only file after the other."""
    files = [c]
    while is_changes(files[-1]): files.append(opened(files[-1]['base']))
    return files[::-1]


def step(base, c):
    """One edition from the edition before it and its change-only file."""
    try:
        same = restamp(c['base'], c['version'], c['stamps']); stored = {r['id']: r for r in c['records']}
        behind = {group['after']: group['ids'] for group in c['inserted']}; removed = set(c['removed'])
        records = [stored[x] for x in behind.get(None, [])]
        for r in base['records']:
            if r['id'] in removed: continue
            records.append(stored[r['id']] if r['id'] in stored else same(r))
            records += [stored[x] for x in behind.get(r['id'], [])]
        return {**c['header'], 'records': records}
    except WRONG_DATA as exc: raise ValueError(f'data/releases/v{c["version"]}.json does not fit v{c["base"]}: {reason(exc)}') from exc


def rebuild(c):
    """The edition that belongs to an opened file. It shares its verses with the cache: for reading only."""
    global _last
    files = chain(c); done, snapshot = _last
    if not done or len(done) > len(files) or any(a is not b for a, b in zip(done, files)): done, snapshot = files[:1], files[0]
    for c in files[len(done):]: snapshot = step(snapshot, c)
    _last = files, snapshot
    return snapshot


def edition(c):
    """The snapshot of a change-only file and its bytes, proven by the facts about the published file."""
    try:
        snapshot = rebuild(c); raw = encode(snapshot)
        if full_facts(snapshot, raw) != c['full']:  # each change-only file was compared with its own hash; that leaves only these two
            raise ValueError(f'the tools changed, or the full copy below it, data/releases/v{chain(c)[1]["base"]}.json, was altered; restore them from Git')
    except ValueError as exc: raise ValueError(f'v{c["version"]} cannot be rebuilt: {exc}') from exc
    return snapshot, raw


def load_bytes(version):
    """Exactly the bytes that were published as /data/releases/v<version>.json."""
    c = small(version)
    return edition(c)[1] if c else file(version).read_bytes()


def load(version):
    """The snapshot object as published: with previous_editions before COMPACT_SINCE, with edition_history from then on."""
    return json.loads(load_bytes(version))


def facts(version):
    """(sha256, size) of the published bytes. Much faster than load_bytes: a change-only file carries both."""
    c = small(version)
    if c: return c['full']['sha256'], c['full']['bytes']
    raw = file(version).read_bytes(); return sha(raw), len(raw)


def changes(base, snapshot, raw):
    """The change-only file of a snapshot whose published bytes are raw."""
    old, new, records = base['version'], snapshot['version'], snapshot['records']
    before = {r['id']: r for r in base['records']}; now = {r['id']: r for r in records}
    if len(before) != len(base['records']) or len(now) != len(records): raise ValueError('a verse ID occurs twice')
    if [x for x in before if x in now] != [x for x in now if x in before]: raise ValueError('the order of the verses changed')
    same = restamp(old, new, STAMPS)
    stored = [r for r in records if r['id'] not in before or exact(same(before[r['id']])) != exact(r)]
    removed = [x for x in before if x not in now]
    inserted, last = [], None
    for x in now:
        if x in before: last = x
        elif inserted and inserted[-1]['after'] == last: inserted[-1]['ids'].append(x)
        else: inserted.append({'after': last, 'ids': [x]})
    touched = dict.fromkeys([r.get('passage') for r in stored]+[before[x].get('passage') for x in removed])
    return {'format': FORMAT, 'version': new, 'base': old, 'own_sha256': '',
            'note': f'Only what changed since v{old}; rebuild the complete edition byte for byte with python tools/edition_store.py --rebuild {new} OUT.json, '
                    'or take its ZIP from the GitHub Release edition-archive.',
            'stamps': STAMPS, 'full': full_facts(snapshot, raw), 'header': {k: v for k, v in snapshot.items() if k != 'records'},
            'chapters': [{**passage_facts(records, p), 'stored': sum(r.get('passage') == p for r in stored)} for p in touched],
            'removed': removed, 'inserted': inserted, 'records': stored}


def sealed(c):
    """The bytes of a new change-only file, with their own hash in the field that was empty."""
    raw = encode(c); return raw.replace(b'"own_sha256": ""', b'"own_sha256": "%s"' % sha(raw).encode(), 1)


def put(path, data):
    with path.open('wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
    if path.read_bytes() != data: raise OSError(f'{path} was not written correctly')


def write_changes(version, snapshot_bytes):
    """Store a superseded edition as its difference from the newest one in data/releases; return the path.

    The file is read back and rebuilt before it gets its final name. If the data does not allow that, the full copy is
    stored instead. Any other trouble stops the adoption before anything is stored, and it can be repeated.
    An edition that is already there is compared, never replaced."""
    snapshot = json.loads(snapshot_bytes); target, known = file(version), versions()
    if is_changes(snapshot) or snapshot['version'] != version: raise ValueError(f'This is not the published snapshot of v{version}')
    if target.exists():
        if load_bytes(version) != snapshot_bytes: raise ValueError(f'v{version} is already stored with other contents; stored editions are immutable')
        return target
    if known and not older(known[-1], version): raise ValueError(f'v{known[-1]} is stored already; an older edition cannot be added after it')
    target.parent.mkdir(parents=True, exist_ok=True); temp = target.with_name(target.name+'.tmp'); why = None
    try:
        try:
            if not known: raise ValueError('normal for the first edition of all')
            base = opened(known[-1])
            if is_changes(base): base = edition(base)[0]  # never build on a damaged edition
            # From the old form a conversion would have to give the same result for ever.
            if any('previous_editions' in (r.get('decision_trace') or {}) for r in base['records']): raise ValueError('normal for the first edition in the compact form; the next ones hold only what changed')
            put(temp, sealed(changes(base, snapshot, snapshot_bytes))); c = checked(temp.read_bytes(), version)
            if temp.stat().st_size >= len(snapshot_bytes): raise ValueError(f'{len(c["records"])} of {len(snapshot["records"])} verses changed')
            if encode(step(base, c)) != snapshot_bytes: raise ValueError('it would not come back byte for byte')
        except WRONG_DATA as exc: why = reason(exc); put(temp, snapshot_bytes)
        os.replace(temp, target)
    finally: temp.unlink(missing_ok=True)
    if why: print(f'v{version}: stored as a full copy: {why}', file=sys.stderr)  # stdout belongs to adopt.py's JSON line
    return target


def check(newest=None):
    """Read the newest change-only editions (default: all) from disk again and rebuild them; ValueError if one is wrong."""
    global _last
    parsed.cache_clear(); _last = (), None; found = []
    for v in reversed(versions()):
        if newest and len(found) == newest: break
        if small(v): found.append(v)
    for v in reversed(found): edition(small(v))
    return len(found)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    todo = p.add_mutually_exclusive_group(required=True)
    todo.add_argument('--rebuild', nargs=2, metavar=('VERSION', 'OUT'))
    todo.add_argument('--check', nargs='?', type=int, const=0, metavar='N')
    a = p.parse_args()
    try:
        if a.rebuild:
            version, out = a.rebuild[0].lstrip('v'), pathlib.Path(a.rebuild[1])
            if out.resolve().parent == (R/'data/releases').resolve(): raise ValueError('data/releases is immutable; choose another place')
            raw = load_bytes(version); out.write_bytes(raw); print(f'v{version}: {len(raw):,} bytes, sha256 {sha(raw)}')
        else: print(f'{check(a.check)} change-only editions give exactly their published bytes')
    except (OSError, ValueError) as exc: sys.exit(str(exc))
