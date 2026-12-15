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
