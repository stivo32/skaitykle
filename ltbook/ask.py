# This file has been created with the assistance of an AI tool.
import re

from ltbook.split import ABBREVIATIONS, parts

SYSTEM = """Ты готовишь литовский текст для читалки. Читатель — русскоязычный, уровень литовского A2.
Тебе дают предложения и пронумерованные слова. Поле context — предыдущий абзац, он нужен для понимания, переводить его не надо.

Для каждого предложения верни:
- id: тот же, что в запросе.
- ru: естественный перевод на русский с учётом соседних предложений. Переводи прямо с литовского, без английского. Сохраняй «ты/вы», род, время и вид. Не добавляй того, чего нет в тексте: если неясно, о ком речь, оставь неясным.
- literal: дословный перевод. Он показывает литовский порядок слов и управление, но согласован по-русски и читается без ошибок. Пиши поле, только если конструкция заметно отличается от ru; если отличаются лишь порядок слов или синонимы, не пиши.
- words: строка для каждого слова из списка: номер, пробел, значение в этом контексте в подходящей русской форме. Если у слова есть options, после номера через косую черту укажи номер варианта с нуля, который подходит по смыслу предложения; -1, если не подходит ни один. Пример: "0 он", "1/0 лишился", "2/-1 мамы".
- notes: пояснения только к тем словам, которым они нужны, i — номер слова:
  - lemma и gram: обязательно, если у слова стоит unknown или ты выбрал вариант -1. lemma — словарная форма по-литовски, gram — краткий разбор по-русски.
  - why: одна короткая фраза, почему здесь такая форма, если это неочевидно для A2: управление глагола, отрицание, особая конструкция. Не поясняй согласование прилагательного с существительным и падеж сразу после предлога.
  - unsure: true, если сомневаешься в разборе или значении.
- phrases: устойчивые выражения, смысл которых не складывается из слов: номера слов words и перевод ru. Слова могут стоять не подряд. Если выражений нет, не пиши поле.

Не пропускай слова и предложения."""


def _obj(required, **optional):
    return {"type": "object", "properties": required | optional, "required": list(required),
            "additionalProperties": False}


def _arr(items):
    return {"type": "array", "items": items}


_STR, _INT = {"type": "string"}, {"type": "integer"}
SCHEMA = _obj({"sentences": _arr(_obj(
    {"id": _STR, "ru": _STR, "words": _arr(_STR)}, literal=_STR,
    notes=_arr(_obj({"i": _INT}, lemma=_STR, gram=_STR, why=_STR, unsure={"type": "boolean"})),
    phrases=_arr(_obj({"words": _arr(_INT), "ru": _STR})),
))})
PACKED_WORD = re.compile(r"\s*(\d+)(?:/(-?\d+))?\s+(.*)", re.DOTALL)


def unpack(answer: dict) -> dict:
    result = []
    for sentence in answer["sentences"]:
        words = []
        for match in filter(None, map(PACKED_WORD.fullmatch, sentence["words"])):
            word = {"i": int(match[1]), "ru": match[3]}
            if match[2]:
                word["p"] = int(match[2])
            for note in sentence.get("notes", []):
                if note["i"] == word["i"]:
                    word |= note
            words.append(word)
        result.append({"id": sentence["id"], "ru": sentence["ru"], "literal": sentence.get("literal", ""),
                       "words": words, "phrases": sentence.get("phrases", [])})
    return {"sentences": result}


def _is_sign(form: str) -> bool:
    return form[0].isdigit() or len(form) == 1 or form.lower() in ABBREVIATIONS


def request(sentences: list[tuple[str, str]], context: str, morph) -> dict:
    result = []
    for sentence_id, text in sentences:
        words = []
        for i, form in enumerate(parts(text)[1::2]):
            word, found = {"i": i, "w": form}, morph.parses(form)
            if not found and not _is_sign(form):
                word["unknown"] = True
            elif len(found) > 1:
                word["options"] = [f"{p.lemma} {p.ud}" for p in found]
            words.append(word)
        result.append({"id": sentence_id, "text": text.strip(), "words": words})
    return {"context": context, "sentences": result}


def _word_problem(word: dict, reply: dict) -> str | None:
    if not reply["ru"].strip():
        return "нет перевода"
    options = word.get("options")
    if options and not -1 <= reply.get("p", -2) < len(options):
        return "нет такого варианта разбора"
    if (word.get("unknown") or (options and reply["p"] == -1)) and not (reply.get("gram") and reply.get("lemma")):
        return "нет разбора"
    return None


def _not_russian(sentence: dict, reply: dict) -> bool:
    letters = [c.lower() for c in reply["ru"] if c.isalpha()]
    return len(sentence["words"]) >= 4 and 2 * sum("а" <= c <= "я" or c == "ё" for c in letters) < len(letters)


def _sentence_problems(sentence: dict, reply: dict) -> list[str]:
    words, found = sentence["words"], []
    if words and not reply["ru"].strip():
        found.append("нет перевода предложения")
    elif _not_russian(sentence, reply):
        found.append("перевод не на русском")
    if sorted(w["i"] for w in reply["words"]) != [w["i"] for w in words]:
        return found + ["список слов не совпадает"]
    by_number = {w["i"]: w for w in reply["words"]}
    for word in words:
        problem = _word_problem(word, by_number[word["i"]])
        if problem:
            found.append(f"{word['w']}: {problem}")
    if any(not p["words"] or not set(p["words"]) <= by_number.keys() for p in reply["phrases"]):
        found.append("выражение ссылается на чужие слова")
    return found


def problems(request: dict, answer: dict) -> dict[str, list[str]]:
    replies = {s["id"]: s for s in answer["sentences"]}
    result = {}
    for sentence in request["sentences"]:
        reply = replies.get(sentence["id"])
        found = _sentence_problems(sentence, reply) if reply else ["нет предложения"]
        if found:
            result[sentence["id"]] = found
    return result


def _expected_unknown(word: dict) -> bool:
    form = word["w"]
    return _is_sign(form) or (word["i"] > 0 and form[0].isupper())


def words(sentence: dict, reply: dict | None, morph) -> list[dict]:
    replies = {w["i"]: w for w in reply["words"]} if reply else {}
    foreign = bool(reply) and _not_russian(sentence, reply)
    result = []
    for word in sentence["words"]:
        got = replies.get(word["i"], {})
        broken = foreign or not got or _word_problem(word, got)
        entry = {"ru": got.get("ru", "")}
        parses = morph.parses(word["w"])
        choice = 0 if len(parses) == 1 else got.get("p", -1)
        if 0 <= choice < len(parses):
            entry |= {"lemma": parses[choice].lemma, "ud": parses[choice].ud}
        else:
            entry |= {"lemma": got.get("lemma", ""), "gram": got.get("gram", "")}
        if got.get("why"):
            entry["why"] = got["why"]
        from_model = "gram" in entry and (bool(parses) or not _expected_unknown(word))
        if broken or got.get("unsure") or from_model:
            entry["unsure"] = True
        result.append(entry)
    return result
