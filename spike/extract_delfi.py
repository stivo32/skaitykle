# This file has been created with the assistance of an AI tool.
# shortcut: Delfi markup only, use a generic extractor when a second site is needed
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

BLOCKS = {"h1": "# ", "h2": "## ", "h3": "### ", "p": "", "li": "- "}
SKIP = {"script", "style"}


class DelfiArticle(HTMLParser):
    def __init__(self):
        super().__init__()
        self.divs = []
        self.prefix = None
        self.skip = 0
        self.buf = []
        self.blocks = []

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if tag == "div":
            self.divs.append("fragment-html" in classes)
        elif tag in SKIP:
            self.skip += 1
        elif tag == "br":
            self.buf.append(" ")
        elif tag in BLOCKS and (any(self.divs) or "article-info__title" in classes):
            self.prefix, self.buf = BLOCKS[tag], []

    def handle_endtag(self, tag):
        if tag == "div" and self.divs:
            self.divs.pop()
        elif tag in SKIP:
            self.skip -= 1
        elif tag in BLOCKS and self.prefix is not None:
            text = re.sub(r"\s+", " ", "".join(self.buf)).strip()
            if text:
                self.blocks.append(self.prefix + text)
            self.prefix = None

    def handle_data(self, data):
        if self.prefix is not None and not self.skip:
            self.buf.append(data)


def extract(html):
    parser = DelfiArticle()
    parser.feed(html)
    if len(parser.blocks) < 2:
        raise ValueError("article text not found, the page markup may have changed")
    return "\n\n".join(parser.blocks) + "\n"


def self_check():
    page = (
        '<h1 class="article-info__title">Antraštė</h1><p>meniu</p>'
        '<div class="fragment fragment-html"><p>Man <a href="#">reikia</a>\n pagalbos.</p></div>'
        '<div class="banner"><p>reklama</p></div>'
    )
    assert extract(page) == "# Antraštė\n\nMan reikia pagalbos.\n"


if __name__ == "__main__":
    self_check()
    source, target = map(Path, sys.argv[1:3])
    text = extract(source.read_text(encoding="utf-8"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"{len(text.split())} words, {text.count(chr(10) * 2) + 1} blocks -> {target}")
