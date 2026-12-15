"""Garam PC worker: quota gate before each unit. Reads Garam's own Codex rate limits (no model call).

Owner rule 2026-12-16: "가람 코덱스를 사용할때 리셋 날짜를 염두 하는게 좋겠다. 금 토 일 혹은 월 아침에 리셋이면
맘대로 써도 되는데 그게 아니면 조심해야해서 그래" — Garam uses his own Codex on weekdays.
  free      : the weekly reset falls Fri 00:00 .. Mon 12:00 KST and we are already in that stretch
              (on/after the Friday before the reset): spend down to a 5% weekly reserve.
  careful   : any other time: keep at least 40% weekly for Garam and spend at most a small daily slice
              (the room above 40% spread over the days left, capped at DAILY_CAP points).
Never starts a unit whose estimated cost does not fit (weekly and 5-hour window).

  python tools/garam_gate.py               # JSON decision; exit 0 = go, 3 = no-go
  python tools/garam_gate.py --record <unit> <verses>   # after a unit: store its measured cost
State (outside the repo): %USERPROFILE%\.hansam-garam-gate.json
"""
import datetime as dt
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
UTC = dt.timezone.utc
KST = dt.timezone(dt.timedelta(hours=9))
STATE = pathlib.Path(os.path.expanduser('~')) / '.hansam-garam-gate.json'
CFG = {'free_reserve': 5.0, 'careful_keep': 40.0, 'daily_cap': 8.0, 'primary_ceiling': 90.0,
       'default_weekly_cost': 6.0, 'default_primary_cost': 35.0}
DAYS = ['월', '화', '수', '목', '금', '토', '일']


def free_stretch(reset_kst):
    """Start of the free stretch, or None if the reset is outside Fri 00:00 .. Mon 12:00 KST."""
    wd = reset_kst.weekday()
    if not (wd in (4, 5, 6) or (wd == 0 and reset_kst.hour < 12)):
        return None
    back = (wd - 4) % 7
    return (reset_kst - dt.timedelta(days=back)).replace(hour=0, minute=0, second=0, microsecond=0)


def decide(snap, state, now, cfg=CFG):
    weekly, primary = snap['weekly']['used'], snap['primary']['used']
    reset = snap['weekly']['resets_at'].astimezone(KST)
    costs = state.get('costs') or []
    est_w = max([c['weekly'] for c in costs[-5:]] or [cfg['default_weekly_cost']])
    est_p = max([c['primary'] for c in costs[-5:]] or [cfg['default_primary_cost']])
    start = free_stretch(reset)
    mode = 'free' if start and now.astimezone(KST) >= start else 'careful'
    reasons = []
    day = now.astimezone(KST).strftime('%Y-%m-%d') + '|' + reset.isoformat()
    opening = state.get('day', {}).get(day, weekly)
    days_left = max(1.0, (reset - now.astimezone(KST)).total_seconds() / 86400)
    if mode == 'free':
        room = 100 - cfg['free_reserve'] - weekly
    else:
        slice_ = min(cfg['daily_cap'], max(0.0, (100 - cfg['careful_keep'] - opening) / days_left))
        room = min(100 - cfg['careful_keep'] - weekly, opening + slice_ - weekly)
    if not snap.get('allowed', True):
        reasons.append('Codex says usage is not allowed now')
    if room < est_w:
        reasons.append('weekly room %.1f < unit estimate %.1f (%s mode)' % (room, est_w, mode))
    if primary + est_p > cfg['primary_ceiling']:
        reasons.append('5-hour window %.0f%% + estimate %.0f > %.0f' % (primary, est_p, cfg['primary_ceiling']))
    return {'go': not reasons, 'mode': mode, 'reasons': reasons, 'weekly_used': weekly, 'primary_used': primary,
            'weekly_resets_at_kst': reset.strftime('%Y-%m-%d %H:%M'), 'reset_weekday_ko': DAYS[reset.weekday()],
            'free_stretch_starts_kst': start.strftime('%Y-%m-%d %H:%M') if start else None,
            'weekly_room': round(room, 1), 'estimate': {'weekly': est_w, 'primary': est_p}, 'day_key': day,
            'day_opening_weekly': opening}


def load():
    return json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}


def save(state):
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')


def main():
    from leftover_gate import live_rate_limits
    snap = live_rate_limits()
    now = dt.datetime.now(UTC)
    state = load()
    if '--record' in sys.argv:
        i = sys.argv.index('--record')
        unit, verses = sys.argv[i + 1], int(sys.argv[i + 2])
        start = state.get('unit_start') or {}
        if start:
            w = max(0.0, snap['weekly']['used'] - start['weekly'])
            p = max(0.0, snap['primary']['used'] - start['primary'])
            scale = 25 / max(1, verses)
            state.setdefault('costs', []).append({'unit': unit, 'verses': verses, 'weekly': round(w * scale, 1),
                                                  'primary': round(p * scale, 1), 'at': now.isoformat()})
            state['costs'] = state['costs'][-20:]
        state.pop('unit_start', None)
        save(state)
        print(json.dumps({'recorded': unit, 'costs': state.get('costs', [])[-3:]}, ensure_ascii=False))
        return
    result = decide(snap, state, now)
    state.setdefault('day', {}).setdefault(result['day_key'], result['day_opening_weekly'])
    state['day'] = dict(list(state['day'].items())[-14:])
    if result['go']:
        state['unit_start'] = {'weekly': snap['weekly']['used'], 'primary': snap['primary']['used'],
                               'at': now.isoformat()}
    state['last'] = result
    save(state)
    print(json.dumps(result, ensure_ascii=False))
    raise SystemExit(0 if result['go'] else 3)


if __name__ == '__main__':
    main()
