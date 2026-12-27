import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN")
os.environ.setdefault("WEBAPP_URL", "https://example.test")

import main


class TelegramProfileApiTests(unittest.TestCase):
    def setUp(self):
        main._PROFILE_REFRESH_AT.clear()

    def run_refresh(self, bot, uid=77):
        # Monotonic vaqt 45 soniyadan kichik bo'lgan yangi server startini ham qoplaydi.
        with patch.object(main, "BOT", bot), patch.object(main.time, "monotonic", return_value=1.0):
            return asyncio.run(main.refresh_telegram_profile(uid))

    def test_latest_photo_size_and_first_name_are_saved(self):
        bot = SimpleNamespace(
            get_chat=AsyncMock(return_value=SimpleNamespace(first_name="Fresh Name")),
            get_user_profile_photos=AsyncMock(return_value=SimpleNamespace(
                total_count=1,
                photos=[[
                    SimpleNamespace(file_id="small-file", file_size=100, width=64, height=64),
                    SimpleNamespace(file_id="large-file", file_size=900, width=320, height=320),
                ]],
            )),
        )
        with patch.object(main.db, "update_telegram_profile", return_value=True) as save:
            self.assertTrue(self.run_refresh(bot))
        save.assert_called_once_with(77, name="Fresh Name", photo="tgfile:large-file")
        bot.get_chat.assert_awaited_once_with(77)
        bot.get_user_profile_photos.assert_awaited_once_with(77, limit=1)

    def test_removed_avatar_is_cleared(self):
        bot = SimpleNamespace(
            get_chat=AsyncMock(return_value=SimpleNamespace(first_name="Fresh Name")),
            get_user_profile_photos=AsyncMock(return_value=SimpleNamespace(total_count=0, photos=[])),
        )
        with patch.object(main.db, "update_telegram_profile", return_value=True) as save:
            self.assertTrue(self.run_refresh(bot))
        save.assert_called_once_with(77, name="Fresh Name", photo="")

    def test_telegram_failure_does_not_overwrite_saved_profile(self):
        bot = SimpleNamespace(
            get_chat=AsyncMock(side_effect=RuntimeError("Telegram unavailable")),
            get_user_profile_photos=AsyncMock(),
        )
        with patch.object(main.db, "update_telegram_profile") as save:
            self.assertFalse(self.run_refresh(bot))
        save.assert_not_called()
        bot.get_chat.assert_awaited_once_with(77)
        bot.get_user_profile_photos.assert_not_awaited()

    def test_refresh_is_throttled_per_user(self):
        bot = SimpleNamespace(
            get_chat=AsyncMock(return_value=SimpleNamespace(first_name="Fresh Name")),
            get_user_profile_photos=AsyncMock(return_value=SimpleNamespace(total_count=0, photos=[])),
        )
        with patch.object(main.db, "update_telegram_profile", return_value=True) as save:
            self.assertTrue(self.run_refresh(bot))
            self.assertFalse(self.run_refresh(bot))
        self.assertEqual(save.call_count, 1)
        self.assertEqual(bot.get_chat.await_count, 1)


if __name__ == "__main__":
    unittest.main()
