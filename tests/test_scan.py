# This file has been created with the assistance of an AI tool.
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ltbook import scan
from ltbook.extract import SourceError, load

SAMPLE = Path(__file__).parent / "scan.pdf"
HEAD = "SENELIO EŽERAS"
INSTALLED = all(map(shutil.which, ("pdfinfo", "pdftoppm", "tesseract"))) and "lit" in subprocess.run(
    ["tesseract", "--list-langs"], capture_output=True, text=True).stdout.split()


class ParagraphsTest(unittest.TestCase):
    def texts(self, *pages):
        return [text for _, text in scan.paragraphs(list(pages))]

    def test_lines_and_hyphens_are_joined(self):
        self.assertEqual(self.texts("Senelis ty-\nliai išėjo\nį kiemą.\n\n— Kur? —\npaklausė ji.\f"),
                         ["Senelis tyliai išėjo į kiemą.", "— Kur? — paklausė ji."])

    def test_hyphen_before_a_capital_stays(self):
        self.assertEqual(self.texts("Vilnius-\nKaunas."), ["Vilnius- Kaunas."])

    def test_paragraph_continues_on_the_next_page(self):
        found = scan.paragraphs([f"{HEAD}\n\nKitas krantas pasi-\n\n12\n\f", f"{HEAD}\n\nslėpė rūke.\n\nJi tyli.\n\n13\n\f"])
        self.assertEqual(found, [(1, "Kitas krantas pasislėpė rūke."), (2, "Ji tyli.")])

    def test_headers_with_page_numbers_and_specks_are_dropped(self):
        self.assertEqual(self.texts(f"12 {HEAD}\n\nViena.\n\n|", f"{HEAD} 13\n\nDvi.\n\n. +"), ["Viena.", "Dvi."])

    def test_header_is_dropped_when_glued_to_a_paragraph(self):
        self.assertEqual(self.texts(f"{HEAD}\n\nJis ėjo", f"{HEAD}\nnamo."), ["Jis ėjo namo."])

    def test_empty_page_between(self):
        self.assertEqual(self.texts("Jis ėjo", "", "namo."), ["Jis ėjo namo."])

    def test_single_header_and_repeated_inner_text_stay(self):
        self.assertEqual(self.texts("Skyrius\n\nTaip.\n\nPirma."), ["Skyrius", "Taip.", "Pirma."])
        self.assertEqual(self.texts("Viena.\n\nTaip.\n\nDvi.", "Trys.\n\nTaip.\n\nKeturi.").count("Taip."), 2)

    def test_finished_sentence_is_not_continued(self):
        self.assertEqual(self.texts("Jis tyli.", "ir vėl."), ["Jis tyli.", "ir vėl."])


class TiltTest(unittest.TestCase):
    def line(self, box, extra):
        return f"<span class='ocr_line' id='x' title=\"bbox {box}; {extra}; x_size 40\">"

    def test_tilt(self):
        long, short = self.line("0 0 900 50", "baseline -0.03 1"), self.line("0 0 50 50", "baseline 0.4 1")
        self.assertEqual(scan._tilt(long + short), (0, -0.03))
        self.assertEqual(scan._tilt(self.line("0 0 50 900", "textangle 90") + short), (90, 0.4))
        self.assertEqual(scan._tilt(""), (0, 0.0))

    def test_text_without_doubtful_lines(self):
        def words(*pairs):
            return "".join(f"<span class='ocrx_word' id='w' title='bbox 0 0 1 1; x_wconf {n}'>{w}</span>\n" for w, n in pairs)
        line = "<span class='ocr_line' id='l' title=\"bbox 0 0 1 1\">"
        hocr = (f"<p class='ocr_par' id='p'>{line}{words(('Jis', 95), ('<em>&amp;</em>', 90), ('ji', 20))}</span>"
                f"{line}{words(('eina.', 96))}</span></p><p class='ocr_par' id='q'>{line}{words(('Dz', 30), ('AE', 40))}</span></p>"
                f"<p class='ocr_par' id='r'><span class='ocr_header' id='l'>{words(('Taip.', 90), (' ', 95))}</span></p>")
        self.assertEqual(scan._text(hocr), "Jis & ji\neina.\n\nTaip.")

    def test_turns(self):
        page = b"abcdef"  # abc / def
        self.assertEqual(scan._turn(3, page, 90), (2, b"daebfc"))
        self.assertEqual(scan._turn(3, page, 180), (3, b"fedcba"))
        self.assertEqual(scan._turn(3, page, 270), (2, b"cfbead"))

    def test_level(self):
        width, height, slope = 200, 100, 0.1
        page = bytearray(b"\xff" * width * height)
        for x in range(20, 180):
            page[(40 + round(slope * (x - 100))) * width + x] = 0
        _, level = scan._level(width, bytes(page), slope)
        rows = [y for y in range(height) if 0 in level[y * width:(y + 1) * width]]
        self.assertEqual(len(level), len(page))
        self.assertLessEqual(max(rows) - min(rows), 1)


class PdfTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "Knyga.pdf"
        self.path.write_bytes(b"%PDF")

    def read(self, pages, **options):
        with mock.patch.object(scan, "_count", return_value=len(pages)), \
                mock.patch.object(scan, "_recognize", side_effect=lambda path, n: pages[n - 1]) as recognize:
            return scan.from_pdf(self.path, **options), recognize.call_count

    def test_short_pdf_is_one_chapter(self):
        source, _ = self.read(["Mama laukia."])
        self.assertEqual((source.id, source.title, len(source.chapters)), ("Knyga.pdf", "Knyga", 1))

    def test_long_pdf_is_split_and_a_paragraph_stays_whole(self):
        pages = [f"Puslapis {'abcdefghijklmno'[n]}." for n in range(12)]
        pages[9], pages[10] = "Jis ėjo", "namo.\n\nPabaiga."
        source, _ = self.read(pages)
        self.assertEqual([c.title for c in source.chapters], ["Страницы 1–10", "Страницы 11–12"])
        self.assertEqual(source.chapters[0].paragraphs[-1].text, "Jis ėjo namo.")
        self.assertEqual(source.chapters[1].paragraphs[0].text, "Pabaiga.")

    def test_pages_are_recognized_once(self):
        self.assertEqual(self.read(["Viena.", "Dvi."], work=self.root)[1], 2)
        self.assertEqual(self.read(["Viena.", "Dvi."], work=self.root)[1], 0)

    def test_refusals(self):
        with self.assertRaisesRegex(SourceError, "предел 1"):
            self.read(["Viena.", "Dvi."], max_pages=1)
        with self.assertRaisesRegex(SourceError, "не удалось распознать"):
            self.read([" \n\f"])

    def test_program_errors(self):
        with mock.patch.object(scan.subprocess, "run", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(SourceError, "pdfinfo"):
                scan.from_pdf(self.path)
        with mock.patch.object(scan.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 1)):
            with self.assertRaisesRegex(SourceError, "дольше"):
                scan.from_pdf(self.path)
        locked = subprocess.CompletedProcess([], 1, "", "Command Line Error: Incorrect password\n")
        with mock.patch.object(scan.subprocess, "run", return_value=locked):
            with self.assertRaisesRegex(SourceError, "паролем"):
                scan.from_pdf(self.path)

    @unittest.skipUnless(INSTALLED, "нужны poppler-utils и tesseract-ocr-lit")
    def test_real_scan_with_a_shadow_and_a_turned_page(self):
        texts = [p.text for p in load(str(SAMPLE)).chapters[0].paragraphs]
        self.assertEqual(len(texts), 6)
        self.assertTrue(texts[0].startswith("Vieną ankstyvą rudens rytą senelis atsikėlė anksčiau nei visada ir tyliai išėjo"))
        self.assertIn("kitas krantas visai pasislėpė rūke.", texts[3])
        self.assertTrue(texts[5].endswith("plaukiančioms palei nendres."))


if __name__ == "__main__":
    unittest.main()
