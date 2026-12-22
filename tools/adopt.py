"""Adopt a new current edition while preserving the superseded verse dataset."""
import argparse, copy, json, pathlib, re
from datetime import timedelta, timezone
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
def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')

def adopt(decision_file, version):
    if not re.fullmatch(r'\d+\.\d+\.\d+', version): raise ValueError('Use a numeric edition version')
    config = read(R/'config.json'); editorial = read(R/'data/editorial.json')
    decisions = read(pathlib.Path(decision_file)); old_version = config['version']
    if version == old_version: raise ValueError('Use a NEW version; never overwrite an edition in place')
    if tuple(map(int,version.split('.'))) < tuple(map(int,old_version.split('.'))): raise ValueError('Version must increase')
    if (R/f'data/releases/v{version}.json').exists(): raise ValueError('Version already archived')
    if decisions['version'] != version: raise ValueError('Decision version mismatch')
    selected = {d['id']: d for d in decisions['verses']}
    if len(selected)!=len(decisions['verses']): raise ValueError('Duplicate verse decisions')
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
        raise ValueError('Supply exactly one selection for every current verse')
    for d in selected.values():
        if d['version']!=version: raise ValueError('Per-verse version mismatch')
        fill_paused_spanish(d)
        if set(d['translations']) != {'ko','en','es'} or any(not x.strip() for x in d['translations'].values()):
            raise ValueError('A current best translation is required in every language')
        if not d.get('reason_ko') or not d.get('basis'): raise ValueError('Decision needs reason and basis')
        for note in d.get('footnotes',[]):
            if any(not str(note.get(k,'')).strip() for k in ('ko','en','es')):
                raise ValueError('A verse footnote needs the other reading and the reason in every language')
    current = read(R/'dist/data/hansam-bible.json')
    if current['metadata']['version'] != old_version: raise ValueError('Build the current version before archiving it')
    by_id = {v['id']: v for v in previous_verses}
    if {r['id'] for r in current['records']} != set(by_id) or len(current['records']) != len(by_id):
        raise ValueError('Published dataset must contain every previous verse exactly once')
    for record in current['records']:
        if record['translations'] != {k:by_id[record['id']][k] for k in ('ko','en','es')}:
            raise ValueError('Published dataset differs from current source; archive would be unreliable')
    archive = R/f'data/releases/v{old_version}.json'
    if archive.exists():
        if read(archive)['records'] != current['records']: raise ValueError('Archived edition is immutable')
    else:
        published=R/f'dist/data/releases/v{old_version}.json'
        if published.exists():
            snapshot=read(published)
            if snapshot['version']!=old_version or snapshot['records']!=current['records']:
                raise ValueError('Published version snapshot differs from current dataset')
            archive.parent.mkdir(parents=True,exist_ok=True)
            archive.write_bytes(published.read_bytes())
        else:
            save(archive, {'version':old_version,'title':config['title'],'state':'superseded',**current})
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
    save(R/'data/editorial.json',editorial); save(R/'config.json',config)
    save(R/'data/decisions.json', {k:v for k,v in decisions.items() if k not in ('new_passages','passage_updates')})
    citation=R/'CITATION.cff'
    if citation.exists():
        citation.write_text(re.sub(r'^version: .+$','version: '+version,citation.read_text(encoding='utf-8'),flags=re.M),encoding='utf-8')
    package=R/'package.json'
    if package.exists():
        metadata=read(package); metadata['version']=version; save(package,metadata)
    update_log.append_entry(R,entry)
    print(json.dumps({'previous':old_version,'current':version,'archived':str(archive),'selected_verses':len(verses)}))

if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('decisions'); parser.add_argument('--version',required=True)
    args=parser.parse_args(); adopt(args.decisions,args.version)
    # Move the superseded edition to the GitHub archive. Until that succeeds the site keeps it in full.
    try:
        import edition_archive; edition_archive.archive()
    except Exception as exc: print(f'Edition archive not updated ({exc!r}); run python tools/edition_archive.py before publishing')
