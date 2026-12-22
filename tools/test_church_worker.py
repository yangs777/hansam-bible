import datetime as dt
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import church_check
import church_next

NOW = dt.datetime(2026, 12, 3, tzinfo=dt.timezone.utc)


def packet():
    return {'unit_id': 'gen.12.1-2', 'verses': [{'id': 'Gen.12.1', 'hebrew_sha256': 'a', 'complex_markup': False},
                                                {'id': 'Gen.12.2', 'hebrew_sha256': 'b', 'complex_markup': True}]}


def verse(vid, digest, hard=None):
    v = {'id': vid, 'hebrew_sha256': digest, 'translations': {'ko': '가', 'en': 'a', 'es': 'a'},
         'reason_ko': 'r', 'strongest_objection_ko': 'o', 'current_opinion_ko': 'c', 'reconsider_if_ko': 'i'}
    if hard:
        v['hard_points_ko'] = hard
    return v


def dossier():
    return {'unit_id': 'gen.12.1-2', 'state': 'unadopted_model_prep', 'provider': 'Claude church PC',
            'model_identity': {'requested': 'x'}, 'executed_at_utc': NOW.isoformat(),
            'textual_basis': {'baseline': 'WLC', 'access_gaps_ko': '없음'},
            'self_review': [{'reviewer': 'g1'}, {'reviewer': 'g2'}],
            'verses': [verse('Gen.12.1', 'a'), verse('Gen.12.2', 'b', '케레/케티브')]}


class ChurchWorkerTests(unittest.TestCase):
    def test_unit_range_and_even_split(self):
        self.assertEqual(church_next.unit_ids({'range': 'Gen.12.1-3'}), ['Gen.12.1', 'Gen.12.2', 'Gen.12.3'])
        units = church_next.split_chapter('Gen', 24, 67)
        self.assertEqual([u['range'] for u in units], ['Gen.24.1-23', 'Gen.24.24-46', 'Gen.24.47-67'])
        self.assertEqual(len(church_next.split_chapter('Gen', 13, 18)), 1)

    def test_pick_skips_units_adopted_on_main(self):
        queue = {'units': [{'id': 'zz-test-a', 'range': 'Gen.1.1-2'}, {'id': 'zz-test-b', 'range': 'Gen.1.3-4'}]}
        unit, state = church_next.pick(queue, NOW, {'Gen.1.1', 'Gen.1.2'})
        self.assertEqual((unit['id'], state), ('zz-test-b', 'open'))

    def test_valid_dossier_passes(self):
        self.assertEqual(church_check.problems(packet(), dossier(), ['automation/church-prep/gen.12.1-2.json']), [])

    def test_check_catches_real_problems(self):
        d = dossier()
        d['verses'][0]['translations']['en'] = ''
        d['verses'][1].pop('hard_points_ko')
        d['verses'].append(verse('Gen.12.3', 'c'))
        d['self_review'] = d['self_review'][:1]
        found = ' | '.join(church_check.problems(packet(), d, ['data/editorial.json']))
        for needle in ('empty en', 'hard_points_ko', 'extra', 'two independent', 'outside allowed'):
            self.assertIn(needle, found)

    def test_queue_file_is_valid(self):
        queue = json.loads((church_next.KIT / 'queue.json').read_text(encoding='utf-8'))
        self.assertGreaterEqual(len(queue['units']), 12)
        for unit in queue['units']:
            self.assertLessEqual(len(church_next.unit_ids(unit)), church_next.MAX_UNIT)


if __name__ == '__main__':
    unittest.main()
