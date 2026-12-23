# This file has been created with the assistance of an AI tool.
# shortcut: the two prefix rules (te-, tesi-) are ignored, add them if such forms turn up unparsed
import re
from collections import defaultdict
from pathlib import Path

NEEDAFFIX = "30001"


class Morph:
    def __init__(self, folder):
        flags, tags, self.rules = [], [], defaultdict(list)
        for line in (Path(folder) / "lt_LT.aff").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "AF":
                flags.append(frozenset(parts[1].split(",")))
            elif parts[0] == "AM":
                tags.append(" ".join(parts[1:]))
            elif parts[0] == "SFX" and len(parts) >= 5:
                _, flag, strip, add, condition, *morph = parts
                add, _, cont = add.partition("/")
                self.rules["" if add == "0" else add].append((
                    flag, "" if strip == "0" else strip, flags[int(cont)] if cont else frozenset(),
                    None if condition == "." else re.compile(condition + "$"),
                    tags[int(morph[0])] if morph else "",
                ))
        self.words = defaultdict(list)
        for line in (Path(folder) / "lt_LT.dic").read_text(encoding="utf-8").splitlines()[1:]:
            entry, _, morph = line.partition("\t")
            word, _, alias = entry.strip().partition("/")
            self.words[word].append((flags[int(alias)] if alias else frozenset(),
                                     tags[int(morph)] if morph.strip() else ""))

    def _derive(self, form, needed=None, depth=2):
        for own, tag in self.words.get(form, ()):
            if (needed in own) if needed else (NEEDAFFIX not in own):
                yield form, tag
        if not depth:
            return
        for cut in range(len(form) + 1):
            for flag, strip, cont, condition, tag in self.rules.get(form[cut:], ()):
                if (needed not in cont) if needed else (NEEDAFFIX in cont):
                    continue
                base = form[:cut] + strip
                if condition and not condition.search(base):
                    continue
                for lemma, base_tag in self._derive(base, flag, depth - 1):
                    yield lemma, f"{base_tag} {tag}".strip()

    def parse(self, word):
        return sorted({p for form in {word, word.lower()} for p in self._derive(form)})


if __name__ == "__main__":
    morph = Morph(Path(__file__).parent / "hunspell-lt")
    for word, lemma, tag in [
        ("lauki", "laukti", "Indic_Pres_Sg_II"), ("mėgdavo", "mėgti", "PastFreq_III"),
        ("pagalbos", "pagalba", "Sg_Gen"), ("netekęs", "netekti", "Part_Act_Past"),
    ]:
        assert any(l == lemma and tag in t for l, t in morph.parse(word)), (word, morph.parse(word))
    assert not morph.parse("užgauliti")
    print("ok")
