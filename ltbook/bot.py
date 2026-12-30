# This file has been created with the assistance of an AI tool.
import hashlib
import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path

from ltbook import claude_cli
from ltbook.book import prepare
from ltbook.claude_cli import ModelStopped
from ltbook.extract import Source, SourceError, clean, from_text, load
from ltbook.files import load_json, save_json
from ltbook.morph import Morph
from ltbook.scan import from_pdf
from ltbook.split import parts, sentences

MAX_WORDS = 1500
MAX_PAGES = 10
MAX_TXT_WORDS = 3000  # A chapter of a book sent on purpose is longer than a post.
MAX_FILE_BYTES = 20 * 1024 * 1024  # Telegram gives bots no larger files.
RETRY_SECONDS = 30 * 60
MAX_TRIES = 48
KEEP_SECONDS = 30 * 86400
MAX_UNKNOWN = 0.1
GREETING = "Перешлите пост, текст, ссылку на Delfi, файл .txt или PDF, можно со сканами или фото страниц."


class Telegram:
    def __init__(self, token: str):
        self._address = f"https://api.telegram.org/bot{token}/"
        self._files = f"https://api.telegram.org/file/bot{token}/"

    def _call(self, method: str, body: bytes, content_type: str, timeout: int = 60):
        request = urllib.request.Request(self._address + method, body, {"Content-Type": content_type})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)["result"]

    def _json(self, method: str, fields: dict, timeout: int = 60):
        return self._call(method, json.dumps(fields).encode(), "application/json", timeout)

    def get_updates(self, offset: int, timeout: int) -> list[dict]:
        fields = {"offset": offset, "timeout": timeout, "allowed_updates": ["message"]}
        return self._json("getUpdates", fields, timeout + 15)

    def send(self, chat: int, text: str) -> None:
        self._json("sendMessage", {"chat_id": chat, "text": text[:4000]})

    def download(self, file_id: str) -> bytes:
        path = self._json("getFile", {"file_id": file_id})["file_path"]
        with urllib.request.urlopen(self._files + urllib.parse.quote(path), timeout=300) as response:
            return response.read()

    def send_file(self, chat: int, name: str, data: bytes) -> None:
        mark = uuid.uuid4().hex
        name = name.replace('"', "'").replace("\n", " ")
        body = (f'--{mark}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat}\r\n'
                f'--{mark}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\n'
                "Content-Type: application/json\r\n\r\n").encode() + data + f"\r\n--{mark}--\r\n".encode()
        self._call("sendDocument", body, f"multipart/form-data; boundary={mark}")


def _words(source: Source) -> list[str]:
    return [w for c in source.chapters for p in c.paragraphs for w in parts(p.text)[1::2]]


def _identity(message: dict, text: str) -> str:
    origin = message.get("forward_origin", {})
    if origin.get("type") == "channel":
        chat = origin["chat"]
        place = f"https://t.me/{chat['username']}" if chat.get("username") else f"telegram:{chat['id']}"
        return f"{place}/{origin['message_id']}"
    return "text:" + hashlib.sha256(text.encode()).hexdigest()[:16]


def _title(text: str) -> str:
    first = re.sub(r"^\W+", "", sentences(text)[0]).strip() or "Post"
    first = re.sub(r"[^\w\s.,!?…“”\"')]+$", "", first).strip()
    return first if len(first) <= 60 else first[:60].rsplit(" ", 1)[0] + "…"


def to_source(message: dict, morph) -> Source:
    text = (message.get("text") or message.get("caption") or "").strip()
    if not text:
        raise SourceError("В сообщении нет текста. Из файлов читаются только .txt и PDF.")
    if re.fullmatch(r"https?://\S+", text):
        source = load(text)
    else:
        source = from_text("post", re.sub(r"\n\s*\n", "\n", text).encode())
        source.id = source.source = _identity(message, text)
        source.title = source.chapters[0].title = _title(source.chapters[0].paragraphs[0].text)
    check(source, morph)
    return source


def check(source: Source, morph, limit: int = MAX_WORDS) -> None:
    words = _words(source)
    if len(words) > limit:
        raise SourceError(f"Слишком длинный текст: слов {len(words)}, предел {limit}. Подготовьте его на компьютере.")
    letters = [w for w in words if w.isalpha()][:200]
    if 2 * sum(bool(morph.parses(w)) for w in letters) < len(letters) or not letters:
        raise SourceError("Не похоже на литовский текст.")


def _is_file(message: dict, mime_type: str, suffix: str) -> bool:
    document = message.get("document") or {}
    return document.get("mime_type") == mime_type or document.get("file_name", "").lower().endswith(suffix)


def is_pdf(message: dict) -> bool:
    return _is_file(message, "application/pdf", ".pdf")


def is_txt(message: dict) -> bool:
    return _is_file(message, "text/plain", ".txt")


def _download(document: dict, telegram) -> bytes:
    if document.get("file_size", 0) > MAX_FILE_BYTES:
        raise SourceError("Файл больше 20 МБ, Telegram не отдаёт такие боту. Разделите его или подготовьте на компьютере.")
    try:
        return telegram.download(document["file_id"])
    except urllib.error.HTTPError as error:
        if error.code not in (400, 404):
            raise
        raise SourceError("Telegram не отдал файл. Пришлите его ещё раз.") from error


def scan_to_source(message: dict, telegram, morph, work: Path) -> Source:
    document = message["document"]
    # A waiting scan is tried again every half an hour, so the file is kept.
    path = work / f"{hashlib.sha256(document['file_unique_id'].encode()).hexdigest()[:16]}.pdf"
    if not path.exists():
        data = _download(document, telegram)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_bytes(data)
        temporary.replace(path)
    source = from_pdf(path, MAX_PAGES, work)
    caption = clean(message.get("caption") or "")
    source.title = _title(caption) if caption else Path(document.get("file_name") or "PDF").stem
    source.source = document.get("file_name") or "PDF"
    source.id = "pdf:" + hashlib.sha256(path.read_bytes()).hexdigest()[:16]
    source.chapters[0].title = source.title
    check(source, morph)
    return source


def txt_to_source(message: dict, telegram, morph) -> Source:
    document = message["document"]
    data = _download(document, telegram)
    source = from_text(document.get("file_name") or "Текст.txt", data)
    source.id = "txt:" + hashlib.sha256(data).hexdigest()[:16]
    caption = clean(message.get("caption") or "")
    if caption:
        source.title = source.chapters[0].title = _title(caption)
    check(source, morph, MAX_TXT_WORDS)
    return source


def scan_warning(source: Source, morph) -> str | None:
    """Names and places are often unknown to the dictionary, so only lower-case words count."""
    words = [w for w in _words(source) if w.isalpha() and w.islower() and len(w) > 1]
    unknown = [w for w in words if not morph.parses(w)]
    if len(unknown) <= MAX_UNKNOWN * len(words):
        return None
    examples = ", ".join(dict.fromkeys(unknown[:5]))
    return (f"Похоже, часть слов распознана неверно: словарь не знает {len(unknown)} из {len(words)}, например {examples}. "
            "Если текст испорчен, переснимите страницы ровнее и при хорошем свете.")


class Bot:
    def __init__(self, telegram, owner: int, run: Callable, morph, root: Path, clock: Callable[[], float] = time.time):
        self.telegram, self.owner, self.run, self.morph = telegram, owner, run, morph
        self.root, self.clock, self.state_path = root, clock, root / "bot.json"
        try:
            self.state = load_json(self.state_path)
        except FileNotFoundError:
            self.state = {"offset": 0, "queue": [], "retry_at": 0}

    def _save(self) -> None:
        save_json(self.state_path, self.state)

    def _waiting(self) -> bool:
        return not self.state["queue"] or self.clock() < self.state["retry_at"]

    def _receive(self) -> None:
        for update in self.telegram.get_updates(self.state["offset"], 50 if self._waiting() else 0):
            self.state["offset"] = update["update_id"] + 1
            message = update.get("message") or {}
            sender = message.get("from", {}).get("id")
            accepted = self.owner and sender == self.owner and message["chat"]["type"] == "private"
            if accepted and message.get("text") != "/start":
                self.state["queue"].append({"message": message, "tries": 0})
            elif not self.owner:
                logging.info("Владелец не задан. Telegram ID отправителя: %s", sender)
            self._save()
            if accepted:
                self.telegram.send(sender, GREETING if message.get("text") == "/start" else "Готовлю.")

    def _finish(self, text: str | None = None) -> None:
        self.state["queue"].pop(0)
        self.state["retry_at"] = 0
        self._save()
        if text:
            self.telegram.send(self.owner, text)

    def _process(self, item: dict) -> None:
        try:
            message, warning = item["message"], None
            if is_pdf(message):
                source = scan_to_source(message, self.telegram, self.morph, self.root / "work")
                warning = scan_warning(source, self.morph)
            elif is_txt(message):
                source = txt_to_source(message, self.telegram, self.morph)
            else:
                source = to_source(message, self.morph)
            path = prepare(source, None, self.run, self.morph, self.root, report=logging.info, workers=1)
        except SourceError as error:
            self._finish(str(error))
            return
        except ModelStopped as error:
            item["tries"] += 1
            if item["tries"] >= MAX_TRIES:
                self._finish(f"Не получилось за сутки: {error}\nПришлите пост ещё раз.")
                return
            self.state["retry_at"] = self.clock() + RETRY_SECONDS
            self._save()
            if item["tries"] == 1:
                self.telegram.send(self.owner, f"Пока не получилось: {error}\nБуду пробовать каждые 30 минут.")
            return
        except urllib.error.URLError:
            raise  # No connection: the queue is kept, and the next step tries again.
        except Exception:
            logging.exception("Не удалось подготовить текст")
            self._finish("Не удалось подготовить этот текст. Подробности в журнале службы.")
            return
        try:
            # Telegram gives .ltbook no type, and Android then has no app to share it with.
            self.telegram.send_file(self.owner, path.stem + ".json", path.read_bytes())
        except urllib.error.HTTPError as error:
            if error.code not in (400, 413):
                raise
            logging.exception("Telegram не принял файл")
            self._finish("Текст готов, но Telegram не принял файл.")
            return
        self._finish(warning)

    def _clean(self) -> None:
        limit = time.time() - KEEP_SECONDS
        for folder in ("books", "work"):
            for path in (self.root / folder).rglob("*"):
                if path.is_file() and path.stat().st_mtime < limit:
                    path.unlink()

    def step(self) -> None:
        self._receive()
        if not self._waiting():
            self._process(self.state["queue"][0])
            self._clean()


def run_on_personal_plan(request: dict) -> tuple[dict, dict]:
    claude_cli.check_account(claude_cli.account())
    return claude_cli.run(request)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    token = (Path(os.environ["CREDENTIALS_DIRECTORY"]) / "token").read_text().strip()
    root = Path(os.environ["STATE_DIRECTORY"])
    morph = Morph(Path(__file__).parent.parent / "dictionary")
    bot = Bot(Telegram(token), int(os.environ.get("TELEGRAM_OWNER") or 0), run_on_personal_plan, morph, root)
    logging.info("Бот запущен")
    while True:
        try:
            bot.step()
        except OSError as error:
            logging.warning("Нет связи с Telegram: %s", error)
            time.sleep(15)


if __name__ == "__main__":
    main()
