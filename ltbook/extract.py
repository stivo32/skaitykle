# This file has been created with the assistance of an AI tool.
import re
import unicodedata
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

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
    def __init__(self, start):
        super().__init__()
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
            self.containers.pop()
        elif tag in BLOCKS:
            self.flush()

    def handle_data(self, data):
        if self.kind and not self.skip:
            self.buffer.append(data)


def blocks(html: str, start: Callable[[str, list[str]], bool]) -> list[Paragraph]:
    parser = _Blocks(start)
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
    chunks = re.split(r"\n\s*\n", text) if re.search(r"\n\s*\n", text) else text.split("\n")
    paragraphs = [Paragraph("p", c) for c in map(clean, chunks) if c]
    if not paragraphs:
        raise SourceError(f"В файле {name} нет текста.")
    title = Path(name).stem
    return Source(name, title, "", name, [Chapter(1, title, paragraphs)])


def load(argument: str) -> Source:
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
    return from_text(path.name, path.read_bytes())
