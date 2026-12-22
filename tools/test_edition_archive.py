"""Old editions leave the published site only after a verified copy exists in the archive."""
import json, pathlib, tempfile, unittest
from unittest.mock import patch
import edition_archive as ea


class EditionArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.root = pathlib.Path(self.temp.name); self.dist = self.root/'dist'
        (self.root/'data/releases').mkdir(parents=True)
        (self.root/'config.json').write_text('{"origin":"https://example.test"}', encoding='utf-8')
        for n in range(8, 13): (self.root/f'data/releases/v0.4.{n}.json').write_bytes(b'{"n":%d}\n' % n)
        self.write('data/releases/v0.4.13.json', '{"n":13}\n')
        self.patch = patch.object(ea, 'R', self.root); self.patch.start()
    def tearDown(self): self.patch.stop(); self.temp.cleanup()
    def write(self, path, text):
        p = self.dist/path; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text, encoding='utf-8', newline='\n')
    def archived(self, *names):
        rows = {}
        for name in names:
            raw = (self.root/f'data/releases/{name}.json').read_bytes(); z = ea.packed(name, raw)
            self.assertEqual(ea.unpack(name, z), raw)
            rows[name] = {'url': ea.BASE+name+'.zip', 'json_sha256': ea.sha(raw), 'json_bytes': len(raw), 'zip_sha256': ea.sha(z), 'zip_bytes': len(z)}
        (self.root/'data/edition-archive.json').write_text(json.dumps({'editions': rows}), encoding='utf-8')
    def published(self): return ea.publish(self.dist, self.write, 'https://example.test', '0.4.13')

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
        path.write_bytes(b'changed')
        with self.assertRaisesRegex(AssertionError, 'differs'): ea.verify(self.dist, '0.4.13')
        path.unlink()
        with self.assertRaisesRegex(AssertionError, 'missing'): ea.verify(self.dist, '0.4.13')
    def test_site_size_limit(self):
        self.published()
        with patch.object(ea, 'SITE_LIMIT', 10), self.assertRaisesRegex(AssertionError, 'Site is'): ea.verify(self.dist, '0.4.13')
    def test_real_ledger_matches_the_source(self):
        self.patch.stop()
        try:
            for name, e in ea.ledger()['editions'].items(): self.assertEqual(ea.sha(ea.sources()[name].read_bytes()), e['json_sha256'])
        finally: self.patch.start()


if __name__ == '__main__': unittest.main()
