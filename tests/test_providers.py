from datetime import datetime, timezone
from email.message import Message
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import urllib.error

from tst_pulse import antigravity, codex, opencode, http
from tst_pulse.model import ProviderError, Usage, percentage, timestamp
from tst_pulse.process import command


class CodexTests(unittest.TestCase):
    def test_normalizes_windows_and_model_limits(self):
        base = {"limitId": "codex", "primary": {"usedPercent": 19, "windowDurationMins": 300, "resetsAt": 2000},
                "secondary": {"usedPercent": 42, "windowDurationMins": 10080}}
        model = {"limitName": "GPT Sample", "primary": {"usedPercent": 5, "windowDurationMins": 300}}
        rows = codex.normalize({"rateLimits": base, "rateLimitsByLimitId": {"codex": base, "gpt-sample": model}})
        self.assertEqual(rows, [Usage("Five-hour", 19, 2000), Usage("Weekly", 42, None),
                                Usage("Five-hour · GPT Sample", 5, None)])

    def test_account_must_be_chatgpt(self):
        self.assertEqual(codex.account_plan({"account": {"type": "chatgpt", "planType": "plus"}}), "ChatGPT Plus")
        for account, expected in [(None, "not_authenticated"), ({"type": "apiKey"}, "wrong_account")]:
            with self.assertRaises(ProviderError) as err:
                codex.account_plan({"account": account})
            self.assertEqual(err.exception.code, expected)

    def test_sparse_and_malformed_fields(self):
        self.assertEqual(codex.normalize({"rateLimits": {"primary": {"usedPercent": True}}}),
                         [Usage("Five-hour", None, None)])
        self.assertEqual(codex.normalize({"rateLimitsByLimitId": 4}), [])


class AntigravityTests(unittest.TestCase):
    def test_reads_quota_through_the_official_subcommand(self):
        payload = {"status": "SUCCESS", "num_turns": 0, "command": {"name": "usage", "data": {"groups": [
            {"name": "Gemini Models", "buckets": [
                {"id": "gemini-weekly", "window": "weekly", "remaining_fraction": 0.48357,
                 "reset_time": "2030-01-02T03:00:00Z"},
                {"id": "gemini-5h", "window": "5h", "remaining_fraction": 1,
                 "reset_time": "1970-01-01T00:00:00Z"},
            ]},
            {"name": "Claude and GPT models", "buckets": [
                {"id": "3p-weekly", "window": "weekly", "remaining_fraction": 0},
                {"id": "3p-5h", "window": "5h", "remaining_fraction": True},
            ]},
            {"name": "Another model pool", "buckets": [
                {"id": "another-weekly", "window": "weekly", "remaining_fraction": 0.97},
                {"id": "another-5h", "window": "5h", "remaining_fraction": 0, "disabled": True},
            ]},
        ]}}}
        with tempfile.TemporaryDirectory() as directory:
            cli = Path(directory) / "agy"
            cli.write_text(
                f"#!{sys.executable}\n"
                "import sys\n"
                "if sys.argv[1:] == ['--version']:\n"
                "    print('1.5.22')\n"
                "elif sys.argv[1:] == ['usage', '--json']:\n"
                "    print('CLI notice', file=sys.stderr)\n"
                f"    print({json.dumps(payload)!r})\n"
                "else:\n"
                "    sys.exit(2)\n"
            )
            cli.chmod(0o700)
            snapshot = antigravity.fetch({"agy_executable": str(cli)})
        self.assertEqual(snapshot.windows, [
            Usage("Gemini · Five-hour", 0, None),
            Usage("Gemini · Weekly", 51.643, datetime(2030, 1, 2, 3, tzinfo=timezone.utc).timestamp()),
            Usage("Claude / GPT · Five-hour", None, None),
            Usage("Claude / GPT · Weekly", 100, None),
            Usage("Another model pool · Weekly", 3, None),
        ])

    @patch.object(antigravity, "executable", return_value=("/test/agy", "Configured path"))
    @patch.object(antigravity, "command")
    def test_requires_supported_cli_and_classifies_signed_out(self, run, _executable):
        run.return_value = (0, "1.5.21\n")
        with self.assertRaises(ProviderError) as err:
            antigravity.fetch({})
        self.assertEqual(err.exception.code, "unsupported_version")
        self.assertEqual(run.call_count, 1)

        run.side_effect = [(0, "1.5.25\n"), (1, "Error: Please sign in to view account usage.")]
        with self.assertRaises(ProviderError) as err:
            antigravity.fetch({})
        self.assertEqual(err.exception.code, "not_authenticated")

    def test_rejects_unrelated_or_empty_success_data(self):
        for command_result, turns, expected in (("usage", 1, "parse_error"),
                                                ("other", 0, "parse_error"),
                                                ("usage", 0, "no_usage")):
            payload = {"status": "SUCCESS", "num_turns": turns,
                       "command": {"name": command_result, "data": {"groups": []}}}
            with self.assertRaises(ProviderError) as err:
                antigravity.normalize(payload)
            self.assertEqual(err.exception.code, expected)


class GoTests(unittest.TestCase):
    def test_go_windows(self):
        payload = {"usage": {"rolling": {"percent": 0, "resetsAt": "2030-01-02T10:00:00.000Z"},
                             "weekly": {"percent": 100, "status": "rate-limited"},
                             "monthly": {"percent": "12", "resetsAt": "invalid"}}}
        self.assertEqual(opencode.normalize(payload), [
            Usage("Five-hour", 0, datetime(2030, 1, 2, 10, tzinfo=timezone.utc).timestamp()),
            Usage("Weekly", 100, None), Usage("Monthly", None, None),
        ])

    @patch.object(opencode, "api_key", return_value="synthetic-test-value")
    @patch("urllib.request.build_opener")
    def test_handles_http_errors(self, build, _key):
        headers = Message()
        headers["Retry-After"] = "91"
        for status, expected in [(401, "not_authenticated"), (403, "forbidden"), (429, "rate_limited")]:
            build.return_value.open.side_effect = urllib.error.HTTPError(opencode.URL, status, "", headers, None)
            with self.assertRaises(ProviderError) as err:
                opencode.fetch({})
            self.assertEqual(err.exception.code, expected)
            self.assertEqual(err.exception.retry_after, 91)

    def test_retry_after_http_date(self):
        now = datetime(2030, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(http.retry_delay("Tue, 01 Jan 2030 00:02:00 GMT", now), 120)
        self.assertEqual(http.retry_delay("invalid", now), 0)
        self.assertIsNone(http.NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.com"))

    @patch.object(opencode, "api_key", return_value="synthetic-test-value")
    @patch("urllib.request.build_opener")
    def test_malformed_timeout_and_network_error(self, build, _key):
        for cause, expected in [(TimeoutError(), "timeout"), (urllib.error.URLError("offline"), "network_error")]:
            build.return_value.open.side_effect = cause
            with self.assertRaises(ProviderError) as err:
                opencode.fetch({})
            self.assertEqual(err.exception.code, expected)
        build.return_value.open.side_effect = None
        build.return_value.open.return_value = io.BytesIO(b"{broken")
        with self.assertRaises(ProviderError) as err:
            opencode.fetch({})
        self.assertEqual(err.exception.code, "parse_error")


class ProcessTests(unittest.TestCase):
    def test_subprocess_timeout(self):
        with self.assertRaises(ProviderError) as err:
            command([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.05)
        self.assertEqual(err.exception.code, "timeout")

    def test_model_validation(self):
        self.assertIsNone(percentage(float("nan")))
        self.assertIsNone(percentage(-1))
        self.assertIsNone(timestamp("2030-01-01T00:00:00"))
