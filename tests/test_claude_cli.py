# This file has been created with the assistance of an AI tool.
import json
import subprocess
import unittest
from unittest import mock

from ltbook import claude_cli
from ltbook.claude_cli import ModelStopped, check_account


def finished(code=0, stdout="", stderr=""):
    return subprocess.CompletedProcess([], code, stdout, stderr)


class ClaudeCliTest(unittest.TestCase):
    def run_with(self, result):
        with mock.patch.object(claude_cli.subprocess, "run", return_value=result) as run:
            return claude_cli.run({"context": "", "sentences": []}), run

    def test_account(self):
        for plan in ("team", "enterprise", None):
            with self.subTest(plan), self.assertRaises(ModelStopped):
                check_account({"loggedIn": True, "subscriptionType": plan})
        with self.assertRaises(ModelStopped):
            check_account({"loggedIn": False})
        check_account({"loggedIn": True, "subscriptionType": "pro"})
        check_account({"loggedIn": True, "subscriptionType": "max"})

    def test_answer_and_usage(self):
        reply = {"is_error": False, "structured_output": {"sentences": []}, "usage": {"output_tokens": 7}}
        (answer, usage), _ = self.run_with(finished(0, json.dumps(reply)))
        self.assertEqual((answer, usage), ({"sentences": []}, {"output_tokens": 7}))

    def test_answer_is_unpacked(self):
        reply = {"structured_output": {"sentences": [{"id": "1", "ru": "а", "words": ["0 а"]}]}}
        (answer, _), _ = self.run_with(finished(0, json.dumps(reply)))
        self.assertEqual(answer["sentences"][0]["words"], [{"i": 0, "ru": "а"}])

    def test_api_key_is_not_passed_to_child(self):
        reply = json.dumps({"structured_output": {"sentences": []}})
        with mock.patch.dict(claude_cli.os.environ, {"ANTHROPIC_API_KEY": "x", "ANTHROPIC_AUTH_TOKEN": "y"}):
            _, run = self.run_with(finished(0, reply))
        self.assertFalse({"ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"} & run.call_args.kwargs["env"].keys())

    def test_cli_error_becomes_model_stopped(self):
        limit = json.dumps({"is_error": True, "result": "limit reached, resets 5pm"})
        for result in (finished(1, limit), finished(0, limit)):
            with self.assertRaisesRegex(ModelStopped, "resets 5pm"):
                self.run_with(result)
        with self.assertRaisesRegex(ModelStopped, "broken"):
            self.run_with(finished(1, "", "broken"))

    def test_unusable_answer_is_empty_not_fatal(self):
        for reply in ({"is_error": True, "subtype": "error_max_structured_output_retries"},
                      {"is_error": False, "result": "нет"}):
            (answer, _), _ = self.run_with(finished(0, json.dumps(reply)))
            self.assertEqual(answer, {"sentences": []})

    def test_missing_program_and_timeout(self):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("claude", 1)):
            with mock.patch.object(claude_cli.subprocess, "run", side_effect=error):
                with self.assertRaises(ModelStopped):
                    claude_cli.run({})


if __name__ == "__main__":
    unittest.main()
