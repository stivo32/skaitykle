# This file has been created with the assistance of an AI tool.
import unittest
from pathlib import Path

from ltbook.morph import Morph, Parse

MORPH = Morph(Path(__file__).parent.parent / "dictionary")

EXPECTED = {
    "lauki": ("laukti", "VERB|Mood=Ind|Number=Sing|Person=2|Tense=Pres"),
    "pagalbos": ("pagalba", "NOUN|Case=Gen|Gender=Fem|Number=Sing"),
    "mėgdavo": ("mėgti", "VERB|Aspect=Hab|Mood=Ind|Person=3|Tense=Past"),
    "netekęs": ("netekti", "VERB|Case=Nom|Gender=Masc|Number=Sing|Tense=Past|VerbForm=Part|Voice=Act"),
    "skaitydamas": ("skaityti", "VERB|Gender=Masc|Number=Sing|VerbForm=Conv"),
    "geresnis": ("geras", "ADJ|Case=Nom|Degree=Cmp|Gender=Masc|Number=Sing"),
}


class MorphTest(unittest.TestCase):
    def test_expected_parses(self):
        for word, parse in EXPECTED.items():
            with self.subTest(word):
                self.assertIn(Parse(*parse), MORPH.parses(word))

    def test_no_vocative_when_common_form_exists(self):
        self.assertFalse(any("Case=Voc" in p.ud for p in MORPH.parses("mamos")))

    def test_vocative_is_offered_when_no_nominative_looks_the_same(self):
        for word in ("Tėve", "Vaike", "Pone", "Mamyte"):
            with self.subTest(word):
                self.assertTrue(any("Case=Voc" in p.ud for p in MORPH.parses(word)))

    def test_no_duplicates(self):
        self.assertEqual(len(MORPH.parses("namai")), len(set(MORPH.parses("namai"))))

    def test_stress_mark_and_capital(self):
        self.assertTrue(MORPH.parses("mama"))
        self.assertEqual(MORPH.parses("Ma\u0301ma"), MORPH.parses("mama"))

    def test_unknown(self):
        self.assertEqual(MORPH.parses("užgauliti"), [])

    def test_every_dictionary_tag_is_mapped(self):
        self.assertEqual(MORPH.unmapped_tags(), set())


if __name__ == "__main__":
    unittest.main()
