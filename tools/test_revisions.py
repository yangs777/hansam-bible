"""Exercise adoption against isolated copies; never change the real edition."""
import contextlib, copy, hashlib, io, itertools, json, os, pathlib, tempfile, unittest
from datetime import datetime, timezone
from unittest.mock import patch
import adopt, edition_history, edition_store, review_layers, update_log

REAL=adopt.R
class Sandbox(unittest.TestCase):
    """A project in a temp folder; every module looks there for its files."""
    def setUp(self):
        (REAL/'private').mkdir(exist_ok=True)
        temp=tempfile.TemporaryDirectory(prefix='revision-test-',dir=REAL/'private'); self.addCleanup(temp.cleanup)
        self.root=pathlib.Path(temp.name); self.path=self.root/'next.json'
        for module in (adopt,edition_history,edition_store,review_layers):self.use(patch.object(module,'R',self.root))
        self.use(patch('os.fsync'))  # only a power cut would need it
        self.notices=io.StringIO(); self.use(patch('sys.stderr',self.notices))  # there edition_store says why it stored a full copy
    def use(self,patcher): patcher.start(); self.addCleanup(patcher.stop)

class RevisionTests(Sandbox):
    @classmethod
    def setUpClass(cls):
        """The newest and the oldest real passage: small copies, and one of the two was in every edition."""
        cls.version=adopt.read(REAL/'config.json')['version']; cls.snapshot=f'dist/data/releases/v{cls.version}.json'
        editorial=adopt.read(REAL/'data/editorial.json'); editorial['passages']=[editorial['passages'][0],editorial['passages'][-1]]
        ids={v['id'] for p in editorial['passages'] for v in p['verses']}
        cls.files={'config.json':(REAL/'config.json').read_bytes(),'data/editorial.json':edition_history.encode(editorial)}
        for name,part in (('data/decisions.json','verses'),('dist/data/hansam-bible.json','records'),(cls.snapshot,'records')):
            data=adopt.read(REAL/name); data[part]=[x for x in data[part] if x['id'] in ids]; cls.files[name]=edition_history.encode(data)
    def setUp(self):
        super().setUp()
        for name,raw in self.files.items():update_log.replace_file(self.root/name,raw)
        edition_history.save(edition_history.build([]))
        self.decisions=adopt.read(self.root/'data/decisions.json')
        parts=list(map(int,self.version.split('.'))); parts[-1]+=1
        self.next_version='.'.join(map(str,parts))
    def assert_archived(self):
        self.assertTrue(edition_store.load_bytes(self.version)==self.files[self.snapshot],'The stored edition is not the published one')
        self.assertEqual([self.version],edition_history.ledger()['editions'])
    def next_decisions(self):
        self.decisions['version']=self.next_version
        for d in self.decisions['verses']:d['version']=self.next_version
        self.decisions['verses'][0]['translations']['ko']='검증용 새 채택문'
        adopt.save(self.path,self.decisions)
    def test_current_version_cannot_be_overwritten(self):
        before=(self.root/'config.json').read_bytes()
        with self.assertRaisesRegex(ValueError,'NEW version'):
            adopt.adopt(self.root/'data/decisions.json',self.version)
        self.assertEqual(before,(self.root/'config.json').read_bytes())
    def test_new_selection_preserves_previous_text(self):
        previous=adopt.read(self.root/'dist/data/hansam-bible.json')['records']
        self.next_decisions()
        with contextlib.redirect_stdout(io.StringIO()):adopt.adopt(self.path,self.next_version)
        self.assert_archived(); archive=edition_store.load(self.version)
        self.assertEqual([r['translations'] for r in previous],[r['translations'] for r in archive['records']])
        target_id=self.decisions['verses'][0]['id']
        selected=next(v for p in adopt.read(self.root/'data/editorial.json')['passages'] for v in p['verses'] if v['id']==target_id)
        self.assertEqual('검증용 새 채택문',selected['ko'])
        old=next(v for v in archive['records'] if v['id']==target_id)
        self.assertNotEqual(selected['ko'],old['translations']['ko'])
        log=adopt.read(self.root/'data/updates.json')['entries']
        self.assertEqual(log[0]['version'],self.next_version)
        self.assertEqual(log[0]['revised_ids'],[target_id])
        self.assertEqual(log[0]['time_basis'],'edition_adopted_at')
        self.assertEqual(log[0]['total_verses'],len(previous))
    def test_existing_archive_cannot_be_changed(self):
        self.next_decisions(); path=self.root/f'data/releases/v{self.version}.json'
        old=adopt.read(self.root/self.snapshot); old['records'][0]['translations']['ko']='tampered'
        adopt.save(path,old); digest=hashlib.sha256(path.read_bytes()).digest()
        with self.assertRaisesRegex(ValueError,'immutable'):adopt.adopt(self.path,self.next_version)
        self.assertEqual(digest,hashlib.sha256(path.read_bytes()).digest())
        self.assertEqual(self.version,adopt.read(self.root/'config.json')['version'])
    def test_new_passage_preserves_entire_previous_collection(self):
        self.next_decisions()
        passage=copy.deepcopy(adopt.read(self.root/'data/editorial.json')['passages'][0])
        passage['id']='TEST.NEW';passage['slug']='test-new';passage['verses']=passage['verses'][:1]
        passage['verses'][0]['id']='TEST.NEW.001'
        decision=copy.deepcopy(self.decisions['verses'][0]);decision['id']='TEST.NEW.001'
        self.decisions['new_passages']=[passage];self.decisions['verses'].append(decision);adopt.save(self.path,self.decisions)
        with contextlib.redirect_stdout(io.StringIO()):adopt.adopt(self.path,self.next_version)
        self.assert_archived()

        log=adopt.read(self.root/'data/updates.json')['entries']
        self.assertEqual(log[0]['added_references'],[passage['verses'][0]['source']])
        self.assertEqual('TEST.NEW.001',adopt.read(self.root/'data/editorial.json')['passages'][0]['verses'][0]['id'])

    def test_extend_passage_preserves_url_and_previous_collection(self):
        self.next_decisions()
        passage=adopt.read(self.root/'data/editorial.json')['passages'][0]
        verse=copy.deepcopy(passage['verses'][-1]);verse['id']='TEST.APPEND.001'
        decision=copy.deepcopy(self.decisions['verses'][0]);decision['id']=verse['id']
        self.decisions['verses'].append(decision)
        self.decisions['passage_updates']=[{'id':passage['id'],'verses':[verse]}]
        adopt.save(self.path,self.decisions)
        with contextlib.redirect_stdout(io.StringIO()):adopt.adopt(self.path,self.next_version)
        current=adopt.read(self.root/'data/editorial.json')['passages'][0]
        self.assertEqual(passage['slug'],current['slug'])
        self.assertEqual([v['id'] for v in passage['verses']]+[verse['id']],[v['id'] for v in current['verses']])
        self.assert_archived()

    def test_extension_after_a_gap_keeps_verse_number_order(self):
        self.next_decisions()
        passage=adopt.read(self.root/'data/editorial.json')['passages'][0]
        last=passage['verses'][-1]
        later=copy.deepcopy(last);later['id']='TEST.GAP.LATER';later['number']=last['number']+2
        earlier=copy.deepcopy(last);earlier['id']='TEST.GAP.EARLIER';earlier['number']=last['number']+1
        for verse in (later,earlier):
            decision=copy.deepcopy(self.decisions['verses'][0]);decision['id']=verse['id']
            self.decisions['verses'].append(decision)
        self.decisions['passage_updates']=[{'id':passage['id'],'verses':[later,earlier]}]
        adopt.save(self.path,self.decisions)
        with contextlib.redirect_stdout(io.StringIO()):adopt.adopt(self.path,self.next_version)
        current=adopt.read(self.root/'data/editorial.json')['passages'][0]
        self.assertEqual([v['id'] for v in passage['verses']]+['TEST.GAP.EARLIER','TEST.GAP.LATER'],[v['id'] for v in current['verses']])

    def test_verse_footnote_follows_the_decision_and_needs_every_language(self):
        self.next_decisions()
        target=self.decisions['verses'][0]
        note={'kind':'alternative_reading','ko':'다른 읽기: 검증용. 사유 포함.','en':'Other reading: test, with reason.','es':'Otra lectura: prueba, con motivo.'}
        target['footnotes']=[{k:v for k,v in note.items() if k!='en'}];adopt.save(self.path,self.decisions)
        with self.assertRaisesRegex(ValueError,'footnote'):adopt.adopt(self.path,self.next_version)
        self.assertEqual(self.version,adopt.read(self.root/'config.json')['version'])
        target['footnotes']=[note];adopt.save(self.path,self.decisions)
        with contextlib.redirect_stdout(io.StringIO()):adopt.adopt(self.path,self.next_version)
        verses=[v for p in adopt.read(self.root/'data/editorial.json')['passages'] for v in p['verses']]
        self.assertEqual([note],next(v for v in verses if v['id']==target['id'])['footnotes'])
        self.assertEqual([note],adopt.read(self.root/'data/decisions.json')['verses'][0]['footnotes'])

    def test_spanish_may_be_omitted_while_paused(self):
        # 2026-12-12 owner: Korean and English first; a missing Spanish text gets the paused marker.
        self.next_decisions()
        target=self.decisions['verses'][0]
        del target['translations']['es']
        target['footnotes']=[{'kind':'alternative_reading','ko':'다른 읽기: 검증용. 사유 포함.','en':'Other reading: test, with reason.'}]
        adopt.save(self.path,self.decisions)
        with contextlib.redirect_stdout(io.StringIO()):adopt.adopt(self.path,self.next_version)
        verse=next(v for p in adopt.read(self.root/'data/editorial.json')['passages'] for v in p['verses'] if v['id']==target['id'])
        self.assertEqual(adopt.ES_PAUSED,verse['es'])
        self.assertEqual(adopt.ES_PAUSED,verse['footnotes'][0]['es'])

    def test_extension_cannot_replace_existing_ids_or_urls(self):
        self.next_decisions()
        passage=adopt.read(self.root/'data/editorial.json')['passages'][0]
        for update,error in [({'id':passage['id'],'slug':'changed'},'stable'),
                             ({'id':passage['id'],'verses':[passage['verses'][0]]},'Duplicate')]:
            self.decisions['passage_updates']=[update];adopt.save(self.path,self.decisions)
            with self.assertRaisesRegex(ValueError,error):adopt.adopt(self.path,self.next_version)
        self.assertEqual(self.version,adopt.read(self.root/'config.json')['version'])

BASIS='검증용 근거. '*60
def passage(name,*numbers):
    return {'id':name,'slug':name.lower(),'reference':name+' 1','title':{'ko':name},'basis':BASIS,'decision':'검증용 판정','verses':[
        {'id':f'{name}.{n:03}','source':f'{name}.1.{n}','number':n,'ko':f'{n}절 번역','en':f'Verse {n}','es':f'Versículo {n}'} for n in numbers]}

class SequenceTests(Sandbox):
    """Adoption after adoption in an invented project, from old-form editions (up to v0.4.72) to compact ones."""
    EDITIONS={'0.4.71':{'texts':{'A.002':'2절 새 번역'}},
              '0.4.72':{'new_passages':[passage('C',1)]},
              '0.4.73':{'passage_updates':[{'id':'A','title':{'ko':'A 확장'},'verses':passage('A',4)['verses']}]},
              '0.4.74':{'new_passages':[passage('D',1,2)],'texts':{'A.002':'2절 번역'}},
              '0.4.75':{'texts':{'D.001':'1절 새 번역'}}}
    def setUp(self):
        super().setUp(); self.now=datetime(2026,12,24,tzinfo=timezone.utc); entry=update_log.edition_entry
        self.use(patch.object(update_log,'edition_entry',lambda *a:entry(*a,now=self.now)))
        (self.root/'CITATION.cff').write_text('title: Test\nversion: 0.4.9\n',encoding='utf-8',newline='\n')
        adopt.save(self.root/'package.json',{'version':'0.4.9'}); adopt.save(self.root/'config.json',{'version':'0.4.9','title':'Test'})
        passages=[passage('A',1,2,3),passage('B',1)]; adopt.save(self.root/'data/editorial.json',{'passages':passages})
        adopt.save(self.root/'data/decisions.json',{'verses':[]}); self.decide('0.4.9',new_passages=passages); os.replace(self.path,self.root/'data/decisions.json')
        edition_history.save(edition_history.build([])); self.build()
    def decide(self,version,texts={},**passages):
        """The decision file: every verse as it is now, except the given texts and the verses of new_passages and passage_updates."""
        verses=adopt.read(self.root/'data/decisions.json')['verses']
        verses+=[{'id':v['id'],'translations':{k:v[k] for k in ('ko','en','es')},'basis':BASIS,'reason_ko':'검증용 사유'} for part in passages.values() for p in part for v in p['verses']]
        for d in verses:d['version']=version; d['translations']['ko']=texts.get(d['id'],d['translations']['ko'])
        adopt.save(self.path,{'version':version,'verses':verses,**passages})
    def adopt(self,version):
        with contextlib.redirect_stdout(io.StringIO()) as out:adopt.adopt(self.path,version)
        return json.loads(out.getvalue())
    def build(self):
        """The two files of tools/build.py that an adoption reads. review_layers.load is the real check that stops a build."""
        config=adopt.read(self.root/'config.json'); version=config['version']; traces=review_layers.load(version)['records']
        records=[{'id':v['id'],'version':version,'passage':p['reference'],**review_layers.content(p,v),
                  'citations':{k:f'{p["reference"]} ({k}), v{version}' for k in ('ko','en','es')},'decision_trace':traces[v['id']]}
                 for p in adopt.read(self.root/'data/editorial.json')['passages'] for v in p['verses']]
        old=edition_history.key(version)<edition_history.key(edition_history.COMPACT_SINCE)
        adopt.save(self.root/'dist/data/hansam-bible.json',{'metadata':{'version':version},'records':records})
        adopt.save(self.published(version),{'version':version,'title':config['title'],'state':'current','metadata':{'version':version},
                                            'records':edition_history.expand_records(records,edition_store.versions()) if old else records})
    def published(self,version): return self.root/f'dist/data/releases/v{version}.json'
    def go(self,*versions):
        for version in versions:self.decide(version,**self.EDITIONS[version]); self.adopt(version); self.build()
    def files(self): return {p.relative_to(self.root).as_posix():p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
    def restore(self,files):
        now=self.files()
        for name in now.keys()-files.keys():(self.root/name).unlink()
        for name,raw in files.items():
            if now.get(name)!=raw:(self.root/name).write_bytes(raw)
    def assert_files(self,expected):
        now=self.files(); self.assertEqual([],[name for name in sorted({*now,*expected}) if now.get(name)!=expected.get(name)])
    def dies(self,version,write,done):
        """Adopt, but the process dies at this file replacement, just before or just after it, and cleans nothing up."""
        count=itertools.count(1); replace=os.replace
        def deadly(a,b):
            last=next(count)==write
            if done or not last:replace(a,b)
            if last:raise KeyboardInterrupt
        with patch('os.replace',deadly),patch('pathlib.Path.unlink'):
            try:self.adopt(version)
            except KeyboardInterrupt:return True
        return False

    def test_superseded_editions_come_back_and_the_ledger_equals_a_rebuild(self):
        published={}; old='0.4.9'
        for version,edition in self.EDITIONS.items():
            published[old]=self.published(old).read_bytes(); self.decide(version,**edition); stored=self.root/f'data/releases/v{old}.json'
            self.assertEqual({'previous':old,'current':version,'archived':str(stored),'selected_verses':len(adopt.read(self.path)['verses'])},self.adopt(version))
            if old=='0.4.74':self.assertEqual(edition_store.FORMAT,adopt.read(stored)['format'])
            else:self.assertEqual(published[old],stored.read_bytes())  # also v0.4.73, the first compact one: the change-only files stand on it
            self.assertEqual(published,{v:edition_store.load_bytes(v) for v in edition_store.versions()})
            self.assertEqual(edition_history.build(edition_history.superseded()),edition_history.ledger()); self.build(); old=version
        self.assertEqual([],edition_history.check()); self.assertEqual(1,edition_store.check())
        self.assertRegex(self.notices.getvalue(),r'\Av0\.4\.73: stored as a full copy: .+\n\Z')
        self.assertEqual([*self.EDITIONS][::-1],[e['version'] for e in adopt.read(self.root/'data/updates.json')['entries']])
        self.assertEqual('title: Test\nversion: 0.4.75\n',(self.root/'CITATION.cff').read_text(encoding='utf-8')); self.assertEqual('0.4.75',adopt.read(self.root/'package.json')['version'])

    def test_a_run_that_dies_at_any_write_is_finished_by_the_same_command(self):
        first,second=self.now,self.now.replace(day=25)
        for ready,old,version in ((('0.4.71','0.4.72'),'0.4.72','0.4.73'),(('0.4.73',),'0.4.73','0.4.74'),(('0.4.74',),'0.4.74','0.4.75')):
            self.now=first; self.go(*ready); self.decide(version,**self.EDITIONS[version]); before=self.files(); complete={}
            for moment in (first,second):self.now=moment; self.adopt(version); complete[moment]=self.files(); self.restore(before)
            self.assertEqual(old=='0.4.74',edition_store.is_changes(json.loads(complete[first][f'data/releases/v{old}.json'])))
            for write,done in ((n,d) for n in itertools.count(1) for d in (False,True)):
                self.now=first
                if not self.dies(version,write,done):break
                adopted=adopt.read(self.root/'config.json')['version']==version
                with self.subTest(superseded=old,write=write,done=done):
                    if (self.root/f'data/releases/v{old}.json').exists() and not adopted:
                        with self.assertRaisesRegex(ValueError,r'edition_history\.py|cannot be the past'):self.build()
                    self.now=second
                    if adopted:
                        with self.assertRaisesRegex(ValueError,'adopted already'):self.adopt(version)
                    else:self.adopt(version)
                    self.assert_files(complete[first if adopted else second])
                self.restore(before)
            self.assertEqual(9,write); self.restore(before)  # eight files, and none is written in another way

    def test_another_batch_cannot_follow_an_interrupted_one(self):
        self.go('0.4.71','0.4.72'); self.decide('0.4.73',**self.EDITIONS['0.4.73']); self.assertTrue(self.dies('0.4.73',8,False))
        self.path.write_bytes((self.root/'data/decisions.json').read_bytes()); before=self.files()  # made from the half-finished state
        with self.assertRaisesRegex(ValueError,'interrupted adoption'):self.adopt('0.4.73')
        self.assert_files(before)

    def test_a_snapshot_that_is_not_the_current_dataset_is_refused(self):
        for ready,following in ((('0.4.71','0.4.72'),'0.4.73'),(('0.4.73','0.4.74'),'0.4.75')):
            self.go(*ready); path=self.published(ready[-1]); good=path.read_bytes()
            for change in (lambda s:s['records'][0]['translations'].update(ko='다른 번역'),lambda s:s['records'].pop(),
                           lambda s:s['records'][0]['decision_trace'].popitem(),lambda s:s.update(version='0.4.10')):
                self.decide(following,**self.EDITIONS[following]); snapshot=json.loads(good); change(snapshot); adopt.save(path,snapshot); before=self.files()
                with self.subTest(superseded=ready[-1]),self.assertRaisesRegex(ValueError,'snapshot differs'):self.adopt(following)
                self.assert_files(before)
            path.write_bytes(good)

    def test_an_altered_change_only_file_stops_the_repeated_run(self):
        self.go('0.4.71','0.4.72','0.4.73','0.4.74'); self.decide('0.4.75',**self.EDITIONS['0.4.75']); self.assertTrue(self.dies('0.4.75',1,True))
        path=self.root/'data/releases/v0.4.74.json'; path.write_bytes(path.read_bytes().replace('2절 번역'.encode(),'2절 오역'.encode()))
        os.utime(path,(1,1)); before=self.files()  # another time: edition_store remembers files by time and size
        with self.assertRaisesRegex(ValueError,r'v0\.4\.74\.json is damaged: it was altered'):self.adopt('0.4.75')
        self.assert_files(before)

    def test_damaged_input_is_noticed_before_the_first_write(self):
        self.go('0.4.71','0.4.72'); self.decide('0.4.73',**self.EDITIONS['0.4.73']); good=self.files()
        for name,raw in (('data/model-reviews/v0.4.73/test.round1.json',b'{}'),('data/updates.json',b'{"entries":['),('data/updates.json',b'{"entries":[{"version":"next"}]}')):
            (self.root/name).parent.mkdir(parents=True,exist_ok=True); (self.root/name).write_bytes(raw); before=self.files()
            with self.subTest(raw),self.assertRaises((KeyError,ValueError)):self.adopt('0.4.73')
            self.assert_files(before); self.restore(good)

    def test_two_adoptions_need_a_build_between_them(self):
        self.go('0.4.71','0.4.72','0.4.73'); self.decide('0.4.74',**self.EDITIONS['0.4.74']); self.adopt('0.4.74')
        self.decide('0.4.75',**self.EDITIONS['0.4.75']); before=self.files()
        with self.assertRaisesRegex(ValueError,'Build the current version'):self.adopt('0.4.75')
        self.assert_files(before)

    def test_a_ledger_that_does_not_fit_the_editions_is_refused(self):
        self.go('0.4.71','0.4.72'); self.decide('0.4.73',**self.EDITIONS['0.4.73'])
        edition_history.save(edition_history.build([*edition_history.superseded()][:-1])); before=self.files()
        with self.assertRaisesRegex(ValueError,r'run python tools/edition_history\.py'):self.adopt('0.4.73')
        self.assert_files(before)
        with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(0,edition_history.main([]))
        self.adopt('0.4.73')

if __name__=='__main__':unittest.main()
