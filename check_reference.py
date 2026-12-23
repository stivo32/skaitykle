# This file has been created with the assistance of an AI tool.
# python check_reference.py books/<книга>.ltbook tests/reference/<список>.json
import json
import sys
from pathlib import Path


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    book, reference = (json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:3])
    found = {}
    for sentences in (p["sentences"] for c in book["chapters"] for p in c["paragraphs"]):
        before = ""
        for sentence in sentences:
            for form, word in zip(sentence["parts"][1::2], sentence["words"], strict=True):
                found.setdefault((before, form), []).append(word)
                before = form
    wrong = missing = 0
    for item in reference:
        words = found.get((item["after"], item["form"]), [])
        place = f"{item['after']} {item['form']}".strip()
        if len(words) != 1:
            missing += 1
            print(f"НЕТ В ТЕКСТЕ ({len(words)}): {place}")
            continue
        word = words[0]
        features = set(word.get("ud", "").split("|"))
        good = word["lemma"] == item["lemma"] and set(item["ud"]) <= features
        wrong += not good
        mark = "ок" if good else "спорно" if item.get("disputed") else "ОШИБКА"
        doubt = ", помечено сомнительным" if word.get("unsure") else ""
        print(f"{mark}: {place} — «{word['ru']}» (ждём: {', '.join(item['ru'])})"
              + ("" if good else f"\n    есть {word['lemma']} {word.get('ud') or word.get('gram')}, "
                                 f"нужно {item['lemma']} {' '.join(item['ud'])}") + doubt)
    print(f"Мест: {len(reference)}, расхождений в разборе: {wrong}, не найдено: {missing}. Переводы сверьте глазами.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
