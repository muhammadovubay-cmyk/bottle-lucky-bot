"""Unsigned browser-test identities must never be accepted on Railway."""
import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN")
os.environ.setdefault("WEBAPP_URL", "https://example.test")

import main


class DevAuthenticationGuardTests(unittest.TestCase):
    def test_local_dev_flag_allows_browser_testing(self):
        self.assertTrue(main._dev_auth_enabled(True, {}))

    def test_dev_flag_off_disables_browser_testing(self):
        self.assertFalse(main._dev_auth_enabled(False, {}))

    def test_railway_environment_disables_unsigned_auth(self):
        railway_keys = (
            "RAILWAY_ENVIRONMENT",
            "RAILWAY_ENVIRONMENT_NAME",
            "RAILWAY_PUBLIC_DOMAIN",
            "RAILWAY_STATIC_URL",
        )
        for key in railway_keys:
            with self.subTest(key=key):
                self.assertFalse(main._dev_auth_enabled(True, {key: "production"}))

    def test_empty_railway_markers_do_not_disable_local_dev(self):
        self.assertTrue(main._dev_auth_enabled(True, {
            "RAILWAY_ENVIRONMENT": "",
            "RAILWAY_PUBLIC_DOMAIN": "",
        }))

    def test_dev_identity_is_rejected_when_guard_is_disabled(self):
        with patch.object(main, "DEV_AUTH", False):
            self.assertIsNone(main.check_init_data("dev:attacker"))

    def test_dev_identity_is_accepted_only_when_guard_is_enabled(self):
        with patch.object(main, "DEV_AUTH", True):
            user = main.check_init_data("dev:local-test")
        self.assertEqual(user["first_name"], "local-test")
        self.assertGreater(user["id"], 0)

    def test_websocket_origin_uses_guarded_dev_flag(self):
        request = SimpleNamespace(headers={"Origin": "http://localhost:8080"})
        with patch.object(main, "DEV", True), patch.object(main, "DEV_AUTH", False):
            with patch.object(main.security, "websocket_origin_allowed", return_value=False) as origin_check:
                response = asyncio.run(main.ws_handler(request))
        self.assertEqual(response.status, 403)
        origin_check.assert_called_once_with("http://localhost:8080", main.WEBAPP_URL, dev=False)

    def test_owner_origin_uses_guarded_dev_flag(self):
        request = SimpleNamespace(headers={"Origin": "http://localhost:8080"})
        with patch.object(main, "DEV", True), patch.object(main, "DEV_AUTH", False):
            with patch.object(main.security, "websocket_origin_allowed", return_value=False) as origin_check:
                self.assertFalse(main.owner_origin_ok(request))
        origin_check.assert_called_once_with("http://localhost:8080", main.WEBAPP_URL, dev=False)


if __name__ == "__main__":
    unittest.main()
