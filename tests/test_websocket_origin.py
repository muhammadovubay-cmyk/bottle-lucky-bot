"""WebSocket Origin tekshiruvi uchun birlik sinovlari."""
import unittest

from security import websocket_origin_allowed


class WebSocketOriginTests(unittest.TestCase):
    APP_URL = "https://bottle-lucky-bot-production.up.railway.app/"

    def test_allows_exact_application_origin(self):
        self.assertTrue(websocket_origin_allowed(
            "https://bottle-lucky-bot-production.up.railway.app",
            self.APP_URL,
        ))

    def test_ignores_application_path_but_not_origin(self):
        self.assertTrue(websocket_origin_allowed(
            "https://bottle-lucky-bot-production.up.railway.app",
            "https://bottle-lucky-bot-production.up.railway.app/miniapp",
        ))
        self.assertFalse(websocket_origin_allowed(
            "https://evil.example",
            self.APP_URL,
        ))

    def test_normalizes_default_https_port(self):
        self.assertTrue(websocket_origin_allowed(
            "https://bottle-lucky-bot-production.up.railway.app:443",
            self.APP_URL,
        ))

    def test_normalizes_default_port_on_configured_app_url(self):
        self.assertTrue(websocket_origin_allowed(
            "https://bottle-lucky-bot-production.up.railway.app",
            "https://bottle-lucky-bot-production.up.railway.app:443/",
        ))

    def test_non_default_ports_must_match(self):
        self.assertTrue(websocket_origin_allowed(
            "https://bottle-lucky-bot-production.up.railway.app:8443",
            "https://bottle-lucky-bot-production.up.railway.app:8443/",
        ))
        self.assertFalse(websocket_origin_allowed(
            "https://bottle-lucky-bot-production.up.railway.app:8443",
            self.APP_URL,
        ))

    def test_rejects_missing_or_malformed_origin(self):
        for origin in ("", "null", "not-a-url", "https://example.com/path",
                       "https://user@example.com", "https://example.com?x=1",
                       "https://example.com:invalid"):
            with self.subTest(origin=origin):
                self.assertFalse(websocket_origin_allowed(origin, self.APP_URL))

    def test_dev_allows_only_loopback_hosts(self):
        self.assertTrue(websocket_origin_allowed("http://localhost:8080", self.APP_URL, dev=True))
        self.assertTrue(websocket_origin_allowed("http://127.0.0.1:8080", self.APP_URL, dev=True))
        self.assertTrue(websocket_origin_allowed("http://[::1]:8080", self.APP_URL, dev=True))
        self.assertFalse(websocket_origin_allowed("http://localhost.evil.example", self.APP_URL, dev=True))
        self.assertFalse(websocket_origin_allowed("http://localhost:8080", self.APP_URL, dev=False))

    def test_rejects_untrusted_origin_even_with_same_hostname_suffix(self):
        self.assertFalse(websocket_origin_allowed(
            "https://bottle-lucky-bot-production.up.railway.app.evil.example",
            self.APP_URL,
        ))


if __name__ == "__main__":
    unittest.main()
