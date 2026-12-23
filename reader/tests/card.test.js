// This file has been created with the assistance of an AI tool.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { card, describe } from "../card.js";

const LABELS = {
  "NOUN|Case=Gen|Gender=Fem|Number=Sing": "сущ., ж. р. · родительный, ед. ч.",
  "VERB|Aspect=Hab|Mood=Ind|Person=3|Tense=Past": "глагол · прошедшее многократное, 3 л.",
  "VERB|Mood=Ind|Number=Sing|Person=2|Reflex=Yes|Tense=Pres": "возвратный глагол · настоящее, 2 л., ед. ч.",
  "VERB|Mood=Imp|Number=Sing|Person=2": "глагол · повелительное наклонение, 2 л., ед. ч.",
  "VERB|Mood=Cnd|Person=3": "глагол · сослагательное наклонение, 3 л.",
  "VERB|Case=Nom|Gender=Masc|Number=Sing|Tense=Past|VerbForm=Part|Voice=Act":
    "причастие действ., прошедшее · м. р., именительный, ед. ч.",
  "VERB|Tense=Past|VerbForm=Ger": "деепричастие, прошедшее",
  "VERB|VerbForm=Inf": "глагол, инфинитив",
  "ADJ|Case=Nom|Degree=Cmp|Gender=Masc|Number=Sing": "прил., сравнительная степень · м. р., именительный, ед. ч.",
  "ADP|Case=Gen": "предлог + родительный",
  "ADV": "наречие",
};

test("describe", () => {
  for (const [ud, label] of Object.entries(LABELS)) assert.equal(describe(ud), label);
});

const sentence = {
  parts: ["", "nekreipia", " ", "į", " ", "tai", " 👋🏽 ", "dėmesio", "."],
  words: [
    { ru: "не обращает", lemma: "nekreipti", ud: "VERB|Mood=Ind|Person=3|Tense=Pres" },
    { ru: "на", lemma: "į", ud: "ADP|Case=Acc" },
    { ru: "это", lemma: "tai", gram: "местоимение", unsure: true },
    { ru: "внимания", lemma: "dėmesys", ud: "NOUN|Case=Gen|Gender=Masc|Number=Sing", why: "из-за отрицания" },
  ],
  phrases: [{ words: [0, 1, 3], ru: "не обращает внимания на" }],
};

test("card of a word inside a phrase", () => {
  assert.deepEqual(card(sentence, 3), {
    phrase: { text: "nekreipia į … dėmesio", ru: "не обращает внимания на" },
    word: "dėmesio", ru: "внимания", lemma: "dėmesys",
    grammar: "сущ., м. р. · родительный, ед. ч.", why: "из-за отрицания", unsure: false,
  });
});

test("card of a word with grammar from the model", () => {
  const found = card(sentence, 2);
  assert.equal(found.phrase, null);
  assert.equal(found.grammar, "местоимение");
  assert.equal(found.why, "");
  assert.equal(found.unsure, true);
});

test("demo book has a Russian label for every form", { skip: !existsSync("books/demo.ltbook") }, () => {
  const book = JSON.parse(readFileSync("books/demo.ltbook", "utf8"));
  const words = book.chapters.flatMap((c) => c.paragraphs).flatMap((p) => p.sentences).flatMap((s) => s.words);
  for (const { ud } of words) if (ud) assert.match(describe(ud), /^[^a-zA-Z=|]+$/, ud);
});
