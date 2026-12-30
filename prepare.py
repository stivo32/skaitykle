# This file has been created with the assistance of an AI tool.
import argparse
import sys
from pathlib import Path

from ltbook import claude_cli
from ltbook.book import prepare
from ltbook.extract import SourceError, load
from ltbook.morph import Morph

ROOT = Path(__file__).parent


def chapter_list(value: str) -> list[int]:
    result = []
    for item in value.split(","):
        first, _, last = item.partition("-")
        result += range(int(first), int(last or first) + 1)
    if not result:
        raise ValueError(value)
    return result


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Готовит литовский текст для читалки.")
    parser.add_argument("source", help="ссылка на статью Delfi, файл .txt, .epub или .pdf")
    parser.add_argument("--chapters", type=chapter_list, help="например 1-3,5")
    arguments = parser.parse_args()
    try:
        source = load(arguments.source, ROOT / "work")
        choose = arguments.source.lower().endswith(".epub") or len(source.chapters) > 1
        if choose and not arguments.chapters:
            print(f"{source.title}. Выберите главы: --chapters 1-3")
            for chapter in source.chapters:
                size = sum(len(p.text.split()) for p in chapter.paragraphs)
                print(f"{chapter.n:4}. {chapter.title} — слов: {size}")
            return 0
        claude_cli.check_account(claude_cli.account())
        path = prepare(source, arguments.chapters, claude_cli.run, Morph(ROOT / "dictionary"), ROOT)
    except SourceError as error:
        print(error, file=sys.stderr)
        return 1
    except claude_cli.ModelStopped as error:
        print(f"Остановлено: {error}\nГотовое сохранено. Чтобы продолжить, повторите ту же команду.", file=sys.stderr)
        return 1
    print(f"Готово: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
