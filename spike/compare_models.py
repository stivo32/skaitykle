# This file has been created with the assistance of an AI tool.
# Throwaway probe: python compare_models.py <article.txt> <out_dir> <model> [effort]
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PARAGRAPHS = [
    "Trečiadienį Vilniuje",
    "„Jaučiuosi turbūt",
    "„Nepavydėti ir būti",
    "„Taip, lygiai tokia pati",
    "Pasiteiravus, ar mama",
    "„Buvo metas, kuomet",
]
SENTENCE_END = re.compile(r"(?<![A-ZĄČĘĖĮŠŲŪŽ]\.)(?<=[.?!])\s+(?=[„–A-ZĄČĘĖĮŠŲŪŽ])|(?<=[.?!][“”])\s+(?=[„A-ZĄČĘĖĮŠŲŪŽ])")
WORD = re.compile(r"\w+(?:-\w+)*")

SYSTEM = """Ты готовишь литовский текст для читалки. Читатель — русскоязычный, уровень литовского A2.
Для каждого предложения верни:
- ru: естественный перевод на русский с учётом соседних предложений. Переводи прямо с литовского. Сохраняй «ты/вы», род, время и вид.
- literal: дословный перевод, показывающий литовскую конструкцию.
- words: каждое слово из списка с тем же номером i:
  - ru: значение в этом контексте, в подходящей русской форме;
  - lemma: словарная форма по-литовски (глагол — инфинитив, имя — именительный падеж единственного числа);
  - gram: краткий разбор по-русски: часть речи, затем род, число, падеж или время, лицо, число; для причастий и деепричастий укажи вид формы;
  - why: одна короткая фраза, почему здесь такая форма (управление, предлог, конструкция). Заполняй, только если это неочевидно для A2, иначе пустая строка.
- phrases: устойчивые выражения, смысл которых не складывается из слов: номера слов ids и перевод ru. Если их нет, пустой список.
Не пропускай слова и предложения. Если не уверен в разборе, начни gram со знака «?»."""


def obj(**props):
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


def arr(items):
    return {"type": "array", "items": items}


STR, INT = {"type": "string"}, {"type": "integer"}
SCHEMA = obj(sentences=arr(obj(
    id=STR, ru=STR, literal=STR,
    words=arr(obj(i=INT, ru=STR, lemma=STR, gram=STR, why=STR)),
    phrases=arr(obj(ids=arr(INT), ru=STR)),
)))


def load_sentences(path):
    blocks = path.read_text(encoding="utf-8").split("\n\n")
    result = []
    for start in PARAGRAPHS:
        number, block = next((n, b) for n, b in enumerate(blocks) if b.startswith(start))
        for k, text in enumerate(SENTENCE_END.split(block.strip())):
            result.append({"id": f"{number}-{k}", "text": text, "words": dict(enumerate(WORD.findall(text)))})
    return result


def problems(sentences, answer):
    got = {s["id"]: s for s in answer["sentences"]}
    found = [f"extra sentence {i}" for i in got.keys() - {s["id"] for s in sentences}]
    for s in sentences:
        if s["id"] not in got:
            found.append(f"missing sentence {s['id']}")
        elif sorted(w["i"] for w in got[s["id"]]["words"]) != list(s["words"]):
            found.append(f"wrong word list in {s['id']}")
    return found


def main():
    article, out_dir, model = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    effort = sys.argv[4] if len(sys.argv) > 4 else "medium"
    sentences = load_sentences(article)
    command = [
        "claude", "-p", "--model", model, "--effort", effort, "--output-format", "json",
        "--json-schema", json.dumps(SCHEMA), "--system-prompt", SYSTEM, "--tools", "",
        "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands",
    ]
    started = time.time()
    with tempfile.TemporaryDirectory() as empty_dir:
        run = subprocess.run(command, input=json.dumps(sentences, ensure_ascii=False), cwd=empty_dir,
                             capture_output=True, text=True, encoding="utf-8", timeout=900)
    if run.returncode:
        sys.exit(f"claude failed: {run.stdout[-1500:]} {run.stderr[-1500:]}")
    reply = json.loads(run.stdout)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{model}-{effort}.json"
    out.write_text(json.dumps({"input": sentences, "reply": reply}, ensure_ascii=False, indent=1), encoding="utf-8")
    answer = reply.get("structured_output")
    if not answer:
        sys.exit(f"no structured output, see {out}")
    print(json.dumps({
        "file": str(out), "seconds": round(time.time() - started),
        "sentences": len(sentences), "words": sum(len(s["words"]) for s in sentences),
        "problems": problems(sentences, answer), "turns": reply.get("num_turns"),
        "list_price_usd": reply.get("total_cost_usd"), "models": reply.get("modelUsage"),
    }, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
