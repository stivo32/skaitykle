// This file has been created with the assistance of an AI tool.
import { card } from "./card.js";
import * as store from "./store.js";
import * as words from "./words.js";

const SIZES = [17, 19, 21, 24, 28];
const $ = (selector) => document.querySelector(selector);
const text = $("#text");
const dialog = $("#card");
const removal = $("#removal");
let current = null; // the open book
let list = null; // the open list of words
let saved = new Map(); // words of the open book or list, by key
let shown = null; // what the card shows
const lastView = {}; // where each list was left

function element(tag, content, properties = {}) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...[content].flat());
  return node;
}

function say(message, selector = "#message") {
  $(selector).textContent = message;
  $(selector).hidden = !message;
}

const bookHash = (id) => `#${encodeURIComponent(id)}`;

// The depth counts the steps away from the reading place, so that one press can undo them all.
function open(hash) {
  savePlace();
  history.pushState({ depth: (history.state?.depth ?? 0) + 1 }, "", hash);
  route();
}

async function loadWords(group) {
  saved = new Map((await store.words(group)).map((e) => [e.key, e]));
}

function views(name) {
  for (const id of ["library", "reading", "words"]) $(`#${id}`).hidden = id !== name;
}

async function showLibrary() {
  const found = await store.books();
  $("#books").replaceChildren(...found.map((book) => {
    const link = element("a", [book.title, element("small", book.author || book.date || "")],
      { href: bookHash(book.id) });
    const remove = element("button", "Удалить", { ariaLabel: `Удалить: ${book.title}` });
    remove.onclick = () => askRemoval(book);
    return element("li", [link, remove]);
  }));
  $("#empty").hidden = found.length > 0;
  $("#posts-words").hidden = !(await store.words(words.POSTS)).length;
  views("library");
}

async function askRemoval(book) {
  const group = words.groupOf(book);
  const count = (await store.words(group)).length;
  // The list of posts is shared, so removing one post never clears it.
  const own = group !== words.POSTS && count > 0;
  $("#removal h2").textContent = `Удалить «${book.title}»?`;
  $("#removal p").textContent = group === words.POSTS
    ? "Место чтения и слова в общем списке сохранятся." : "Место чтения сохранится.";
  $("#removal label").hidden = !own;
  $("#removal label span").textContent = `Удалить и слова этой книги (${count})`;
  $("#with-words").checked = own;
  $("#remove").onclick = async () => {
    removal.close();
    const cleared = $("#with-words").checked ? group : null;
    await store.removeBook(book.id, cleared);
    if (cleared) delete lastView[cleared];
    await showLibrary();
  };
  removal.showModal();
}
$("#keep").onclick = () => removal.close();

function markSaved() {
  for (const node of text.querySelectorAll("[data-i]")) {
    const sentence = current.sentences.get(node.closest("[data-id]").dataset.id);
    const entry = saved.get(words.keyOf(sentence, Number(node.dataset.i)));
    node.classList.toggle("saved", Boolean(entry) && !entry.known);
  }
}

function showChapter(index, sentenceId) {
  current.index = index;
  current.sentences = new Map();
  const { chapters } = current.book;
  text.replaceChildren(...chapters[index].paragraphs.map((paragraph) => {
    const sentences = paragraph.sentences.map((sentence) => {
      current.sentences.set(sentence.id, sentence);
      const node = element("span", sentence.parts.map((part, k) => {
        if (k % 2 === 0) return part;
        const word = element("span", part, { role: "button", tabIndex: 0 });
        word.dataset.i = (k - 1) / 2;
        return word;
      }));
      node.dataset.id = sentence.id;
      return node;
    });
    return element(paragraph.kind === "h" ? "h2" : "p", sentences);
  }));
  $("#chapter").value = index;
  $("#previous").hidden = index === 0;
  $("#next").hidden = index === chapters.length - 1;
  markSaved();
  goTo(sentenceId);
}

function goTo(sentenceId) {
  const first = text.querySelector("[data-id]");
  const target = (sentenceId && text.querySelector(`[data-id="${CSS.escape(sentenceId)}"]`)) || first;
  if (target === first) scrollTo(0, 0);
  else target.scrollIntoView();
  current.place = target.dataset.id;
  current.scroll = scrollY;
}

async function showBook(id, visit) {
  const book = await store.book(id);
  if (!book) {
    location.replace("#");
    return;
  }
  const place = store.position(book, visit?.id ?? await store.loadPosition(id));
  await loadWords(words.groupOf(book));
  current = { book, visiting: Boolean(visit) };
  say("");
  $("#chapter").replaceChildren(...book.chapters.map((c, i) => element("option", c.title || `Глава ${c.n}`, { value: i })));
  $("#visit").hidden = !visit;
  views("reading");
  showChapter(book.chapters.findIndex((c) => c.n === Number(place.split("-")[0])), place);
  const word = visit && text.querySelector(`[data-id="${CSS.escape(place)}"] [data-i="${visit.i}"]`);
  if (!word) return;
  word.classList.add("active");
  word.scrollIntoView({ block: "center" });
  current.scroll = scrollY;
}

function notePlace() {
  if (scrollY !== current.scroll) {
    const top = $("#reading header").getBoundingClientRect().bottom;
    const sentences = [...text.querySelectorAll("[data-id]")];
    const started = sentences.find((s) => s.getClientRects()[0].top >= top);
    current.place = (started ?? sentences.at(-1)).dataset.id;
    current.scroll = scrollY;
  }
}

function savePlace() {
  if (!current) return;
  notePlace();
  // A look at a saved word is not reading: the reading place stays.
  if (!current.visiting) store.savePosition(current.book.id, current.place);
}

function backToReading() {
  const depth = history.state?.depth;
  if (depth) history.go(-depth);
  else location.replace(current ? bookHash(current.book.id) : "#");
}
$("#return").onclick = backToReading;
$("#words-back").onclick = backToReading;
$("#read-here").onclick = () => {
  current.visiting = false;
  $("#visit").hidden = true;
  history.replaceState(null, "", bookHash(current.book.id));
  savePlace();
};
$("#to-words").onclick = () => open(`${bookHash(current.book.id)}/words`);

function renderWords() {
  const { group } = list;
  const query = $("#query").value;
  const found = words.sorted([...saved.values()].filter((e) => words.matches(e, query)), $("#order").value, group);
  $("#entries").replaceChildren(...found.map((entry) => {
    const { sentence, i } = entry;
    const button = element("button", [
      element("b", words.lemmaOf(entry), { lang: "lt" }), " ", element("span", sentence.words[i].ru),
      ...(entry.known ? [element("em", "знаю")] : []),
      ...(group === words.POSTS ? [element("small", entry.title)] : []),
    ], { className: entry.known ? "known" : "" });
    button.onclick = () => openEntry(entry);
    return element("li", button);
  }));
  $("#no-words").textContent = saved.size ? "Ничего не нашлось." : "Здесь пока пусто. Нажмите слово в тексте, затем «В словарь».";
  $("#no-words").hidden = found.length > 0;
  $("#find").hidden = $("#export").hidden = !saved.size;
}

async function showWords(id) {
  const book = id && await store.book(id);
  if (id && !book) {
    location.replace("#");
    return;
  }
  const group = book ? words.groupOf(book) : words.POSTS;
  const title = book ? words.titleOf(book) : words.POSTS_TITLE;
  await loadWords(group);
  list = { group, title };
  const view = lastView[group] ?? { query: "", order: "text", scroll: 0 };
  $("#words h1").textContent = `Слова: ${title}`;
  $("#words-back").textContent = book ? "← К чтению" : "← К списку";
  $("#order").options[0].textContent = group === words.POSTS ? "Сначала новые" : "Как в книге";
  $("#query").value = view.query;
  $("#order").value = view.order;
  say("", "#words-message");
  renderWords();
  views("words");
  scrollTo(0, view.scroll);
}

function leaveWords() {
  if (list) lastView[list.group] = { query: $("#query").value, order: $("#order").value, scroll: scrollY };
  list = null;
}
$("#query").oninput = renderWords;
$("#order").onchange = renderWords;

$("#export").onclick = () => {
  const content = words.pack(list.group, list.title, [...saved.values()]);
  const url = URL.createObjectURL(new Blob([content], { type: "application/json" }));
  const name = list.title.replace(/[<>:"/\\|?*]/g, "").slice(0, 80);
  element("a", "", { href: url, download: `Слова ${name}.json` }).click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
};

async function addWords(content) {
  const file = words.unpack(content);
  if (!file) return null;
  const fresh = words.newer(await store.words(file.group), file.words);
  if (fresh.length) await store.saveWords(fresh);
  return { group: file.group, message: `«${file.title}»: добавлено и обновлено слов: ${fresh.length}.` };
}

$("#import").onchange = async (event) => {
  const [file] = event.target.files;
  event.target.value = "";
  if (!file) return;
  try {
    const added = await addWords(await file.text());
    if (!added) throw new Error("Это не файл слов.");
    await loadWords(list.group);
    renderWords();
    say(added.message, "#words-message");
  } catch (error) {
    say(error.message, "#words-message");
  }
};

function fill(selector, value) {
  $(selector).textContent = value;
  return Boolean(value);
}

function clearMarks() {
  for (const node of text.querySelectorAll(".active, .phrase")) node.classList.remove("active", "phrase");
}

function keepWordVisible() {
  const word = text.querySelector(".active");
  if (!word || !dialog.open) return;
  const overlap = word.getBoundingClientRect().bottom + 24 - dialog.getBoundingClientRect().top;
  if (overlap > 0) scrollBy(0, overlap);
}

function fillActions() {
  const entry = saved.get(shown.key);
  $("#save").textContent = entry ? "Убрать из словаря" : "В словарь";
  $("#known").hidden = !entry;
  $("#known").textContent = entry?.known ? "Учить снова" : "Уже знаю";
  $("#show").hidden = !shown.target;
}

async function change(action) {
  try {
    await action();
    if (current) markSaved();
    fillActions();
    say("", "#card-message");
  } catch {
    say("Не удалось сохранить. Возможно, на устройстве нет места.", "#card-message");
  }
}

$("#save").onclick = () => change(async () => {
  const { key, entry, make } = shown;
  if (saved.has(key)) {
    shown.entry = saved.get(key);
    await store.removeWord(shown.entry.group, key);
    saved.delete(key);
    return;
  }
  // Pressed again after a removal, the button gives back the same entry.
  const next = entry ? { ...entry, changed: Date.now() } : make();
  await store.saveWord(next);
  saved.set(key, next);
});
$("#known").onclick = () => change(async () => {
  const entry = saved.get(shown.key);
  const next = { ...entry, known: !entry.known, changed: Date.now() };
  await store.saveWord(next);
  saved.set(shown.key, next);
});
$("#show").onclick = () => open(shown.target);

function openCard(button) {
  const holder = button.closest("[data-id]");
  const sentence = current.sentences.get(holder.dataset.id);
  const i = Number(button.dataset.i);
  const { book } = current;
  shown = { key: words.keyOf(sentence, i), make: () => words.makeEntry(book, sentence, i) };
  fillCard(sentence, i);
  $("#context").hidden = true;
  $("#card details").open = false;

  clearMarks();
  const phrase = sentence.phrases.find((p) => p.words.includes(i));
  for (const n of phrase?.words ?? []) holder.querySelector(`[data-i="${n}"]`).classList.add("phrase");
  button.classList.add("active");
  dialog.showModal();
  dialog.scrollTop = 0;
  keepWordVisible();
}

async function openEntry(entry) {
  const { sentence, i } = entry;
  const book = await store.book(entry.book);
  const id = book && words.locate(book, entry);
  shown = { key: entry.key, entry, target: id && `${bookHash(entry.book)}/at/${id}/${i}` };
  fillCard(sentence, i);
  $("#context").replaceChildren(...sentence.parts.map((part, k) => (k === 2 * i + 1 ? element("mark", part) : part)));
  $("#context").hidden = false;
  $("#card details").open = true;
  dialog.showModal();
  dialog.scrollTop = 0;
}

function fillCard(sentence, i) {
  const shown = card(sentence, i);
  $("#phrase").hidden = !shown.phrase;
  fill("#phrase b", shown.phrase?.text ?? "");
  fill("#phrase span", shown.phrase?.ru ?? "");
  fill("#word b", shown.word);
  fill("#word span", shown.ru || "перевода нет");
  fill("#grammar i", shown.lemma ? `${shown.lemma},` : "");
  $("#grammar").hidden = !fill("#grammar span", shown.grammar);
  $("#why").hidden = !fill("#why", shown.why && `Почему: ${shown.why}`);
  $("#unsure").hidden = !shown.unsure;
  fill("#ru", sentence.ru || "Перевода нет.");
  $("#literal").hidden = !fill("#literal", sentence.literal);
  say("", "#card-message");
  fillActions();
}

const wordAt = (node) => (node?.closest ? node.closest("#text [data-i]") : null);

text.addEventListener("click", (event) => {
  const word = wordAt(event.target);
  if (word) openCard(word);
});
text.addEventListener("keydown", (event) => {
  const word = wordAt(event.target);
  if (!word || (event.key !== "Enter" && event.key !== " ")) return;
  event.preventDefault();
  openCard(word);
});

dialog.addEventListener("click", (event) => {
  const box = dialog.getBoundingClientRect();
  if (event.target !== dialog || (event.clientY >= box.top && event.clientX >= box.left && event.clientX <= box.right)) return;
  dialog.close();
  const word = wordAt(document.elementFromPoint(event.clientX, event.clientY));
  if (word) openCard(word);
});
dialog.addEventListener("close", () => {
  if (dialog.open) return;
  clearMarks();
  if (list) renderWords();
});
$("#close").onclick = () => dialog.close();
$("#card details").ontoggle = keepWordVisible;

async function addBook(file) {
  say("");
  try {
    // A shared file comes as a Response, which can be read only once.
    const content = await file.text();
    const added = await addWords(content);
    if (added) {
      say(added.message);
      return null;
    }
    const book = store.parseBook(content);
    await store.saveBook(book);
    navigator.storage?.persist?.();
    return book.id;
  } catch (error) {
    say(error.name === "QuotaExceededError" ? "На телефоне не хватает места для книги." : error.message);
    return null;
  }
}

$("#file").onchange = async (event) => {
  const [file] = event.target.files;
  event.target.value = "";
  if (!file) return;
  await addBook(file);
  await showLibrary();
};

async function openShared() {
  if (location.search !== "?shared") return;
  const cache = await caches.open("shared");
  const content = await cache.match("shared");
  await cache.delete("shared");
  const id = content && await addBook(content);
  history.replaceState(null, "", "./");
  if (id) history.pushState(null, "", `#${encodeURIComponent(id)}`);
}

$("#back").onclick = () => {
  savePlace();
  current = null;
  location.hash = "";
};

function turnTo(index) {
  showChapter(index);
  savePlace();
}
$("#chapter").onchange = (event) => turnTo(Number(event.target.value));
$("#previous").onclick = () => turnTo(current.index - 1);
$("#next").onclick = () => turnTo(current.index + 1);

function resize(step) {
  const saved = Number(localStorage.getItem("size") ?? 2);
  const size = Math.min(SIZES.length - 1, Math.max(0, saved + step));
  localStorage.setItem("size", size);
  savePlace();
  document.documentElement.style.setProperty("--size", `${SIZES[size]}px`);
  if (current) goTo(current.place);
}
$("#smaller").onclick = () => resize(-1);
$("#larger").onclick = () => resize(1);
resize(0);

let timer;
addEventListener("scroll", () => {
  timer ??= setTimeout(() => {
    timer = undefined;
    savePlace();
  }, 1000);
});
document.addEventListener("visibilitychange", () => { if (document.hidden) savePlace(); });

// #<book>, #<book>/words, #/words for posts of any book, #<book>/at/<sentence>/<word> for a look at a saved word
async function route() {
  if (dialog.open) dialog.close();
  if (removal.open) removal.close();
  savePlace();
  leaveWords();
  current = null;
  const [id, view, sentence, i] = location.hash.slice(1).split("/").map(decodeURIComponent);
  if (view === "words") await showWords(id);
  else if (id) await showBook(id, view === "at" ? { id: sentence, i: Number(i) } : null);
  else await showLibrary();
}
history.scrollRestoration = "manual";
addEventListener("hashchange", route);
openShared().then(route);
navigator.serviceWorker?.register("sw.js");
