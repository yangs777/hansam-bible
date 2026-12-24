"""Keep superseded editions in a GitHub Release so the Pages site stays under its 1 GB limit.

data/releases/ stays the complete, immutable source. This tool only decides what the PUBLISHED copy
carries: the current edition, the newest KEEP_PREVIOUS superseded ones, and a small "moved" JSON at the
old address of every edition whose archived copy was uploaded, downloaded again and compared.
An edition that is not in the ledger is always published in full, so nothing disappears by accident.
The newer files in data/releases/ hold only what changed. Site, ZIP and hashes are always those of the
full edition that was published, as tools/edition_store.py gives it back.

  python tools/edition_archive.py            # archive every superseded edition that is already public
  python tools/edition_archive.py --check    # download every archived file again and compare hashes

tools/adopt.py runs the first form after each adoption. Normal builds only read the ledger (no network).
"""
import argparse, hashlib, io, json, pathlib, subprocess, tempfile, time, urllib.request, zipfile
from datetime import datetime, timezone
import edition_store
import update_log

R = pathlib.Path(__file__).resolve().parents[1]
REPO = 'yangs777/hansam-bible'
TAG = 'edition-archive'
BASE = f'https://github.com/{REPO}/releases/download/{TAG}/'
PAGE = f'https://github.com/{REPO}/releases/tag/{TAG}'
KEEP_PREVIOUS = 2
SITE_LIMIT = 900_000_000  # GitHub Pages: a published site may be no larger than 1 GB.


def sha(data): return hashlib.sha256(data).hexdigest()
def order(name): return tuple(int(x) for x in name.lstrip('v').split('.'))
def sources(): return {p.stem: p for p in (R/'data/releases').glob('v*.json')}
def full(name): return edition_store.load_bytes(name.lstrip('v'))


def ledger():
    path = R/'data/edition-archive.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'release': PAGE, 'editions': {}}


def moved():
    """Superseded editions that the site replaces with a small pointer."""
    known = ledger()['editions']
    previous = sorted(sources(), key=order, reverse=True)
    return {name for name in previous[KEEP_PREVIOUS:] if name in known}


def stub(name, origin):
    e = ledger()['editions'][name]
    return json.dumps({
        'version': name.lstrip('v'), 'state': 'moved',
        'message_ko': '이 판본은 내용 변경 없이 GitHub 보관소로 옮겼습니다. download 주소의 ZIP 안에 같은 JSON이 들어 있습니다.',
        'message_en': 'This edition moved, unchanged, to the GitHub archive. The ZIP at "download" contains the same JSON file.',
        'download': e['url'], 'file_in_zip': name+'.json', 'sha256': e['json_sha256'], 'bytes': e['json_bytes'],
        'zip_sha256': e['zip_sha256'], 'zip_bytes': e['zip_bytes'],
        'all_editions': origin+'/data/releases/index.json'}, ensure_ascii=False, indent=2)+'\n'


def publish(dist, write, origin, version):
    """Write superseded editions (or their pointers) and the JSON index; return the index rows."""
    known, gone = ledger()['editions'], moved()
    for name, path in sources().items():
        if name in gone: write(f'data/releases/{name}.json', stub(name, origin))
        else:
            target = dist/'data/releases'/path.name
            target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(full(name))
    rows = []
    for name in sorted(set(sources()) | {'v'+version}, key=order, reverse=True):
        archived = known.get(name)
        if name in gone: digest, size = archived['json_sha256'], archived['json_bytes']  # verify() compares them with the source
        else: raw = (dist/'data/releases'/f'{name}.json').read_bytes(); digest, size = sha(raw), len(raw)
        rows.append({'version': name.lstrip('v'), 'on_site': name not in gone,
                     'url': archived['url'] if name in gone else f'{origin}/data/releases/{name}.json',
                     'sha256': digest, 'bytes': size,
                     'archive': {k: archived[k] for k in ('url', 'zip_sha256', 'zip_bytes')} if archived else None})
    write('data/releases/index.json', json.dumps({'current_version': version, 'archive': PAGE, 'editions': rows}, ensure_ascii=False, indent=2)+'\n')
    return rows


def edition_list(rows):
    def item(r):
        if r['on_site']: return f'<li><a href="/data/releases/v{r["version"]}.json">v{r["version"]}</a> · JSON</li>'
        return f'<li><a href="{r["url"]}">v{r["version"]}</a> · ZIP {r["archive"]["zip_bytes"]/1e6:.1f} MB ↗</li>'
    return '<ul class="edition-list">'+''.join(map(item, rows))+'</ul>'


def verify(dist, version):
    known, gone, origin = ledger()['editions'], moved(), json.loads((R/'config.json').read_text(encoding='utf-8'))['origin']
    for name, path in sources().items():
        if name in known: assert edition_store.facts(name.lstrip('v')) == (known[name]['json_sha256'], known[name]['json_bytes']), f'{name}: source differs from its archived copy; restore data/releases/{name}.json from Git'
        published = (dist/'data/releases'/path.name).read_bytes()
        assert published == (stub(name, origin).encode('utf-8') if name in gone else full(name)), f'{name}: published copy is wrong; run python tools/build.py again'
    assert set(known) <= set(sources()), f'Archived edition missing from data/releases, restore it from Git: {sorted(set(known)-set(sources()))}'
    stray = {p.stem for p in (dist/'data/releases').glob('v*.json')}-set(sources())-{'v'+version}
    assert not stray, f'dist/data/releases has files of editions that do not exist, delete them: {sorted(stray)}'
    index = json.loads((dist/'data/releases/index.json').read_text(encoding='utf-8'))
    assert [e['version'] for e in index['editions']] == [n.lstrip('v') for n in sorted(set(sources()) | {'v'+version}, key=order, reverse=True)]
    size = sum(p.stat().st_size for p in dist.rglob('*') if p.is_file())
    assert size < SITE_LIMIT, f'Site is {size:,} bytes. Run python tools/edition_archive.py, build again, then look for other large files.'
    return size


def run(*args):
    done = subprocess.run(args, cwd=R, capture_output=True, text=True, encoding='utf-8')
    if done.returncode: raise RuntimeError(f'{" ".join(args[:3])} failed: {done.stderr.strip()[-300:]}')
    return done.stdout


def packed(name, raw):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        info = zipfile.ZipInfo(name+'.json', (2026, 1, 1, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, raw)
    return buf.getvalue()


def download(url):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'edition-archive-check'}), timeout=120) as r: return r.read()
        except OSError:
            if attempt == 4: raise
            time.sleep(3*(attempt+1))


def unpack(name, data):
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        assert z.namelist() == [name+'.json'], f'{name}: unexpected ZIP contents'
        return z.read(name+'.json')


def public_blobs():
    """Git object IDs of every edition file already in the public main branch."""
    run('git', 'fetch', 'github', 'main')
    out = run('git', 'ls-tree', '-r', 'refs/remotes/github/main', '--', 'data/releases/', 'dist/data/releases/')
    return {(line.split('\t')[1].rsplit('/', 1)[1][:-5], line.split()[2]) for line in out.splitlines() if line.endswith('.json')}


def blob(raw):
    """The Git object ID of a file with exactly these bytes."""
    return hashlib.sha1(b'blob %d\0' % len(raw)+raw).hexdigest()


def archive():
    book = ledger(); todo = [n for n in sorted(sources(), key=order) if n not in book['editions']]
    if not todo: print('Edition archive is complete'); return
    public = public_blobs(); ready = []
    for name in todo:
        # The full edition itself must be public; a public change-only file would not prove that. The site carries every
        # edition in full from the day it is current until it is archived, so main has it in dist/data/releases.
        if (name, blob(full(name))) in public: ready.append(name)
        else: print(f'{name}: not in the public main branch yet; it stays on the site')
    if not ready: return
    if TAG not in run('gh', 'release', 'list', '-R', REPO, '-L', '200', '--json', 'tagName'):
        run('gh', 'release', 'create', TAG, '-R', REPO, '--latest=false', '--title', '원문성경 이전 판본 보관소 / Edition archive', '--notes',
            '이전 판본을 내용 변경 없이 하나씩 압축해 보관합니다. 각 ZIP에는 판본 JSON 파일 하나가 들어 있습니다. SHA-256 목록은 SHA256SUMS.txt에 있습니다.\n\n'
            'Every superseded edition, unchanged, one JSON file per ZIP. SHA-256 values are in SHA256SUMS.txt. '
            'The translations are AI-assisted research drafts; specialist review is pending.\n\nhttps://yangs777.github.io/hansam-bible/data/')
    present = {a['name']: a['state'] for a in json.loads(run('gh', 'release', 'view', TAG, '-R', REPO, '--json', 'assets'))['assets']}
    with tempfile.TemporaryDirectory() as temp:
        for name in ready:
            raw = full(name); state = present.get(name+'.zip')
            if state != 'uploaded':  # a complete file is never replaced, only checked below
                path = pathlib.Path(temp)/(name+'.zip'); path.write_bytes(packed(name, raw))
                # Any other state is the unusable rest of an interrupted upload and blocks the name.
                run('gh', 'release', 'upload', TAG, str(path), '-R', REPO, *(['--clobber'] if state else [])); path.unlink()
            got = download(BASE+name+'.zip')
            assert unpack(name, got) == raw, f'{name}: downloaded archive differs from data/releases'
            book['editions'][name] = {'url': BASE+name+'.zip', 'json_sha256': sha(raw), 'json_bytes': len(raw), 'zip_sha256': sha(got),
                                      'zip_bytes': len(got), 'verified_at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
            update_log.replace_file(R/'data/edition-archive.json', (json.dumps(book, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
            print(f'{name}: archived and compared, {len(raw):,} -> {len(got):,} bytes', flush=True)
        sums = pathlib.Path(temp)/'SHA256SUMS.txt'
        sums.write_text(''.join(f'{e["zip_sha256"]}  {n}.zip\n{e["json_sha256"]}  {n}.json\n' for n, e in book['editions'].items()), encoding='utf-8', newline='\n')
        run('gh', 'release', 'upload', TAG, str(sums), '-R', REPO, '--clobber')


def check():
    for name, e in ledger()['editions'].items():
        got = download(e['url']); raw = unpack(name, got)
        assert sha(got) == e['zip_sha256'] and sha(raw) == e['json_sha256'] and raw == full(name), f'{name}: archive differs'
    print(f'{len(ledger()["editions"])} archived editions match data/releases')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--check', action='store_true')
    check() if p.parse_args().check else archive()
