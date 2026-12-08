import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tst_pulse import storage
from tst_pulse.engine import Engine, due, provider_view, refresh_provider
from tst_pulse.model import FRESH_FOR, ProviderError, Snapshot, Usage, countdown


class EngineTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.cache = self.root / "codex.json"
        environment = patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.root / "config")})
        environment.start()
        self.addCleanup(environment.stop)

    def test_expiration_and_reset_unknowns(self):
        now = 2000
        self.assertEqual(countdown(now + 60, now), "1m 00s")
        self.assertEqual(countdown(now + 86400, now), "1d 00h")
        self.assertEqual(countdown(now, now), "Reset due")
        state = {"updated_at": now, "windows": {"Five-hour": {"used": 0, "updated_at": now, "reset_at": now + 10}},
                 "reported": ["Five-hour"]}
        live = provider_view("codex", state, now, 20)["windows"]
        self.assertEqual((live[0]["used"], live[0]["remaining"], live[0]["freshness"]), (0, 100, "live"))
        self.assertIsNone(live[1]["used"])
        self.assertEqual(live[1]["freshness"], "unavailable")
        self.assertEqual(provider_view("codex", state, now + 10, 20)["windows"][0]["freshness"], "stale")
        state["windows"]["Five-hour"]["reset_at"] = None
        self.assertEqual(provider_view("codex", state, now + FRESH_FOR, 20)["freshness"], "stale")

    def test_backoff_and_stale_on_failure(self):
        live = Snapshot([Usage("Five-hour", 12, None)])
        error = ProviderError("rate_limited", "Rate limit", 900)
        with patch("tst_pulse.engine.FETCHERS", {"codex": lambda _: live}):
            refresh_provider("codex", self.root, False, {})
        with patch("tst_pulse.engine.FETCHERS", {"codex": lambda _: self.raise_error(error)}), \
                patch("tst_pulse.engine.time.time", return_value=time.time() + 301):
            refresh_provider("codex", self.root, False, {})
        state = storage.read(self.cache)
        view = provider_view("codex", state, time.time() + 302, 20)
        self.assertEqual((view["freshness"], view["connection"], view["windows"][0]["used"]), ("stale", "rate_limited", 12))
        with patch("tst_pulse.engine.time.time", return_value=state["attempted_at"]):
            self.assertAlmostEqual(due(state, True) - state["attempted_at"], 900)
        with patch("tst_pulse.engine.FETCHERS", {"codex": lambda _: self.raise_error(ProviderError("timeout", "Timed out"))}), \
                patch("tst_pulse.engine.time.time", return_value=state["retry_at"] + 1):
            refresh_provider("codex", self.root, False, {})
        state = storage.read(self.cache)
        self.assertAlmostEqual(state["retry_at"] - state["attempted_at"], 600)

    @staticmethod
    def raise_error(error):
        raise error

    def test_successful_partial_response_keeps_missing_primary_stale(self):
        initial = Snapshot([Usage("Five-hour", 12, None), Usage("Weekly", 73, None)])
        with patch("tst_pulse.engine.FETCHERS", {"codex": lambda _: initial}):
            refresh_provider("codex", self.root, False, {})
        partial = Snapshot([Usage("Weekly", 76, None)])
        now = time.time() + 60
        with patch("tst_pulse.engine.FETCHERS", {"codex": lambda _: partial}), \
                patch("tst_pulse.engine.time.time", return_value=now):
            refresh_provider("codex", self.root, True, {})
        view = provider_view("codex", storage.read(self.cache), now, 20)
        self.assertEqual([(row["used"], row["freshness"]) for row in view["windows"]], [(12, "stale"), (76, "live")])

    def test_lock_and_cooldown(self):
        path = self.root / "codex.lock"
        with patch("tst_pulse.engine.FETCHERS") as fetchers:
            with storage.lock(path):
                refresh_provider("codex", self.root, True, {})
            fetchers.__getitem__.assert_not_called()
            storage.write(self.cache, {"attempted_at": time.time()})
            refresh_provider("codex", self.root, True, {})
            fetchers.__getitem__.assert_not_called()

    def test_independent_refreshes(self):
        gate = threading.Event()
        def slow(_):
            if not gate.wait(3):
                raise AssertionError("A second provider did not run independently")
            raise ProviderError("timeout", "Timed out")
        def quick(_):
            gate.set()
            return Snapshot([Usage("Five-hour", 17, None)])
        original_read = storage.read
        with patch("tst_pulse.engine.FETCHERS", {"codex": slow, "claude": quick, "go": quick}):
            engine = Engine(root=self.root)
            self.addCleanup(engine.close)
            with patch("tst_pulse.engine.storage.read", side_effect=lambda path: (
                {"claude_native_private": True} if path == engine.config else original_read(path)
            )):
                engine.settings["claude_native_private"] = True
                engine.refresh()
                engine.wait()
                views = engine.views()
        self.assertEqual([view["freshness"] for view in views], ["unavailable", "live", "live"])
        self.assertEqual(views[0]["connection"], "timeout")
        self.assertEqual((self.root / "claude.json").stat().st_mode & 0o777, 0o600)

    def test_demo_isolated(self):
        with patch("tst_pulse.engine.FETCHERS") as fetchers, patch("tst_pulse.storage.read") as read:
            engine = Engine(demo=True, root=self.root)
            engine.refresh(manual=True)
            self.assertEqual([view["freshness"] for view in engine.views()], ["demo"] * 3)
            engine.close()
        fetchers.__getitem__.assert_not_called()
        read.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [])
