// This file has been created with the assistance of an AI tool.
// A list of saved words belongs to one EPUB book; posts, articles and text files share one list.
export const POSTS = "";
export const POSTS_TITLE = "Посты и статьи";
const FILE_FORMAT = "ltbook-words";

const isEpub = (book) => /\.epub$/i.test(book.source ?? "");
export const groupOf = (book) => (isEpub(book) ? book.id : POSTS);
export const titleOf = (book) => (isEpub(book) ? book.title : POSTS_TITLE);

export const formOf = (sentence, i) => sentence.parts[2 * i + 1];
const textOf = (sentence) => sentence.parts.join("");
const sentencesOf = (book) => book.chapters.flatMap((c) => c.paragraphs).flatMap((p) => p.sentences);

// The dictionary gives a negated verb its own lemma: negrįžo is negrįžti, yet it is the same word as grįžti.
// nekęsti (hate) is not a negated kęsti (endure).
export function keyOf(sentence, i) {
  const { lemma, ud = "" } = sentence.words[i];
  const pos = ud.split("|")[0];
  const base = (lemma || formOf(sentence, i)).toLowerCase();
  return `${pos === "VERB" && base !== "nekęsti" ? base.replace(/^ne/, "") : base}|${pos}`;
}

export function makeEntry(book, sentence, i, now = Date.now()) {
  return {
    group: groupOf(book), key: keyOf(sentence, i), known: false, added: now, changed: now,
    book: book.id, title: book.title, sentence, i,
  };
}

export const lemmaOf = ({ sentence, i }) => sentence.words[i].lemma || formOf(sentence, i);

export function locate(book, entry) {
  const same = sentencesOf(book).filter((s) => textOf(s) === textOf(entry.sentence));
  return (same.find((s) => s.id === entry.sentence.id) ?? same[0])?.id ?? null;
}

const place = (entry) => [...entry.sentence.id.split("-").map(Number), entry.i];

function byPlace(a, b) {
  const [left, right] = [place(a), place(b)];
  const k = left.findIndex((n, i) => n !== right[i]);
  return k < 0 ? 0 : left[k] - right[k];
}

const byLetter = (a, b) => lemmaOf(a).localeCompare(lemmaOf(b), "lt");

export function sorted(entries, order, group) {
  if (order === "abc") return entries.toSorted(byLetter);
  return entries.toSorted(group === POSTS ? (a, b) => b.added - a.added : byPlace);
}

const plain = (text) => text.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");

export function matches(entry, query) {
  const { sentence, i } = entry;
  return [lemmaOf(entry), formOf(sentence, i), sentence.words[i].ru].some((t) => plain(t).includes(plain(query.trim())));
}

export function pack(group, title, entries) {
  return JSON.stringify({ format: FILE_FORMAT, version: 1, group, title, words: entries });
}

function isWhole({ key, book, title, added, changed, sentence, i }) {
  return [key, book, title, sentence.id, sentence.ru].every((v) => typeof v === "string")
    && [added, changed].every(Number.isFinite) && Array.isArray(sentence.phrases)
    && sentence.parts.every((p) => typeof p === "string")
    && sentence.parts.length === 2 * sentence.words.length + 1
    && sentence.words.every((w) => typeof w.ru === "string") && Boolean(sentence.words[i]);
}

// Returns null when the file is not a list of words, so that the caller can try it as a book.
export function unpack(text) {
  let file;
  try {
    file = JSON.parse(text);
  } catch {
    return null;
  }
  if (file?.format !== FILE_FORMAT) return null;
  if (file.version !== 1) throw new Error("Файл слов сделан в новой версии. Обновите читалку.");
  let whole;
  try {
    whole = typeof file.group === "string" && typeof file.title === "string" && file.words.every(isWhole);
  } catch {
    whole = false;
  }
  if (!whole) throw new Error("Файл слов повреждён.");
  return { group: file.group, title: file.title, words: file.words.map((w) => ({ ...w, group: file.group, known: Boolean(w.known) })) };
}

export function newer(existing, incoming) {
  const found = new Map(existing.map((e) => [e.key, e]));
  return incoming.filter((e) => !(found.get(e.key)?.changed >= e.changed));
}
