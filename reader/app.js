// This file has been created with the assistance of an AI tool.
import { card } from "./card.js";
import * as store from "./store.js";

const SIZES = [17, 19, 21, 24, 28];
const $ = (selector) => document.querySelector(selector);
const text = $("#text");
const dialog = $("#card");
let current = null;

function element(tag, content, properties = {}) {
  const node = Object.assign(document.createElement(tag), properties);
  node.append(...[content].flat());
  return node;
}

function say(message) {
  $("#message").textContent = message;
  $("#message").hidden = !message;
}

async function showLibrary() {
  const found = await store.books();
  $("#books").replaceChildren(...found.map((book) => {
    const link = element("a", [book.title, element("small", book.author || book.date || "")],
      { href: `#${encodeURIComponent(book.id)}` });
    const remove = element("button", "Удалить", { ariaLabel: `Удалить: ${book.title}` });
    remove.onclick = async () => {
      if (!confirm(`Удалить «${book.title}»? Место чтения сохранится.`)) return;
      await store.removeBook(book.id);
      await showLibrary();
    };
    return element("li", [link, remove]);
  }));
  $("#empty").hidden = found.length > 0;
  $("#reading").hidden = true;
  $("#library").hidden = false;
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

async function showBook(id) {
  const book = await store.book(id);
  if (!book) {
    location.replace("#");
    return;
  }
  const place = store.position(book, await store.loadPosition(id));
  current = { book };
  say("");
  $("#chapter").replaceChildren(...book.chapters.map((c, i) => element("option", c.title || `Глава ${c.n}`, { value: i })));
  $("#library").hidden = true;
  $("#reading").hidden = false;
  showChapter(book.chapters.findIndex((c) => c.n === Number(place.split("-")[0])), place);
}

function savePlace() {
  if (!current) return;
  if (scrollY !== current.scroll) {
    const top = $("#reading header").getBoundingClientRect().bottom;
    const sentences = [...text.querySelectorAll("[data-id]")];
    const started = sentences.find((s) => s.getClientRects()[0].top >= top);
    current.place = (started ?? sentences.at(-1)).dataset.id;
    current.scroll = scrollY;
  }
  store.savePosition(current.book.id, current.place);
}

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

function openCard(button) {
  const holder = button.closest("[data-id]");
  const sentence = current.sentences.get(holder.dataset.id);
  const i = Number(button.dataset.i);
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
  $("#card details").open = false;

  clearMarks();
  const phrase = sentence.phrases.find((p) => p.words.includes(i));
  for (const n of phrase?.words ?? []) holder.querySelector(`[data-i="${n}"]`).classList.add("phrase");
  button.classList.add("active");
  dialog.showModal();
  dialog.scrollTop = 0;
  keepWordVisible();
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
dialog.addEventListener("close", () => { if (!dialog.open) clearMarks(); });
$("#close").onclick = () => dialog.close();
$("#card details").ontoggle = keepWordVisible;

async function addBook(content) {
  say("");
  try {
    const book = store.parseBook(await content.text());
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
  if (file && await addBook(file)) await showLibrary();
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

async function route() {
  if (dialog.open) dialog.close();
  savePlace();
  current = null;
  const id = decodeURIComponent(location.hash.slice(1));
  await (id ? showBook(id) : showLibrary());
}
history.scrollRestoration = "manual";
addEventListener("hashchange", route);
openShared().then(route);
navigator.serviceWorker?.register("sw.js");
