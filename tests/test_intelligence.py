import unittest
from unittest.mock import Mock, patch

from tst_pulse import additional
from tst_pulse.intelligence import assess, forecast, recommend
from tst_pulse.engine import DEMO_NOW
from tst_pulse.providers import valid_id


class IntelligenceTests(unittest.TestCase):
    def test_long_window_overrides_short(self):
        fresh = lambda name, used: {"name": name, "used": used, "freshness": "live", "reset_at": None}
        view = {"windows": [fresh("Five-hour", 5), fresh("Weekly", 100)], "connection": "connected"}
        self.assertEqual(assess(view, DEMO_NOW)[0], "Exhausted")
        view["windows"][1].update(used=10, freshness="stale")
        self.assertEqual(assess(view, DEMO_NOW)[0], "Unknown")

    def test_recommendation_preferences_never_select_exhausted(self):
        views = [{"id":"a","name":"A","health":"Exhausted"}, {"id":"b","name":"B","health":"Available","reason":"Fresh."}]
        self.assertEqual(recommend(views, "a"), "Recommended: B. Fresh.")

    def test_forecast_requires_stable_same_cycle_samples(self):
        reset = DEMO_NOW + 3600
        pts = [(DEMO_NOW - 1200 + i * 300, 55 + i * 10, reset) for i in range(5)]
        self.assertEqual(forecast(pts, 95, DEMO_NOW, reset), 150)
        self.assertIsNone(forecast(pts, 95, DEMO_NOW, reset + 500))
        self.assertIsNone(forecast(pts, 95, DEMO_NOW + 500, reset))
        self.assertIsNone(forecast(pts[1:], 95, DEMO_NOW, reset))
        pts[2] = (pts[2][0], 3, reset)
        self.assertIsNone(forecast(pts, 95, DEMO_NOW, reset))

    def test_aliases_do_not_change_native_cli_identity(self):
        self.assertTrue(valid_id("openrouter:work"))
        self.assertFalse(valid_id("claude:work"))
        self.assertFalse(valid_id("openrouter:a/b"))

    @patch("tst_pulse.http.authorized_key", return_value="synthetic-value")
    @patch("tst_pulse.http.get", return_value={"is_available": True, "balance_infos": [
        {"currency": "CNY", "total_balance": "3.50"}, {"currency": "USD", "total_balance": "8.17"}
    ]})
    def test_deepseek_preserves_currencies(self, request, key):
        result = additional.deepseek({"_account_alias": "work"})
        self.assertEqual([(meter.unit, meter.value) for meter in result.metrics], [("cny", 3.5), ("usd", 8.17)])
        self.assertTrue(result.available)


class RecoveryTests(unittest.TestCase):
    def test_allow_retry_after_backward_wall_clock_change(self):
        from tst_pulse.engine import due
        state = {"attempted_at": 1000, "retry_at": 1800, "error_code": "rate_limited"}
        with patch("tst_pulse.engine.time.time", return_value=900):
            self.assertEqual(due(state, False), 1800)
            self.assertEqual(due(state | {"error_code": "network_error"}, False), 0)
        with patch("tst_pulse.engine.time.time", return_value=1050):
            self.assertEqual(due(state, False), 1800)

    def test_corrupt_cache_does_not_abort_other_providers(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tst_pulse.engine import Engine
        from tst_pulse import storage
        with TemporaryDirectory() as path:
            root = Path(path)
            (root / "codex.json").write_bytes(b"interrupted cache")
            storage.write(root / "go.json", {
                "updated_at": DEMO_NOW, "reported": ["Five-hour"], "windows": {
                    "Five-hour": {"updated_at": DEMO_NOW, "used": 30}
                }
            })
            with patch("tst_pulse.engine.storage.config_path", return_value=root / "config.json"):
                engine = Engine(root=root)
                try:
                    views = engine.views(DEMO_NOW)
                    self.assertIsNone(views[0]["windows"][0]["used"])
                    self.assertEqual(views[-1]["windows"][0]["used"], 30)
                finally:
                    engine.close()


class RefreshRecoveryTests(unittest.TestCase):
    def test_offline_snapshot_is_stale_until_successful_retry(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tst_pulse.engine import provider_view, refresh_provider
        from tst_pulse.model import ProviderError, Snapshot, Usage
        from tst_pulse import storage

        readings = [Snapshot([Usage("Five-hour", 25, DEMO_NOW + 4000)]),
                    ProviderError("network_error", "Provider unreachable."),
                    Snapshot([Usage("Five-hour", 28, DEMO_NOW + 4000)])]
        with TemporaryDirectory() as path:
            root = Path(path)
            fetch = Mock(side_effect=readings)
            with patch("tst_pulse.engine.FETCHERS", {"codex": fetch}):
                for offset, expected in ((0, "live"), (301, "stale"), (602, "live")):
                    now = DEMO_NOW + offset
                    with patch("tst_pulse.engine.time.time", return_value=now):
                        refresh_provider("codex", root, False, {})
                    view = provider_view("codex", storage.read(root / "codex.json"), now, 20)
                    self.assertEqual(view["windows"][0]["freshness"], expected)
            self.assertEqual(fetch.call_count, 3)

    def test_dead_process_releases_usage_lock(self):
        import os
        from pathlib import Path
        import subprocess
        import sys
        from tempfile import TemporaryDirectory
        from tst_pulse import storage

        with TemporaryDirectory() as path:
            lock = Path(path) / "provider.lock"
            code = """
import os, sys
from pathlib import Path
from tst_pulse.storage import lock
with lock(Path(sys.argv[1])):
    os._exit(7)
"""
            stopped = subprocess.run([sys.executable, "-c", code, os.fspath(lock)], timeout=5)
            self.assertEqual(stopped.returncode, 7)
            with storage.lock(lock, blocking=False) as acquired:
                self.assertTrue(acquired)
