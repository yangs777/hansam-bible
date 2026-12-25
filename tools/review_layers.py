"""Model proposals, editorial selections and edition history for humans and AI readers."""
import html, json, pathlib
import edition_history, edition_store
R=pathlib.Path(__file__).resolve().parents[1]
ES_PAUSED='Traducción al español en pausa: por ahora se traducen primero el coreano y el inglés. Consulte la versión en inglés.'
def read(p): return json.loads(p.read_text(encoding='utf-8'))

def require_cross_review(trace):
    """Preserve recorded identities while requiring both model families and final opinions."""
    proposals=trace['model_proposals']; models={p['model'] for p in proposals}
    descriptive={'GPT, current Codex editorial session','GPT, Garam PC Codex'}
    gpt=models & ({'gpt-6.1-sol'}|descriptive)
    gemini={m for m in models if m.startswith('gemini-')}
    assert gpt and gemini, 'Both independent GPT and Gemini proposals are required'
    assert gpt|gemini <= set(trace['model_final_opinions']), 'Actual final opinions are required for both models'
    for p in proposals:
        if p['model'] in descriptive:
            execution=p.get('execution',{})
            assert execution.get('provider') and execution.get('identity_basis'), 'A descriptive GPT identity needs execution provenance'
    return gemini
def esc(x): return html.escape(str(x),quote=True)
def proposal_translation(proposal,lang):
    translations=proposal['translations']
    return translations.get('es',ES_PAUSED) if lang=='es' else translations[lang]

def content(passage,verse):
    """The wording of a record: build.py publishes exactly what the edition history compares."""
    return {'translations':{k:verse[k] for k in ('ko','en','es')},'basis':passage['basis'],'decision':passage['decision']}

def load(version):
    def folders(ver,seen=()):
        if ver in seen:raise ValueError('Review inheritance cycle')
        folder=R/'data/model-reviews'/('v'+ver)
        manifest=read(folder/'manifest.json') if (folder/'manifest.json').exists() else {}
        return [f for parent in manifest.get('inherits',[]) for f in folders(parent,seen+(ver,))]+[folder]
    proposals={}; opinions={}; registry={}; opinion_history={}
    review_folders=folders(version)
    for p in [p for folder in review_folders for p in sorted(folder.glob('*.round1.json'))]:
        item=read(p); model=item['model']; registry[model]=item['execution']
        for v in item['verses']:
            proposals.setdefault(v['id'],[]).append({'model':model,'execution':item['execution'],**v})
        for v in item.get('opinions',[]):
            entry={'stage':p.stem,**v}; opinions.setdefault(v['id'],{})[model]=entry
            opinion_history.setdefault(v['id'],[]).append({'model':model,**entry})
    for p in [p for folder in review_folders for p in sorted(list(folder.glob('*.round2.json'))+list(folder.glob('*.round3.json')))]:
        item=read(p)
        for v in item['opinions']:
            entry={'stage':p.stem,**v}; opinions.setdefault(v['id'],{})[item['model']]=entry
            opinion_history.setdefault(v['id'],[]).append({'model':item['model'],**entry})
    decisions={v['id']:v for v in read(R/'data/decisions.json')['verses']}
    ledger=edition_history.ledger()
    if ledger['editions']!=edition_store.versions() or version in ledger['editions']:
        raise ValueError(f'data/edition-history.json and data/releases do not fit together as the past of v{version}. '+edition_history.REPAIR)
    now={v['id']:content(p,v) for p in read(R/'data/editorial.json')['passages'] for v in p['verses']}
    records={}
    for vid, decision in decisions.items():
        records[vid]={'selection':decision,'model_proposals':proposals.get(vid,[]),
                      'model_final_opinions':opinions.get(vid,{}),'model_opinion_history':opinion_history.get(vid,[]),
                      'edition_history':edition_history.for_verse(ledger,vid,**now[vid],current_version=version)}
    return {'version':version,'models':registry,'records':records,
            'policy':'Current best, revisable editorial choices; model opinions are not manuscript evidence or an infallibility claim.'}

LABELS={
 'ko':('현재 최선의 채택 번역','모델별 번역·최종 의견·이전판','채택 근거','모델','제안 번역','최종 의견 — 한국어 원문','이전 채택문','판본 데이터','MT 표시문의 번역'),
 'en':('Current best selected translation','Model translations, final opinions and history','Selection rationale','Model','Proposed translation','Final opinion — Korean original','Previous selected wording','Edition data','Translation of the MT display'),
 'es':('Traducción seleccionada: mejor opción actual','Traducciones de modelos, opiniones finales e historial','Motivo de selección','Modelo','Traducción propuesta','Opinión final — original coreano','Redacción anterior','Datos de edición','Traducción del texto del TM')}
# On the present wording: only when the verse came in; never changed since; changed. Last: the link to all editions.
HISTORY={
 'ko':('이 절은 v{first}에 처음 실렸습니다.','이 절은 v{first}에 처음 실렸고, 번역문은 그 뒤로 바뀌지 않았습니다.','지금 번역문은 v{since}부터 쓰고 있습니다. 이 절은 v{first}에 처음 실렸습니다.','전체 판본'),
 'en':('This verse first appeared in v{first}.','This verse first appeared in v{first}, and its wording has not changed since.','The present wording has stood since v{since}. This verse first appeared in v{first}.','All editions'),
 'es':('Este versículo apareció por primera vez en la edición v{first}.','Este versículo apareció por primera vez en la edición v{first} y su redacción no ha cambiado desde entonces.','La redacción actual se mantiene desde la edición v{since}. Este versículo apareció por primera vez en la edición v{first}.','Todas las ediciones')}

def history(trace,lang):
    """Earlier wordings in one language, each once as (label, text, path of its last edition), and a sentence on the present one."""
    past=trace['edition_history']; now=trace['selection']['translations'][lang]; first,since=past['first_edition'],past['wording_since']; runs=[]
    for w in past['earlier_wordings']:
        text=w['translations'][lang]
        if runs and runs[-1][2]==text:runs[-1][1]=w['to']
        else:runs.append([w['from'],w['to'],text])
    if runs and runs[-1][2]==now:since=runs.pop()[0]  # only the reasons or another language changed at wording_since
    runs=[r for r in runs if r[2]!=ES_PAUSED]  # the notice of the pause is no earlier wording
    state=0 if first==trace['selection']['version'] or now==ES_PAUSED else 1 if since==first else 2
    return [(LABELS[lang][6]+' · v'+a+('' if a==b else '–v'+b),text,'/data/releases/v'+b+'.json') for a,b,text in runs],HISTORY[lang][state].format(first=first,since=since)

def render(trace,lang,version=None):
    s=trace['selection']; labels=LABELS[lang]; rows=[]
    for p in trace['model_proposals']:
        opinion=trace['model_final_opinions'].get(p['model'],{})
        final=opinion.get('final_opinion_ko',p['current_opinion_ko'])
        rows.append('<tr><th scope="row">'+esc(p['model'])+'</th><td data-label="'+labels[4]+'">'+esc(proposal_translation(p,lang))+
                    '</td><td lang="ko" data-label="'+labels[5]+'">'+esc(final)+'</td></tr>')
    rationale=s.get('reason',{}).get(lang,s['reason_ko'])
    body='<p><strong>'+labels[2]+'</strong>: '+esc(rationale)+'</p>'
    body+='<div class="review-scroll"><table><thead><tr>'+''.join('<th>'+x+'</th>' for x in labels[3:6])+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'
    body+='<p class="fine" lang="ko">반대 근거: '+esc(s['counterargument_ko'])+'</p>'
    if s.get('mt_display_translation'):
        body+='<p><strong>'+labels[8]+'</strong>: '+esc(s['mt_display_translation'][lang])+'</p>'
    earlier,present=history(trace,lang)
    for label,text,path in earlier:
        body+='<p><strong>'+esc(label)+'</strong>: '+esc(text)+' <a href="'+esc(path)+'">'+labels[7]+' ↗</a></p>'
    body+='<p>'+esc(present)+' <a href="/data/releases/">'+HISTORY[lang][3]+' ↗</a></p>'
    if s.get('additional_review_status'):
        body+='<p class="fine" lang="ko">'+esc(s['additional_review_status'])+'</p>'
    summary={'ko':'번역 근거 · 검토 의견 · 이전판','en':'Translation notes, reviews and history','es':'Notas, revisiones e historial'}[lang]
    label=''
    if s['version']!=version or s.get('selection_status')!='current_best_provisional':
        label='<p class="selection-label">'+labels[0]+' · v'+esc(s['version'])+'</p>'
    return label+'<details class="model-review"><summary>'+summary+'</summary>'+body+'</details>'

def markdown(trace,lang,origin=''):
    s=trace['selection']; lines=['### '+LABELS[lang][0],s.get('reason',{}).get(lang,s['reason_ko'])]
    for p in trace['model_proposals']:
        opinion=trace['model_final_opinions'].get(p['model'],{})
        lines += ['#### '+p['model'],proposal_translation(p,lang),
                  'Final opinion (Korean original): '+opinion.get('final_opinion_ko',p['current_opinion_ko'])]
    if s.get('mt_display_translation'):lines += [LABELS[lang][8],s['mt_display_translation'][lang]]
    lines += ['Counterargument (Korean): '+s['counterargument_ko']]
    earlier,present=history(trace,lang)
    for label,text,path in earlier:lines += [f'{label} ([{LABELS[lang][7]}]({origin}{path}))',text]
    return lines+[f'{present} [{HISTORY[lang][3]}]({origin}/data/releases/)']
