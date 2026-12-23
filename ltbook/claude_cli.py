# This file has been created with the assistance of an AI tool.
import json
import os
import subprocess
import tempfile

from ltbook.ask import SCHEMA, SYSTEM, unpack

MODEL = "claude-sonnet-5-6"
PERSONAL_PLANS = {"pro", "max"}
API_VARIABLES = {"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX"}


class ModelStopped(Exception):
    pass


def _claude(arguments: list[str], text: str = "") -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in API_VARIABLES}
    try:
        with tempfile.TemporaryDirectory() as empty:
            return subprocess.run(["claude", *arguments], input=text, cwd=empty, env=env, capture_output=True,
                                  text=True, encoding="utf-8", timeout=900)
    except FileNotFoundError as error:
        raise ModelStopped("Не найдена команда claude. Установите Claude Code.") from error
    except subprocess.TimeoutExpired as error:
        raise ModelStopped("Модель не ответила за 15 минут.") from error


def account() -> dict:
    result = _claude(["auth", "status"])
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise ModelStopped(f"Не удалось проверить вход: {result.stderr or result.stdout}") from error


def check_account(status: dict) -> None:
    if not status.get("loggedIn"):
        raise ModelStopped("Вход не выполнен. Запустите claude auth login и войдите в личный аккаунт.")
    plan = status.get("subscriptionType")
    if plan not in PERSONAL_PLANS:
        raise ModelStopped(f"Вход выполнен по плану «{plan}». Тексты разбирает только личная подписка Pro или Max.")


def run(request: dict) -> tuple[dict, dict]:
    result = _claude([
        "-p", "--model", MODEL, "--effort", "medium", "--output-format", "json",
        "--json-schema", json.dumps(SCHEMA), "--system-prompt", SYSTEM, "--tools", "",
        "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands",
    ], json.dumps(request, ensure_ascii=False))
    try:
        reply = json.loads(result.stdout)
    except json.JSONDecodeError as error:
        raise ModelStopped((result.stderr or result.stdout).strip() or "claude завершился без ответа") from error
    usage = reply.get("usage") or {}
    if "structured_output" in (reply.get("subtype") or ""):
        return {"sentences": []}, usage
    if result.returncode or reply.get("is_error"):
        raise ModelStopped(reply.get("result") or result.stderr.strip() or "claude вернул ошибку")
    return unpack(reply.get("structured_output") or {"sentences": []}), usage
