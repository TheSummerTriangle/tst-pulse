from datetime import datetime, timezone
from email.message import Message
import io
import json
import sys
import unittest
from unittest.mock import patch
import urllib.error

from tst_pulse import antigravity, claude, codex, opencode, http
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


class ClaudeTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2030, 1, 1, 23, 45, tzinfo=timezone.utc).timestamp()

    def test_session_weekly_and_model_specific(self):
        lines = ["Current session", "━━ 9% used", "Resets 1am (UTC)", "Current week (all models)", "20% used",
                 "Resets Jan 3, 2:15pm (UTC)", "Current week (Sonnet only)", "40% used", "Usage credits",
                 "74% used"]
        self.assertEqual(claude.normalize(lines, self.now), [
            Usage("Five-hour", 9, datetime(2030, 1, 2, 1, tzinfo=timezone.utc).timestamp()),
            Usage("Weekly", 20, datetime(2030, 1, 3, 14, 15, tzinfo=timezone.utc).timestamp()),
            Usage("Weekly · Sonnet only", 40, None),
        ])

    def test_missing_and_unknown_time_format(self):
        self.assertEqual(claude.normalize(["Current session", "0% used"], self.now),
                         [Usage("Five-hour", 0, None)])
        self.assertEqual(claude.normalize(["Current session", "Resets later"], self.now),
                         [Usage("Five-hour", None, None)])
        self.assertIsNone(claude.reset_time("Resets 25pm (UTC)", self.now))

    def test_distinguishes_native_errors(self):
        for line, code in [
            ("Quick safety check", "workspace_trust"), ("HTTP 429", "rate_limited"),
            ("Please run /login", "not_authenticated"), ("Couldn’t load usage data", "api_error"),
            ("Unknown slash command: /usage", "unsupported_version"),
        ]:
            self.assertEqual(claude.panel_error(line).code, code)

    @patch.object(claude, "executable", return_value=("/usr/bin/claude", "On PATH"))
    @patch.object(claude, "command")
    def test_signed_out_and_malformed_auth(self, run, _executable):
        for result, expected in [(json.dumps({"loggedIn": False}), "not_authenticated"), ("{", "parse_error")]:
            run.side_effect = [(0, "--safe-mode --strict-mcp-config"), (1, result)]
            with self.assertRaises(ProviderError) as err:
                claude.fetch({})
            self.assertEqual(err.exception.code, expected)


class AntigravityTests(unittest.TestCase):
    @patch.object(antigravity, "executable", return_value=("/usr/bin/agy", "On PATH"))
    @patch.object(antigravity, "command")
    def test_reads_model_groups_and_converts_remaining_to_used(self, run, _executable):
        reset = "2030-01-01T12:00:00Z"
        payload = {"status": "SUCCESS", "command": {"name": "usage", "data": {"groups": [
            {"name": "Gemini Models", "buckets": [
                {"name": "Weekly Limit Remaining", "remaining_fraction": 0.8, "reset_time": reset},
                {"name": "Five-Hour Limit Remaining", "remaining_fraction": 0},
                {"name": "Missing Limit Remaining", "remaining_fraction": False},
            ]},
            {"name": "Claude and GPT Models", "buckets": [
                {"name": "Weekly Limit Remaining", "remaining_fraction": 1},
            ]},
        ]}}}
        run.return_value = 0, json.dumps(payload)
        self.assertEqual(antigravity.fetch({}).windows, [
            Usage("Weekly · Gemini Models", 20, timestamp(reset)),
            Usage("Five-Hour · Gemini Models", 100, None),
            Usage("Weekly · Claude and GPT Models", 0, None),
        ])
        self.assertEqual(run.call_args.args[0], ["/usr/bin/agy", "usage", "--json"])

    def test_missing_quota_fails_without_fabricating_a_reading(self):
        payload = {"status": "SUCCESS", "command": {"name": "usage", "data": {"groups": []}}}
        with self.assertRaises(ProviderError) as err:
            antigravity.parse_usage(payload)
        self.assertEqual(err.exception.code, "quota_unavailable")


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
