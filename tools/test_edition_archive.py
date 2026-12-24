"""Old editions leave the published site only after a verified copy exists in the archive."""
import contextlib, io, json, os, pathlib, tempfile, unittest
from unittest.mock import patch
import edition_archive as ea
import edition_store


def edition(n):
    """The published bytes of an invented v0.4.<n>: twenty verses, in every edition another one of them is different."""
    v = f'0.4.{n}'
    return edition_store.encode({'version': v, 'title': 'Test', 'state': 'current', 'metadata': {'version': v}, 'records': [
        {'id': f'T.{i:03}', 'passage': 'Test', 'version': v, 'translations': {'ko': f'{i}절'+(f' {n}판' if i == n % 20 else '')},
         'citations': {'ko': f'Test, v{v}'}, 'decision_trace': {'selection': {'version': v}}} for i in range(20)]})


class GitHub:
    """What archive() sees of GitHub: the files in the public main branch, and those of the release with their state."""
    def __init__(self, public, assets): self.public, self.assets, self.uploads = public, dict(assets), []
    def run(self, *args):
        if args[:2] == ('git', 'fetch'): return ''
        if args[:2] == ('git', 'ls-tree'): return ''.join(f'100644 blob {ea.blob(raw)}\t{path}\n' for path, raw in self.public.items())
        if args[:3] == ('gh', 'release', 'list'): return json.dumps([{'tagName': ea.TAG}])
        if args[:3] == ('gh', 'release', 'view'): return json.dumps({'assets': [{'name': n, 'state': state} for n, (state, _) in self.assets.items()]})
        assert args[:3] == ('gh', 'release', 'upload'), args
        path = pathlib.Path(args[4]); assert path.name not in self.assets or '--clobber' in args, f'gh does not replace {path.name}'
        self.assets[path.name] = 'uploaded', path.read_bytes(); self.uploads.append(path.name); return ''
    def download(self, url):
        state, raw = self.assets[url[len(ea.BASE):]]; assert state == 'uploaded'; return raw
    def call(self, function):
        with patch.object(ea, 'run', self.run), patch.object(ea, 'download', self.download), contextlib.redirect_stdout(io.StringIO()) as out: function()
        return out.getvalue()


class EditionArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.temp.name); self.dist = self.root/'dist'
        (self.root/'data/releases').mkdir(parents=True)
        (self.root/'config.json').write_text('{"origin":"https://example.test"}', encoding='utf-8')
        for n in range(8, 13): (self.root/f'data/releases/v0.4.{n}.json').write_bytes(b'{"n":%d}\n' % n)
        self.write('data/releases/v0.4.13.json', '{"n":13}\n')
        self.patches = [patch.object(module, 'R', self.root) for module in (ea, edition_store)]
        for p in self.patches: p.start()
    def tearDown(self):
        for p in self.patches: p.stop()
        self.temp.cleanup()
    def write(self, path, text):
        p = self.dist/path; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding='utf-8', newline='\n')
    def archived(self, *names):
        rows = {}
        for name in names:
            raw = ea.full(name); z = ea.packed(name, raw)
            self.assertEqual(ea.unpack(name, z), raw)
            rows[name] = {'url': ea.BASE+name+'.zip', 'json_sha256': ea.sha(raw), 'json_bytes': len(raw), 'zip_sha256': ea.sha(z), 'zip_bytes': len(z)}
        (self.root/'data/edition-archive.json').write_text(json.dumps({'editions': rows}), encoding='utf-8')
    def published(self, version='0.4.13'): return ea.publish(self.dist, self.write, 'https://example.test', version)
    def change_only(self, first, *others):
        """Superseded editions as adoption stores them: a full copy, then only what changed. Returns the small files."""
        for path in ea.sources().values(): path.unlink()
        (self.root/f'data/releases/v0.4.{first}.json').write_bytes(edition(first))
        small = {f'v0.4.{n}': edition_store.write_changes(f'0.4.{n}', edition(n)).read_bytes() for n in others}
        for raw in small.values(): self.assertTrue(raw.startswith(b'{\n  "format"'))
        return small

    def test_without_archive_every_edition_stays_whole(self):
        self.assertTrue(all(r['on_site'] for r in self.published())); ea.verify(self.dist, '0.4.13')
    def test_archived_editions_become_pointers_but_newest_and_unarchived_stay(self):
        self.archived('v0.4.8', 'v0.4.10', 'v0.4.11', 'v0.4.12'); rows = self.published()
        self.assertEqual({r['version']: r['on_site'] for r in rows}, {'0.4.13': True, '0.4.12': True, '0.4.11': True, '0.4.10': False, '0.4.9': True, '0.4.8': False})
        pointer = json.loads((self.dist/'data/releases/v0.4.8.json').read_text(encoding='utf-8'))
        self.assertEqual((pointer['state'], pointer['download']), ('moved', ea.BASE+'v0.4.8.zip'))
        self.assertEqual((self.root/'data/releases/v0.4.8.json').read_bytes(), b'{"n":8}\n')
        ea.verify(self.dist, '0.4.13')
    def test_changed_source_and_lost_edition_are_refused(self):
        self.archived('v0.4.8'); self.published(); path = self.root/'data/releases/v0.4.8.json'
        path.write_bytes(b'{"n":"changed"}\n')
        with self.assertRaisesRegex(AssertionError, 'differs'): ea.verify(self.dist, '0.4.13')
        path.unlink()
        with self.assertRaisesRegex(AssertionError, 'missing'): ea.verify(self.dist, '0.4.13')
    def test_site_size_limit(self):
        self.published()
        with patch.object(ea, 'SITE_LIMIT', 10), self.assertRaisesRegex(AssertionError, 'Site is'): ea.verify(self.dist, '0.4.13')
    def test_site_shows_the_full_edition_of_a_change_only_file(self):
        self.change_only(73, 74, 75, 76); self.write('data/releases/v0.4.77.json', edition(77).decode('utf-8'))
        self.published('0.4.77')  # the page of an adoption that was undone is still there
        with self.assertRaisesRegex(AssertionError, r"do not exist, delete them: \['v0\.4\.13'\]"): ea.verify(self.dist, '0.4.77')
        (self.dist/'data/releases/v0.4.13.json').unlink()
        for archived in (['v0.4.73'], ['v0.4.73', 'v0.4.74']):  # v0.4.74 leaves the site only after it was archived
            self.archived(*archived); rows = self.published('0.4.77'); ea.verify(self.dist, '0.4.77')
            self.assertEqual({r['version']: (r['sha256'], r['bytes']) for r in rows}, {f'0.4.{n}': (ea.sha(edition(n)), len(edition(n))) for n in range(73, 78)})
            for n in range(73, 78):
                raw = (self.dist/f'data/releases/v0.4.{n}.json').read_bytes()
                if f'v0.4.{n}' in archived: self.assertEqual(json.loads(raw)['sha256'], ea.sha(edition(n)))
                else: self.assertEqual(raw, edition(n))
        path = self.root/'data/releases/v0.4.74.json'; path.write_bytes(path.read_bytes().replace(ea.sha(edition(74)).encode(), b'0'*64)); os.utime(path, (1, 1))
        with self.assertRaisesRegex(ValueError, r'v0\.4\.74\.json is damaged: it was altered'): ea.verify(self.dist, '0.4.77')
    def test_archive_takes_the_full_edition_and_only_if_that_is_public(self):
        self.assertEqual(ea.blob(b'hello\n'), 'ce013625030ba8dba906f756967f9e9ca394464a')  # git hash-object
        small = self.change_only(73, 74, 75); self.archived('v0.4.73')
        # Both change-only files are in main, but v0.4.75 itself is not.
        github = GitHub({**{f'data/releases/{name}.json': raw for name, raw in small.items()}, 'dist/data/releases/v0.4.74.json': edition(74)},
                        {'v0.4.73.zip': ('uploaded', ea.packed('v0.4.73', edition(73)))})
        self.assertIn('v0.4.75: not in the public main branch yet', github.call(ea.archive)); self.assertEqual(github.uploads, ['v0.4.74.zip', 'SHA256SUMS.txt'])
        self.assertEqual(ea.unpack('v0.4.74', github.assets['v0.4.74.zip'][1]), edition(74)); entry = ea.ledger()['editions']['v0.4.74']
        self.assertEqual((set(ea.ledger()['editions']), entry['json_sha256'], entry['json_bytes']), ({'v0.4.73', 'v0.4.74'}, ea.sha(edition(74)), len(edition(74))))
        self.assertIn(f'{ea.sha(edition(74))}  v0.4.74.json\n', github.assets['SHA256SUMS.txt'][1].decode('utf-8'))
        self.assertIn('2 archived editions match', github.call(ea.check))
    def test_interrupted_upload_is_repeated_but_a_complete_file_is_never_replaced(self):
        self.change_only(73, 74); self.archived('v0.4.73'); path = self.root/'data/edition-archive.json'; before = path.read_bytes()
        public, good, other = {'dist/data/releases/v0.4.74.json': edition(74)}, ea.packed('v0.4.74', edition(74)), ea.packed('v0.4.74', edition(75))
        for state, data, uploads in (('starter', b'', ['v0.4.74.zip', 'SHA256SUMS.txt']), ('uploaded', good, ['SHA256SUMS.txt'])):
            github = GitHub(public, {'v0.4.74.zip': (state, data)}); github.call(ea.archive)
            self.assertEqual((github.uploads, github.assets['v0.4.74.zip']), (uploads, ('uploaded', good))); self.assertIn('v0.4.74', ea.ledger()['editions'])
            path.write_bytes(before)
        github = GitHub(public, {'v0.4.74.zip': ('uploaded', other)})
        with self.assertRaisesRegex(AssertionError, 'downloaded archive differs'): github.call(ea.archive)
        self.assertEqual((github.uploads, github.assets['v0.4.74.zip'], path.read_bytes()), ([], ('uploaded', other), before))
    def test_real_ledger_matches_the_source(self):
        for p in self.patches: p.stop()
        try:
            for name, e in ea.ledger()['editions'].items(): self.assertEqual(edition_store.facts(name[1:]), (e['json_sha256'], e['json_bytes']))
        finally:
            for p in self.patches: p.start()


if __name__ == '__main__': unittest.main()
