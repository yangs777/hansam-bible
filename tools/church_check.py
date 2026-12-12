"""Church PC worker: check one prep dossier against its packet before commit. Model-free.

  python tools/church_check.py <unit_id>      # prints PASS or a list of problems (exit 1)
"""
import json
import pathlib
import subprocess
import sys

R = pathlib.Path(__file__).resolve().parents[1]
PREP = R / 'automation/church-prep'
ALLOWED = ('automation/church-prep/', 'automation/church-worker/queue.json', 'automation/church-worker/status.json',
           'automation/church-worker/reports/')
VERSE_TEXT = ('reason_ko', 'strongest_objection_ko', 'current_opinion_ko', 'reconsider_if_ko')


def problems(packet, dossier, changed=()):
    out = []
    if dossier.get('state') != 'unadopted_model_prep':
        out.append('state must be unadopted_model_prep')
    if dossier.get('unit_id') != packet.get('unit_id'):
        out.append('unit_id differs from packet')
    for key in ('provider', 'model_identity', 'executed_at_utc', 'textual_basis', 'self_review'):
        if not dossier.get(key):
            out.append('missing ' + key)
    expected = {v['id']: v for v in packet['verses']}
    seen = [v.get('id') for v in dossier.get('verses', [])]
    if sorted(seen) != sorted(expected) or len(seen) != len(set(seen)):
        out.append('verse IDs must equal the packet exactly once: missing %s extra %s'
                   % (sorted(set(expected) - set(seen)), sorted(set(seen) - set(expected))))
    for verse in dossier.get('verses', []):
        vid = verse.get('id')
        src = expected.get(vid)
        if src and verse.get('hebrew_sha256') != src['hebrew_sha256']:
            out.append('%s: hebrew_sha256 differs from packet' % vid)
        tr = verse.get('translations') or {}
        for lang in ('ko', 'en'):  # es paused 2026-12-12
            if not str(tr.get(lang, '')).strip():
                out.append('%s: empty %s' % (vid, lang))
        for key in VERSE_TEXT:
            if not str(verse.get(key, '')).strip():
                out.append('%s: empty %s' % (vid, key))
        for note in verse.get('footnote_candidates') or []:
            if not all(str(note.get(lang, '')).strip() for lang in ('ko', 'en')):
                out.append('%s: footnote candidate needs ko/en' % vid)
        if src and src.get('complex_markup') and not verse.get('hard_points_ko'):
            out.append('%s: complex markup verse needs hard_points_ko' % vid)
    if len(dossier.get('self_review') or []) < 2:
        out.append('self_review needs two independent fresh reviewers')
    basis = dossier.get('textual_basis') or {}
    if 'access_gaps_ko' not in basis or 'baseline' not in basis:
        out.append('textual_basis needs baseline and access_gaps_ko')
    for path in changed:
        if not path.startswith(ALLOWED):
            out.append('change outside allowed paths: ' + path)
    return out


def changed_paths():
    lines = subprocess.check_output(['git', 'status', '--porcelain', '--untracked-files=all'], cwd=R,
                                    text=True, encoding='utf-8').splitlines()
    return [line[3:].strip().strip('"') for line in lines if line.strip()]


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    unit = sys.argv[1]
    packet = json.loads((PREP / (unit + '.packet.json')).read_text(encoding='utf-8'))
    dossier = json.loads((PREP / (unit + '.json')).read_text(encoding='utf-8'))
    found = problems(packet, dossier, changed_paths())
    if found:
        print('FAIL\n- ' + '\n- '.join(found))
        raise SystemExit(1)
    print('PASS %s (%d verses)' % (unit, len(dossier['verses'])))


if __name__ == '__main__':
    main()
