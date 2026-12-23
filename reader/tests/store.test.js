// This file has been created with the assistance of an AI tool.
import assert from "node:assert/strict";
import { test } from "node:test";
import { parseBook, position } from "../store.js";

const sentence = (id) => ({ id, parts: ["", "Ji", "."], ru: "Она.", literal: "Она.", words: [{ ru: "она" }], phrases: [] });
const chapter = (n, ...ids) => ({ n, title: `${n}`, paragraphs: [{ kind: "p", sentences: ids.map(sentence) }] });
const book = (...chapters) => ({ format: 1, id: "a", title: "A", chapters });
const one = book(chapter(1, "1-1-1", "1-1-2", "1-1-10"));

test("parseBook accepts a prepared book", () => {
  assert.deepEqual(parseBook(JSON.stringify(one)), one);
});

test("parseBook rejects other files", () => {
  const broken = structuredClone(one);
  broken.chapters[0].paragraphs[0].sentences[0].words = [];
  const cases = [
    ["Labas rytas", /не похож/], ["{\"a\": 1}", /не похож/], ["null", /не похож/], ["[]", /не похож/],
    [JSON.stringify({ ...one, format: 2 }), /обновите читалку/i],
    [JSON.stringify({ ...one, chapters: [] }), /нет текста/],
    [JSON.stringify({ ...one, id: "" }), /повреждён/],
    [JSON.stringify(broken), /повреждён/],
  ];
  for (const [text, message] of cases) assert.throws(() => parseBook(text), { message }, text);
});

test("position", () => {
  assert.equal(position(one, "1-1-2"), "1-1-2");
  assert.equal(position(one, undefined), "1-1-1");
  assert.equal(position(one, "1-1-9"), "1-1-2");
  assert.equal(position(one, "0-1-1"), "1-1-1");
  assert.equal(position(book(chapter(1, "1-1-1"), chapter(4, "4-1-1"), chapter(5, "5-1-1")), "4-1-1"), "4-1-1");
});
