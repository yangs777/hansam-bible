import json
import pathlib
import subprocess
import sys
import unittest

R = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / 'tools'))
import garam_check  # noqa: E402

PACKET = {'unit_id': 'gen.18.1-2', 'verses': [
    {'id': 'Gen.18.1', 'hebrew_sha256': 'a', 'complex_markup': False},
    {'id': 'Gen.18.2', 'hebrew_sha256': 'b', 'complex_markup': True}]}


def good():
    verse = lambda vid, h: {'id': vid, 'hebrew_sha256': h, 'translations': {'ko': '가', 'en': 'a'},
                            'reason_ko': 'r', 'counterargument_ko': 'c', 'reconsider_if_ko': 'x'}
    second = verse('Gen.18.2', 'b')
    second['hard_points_ko'] = 'Qere/Ketiv'
    return {'unit_id': 'gen.18.1-2', 'state': 'unadopted_gpt_initial', 'model': 'GPT, Garam PC Codex',
            'model_identity': {'requested_model': 'gpt'}, 'recorded_at': '2026-12-16T00:00:00Z',
            'independence_ko': '패킷만 보고 작성', 'self_review': [{'reviewer': 'fresh codex exec'}],
            'textual_basis': {'baseline': 'WLC', 'access_gaps_ko': '', 'witnesses_opened': [{'name': 'x', 'url': 'https://e'}]},
            'verses': [verse('Gen.18.1', 'a'), second]}


class GaramWorker(unittest.TestCase):
    def test_valid_prep_passes(self):
        self.assertEqual(garam_check.problems(PACKET, good()), [])

    def test_spanish_missing_ids_and_paths_fail(self):
        prep = good()
        prep['verses'][0]['translations']['es'] = 'x'
        prep['verses'].pop()
        found = '\n'.join(garam_check.problems(PACKET, prep, ['data/editorial.json']))
        for needle in ('Spanish is paused', 'missing', 'outside allowed'):
            self.assertIn(needle, found)

    def test_complex_markup_needs_hard_points(self):
        prep = good()
        del prep['verses'][1]['hard_points_ko']
        self.assertTrue(any('hard_points_ko' in p for p in garam_check.problems(PACKET, prep)))

    def test_next_uses_garam_paths(self):
        out = subprocess.run([sys.executable, str(R / 'tools/garam_next.py')], capture_output=True, text=True,
                             encoding='utf-8', cwd=R)
        self.assertEqual(out.returncode, 0, out.stderr)
        data = json.loads(out.stdout)
        self.assertIn(data['status'], ('next', 'resume_stale_claim', 'queue_exhausted'))
        self.assertNotIn('church', out.stdout)


if __name__ == '__main__':
    unittest.main()


import datetime as dt  # noqa: E402
import garam_gate  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))


def snap(weekly, reset_kst, primary=10):
    return {'allowed': True, 'primary': {'used': primary}, 'weekly': {'used': weekly, 'resets_at': reset_kst}}


class GaramGate(unittest.TestCase):
    def test_free_stretch_only_for_fri_to_monday_morning_resets(self):
        self.assertIsNotNone(garam_gate.free_stretch(dt.datetime(2026, 12, 19, 13, 0, tzinfo=KST)))  # Sat
        self.assertIsNotNone(garam_gate.free_stretch(dt.datetime(2026, 12, 21, 8, 0, tzinfo=KST)))   # Mon 08
        self.assertIsNone(garam_gate.free_stretch(dt.datetime(2026, 12, 21, 13, 0, tzinfo=KST)))     # Mon 13
        self.assertIsNone(garam_gate.free_stretch(dt.datetime(2026, 12, 23, 9, 0, tzinfo=KST)))      # Wed

    def test_saturday_reset_is_free_from_friday_but_careful_on_tuesday(self):
        reset = dt.datetime(2026, 12, 19, 13, 0, tzinfo=KST)
        fri = garam_gate.decide(snap(80, reset), {}, dt.datetime(2026, 12, 18, 10, 0, tzinfo=KST))
        self.assertEqual((fri['mode'], fri['go']), ('free', True))
        tue = garam_gate.decide(snap(30, reset), {}, dt.datetime(2026, 12, 15, 10, 0, tzinfo=KST))
        self.assertEqual(tue['mode'], 'careful')
        self.assertTrue(tue['go'])  # room min(30, slice 8) >= estimate 6
        self.assertFalse(garam_gate.decide(snap(55, reset), {}, dt.datetime(2026, 12, 15, 10, 0, tzinfo=KST))['go'])

    def test_free_mode_keeps_five_percent_and_never_starts_what_cannot_finish(self):
        reset = dt.datetime(2026, 12, 20, 9, 0, tzinfo=KST)  # Sunday
        now = dt.datetime(2026, 12, 19, 9, 0, tzinfo=KST)
        self.assertTrue(garam_gate.decide(snap(88, reset), {}, now)['go'])
        self.assertFalse(garam_gate.decide(snap(90, reset), {}, now)['go'])
        self.assertFalse(garam_gate.decide(snap(10, reset, primary=60), {}, now)['go'])

    def test_wednesday_reset_is_always_careful_with_daily_slice(self):
        reset = dt.datetime(2026, 12, 23, 9, 0, tzinfo=KST)
        now = dt.datetime(2026, 12, 22, 9, 0, tzinfo=KST)
        state = {'day': {now.strftime('%Y-%m-%d') + '|' + reset.isoformat(): 20}}
        self.assertEqual(garam_gate.decide(snap(20, reset), state, now)['mode'], 'careful')
        self.assertFalse(garam_gate.decide(snap(25, reset), state, now)['go'])  # daily slice 8 used up to 25+6>28
