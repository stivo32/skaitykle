# This file has been created with the assistance of an AI tool.
# Builds books/demo.ltbook from the saved Sonnet probe, without calling a model.
import json
import re
import shutil
import tempfile
from pathlib import Path

from ltbook.book import prepare
from ltbook.extract import Chapter, Paragraph, Source
from ltbook.morph import Morph

ROOT = Path(__file__).parent.parent
SIGNS = {
    "Case=Nom": r"\bим\. п", "Case=Gen": r"\bрод\. п", "Case=Dat": r"\bдат\. п", "Case=Acc": r"\bвин\. п",
    "Case=Ins": r"\bтвор\. п", "Case=Loc": r"местн\. п", "Gender=Masc": r"м\. р", "Gender=Fem": r"ж\. р",
    "Gender=Neut": r"ср\. р", "Number=Sing": r"ед\. ч", "Number=Plur": r"мн\. ч", "Tense=Pres": r"наст\. вр",
    "Tense=Fut": r"буд\. вр", "Tense=Past": r"прош\.", "Aspect=Hab": r"многокр", "Person=1": r"\b1 л", "Person=2": r"\b2 л",
    "Person=3": r"\b3 л", "Mood=Imp": r"повелит", "VerbForm=Part": r"причастие", "VerbForm=Ger": r"деепричастие",
    "VerbForm=Inf": r"инфинитив", "Voice=Act": r"действ", "Voice=Pass": r"страд", "ADP": r"предлог",
    "PART": r"частица", "CCONJ": r"союз", "ADV": r"наречие", "NOUN": r"сущ", "ADJ": r"прил", "PRON": r"местоимение",
    "PROPN": r"имя собств|фамилия", "NUM": r"числит", "X": r"инициал",
}


def choose(options: list[str], old: dict) -> int | None:
    lemma = {"ji": "jis", "žmonės": "žmogus"}.get(old["lemma"].lower(), old["lemma"].lower().rstrip("."))
    scores = []
    for option in options:
        option_lemma, ud = option.rsplit(" ", 1)
        features = set(ud.split("|"))
        agree = sum(bool(re.search(sign, old["gram"])) == (name in features) for name, sign in SIGNS.items())
        scores.append((option_lemma.lower() in (lemma, "ne" + lemma), agree))
    best = max(scores)
    return scores.index(best) if scores.count(best) == 1 else None


def main():
    probe = json.loads((ROOT / "spike/results/claude-sonnet-5-6-medium.json").read_text(encoding="utf-8"))
    replies = {s["id"]: s for s in probe["reply"]["structured_output"]["sentences"]}
    old = {s["text"]: replies[s["id"]] for s in probe["input"]}
    greeting = "Labas 👋🏽 rytas."
    old[greeting] = {"ru": "Доброе 👋🏽 утро.", "literal": "Доброе утро.", "phrases": [{"ids": [0, 1], "ru": "доброе утро"}],
                     "words": [{"i": 0, "ru": "доброе", "lemma": "labas", "gram": "прил., м. р., ед. ч., им. п.", "why": ""},
                               {"i": 1, "ru": "утро", "lemma": "rytas", "gram": "сущ., м. р., ед. ч., им. п.", "why": ""}]}
    grouped = {}
    for s in probe["input"]:
        grouped.setdefault(s["id"].split("-")[0], []).append(s["text"])
    texts = [greeting, *(" ".join(g) for g in grouped.values())]
    source = Source("demo", "Демо: разговор о маме", "Delfi", "https://www.delfi.lt/", [
        Chapter(1, "Первая часть", [Paragraph("h", "Labas 👋🏽 rytas."), *(Paragraph("p", t) for t in texts[1:4])]),
        Chapter(2, "Вторая часть", [Paragraph("p", t) for t in texts[4:]])])

    def run(request):
        answers = []
        for s in request["sentences"]:
            was, words = old[s["text"]], []
            for word, w in zip(s["words"], was["words"], strict=True):
                new = {"i": word["i"], "ru": w["ru"]}
                if w["why"]:
                    new["why"] = w["why"]
                if "options" in word:
                    choice = choose(word["options"], w)
                    new["p"] = choice or 0
                    if choice is None:
                        new["unsure"] = True
                if word.get("unknown"):
                    new |= {"lemma": w["lemma"], "gram": w["gram"]}
                words.append(new)
            answers.append({"id": s["id"], "ru": was["ru"], "literal": was["literal"], "words": words,
                            "phrases": [{"words": p["ids"], "ru": p["ru"]} for p in was["phrases"]]})
        return {"sentences": answers}, {}

    with tempfile.TemporaryDirectory() as folder:
        path = prepare(source, None, run, Morph(ROOT / "dictionary"), Path(folder))
        (ROOT / "books").mkdir(exist_ok=True)
        shutil.copy(path, ROOT / "books/demo.ltbook")


if __name__ == "__main__":
    main()
