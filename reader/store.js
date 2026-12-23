// This file has been created with the assistance of an AI tool.
function sentencesOf(book) {
  return book.chapters.flatMap((c) => c.paragraphs).flatMap((p) => p.sentences);
}

export function parseBook(text) {
  let book;
  try {
    book = JSON.parse(text);
  } catch {
    book = null;
  }
  if (typeof book?.format !== "number") throw new Error("Файл не похож на книгу. Нужен файл .ltbook.");
  if (book.format !== 1) throw new Error("Книга подготовлена для новой версии. Обновите читалку.");
  let whole;
  try {
    if (!book.chapters.length) throw new Error("empty");
    whole = Boolean(book.id && book.title) && sentencesOf(book).every((s) =>
      s.id && Array.isArray(s.phrases) && s.parts.length === 2 * s.words.length + 1);
  } catch {
    whole = false;
  }
  if (Array.isArray(book.chapters) && !book.chapters.length) throw new Error("В книге нет текста.");
  if (!whole) throw new Error("Файл книги повреждён. Перенесите его на телефон ещё раз.");
  return book;
}

const numbers = (id) => id.split("-").map(Number);

function isAfter(a, b) {
  const [left, right] = [numbers(a), numbers(b)];
  const k = left.findIndex((n, i) => n !== right[i]);
  return k >= 0 && left[k] > right[k];
}

export function position(book, savedId) {
  const ids = sentencesOf(book).map((s) => s.id);
  if (!savedId) return ids[0];
  return ids.findLast((id) => !isAfter(id, savedId)) ?? ids[0];
}

let connection;

function open() {
  connection ??= new Promise((resolve, reject) => {
    const request = indexedDB.open("ltbook", 1);
    request.onupgradeneeded = () => {
      request.result.createObjectStore("books", { keyPath: "id" });
      request.result.createObjectStore("positions");
    };
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
  return connection;
}

async function use(name, mode, action) {
  const transaction = (await open()).transaction(name, mode);
  const request = action(transaction.objectStore(name));
  return new Promise((resolve, reject) => {
    transaction.oncomplete = () => resolve(request.result);
    transaction.onabort = () => reject(transaction.error);
  });
}

export const saveBook = (book) => use("books", "readwrite", (s) => s.put(book));
export const books = () => use("books", "readonly", (s) => s.getAll());
export const book = (id) => use("books", "readonly", (s) => s.get(id));
export const removeBook = (id) => use("books", "readwrite", (s) => s.delete(id));
export const savePosition = (id, sentenceId) => use("positions", "readwrite", (s) => s.put(sentenceId, id));
export const loadPosition = (id) => use("positions", "readonly", (s) => s.get(id));
