# This file has been created with the assistance of an AI tool.
import hashlib
import html
import os
import re
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ltbook.extract import Chapter, Paragraph, Source, SourceError, clean
from ltbook.files import load_json, save_json

# Scanner apps write any page size into a PDF, so the long side is set in pixels, not in dpi.
LONG_SIDE = "2400"
# Page orientation is detected. The local (Sauvola) threshold keeps text readable in shadows on photos.
TESSERACT = ["-l", "lit", "--psm", "1", "-c", "thresholding_method=2"]
MIN_SLOPE, MAX_SLOPE = 0.004, 0.3
MIN_CONFIDENCE = 50
PAGE_SECONDS = 180
# Each page takes about 150 MB, and the bot service may use 1 GB.
WORKERS = 2
CHAPTER_PAGES = 10
SENTENCE_END = re.compile(r"[.?!…:;][“”\"»)]*$")


def _run(*command: str) -> str:
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                timeout=PAGE_SECONDS, env=os.environ | {"OMP_THREAD_LIMIT": "1"})
    except FileNotFoundError as error:
        raise SourceError(f"Для PDF нужна программа {command[0]}. Как её поставить, написано в docs/SETUP.md.") from error
    except subprocess.TimeoutExpired as error:
        raise SourceError(f"Страница PDF обрабатывалась дольше {PAGE_SECONDS // 60} минут.") from error
    if result.returncode:
        reason = (result.stderr.strip().splitlines() or ["без объяснения"])[-1]
        if "password" in result.stderr.lower():
            reason = "файл защищён паролем"
        raise SourceError(f"PDF не прочитан, {command[0]}: {reason}")
    return result.stdout


def _count(path: Path) -> int:
    found = re.search(r"^Pages:\s*(\d+)", _run("pdfinfo", str(path)), re.MULTILINE)
    if not found:
        raise SourceError(f"В файле {path.name} не найдены страницы.")
    return int(found[1])


def _read_pgm(path: Path) -> tuple[int, bytes]:
    data = path.read_bytes()
    header = re.match(rb"P5\s+(\d+)\s+\d+\s+255\s", data)
    if not header:
        raise SourceError("Страница PDF не превратилась в картинку.")
    return int(header[1]), data[header.end():]


def _save_pgm(path: Path, width: int, pixels: bytes) -> None:
    path.write_bytes(b"P5 %d %d 255\n" % (width, len(pixels) // width) + pixels)


def _turn(width: int, pixels: bytes, angle: int) -> tuple[int, bytes]:
    """Turns the page clockwise by 90, 180 or 270 degrees."""
    if angle == 180:
        return width, pixels[::-1]
    columns = [pixels[x::width] for x in range(width)]
    rows = [c[::-1] for c in columns] if angle == 90 else columns[::-1]
    return len(pixels) // width, b"".join(rows)


def _shift(width: int, pixels: bytes, slope: float) -> bytes:
    """Moves each row sideways in proportion to its distance from the middle row."""
    height, rows = len(pixels) // width, []
    for y in range(height):
        row, by = pixels[y * width:(y + 1) * width], round(slope * (y - height / 2))
        by = max(-width, min(width, by))
        # Repeating the edge pixels would draw stripes that Tesseract takes for letters.
        rows.append(row[:by][::-1] + row[:width - by] if by >= 0 else row[-by:] + row[by:][::-1])
    return b"".join(rows)


def _level(width: int, pixels: bytes, slope: float) -> tuple[int, bytes]:
    """Levels lines that go down by `slope` pixels for each pixel to the right."""
    height, columns = len(pixels) // width, b"".join(pixels[x::width] for x in range(width))
    columns = _shift(height, columns, -slope)
    return width, _shift(width, b"".join(columns[y::height] for y in range(height)), slope)


def _tilt(hocr: str) -> tuple[int, float]:
    """Returns the page turn in degrees and the slope of its lines, weighted by line length."""
    turns, slopes = Counter(), []
    for title in re.findall(r"class='ocr_\w+'[^>]*title=\"(bbox [^\"]*(?:baseline|textangle)[^\"]*)\"", hocr):
        left, top, right, bottom = map(int, re.match(r"bbox (\d+) (\d+) (\d+) (\d+)", title).groups())
        size = max(right - left, bottom - top)
        angle = re.search(r"textangle (\d+)", title)
        turns[int(angle[1]) % 360 if angle else 0] += size
        slope = re.search(r"baseline (-?[\d.]+)", title)
        if slope:
            slopes.append((float(slope[1]), size))
    turn = turns.most_common(1)[0][0] if turns else 0
    half, slope = sum(size for _, size in slopes) / 2, 0.0
    for slope, size in sorted(slopes):
        half -= size
        if half <= 0:
            break
    return turn if turn in (90, 180, 270) else 0, slope


def _text(hocr: str) -> str:
    """Returns the lines, with an empty line between paragraphs, without the ones Tesseract itself doubts."""
    result = []
    for paragraph in hocr.split("class='ocr_par'")[1:]:
        lines = []
        for line in re.split(r"class='ocr_(?:line|header|caption|textfloat)'", paragraph)[1:]:
            words = [(html.unescape(re.sub(r"<[^>]+>", "", text)).strip(), int(sure)) for sure, text in
                     re.findall(r"class='ocrx_word'[^>]*x_wconf (\d+)[^>]*>(.*?)</span>", line, re.DOTALL)]
            words = [w for w in words if w[0]]
            # Shadows and page edges turn into lines of random letters.
            if words and sum(sure for _, sure in words) >= MIN_CONFIDENCE * len(words):
                lines.append(" ".join(text for text, _ in words))
        if lines:
            result.append("\n".join(lines))
    return "\n\n".join(result)


def _recognize(path: Path, page: int) -> str:
    with tempfile.TemporaryDirectory() as folder:
        image = Path(folder) / "page.pgm"
        _run("pdftoppm", "-f", str(page), "-l", str(page), "-singlefile", "-scale-to", LONG_SIDE, "-gray",
             str(path), str(image.with_suffix("")))
        # On a tilted page Tesseract reads the words but mixes up the lines, so the page is levelled and read again.
        for last in (False, False, True):
            _run("tesseract", str(image), str(image.with_suffix("")), *TESSERACT, "hocr")
            hocr = image.with_suffix(".hocr").read_text(encoding="utf-8")
            turn, slope = _tilt(hocr)
            if last or not (turn or MIN_SLOPE < abs(slope) < MAX_SLOPE):
                break
            width, pixels = _read_pgm(image)
            _save_pgm(image, *(_turn(width, pixels, turn) if turn else _level(width, pixels, slope)))
        return _text(hocr)


def _pages(path: Path, max_pages: int | None, work: Path | None) -> list[str]:
    count = _count(path)
    if max_pages and count > max_pages:
        raise SourceError(f"Слишком много страниц: {count}, предел {max_pages}. Подготовьте файл на компьютере.")
    key = hashlib.sha256(path.read_bytes() + " ".join([LONG_SIDE, *TESSERACT]).encode()).hexdigest()[:16]
    saved = work / f"scan-{key}.json" if work else None
    if saved and saved.exists():
        return load_json(saved)
    with ThreadPoolExecutor(WORKERS) as pool:
        pages = list(pool.map(lambda n: _recognize(path, n), range(1, count + 1)))
    if saved:
        save_json(saved, pages)
    return pages


def _header(chunk: str) -> str:
    return " ".join(re.findall(r"[^\W\d_]+", chunk)).casefold()


def _join(first: str, second: str) -> str:
    if re.search(r"\w[-\u00ad¬]$", first) and second[0].islower():
        return first[:-1] + second
    return f"{first} {second}"


def paragraphs(pages: list[str]) -> list[tuple[int, str]]:
    """Returns each paragraph with the number of the page where it starts."""
    split = []
    for page in pages:
        # Page numbers, frames and specks have no letters.
        lines = [clean(line) for line in page.split("\n")]
        lines = [line for line in lines if not line or any(c.isalpha() for c in line)]
        split.append("\n".join(lines).strip("\n").split("\n"))
    edges = Counter(h for lines in split for h in {_header(x) for x in (lines[0], lines[-1]) if x and len(x) <= 80})
    result = []
    for number, lines in enumerate(split, 1):
        if edges[_header(lines[0])] > 1:
            lines = lines[1:]
        if lines and edges[_header(lines[-1])] > 1:
            lines = lines[:-1]
        for chunk in filter(None, re.split(r"\n\n+", "\n".join(lines).strip("\n"))):
            text, *rest = chunk.split("\n")
            for line in rest:
                text = _join(text, line)
            if result and text[0].islower() and not SENTENCE_END.search(result[-1][1]):
                result[-1] = (result[-1][0], _join(result[-1][1], text))
            else:
                result.append((number, text))
    return result


def from_pdf(path: Path, max_pages: int | None = None, work: Path | None = None) -> Source:
    pages = _pages(path, max_pages, work)
    found = paragraphs(pages)
    if not found:
        raise SourceError("На страницах PDF не удалось распознать текст. Переснимите их ровнее и при хорошем свете.")
    if len(pages) <= CHAPTER_PAGES:
        chapters = [Chapter(1, path.stem, [Paragraph("p", text) for _, text in found])]
    else:
        chapters = []
        for first in range(1, len(pages) + 1, CHAPTER_PAGES):
            last = min(first + CHAPTER_PAGES - 1, len(pages))
            texts = [Paragraph("p", text) for page, text in found if first <= page <= last]
            if texts:
                chapters.append(Chapter(len(chapters) + 1, f"Страницы {first}–{last}", texts))
    return Source(path.name, path.stem, "", path.name, chapters)
