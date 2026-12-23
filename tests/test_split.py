# This file has been created with the assistance of an AI tool.
import unittest

from ltbook.split import parts, sentences

CASES = [
    ("Skaudu. Gali galvoti“, – kalbėjo E. Butrimas. Taip.", 3),
    ("Nuo 13 val. urna bus išlydima į Švč. Mergelės Marijos bažnyčią.", 1),
    ("Po šv. Mišių laukia laidotuvės.", 1),
    ("Ji sakydavo: „Neimk į galvą. Gal bus lengviau“. Atrodydavo.", 3),
    ("Kur jis? Čia! Labas 👋🏽 rytas.", 3),
    ("Gimė 1993 m. Vilniuje, t. y. Lietuvoje.", 1),
    ("  Tarpai  viduje. Ir gale. ", 2),
    ("– Ko tu lauki? – paklausė jis. – Nieko...", 2),
    ("👋", 1),
    ("Žr. įsakymą Nr. 5 dėl tvarkos.", 1),
    ("Gedimino pr. 12, tel. 8 600.", 1),
    ("Beveik 5 proc. Lietuvoje, sakė kun. Jonas ir Vilniaus m. sav. Tarybos narys.", 1),
    ("Puiku! 🎉 Kviečiame visus! 👉 Registruokis.", 3),
]


class SplitTest(unittest.TestCase):
    def test_sentences(self):
        for paragraph, count in CASES:
            with self.subTest(paragraph):
                found = sentences(paragraph)
                self.assertEqual(len(found), count, found)
                self.assertEqual("".join(found), paragraph)
                for sentence in found:
                    self.assertEqual("".join(parts(sentence)), sentence)
                    self.assertEqual(len(parts(sentence)) % 2, 1)

    def test_parts_with_emoji(self):
        self.assertEqual(parts("Labas 👋🏽 rytas.")[1::2], ["Labas", "rytas"])

    def test_parts_with_stress_mark(self):
        self.assertEqual(parts("ma\u0301ma yra")[1::2], ["ma\u0301ma", "yra"])

    def test_hyphenated_word(self):
        self.assertEqual(parts("iki 2007-ųjų.")[1::2], ["iki", "2007-ųjų"])


if __name__ == "__main__":
    unittest.main()
