import pathlib,unittest,xml.etree.ElementTree as ET
from source_notes import reviewed_plain_note,reviewed_variant_note

class SourceNoteTests(unittest.TestCase):
    def test_only_reviewed_reference_note_and_source_hash_are_accepted(self):
        note=ET.Element('note',n='1');note.text='BHS has been faithful to the Leningrad Codex where there might be a question of the validity of the form and we keep the same form as BHS. '
        digest='0526e5c9a5fb4d907847645f954ed3d1268fa69decbd872056cedd2668d86449'
        self.assertTrue(reviewed_plain_note('Gen.2.18',note,digest))
        self.assertFalse(reviewed_plain_note('Gen.2.19',note,digest))
        self.assertFalse(reviewed_plain_note('Gen.2.18',note,'changed source'))
        note.text+='Changed'
        self.assertFalse(reviewed_plain_note('Gen.2.18',note,digest))

    def test_nested_variant_content_is_never_accepted(self):
        note=ET.Element('note',n='1');ET.SubElement(note,'reading').text='variant'
        self.assertFalse(reviewed_plain_note('Gen.2.18',note,'0526e5c9a5fb4d907847645f954ed3d1268fa69decbd872056cedd2668d86449'))

    def test_exact_reviewed_qere_is_separate_and_fails_closed(self):
        ns='{http://www.bibletechnologies.net/2003/OSIS/namespace}'
        # Public source packet lets this check run without a private upstream cache.
        import json
        packet=pathlib.Path(__file__).resolve().parents[1]/'data/model-reviews/v0.4.38/genesis8-15-19-source-packet.json'
        source=next(v for v in json.loads(packet.read_text(encoding='utf8')) if v['id']=='Gen.8.17')
        verse=ET.fromstring(source['raw_xml']);note=verse.find(ns+'note');digest=source['source_file_sha256']
        saved=reviewed_variant_note('Gen.8.17',note,digest)
        self.assertEqual(saved['ketiv'],'הוצא');self.assertEqual(saved['qere'],'הַיְצֵ֣א')
        self.assertFalse(reviewed_plain_note('Gen.8.17',note,digest))
        self.assertIsNone(reviewed_variant_note('Gen.8.18',note,digest))
        self.assertIsNone(reviewed_variant_note('Gen.8.17',note,'changed'))
        note.find(ns+'rdg').find(ns+'w').text='changed'
        self.assertIsNone(reviewed_variant_note('Gen.8.17',note,digest))

if __name__=='__main__':unittest.main()
