"""Garam PC worker: check one GPT prep file against its packet before commit. Model-free.

  python tools/garam_check.py <unit_id>      # prints PASS or a list of problems (exit 1)

The prep file mirrors the home batch's private/batch-*-gpt-initial.json shape so the home Codex can use
it directly as the independent GPT initial draft for the verses it covers.
"""
import json
import pathlib
import subprocess
import sys

R = pathlib.Path(__file__).resolve().parents[1]
PREP = R / 'automation/garam-prep'
ALLOWED = ('automation/garam-prep/', 'automation/garam-worker/queue.json', 'automation/garam-worker/status.json',
           'automation/garam-worker/reports/')
VERSE_TEXT = ('reason_ko', 'counterargument_ko', 'reconsider_if_ko')


def problems(packet, prep, changed=()):
    out = []
    if prep.get('state') != 'unadopted_gpt_initial':
        out.append('state must be unadopted_gpt_initial')
    if prep.get('unit_id') != packet.get('unit_id'):
        out.append('unit_id differs from packet')
    for key in ('model', 'model_identity', 'recorded_at', 'independence_ko', 'textual_basis', 'self_review'):
        if not prep.get(key):
            out.append('missing ' + key)
    if 'Garam' not in str(prep.get('model', '')):
        out.append("model label must say 'GPT, Garam PC Codex'")
    expected = {v['id']: v for v in packet['verses']}
    seen = [v.get('id') for v in prep.get('verses', [])]
    if sorted(seen) != sorted(expected) or len(seen) != len(set(seen)):
        out.append('verse IDs must equal the packet exactly once: missing %s extra %s'
                   % (sorted(set(expected) - set(seen)), sorted(set(seen) - set(expected))))
    for verse in prep.get('verses', []):
        vid = verse.get('id')
        src = expected.get(vid)
        if src and verse.get('hebrew_sha256') != src['hebrew_sha256']:
            out.append('%s: hebrew_sha256 differs from packet' % vid)
        tr = verse.get('translations') or {}
        for lang in ('ko', 'en'):
            if not str(tr.get(lang, '')).strip():
                out.append('%s: empty %s' % (vid, lang))
        if 'es' in tr:
            out.append('%s: Spanish is paused (owner 2026-12-12); remove es' % vid)
        for key in VERSE_TEXT:
            if not str(verse.get(key, '')).strip():
                out.append('%s: empty %s' % (vid, key))
        for note in verse.get('footnote_candidates') or []:
            if not all(str(note.get(lang, '')).strip() for lang in ('ko', 'en')):
                out.append('%s: footnote candidate needs ko/en' % vid)
        if src and src.get('complex_markup') and not verse.get('hard_points_ko'):
            out.append('%s: complex markup verse needs hard_points_ko' % vid)
    if not prep.get('self_review'):
        out.append('self_review needs at least one fresh reviewer pass')
    basis = prep.get('textual_basis') or {}
    if 'access_gaps_ko' not in basis or 'baseline' not in basis:
        out.append('textual_basis needs baseline and access_gaps_ko')
    for w in basis.get('witnesses_opened') or []:
        if not str(w.get('url', '')).startswith('http'):
            out.append('witness without a URL: %s' % w.get('name'))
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
    prep = json.loads((PREP / (unit + '.json')).read_text(encoding='utf-8'))
    found = problems(packet, prep, changed_paths())
    if found:
        print('FAIL\n- ' + '\n- '.join(found))
        raise SystemExit(1)
    print('PASS %s (%d verses)' % (unit, len(prep['verses'])))


if __name__ == '__main__':
    main()
