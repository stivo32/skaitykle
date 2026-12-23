// This file has been created with the assistance of an AI tool.
const POS = {
  NOUN: "сущ.", PROPN: "имя собств.", ADJ: "прил.", ADV: "наречие", PRON: "местоимение", NUM: "числ.", VERB: "глагол",
  PART: "частица", CCONJ: "союз", INTJ: "междометие", ADP: "предлог", X: "сокращение",
};
const CASE = {
  Nom: "именительный", Gen: "родительный", Dat: "дательный", Acc: "винительный", Ins: "творительный",
  Loc: "местный", Voc: "звательный", Ill: "иллатив (куда?)",
};
const GENDER = { Masc: "м. р.", Fem: "ж. р.", Neut: "ср. р." };
const NUMBER = { Sing: "ед. ч.", Plur: "мн. ч.", Dual: "двойств. ч.", Coll: "собират." };
const TENSE = { Pres: "настоящее", Past: "прошедшее", Fut: "будущее" };
const MOOD = { Cnd: "сослагательное наклонение", Imp: "повелительное наклонение", Opt: "желательное наклонение" };
const VOICE = { Act: "причастие действ.", Pass: "причастие страд." };
const FORM = { Conv: "полупричастие", Ger: "деепричастие", Inf: "глагол, инфинитив", Sup: "супин", Vadv: "глагольное наречие" };
const DEGREE = { Cmp: "сравнительная степень", Sup: "превосходная степень" };

const join = (...items) => items.filter(Boolean).join(", ");

export function describe(ud) {
  const [pos, ...pairs] = ud.split("|");
  const f = Object.fromEntries(pairs.map((pair) => pair.split("=")));
  if (pos === "ADP") return `предлог + ${CASE[f.Case]}`;

  const tense = f.Tense && (f.Aspect === "Hab" ? "прошедшее многократное" : TENSE[f.Tense]);
  const person = f.Person && `${f.Person} л.`;
  const noun = pos === "NOUN" || pos === "PROPN";
  let head = f.NumType === "Ord" ? "порядковое числ." : POS[pos];
  let tail = join(!noun && GENDER[f.Gender], CASE[f.Case], NUMBER[f.Number]);
  if (noun) head = join(head, GENDER[f.Gender]);
  if (f.VerbForm === "Part") head = join(f.Mood === "Nec" ? "причастие долженствования" : VOICE[f.Voice], tense);
  else if (f.VerbForm) head = join(FORM[f.VerbForm], tense);
  else if (pos === "VERB") {
    if (f.Reflex) head = "возвратный глагол";
    tail = join(MOOD[f.Mood], tense, person, NUMBER[f.Number]);
  }
  head = join(head, DEGREE[f.Degree], f.Definite && "местоименная форма");
  return tail ? `${head} · ${tail}` : head;
}

export function card(sentence, i) {
  const form = (n) => sentence.parts[2 * n + 1];
  const { ru, lemma, ud, gram, why = "", unsure = false } = sentence.words[i];
  const found = sentence.phrases.find((p) => p.words.includes(i));
  let phrase = null;
  if (found) {
    const order = [...found.words].sort((a, b) => a - b);
    const text = order.map((n, k) => (k && n > order[k - 1] + 1 ? "… " : "") + form(n)).join(" ");
    phrase = { text, ru: found.ru };
  }
  return { phrase, word: form(i), ru, lemma, grammar: ud ? describe(ud) : gram, why, unsure };
}
