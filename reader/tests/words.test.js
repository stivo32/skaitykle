// This file has been created with the assistance of an AI tool.
import assert from "node:assert/strict";
import { test } from "node:test";
import { card } from "../card.js";
import * as words from "../words.js";

const sentence = (id, form, lemma, ud) => ({
  id, parts: ["", form, "."], ru: "Перевод.", literal: "", words: [{ ru: "перевод", lemma, ud }], phrases: [],
});
const book = (id, source, ...sentences) => ({
  format: 1, id, title: `Книга ${id}`, source, chapters: [{ n: 1, title: "1", paragraphs: [{ kind: "p", sentences }] }],
});
const key = (...word) => words.keyOf(sentence("1-1-1", ...word), 0);

test("only EPUB books have their own list", () => {
  assert.equal(words.groupOf(book("a", "Knyga.EPUB")), "a");
  assert.equal(words.groupOf(book("b", "https://www.delfi.lt/x")), words.POSTS);
  assert.equal(words.groupOf(book("c", "post.txt")), words.POSTS);
  assert.equal(words.titleOf(book("a", "a.epub")), "Книга a");
  assert.equal(words.titleOf(book("b", "b.txt")), words.POSTS_TITLE);
});

test("forms of one word share a key", () => {
  assert.equal(key("sėdinčią", "sėdėti", "VERB|VerbForm=Part"), key("sėdėjo", "sėdėti", "VERB|Tense=Past"));
  assert.equal(key("negrįžo", "negrįžti", "VERB"), key("grįžo", "grįžti", "VERB"));
  assert.notEqual(key("nekenčia", "nekęsti", "VERB"), key("kenčia", "kęsti", "VERB"));
  assert.notEqual(key("kasa", "kasa", "NOUN"), key("kasa", "kasti", "VERB"));
  assert.equal(key("nelaimė", "nelaimė", "NOUN"), "nelaimė|NOUN");
  assert.equal(key("Xyz", "", undefined), "xyz|");
});

test("locate finds the sentence, also when the book was prepared again", () => {
  const s = sentence("1-1-1", "Ėjo", "eiti", "VERB");
  const entry = words.makeEntry(book("a", "a.epub", s), s, 0, 5);
  assert.equal(words.locate(book("a", "a.epub", s), entry), "1-1-1");
  assert.equal(words.locate(book("a", "a.epub", sentence("1-1-1", "Kita"), { ...s, id: "1-1-2" }), entry), "1-1-2");
  assert.equal(words.locate(book("a", "a.epub", sentence("1-1-1", "Kita")), entry), null);
});

test("order and search", () => {
  const make = (id, form, added) => words.makeEntry(book("a", "a.epub"), sentence(id, form, form, "NOUN"), 0, added);
  const list = [make("1-10-1", "žvejys", 1), make("1-2-1", "ąžuolas", 2), make("2-1-1", "zuikis", 3)];
  const lemmas = (entries) => entries.map(words.lemmaOf);
  assert.deepEqual(lemmas(words.sorted(list, "text", "a")), ["ąžuolas", "žvejys", "zuikis"]);
  assert.deepEqual(lemmas(words.sorted(list, "text", words.POSTS)), ["zuikis", "ąžuolas", "žvejys"]);
  assert.deepEqual(lemmas(words.sorted(list, "abc", "a")), ["ąžuolas", "zuikis", "žvejys"]);
  assert.deepEqual(lemmas(list.filter((e) => words.matches(e, " Zvej"))), ["žvejys"]);
  assert.equal(list.filter((e) => words.matches(e, "перевод")).length, 3);
});

test("a file with words comes back whole", () => {
  const s = sentence("1-1-1", "Ėjo", "eiti", "VERB|Tense=Past");
  const entry = words.makeEntry(book("a", "a.epub", s), s, 0, 5);
  const file = words.unpack(words.pack("a", "Книга", [entry]));
  assert.deepEqual(file, { group: "a", title: "Книга", words: [entry] });
  assert.equal(card(file.words[0].sentence, 0).lemma, "eiti");
  assert.equal(words.unpack("Labas"), null);
  assert.equal(words.unpack(JSON.stringify(book("a", "a.epub", s))), null);
  assert.throws(() => words.unpack(words.pack("a", "Книга", [{ ...entry, i: 7 }])), /повреждён/);
  assert.throws(() => words.unpack(words.pack("a", "Книга", [{}])), /повреждён/);
  assert.throws(() => words.unpack(JSON.stringify({ format: "ltbook-words", version: 2 })), /Обновите/);
});

test("the latest change of a word wins", () => {
  const old = { key: "a", changed: 1 }, fresh = { key: "a", changed: 2 }, other = { key: "b", changed: 1 };
  assert.deepEqual(words.newer([old], [fresh, other]), [fresh, other]);
  assert.deepEqual(words.newer([fresh], [old]), []);
});
