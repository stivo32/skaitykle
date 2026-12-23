# This file has been created with the assistance of an AI tool.
import hashlib
import json
import os
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from ltbook import ask
from ltbook.claude_cli import MODEL, ModelStopped
from ltbook.extract import Chapter, Source, SourceError
from ltbook.split import parts, sentences

PORTION_WORDS = 120


def _digest(value: str, length: int) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]


def _save(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(temporary, path)


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _split(chapter: Chapter) -> list[list[tuple[str, str]]]:
    return [[(f"{chapter.n}-{p}-{s}", text) for s, text in enumerate(sentences(paragraph.text), 1)]
            for p, paragraph in enumerate(chapter.paragraphs, 1)]


def _size(split: list[tuple[str, str]]) -> int:
    return sum(len(parts(text)) // 2 for _, text in split)


def _pieces(split: list[tuple[str, str]]) -> list[list[tuple[str, str]]]:
    if _size(split) <= PORTION_WORDS:
        return [split]
    result = [[]]
    for sentence in split:
        if result[-1] and _size([*result[-1], sentence]) > PORTION_WORDS:
            result.append([])
        result[-1].append(sentence)
    return result


def _portions(chapter: Chapter, morph) -> list[dict]:
    result, group, size, context, previous = [], [], 0, "", ""
    for piece in (p for split in _split(chapter) for p in _pieces(split)):
        words = _size(piece)
        if group and size + words > PORTION_WORDS:
            result.append(ask.request(group, context, morph))
            group, size, context = [], 0, previous
        group += piece
        size += words
        previous = "".join(text for _, text in piece)
    if group:
        result.append(ask.request(group, context, morph))
    return result


def _ask(request: dict, run) -> dict:
    accepted, last, usages = {}, {}, []
    for _ in range(2):
        answer, usage = run(request)
        usages.append(usage)
        failed = ask.problems(request, answer)
        for reply in answer["sentences"]:
            last[reply["id"]] = reply
            if reply["id"] not in failed:
                accepted.setdefault(reply["id"], reply)
        if all(s["id"] in accepted for s in request["sentences"]):
            break
    ids = [s["id"] for s in request["sentences"]]
    return {"sentences": {i: accepted.get(i) or last.get(i) for i in ids},
            "failed": [i for i in ids if i not in accepted],
            "output_tokens": sum(u.get("output_tokens", 0) for u in usages)}


def _keep_better(old: dict, new: dict) -> dict:
    kept = [i for i in new["failed"] if i not in old["failed"]]
    return {"sentences": new["sentences"] | {i: old["sentences"][i] for i in kept},
            "failed": [i for i in new["failed"] if i not in kept],
            "output_tokens": old["output_tokens"] + new["output_tokens"]}


def _assemble(chapter: Chapter, requests: list[dict], answers: list[dict], morph) -> dict:
    asked = {s["id"]: s for r in requests for s in r["sentences"]}
    replies = {i: s for a in answers for i, s in a["sentences"].items()}
    paragraphs = []
    for paragraph, split in zip(chapter.paragraphs, _split(chapter)):
        done = []
        for i, text in split:
            reply = replies[i]
            count = len(asked[i]["words"])
            done.append({
                "id": i, "parts": parts(text),
                "ru": reply["ru"] if reply else "", "literal": reply["literal"] if reply else "",
                "words": ask.words(asked[i], reply, morph),
                "phrases": [p for p in (reply["phrases"] if reply else [])
                            if p["words"] and all(0 <= n < count for n in p["words"])],
            })
        paragraphs.append({"kind": paragraph.kind, "sentences": done})
    return {"n": chapter.n, "title": chapter.title, "paragraphs": paragraphs}


def _book_path(source: Source, folder: Path) -> Path:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", source.title).strip(" .")[:80] or "book"
    path = folder / f"{name}.ltbook"
    if path.exists() and _load(path)["id"] != source.id:
        path = folder / f"{name} {_digest(source.id, 6)}.ltbook"
    return path


def prepare(source: Source, chapters: list[int] | None, run: Callable[[dict], tuple[dict, dict]], morph,
            root: Path, report: Callable[[str], None] = print, workers: int = 3) -> Path:
    available = {c.n: c for c in source.chapters}
    wanted = sorted(set(chapters)) if chapters else list(available)
    if set(wanted) - available.keys():
        raise SourceError(f"Нет такой главы. Есть: {', '.join(map(str, available))}.")
    work = Path(root) / "work" / _digest(source.id, 12)
    salt = ask.SYSTEM + json.dumps(ask.SCHEMA) + MODEL
    requests = {n: _portions(available[n], morph) for n in wanted}

    def file_of(request):
        return work / f"{_digest(json.dumps(request, ensure_ascii=False) + salt, 16)}.json"

    def is_done(request):
        path = file_of(request)
        return path.exists() and not _load(path)["failed"]

    missing = [r for n in wanted for r in requests[n] if not is_done(r)]
    total, stop, lock, finished = len(missing), threading.Event(), threading.Lock(), 0
    report(f"Порций к разбору: {total}, готово раньше: {sum(map(len, requests.values())) - total}.")

    def process(request):
        nonlocal finished
        if stop.is_set():
            return
        try:
            answer = _ask(request, run)
        except BaseException:
            stop.set()
            raise
        path = file_of(request)
        _save(path, _keep_better(_load(path), answer) if path.exists() else answer)
        with lock:
            finished += 1
            report(f"{finished}/{total}")

    with ThreadPoolExecutor(workers) as pool:
        tasks = [pool.submit(process, r) for r in missing]
        try:
            for task in tasks:
                task.result()
        except BaseException:
            stop.set()
            raise

    words = unsure = failed = tokens = 0
    for n in wanted:
        answers = [_load(file_of(r)) for r in requests[n]]
        chapter = _assemble(available[n], requests[n], answers, morph)
        _save(work / f"chapter-{n}.json", chapter)
        entries = [w for p in chapter["paragraphs"] for s in p["sentences"] for w in s["words"]]
        words += len(entries)
        unsure += sum(bool(w.get("unsure")) for w in entries)
        failed += sum(len(a["failed"]) for a in answers)
        tokens += sum(a["output_tokens"] for a in answers)

    ready = sorted((_load(p) for p in work.glob("chapter-*.json")), key=lambda c: c["n"])
    path = _book_path(source, Path(root) / "books")
    _save(path, {"format": 1, "id": source.id, "title": source.title, "author": source.author,
                 "source": source.source, "model": MODEL, "date": date.today().isoformat(), "chapters": ready})
    report(f"Слов: {words}, сомнительных: {unsure}, предложений с ошибкой ответа: {failed}. "
           f"Выходных токенов: {tokens}, на слово: {tokens / max(words, 1):.0f}.")
    if failed:
        report("Чтобы переспросить предложения с ошибкой, повторите ту же команду.")
    return path
