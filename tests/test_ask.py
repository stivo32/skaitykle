# This file has been created with the assistance of an AI tool.
import copy
import unittest
from pathlib import Path

from ltbook import ask
from ltbook.morph import Morph

MORPH = Morph(Path(__file__).parent.parent / "dictionary")
TEXT = "Jis neteko mamos perdaug anksti."


def answer_for(request):
    sentences = []
    for s in request["sentences"]:
        words = []
        for w in s["words"]:
            word = {"i": w["i"], "ru": "слово"}
            if "options" in w:
                word["p"] = 0
            if w.get("unknown"):
                word |= {"lemma": w["w"], "gram": "наречие"}
            words.append(word)
        sentences.append({"id": s["id"], "ru": "Он слишком рано потерял маму.", "literal": "Он лишился мамы.",
                          "words": words, "phrases": []})
    return {"sentences": sentences}


class AskTest(unittest.TestCase):
    def setUp(self):
        self.request = ask.request([("1-1-1", TEXT)], "Prieš tai.", MORPH)
        self.sentence = self.request["sentences"][0]
        self.answer = answer_for(self.request)
        self.reply = self.answer["sentences"][0]

    def index(self, form):
        return next(w["i"] for w in self.sentence["words"] if w["w"] == form)

    def test_only_ambiguous_words_carry_options(self):
        self.assertEqual(self.sentence["words"][0], {"i": 0, "w": "Jis"})
        self.assertEqual(self.sentence["words"][self.index("mamos")]["options"], [
            "mama NOUN|Case=Gen|Gender=Fem|Number=Sing", "mama NOUN|Case=Nom|Gender=Fem|Number=Plur"])
        self.assertEqual(self.sentence["words"][self.index("perdaug")], {"i": 3, "w": "perdaug", "unknown": True})
        self.assertEqual(self.request["context"], "Prieš tai.")

    def test_good_answer(self):
        self.assertEqual(ask.problems(self.request, self.answer), {})

    def test_problems(self):
        mamos, perdaug = self.index("mamos"), self.index("perdaug")

        def drop_word(r): r["words"].pop()
        def repeat_word(r): r["words"].append(r["words"][0])
        def bad_option(r): r["words"][mamos]["p"] = 7
        def no_option(r): del r["words"][mamos]["p"]
        def no_gram(r): del r["words"][perdaug]["gram"]
        def rejected_without_gram(r): r["words"][mamos]["p"] = -1
        def english(r): r["ru"] = "He lost his mother too early."
        def empty(r): r["ru"] = ""
        def empty_word(r): r["words"][0]["ru"] = " "
        def bad_phrase(r): r["phrases"] = [{"words": [0, 99], "ru": "что-то"}]

        for spoil in (drop_word, repeat_word, bad_option, no_option, no_gram, rejected_without_gram,
                      english, empty, empty_word, bad_phrase):
            with self.subTest(spoil.__name__):
                answer = copy.deepcopy(self.answer)
                spoil(answer["sentences"][0])
                self.assertEqual(list(ask.problems(self.request, answer)), ["1-1-1"])

    def test_unpack(self):
        packed = {"sentences": [{"id": "1-1-1", "ru": "Он.", "words": ["0 он", "1/0 лишился", "2/-1 мамы, матери", "лишнее"],
                                 "notes": [{"i": 2, "lemma": "mama", "gram": "сущ.", "unsure": True}, {"i": 9, "why": "x"}]}]}
        self.assertEqual(ask.unpack(packed), {"sentences": [{
            "id": "1-1-1", "ru": "Он.", "literal": "", "phrases": [],
            "words": [{"i": 0, "ru": "он"}, {"i": 1, "ru": "лишился", "p": 0},
                      {"i": 2, "ru": "мамы, матери", "p": -1, "lemma": "mama", "gram": "сущ.", "unsure": True}]}]})

    def test_unpack_keeps_literal_and_phrases(self):
        phrase = {"words": [0, 1], "ru": "а"}
        packed = {"sentences": [{"id": "1", "ru": "а", "literal": "б", "words": [], "phrases": [phrase]}]}
        self.assertEqual(ask.unpack(packed)["sentences"][0], {
            "id": "1", "ru": "а", "literal": "б", "words": [], "phrases": [phrase]})

    def test_numbers_and_abbreviations_need_no_grammar(self):
        request = ask.request([("1-1-1", "Sausio 2 d. koncertas.")], "", MORPH)
        self.assertEqual([w["w"] for w in request["sentences"][0]["words"] if w.get("unknown")], [])
        answer = answer_for(request)
        self.assertEqual(ask.problems(request, answer), {})
        words = ask.words(request["sentences"][0], answer["sentences"][0], MORPH)
        self.assertEqual(words[1], {"ru": "слово", "lemma": "", "gram": ""})

    def test_missing_sentence(self):
        self.assertEqual(list(ask.problems(self.request, {"sentences": []})), ["1-1-1"])

    def test_short_foreign_sentence_is_not_a_language_error(self):
        request = ask.request([("1-1-1", "Vilnius Park Plaza.")], "", MORPH)
        answer = answer_for(request)
        answer["sentences"][0]["ru"] = "Vilnius Park Plaza."
        self.assertEqual(ask.problems(request, answer), {})

    def test_words_take_grammar_from_dictionary(self):
        mamos = self.index("mamos")
        self.reply["words"][0]["why"] = "подлежащее"
        words = ask.words(self.sentence, self.reply, MORPH)
        self.assertEqual(words[0], {"ru": "слово", "lemma": "jis", "why": "подлежащее",
                                    "ud": "PRON|Case=Nom|Gender=Masc|Number=Sing"})
        self.assertEqual(words[mamos]["ud"], "NOUN|Case=Gen|Gender=Fem|Number=Sing")

    def test_words_from_model_are_unsure(self):
        mamos, perdaug = self.index("mamos"), self.index("perdaug")
        self.reply["words"][mamos] |= {"p": -1, "lemma": "mama", "gram": "сущ."}
        words = ask.words(self.sentence, self.reply, MORPH)
        self.assertEqual(words[mamos], {"ru": "слово", "lemma": "mama", "gram": "сущ.", "unsure": True})
        self.assertTrue(words[perdaug]["unsure"])
        self.assertNotIn("unsure", words[0])

    def test_model_doubt_is_kept(self):
        self.reply["words"][0]["unsure"] = True
        self.assertTrue(ask.words(self.sentence, self.reply, MORPH)[0]["unsure"])

    def test_numbers_abbreviations_and_names_are_not_unsure(self):
        request = ask.request([("1-1-1", "Nuo 1993 m. Švč. Mergelės ir Park Smith.")], "", MORPH)
        words = ask.words(request["sentences"][0], answer_for(request)["sentences"][0], MORPH)
        self.assertFalse([w for w in words if w.get("unsure")])

    def test_only_broken_words_are_unsure(self):
        self.reply["words"][1]["ru"] = ""
        words = ask.words(self.sentence, self.reply, MORPH)
        self.assertEqual([i for i, w in enumerate(words) if w.get("unsure")], [1, self.index("perdaug")])

    def test_translation_in_another_language_marks_every_word(self):
        self.reply["ru"] = "He lost his mother too early."
        self.assertTrue(all(w["unsure"] for w in ask.words(self.sentence, self.reply, MORPH)))

    def test_missing_words_are_unsure(self):
        self.reply["words"] = [{"i": self.index("mamos"), "ru": "маму", "p": 9}]
        words = ask.words(self.sentence, self.reply, MORPH)
        self.assertEqual(len(words), len(self.sentence["words"]))
        self.assertEqual(words[self.index("mamos")]["ru"], "маму")
        self.assertTrue(all(w["unsure"] for w in words))

    def test_line_without_words_needs_no_translation(self):
        request = ask.request([("1-1-1", "* * *")], "", MORPH)
        reply = {"id": "1-1-1", "ru": "", "literal": "", "words": [], "phrases": []}
        self.assertEqual(ask.problems(request, {"sentences": [reply]}), {})

    def test_missing_answer_keeps_words(self):
        words = ask.words(self.sentence, None, MORPH)
        self.assertEqual(len(words), 5)
        self.assertEqual({(w["ru"], w["unsure"]) for w in words}, {("", True)})


if __name__ == "__main__":
    unittest.main()
