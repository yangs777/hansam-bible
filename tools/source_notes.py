"""Narrow allowance for individually reviewed plain notes; never merge readings."""
import copy,hashlib,json,pathlib,xml.etree.ElementTree as ET
R=pathlib.Path(__file__).resolve().parents[1]
DECISIONS=json.loads((R/'data/source-note-decisions.json').read_text(encoding='utf-8'))

def reviewed_plain_note(reference, element, source_hash):
    decision=DECISIONS.get(reference)
    return bool(decision and element.tag.rsplit('}',1)[-1]=='note' and not list(element)
        and element.get('n')==decision.get('note_n') and 'text_sha256' in decision and source_hash==decision['source_file_sha256']
        and hashlib.sha256((element.text or '').encode('utf-8')).hexdigest()==decision['text_sha256'])


def reviewed_variant_note(reference, element, source_hash):
    """Preserve one hash-bound qere note separately; keep the written token in display."""
    decision=DECISIONS.get(reference,{}).get('variant_note')
    if not decision or source_hash!=decision['source_file_sha256']:
        return None
    node=copy.deepcopy(element);node.tail=None
    raw=ET.tostring(node,encoding='unicode')
    if hashlib.sha256(raw.encode('utf-8')).hexdigest()!=decision['xml_sha256']:
        return None
    return {'type':'reviewed_upstream_qere','ketiv':decision['ketiv'],
        'qere':decision['qere'],'raw_xml':raw,
        'status':'Written ketiv retained in display; qere preserved separately. Digital transcription, not independent manuscript collation.'}
