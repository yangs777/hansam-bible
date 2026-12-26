"""Publication checks for provenance survival, Hebrew integrity and usable static routes."""
import hashlib, json, pathlib, re, urllib.parse, xml.etree.ElementTree as ET
import edition_archive, edition_history, edition_store, review_layers
from html.parser import HTMLParser
from html import escape as html_escape
R=pathlib.Path(__file__).resolve().parents[1]; D=R/'dist'
C=json.loads((R/'config.json').read_text(encoding='utf-8'))
H=json.loads((R/'data/hebrew.json').read_text(encoding='utf-8'))
E=json.loads((R/'data/editorial.json').read_text(encoding='utf-8'))['passages']
records=[json.loads(s) for s in (D/'data/hansam-bible.jsonl').read_text(encoding='utf-8').splitlines()]
expected_count=sum(len(p['verses']) for p in E)
assert len(records)==expected_count and len({r['id'] for r in records})==expected_count
assert json.loads((D/'data/hansam-bible.json').read_text(encoding='utf-8'))['records']==records
editions=edition_store.versions(); place={v:n for n,v in enumerate(editions+[C['version']])}
ledger=edition_history.ledger(); stale='data/edition-history.json does not fit data/releases. '+edition_history.REPAIR
assert ledger['editions']==editions,stale
# The newest superseded edition tells its whole past, so the ledger must hold exactly that for every verse still present.
told={}
for r in edition_history.compact_records(edition_store.load(editions[-1])['records'],editions[-1],editions[:-1]):
    past=r['decision_trace']['edition_history']; told[r['id']]=[*past['earlier_wordings'],edition_history.run({'from':past['wording_since']},r)]
assert {vid:runs for vid,runs in ledger['verses'].items() if 'to' not in runs[-1]}==told,stale
# An independent list: without it an edition missing in both data/releases and the ledger would be gone unnoticed.
assert sorted(e['version'] for e in json.loads((R/'data/updates.json').read_text(encoding='utf-8'))['entries'] if e['kind']=='edition')==sorted(place), \
    'data/updates.json and data/releases do not have the same editions: restore what is missing from Git; in the Pages job the commit lacks it, commit it'
archived=json.loads((R/'data/releases/v0.1.0.json').read_text(encoding='utf-8'))
for r in records:
    assert r['project_author']=='Hansam Yang' and r['translation_status']=='draft'
    assert r['human_specialist_review']=='pending'
    assert r['hebrew_layer']==H[r['reference']]
    assert r['rights']['hebrew_text']['status']=='public-domain'
    assert r['rights']['morphology']['credit']=='Open Scriptures Hebrew Bible'
    assert 'CC BY 4.0' in r['hebrew_layer']['rights']['lemma_and_morphology']
    assert r['hebrew_layer']['source_attribution'].startswith('Original work of the Open Scriptures')
    trace=r['decision_trace']; selection=trace['selection']
    assert r['selection_status']==selection['selection_status']=='current_best_provisional'
    assert selection['translations']==r['translations'] and selection['version']==C['version']
    assert r['title']=='원문성경 · Original Bible'
    models={p['model'] for p in trace['model_proposals']}
    gemini=review_layers.require_cross_review(trace)
    for model in gemini:
        assert r['model_provenance'][model]['requested_model_id']==model
    if r['id'].startswith('HYB.GEN.001.'):
        assert trace['model_final_opinions']['gemini-3.8-flash-medium']['stage']=='gemini.round3'
        if int(r['id'][-3:]) in (1,2,3,6,26,27,28):
            assert 'claude-opus-4-6-thinking' in {p['model'] for p in trace['model_proposals']}
    if r['id'].startswith('HYB.GEN.002.') and int(r['id'][-3:]) in (2,3,4,6,7,8,12,14,15,17,18,19,21,22,24):
        assert 'claude-opus-5-5' in models
    if r['id'].startswith('HYB.GEN.003.') and int(r['id'][-3:]) in (1,4,5,6,8,10,12,14,15,16,17,19,22,24):
        assert 'claude-opus-5-5' in models
    if r['reference'] in ('Gen.4.1','Gen.4.3','Gen.4.4','Gen.4.5'):
        assert 'claude-opus-5-5' in models
    if r['reference']=='Gen.2.18':
        note=next(n for n in r['hebrew_layer']['source_notes'] if n['type']=='reviewed_upstream_form_comment')
        assert hashlib.sha256(note['text'].encode()).hexdigest()=='acf2c7fbd7b2f4e011464e699bd884c0d660fe3f979c44c5be9da7287353bfc3'
        assert 'אֶֽעֱשֶׂהּ' in r['hebrew_layer']['hebrew']
    # Each earlier wording once: runs of known editions in their order, the present wording last. A verse may have been absent in between.
    past=trace['edition_history']; runs=[*past['earlier_wordings'],{'from':past['wording_since'],'to':C['version']}]; after=0
    assert 'previous_editions' not in trace and past==edition_history.for_verse(ledger,r['id'],*edition_history.wording(r),C['version']),f'{r["id"]}: dist was built with another history; run python tools/build.py again'
    assert runs[0]['from']==past['first_edition'] and (past['first_edition']=='0.1.0')==(r['id'] in {v['id'] for v in archived['records']}),r['id']
    for w in runs:
        assert after<=place[w['from']]<=place[w['to']],f'{r["id"]}: overlap or wrong order at v{w["from"]}'
        after=place[w['to']]+1
    for lang in ('ko','en','es'):
        assert r['translations'][lang] and 'Hansam Yang' in r['citations'][lang]
        assert r['version'] in r['citations'][lang] and r['canonical_urls'][lang].startswith(C['origin'])
for p in E:
    for v in p['verses']: assert v['review_status']=='human_specialist_pending'
site_bytes=edition_archive.verify(D,C['version'])
for v in editions[-2:]: assert (D/f'data/releases/v{v}.json').read_bytes()==edition_store.load_bytes(v),f'v{v}: the site copy differs from the edition'
edition_store.check(3)
assert len(archived['records'])==10 and all(v['version']=='0.1.0' for v in archived['records'])
assert 'sons of Israel' in archived['records'][-1]['translations']['en']
assert 'sons of God' in records[-1]['translations']['en']
assert 'editorial reconstruction' in records[-1]['basis'].lower()
assert 'sons of Israel' in records[-1]['decision_trace']['selection']['mt_display_translation']['en']
old_form=edition_history.key(C['version'])<edition_history.key(edition_history.COMPACT_SINCE)
assert json.loads((D/f'data/releases/v{C["version"]}.json').read_text(encoding='utf-8'))['records']==(edition_history.expand_records(records,editions) if old_form else records)
deut=next(p for p in E if p['slug']=='deuteronomy-32-8')
assert deut['variant']['not_a_complete_verse'] is True
assert deut['variant']['en']=='sons of God' and len(deut['readings'])==3
# Compare imported tokens to pinned XML when the local preparation cache is available.
checked_tokens=0
for f in (R/'private/upstream_cache').glob('*.xml'):
    raw=f.read_bytes(); root=ET.fromstring(raw)
    for v in root.findall('.//{http://www.bibletechnologies.net/2003/OSIS/namespace}verse'):
        ref=v.get('osisID')
        if ref not in H:continue
        assert hashlib.sha256(raw).hexdigest()==H[ref]['source_file_sha256']
        words=[w for w in v if w.tag.endswith('}w')]
        assert len(words)==len(H[ref]['tokens'])
        for original,saved in zip(words,H[ref]['tokens']):
            assert ''.join(original.itertext()).replace('/','')==saved['hebrew']
            assert original.get('morph')==saved['morph']
            checked_tokens+=1
class Parse(HTMLParser):
    def __init__(self):super().__init__();self.links=[];self.canon=[];self.ids=set();self.jsons=[];self.injson=False;self.js='';self.lang=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='html':self.lang=a.get('lang')
        if a.get('id'):assert a['id'] not in self.ids;self.ids.add(a['id'])
        if tag in ('a','link') and a.get('href'):self.links.append(a['href'])
        if tag=='script' and a.get('src'):self.links.append(a['src'])
        if tag=='link' and a.get('rel')=='canonical':self.canon.append(a['href'])
        if tag=='script' and a.get('type')=='application/ld+json':self.injson=True;self.js=''
    def handle_data(self,data):
        if self.injson:self.js+=data
    def handle_endtag(self,tag):
        if tag=='script' and self.injson:self.jsons.append(json.loads(self.js));self.injson=False
pages={}
for file in D.rglob('*.html'):
    parser=Parse();text=file.read_text(encoding='utf-8');parser.feed(text);pages[file.resolve()]=parser
    assert len(parser.canon)==1 and parser.canon[0].startswith(C['origin'])
    assert parser.lang in ('ko','en','es') and parser.jsons
    assert 'Hansam Yang' in text and any(s in text for s in ('draft','연구 초안','borrador')),str(file)
for file,p in pages.items():
    for link in p.links:
        u=urllib.parse.urlparse(link)
        if u.scheme or u.netloc:continue
        if not u.path:target=file
        else:target=(D/u.path.lstrip('/')).resolve() if u.path.startswith('/') else (file.parent/u.path).resolve()
        if target.is_dir():target=target/'index.html'
        assert target.exists(),f'Broken local URL: {file.name}: {link}'
        if u.fragment and target in pages:assert u.fragment in pages[target].ids,f'Missing anchor {link}'
for line in (D/'data/checksums.sha256').read_text().splitlines():
    digest,name=line.split('  ',1); assert hashlib.sha256((D/name).read_bytes()).hexdigest()==digest
records_by_id={r['id']:r for r in records}
for lang in ('ko','en','es'):
    for p in E:
        f=D/lang/p['slug']/'index.html';assert f.resolve() in pages
        s=f.read_text(encoding='utf-8');assert s.count('class="verse"')==len(p['verses'])
        assert s.count('class="model-review"')==len(p['verses'])
        for v in p['verses']:
            for i,note in enumerate(v.get('footnotes',[]),1):
                assert f'id="fn-v{v["number"]}-{i}"' in s and f'href="#fn-v{v["number"]}-{i}"' in s
                # 2026-12-13: sentences shared by 3+ footnotes are shown once in the common-caveats box.
                shown=[x.strip() for x in re.split(r'(?<=[.!?。])\s+',note[lang]) if x.strip()]
                assert all(html_escape(x) in s for x in shown),f'footnote text missing: {v["id"]} {lang}'
        assert s.count('class="verse-footnote"')==sum(len(v.get('footnotes',[])) for v in p['verses'])
        assert 'ORIGINAL BIBLE' in s
        # The data gate above verifies both independent families, actual final opinions and provenance.
        # The reader must display the identities actually recorded for every verse, including worker/session labels.
        for v in p['verses']:
            trace=records_by_id[v['id']]['decision_trace']
            review_layers.require_cross_review(trace)
            assert all(html_escape(proposal['model']) in s for proposal in trace['model_proposals']), \
                f'Recorded model identity missing from reader: {v["id"]} {lang}'
        assert any(x in s for x in ('review pending','검수 전','pendiente de revisión'))
        for k in ('ko','en','es'):assert f'hreflang="{k}"' in s
chapter_sources=json.loads((R/'data/chapter-sources.json').read_text(encoding='utf-8'))
source_pages={D/'sources'/'index.html'} | {D/'sources'/c['slug']/suffix for c in chapter_sources['chapters'] for suffix in ('index.html','photos/index.html')}
assert all(p.resolve() in pages for p in source_pages)
assert len(pages)==14+len(E)*3+len(json.loads((R/'data/genesis-guides.json').read_text(encoding='utf-8')))*3+len(source_pages)
for line in (D/'sources/checksums.sha256').read_text().splitlines():
    digest,name=line.split('  ',1); assert hashlib.sha256((D/name).read_bytes()).hexdigest()==digest
support_config=json.loads((R/'support.json').read_text(encoding='utf-8'))
for lang in ('ko','en','es'):
    support_html=(D/lang/'support/index.html').read_text(encoding='utf-8')
    assert all(f'hreflang="{key}"' in support_html for key in ('ko','en','es'))
    if lang=='ko':
        assert support_config['bank']['account'] in support_html
        assert support_config['bank']['holder'] in support_html
        if support_config['product']['url']:
            assert support_config['product']['url'] in pages[(D/lang/'support/index.html').resolve()].links
            assert 'support-pending' not in support_html
        assert support_html.count('class="support-card"')==2
        assert all(value not in support_html for value in ('USDT','TRC20',support_config['usdt']['address']))
    else:
        assert support_config['usdt']['address'] in support_html and 'TRON (TRC20)' in support_html
        assert support_config['usdt']['qr'] in support_html
        assert all(value not in support_html for value in (*support_config['bank'].values(),'coupang.com','쿠팡','메주자'))
ET.parse(D/'sitemap.xml')
ET.parse(D/'updates/feed.xml')
updates=json.loads((D/'updates/feed.json').read_text(encoding='utf-8'))
assert updates['current_version']==C['version'] and updates['total_verses']==expected_count
assert len({e['id'] for e in updates['entries']})==len(updates['entries'])
assert any(e.get('version')==C['version'] for e in updates['entries'])
assert all(not link['url'].startswith('/') for e in updates['entries'] for link in e.get('links',[]))
print(json.dumps({'result':'PASS','site_bytes':site_bytes,'html_pages':len(pages),'localized_passage_pages':len(E)*3,'verse_records':expected_count,'draft_translations':expected_count*3,'upstream_tokens_compared':checked_tokens,'checks':['per-record provenance and rights','draft and review states','shared-data export equality','source Hebrew codepoint preservation when cache exists','local links and anchors','JSON-LD parsing','canonical/hreflang','SHA-256 manifest','XML sitemap']},ensure_ascii=False,indent=2))
