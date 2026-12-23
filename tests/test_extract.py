# This file has been created with the assistance of an AI tool.
import tempfile
import unittest
import zipfile
from pathlib import Path

from ltbook.extract import SourceError, from_delfi, from_epub, from_text, load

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

    def test_text_with_title_and_single_line_paragraphs(self):
        source = from_text("a.txt", "Antraštė\n\nPirma pastraipa.\nAntra\npastraipa.\n„Trečia!“\nKetvirta.".encode())
        self.assertEqual(texts(source), ["Antraštė", "Pirma pastraipa.", "Antra pastraipa.", "„Trečia!“", "Ketvirta."])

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


CONTAINER = ('<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
             '<rootfile full-path="OPS/book.opf"/></rootfiles></container>')
OPF = """<package xmlns="http://www.idpf.org/2007/opf" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier>other</dc:identifier>
<dc:identifier id="uid">urn:isbn:1</dc:identifier><dc:title>Pasaka</dc:title><dc:creator>Autorė</dc:creator></metadata>
<manifest><item id="cover" href="cover.xhtml" media-type="application/xhtml+xml"/>
<item id="z" href="z%20one.xhtml" media-type="application/xhtml+xml"/>
<item id="a" href="a.xhtml" media-type="application/xhtml+xml"/>
<item id="nav" href="nav.xhtml" properties="nav" media-type="application/xhtml+xml"/>
<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/></manifest>
<spine toc="ncx"><itemref idref="cover"/><itemref idref="nav"/><itemref idref="z"/><itemref idref="a"/></spine></package>"""
NAV = ('<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><body><nav epub:type="toc"><ol>'
       '<li><a href="z%20one.xhtml#x"><span>Pirmas</span></a></li><li><a href="a.xhtml">Antras</a></li></ol></nav></body></html>')
NCX = ('<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/"><navMap><navPoint><navLabel><text>Vienas</text></navLabel>'
       '<content src="z%20one.xhtml"/></navPoint></navMap></ncx>')


def encryption(target):
    return ('<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" xmlns:enc="http://www.w3.org/2001/04/xmlenc#">'
            f'<enc:EncryptedData><enc:CipherData><enc:CipherReference URI="{target}"/></enc:CipherData></enc:EncryptedData></encryption>')


def page(body):
    return f'<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title/></head><body>{body}</body></html>'


def epub(folder, **changes):
    files = {
        "META-INF/container.xml": CONTAINER, "OPS/book.opf": OPF, "OPS/nav.xhtml": NAV, "OPS/toc.ncx": NCX,
        "OPS/cover.xhtml": page('<img src="c.jpg"/>'),
        "OPS/z one.xhtml": page("<h1>Pradžia</h1><p>Bu\u00advo <i>kartą</i> katinas.</p>"),
        "OPS/a.xhtml": page("<div>Jis miegojo.<div>Ilgai.</div></div>"),
    } | changes.pop("files", {})
    path = Path(folder) / "knyga.epub"
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in files.items():
            if content is not None:
                archive.writestr(name, content)
    return path


class EpubTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name

    def read(self, **files):
        return from_epub(epub(self.folder, files=files))

    def test_book(self):
        book = load(str(epub(self.folder)))
        self.assertEqual((book.id, book.title, book.author), ("urn:isbn:1", "Pasaka", "Autorė"))
        self.assertEqual([(c.n, c.title) for c in book.chapters], [(1, "Pirmas"), (2, "Antras")])
        self.assertEqual([p.text for p in book.chapters[0].paragraphs], ["Pradžia", "Buvo kartą katinas."])
        self.assertEqual([p.text for p in book.chapters[1].paragraphs], ["Jis miegojo.", "Ilgai."])

    def test_titles_without_nav(self):
        opf = OPF.replace('properties="nav" ', "").replace('<itemref idref="nav"/>', "")
        book = self.read(**{"OPS/book.opf": opf})
        self.assertEqual([c.title for c in book.chapters], ["Vienas", "Глава 2"])

    def test_encrypted_text(self):
        with self.assertRaisesRegex(SourceError, "защищена"):
            self.read(**{"META-INF/encryption.xml": encryption("OPS/a.xhtml")})

    def test_encrypted_fonts_only(self):
        self.assertEqual(len(self.read(**{"META-INF/encryption.xml": encryption("OPS/f.otf")}).chapters), 2)

    def test_broken_files(self):
        path = Path(self.folder) / "x.epub"
        path.write_bytes(b"ne zip")
        with self.assertRaises(SourceError):
            from_epub(path)
        with self.assertRaises(SourceError):
            self.read(**{"META-INF/container.xml": None})
        with self.assertRaises(SourceError):
            self.read(**{"OPS/z one.xhtml": page(""), "OPS/a.xhtml": page("")})


if __name__ == "__main__":
    unittest.main()
