"""WebSocket role access regression tests; no production DB writes."""
import asyncio
import json
import unittest
from unittest.mock import patch

import main


class Socket:
    def __init__(self):
        self.messages = []

    async def send_str(self, message):
        self.messages.append(json.loads(message))


class OwnerRoleAccessTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.roles = {101: "owner", 102: "chief", 103: "admin", 104: None}
        self.ws = Socket()

    async def send(self, actor, action, target=103):
        await main.handle_admin(self.ws, actor, {"a": action, "id": target, "rid": 7})

    async def test_owner_can_promote(self):
        with patch.object(main.db, "role_of", side_effect=self.roles.get), \
             patch.object(main.db, "set_chief_admin", return_value=True) as promote, \
             patch.object(main.db, "list_admins", return_value=[]):
            await self.send(101, "admin_chief")
        promote.assert_called_once_with(103, 101)
        self.assertTrue(self.ws.messages[-1]["ok"])

    async def test_staff_cannot_promote(self):
        with patch.object(main.db, "role_of", side_effect=self.roles.get), \
             patch.object(main.db, "set_chief_admin") as promote:
            for actor in (102, 103, 104):
                await self.send(actor, "admin_chief")
        promote.assert_not_called()

    async def test_owner_other_action_blocked(self):
        with patch.object(main.db, "role_of", side_effect=self.roles.get), \
             patch.object(main.db, "all_settings") as settings:
            await self.send(101, "settings_get")
        settings.assert_not_called()
        self.assertEqual(self.ws.messages, [])

    async def test_owner_role_list(self):
        with patch.object(main.db, "role_of", side_effect=self.roles.get), \
             patch.object(main.db, "list_admins", return_value=[]) as listing:
            await self.send(101, "admins")
        listing.assert_called_once()
        self.assertEqual(self.ws.messages[-1]["admins"], [])

    async def test_owner_add_and_remove(self):
        with patch.object(main.db, "role_of", side_effect=self.roles.get), \
             patch.object(main.db, "add_admin", return_value=True) as add, \
             patch.object(main.db, "remove_admin", return_value=True) as remove, \
             patch.object(main.db, "list_admins", return_value=[]), \
             patch.object(main.db, "OWNER_IDS", {101}):
            await self.send(101, "admin_add", 105)
            await self.send(101, "admin_del", 105)
        add.assert_called_once_with(105, 101)
        remove.assert_called_once_with(105, 101)

    async def test_player_cannot_manage_roles(self):
        with patch.object(main.db, "role_of", side_effect=self.roles.get), \
             patch.object(main.db, "add_admin") as add, \
             patch.object(main.db, "remove_admin") as remove:
            await self.send(104, "admin_add", 105)
            await self.send(104, "admin_del", 105)
        add.assert_not_called()
        remove.assert_not_called()


if __name__ == "__main__":
    unittest.main()
