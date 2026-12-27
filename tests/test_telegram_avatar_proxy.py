import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN")
os.environ.setdefault("WEBAPP_URL", "https://example.test")

import main


class TelegramAvatarProxyTests(unittest.TestCase):
    def setUp(self):
        self.cache_patch = patch.object(main, "_AVATAR_CACHE", {})
        self.cache_patch.start()
        self.addCleanup(self.cache_patch.stop)
        self.request = SimpleNamespace(match_info={"uid": "77"})

    def run_handler(self):
        return asyncio.run(main.user_avatar(self.request))

    def test_avatar_is_downloaded_server_side_and_cached(self):
        bot = SimpleNamespace(
            get_file=AsyncMock(return_value=SimpleNamespace(file_path="photos/avatar.jpg")),
            download_file=AsyncMock(side_effect=lambda path, destination: destination.write(b"jpeg-bytes")),
        )
        with patch.object(main, "BOT", bot), patch.object(
            main.db, "load_user", return_value={"photo": "tgfile:photo-id"}
        ):
            first = self.run_handler()
            second = self.run_handler()

        self.assertEqual(first.status, 200)
        self.assertEqual(first.body, b"jpeg-bytes")
        self.assertEqual(first.content_type, "image/jpeg")
        self.assertEqual(first.headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(first.headers["Cache-Control"], "public, max-age=300")
        self.assertEqual(second.body, b"jpeg-bytes")
        bot.get_file.assert_awaited_once_with("photo-id")
        bot.download_file.assert_awaited_once()

    def test_invalid_uid_and_non_telegram_photo_return_404(self):
        self.request.match_info["uid"] = "not-an-id"
        with patch.object(main.db, "load_user") as load:
            self.assertEqual(self.run_handler().status, 404)
            load.assert_not_called()

        self.request.match_info["uid"] = "77"
        with patch.object(main.db, "load_user", return_value=None):
            self.assertEqual(self.run_handler().status, 404)

        with patch.object(main.db, "load_user", return_value={"photo": "https://example.test/avatar.png"}):
            self.assertEqual(self.run_handler().status, 404)

    def test_missing_bot_returns_503_without_exposing_file_id(self):
        with patch.object(main, "BOT", None), patch.object(
            main.db, "load_user", return_value={"photo": "tgfile:private-file-id"}
        ):
            response = self.run_handler()
        self.assertEqual(response.status, 503)
        self.assertNotIn(b"private-file-id", response.body or b"")

    def test_oversized_avatar_is_rejected_and_not_cached(self):
        bot = SimpleNamespace(
            get_file=AsyncMock(return_value=SimpleNamespace(file_path="photos/large.jpg")),
            download_file=AsyncMock(side_effect=lambda path, destination: destination.write(b"x" * (512 * 1024 + 1))),
        )
        with patch.object(main, "BOT", bot), patch.object(
            main.db, "load_user", return_value={"photo": "tgfile:large-id"}
        ):
            response = self.run_handler()
        self.assertEqual(response.status, 502)
        self.assertNotIn("large-id", main._AVATAR_CACHE)

    def test_advertised_oversized_avatar_is_rejected_before_download(self):
        bot = SimpleNamespace(
            get_file=AsyncMock(return_value=SimpleNamespace(
                file_path="photos/large.jpg", file_size=512 * 1024 + 1
            )),
            download_file=AsyncMock(),
        )
        with patch.object(main, "BOT", bot), patch.object(
            main.db, "load_user", return_value={"photo": "tgfile:large-advertised-id"}
        ):
            response = self.run_handler()
        self.assertEqual(response.status, 502)
        bot.download_file.assert_not_awaited()
        self.assertNotIn("large-advertised-id", main._AVATAR_CACHE)

    def test_telegram_download_error_returns_502_without_caching(self):
        bot = SimpleNamespace(
            get_file=AsyncMock(side_effect=RuntimeError("Telegram unavailable")),
            download_file=AsyncMock(),
        )
        with patch.object(main, "BOT", bot), patch.object(
            main.db, "load_user", return_value={"photo": "tgfile:broken-id"}
        ):
            response = self.run_handler()
        self.assertEqual(response.status, 502)
        self.assertNotIn("broken-id", main._AVATAR_CACHE)


if __name__ == "__main__":
    unittest.main()
