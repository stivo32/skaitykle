# This file has been created with the assistance of an AI tool.
import hashlib
import json
import logging
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path

from ltbook import claude_cli
from ltbook.book import prepare
from ltbook.claude_cli import ModelStopped
from ltbook.extract import Source, SourceError, from_text, load
from ltbook.morph import Morph
from ltbook.split import parts, sentences

MAX_WORDS = 1500
RETRY_SECONDS = 30 * 60
MAX_TRIES = 48
KEEP_SECONDS = 30 * 86400


class Telegram:
    def __init__(self, token: str):
        self._address = f"https://api.telegram.org/bot{token}/"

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

    def send_file(self, chat: int, name: str, data: bytes) -> None:
        mark = uuid.uuid4().hex
        name = name.replace('"', "'").replace("\n", " ")
        body = (f'--{mark}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n{chat}\r\n'
                f'--{mark}\r\nContent-Disposition: form-data; name="document"; filename="{name}"\r\n'
                "Content-Type: application/octet-stream\r\n\r\n").encode() + data + f"\r\n--{mark}--\r\n".encode()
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


def _title(source: Source) -> str:
    first = re.sub(r"^\W+", "", sentences(source.chapters[0].paragraphs[0].text)[0]).strip() or "Post"
    first = re.sub(r"[^\w\s.,!?…“”\"')]+$", "", first).strip()
    return first if len(first) <= 60 else first[:60].rsplit(" ", 1)[0] + "…"


def to_source(message: dict, morph) -> Source:
    text = (message.get("text") or message.get("caption") or "").strip()
    if not text:
        raise SourceError("В сообщении нет текста.")
    if re.fullmatch(r"https?://\S+", text):
        source = load(text)
    else:
        source = from_text("post", re.sub(r"\n\s*\n", "\n", text).encode())
        source.id = source.source = _identity(message, text)
        source.title = source.chapters[0].title = _title(source)
    words = _words(source)
    if len(words) > MAX_WORDS:
        raise SourceError(f"Слишком длинный текст: слов {len(words)}, предел {MAX_WORDS}. Подготовьте его на компьютере.")
    letters = [w for w in words if w.isalpha()][:200]
    if 2 * sum(bool(morph.parses(w)) for w in letters) < len(letters) or not letters:
        raise SourceError("Не похоже на литовский текст.")
    return source


class Bot:
    def __init__(self, telegram, owner: int, run: Callable, morph, root: Path, clock: Callable[[], float] = time.time):
        self.telegram, self.owner, self.run, self.morph = telegram, owner, run, morph
        self.root, self.clock, self.state_path = root, clock, root / "bot.json"
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.state = {"offset": 0, "queue": [], "retry_at": 0}

    def _save(self) -> None:
        temporary = self.state_path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, self.state_path)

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
                self.telegram.send(sender, "Перешлите пост, текст или ссылку на Delfi." if message.get("text") == "/start"
                                   else "Готовлю.")

    def _finish(self, text: str | None = None) -> None:
        self.state["queue"].pop(0)
        self.state["retry_at"] = 0
        self._save()
        if text:
            self.telegram.send(self.owner, text)

    def _process(self, item: dict) -> None:
        try:
            source = to_source(item["message"], self.morph)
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
        except Exception:
            logging.exception("Не удалось подготовить текст")
            self._finish("Не удалось подготовить этот текст. Подробности в журнале службы.")
            return
        try:
            self.telegram.send_file(self.owner, path.name, path.read_bytes())
        except urllib.error.HTTPError as error:
            if error.code not in (400, 413):
                raise
            logging.exception("Telegram не принял файл")
            self._finish("Текст готов, но Telegram не принял файл.")
            return
        self._finish()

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
