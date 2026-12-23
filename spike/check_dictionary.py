# This file has been created with the assistance of an AI tool.
# Throwaway report: python check_dictionary.py <article.txt> <result.json>...
import json
import re
import sys
from collections import Counter
from pathlib import Path

from compare_models import WORD
from lt_morph import Morph

CASES = {
    "Nom": r"\bим\. п|именит", "Gen": r"\bрод\. п|родит", "Dat": r"\bдат\. п|\bдател", "Acc": r"\bвин\. п|винит",
    "Inst": r"\bтвор\. п|творит", "Loc": r"\bместн\. п|местн", "Voc": r"зват",
}

SAME_LEMMA = {"ji": "jis", "žmonės": "žmogus", "mėgstamiausias": "mėgstamas"}


def cases(tag):
    return {c for c in CASES if re.search(rf"(_|:){c}(_|$|\s)", tag)}


def common(parses):
    return [p for p in parses if not re.search(r"_Voc|_rare|_deprecated|_Il\b|_Dual", p[1])] or parses


def coverage(morph, text):
    words = WORD.findall(text)
    kinds, missing = Counter(), Counter()
    for word in words:
        parses = common(morph.parse(word))
        kinds["none" if not parses else "one" if len(parses) == 1 else "several"] += 1
        if not parses:
            missing[word] += 1
    print(f"words {len(words)}: " + ", ".join(f"{k} {n} ({n / len(words):.0%})" for k, n in kinds.items()))
    print("missing:", ", ".join(missing))


def check_model(morph, path):
    data = json.loads(path.read_text(encoding="utf-8"))
    answer = {s["id"]: s for s in data["reply"]["structured_output"]["sentences"]}
    checked, issues = 0, []
    for sentence in data["input"]:
        for w in answer[sentence["id"]]["words"]:
            form = sentence["words"][str(w["i"])]
            parses = morph.parse(form)
            if not parses:
                continue
            checked += 1
            lemma = SAME_LEMMA.get(w["lemma"].lower(), w["lemma"].lower().rstrip("."))
            matching = [t for l, t in parses if l.lower() in (lemma, "ne" + lemma)]
            if not matching:
                issues.append(f"{sentence['id']} {form}: lemma {w['lemma']}, dictionary {sorted({l for l, _ in parses})}")
                continue
            named = {c for c, pattern in CASES.items() if re.search(pattern, w["gram"].lower())}
            known = set().union(*map(cases, matching))
            if "предлог" not in w["gram"] and named and known and not named & known:
                issues.append(f"{sentence['id']} {form}: case {named}, dictionary {known}")
    print(f"\n{path.stem}: checked {checked}, mismatches {len(issues)}")
    print("\n".join("  " + i for i in issues))


if __name__ == "__main__":
    dictionary = Morph(Path(__file__).parent / "hunspell-lt")
    coverage(dictionary, Path(sys.argv[1]).read_text(encoding="utf-8"))
    for name in sys.argv[2:]:
        check_model(dictionary, Path(name))
