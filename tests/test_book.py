# This file has been created with the assistance of an AI tool.
import json
import tempfile
import threading
import unittest
from pathlib import Path

from ltbook.book import prepare
from ltbook.claude_cli import ModelStopped
from ltbook.extract import Chapter, Paragraph, Source, SourceError
from ltbook.morph import Morph
from tests.test_ask import answer_for

MORPH = Morph(Path(__file__).parent.parent / "dictionary")
LONG = "Mama žaidžia šachmatais. " * 40
SHORTER = "Mama žaidžia šachmatais. " * 30


def source(*chapters, id="knyga", title="Knyga: 1?"):
    return Source(id, title, "Autorius", id, [
        Chapter(n, f"Skyrius {n}", [Paragraph("p", t) for t in texts]) for n, texts in chapters])


class BookTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.calls, self.lock = [], threading.Lock()

    def good(self, request):
        with self.lock:
            self.calls.append(request)
        return answer_for(request), {"output_tokens": 10}

    def prepare(self, source, chapters=None, run=None):
        path = prepare(source, chapters, run or self.good, MORPH, self.root, report=lambda text: None)
        return path, json.loads(path.read_text(encoding="utf-8"))

    def test_result_restores_text(self):
        texts = ["Labas 👋🏽 rytas.  Jis neteko mamos!", "„Kur?“ – paklausė ji."]
        path, book = self.prepare(source((1, texts)))
        paragraphs = book["chapters"][0]["paragraphs"]
        self.assertEqual(["".join(x for s in p["sentences"] for x in s["parts"]) for p in paragraphs], texts)
        self.assertEqual([s["id"] for p in paragraphs for s in p["sentences"]], ["1-1-1", "1-1-2", "1-2-1"])
        for p in paragraphs:
            for s in p["sentences"]:
                self.assertEqual(len(s["words"]), len(s["parts"]) // 2)
        self.assertEqual((book["format"], book["id"], book["author"], book["model"]),
                         (1, "knyga", "Autorius", "claude-sonnet-5-6"))
        self.assertEqual(path.suffix, ".ltbook")

    def test_portions_carry_context(self):
        self.prepare(source((1, [LONG, "Ji laukia."])))
        self.assertEqual(sorted(r["context"] for r in self.calls), ["", LONG])

    def test_resume_asks_only_missing(self):
        text = source((1, [SHORTER, SHORTER + "Ji.", SHORTER + "Jis."]))

        def stops(request):
            if self.calls:
                raise ModelStopped("limit")
            return self.good(request)

        with self.assertRaises(ModelStopped):
            prepare(text, None, stops, MORPH, self.root, report=lambda t: None, workers=1)
        self.assertEqual(list(self.root.glob("books/*")), [])
        self.prepare(text)
        self.assertEqual(len(self.calls), 3)

    def test_invalid_answer_is_asked_twice_then_marked(self):
        def bad(request):
            self.good(request)
            return {"sentences": []}, {"output_tokens": 1}

        _, book = self.prepare(source((1, ["Ji laukia."])), run=bad)
        self.assertEqual(len(self.calls), 2)
        self.assertTrue(all(w["unsure"] for w in book["chapters"][0]["paragraphs"][0]["sentences"][0]["words"]))

    def test_failed_portion_is_asked_again_on_the_next_run(self):
        text = source((1, ["Ji laukia."]))
        self.prepare(text, run=lambda request: ({"sentences": []}, {}))
        _, book = self.prepare(text)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(book["chapters"][0]["paragraphs"][0]["sentences"][0]["words"][0]["ru"], "слово")

    def test_worse_repeat_does_not_replace_the_saved_answer(self):
        text = source((1, ["Ji laukia. Jis eina."]))

        def half(request):
            answer = answer_for(request)
            return {"sentences": answer["sentences"][:1]}, {}

        self.prepare(text, run=half)
        _, book = self.prepare(text, run=lambda request: ({"sentences": []}, {}))
        self.assertEqual(book["chapters"][0]["paragraphs"][0]["sentences"][0]["words"][0]["ru"], "слово")

    def test_long_paragraph_is_divided(self):
        _, book = self.prepare(source((1, [LONG * 5])))
        self.assertGreaterEqual(len(self.calls), 5)
        self.assertLessEqual(max(sum(len(s["words"]) for s in r["sentences"]) for r in self.calls), 120)
        found = book["chapters"][0]["paragraphs"]
        self.assertEqual("".join(x for s in found[0]["sentences"] for x in s["parts"]), LONG * 5)

    def test_good_sentences_survive_a_bad_retry(self):
        def half(request):
            self.good(request)
            answer = answer_for(request)
            answer["sentences"] = [answer["sentences"][len(self.calls) - 1]]
            return answer, {}

        _, book = self.prepare(source((1, ["Ji laukia. Jis eina."])), run=half)
        sentences = book["chapters"][0]["paragraphs"][0]["sentences"]
        self.assertFalse([w for s in sentences for w in s["words"] if w.get("unsure")])

    def test_wrong_phrase_numbers_are_dropped(self):
        def bad(request):
            answer = answer_for(request)
            answer["sentences"][0]["phrases"] = [{"words": [9], "ru": "а"}, {"words": [0, 1], "ru": "б"}]
            return answer, {}

        _, book = self.prepare(source((1, ["Ji laukia."])), run=bad)
        self.assertEqual(book["chapters"][0]["paragraphs"][0]["sentences"][0]["phrases"], [{"words": [0, 1], "ru": "б"}])

    def test_chapters_accumulate(self):
        text = source((1, ["Ji laukia."]), (2, ["Jis eina."]), (3, ["Mama."]))
        self.prepare(text, [2])
        path, book = self.prepare(text, [1])
        self.assertEqual([c["n"] for c in book["chapters"]], [1, 2])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(list(self.root.glob("books/*")), [path])

    def test_unknown_chapter(self):
        with self.assertRaisesRegex(SourceError, "1, 2"):
            self.prepare(source((1, ["Ji."]), (2, ["Jis."])), [5])

    def test_same_title_does_not_overwrite_another_text(self):
        first, _ = self.prepare(source((1, ["Ji."]), id="a"))
        second, _ = self.prepare(source((1, ["Jis."]), id="b"))
        self.assertNotEqual(first, second)
        self.assertEqual(self.prepare(source((1, ["Ji."]), id="a"))[0], first)
        self.assertEqual(self.prepare(source((1, ["Jis."]), id="b"))[0], second)


if __name__ == "__main__":
    unittest.main()
