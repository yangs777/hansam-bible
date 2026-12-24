"""The compact history holds every wording of every edition, and the old long form comes back from it exactly."""
import contextlib, io, itertools, json, pathlib, random, tempfile, unittest
from unittest.mock import patch
import edition_history as eh, edition_store

# One letter per edition: the wording of the verse, '-' where the edition does not contain it. The last edition is the current one.
EDITIONS = '0.1.0 0.2.0 0.4.2 0.4.9 0.4.10 0.4.11'.split()
VERSES = {'same': 'aaaaaa', 'changed': 'aabbbb', 'returns': 'abaaca', 'gap': 'aa--aa', 'gap-changed': 'aa-bb-', 'gone': 'ab----',
          'late': '---aab', 'back-now': 'ab---b', 'new': '-----a'}


def words(verse, letter): return {'ko': f'{verse} 본문 "{letter}"', 'en': f'{verse} text\n{letter}', 'es': f'{verse} texto {letter}'}, 'basis '+letter, 'decision '+letter.upper()


def old_history(archives, vid):
    """The loop that wrote previous_editions up to v0.4.72 (tools/review_layers.py)."""
    history = []
    for a in sorted(archives, key=lambda a: pathlib.PurePosixPath(f'data/releases/v{a["version"]}.json')):
        for v in a['records']:
            if v['id'] == vid:
                history.append({'version': a['version'], 'translations': v['translations'],
                                'basis': v['basis'], 'decision': v['decision'],
                                'archive_path': '/data/releases/v'+a['version']+'.json'})
    return history


def old_editions(verses, versions):
    """Every edition as it would have been published in the old form."""
    done = []
    for n, version in enumerate(versions):
        records = []
        for vid, letters in list(verses.items())[::-1 if n % 2 else 1]:  # new passages came first in some editions, last in others
            if letters[n] == '-': continue
            translations, basis, decision = words(vid, letters[n])
            records.append({'id': vid, 'version': version, 'decision': decision, 'basis': basis, 'translations': translations, 'citations': {'ko': 'v'+version},
                            'decision_trace': {'selection': {'version': version}, 'previous_editions': old_history(done, vid)}, 'title': 'Original Bible'})
        done.append({'version': version, 'title': 'Original Bible', 'state': 'current', 'metadata': {'version': version}, 'records': records})
    return done


def pairs(editions): return [(e['version'], e['records']) for e in editions]


def by_definition(editions):
    """The ledger straight from its definition, without build() and extend()."""
    versions = [e['version'] for e in editions]; verses = {}
    for vid in dict.fromkeys(r['id'] for e in editions for r in e['records']):
        column = [next(((r['translations'], r['basis'], r['decision']) for r in e['records'] if r['id'] == vid), None) for e in editions]; runs = []
        for content, group in itertools.groupby(zip(versions, column), key=lambda x: x[1]):
            group = [v for v, _ in group]
            if content:
                end = {} if group[-1] == versions[-1] else {'to': group[-1]}
                runs.append({'from': group[0], **end, 'translations': content[0], 'basis': content[1], 'decision': content[2]})
        verses[vid] = runs
    return {'format': 'original-bible-edition-history/1', 'note': eh.NOTE, 'editions': versions, 'verses': verses}


class HistoryTests(unittest.TestCase):
    def same(self, a, b): self.assertEqual(json.dumps(a, ensure_ascii=False, indent=1), json.dumps(b, ensure_ascii=False, indent=1))  # key order counts

    def everything_comes_back(self, verses, versions):
        """build = extend one by one (stored and read again each time) = the definition; both directions of the record form are exact."""
        editions = old_editions(verses, versions); book = eh.build([])
        for n, e in enumerate(editions):
            before = json.dumps(e, ensure_ascii=False); compact = eh.compact_records(e['records'], e['version'], versions[:n])
            self.same(eh.expand_records(compact, versions[:n]), e['records'])
            self.assertNotIn('previous_editions', json.dumps(compact))
            for r in compact:
                self.assertEqual(list(r['decision_trace']), ['selection', 'edition_history'])
                self.same(r['decision_trace']['edition_history'], eh.for_verse(book, r['id'], r['translations'], r['basis'], r['decision'], e['version']))
            frozen = eh.encode(book); longer = eh.extend(book, e['version'], e['records'])
            self.assertEqual(frozen, eh.encode(book)); self.assertEqual(before, json.dumps(e, ensure_ascii=False))
            book = json.loads(eh.encode(longer))
            self.same(book, by_definition(editions[:n+1])); self.same(book, eh.build(pairs(editions[:n+1])))
            self.same(eh.extend(longer, '9.9.9', compact), eh.extend(longer, '9.9.9', e['records']))  # both forms give one ledger
            told = {}  # verify.py relies on it: what the newest superseded edition says is the whole ledger of its verses
            for r in compact: h = r['decision_trace']['edition_history']; told[r['id']] = [*h['earlier_wordings'], eh.run({'from': h['wording_since']}, r)]
            self.same(told, {vid: book['verses'][vid] for vid in told}); self.assertEqual(set(told), {vid for vid, runs in book['verses'].items() if 'to' not in runs[-1]})
        return book

    def test_every_kind_of_change(self):
        book = self.everything_comes_back(VERSES, EDITIONS)
        spans = {vid: ' '.join(f'{r["basis"][-1]}:{r["from"]}-{r.get("to", "")}' for r in runs) for vid, runs in book['verses'].items()}
        self.assertEqual(spans, {
            'same': 'a:0.1.0-', 'changed': 'a:0.1.0-0.2.0 b:0.4.2-', 'returns': 'a:0.1.0-0.1.0 b:0.2.0-0.2.0 a:0.4.2-0.4.9 c:0.4.10-0.4.10 a:0.4.11-',
            'gap': 'a:0.1.0-0.2.0 a:0.4.10-', 'gap-changed': 'a:0.1.0-0.2.0 b:0.4.9-0.4.10', 'gone': 'a:0.1.0-0.1.0 b:0.2.0-0.2.0',
            'late': 'a:0.4.9-0.4.10 b:0.4.11-', 'back-now': 'a:0.1.0-0.1.0 b:0.2.0-0.2.0 b:0.4.11-', 'new': 'a:0.4.11-'})
        self.assertEqual(book['editions'], EDITIONS)

    def test_random_histories(self):
        rnd = random.Random(20261224); pool = '0.1.0 0.2.0 0.3.0 0.4.0 0.4.1 0.4.2 0.4.9 0.4.10 0.4.11 0.4.19 0.4.20 0.4.100 0.10.0 1.0.0'.split()
        for _ in range(150):
            versions = sorted(rnd.sample(pool, rnd.randint(1, 9)), key=eh.key)
            self.everything_comes_back({f'v{i}': ''.join(rnd.choice('aaab-') for _ in versions) for i in range(rnd.randint(1, 5))}, versions)

    def test_ledger_and_public_form_are_the_agreed_ones(self):
        def at(letter, **bounds): t, b, d = words('v', letter); return {**{k.strip('_'): v for k, v in bounds.items()}, 'translations': t, 'basis': b, 'decision': d}
        editions = old_editions({'v': 'aabb'}, ['0.4.8', '0.4.9', '0.4.10', '0.4.11']); book = eh.build(pairs(editions[:3])); runs = book['verses']['v']
        self.same(book, {'format': 'original-bible-edition-history/1', 'note': eh.NOTE, 'editions': ['0.4.8', '0.4.9', '0.4.10'],
                         'verses': {'v': [at('a', from_='0.4.8', to='0.4.9'), at('b', from_='0.4.10')]}})
        self.same(eh.history(runs, words('v', 'b'), '0.4.11', '0.4.10'),
                  {'first_edition': '0.4.8', 'wording_since': '0.4.10', 'earlier_wordings': [at('a', from_='0.4.8', to='0.4.9')]})
        self.same(eh.history(runs, words('v', 'a'), '0.4.11', '0.4.10'),
                  {'first_edition': '0.4.8', 'wording_since': '0.4.11', 'earlier_wordings': [at('a', from_='0.4.8', to='0.4.9'), at('b', from_='0.4.10', to='0.4.10')]})
        self.same(eh.history([], words('v', 'a'), '0.4.11', '0.4.10'), {'first_edition': '0.4.11', 'wording_since': '0.4.11', 'earlier_wordings': []})

    def test_an_unchanged_verse_keeps_its_history_word_for_word(self):
        """edition_store.py stores only verses that differ from the edition before."""
        editions = old_editions(VERSES, EDITIONS)
        for n in range(1, len(EDITIONS)):
            a, b = ({r['id']: r['decision_trace']['edition_history'] for r in eh.compact_records(e['records'], e['version'], EDITIONS[:n+i-1])} for i, e in enumerate(editions[n-1:n+1]))
            for vid, letters in VERSES.items():
                if letters[n-1] == letters[n] != '-': self.same(a[vid], b[vid])

    def test_key_order_and_number_types_count_as_differences(self):
        def e(version, value): return version, [{'id': 'v', 'translations': value, 'basis': '', 'decision': ''}]
        for other in ({'en': 1, 'ko': 1}, {'ko': 1, 'en': 1.0}, {'ko': 1, 'en': True}):
            self.assertEqual(len(eh.build([e('0.1.0', {'ko': 1, 'en': 1}), e('0.2.0', other)])['verses']['v']), 2)

    def test_wrong_use_is_refused(self):
        editions = old_editions(VERSES, EDITIONS); book = eh.build(pairs(editions[:5])); records = editions[5]['records']
        for version in ('0.4.10', '0.4.9'):
            with self.assertRaisesRegex(ValueError, 'not newer'): eh.extend(book, version, records)
            with self.assertRaisesRegex(ValueError, 'cannot be the past .*first repeat the same tools/adopt.py command'): eh.for_verse(book, 'same', *words('same', 'a'), version)
        with self.assertRaisesRegex(ValueError, 'not newer'): eh.build(pairs(editions)[::-1])
        with self.assertRaisesRegex(ValueError, 'twice'): eh.extend(book, '0.4.11', records+records[:1])
        with self.assertRaisesRegex(ValueError, 'Not all of these editions are older'): eh.expand_records(eh.compact_records(records, '0.4.11'), EDITIONS)

    def test_a_list_that_would_not_come_back_is_not_shortened(self):
        def edition(change):
            records = old_editions({'v': 'abb'}, ['0.4.9', '0.4.10', '0.4.11'])[2]['records']; change(records[0]['decision_trace']['previous_editions']); return records
        for change in (lambda p: p.reverse(), lambda p: p.append(p[0]), lambda p: p[0].update(archive_path='/elsewhere'), lambda p: p[0].update(extra=1), lambda p: p[0].update(version=p[0].pop('version'))):
            with self.assertRaises(ValueError): eh.compact_records(edition(change), '0.4.11')
        turned = edition(lambda p: p[1].update(translations=dict(reversed(p[1]['translations'].items()))))  # key order kept: a wording of its own
        self.same(eh.expand_records(eh.compact_records(turned, '0.4.11'), ['0.4.9', '0.4.10']), turned)

    def test_an_edition_without_any_of_the_verses_must_be_named(self):
        editions = old_editions({'v': 'a-aa', 'w': '-a--'}, ['0.1.0', '0.2.0', '0.3.0', '0.4.0']); last = editions[3]['records']; past = EDITIONS[:2]+['0.3.0']
        compact = eh.compact_records(last, '0.4.0', past); h = compact[0]['decision_trace']['edition_history']
        self.assertEqual([(w['from'], w['to']) for w in h['earlier_wordings']]+[h['wording_since']], [('0.1.0', '0.1.0'), '0.3.0'])
        self.same(eh.expand_records(compact, past), last)

    def test_copies_share_nothing_with_their_source(self):
        def spoil(x):
            for k in list(x) if isinstance(x, dict) else range(len(x)):
                if isinstance(x[k], (dict, list)): spoil(x[k])
                else: x[k] = 'spoiled'
        old = old_editions(VERSES, EDITIONS)[5]['records']; compact = eh.compact_records(old, '0.4.11'); back = eh.expand_records(compact, EDITIONS[:5])
        book = eh.extend(eh.build([]), '0.4.11', old); public = eh.history(book['verses']['same'], words('same', 'b'), '0.4.12', '0.4.11')
        for copy, source in ((back, compact), (compact, old), (public, book), (old, book)):
            before = json.dumps(source); spoil(copy); self.assertEqual(before, json.dumps(source)); self.assertNotEqual(before, json.dumps(copy))

    def test_records_without_a_trace_stay_as_they_are(self):
        first = [{'id': 'v', 'version': '0.1.0', 'translations': words('v', 'a')[0], 'basis': 'b', 'decision': 'd'}]
        self.same(eh.compact_records(first, '0.1.0'), first); self.same(eh.expand_records(first, []), first)


class LedgerFileTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup); self.root = pathlib.Path(temp.name); self.path = self.root/'data/edition-history.json'
        self.editions = old_editions(VERSES, EDITIONS)
        for e in self.editions[:-1]: self.write(f'data/releases/v{e["version"]}.json', e)
        self.write(f'dist/data/releases/v{EDITIONS[-1]}.json', self.editions[-1])
        p = patch.object(eh, 'R', self.root); p.start(); self.addCleanup(p.stop)
    def write(self, name, value):
        p = self.root/name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8', newline='\n')
    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out: code = eh.main(list(args))
        return code, out.getvalue()
    def found(self, name, change=lambda edition: None, after=b''):
        """The differences that --check names while one file is altered."""
        path = self.root/name; good = path.read_bytes(); edition = json.loads(good); change(edition); path.write_bytes(eh.encode(edition)+after)
        code, text = self.cli('--check'); path.write_bytes(good); self.assertEqual(code, 1); return text.splitlines()[1:-1]

    def test_rebuild_and_check(self):
        with self.assertRaisesRegex(ValueError, 'missing: run python tools/edition_history.py'): eh.ledger()
        code, text = self.cli(); self.assertEqual(code, 0); self.assertIn('5 editions, 8 verses, 16 runs, ', text)
        raw = self.path.read_bytes(); self.assertEqual(raw, eh.encode(by_definition(self.editions[:-1]))); self.assertEqual(eh.ledger(), json.loads(raw))
        self.assertEqual(self.cli('--check')[0], 0); self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual([p.name for p in (self.root/'data').iterdir() if p.is_file()], ['edition-history.json'])

    def test_damage_is_found(self):
        self.cli(); good = eh.ledger(); editions = list(eh.superseded()); p = patch.object(eh, 'superseded', lambda: editions); p.start(); self.addCleanup(p.stop)
        def letter(b): t = b['verses']['changed'][0]['translations']; t['ko'] = t['ko'].replace('본문', '분문')
        def lost_run(b): del b['verses']['returns'][1]
        def later(b): b['verses']['changed'][0]['to'] = '0.4.2'
        def earlier(b): b['verses']['changed'][0]['to'] = '0.1.0'
        def closed(b): b['verses']['same'][0] = {'from': '0.1.0', 'to': '0.4.10', **b['verses']['same'][0]}
        def reopened(b): del b['verses']['gone'][1]['to']
        def lost_verse(b): del b['verses']['gone']
        def lost_edition(b): b['editions'].pop()
        def invented(b): b['verses']['invented'] = b['verses']['same']
        def moved(b): b['verses']['same'] = b['verses'].pop('same')
        for damage in (letter, lost_run, later, earlier, closed, reopened, lost_verse, lost_edition, invented, moved):
            with self.subTest(damage.__name__):
                book = json.loads(json.dumps(good)); damage(book); self.path.write_bytes(eh.encode(book)); code, text = self.cli('--check')
                self.assertEqual(code, 1); self.assertIn('differs from a rebuild', text)
        self.path.write_bytes(eh.encode(good)); self.assertEqual(self.cli('--check')[0], 0)
        self.path.write_bytes(eh.encode(good)+b' '); self.assertEqual(self.cli('--check')[0], 1)

    def test_a_rebuild_never_drops_an_edition(self):
        self.cli(); before = self.path.read_bytes(); (self.root/'data/releases/v0.4.2.json').unlink()
        for args in ([], ['--check']):
            code, text = self.cli(*args); self.assertEqual(code, 1); self.assertEqual(self.path.read_bytes(), before)
            self.assertIn('data/releases/v0.4.2.json is missing', text); self.assertIn('restore it from Git', text)
        self.path.write_bytes(before[:-9])  # a damaged ledger cannot say what is missing
        with self.assertRaisesRegex(ValueError, 'edition-history.json is damaged .*restore it from Git'): self.cli()
        self.assertEqual(self.path.read_bytes(), before[:-9])

    def test_the_message_names_verse_and_edition(self):
        self.cli(); book = eh.ledger(); del book['verses']['returns'][1]; self.path.write_bytes(eh.encode(book))
        self.assertIn('v0.2.0 returns: the ledger gives back something else', self.cli('--check')[1])

    def test_after_an_interrupted_adoption_the_next_step_is_named(self):
        self.cli(); self.write('data/releases/v0.4.11.json', self.editions[5]); code, text = self.cli('--check'); self.assertEqual(code, 1)
        self.assertEqual(text.splitlines()[1:], ['v0.4.11 is not in the ledger', 'data/edition-history.json differs from a rebuild', '2 differences. '+eh.REPAIR])

    def test_a_changed_edition_is_found(self):
        self.cli(); edition = self.editions[1]
        edition['records'][0]['translations']['en'] += '.'; self.write('data/releases/v0.2.0.json', edition)
        code, text = self.cli('--check'); self.assertEqual(code, 1); self.assertIn('v0.2.0 ', text)

    def test_an_edition_with_a_wrong_past_is_found(self):
        """The ledger and the edition's own texts are right, only what it says about the editions before it is wrong."""
        def trace(e, vid): return next(r['decision_trace'] for r in e['records'] if r['id'] == vid)
        def letter(e): trace(e, 'same')['previous_editions'][1]['translations']['ko'] += '.'
        def unknown(e): p = trace(e, 'same')['previous_editions']; p.insert(2, {**p[1], 'version': '0.3.0', 'archive_path': '/data/releases/v0.3.0.json'})
        def since(e): trace(e, 'changed')['edition_history']['wording_since'] = '0.4.9'
        def silent(e): del trace(e, 'changed')['edition_history']
        self.cli(); self.assertEqual(self.found('data/releases/v0.4.10.json', letter), ['v0.4.10 same: published another past'])
        self.assertEqual(self.found('data/releases/v0.4.10.json', unknown), ['v0.4.10 same: the old form does not come back'])
        self.assertEqual(self.found('dist/data/releases/v0.4.11.json', letter), ['v0.4.11 same: published another past'])  # not superseded yet
        new = eh.COMPACT_SINCE; edition = old_editions({vid: letters+letters[-1] for vid, letters in VERSES.items()}, EDITIONS+[new])[-1]
        self.write('data/releases/v0.4.11.json', self.editions[5]); self.write(f'data/releases/v{new}.json', {**edition, 'records': eh.compact_records(edition['records'], new)})
        self.cli(); self.assertEqual(self.cli('--check')[0], 0)
        for change in (since, silent): self.assertEqual(self.found(f'data/releases/v{new}.json', change), [f'v{new} changed: published another past'])

    def test_one_byte_more_in_the_old_form_is_found(self):
        self.cli(); name = 'dist/data/releases/v0.4.11.json'
        self.assertEqual(self.found(name, after=b' '), ['v0.4.11.json: the published bytes do not come back'])
        (self.root/name).write_bytes(b'{"version": '); self.assertRaisesRegex(ValueError, r'v0\.4\.11\.json is damaged', self.cli, '--check')

    def test_other_files_are_no_editions(self):
        self.cli(); before = self.path.read_bytes()
        for folder in ('data/releases', 'dist/data/releases'): self.write(folder+'/v0.4.10 - Copy.json', {'version': '0.4.10'})
        self.assertEqual((self.cli()[0], self.cli('--check')[0]), (0, 0)); self.assertEqual(self.path.read_bytes(), before)

    def test_the_ledger_is_replaced_whole_or_not_at_all(self):
        self.cli(); before = self.path.read_bytes(); steps = []
        with patch.object(eh.os, 'fsync', lambda f: steps.append('fsync')), patch.object(eh.os, 'replace', side_effect=OSError('stop')):
            with self.assertRaisesRegex(OSError, 'stop'): eh.save(eh.build([]))
        self.assertEqual(steps, ['fsync']); self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual([p.name for p in (self.root/'data').iterdir() if p.is_file()], ['edition-history.json'])

    def test_change_only_editions_come_from_the_store(self):
        verses = {'same': 'aaaaaaaaa', 'changed': 'aabbbbbcc', 'returns': 'abaacabba', 'late': '---aabbbc', 'new': '-------aa'}; versions = EDITIONS+[eh.COMPACT_SINCE, '0.5.0', '0.5.1']
        p = patch.object(edition_store, 'R', self.root); p.start(); self.addCleanup(p.stop); editions = old_editions(verses, versions)
        for e in editions: e['records'].sort(key=lambda r: list(verses).index(r['id']))
        for n, e in enumerate(editions):
            published = {**e, 'records': eh.compact_records(e['records'], e['version'])} if n > 5 else e
            if n < 7: self.write(f'data/releases/v{e["version"]}.json', published); continue
            path = edition_store.write_changes(e['version'], eh.encode(published)); self.assertLess(len(json.loads(path.read_bytes())['records']), len(e['records']))
        with patch.object(edition_store, 'encode', side_effect=AssertionError('an edition is encoded again')):
            self.assertEqual(self.cli()[0], 0); self.assertEqual(self.cli('--check')[0], 0)
        before = self.path.read_bytes(); self.assertEqual(before, eh.encode(by_definition(editions)))
        path = self.root/'data/releases/v0.5.1.json'; good = path.read_bytes()  # the newest one: no later file stands on it and would notice
        for old, new in (('본문', '분문'), ('"format"', '"formal"'), ('"own_sha256"', '"own_sha265"')):  # with one wrong key it must not pass for a full copy with few verses
            path.write_bytes(good.replace(old.encode(), new.encode(), 1))
            for args in ([], ['--check']):
                with self.subTest(new, args=args): self.assertRaisesRegex(ValueError, r'v0\.5\.1\.json', self.cli, *args)
        self.assertEqual(self.path.read_bytes(), before)


class RealEditionTests(unittest.TestCase):
    def comes_back(self, path):
        raw = path.read_bytes(); edition = json.loads(raw); records = edition['records']
        named = sorted({p['version'] for r in records for p in r['decision_trace']['previous_editions']}, key=eh.key)
        self.assertTrue(named); compact = eh.compact_records(records, edition['version'])
        self.assertTrue(eh.encode({**edition, 'records': eh.expand_records(compact, named)}) == raw, path.name)  # no diff of 31 MB
        return edition, compact
    def test_old_editions_come_back_byte_for_byte(self):
        for version in ('0.2.0', '0.3.0', '0.4.0', '0.4.11'): self.comes_back(eh.R/f'data/releases/v{version}.json')
    def test_v0_4_72_and_the_real_ledger_tell_the_same(self):
        path = next(p for p in (eh.R/folder/'v0.4.72.json' for folder in ('data/releases', 'dist/data/releases')) if p.exists()); edition, compact = self.comes_back(path); book = eh.ledger()
        told = {(p['version'], r['id'], eh.exact(eh.wording(p))) for r in edition['records'] for p in r['decision_trace']['previous_editions']}
        kept = {(v, vid, eh.exact(eh.wording(run))) for v in book['editions'] if eh.key(v) < eh.key('0.4.72') for vid, runs in book['verses'].items() for run in runs if eh.covers(run, v)}
        self.assertEqual(len(told), 16750); self.assertTrue(told == kept, 'data/edition-history.json and v0.4.72 differ')


if __name__ == '__main__': unittest.main()
