"""Regression checks for the reading layers and the Korean divine-name edition."""
import json
import pathlib
import re
import runpy
import unittest
from html import unescape
from html.parser import HTMLParser
from unittest import mock

import edition_history
import editorial_text
import review_layers

R = pathlib.Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((R / name).read_text(encoding='utf-8'))


class ReadingPage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.closed = 0
        self.summary = 0
        self.main = False
        self.visible = []
        self.catalog = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'main':
            self.main = True
        if tag == 'details' and 'open' not in attrs:
            self.closed += 1
        if tag == 'summary':
            self.summary += 1
        if tag == 'a' and attrs.get('class') == 'passage-row':
            self.catalog.append(attrs['href'])

    def handle_endtag(self, tag):
        if tag == 'main':
            self.main = False
        if tag == 'details':
            self.closed -= 1
        if tag == 'summary':
            self.summary -= 1

    def handle_data(self, text):
        if self.main and (not self.closed or self.summary):
            self.visible.append(text)


class ReadingUITests(unittest.TestCase):
    def test_spacing_repairs_generated_prose_and_preserves_witness_ids(self):
        self.assertEqual(editorial_text.spaced('창세기5장1–25절'), '창세기 5장 1–25절')
        self.assertEqual(editorial_text.spaced('창세기5장 첫25절'), '창세기 5장 첫 25절')
        self.assertEqual(editorial_text.spaced('독립 제안,공식 검토.26절 계보,라멕의'), '독립 제안, 공식 검토. 26절 계보, 라멕의')
        self.assertEqual(editorial_text.spaced('Genesis5:1–25 / Génesis5:1–25'), 'Genesis 5:1–25 / Génesis 5:1–25')
        original = '4Q37 · Swete1901 · v0.4.19 · 1,000 · יהוה · CC BY 4.0'
        self.assertEqual(editorial_text.spaced(original), original)

    def test_home_catalog_uses_biblical_order_in_all_languages(self):
        expected = ['genesis-1', 'genesis-2', 'genesis-3', 'genesis-4', 'genesis-5', 'genesis-6', 'genesis-7', 'genesis-8', 'genesis-9', 'genesis-10', 'genesis-11', 'genesis-12', 'genesis-13', 'genesis-14', 'genesis-15', 'genesis-16', 'genesis-17', 'genesis-18', 'genesis-19', 'genesis-20', 'genesis-21', 'genesis-22', 'genesis-23', 'numbers-6-24-26', 'deuteronomy-32-8', 'psalm-1', 'jonah-1-15']
        for lang in ('ko', 'en', 'es'):
            parser = ReadingPage()
            parser.feed((R / 'dist' / lang / 'index.html').read_text(encoding='utf-8'))
            self.assertEqual(parser.catalog, [f'/{lang}/{slug}/' for slug in expected])

    def test_reading_surface_has_localized_status_and_folded_evidence(self):
        passages = read('data/editorial.json')['passages']
        for lang, label in [('ko', '현재 최선의 채택 번역'), ('en', 'Current best selected translation'), ('es', 'Mejor traducción actual seleccionada')]:
            for passage in passages:
                html = (R / 'dist' / lang / passage['slug'] / 'index.html').read_text(encoding='utf-8')
                parser = ReadingPage()
                parser.feed(html)
                visible = '\n'.join(parser.visible)
                self.assertEqual(visible.count(label), 1)
                # Swete1901 is a bibliographic witness ID (also preserved by spaced()),
                # legitimately cited in visible verse footnotes. Keep the raw pipeline
                # basis statement folded instead of treating a source citation as a leak.
                for internal in ('agy', 'Claude Code', 'WLC4.20/OSHB 고정 전자전사를 잠정 저본으로 사용', 'WLC 잠정 저본', 'Current best selected —'):
                    self.assertNotIn(internal, visible)
                self.assertEqual(html.count('class="model-review"'), len(passage['verses']))
                self.assertNotIn('<details open', html)
                if lang == 'ko':
                    for verse in passage['verses']:
                        self.assertIn(verse['ko'], visible)

    def test_korean_name_changes_exactly_33_verses_and_keeps_other_languages(self):
        old = {r['id']: r for r in read('data/releases/v0.4.19.json')['records']}
        current = read('data/releases/v0.4.20.json')['records']
        changed = []
        for record in current:
            previous = old[record['id']]['translations']
            self.assertEqual(record['translations']['en'], previous['en'])
            self.assertEqual(record['translations']['es'], previous['es'])
            self.assertEqual(record['hebrew_layer'], old[record['id']]['hebrew_layer'])
            expected = previous['ko'].replace('YHWH', '여호와').replace('야훼', '여호와').replace('야웨', '여호와')
            self.assertEqual(record['translations']['ko'], expected)
            if expected != previous['ko']:
                changed.append(record['id'])
        self.assertEqual(len(changed), 33)

    def test_previous_model_proposals_and_final_opinions_are_preserved(self):
        old = {r['id']: r for r in read('data/releases/v0.4.19.json')['records']}
        for record in read('data/releases/v0.4.20.json')['records']:
            for field in ('model_proposals', 'model_final_opinions', 'model_opinion_history'):
                self.assertEqual(record['decision_trace'][field], old[record['id']]['decision_trace'][field])

    def test_only_different_selection_version_gets_per_verse_label(self):
        version = read('config.json')['version']
        trace = next(iter(review_layers.load(version)['records'].values()))
        self.assertNotIn('class="selection-label"', review_layers.render(trace, 'ko', version))
        self.assertIn('class="selection-label"', review_layers.render(trace, 'ko', '0.0.0'))

    def test_paused_spanish_proposals_keep_existing_text_and_require_korean_english(self):
        from copy import deepcopy
        version = read('config.json')['version']
        trace = deepcopy(next(iter(review_layers.load(version)['records'].values())))
        proposal = trace['model_proposals'][0]
        original = proposal['translations']['es']
        self.assertIn(original, review_layers.markdown(trace, 'es'))
        del proposal['translations']['es']
        self.assertIn(review_layers.ES_PAUSED, review_layers.render(trace, 'es', version))
        self.assertIn(review_layers.ES_PAUSED, review_layers.markdown(trace, 'es'))
        self.assertNotIn('es', proposal['translations'])
        del proposal['translations']['ko']
        with self.assertRaises(KeyError):
            review_layers.render(trace, 'ko', version)


class EditionHistoryPages(unittest.TestCase):
    def test_each_language_shows_its_earlier_wordings_once(self):
        def trace(*editions):
            """editions: (version, ko, en, es, basis), oldest first; the last one is the present edition."""
            *past, (version, now) = [(v, {'id': 'V', 'translations': {'ko': ko, 'en': en, 'es': es}, 'basis': basis, 'decision': ''}) for v, ko, en, es, basis in editions]
            seen = edition_history.for_verse(edition_history.build((v, [r]) for v, r in past), 'V', now['translations'], now['basis'], '', version)
            return {'selection': {'version': version, 'translations': now['translations'], 'reason_ko': '', 'counterargument_ko': ''}, 'model_proposals': [], 'edition_history': seen}
        changed = trace(('0.1.0', '가', '<a>', 'x', 1), ('0.4.2', '가', 'b', 'x', 1), ('0.4.9', '가', 'b', 'x', 2), ('0.4.10', '나', 'c', 'x', 2), ('0.4.11', '다', 'c', 'x', 2), ('0.4.12', '다', 'c', 'x', 2))
        self.assertEqual(review_layers.history(changed, 'ko'), (
            [('이전 채택문 · v0.1.0–v0.4.9', '가', '/data/releases/v0.4.9.json'), ('이전 채택문 · v0.4.10', '나', '/data/releases/v0.4.10.json')],
            '지금 번역문은 v0.4.11부터 쓰고 있습니다. 이 절은 v0.1.0에 처음 실렸습니다.'))
        self.assertEqual(review_layers.history(changed, 'en'), (
            [('Previous selected wording · v0.1.0', '<a>', '/data/releases/v0.1.0.json'), ('Previous selected wording · v0.4.2–v0.4.9', 'b', '/data/releases/v0.4.9.json')],
            'The present wording has stood since v0.4.10. This verse first appeared in v0.1.0.'))
        self.assertIn('<p><strong>Previous selected wording · v0.1.0</strong>: &lt;a&gt; <a href="/data/releases/v0.1.0.json">Edition data ↗</a></p>', review_layers.render(changed, 'en'))
        self.assertEqual(review_layers.markdown(changed, 'ko', 'https://example.test')[-3:], [
            '이전 채택문 · v0.4.10 ([판본 데이터](https://example.test/data/releases/v0.4.10.json))', '나',
            '지금 번역문은 v0.4.11부터 쓰고 있습니다. 이 절은 v0.1.0에 처음 실렸습니다. [전체 판본](https://example.test/data/releases/)'])
        same = {'ko': '이 절은 v0.4.2에 처음 실렸고, 번역문은 그 뒤로 바뀌지 않았습니다.', 'en': 'This verse first appeared in v0.4.2, and its wording has not changed since.',
                'es': 'Este versículo apareció por primera vez en la edición v0.4.2 y su redacción no ha cambiado desde entonces.'}
        only_basis = trace(('0.4.2', '가', 'a', 'x', 1), ('0.4.9', '가', 'a', 'x', 2), ('0.4.10', '가', 'a', 'x', 2))
        only_korean = trace(('0.4.2', '가', 'a', 'x', 1), ('0.4.9', '나', 'a', 'x', 1), ('0.4.10', '나', 'a', 'x', 1))
        self.assertEqual((only_basis['edition_history']['wording_since'], only_korean['edition_history']['wording_since']), ('0.4.9', '0.4.9'))
        for lang, sentence in same.items(): self.assertEqual(review_layers.history(only_basis, lang), ([], sentence))
        for lang in ('en', 'es'): self.assertEqual(review_layers.history(only_korean, lang), ([], same[lang]))
        self.assertEqual(review_layers.history(only_korean, 'ko'), (
            [('이전 채택문 · v0.4.2', '가', '/data/releases/v0.4.2.json')], '지금 번역문은 v0.4.9부터 쓰고 있습니다. 이 절은 v0.4.2에 처음 실렸습니다.'))
        self.assertEqual(review_layers.history(trace(('0.4.12', '가', 'a', 'x', 1)), 'ko'), ([], '이 절은 v0.4.12에 처음 실렸습니다.'))
        paused = trace(('0.4.2', '가', 'a', review_layers.ES_PAUSED, 1), ('0.4.9', '가', 'a', review_layers.ES_PAUSED, 1))  # no Spanish wording that could stand unchanged
        self.assertEqual(review_layers.history(paused, 'es'), ([], 'Este versículo apareció por primera vez en la edición v0.4.2.'))
        self.assertEqual(review_layers.history(paused, 'ko'), ([], same['ko']))

    def test_build_does_not_change_the_form_of_a_published_edition(self):
        version = read('config.json')['version']
        compact = edition_history.key(version) >= edition_history.key(edition_history.COMPACT_SINCE)
        with mock.patch.object(edition_history, 'COMPACT_SINCE', '999' if compact else version), mock.patch.object(pathlib.Path, 'write_text', side_effect=AssertionError('written')):
            with self.assertRaisesRegex(ValueError, f'v{version} was published with .*set COMPACT_SINCE'):
                runpy.run_path(str(R / 'tools/build.py'))

    def test_pages_and_markdown_tell_the_wording_of_every_edition(self):
        book = edition_history.ledger()
        for lang in ('ko', 'en', 'es'):
            label = re.escape(review_layers.LABELS[lang][6]) + r' · v([\d.]+)(?:–v([\d.]+))?'
            for passage in read('data/editorial.json')['passages']:
                html = (R / 'dist' / lang / passage['slug'] / 'index.html').read_text(encoding='utf-8')
                markdown = (R / f'dist/data/{passage["slug"]}.{lang}.md').read_text(encoding='utf-8')
                for verse in passage['verses']:
                    article = html.split(f'<article class="verse" id="v{verse["number"]}">')[1].split('</article>')[0]
                    section = markdown.split(f'## {verse["number"]} · {verse["id"]}\n')[1].split('\n\n## ')[0]
                    shown = [(a, b or a, unescape(text)) for a, b, text in re.findall('<strong>' + label + '</strong>: (.*?) <a href=', article)]
                    self.assertEqual(shown, [(a, b or a, text) for a, b, text in re.findall('\n' + label + r' \(\[.*?\)\)\n\n(.*?)\n', section)])
                    self.assertTrue(all(x[2] != y[2] for x, y in zip(shown, shown[1:] + [('', '', verse[lang])])), verse['id'])
                    for run in book['verses'].get(verse['id'], []):
                        if run['translations'][lang] == review_layers.ES_PAUSED != verse[lang]: continue  # not shown
                        for edition in (e for e in book['editions'] if edition_history.covers(run, e)):
                            told = [text for a, b, text in shown if edition_history.covers({'from': a, 'to': b}, edition)] or [verse[lang]]
                            self.assertEqual(told, [run['translations'][lang]], (edition, verse['id'], lang))


if __name__ == '__main__':
    unittest.main()
