"""Change-only editions must give back the published files byte for byte, for ever."""
import contextlib, copy, inspect, io, json, os, pathlib, random, re, shutil, subprocess, sys, tempfile, unittest
from unittest.mock import patch
import edition_history, edition_store as es

TOOLS = pathlib.Path(__file__).resolve().parent
G1, G19, G20, PS, NUM, DEUT = 'HYB.GEN.001.', 'HYB.GEN.019.', 'HYB.GEN.020.', 'HYB.PS.001.001', 'HYB.NUM.006.', 'HYB.DEUT.032.008'


def last_old_edition():
    """v0.4.72, the last edition with previous_editions: data/releases has it once it is superseded, the committed site until then."""
    path = TOOLS.parent/'data/releases/v0.4.72.json'
    if path.exists(): return json.loads(path.read_bytes())
    return json.loads(subprocess.run(['git', 'show', 'HEAD:dist/data/releases/v0.4.72.json'], cwd=TOOLS.parent, check=True, capture_output=True).stdout)


def tiny(n, text='text'):
    """An invented verse with every field that the store looks at."""
    return {'id': f'T.{n:03}', 'passage': f'Test {n//10}', 'version': '', 'n': n, 'translations': {'ko': f'본문 {n} {text}'}, 'citations': {},
            'canonical_urls': {'ko': f'https://example.test/#v{n}'}, 'decision_trace': {'selection': {'version': '', 'id': n}, 'edition_history': {}}}


def dated(records, version):
    """The verses as tools/build.py writes them into one edition."""
    records = copy.deepcopy(records)
    for r in records:
        r['version'] = r['decision_trace']['selection']['version'] = version
        r['citations'] = {k: f'Hansam Yang. Original Bible: {r["passage"]} ({k}), research pilot v{version}. {url}' for k, url in r['canonical_urls'].items()}
    return records


def new(record, version): record['decision_trace']['edition_history'] = {'first_edition': version, 'wording_since': version, 'earlier_wordings': []}; return record


class EditionStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.dir = pathlib.Path(self.temp.name)/'data/releases'
        self.patch = patch.object(es, 'R', pathlib.Path(self.temp.name)); self.patch.start(); self.published, self.clock = {}, 0
    def tearDown(self): self.patch.stop(); self.temp.cleanup()

    def write(self, version, raw):
        self.published[version] = raw; out = io.StringIO()
        with contextlib.redirect_stderr(out): self.assertEqual(es.write_changes(version, raw), self.dir/f'v{version}.json')
        self.assertEqual(list(self.dir.glob('*.tmp')), []); self.assertEqual(es.facts(version), (es.sha(raw), len(raw)))
        return out.getvalue()
    def publish(self, version, records, date='2026-12-24'):
        meta = {'version': version, 'datePublished': date, 'description': f'{len(records)} Hebrew Bible verses'}
        return self.write(version, es.encode({'version': version, 'title': '원문성경 · Original Bible', 'state': 'current', 'metadata': meta, 'records': dated(records, version)}))
    def series(self, count):
        """A full copy, then change-only files that each add one verse and change another."""
        verses = [tiny(n) for n in range(20)]
        for i in range(count):
            self.publish(f'0.4.{73+i}', verses)
            verses.append(tiny(20+i)); verses[i % 20] = tiny(i % 20, f'v{i}')
    def stored(self, version): return json.loads((self.dir/f'v{version}.json').read_bytes())
    def ids(self, version): return [r['id'] for r in self.stored(version)['records']]
    def files(self): return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.dir.iterdir()}
    def overwrite(self, version, raw):
        """Change a stored file behind the back of this process; a clear time stamp makes the test independent of the clock."""
        path = self.dir/f'v{version}.json'; path.write_bytes(raw); self.clock += 1; os.utime(path, (self.clock, self.clock))
    def alter(self, version, old, new, seal=False):
        """seal: the altered file gets a right hash of its own again, as if a faulty or a later tool had written it."""
        raw = (self.dir/f'v{version}.json').read_bytes(); self.assertIn(old.encode(), raw); raw = raw.replace(old.encode(), new.encode(), 1)
        if seal: raw = re.sub(rb'(?<="own_sha256": ")\w+', b'', raw, count=1); raw = raw.replace(b'"own_sha256": "', b'"own_sha256": "'+es.sha(raw).encode(), 1)
        self.overwrite(version, raw)
    def all_come_back(self):
        """Every edition in several orders, each time as a new process sees it."""
        versions = es.versions(); self.assertEqual(versions, sorted(self.published, key=edition_history.key))
        for order in (versions, versions[::-1], random.Random(1).sample(versions, len(versions))):
            es.parsed.cache_clear()
            for v in order: self.assertEqual(es.sha(es.load_bytes(v)), es.sha(self.published[v]), v)
        for v in versions[-2:]: self.assertEqual(es.load(v), json.loads(self.published[v]))
        self.assertEqual(es.check(), sum(es.is_changes(self.stored(v)) for v in versions))

    def test_series_of_editions_made_of_real_verses(self):
        head = last_old_edition(); real = {r['id']: r for r in head['records']}
        old = [real[x] for x in (G19+'001', G19+'038', G1+'001', G1+'002', PS, DEUT)]; self.assertEqual(dated(old, '0.4.72'), old)
        self.assertIn('full copy: normal for the first', self.write('0.4.72', es.encode({**head, 'records': old})))
        self.assertEqual(es.load('0.4.72')['records'], old)  # with previous_editions, as published
        fresh = {r['id']: r for r in edition_history.compact_records([real[f'{G20}{n:03}'] for n in (1, 2, 3)]+[real[G19+'002']]+[real[f'{NUM}{n:03}'] for n in (24, 25, 26)], '0.4.72')}
        now = edition_history.compact_records(old, '0.4.72'); self.assertNotIn('previous_editions', str(now[2]))

        # No file stands on a conversion of the old form: the first edition in the compact form is stored whole.
        self.assertEqual(self.publish('0.4.73', now), 'v0.4.73: stored as a full copy: normal for the first edition in the compact form; the next ones hold only what changed\n')
        self.assertEqual((self.dir/'v0.4.73.json').read_bytes(), self.published['0.4.73'])
        self.assertEqual(self.publish('0.4.74', now, date='2027-01-01'), ''); c = self.stored('0.4.74')
        self.assertEqual(list(c), ['format', 'version', 'base', 'own_sha256', 'note', 'stamps', 'full', 'header', 'chapters', 'removed', 'inserted', 'records'])
        self.assertEqual((c['base'], c['records'], c['chapters'], c['removed'], c['inserted']), ('0.4.73', [], [], [], []))
        self.assertEqual(c['stamps'], {'version': '=', 'decision_trace.selection.version': '=', 'citations.*': 'v'}); self.assertLess((self.dir/'v0.4.74.json').stat().st_size, 5000)
        # A new verse inside a chapter changes the range in passage and citations of all its verses.
        now.insert(1, new(fresh[G19+'002'], '0.4.75'))
        for r in now[:3]: r['passage'] = 'Genesis 19:1–39'
        self.publish('0.4.75', now); c = self.stored('0.4.75')
        self.assertEqual(self.ids('0.4.75'), [G19+'001', G19+'002', G19+'038']); self.assertEqual(c['inserted'], [{'after': G19+'001', 'ids': [G19+'002']}])
        self.assertEqual([(x['passage'], x['records'], x['stored']) for x in c['chapters']], [('Genesis 19:1–39', 3, 3)])
        # A whole chapter before all others and one after them.
        front, back = ([new(fresh[x], '0.4.76') for x in fresh if x.startswith(book)] for book in (G20, NUM)); now = front+now+back
        self.publish('0.4.76', now); c = self.stored('0.4.76'); self.assertEqual(self.ids('0.4.76'), [r['id'] for r in front+back])
        self.assertEqual(c['inserted'], [{'after': None, 'ids': [r['id'] for r in front]}, {'after': DEUT, 'ids': [r['id'] for r in back]}])
        # A changed translation.
        verse = now[6]; history = verse['decision_trace']['edition_history']; self.assertEqual(verse['id'], G1+'001')
        history['earlier_wordings'].append({'from': history['wording_since'], 'to': '0.4.76', **{k: copy.deepcopy(verse[k]) for k in ('translations', 'basis', 'decision')}})
        history['wording_since'] = '0.4.77'; verse['translations']['ko'] = '새 번역'
        self.publish('0.4.77', now); self.assertEqual(self.ids('0.4.77'), [G1+'001'])
        # A removed verse whose neighbours stay as they are, then a whole chapter.
        now = [r for r in now if r['id'] != G19+'038']; self.publish('0.4.78', now); c = self.stored('0.4.78')
        self.assertEqual((c['records'], c['removed'], [(x['passage'], x['records'], x['stored']) for x in c['chapters']]), ([], [G19+'038'], [('Genesis 19:1–39', 2, 0)]))
        now = now[:-3]; self.publish('0.4.79', now); c = self.stored('0.4.79')
        self.assertEqual((len(c['removed']), [(x['passage'], x['records'], x['stored']) for x in c['chapters']]), (3, [('Numbers 6:24–26', 0, 0)]))
        # The same values with the keys in another order are a change.
        now[-1]['rights'] = dict(reversed(now[-1]['rights'].items())); self.publish('0.4.80', now); self.assertEqual(self.ids('0.4.80'), [DEUT])
        # Verses in another order: stored whole. The next edition builds on that copy.
        now[4:6] = now[5:3:-1]; self.assertIn('order of the verses', self.publish('0.4.81', now))
        self.assertEqual((self.dir/'v0.4.81.json').read_bytes(), self.published['0.4.81'])
        self.assertEqual(self.publish('0.4.100', now), ''); self.assertEqual((self.stored('0.4.100')['base'], self.ids('0.4.100')), ('0.4.81', []))
        self.publish('0.5.0', now[:-1]+[new(fresh[NUM+'024'], '0.5.0')]); self.assertEqual(self.stored('0.5.0')['removed'], [DEUT])
        self.all_come_back()
        for v in es.versions():
            c = self.stored(v); full = json.loads(self.published[v])['records']
            if not es.is_changes(c): continue
            self.assertEqual(c['full'], {'sha256': es.sha(self.published[v]), 'bytes': len(self.published[v]), 'records': len(full)})
            self.assertEqual(c['own_sha256'], es.sha((self.dir/f'v{v}.json').read_bytes().replace(c['own_sha256'].encode(), b'')))
            for x in c['chapters']:
                part = json.dumps([r for r in full if r['passage'] == x['passage']], ensure_ascii=False, sort_keys=True, separators=(',', ':'))
                self.assertEqual(es.sha(part.encode()), x['sha256'])

    def test_version_numbers_that_start_alike(self):
        verse = {'version': '0.4.7', 'citations': {'ko': 'v0.4.7. 판본v0.4.7은 v0.4.73, v0.4.7.1, v0.4.70.', 'n': 7}, 'basis': 'v0.4.7'}
        self.assertEqual(es.restamp('0.4.7', '0.4.8', es.STAMPS)(verse), {'version': '0.4.8', 'citations': {'ko': 'v0.4.8. 판본v0.4.8은 v0.4.73, v0.4.7.1, v0.4.70.', 'n': 7}, 'basis': 'v0.4.7'})
        verses = [tiny(n) for n in range(9)]; verses[3]['basis'] = 'since v0.4.7, not v0.4.73'
        verses[4]['canonical_urls']['ko'] += ' v0.4.7 v0.4.73 v0.4.79'  # text of the citation that is no stamp
        for v in ('0.4.7', '0.4.8', '0.4.9', '0.4.10', '0.4.70', '0.4.73', '0.4.74', '0.4.79', '0.4.80', '0.4.700', '0.10.0'): self.publish(v, verses)
        self.assertEqual({v: self.ids(v) for v in es.versions()[1:]}, {v: ['T.004'] if v in ('0.4.8', '0.4.74', '0.4.80') else [] for v in es.versions()[1:]})
        self.all_come_back()

    def test_a_stored_file_is_read_with_its_own_stamps(self):
        def verses(v): return [{**tiny(n), 'edition': {'name': f'Test, v{v}', 'number': v}} for n in range(20)]  # two more places that name the edition
        self.publish('0.4.73', verses('0.4.73')); longer = {**es.STAMPS, 'edition.name': 'v', 'edition.number': '='}
        with patch.object(es, 'STAMPS', longer): self.publish('0.4.74', verses('0.4.74'))
        self.publish('0.4.75', verses('0.4.74')); self.assertEqual([self.stored(v)['stamps'] for v in ('0.4.74', '0.4.75')], [longer, es.STAMPS])
        self.assertEqual((self.ids('0.4.74'), self.ids('0.4.75')), ([], [])); self.all_come_back()

    def test_a_file_of_the_first_day_can_be_read_for_ever(self):
        self.dir.mkdir(parents=True); self.overwrite('0.4.73', FROZEN_BASE.encode()); self.overwrite('0.4.74', FROZEN.encode())
        raw = es.load_bytes('0.4.74'); self.assertEqual(es.sha(raw), FROZEN_SHA256, raw.decode()); self.assertEqual(es.facts('0.4.74'), (FROZEN_SHA256, 1405))

    def test_random_editions(self):
        dice = random.Random(20261224); verses = [tiny(n) for n in range(30)]; count, whole = 30, 0
        for edition in range(60):
            for change in dice.choices(['add', 'drop', 'text', 'type', 'keys', 'range', 'move'], [9, 3, 6, 1, 1, 2, 1], k=dice.randrange(5)):
                at = dice.randrange(len(verses)); r = verses[at] = copy.deepcopy(verses[at])
                if change == 'add': verses[at:at] = [tiny(count+n) for n in range(3)]; count += 3
                elif change == 'drop': del verses[at]
                elif change == 'text': r['translations']['ko'] += dice.choice(['.', ' v0.4.7', '\u2028"\\\n', '😀'])
                elif change == 'type': r['n'] = dice.choice([1, 1.0, True, None, 1e30, [], {}])
                elif change == 'keys': r['translations'] = r.pop('translations')
                elif change == 'range': verses = [{**x, 'passage': x['passage']+'+'} if x['passage'] == r['passage'] else x for x in verses]
                else: verses.append(verses.pop(at))
            whole += 'full copy' in self.publish(f'0.4.{70+edition}', verses, date=dice.choice(['2026-12-24', '2026-12-25']))
        self.assertTrue(1 < whole < 20, whole); self.all_come_back()

    def test_whatever_does_not_come_back_exactly_is_stored_whole(self):
        self.series(2); good = json.loads(self.published['0.4.74']); n = 75
        def edition(**change): return {**good, 'version': f'0.4.{n}', 'metadata': {'version': f'0.4.{n}'}, 'records': dated(good['records'], f'0.4.{n}'), **change}
        for make in (lambda: es.encode(edition()).replace(b'\n', b'\r\n'), lambda: b'\xef\xbb\xbf'+es.encode(edition()), lambda: json.dumps(edition()).encode(),
                     lambda: es.encode(edition(records=[]))[:-1], lambda: es.encode({'records': edition()['records'], **edition()}),
                     lambda: json.dumps({'format': 'original-bible-edition/2', **edition()}).encode(),
                     lambda: es.encode(edition()).replace(b'"n": 5,', b'"n": 5,\n      "n": 5,'), lambda: es.encode(edition()).replace('본문 5'.encode(), b'\\ud800'),
                     lambda: es.encode(edition(records=edition()['records']+dated([tiny(3)], '')))):
            raw = make(); self.assertIn('full copy', self.write(f'0.4.{n}', raw)); self.assertEqual((self.dir/f'v0.4.{n}.json').read_bytes(), raw)
            n += 1; self.write(f'0.4.{n}', es.encode(edition())); n += 1
        self.assertIn('20 of 20 verses changed', self.publish(f'0.4.{n}', [tiny(n, 'new') for n in range(20)]))  # the full copy is the smaller one
        self.all_come_back()

    def test_damage_is_found_and_named(self):
        self.series(6); self.assertEqual(es.check(), 5); other = (self.dir/'v0.4.76.json').read_bytes(); own = self.stored('0.4.78')['own_sha256']
        for version, old, new, seal, message in [
                *((v, old, new, False, ' is damaged: it was altered after it was written; restore it from Git') for v, old, new in [
                    ('0.4.75', '본문 21 text', '본문 21 test'), ('0.4.78', '"state": "current"', '"state": "currant"'), ('0.4.78', '"sha256": "', '"sha256": "0'),
                    ('0.4.77', '"after": "T.022"', '"after": "T.222"'), ('0.4.77', '"citations.*": "v"', '"citations.*": "="'), ('0.4.77', 'edition-changes/1', 'edition-chances/1'),
                    ('0.4.78', '  "format": "original-bible-edition-changes/1",\n', ''), ('0.4.78', f'  "own_sha256": "{own}",\n', ''), ('0.4.78', own, '')]),
                ('0.4.73', '본문 11 text', '본문 11 test', False, ', was altered; restore them from Git'),  # a full copy, which has no hash of its own
                ('0.4.77', 'edition-changes/1', 'edition-changes/2', True, ' is damaged: unknown or incomplete format original-bible-edition-changes/2'),
                ('0.4.77', '"citations.*": "v"', '"citations.*": "w"', True, ' is damaged: unknown or incomplete format'),
                ('0.4.77', '"removed"', '"remowed"', True, ' is damaged: unknown or incomplete format'),
                ('0.4.77', '"base": "0.4.76"', '"base": "0.4.78"', True, ' is damaged: its base v0.4.78 is not older'),
                ('0.4.77', '"id": "T.023"', '"id": "T.032"', True, " does not fit v0.4.76: KeyError('T.023')"),
                ('0.4.77', None, other, False, ' is damaged: it contains v0.4.76'), ('0.4.76', None, other[:500], False, ' is damaged: '), ('0.4.76', None, None, False, ' is missing')]:
            path = self.dir/f'v{version}.json'; raw = path.read_bytes()
            with self.subTest(version=version, old=old, new=str(new)[:50]):
                if old: self.alter(version, old, new, seal)
                elif new: self.overwrite(version, new)
                else: path.unlink()
                for read in (lambda: es.load_bytes('0.4.78'), lambda: es.check(1)):  # with what this process has in memory, and all read from disk again
                    with self.assertRaises(ValueError) as stop: read()
                    self.assertIn(f'data/releases/v{version}.json{message}', str(stop.exception))
                for v in es.versions():
                    if edition_history.key(v) < edition_history.key(version): self.assertEqual(es.load_bytes(v), self.published[v])
            self.overwrite(version, raw); self.assertEqual(es.load_bytes('0.4.78'), self.published['0.4.78'])
        # Same size and time stamp as before: the check does not rely on what this process has in memory.
        path = self.dir/'v0.4.75.json'; s = path.stat(); path.write_bytes(path.read_bytes().replace('본문 21 text'.encode(), '본문 21 test'.encode()))
        os.utime(path, ns=(s.st_atime_ns, s.st_mtime_ns))
        with self.assertRaisesRegex(ValueError, r'v0\.4\.75\.json is damaged'): es.check()

    def test_damage_that_no_later_edition_shows(self):
        """A verse of an older file that was stored again since: all later editions would be right, only this one is lost."""
        self.series(3); verses = json.loads(self.published['0.4.75'])['records']; verses[0] = tiny(0, 'again'); self.publish('0.4.76', verses)
        self.assertEqual((self.ids('0.4.74')[0], self.ids('0.4.76')), ('T.000', ['T.000'])); self.alter('0.4.74', '본문 0 v0', '본문 0 v1')
        for read in (lambda: es.facts('0.4.74'), lambda: es.check(1), lambda: es.load_bytes('0.4.76')):
            with self.assertRaisesRegex(ValueError, r'data/releases/v0\.4\.74\.json is damaged: it was altered'): read()

    def test_a_damaged_base_is_not_built_on(self):
        self.series(3); self.alter('0.4.74', '본문 20 text', '본문 20 test'); verses = [tiny(n) for n in range(20)]
        self.assertIn('v0.4.75 cannot be rebuilt: data/releases/v0.4.74.json is damaged', self.publish('0.4.76', verses))
        self.assertEqual((self.dir/'v0.4.76.json').read_bytes(), self.published['0.4.76']); self.assertEqual(self.publish('0.4.77', verses), '')
        self.publish('0.4.78', [tiny(n, 'new') for n in range(20)]); self.alter('0.4.78', '"version": "0.4.78"', '"version": "0.4.78판"')  # a full copy
        self.assertIn(r'v0.4.78.json is damaged: it contains v0.4.78\ud310', self.publish('0.4.79', verses))  # readable on every console

    def test_trouble_that_is_not_in_the_data_leaves_nothing_under_the_final_name(self):
        self.series(2); raw = es.encode({'version': '0.4.75', 'records': dated([tiny(n) for n in range(20)], '0.4.75')}); before = self.files()
        for place, name, stop in [(es.os, 'replace', KeyboardInterrupt), (es.os, 'replace', OSError), (es.os, 'fsync', KeyboardInterrupt), (es.os, 'fsync', OSError),
                                  (es, 'opened', PermissionError), (es, 'changes', MemoryError), (es, 'step', MemoryError)]:
            with self.subTest(name=name, stop=stop):
                with patch.object(place, name, side_effect=stop), self.assertRaises(stop): es.write_changes('0.4.75', raw)
                self.assertEqual(self.files(), before)  # and no full copy that would stay for ever
        with patch.object(es.os, 'fsync', lambda f: os.ftruncate(f, 100)), self.assertRaisesRegex(OSError, 'not written correctly'): es.write_changes('0.4.75', raw)
        self.assertEqual(self.files(), before)
        # The process dies halfway: the rest has another name, is not taken for an edition and does not disturb the next attempt.
        code = ('import os, pathlib, sys; sys.path.insert(0, sys.argv[1]); import edition_store as es; es.R = pathlib.Path(sys.argv[2])\n'
                'es.os.fsync = lambda f: (os.ftruncate(f, 100), os._exit(7)); es.write_changes("0.4.75", sys.stdin.buffer.read())')
        self.assertEqual(subprocess.run([sys.executable, '-c', code, str(TOOLS), self.temp.name], input=raw).returncode, 7)
        self.assertEqual(self.files().keys()-before.keys(), {'v0.4.75.json.tmp'}); self.assertEqual(es.versions(), ['0.4.73', '0.4.74'])
        self.assertEqual(self.write('0.4.75', raw), ''); self.all_come_back()

    def test_a_stored_edition_is_never_replaced(self):
        self.series(3); before = self.files(); small = before['v0.4.75.json'][0]
        self.write('0.4.75', self.published['0.4.75']); other = self.published['0.4.75'].replace(b'text', b'test', 1)
        for version, raw, message in [('0.4.75', other, 'immutable'), ('0.4.73', other.replace(b'0.4.75', b'0.4.73'), 'immutable'), ('0.4.72', other.replace(b'0.4.75', b'0.4.72'), 'after it'),
                                      ('0.4.76', other, 'not the published'), ('0.4.76', small.replace(b'0.4.75', b'0.4.76'), 'not the published')]:
            with self.assertRaisesRegex(ValueError, message): es.write_changes(version, raw)
        self.assertEqual(self.files(), before)

    def test_chain_of_300_editions(self):
        verses = [tiny(n) for n in range(10)]
        with patch.object(es.os, 'fsync'):
            for i in range(300): verses[i % 10] = tiny(i % 10, f'v{i}'); self.publish(f'0.4.{i}', verses)
        self.assertEqual([es.is_changes(self.stored(v)) for v in es.versions()], [False]+[True]*299)
        es.parsed.cache_clear(); limit = sys.getrecursionlimit()
        with patch.object(es.json, 'loads', wraps=json.loads) as loads, patch.object(es, 'step', wraps=es.step) as step:
            try: sys.setrecursionlimit(len(inspect.stack())+60); last = es.load_bytes('0.4.299')
            finally: sys.setrecursionlimit(limit)
            self.assertEqual((loads.call_count, step.call_count), (300, 299))   # every file parsed once
            for v in es.versions()[:40]: self.assertEqual(es.load_bytes(v), self.published[v])
            self.assertEqual((loads.call_count, step.call_count), (300, 299+39))  # one step per edition in reading order
        self.assertEqual(last, self.published['0.4.299'])

    def test_callers_cannot_alter_the_cache(self):
        self.series(3)
        for v in es.versions():
            got = es.load(v); got['records'][0]['translations']['ko'] = 'altered'; got['records'][1]['decision_trace'].clear(); got['metadata'].clear()
            self.assertEqual(es.load(v), json.loads(self.published[v]))

    def test_same_file_on_windows_and_linux(self):
        self.series(2); raw = (self.dir/'v0.4.74.json').read_bytes()
        self.assertNotIn(b'\r', raw); self.assertTrue(raw.startswith(b'{\n  "format": "original-bible-edition-changes/1",\n  "version": "0.4.74",\n  "base": "0.4.73",\n  "own_sha256": "') and raw.endswith(b'\n}\n'))
        # Measured on Windows. This is what the tool writes now: it may change on purpose, unlike the frozen file below.
        self.assertEqual(es.sha(raw), 'ee8c4f164e1ad6b0550c3bb4214d575fafe8d2a7f227a7c4936a227cc4c50aca')

    def test_command_line(self):
        self.series(4); root = pathlib.Path(self.temp.name); (root/'tools').mkdir(); stored = self.dir/'v0.4.75.json'; before = stored.read_bytes()
        for name in ('edition_store.py', 'edition_history.py'): shutil.copyfile(TOOLS/name, root/'tools'/name)
        def run(*args): return subprocess.run([sys.executable, str(root/'tools/edition_store.py'), *map(str, args)], capture_output=True, text=True, encoding='utf-8')
        got = run('--rebuild', '0.4.75', root/'out.json'); self.assertEqual((got.returncode, (root/'out.json').read_bytes()), (0, self.published['0.4.75']), got.stderr)
        self.assertIn(es.sha(self.published['0.4.75']), got.stdout)
        self.assertEqual(run('--rebuild', '0.4.75', stored).returncode, 1); self.assertEqual(stored.read_bytes(), before)  # never over a stored edition
        self.assertEqual(run('--rebuild', '0.9.9', root/'x.json').returncode, 1); self.assertFalse((root/'x.json').exists())
        self.assertTrue(run('--check').stdout.startswith('3 change-only')); self.assertTrue(run('--check', 2).stdout.startswith('2 change-only'))
        self.alter('0.4.74', 'text', 'test'); got = run('--check', 1); self.assertEqual(got.returncode, 1); self.assertIn('v0.4.74.json', got.stderr)


# Two editions as data/releases keeps them for ever: a full copy (here in few lines) and a file with only the changes.
# If their test fails, undo the change in the tool. Never update these texts or the value.
FROZEN_BASE = r'''{"version": "0.4.73", "title": "원문성경 · Original Bible", "state": "current", "metadata": {"version": "0.4.73", "datePublished": "2026-12-24"}, "records": [
{"id": "T.1", "passage": "Test 1:1–3", "version": "0.4.73", "translations": {"ko": "첫째 절, v0.4.73"}, "citations": {"ko": "Test 1:1–3, v0.4.73. https://example.test/#v1", "en": "v0.4.73, v0.4.730, v0.4.73.1", "es": null}, "values": ["\"\\\n\t\u0001😀", 1, 1.0, 1e+30, true, null, [], {}], "decision_trace": {"basis": "v0.4.73", "selection": {"version": "0.4.73", "round": 2}}},
{"id": "T.2", "passage": "Test 1:1–3", "version": "0.4.73", "translations": {"ko": "둘째 절"}},
{"id": "T.3", "passage": "Test 1:1–3", "version": "0.4.73", "translations": {"ko": "셋째 절"}},
{"id": "T.4", "passage": "Test 2", "version": "0.1.0", "citations": "v0.4.73"}]}
'''
FROZEN = r'''{
  "format": "original-bible-edition-changes/1",
  "version": "0.4.74",
  "base": "0.4.73",
  "own_sha256": "bde45199b0edb3bfcd2746f22806925dfa73e998a3e388e69b284b058a4ccb87",
  "note": "Only what changed since v0.4.73; rebuild the complete edition byte for byte with python tools/edition_store.py --rebuild 0.4.74 OUT.json, or take its ZIP from the GitHub Release edition-archive.",
  "stamps": {
    "version": "=",
    "decision_trace.selection.version": "=",
    "citations.*": "v"
  },
  "full": {
    "sha256": "82afb0024d767eb2aef42471dc735c775f50e694a18c183d22058a25ecc2b045",
    "bytes": 1405,
    "records": 5
  },
  "header": {
    "version": "0.4.74",
    "title": "원문성경 · Original Bible",
    "state": "current",
    "metadata": {
      "version": "0.4.74",
      "datePublished": "2026-12-25"
    }
  },
  "chapters": [
    {
      "passage": "Test 0",
      "sha256": "b780c4c1d9fe811ad72e39df70b6d39b97d5838a517120b80d157ac14bf38fc9",
      "records": 1,
      "stored": 1
    },
    {
      "passage": "Test 1:1–3",
      "sha256": "61c671a034791334c6b26e8e6232c454bef82c971904eccfa1ea894c95854929",
      "records": 3,
      "stored": 2
    }
  ],
  "removed": [
    "T.3"
  ],
  "inserted": [
    {
      "after": null,
      "ids": [
        "N.1"
      ]
    },
    {
      "after": "T.2",
      "ids": [
        "N.2"
      ]
    }
  ],
  "records": [
    {
      "id": "N.1",
      "passage": "Test 0",
      "version": "0.4.74",
      "translations": {
        "ko": "맨 앞의 새 절"
      }
    },
    {
      "id": "T.2",
      "passage": "Test 1:1–3",
      "version": "0.4.74",
      "translations": {
        "ko": "둘째 절의 새 번역"
      }
    },
    {
      "id": "N.2",
      "passage": "Test 1:1–3",
      "version": "0.4.74",
      "translations": {
        "ko": "둘째 절 뒤의 새 절"
      }
    }
  ]
}
'''
FROZEN_SHA256 = '82afb0024d767eb2aef42471dc735c775f50e694a18c183d22058a25ecc2b045'  # of v0.4.74 written out by hand, not by the tool


if __name__ == '__main__': unittest.main()
