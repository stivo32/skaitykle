# This file has been created with the assistance of an AI tool.
import io
import json
import os
import tempfile
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

import ltbook.scan
from ltbook import bot
from ltbook.claude_cli import ModelStopped
from ltbook.extract import Chapter, Paragraph, Source, SourceError
from ltbook.morph import Morph
from tests.test_ask import answer_for

MORPH = Morph(Path(__file__).parent.parent / "dictionary")
OWNER = 7
POST = "Labas rytas! 🎉\nMama laukia tavęs namuose.\n\nJi labai pasiilgo."


def message(text=POST, sender=OWNER, **fields):
    return {"message_id": 1, "from": {"id": sender}, "chat": {"id": sender, "type": "private"}, "text": text} | fields


def scan(**fields):
    document = {"file_id": "F", "file_unique_id": "U", "file_name": "Scan 1.pdf", "mime_type": "application/pdf",
                "file_size": 1000}
    result = message(document=document | fields)
    del result["text"]
    return result


def txt(**fields):
    document = {"file_id": "F", "file_unique_id": "U", "file_name": "Mano tekstas.txt", "mime_type": "text/plain",
                "file_size": 1000}
    result = message(document=document | fields)
    del result["text"]
    return result


def channel(number, username="kanalas"):
    chat = {"id": -100, "title": "Kanalas"} | ({"username": username} if username else {})
    return {"forward_origin": {"type": "channel", "chat": chat, "message_id": number}}


class FakeTelegram:
    def __init__(self):
        self.updates, self.sent, self.files, self.offsets, self.broken = [], [], [], [], False
        self.data, self.downloads, self.download_error = POST.encode(), 0, None

    def receive(self, *messages):
        for m in messages:
            self.updates.append({"update_id": len(self.updates) + 1, "message": m})

    def get_updates(self, offset, timeout):
        self.offsets.append(offset)
        return [u for u in self.updates if u["update_id"] >= offset]

    def download(self, file_id):
        self.downloads += 1
        if self.download_error:
            raise self.download_error
        return self.data

    def send(self, chat, text):
        self.sent.append((chat, text))

    def send_file(self, chat, name, data):
        if self.broken:
            raise urllib.error.URLError("no network")
        self.files.append((chat, name, json.loads(data)))


class TelegramTest(unittest.TestCase):
    def call(self, action):
        reply = io.BytesIO(b'{"ok": true, "result": [1]}')
        with mock.patch.object(bot.urllib.request, "urlopen", return_value=reply) as opened:
            result = action(bot.Telegram("T"))
        return result, opened.call_args.args[0], opened.call_args.kwargs["timeout"]

    def test_get_updates(self):
        result, request, timeout = self.call(lambda t: t.get_updates(5, 50))
        self.assertEqual((result, request.full_url), ([1], "https://api.telegram.org/botT/getUpdates"))
        self.assertEqual(json.loads(request.data), {"offset": 5, "timeout": 50, "allowed_updates": ["message"]})
        self.assertGreater(timeout, 50)

    def test_send(self):
        _, request, _ = self.call(lambda t: t.send(7, "ы" * 5000))
        self.assertEqual(json.loads(request.data), {"chat_id": 7, "text": "ы" * 4000})

    def test_download(self):
        replies = [io.BytesIO(b'{"ok": true, "result": {"file_path": "documents/a b.txt"}}'), io.BytesIO(b"Labas")]
        with mock.patch.object(bot.urllib.request, "urlopen", side_effect=replies) as opened:
            self.assertEqual(bot.Telegram("T").download("F"), b"Labas")
        self.assertEqual(json.loads(opened.call_args_list[0].args[0].data), {"file_id": "F"})
        self.assertEqual(opened.call_args_list[1].args[0], "https://api.telegram.org/file/botT/documents/a%20b.txt")

    def test_send_file(self):
        _, request, _ = self.call(lambda t: t.send_file(7, 'Šalia "ąžuolo".ltbook', b"{}"))
        mark = request.get_header("Content-type").split("boundary=")[1]
        fields = request.data.decode().split(f"--{mark}")
        self.assertEqual((fields[0], fields[-1]), ("", "--\r\n"))
        self.assertTrue(fields[1].endswith('name="chat_id"\r\n\r\n7\r\n'))
        self.assertIn("filename=\"Šalia 'ąžuolo'.ltbook\"", fields[2])
        self.assertTrue(fields[2].endswith("\r\n\r\n{}\r\n"))


class SourceTest(unittest.TestCase):
    def test_post(self):
        source = bot.to_source(message(**channel(12)), MORPH)
        self.assertEqual((source.id, source.source, source.title), ("https://t.me/kanalas/12",) * 2 + ("Labas rytas!",))
        self.assertEqual([p.text for p in source.chapters[0].paragraphs],
                         ["Labas rytas! 🎉", "Mama laukia tavęs namuose.", "Ji labai pasiilgo."])

    def test_private_channel_and_plain_text(self):
        self.assertEqual(bot.to_source(message(**channel(12, None)), MORPH).id, "telegram:-100/12")
        first, second = (bot.to_source(message(t), MORPH).id for t in (POST, POST + " Labai."))
        self.assertNotEqual(first, second)
        self.assertEqual(first, bot.to_source(message(), MORPH).id)

    def test_caption(self):
        photo = message(caption=POST)
        del photo["text"]
        self.assertEqual(bot.to_source(photo, MORPH).title, "Labas rytas!")

    def test_long_title_is_cut(self):
        self.assertLessEqual(len(bot.to_source(message("Mama laukia namuose ir " * 20), MORPH).title), 61)

    def test_lone_link_loads_article(self):
        article = Source("x", "T", "", "x", [Chapter(1, "T", [Paragraph("p", "Mama laukia namuose.")])])
        with mock.patch.object(bot, "load", return_value=article) as load:
            self.assertIs(bot.to_source(message(" https://www.delfi.lt/a \n"), MORPH), article)
            load.assert_called_once_with("https://www.delfi.lt/a")
            bot.to_source(message(POST + " https://www.delfi.lt/a"), MORPH)
            load.assert_called_once()

    def test_refusals(self):
        nothing = message()
        del nothing["text"]
        for refused, reason in ((nothing, "текст"), (message("Привет, как дела у мамы сегодня?"), "литовск"),
                                (message("Mama laukia namuose. " * 600), "1500")):
            with self.assertRaisesRegex(SourceError, reason):
                bot.to_source(refused, MORPH)


class BotTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.telegram, self.calls, self.now = Path(folder.name), FakeTelegram(), [], 1000.0
        self.failure = None

    def run_model(self, request):
        if self.failure:
            raise self.failure
        self.calls.append(request)
        return answer_for(request), {}

    def step(self, times=1, owner=OWNER):
        for _ in range(times):
            bot.Bot(self.telegram, owner, self.run_model, MORPH, self.root, clock=lambda: self.now).step()

    def test_post_becomes_a_file(self):
        self.telegram.receive(message())
        self.step(3)
        self.assertEqual([(c, n) for c, n, _ in self.telegram.files], [(OWNER, "Labas rytas!.json")])
        self.assertIn("Готовлю", self.telegram.sent[0][1])
        self.assertEqual(self.telegram.offsets, [0, 2, 2])

    def test_strangers_and_groups_are_ignored(self):
        self.telegram.receive(message(sender=8), message(chat={"id": -5, "type": "group"}))
        self.step(2)
        self.assertEqual((self.telegram.sent, self.telegram.files, self.calls), ([], [], []))

    def test_owner_is_not_set(self):
        self.telegram.receive(message())
        with self.assertLogs(level="INFO") as logs:
            self.step(owner=0)
        self.assertIn("7", logs.output[0])
        self.assertEqual(self.telegram.sent, [])

    def test_repeated_post_does_not_ask_the_model_again(self):
        self.telegram.receive(message(), message())
        self.step(3)
        self.assertEqual((len(self.telegram.files), len(self.calls)), (2, 1))

    def test_queue_survives_restart_and_limit(self):
        self.telegram.receive(message(), message("Jis eina namo su mama."))
        self.failure = ModelStopped("limit, resets 5pm")
        self.step(3)
        warnings = [t for _, t in self.telegram.sent if "resets 5pm" in t]
        self.assertEqual((len(warnings), self.telegram.files), (1, []))
        self.failure = None
        self.step()
        self.assertEqual(self.telegram.files, [])
        self.now += 1801
        self.step(2)
        self.assertEqual(len(self.telegram.files), 2)

    def test_gives_up_after_a_day(self):
        self.telegram.receive(message())
        self.failure = ModelStopped("broken")
        for _ in range(60):
            self.step()
            self.now += 1801
        self.assertIn("ещё раз", self.telegram.sent[-1][1])
        self.assertEqual(json.loads((self.root / "bot.json").read_text(encoding="utf-8"))["queue"], [])

    def test_refusal_is_explained(self):
        self.telegram.receive(message("Привет, как дела у мамы сегодня?"))
        self.step()
        self.assertIn("литовск", self.telegram.sent[-1][1])
        self.assertEqual(self.telegram.files, [])

    def test_unexpected_error_does_not_block_the_queue(self):
        self.telegram.receive(message(), message("Jis eina namo su mama."))
        self.failure = RuntimeError("secret detail")
        with self.assertLogs(level="ERROR"):
            self.step()
        self.assertNotIn("secret", self.telegram.sent[-1][1])
        self.failure = None
        self.step()
        self.assertEqual(len(self.telegram.files), 1)

    def test_file_is_sent_again_after_network_failure(self):
        self.telegram.receive(message())
        self.telegram.broken = True
        with self.assertRaises(OSError):
            self.step()
        self.telegram.broken = False
        self.step()
        self.assertEqual((len(self.telegram.files), len(self.calls)), (1, 1))

    def test_rejected_file_does_not_block_the_queue(self):
        self.telegram.receive(message())
        error = urllib.error.HTTPError("", 413, "too large", None, None)
        with mock.patch.object(self.telegram, "send_file", side_effect=error), self.assertLogs(level="ERROR"):
            self.step()
        self.assertEqual(json.loads((self.root / "bot.json").read_text(encoding="utf-8"))["queue"], [])

    def pages(self, *texts):
        for name, value in (("_count", len(texts)), ("_recognize", None)):
            patch = mock.patch.object(ltbook.scan, name, return_value=value)
            self.recognize = patch.start()
            self.addCleanup(patch.stop)
        self.recognize.side_effect = lambda path, n: texts[n - 1]

    def test_pdf_becomes_a_file(self):
        self.pages("Mama laukia ta-\nvęs namuose.\n\n5", "Ji labai pasiilgo.")
        self.telegram.receive(scan(), scan() | {"caption": "Senelio ežeras. 1 skyrius"})
        self.step(3)
        (_, name, book), (_, second, _) = self.telegram.files
        self.assertEqual((name, second), ("Scan 1.json", "Senelio ežeras.json"))
        self.assertTrue(book["id"].startswith("pdf:"))
        self.assertEqual(book["source"], "Scan 1.pdf")
        self.assertEqual(["".join("".join(s["parts"]) for s in p["sentences"]) for p in book["chapters"][0]["paragraphs"]],
                         ["Mama laukia tavęs namuose.", "Ji labai pasiilgo."])
        self.assertEqual([t for _, t in self.telegram.sent], ["Готовлю."] * 2)

    def test_pdf_waits_for_the_model_without_new_work(self):
        self.pages("Mama laukia namuose.")
        self.telegram.receive(scan())
        self.failure = ModelStopped("limit")
        self.step()
        self.failure = None
        self.now += 1801
        self.step()
        self.assertEqual((len(self.telegram.files), self.telegram.downloads, self.recognize.call_count), (1, 1, 1))

    def test_pdf_waits_for_the_network(self):
        self.pages("Mama laukia namuose.")
        self.telegram.receive(scan())
        self.telegram.download_error = urllib.error.URLError("no network")
        with self.assertRaises(OSError):
            self.step()
        self.telegram.download_error = None
        self.step()
        self.assertEqual(len(self.telegram.files), 1)

    def test_txt_becomes_a_file(self):
        self.telegram.receive(txt(), txt() | {"caption": "Senelio ežeras"}, txt(mime_type="application/octet-stream"))
        self.step(3)
        self.assertEqual([n for _, n, _ in self.telegram.files][:2], ["Mano tekstas.json", "Senelio ežeras.json"])
        self.assertEqual(len(self.telegram.files), 3)
        book = self.telegram.files[0][2]
        self.assertEqual(book["source"], "Mano tekstas.txt")
        text = "".join("".join(s["parts"]) for p in book["chapters"][0]["paragraphs"] for s in p["sentences"])
        self.assertIn("Mama laukia tavęs namuose.", text)

    def test_txt_in_windows_encoding(self):
        self.telegram.data = "Mama laukia tavęs namuose.".encode("cp1257")
        self.telegram.receive(txt())
        self.step()
        self.assertIn("tavęs", json.dumps(self.telegram.files[0][2], ensure_ascii=False))

    def test_txt_may_be_longer_than_a_post(self):
        self.telegram.receive(txt(), txt())
        self.telegram.data = ("Mama laukia namuose. " * 600).encode()
        self.step()
        self.telegram.data *= 2
        self.step()
        self.assertEqual(len(self.telegram.files), 1)
        self.assertIn("предел 3000", self.telegram.sent[-1][1])

    def test_txt_waits_for_the_network(self):
        self.telegram.receive(txt())
        self.telegram.download_error = urllib.error.URLError("no network")
        with self.assertRaises(OSError):
            self.step()
        self.telegram.download_error = None
        self.step()
        self.assertEqual(len(self.telegram.files), 1)

    def test_pdf_refusals(self):
        self.pages(*["Mama laukia namuose."] * 11)
        self.telegram.receive(scan(file_size=21 * 1024 * 1024), scan(), scan(file_unique_id="V"),
                              scan(file_name="a.docx", mime_type="application/msword"))
        self.step(2)
        self.telegram.download_error = urllib.error.HTTPError("", 400, "bad", None, None)
        self.step(2)
        replies = [t for _, t in self.telegram.sent if t != "Готовлю."]
        for reply, reason in zip(replies, ("20 МБ", "предел 10", "не отдал", "только .txt и PDF"), strict=True):
            self.assertIn(reason, reply)
        self.assertEqual(self.telegram.files, [])

    def test_bad_recognition_is_reported_after_the_file(self):
        self.pages("Mama laukia namuose ir nuslėmė blzgėjoo šltesnus.")
        self.telegram.receive(scan())
        self.step()
        self.assertEqual(len(self.telegram.files), 1)
        self.assertIn("blzgėjoo", self.telegram.sent[-1][1])

    def test_file_refusals(self):
        self.telegram.receive(txt(file_size=21 * 1024 * 1024), txt(), txt(),
                              txt(file_name="a.docx", mime_type="application/msword"))
        self.step()
        self.telegram.data = b" \n"
        self.step()
        self.telegram.download_error = urllib.error.HTTPError("", 400, "bad", None, None)
        self.step(2)
        replies = [t for _, t in self.telegram.sent if t != "Готовлю."]
        for reply, reason in zip(replies, ("20 МБ", "нет текста", "не отдал", "только .txt и PDF"), strict=True):
            self.assertIn(reason, reply)
        self.assertEqual(self.telegram.files, [])

    def test_old_files_are_removed(self):
        self.telegram.receive(message())
        self.step()
        old = time.time() - 31 * 86400
        for path in self.root.rglob("*"):
            if path.is_file() and path.name != "bot.json":
                os.utime(path, (old, old))
        self.telegram.receive(message("Jis eina namo su mama."))
        self.step()
        self.assertEqual([p.name for p in self.root.glob("books/*")], ["Jis eina namo su mama.ltbook"])


if __name__ == "__main__":
    unittest.main()
