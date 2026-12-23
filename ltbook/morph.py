# This file has been created with the assistance of an AI tool.
# shortcut: the two prefix rules (te-, tesi-) are ignored, add them if such forms turn up unparsed
import re
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

NEEDAFFIX = "30001"
STRESS = {"\u0300", "\u0301", "\u0303"}

POS = {
    "noun": "NOUN", "noun_reflexive": "NOUN", "noun_first_name": "PROPN", "noun_family_name": "PROPN",
    "noun_geographic_name": "PROPN", "noun_proper_name": "PROPN", "adjective": "ADJ", "adverb": "ADV",
    "pronoun": "PRON", "particle": "PART", "conjunction": "CCONJ", "interjection": "INTJ",
    "onomatopoeic": "INTJ", "numeral_cardinal": "NUM", "numeral_ordinal": "NUM|NumType=Ord",
    "numeral_roman": "NUM", "abbreviation": "X|Abbr=Yes", "acronym": "X|Abbr=Yes",
    "preposition_Gen": "ADP|Case=Gen", "preposition_Dat": "ADP|Case=Dat", "preposition_Acc": "ADP|Case=Acc",
    "preposition_Inst": "ADP|Case=Ins", "verb": "VERB", "verb_reflexive": "VERB|Reflex=Yes",
    "verb_negative": "VERB", "verb_reflexive_negative": "VERB|Reflex=Yes",
}
FEATURES = {
    "Nom": "Case=Nom", "Gen": "Case=Gen", "Dat": "Case=Dat", "Acc": "Case=Acc", "Inst": "Case=Ins",
    "Loc": "Case=Loc", "Voc": "Case=Voc", "Il": "Case=Ill",
    "Masc": "Gender=Masc", "Fem": "Gender=Fem", "Neut": "Gender=Neut",
    "Sg": "Number=Sing", "Pl": "Number=Plur", "Coll": "Number=Coll", "Dual": "Number=Dual",
    "I": "Person=1", "II": "Person=2", "III": "Person=3",
    "Indic": "Mood=Ind", "Subj": "Mood=Cnd", "Imper": "Mood=Imp", "Optative": "Mood=Opt",
    "Pres": "Tense=Pres", "Past": "Tense=Past", "Fut": "Tense=Fut", "PastFreq": "Tense=Past|Aspect=Hab",
    "Part": "VerbForm=Part", "HalfPart": "VerbForm=Conv", "Gerund": "VerbForm=Ger", "Inf": "VerbForm=Inf",
    "Supine": "VerbForm=Sup", "Vadv": "VerbForm=Vadv",
    "Act": "Voice=Act", "Pass": "Voice=Pass", "Nec": "Voice=Pass|Mood=Nec",
    "Comp": "Degree=Cmp", "Super": "Degree=Sup", "Def": "Definite=Def",
}
SILENT = {"short", "long", "Short", "possessive", "PlT", "PsForm", "PrForm", "IForm", "none", "Dmn"}
UNCOMMON = {"Il", "Dual", "rare", "deprecated"}


class Parse(NamedTuple):
    lemma: str
    ud: str


def tokens(tag: str) -> list[str]:
    return [t for field in tag.split() if field.startswith("is:") for t in field[3:].split("_")]


def pos_of(tag: str) -> str:
    return next((field[3:] for field in tag.split() if field.startswith("po:")), "")


def to_ud(tag: str) -> str:
    pos, *features = POS.get(pos_of(tag), "X").split("|")
    for token in tokens(tag):
        features += FEATURES.get(token, "").split("|")
    return "|".join([pos, *sorted(set(filter(None, features)))])


def without_stress(word: str) -> str:
    letters = (c for c in unicodedata.normalize("NFD", word) if c not in STRESS)
    return unicodedata.normalize("NFC", "".join(letters))


class Morph:
    def __init__(self, folder: Path):
        flags, self._tags, self._rules = [], [], defaultdict(list)
        for line in (Path(folder) / "lt_LT.aff").read_text(encoding="utf-8").splitlines():
            fields = line.split()
            if not fields:
                continue
            if fields[0] == "AF":
                flags.append(frozenset(fields[1].split(",")))
            elif fields[0] == "AM":
                self._tags.append(" ".join(fields[1:]))
            elif fields[0] == "SFX" and len(fields) >= 5:
                _, flag, strip, add, condition, *morph = fields
                add, _, cont = add.partition("/")
                self._rules["" if add == "0" else add].append((
                    flag, "" if strip == "0" else strip, flags[int(cont)] if cont else frozenset(),
                    None if condition == "." else re.compile(condition + "$"),
                    self._tags[int(morph[0])] if morph else "",
                ))
        self._words = defaultdict(list)
        for line in (Path(folder) / "lt_LT.dic").read_text(encoding="utf-8").splitlines()[1:]:
            entry, _, morph = line.partition("\t")
            word, _, alias = entry.strip().partition("/")
            self._words[word].append((flags[int(alias)] if alias else frozenset(),
                                      self._tags[int(morph)] if morph.strip() else ""))

    def _derive(self, form, needed=None, depth=2):
        for own, tag in self._words.get(form, ()):
            if (needed in own) if needed else (NEEDAFFIX not in own):
                yield form, tag
        if not depth:
            return
        for cut in range(len(form) + 1):
            for flag, strip, cont, condition, tag in self._rules.get(form[cut:], ()):
                if (needed not in cont) if needed else (NEEDAFFIX in cont):
                    continue
                base = form[:cut] + strip
                if condition and not condition.search(base):
                    continue
                for lemma, base_tag in self._derive(base, flag, depth - 1):
                    yield lemma, f"{base_tag} {tag}".strip()

    def parses(self, word: str) -> list[Parse]:
        word = without_stress(word)
        found = {p for form in {word, word.lower()} for p in self._derive(form)}
        nominative = {lemma for lemma, tag in found if "Nom" in tokens(tag)}
        common = {(lemma, tag) for lemma, tag in found if not UNCOMMON & set(tokens(tag))
                  and not ("Voc" in tokens(tag) and lemma in nominative)}
        return sorted({Parse(lemma, to_ud(tag)) for lemma, tag in common or found})

    def unmapped_tags(self) -> set[str]:
        known = FEATURES.keys() | SILENT | UNCOMMON
        used = {t for tag in self._tags for t in tokens(tag)}
        return (used - known) | ({pos_of(tag) for tag in self._tags} - POS.keys() - {""})
