import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN")
os.environ.setdefault("WEBAPP_URL", "https://example.test")

import main


class TelegramProfileBroadcastTests(unittest.TestCase):
    def run_async(self, awaitable):
        return asyncio.run(awaitable)

    def test_profile_change_updates_room_and_notifies_active_staff(self):
        player = {"name": "Old Name", "photo": "tgfile:old"}
        room = SimpleNamespace(
            players={77: player},
            state=lambda: {"t": "state"},
            broadcast=AsyncMock(),
        )
        owner_ws = SimpleNamespace(send_str=AsyncMock())
        admin_ws = SimpleNamespace(send_str=AsyncMock())
        player_ws = SimpleNamespace(send_str=AsyncMock())
        staff_room = SimpleNamespace(players={
            1: {"ws": owner_ws},
            2: {"ws": admin_ws},
            3: {"ws": player_ws},
        })
        fresh = {"name": "New Name", "photo": "tgfile:new"}

        with patch.object(main, "refresh_telegram_profile", new=AsyncMock(return_value=True)), \
             patch.object(main.db, "load_user", return_value=fresh), \
             patch.object(main.db, "role_of", side_effect=lambda uid: {
                 1: "owner", 2: "admin", 3: None
             }.get(uid)), \
             patch.object(main, "rooms", [room, staff_room]):
            result = self.run_async(main.apply_profile_refresh(77, room))

        self.assertTrue(result)
        self.assertEqual(player["name"], "New Name")
        self.assertEqual(player["photo"], "tgfile:new")
        room.broadcast.assert_awaited_once_with({"t": "state"})
        owner_ws.send_str.assert_awaited_once()
        admin_ws.send_str.assert_awaited_once()
        player_ws.send_str.assert_not_awaited()
        import json
        message = json.loads(owner_ws.send_str.await_args.args[0])
        self.assertEqual(message, {
            "t": "profile_changed", "id": 77,
            "name": "New Name", "photo": "tgfile:new",
        })

    def test_failed_refresh_does_not_mutate_or_broadcast(self):
        player = {"name": "Old Name", "photo": "tgfile:old"}
        room = SimpleNamespace(
            players={77: player},
            state=lambda: {"t": "state"},
            broadcast=AsyncMock(),
        )
        with patch.object(main, "refresh_telegram_profile", new=AsyncMock(return_value=False)), \
             patch.object(main.db, "load_user") as load, \
             patch.object(main, "rooms", [room]):
            result = self.run_async(main.apply_profile_refresh(77, room))

        self.assertFalse(result)
        self.assertEqual(player, {"name": "Old Name", "photo": "tgfile:old"})
        load.assert_not_called()
        room.broadcast.assert_not_awaited()

    def test_missing_room_user_does_not_broadcast(self):
        room = SimpleNamespace(players={}, broadcast=AsyncMock(), state=lambda: {})
        with patch.object(main, "refresh_telegram_profile", new=AsyncMock(return_value=True)), \
             patch.object(main.db, "load_user") as load:
            result = self.run_async(main.apply_profile_refresh(77, room))
        self.assertFalse(result)
        load.assert_not_called()
        room.broadcast.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
