"""Garam PC worker: pick/claim the next passage unit. Model-free.

Same logic as tools/church_next.py (queue, chapter split, pinned WLC/OSHB packet, stale-claim resume),
pointed at automation/garam-worker/ and automation/garam-prep/ so the two workers never collide.

  python tools/garam_next.py            # show the next unit, change nothing
  python tools/garam_next.py --claim    # write the packet + queue update for the next unit
"""
import json
import church_next as base

base.KIT = base.R / 'automation/garam-worker'
base.PREP = base.R / 'automation/garam-prep'
_print = print


def _rewrite(*args, **kw):
    if args and isinstance(args[0], str):
        args = (args[0].replace('automation/church-prep/', 'automation/garam-prep/').replace('push church-worker', 'push garam-worker'),) + args[1:]
    _print(*args, **kw)


base.print = _rewrite

if __name__ == '__main__':
    base.main()
