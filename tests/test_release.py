import io
from datetime import datetime, timezone
from email.message import Message
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

import pexpect

from tst_pulse import additional, claude, http, opencode, storage
from tst_pulse.engine import DEMO_NOW, Engine, due, subscription_total
from tst_pulse.history import History
from tst_pulse.model import Metric, ProviderError, Snapshot, Usage
from tst_pulse.presentation import export
from tst_pulse.process import child_env
from tst_pulse.providers import configured
from tst_pulse.theme import PALETTES
from scripts.privacy_check import Audit


class IsolatedTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = {variable: str(self.root / part) for variable, part in (
            ("XDG_CONFIG_HOME", "config"), ("XDG_CACHE_HOME", "cache"),
            ("XDG_DATA_HOME", "data"), ("XDG_STATE_HOME", "state"),
        )}
        patcher = patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)


class ProviderManagement(IsolatedTest):
    def test_migrates_legacy_settings_and_cache(self):
        storage.update_config(prices={"codex": 21}, pinned=True, claude_cwd=str(self.root))
        storage.write(storage.cache_path() / "codex.json", {
            "attempted_at": DEMO_NOW, "updated_at": DEMO_NOW, "reported": ["Five-hour"],
            "windows": {"Five-hour": {"used": 33, "updated_at": DEMO_NOW, "reset_at": DEMO_NOW + 500}},
        })
        engine = Engine()
        self.addCleanup(engine.close)
        self.assertEqual(engine.enabled(), ["codex", "claude", "go"])
        before = engine.views(now=DEMO_NOW)
        self.assertEqual(subscription_total(before), 51)
        self.assertEqual(before[0]["windows"][0]["used"], 33)
        self.assertEqual(before[2]["unavailable_metrics"], ["Free-model quota"])
        engine.change_provider("add", "local")
        engine.change_provider("disable", "claude")
        engine.change_provider("up", "local")
        engine.change_provider("remove", "codex")
        self.assertEqual(engine.enabled(), ["local", "go"])
        self.assertEqual(engine.settings["prices"], {"codex": 21})
        self.assertTrue(engine.settings["pinned"])

    def test_only_enabled_adapters_refresh(self):
        storage.update_config(providers=[{"id": "local", "enabled": True}, {"id": "go", "enabled": False}])
        recent = Snapshot([], metrics=(Metric("Requests", 12, "requests", "count"),))
        with patch("tst_pulse.engine.FETCHERS", {"local": lambda _: recent}):
            engine = Engine()
            self.addCleanup(engine.close)
            self.assertTrue(engine.refresh())
            engine.wait()
            self.assertFalse(engine.refresh(manual=True))
            views = engine.views()
        self.assertEqual([view["id"] for view in views], ["local"])
        self.assertEqual(views[0]["metrics"][0]["display"], "12 req")
        self.assertEqual(views[0]["windows"], [])

    def test_other_process_disables_provider_and_updates_theme(self):
        engine = Engine()
        self.addCleanup(engine.close)
        storage.update_config(providers=[], theme="Latte")
        with patch("tst_pulse.engine.FETCHERS", {}):
            self.assertFalse(engine.refresh())
        self.assertEqual(engine.views(), [])
        self.assertEqual(engine.settings["theme"], "Latte")
        self.assertEqual(configured({"providers": []}), [])

    def test_demo_stays_deterministic_and_mocha(self):
        storage.update_config(theme="Latte", providers=[])
        demo = Engine(demo=True)
        self.addCleanup(demo.close)
        with patch("tst_pulse.engine.time.time", return_value=DEMO_NOW + 50000):
            first = demo.views()
        self.assertEqual(first, demo.views())
        self.assertEqual(first[0]["windows"][0]["countdown"], "3h 03m")
        self.assertEqual(first[0]["accent"], PALETTES["Mocha"]["blue"])


class AdditionalTests(IsolatedTest):
    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "regular-fixture", "OPENROUTER_MANAGEMENT_KEY": "management-fixture"})
    @patch.object(http, "get")
    def test_openrouter_separates_requests_spending_and_credits(self, request):
        request.return_value = {"data": {
            "free_model_daily_requests": {"limit": 73, "remaining": 49, "used": 24},
            "usage_daily": 0, "usage_monthly": 12.32, "limit": 20, "limit_remaining": 8, "label": "omit this label",
        }}
        result = additional.openrouter({})
        self.assertEqual(result.metrics, (Metric("Daily free allowance", 73, "requests", "count", consumed=24),
                                          Metric("Daily key spending", 0, "usd", "spend")))
        self.assertAlmostEqual(result.windows[0].used, 100 * 24 / 73)
        self.assertIsNotNone(result.windows[0].reset_at)
        self.assertNotIn("omit this label", repr(result))
        self.assertEqual(request.call_args.args[:2], (additional.OPENROUTER_KEY, "regular-fixture"))
        request.return_value = {"data": {"total_credits": 20, "total_usage": 21.25}}
        result = additional.openrouter_credits({})
        self.assertEqual(result.metrics[0], Metric("Credits available", -1.25, "usd", "balance",
                                                   consumed=21.25, capacity=20))
        self.assertEqual(request.call_args.args[:2], (additional.OPENROUTER_CREDITS, "management-fixture"))

    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "fixture", "OPENROUTER_MANAGEMENT_KEY": ""})
    @patch.object(http, "get")
    def test_openrouter_missing_zero_and_partial_quota(self, request):
        request.return_value = {"data": {"usage_daily": 1.2, "limit": 50, "limit_remaining": 30, "usage": 20}}
        result = additional.openrouter({})
        self.assertIsNone(result.windows[0].used)
        self.assertIsNone(result.metrics[0].value)
        self.assertEqual(result.metrics[1].value, 1.2)
        request.return_value = {"data": {"free_model_daily_requests": {"limit": 0, "remaining": 0, "used": 0}}}
        result = additional.openrouter({})
        self.assertIsNone(result.windows[0].used)
        self.assertEqual([row.value for row in result.metrics], [0])
        request.return_value = {"data": {"free_model_daily_requests": {"limit": 80, "used": 20}}}
        self.assertEqual(additional.openrouter({}).windows[0].used, 25)
        request.return_value = {"data": {"free_model_daily_requests": {"limit": 80, "used": 20, "remaining": 40}}}
        self.assertEqual(additional.openrouter({}).windows[0].used, 25)

    def test_openrouter_retries_legacy_missing_key_after_upgrade(self):
        self.assertEqual(due({"error_code": "not_authenticated", "retry_at": DEMO_NOW + 3600},
                             False, "openrouter"), 0)

    def test_openrouter_daily_reset_uses_next_utc_midnight(self):
        self.assertEqual(additional.next_utc_midnight(datetime(2030, 1, 1, 23, 59, tzinfo=timezone.utc)),
                         datetime(2030, 1, 2, tzinfo=timezone.utc))
        self.assertEqual(additional.next_utc_midnight(datetime(2030, 1, 2, tzinfo=timezone.utc)),
                         datetime(2030, 1, 3, tzinfo=timezone.utc))

    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "", "OPENROUTER_API_KEY_WORK": "", "OPENCODE_DB": ""})
    def test_openrouter_discovers_opencode_credential(self):
        directory = storage.xdg("XDG_DATA_HOME", "~/.local/share") / "opencode"
        storage.write(directory / "auth.json", {"openrouter": {"type": "api", "key": "legacy-fixture"}})
        self.assertEqual(additional.openrouter_key({}), "legacy-fixture")
        with sqlite3.connect(directory / "opencode.db") as db:
            db.execute("CREATE TABLE credential (id, integration_id, value, active, time_created)")
            db.executemany("INSERT INTO credential VALUES (?, ?, ?, ?, ?)", [
                ("1", "openrouter", '{"type":"key","key":"active-fixture"}', 1, 1),
                ("2", "openrouter", '{"type":"key","key":"newer-fixture"}', 0, 2),
                ("3", "other-provider", '{"type":"key","key":"other-fixture"}', 1, 3),
            ])
        self.assertEqual(additional.openrouter_key({}), "active-fixture")
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "explicit-fixture"}):
            self.assertEqual(additional.openrouter_key({}), "explicit-fixture")
        with self.assertRaises(ProviderError) as error:
            additional.openrouter_key({"_account_alias": "work"})
        self.assertEqual(error.exception.code, "missing_credentials")

    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "synthetic-secret"})
    def test_openrouter_classifies_redacted_http_failures(self):
        headers = Message()
        headers["Retry-After"] = "60"
        for status, expected in ((401, "invalid_credentials"), (403, "forbidden"), (429, "rate_limited"),
                                 (503, "api_error"), (None, "network_error")):
            with self.subTest(status=status), patch("urllib.request.build_opener") as opener:
                opener.return_value.open.side_effect = (
                    HTTPError(additional.OPENROUTER_KEY, status, "synthetic-secret", headers,
                              io.BytesIO(b"synthetic-secret")) if status else URLError("synthetic-secret")
                )
                with self.assertRaises(ProviderError) as error:
                    additional.openrouter({})
                self.assertEqual(error.exception.code, expected)
                self.assertNotIn("synthetic-secret", str(error.exception))
                request = opener.return_value.open.call_args.args[0]
                self.assertEqual(request.get_method(), "GET")
                self.assertEqual(request.full_url, additional.OPENROUTER_KEY)
                if status == 429:
                    self.assertEqual(error.exception.retry_after, 60)
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "invalid\nsecret"}):
            with self.assertRaises(ProviderError) as error:
                additional.openrouter({})
            self.assertEqual(error.exception.code, "invalid_credentials")
            self.assertNotIn("secret", str(error.exception))

    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "regular-fixture", "OPENROUTER_MANAGEMENT_KEY": ""})
    @patch.object(http, "get")
    def test_openrouter_widget_refresh_with_optional_credits_failure(self, request):
        def response(url, key, _provider, **_options):
            if url == additional.OPENROUTER_CREDITS:
                self.assertEqual(key, "management-fixture")
                raise ProviderError("forbidden", "Management key permissions required.")
            self.assertEqual(key, "regular-fixture")
            return {"data": {"free_model_daily_requests": {"limit": 73, "remaining": 49, "used": 24},
                             "label": "regular-fixture", "usage_daily": 0.21}}

        request.side_effect = response
        storage.update_config(providers=[{"id": "openrouter", "enabled": True}])
        engine = Engine()
        self.addCleanup(engine.close)
        self.assertEqual(engine.enabled(), ["openrouter"])
        with patch.dict(os.environ, {"OPENROUTER_MANAGEMENT_KEY": "management-fixture"}):
            self.assertEqual(engine.enabled(), ["openrouter", "router-credits"])
            engine.refresh()
            engine.wait()
            regular, = export(engine)["providers"]
            self.assertEqual(regular["freshness"], "live")
            quota, = regular["rows"]
            self.assertEqual((quota["name"], quota["display"]), ("Daily", "67%"))
            self.assertEqual(quota["detail"], "24 req used of 73 req\nDaily key spending $0.21")
            self.assertAlmostEqual(quota["fill"], 100 * 24 / 73)
            self.assertEqual(regular["connection_detail"], "Credits: Insufficient OpenRouter key permissions")
            self.assertNotIn("fixture", repr(export(engine)))
            self.assertNotIn("regular-fixture", repr(export(engine, diagnostics=True)))
            self.assertNotIn("regular-fixture", (storage.cache_path() / "openrouter.json").read_text())
            engine.change_provider("disable", "openrouter")
            self.assertEqual(engine.enabled(), [])
            engine.change_provider("enable", "openrouter")
            engine.change_provider("disable", "router-credits")
            self.assertEqual(engine.enabled(), ["openrouter"])

    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "regular-fixture", "OPENROUTER_MANAGEMENT_KEY": "management-fixture"})
    @patch.object(http, "get")
    def test_openrouter_widget_combines_authenticated_credits_with_daily_quota(self, request):
        for purchased, used, display, fill in ((100, 43.6, "56%", 43.6), (100, 112, "0%", 100),
                                                (0, 0, "—", None), (None, 2, None, None)):
            with self.subTest(purchased=purchased, used=used):
                root = self.root / str(purchased) / str(used)
                request.side_effect = lambda url, *_args, **_kwargs: {"data": (
                    {"total_credits": purchased, "total_usage": used} if url == additional.OPENROUTER_CREDITS
                    else {"free_model_daily_requests": {"limit": 80, "used": 20}})}
                storage.update_config(providers=[{"id": "openrouter", "enabled": True}], remaining=True)
                engine = Engine(root=root)
                try:
                    engine.refresh()
                    engine.wait()
                    card, = export(engine)["providers"]
                finally:
                    engine.close()
                daily = card["rows"][0]
                self.assertEqual((daily["name"], daily["fill"], daily["display"]), ("Daily", 25, "75%"))
                if display is None:
                    self.assertEqual(len(card["rows"]), 1)
                else:
                    credit = card["rows"][1]
                    self.assertEqual((credit["name"], credit["fill"], credit["display"]), ("Credits", fill, display))
                    self.assertIn("Credit balance", credit["detail"])

    @patch.dict(os.environ, {"TST_PULSE_COPILOT_TOKEN": "synthetic-value"})
    @patch.object(http, "get")
    def test_copilot_uses_account_handle_only_in_request(self, request):
        login = "demo-user"
        request.side_effect = [{"login": login, "email": "omitted"}, {"usageItems": [
            {"product": "Copilot AI Credits", "unitType": "ai-credits", "grossQuantity": 8.5,
             "netAmount": 0.02, "tokenInput": 100, "tokenOutput": 40, "repositoryName": "omit this"},
        ]}]
        result = additional.copilot({})
        self.assertEqual([(row.value, row.unit) for row in result.metrics], [(8.5, "credits"), (0.02, "usd")])
        self.assertIn("/users/demo-user/settings/billing/ai_credit/usage?", request.call_args.args[0])
        self.assertNotIn(login, repr(result))
        self.assertNotIn("omit this", repr(result))

    def test_copilot_legacy_requests_and_malformed_units(self):
        result = additional.copilot_metrics({"usageItems": [
            {"product": "Copilot", "unitType": "requests", "grossQuantity": 56, "netAmount": 0},
        ]}, report="premium_request")
        self.assertEqual([(row.value, row.unit) for row in result], [(56, "requests"), (0, "usd")])
        with self.assertRaises(ProviderError):
            additional.copilot_metrics({"usageItems": [{"unitType": "minutes"}]})

    def test_local_file_keeps_only_aggregate_fields(self):
        path = additional.local_usage_path()
        storage.write(path, {"input_tokens": 1024, "output_tokens": 50, "requests": 2, "comment": "omit this"})
        response = additional.local_usage({})
        self.assertEqual([item.value for item in response.metrics], [1024, 50, 2])
        self.assertNotIn("omit this", repr(response))

    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "synthetic-value"})
    def test_child_environment_and_go_storage_permissions(self):
        self.assertNotIn("OPENROUTER_API_KEY", child_env("/usr/bin/codex"))
        path = storage.xdg("XDG_DATA_HOME", "~/.local/share") / "opencode" / "auth.json"
        storage.write(path, {"opencode-go": {"type": "api", "key": "synthetic-value"}})
        with patch.dict(os.environ, {"OPENCODE_GO_API_KEY": ""}):
            self.assertEqual(opencode.api_key(), "synthetic-value")
            path.chmod(0o644)
            with self.assertRaises(ProviderError) as err:
                opencode.api_key()
            self.assertEqual(err.exception.code, "store_permissions")

    def test_redacted_parse_errors(self):
        with patch("urllib.request.build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(b'broken data with account identifiers')
            with self.assertRaises(ProviderError) as err:
                http.get(additional.OPENROUTER_KEY, "synthetic-value", "OpenRouter")
        self.assertNotIn("account identifiers", str(err.exception))


class HistoryTests(IsolatedTest):
    def test_notification_deduplication_and_reset(self):
        history = History(self.root / "history.sqlite3")
        now = DEMO_NOW
        for offset, value in [(0, 70), (300, 76), (600, 92), (700, 92), (800, 100), (900, 100)]:
            history.record("codex", Snapshot([Usage("Five-hour", value, now + 1000)]), now + offset, 30, True)
        second_process = History(history.path)
        self.assertEqual([event for _, _, event in second_process.take_notices(["codex"], now + 900)], ["75", "90", "100"])
        self.assertEqual(history.take_notices(["codex"], now + 900), [])
        history.record("codex", Snapshot([Usage("Five-hour", 0, now + 6000)]), now + 1010, 30, True)
        history.record("codex", Snapshot([Usage("Five-hour", 76, now + 6000)]), now + 1200, 30, True)
        self.assertEqual([event for _, _, event in history.take_notices(["codex"], now + 1200)], ["reset", "75"])

    def test_history_retention_periods_and_clear(self):
        history = History(self.root / "history.sqlite3")
        now = DEMO_NOW
        sample = Snapshot([], metrics=(Metric("Requests", 12, "requests", "count"),))
        for when in (now - 20 * 86400, now - 2 * 86400, now):
            history.record("local", sample, when, 30, False)
        for days, expected in ((1, 1), (7, 2), (30, 3)):
            self.assertEqual(len(history.series("local", days, now)[0]["points"]), expected)
        history.prune(1, now)
        self.assertEqual(len(history.series("local", 30, now)[0]["points"]), 1)
        history.clear()
        self.assertEqual(history.series("local", 30, now), [])
        self.assertEqual(history.path.stat().st_mode & 0o777, 0o600)


class NativeGuardTests(IsolatedTest):
    def test_managed_claude_stops_before_spawn(self):
        with patch.object(claude, "managed_policy_present", return_value=True), patch.object(claude, "command") as command:
            with self.assertRaises(ProviderError) as err:
                claude.fetch({})
        self.assertEqual(err.exception.code, "managed_policy")
        command.assert_not_called()

    def test_claude_never_submits_an_unadvertised_command(self):
        sent = []
        frames = iter(["❯", "\x1b[H\x1b[2J❯ /usage-credits   Billing"])
        def read(*_args):
            try:
                return next(frames)
            except StopIteration:
                raise pexpect.EOF("closed") from None
        fake = SimpleNamespace(pid=-1, send=sent.append, read_nonblocking=read, close=lambda **_: None)
        with patch("pexpect.spawn", return_value=fake), patch.object(claude.os, "killpg"):
            with self.assertRaises(ProviderError):
                claude.pty_usage("/path/to/claude", self.root, {})
        self.assertEqual(sent, ["/usage"])

    def test_claude_does_not_acknowledge_trust_prompt(self):
        sent = []
        fake = SimpleNamespace(pid=-1, send=sent.append, close=lambda **_: None,
                               read_nonblocking=lambda *_: "Quick safety check: trust this folder")
        with patch("pexpect.spawn", return_value=fake), patch.object(claude.os, "killpg"):
            with self.assertRaises(ProviderError) as err:
                claude.pty_usage("/path/to/claude", self.root, {})
        self.assertEqual(err.exception.code, "workspace_trust")
        self.assertEqual(sent, [])


class PublicationTests(unittest.TestCase):
    def test_audit_flags_without_echoing(self):
        candidate = b"-----BEGIN " + b"PRIVATE KEY-----"
        audit = Audit()
        audit.scan("fixture", "synthetic-path", candidate)
        self.assertEqual(len(audit.issues), 1)
        self.assertNotIn(candidate.decode(), str(audit.issues))
        self.assertNotIn("synthetic-path", str(audit.issues))
