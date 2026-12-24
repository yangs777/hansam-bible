"""Adopt a new current edition while preserving the superseded verse dataset.

config.json is written last and decides which edition is current. After an interruption repeat the same command: it keeps
the stored edition, does the other steps again from the published one, and until then tools/build.py refuses to build.
"""
import argparse, copy, json, pathlib, re
from datetime import timedelta, timezone
import edition_history
import edition_store
import update_log
import editorial_text

R = pathlib.Path(__file__).resolve().parents[1]
# 2026-12-12 owner: focus on Korean and English; new Spanish translation is paused.
# Existing Spanish text is kept. A decision may omit 'es'; adopt fills this marker instead.
ES_PAUSED = 'Traducción al español en pausa: por ahora se traducen primero el coreano y el inglés. Consulte la versión en inglés.'
def fill_paused_spanish(d):
    if not str(d['translations'].get('es','')).strip():
        d['translations']['es'] = ES_PAUSED; d['es_paused'] = True
    for note in d.get('footnotes',[]):
        if not str(note.get('es','')).strip(): note['es'] = ES_PAUSED
def read(path): return json.loads(path.read_text(encoding='utf-8'))
def save(path, value): update_log.replace_file(path,(json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))

def adopt(decision_file, version):
    if not re.fullmatch(r'\d+\.\d+\.\d+', version): raise ValueError('Use a numeric edition version')
    config = read(R/'config.json'); editorial = read(R/'data/editorial.json')
    decisions = read(pathlib.Path(decision_file)); old_version = config['version']
    if version == old_version: raise ValueError(f'v{version} is adopted already; go on with tools/edition_archive.py and tools/build.py. For other contents use a NEW version; never overwrite an edition in place')
    if tuple(map(int,version.split('.'))) < tuple(map(int,old_version.split('.'))): raise ValueError('Version must increase')
    if (R/f'data/releases/v{version}.json').exists(): raise ValueError('Version already archived: config.json is older than data/releases; restore config.json and data/ from Git')
    if decisions['version'] != version: raise ValueError('Decision version mismatch')
    selected = {d['id']: d for d in decisions['verses']}
    if len(selected)!=len(decisions['verses']): raise ValueError('Duplicate verse decisions')
    current = read(R/'dist/data/hansam-bible.json'); published = R/f'dist/data/releases/v{old_version}.json'
    if current['metadata']['version'] != old_version or not published.exists(): raise ValueError('Build the current version before archiving it')
    held = {v.get('selection_version', old_version) for p in editorial['passages'] for v in p['verses']}
    if len(held) == 1 and edition_history.key(*held) > edition_history.key(old_version):
        # An interrupted run replaced editorial.json but not config.json: go back to the published verses and texts.
        texts = {r['id']: r['translations'] for r in current['records']}
        for p in editorial['passages']: p['verses'] = [{**v,**texts[v['id']]} for v in p['verses'] if v['id'] in texts]
        editorial['passages'] = [p for p in editorial['passages'] if p['verses']]
    previous_verses = [v for p in editorial['passages'] for v in p['verses']]
    additions=decisions.get('new_passages',[])
    proposed_passages=additions+copy.deepcopy(editorial['passages'])
    updated=set()
    for update in decisions.get('passage_updates',[]):
        if set(update)-{'id','verses','reference','title','subtitle','intro','notes','glosses'}:
            raise ValueError('Unsupported passage update field; IDs and URLs must remain stable')
        matches=[p for p in proposed_passages if p['id']==update['id']]
        if len(matches)!=1 or update['id'] in updated:
            raise ValueError('Passage update must target one existing passage exactly once')
        updated.add(update['id']); passage=matches[0]
        passage['verses'].extend(update.get('verses',[]))
        # A held verse can be adopted before or after its neighbours; keep the reading order by verse number.
        if all(isinstance(v.get('number'),int) for v in passage['verses']):
            passage['verses'].sort(key=lambda v:v['number'])
        passage.update({k:v for k,v in update.items() if k not in ('id','verses')})
    verses = [v for p in proposed_passages for v in p['verses']]
    for passage in proposed_passages:
        editorial_text.passage_prose(passage)
    if len({v['id'] for v in verses})!=len(verses): raise ValueError('Duplicate existing/new verse IDs')
    if len(selected) != len(verses) or set(selected) != {v['id'] for v in verses}:
        raise ValueError('Supply exactly one selection for every current verse; after an interrupted adoption repeat its command first')
    for d in selected.values():
        if d['version']!=version: raise ValueError('Per-verse version mismatch')
        fill_paused_spanish(d)
        if set(d['translations']) != {'ko','en','es'} or any(not x.strip() for x in d['translations'].values()):
            raise ValueError('A current best translation is required in every language')
        if not d.get('reason_ko') or not d.get('basis'): raise ValueError('Decision needs reason and basis')
        for note in d.get('footnotes',[]):
            if any(not str(note.get(k,'')).strip() for k in ('ko','en','es')):
                raise ValueError('A verse footnote needs the other reading and the reason in every language')
    by_id = {v['id']: v for v in previous_verses}
    if {r['id'] for r in current['records']} != set(by_id) or len(current['records']) != len(by_id):
        raise ValueError('Published dataset must contain every previous verse exactly once; restore data/editorial.json from Git, do not build')
    for record in current['records']:
        if record['translations'] != {k:by_id[record['id']][k] for k in ('ko','en','es')}:
            raise ValueError('Published dataset differs from current source; archive would be unreliable; restore data/editorial.json from Git, do not build')
    raw = published.read_bytes(); snapshot = json.loads(raw); history = edition_history.ledger()
    before = [v for v in history['editions'] if v != old_version]
    if before != [v for v in edition_store.versions() if v != old_version]:
        raise ValueError('data/edition-history.json does not list the editions in data/releases; run python tools/edition_history.py')
    old_form = any('previous_editions' in r['decision_trace'] for r in snapshot['records'])
    same = snapshot['records']==current['records'] or old_form and edition_history.compact_records(snapshot['records'],old_version,before)==current['records']
    if snapshot['version']!=old_version or not same: raise ValueError('Published version snapshot differs from current dataset; an interrupted build is finished by python tools/build.py')
    if old_version not in history['editions']: history = edition_history.extend(history, old_version, snapshot['records'])
    editorial['passages']=proposed_passages
    for p in editorial['passages']:
        for v in p['verses']:
            d = selected[v['id']]
            v.update(d['translations']); v['selection_status'] = 'current_best_provisional'
            v['selection_version'] = version; v['source_basis'] = d['basis']
            # The less likely reading is shown as a verse footnote; the decision record is its source.
            if d.get('footnotes'): v['footnotes'] = d['footnotes']
            else: v.pop('footnotes', None)
        if len(p['verses']) == 1:
            p['basis'] = selected[p['verses'][0]['id']]['basis']
    config['version'] = version
    entry=update_log.edition_entry(version,previous_verses,proposed_passages,decisions,R)
    config['date']=update_log.timestamp(entry['recorded_at']).astimezone(timezone(timedelta(hours=9))).date().isoformat()
    # An interrupted run may have announced an edition that never became current.
    log=update_log.read_log(R); known=[e for e in log['entries'] if edition_history.key(e.get('version',old_version))<=edition_history.key(old_version)]
    # Everything is computed and checked. From here on complete files replace old ones; config.json comes last.
    archive = R/f'data/releases/v{old_version}.json'
    if not archive.exists():
        if old_form: update_log.replace_file(archive, raw)
        else: edition_store.write_changes(old_version, raw)
    if edition_store.load_bytes(old_version) != raw: raise ValueError('Archived edition is immutable; it differs from the published snapshot; restore the changed file from Git')
    edition_history.save(history)
    citation=R/'CITATION.cff'
    if citation.exists():
        update_log.replace_file(citation,re.sub(r'^version: .+$','version: '+version,citation.read_text(encoding='utf-8'),flags=re.M).encode('utf-8'))
    package=R/'package.json'
    if package.exists():
        metadata=read(package); metadata['version']=version; save(package,metadata)
    save(R/'data/decisions.json', {k:v for k,v in decisions.items() if k not in ('new_passages','passage_updates')})
    if known!=log['entries']: save(R/'data/updates.json',{**log,'entries':known})
    update_log.append_entry(R,entry)
    save(R/'data/editorial.json',editorial); save(R/'config.json',config)
    print(json.dumps({'previous':old_version,'current':version,'archived':str(archive),'selected_verses':len(verses)}))

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('decisions'); parser.add_argument('--version',required=True)
    args=parser.parse_args(); adopt(args.decisions,args.version)
    # Move the superseded edition to the GitHub archive. Until that succeeds the site keeps it in full.
    try:
        import edition_archive; edition_archive.archive()
    except Exception as exc: print(f'Edition archive not updated ({exc!r}); run python tools/edition_archive.py before building; if it fails again, go on, the site keeps that edition in full')
