# This file has been created with the assistance of an AI tool.
import re

ABBREVIATIONS = {"val", "šv", "švč", "pvz", "kt", "pan", "vad", "gyv", "prof", "dr", "vyr", "plg", "žr", "mln", "mlrd", "tūkst",
                 "nr", "pr", "tel", "proc", "kun", "sav", "aut", "red", "str", "psl", "pav", "sk", "min", "sek", "vnt",
                 "akad", "doc", "kpt", "plk", "inž", "apskr", "mstl", "bul", "skg"}
BOUNDARY = re.compile(r"(?<=[.?!…])[“”\"»)]*\s+(?=(?:[^\w\s]+\s*)*([A-ZĄČĘĖĮŠŲŪŽ]|\d))")
LAST_TOKEN = re.compile(r"(\w+)\.[“”\"»)]*\s*$")
WORD = re.compile(r"(\w[\w\u0300-\u036f]*(?:-\w[\w\u0300-\u036f]*)*)")


def sentences(paragraph: str) -> list[str]:
    result, start = [], 0
    for match in BOUNDARY.finditer(paragraph):
        chunk = paragraph[start:match.end()]
        last = LAST_TOKEN.search(chunk)
        if last:
            token = last[1]
            if token.lower() in ABBREVIATIONS or (len(token) == 1 and token.isalpha()):
                continue
            if token.isdigit() and match[1].isdigit():
                continue
        result.append(chunk)
        start = match.end()
    if paragraph[start:]:
        result.append(paragraph[start:])
    return result


def parts(sentence: str) -> list[str]:
    return WORD.split(sentence)
