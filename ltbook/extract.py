# This file has been created with the assistance of an AI tool.
import posixpath
import re
import unicodedata
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree

HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
BLOCKS = HEADINGS | {"p", "li", "blockquote"}
CONTAINERS = {"div", "section", "body"}
SKIP = {"script", "style", "head"}


class SourceError(Exception):
    pass


@dataclass
class Paragraph:
    kind: str
    text: str


@dataclass
class Chapter:
    n: int
    title: str
    paragraphs: list[Paragraph]


@dataclass
class Source:
    id: str
    title: str
    author: str
    source: str
    chapters: list[Chapter]


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text.replace("\u00ad", ""))).strip()


class _Blocks(HTMLParser):
    def __init__(self, start, loose):
        super().__init__()
        self.loose = loose
        self.start, self.containers, self.skip = start, [], 0
        self.kind, self.buffer, self.found = None, [], []

    def flush(self):
        text = clean("".join(self.buffer))
        if self.kind and text:
            self.found.append(Paragraph(self.kind, text))
        self.kind, self.buffer = None, []

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if tag in SKIP:
            self.skip += 1
        elif tag in CONTAINERS:
            self.flush()
            self.containers.append(self.start(tag, classes))
        elif tag == "br":
            self.buffer.append(" ")
        elif tag in BLOCKS and (any(self.containers) or self.start(tag, classes)):
            self.flush()
            self.kind = "h" if tag in HEADINGS else "p"

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in CONTAINERS and self.containers:
            self.flush()
            self.containers.pop()
        elif tag in BLOCKS:
            self.flush()

    def handle_data(self, data):
        if self.skip:
            return
        if self.loose and not self.kind and any(self.containers) and data.strip():
            self.kind = "p"
        if self.kind:
            self.buffer.append(data)


def blocks(html: str, start: Callable[[str, list[str]], bool], loose: bool = False) -> list[Paragraph]:
    parser = _Blocks(start, loose)
    parser.feed(html)
    parser.close()
    parser.flush()
    return parser.found


def from_delfi(url: str, html: str) -> Source:
    if re.search(r'"isAccessibleForFree"\s*:\s*"?false', html, re.IGNORECASE):
        raise SourceError("Статья платная: на странице только её начало. Сохраните текст в файл .txt.")
    found = blocks(html, lambda tag, classes: "fragment-html" in classes or "article-info__title" in classes)
    if len(found) < 2 or found[0].kind != "h":
        raise SourceError("Не удалось найти текст статьи: похоже, изменилась разметка Delfi. Сохраните текст в файл .txt.")
    address = urlsplit(url)
    link = f"https://{address.netloc}{address.path}"
    return Source(link, found[0].text, "", link, [Chapter(1, found[0].text, found)])


def from_text(name: str, data: bytes) -> Source:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1257", errors="replace")
    text = text.replace("\r\n", "\n").strip()
    if re.search(r"\n\s*\n", text):
        chunks = re.split(r"\n\s*\n|(?<=[.?!…:;“”\"»)])[ \t]*\n", text)
    else:
        chunks = text.split("\n")
    paragraphs = [Paragraph("p", c) for c in map(clean, chunks) if c]
    if not paragraphs:
        raise SourceError(f"В файле {name} нет текста.")
    title = Path(name).stem
    return Source(name, title, "", name, [Chapter(1, title, paragraphs)])


def _tags(root, name: str) -> list:
    return [e for e in root.iter() if isinstance(e.tag, str) and e.tag.rpartition("}")[2] == name]


def _text(element) -> str:
    return clean("".join(element.itertext()))


def _target(base: str, href: str) -> str:
    return posixpath.normpath(posixpath.join(posixpath.dirname(base), unquote(href.partition("#")[0])))


def _toc(archive: zipfile.ZipFile, items: dict[str, dict]) -> dict[str, str]:
    titles = {}
    for item in items.values():
        nav = "nav" in item["properties"].split()
        if (not nav and item["type"] != "application/x-dtbncx+xml") or item["path"] not in archive.namelist():
            continue
        try:
            root = ElementTree.fromstring(archive.read(item["path"]))
        except ElementTree.ParseError:
            continue
        if nav:
            links = [(a.get("href", ""), _text(a)) for a in _tags(root, "a")]
        else:
            links = [(c.get("src", ""), _text(label)) for point in _tags(root, "navPoint")
                     for c, label in zip(_tags(point, "content")[:1], _tags(point, "navLabel")[:1])]
        for href, title in links:
            if title:
                titles.setdefault(_target(item["path"], href), title)
    return titles


def _read_epub(archive: zipfile.ZipFile, name: str) -> Source:
    container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
    opf = _tags(container, "rootfile")[0].get("full-path")
    package = ElementTree.fromstring(archive.read(opf))
    items = {i.get("id"): {"path": _target(opf, i.get("href", "")), "type": i.get("media-type", ""),
                           "properties": i.get("properties", "")} for i in _tags(package, "item")}
    spine = [items[r.get("idref")] for r in _tags(package, "itemref") if r.get("idref") in items]
    documents = [i["path"] for i in spine if "nav" not in i["properties"].split() and i["path"] in archive.namelist()]

    if "META-INF/encryption.xml" in archive.namelist():
        encrypted = {unquote(r.get("URI", "")) for r in
                     _tags(ElementTree.fromstring(archive.read("META-INF/encryption.xml")), "CipherReference")}
        if encrypted & set(documents):
            raise SourceError("Книга защищена (DRM), её текст прочитать нельзя.")

    titles, chapters = _toc(archive, items), []
    for document in documents:
        html = archive.read(document).decode("utf-8-sig", errors="replace")
        paragraphs = blocks(html, lambda tag, classes: tag == "body", loose=True)
        if paragraphs:
            n = len(chapters) + 1
            heading = paragraphs[0].text if paragraphs[0].kind == "h" else f"Глава {n}"
            chapters.append(Chapter(n, titles.get(document, heading), paragraphs))
    if not chapters:
        raise SourceError(f"В книге {name} нет текста.")

    identifiers = _tags(package, "identifier")
    main = [i for i in identifiers if i.get("id") == package.get("unique-identifier")] or identifiers
    title = next(map(_text, _tags(package, "title")), "") or Path(name).stem
    author = ", ".join(filter(None, map(_text, _tags(package, "creator"))))
    return Source(next(map(_text, main), "") or name, title, author, name, chapters)


def from_epub(path: Path) -> Source:
    try:
        with zipfile.ZipFile(path) as archive:
            return _read_epub(archive, path.name)
    except (zipfile.BadZipFile, KeyError, IndexError, ElementTree.ParseError) as error:
        raise SourceError(f"Файл {path.name} не читается как EPUB.") from error


def load(argument: str, work: Path | None = None) -> Source:
    if re.match(r"https?://", argument):
        host = urlsplit(argument).hostname or ""
        if host != "delfi.lt" and not host.endswith(".delfi.lt"):
            raise SourceError("По ссылке читаются только статьи Delfi. Сохраните текст в файл .txt.")
        request = urllib.request.Request(argument, headers={"User-Agent": "Mozilla/5.0"})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return from_delfi(argument, response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError) as error:
            raise SourceError(f"Не удалось открыть страницу: {error}") from error
    path = Path(argument)
    if not path.is_file():
        raise SourceError(f"Файл не найден: {argument}")
    if path.suffix.lower() == ".epub":
        return from_epub(path)
    if path.suffix.lower() == ".pdf":
        from ltbook.scan import from_pdf  # scan.py builds on the types of this module.
        return from_pdf(path, work=work)
    if path.suffix.lower() != ".txt":
        raise SourceError("Читаются только файлы .txt, .epub и .pdf.")
    return from_text(path.name, path.read_bytes())
