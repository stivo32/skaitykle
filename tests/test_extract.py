# This file has been created with the assistance of an AI tool.
import unittest

from ltbook.extract import SourceError, from_delfi, from_text, load

URL = "https://www.delfi.lt/a/b-120352437?utm_source=x#c"
FRAGMENT = '<div class="fragment fragment-html">'
PAGE = (
    '<title>x</title><script>var a = "<p>ne</p>";</script><p>meniu</p>'
    '<h1 class="article-info__title">Antraštė</h1>'
    f'<div class="lead">{FRAGMENT}<p>Įvadas.</p></div></div>'
    f'{FRAGMENT}<p>Man <a href="#">reikia</a>\n pa\u00adgalbos.</p></div>{FRAGMENT}<p></p></div>'
    f'{FRAGMENT}<h2>Skyrius</h2></div><div class="banner"><p>reklama</p></div>'
)


def texts(source):
    return [p.text for p in source.chapters[0].paragraphs]


class ExtractTest(unittest.TestCase):
    def test_delfi(self):
        source = from_delfi(URL, PAGE)
        self.assertEqual([(p.kind, p.text) for p in source.chapters[0].paragraphs], [
            ("h", "Antraštė"), ("p", "Įvadas."), ("p", "Man reikia pagalbos."), ("h", "Skyrius")])
        self.assertEqual(source.id, "https://www.delfi.lt/a/b-120352437")
        self.assertEqual(source.title, "Antraštė")

    def test_paid_article(self):
        with self.assertRaisesRegex(SourceError, "платная"):
            from_delfi(URL, PAGE + '<script>{"isAccessibleForFree": false}</script>')

    def test_changed_markup(self):
        with self.assertRaisesRegex(SourceError, "разметка"):
            from_delfi(URL, "<h1>Antraštė</h1><p>Tekstas.</p>")

    def test_other_site(self):
        for url in ("https://www.lrt.lt/a", "https://notdelfi.lt/a"):
            with self.assertRaisesRegex(SourceError, "файл"):
                load(url)

    def test_missing_file(self):
        with self.assertRaisesRegex(SourceError, "не найден"):
            load("nera.txt")

    def test_text_lines(self):
        self.assertEqual(texts(from_text("post.txt", "Viena.\r\nDvi.".encode())), ["Viena.", "Dvi."])

    def test_text_wrapped(self):
        self.assertEqual(texts(from_text("a.txt", "Viena\ndvi.\n\nTrys.".encode())), ["Viena dvi.", "Trys."])

    def test_text_encodings(self):
        for encoding in ("utf-8", "utf-8-sig", "cp1257"):
            with self.subTest(encoding):
                self.assertEqual(texts(from_text("a.txt", "Šalia ąžuolo.".encode(encoding))), ["Šalia ąžuolo."])

    def test_text_identity(self):
        source = from_text("post.txt", b"Labas.")
        self.assertEqual((source.id, source.title), ("post.txt", "post"))

    def test_empty_text(self):
        with self.assertRaises(SourceError):
            from_text("a.txt", b" \n ")


if __name__ == "__main__":
    unittest.main()
