"""EGA cabinet staff-management API tests."""
import json
import os
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("BOT_TOKEN", "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi")
os.environ.setdefault("WEBAPP_URL", "https://example.test")

from test_db_isolation import ensure_isolated_db

ensure_isolated_db()

import db
import main


class FakeRequest:
    content_type = "application/json"

    def __init__(self, method="GET", payload=None):
        self.method = method
        self.payload = payload or {}

    async def read(self):
        return json.dumps(self.payload).encode("utf-8")


class OwnerStaffApiTests(unittest.IsolatedAsyncioTestCase):
    OWNER = 991301
    ADMIN = 991302
    TARGET = 991303

    async def asyncSetUp(self):
        db.OWNER_IDS.add(self.OWNER)
        db._db.execute("DELETE FROM admins WHERE id IN (?,?)", (self.ADMIN, self.TARGET))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", (self.OWNER, self.ADMIN, self.TARGET))
        db._db.commit()
        db.touch_user(self.OWNER, "Staff API Owner", "")
        db.touch_user(self.ADMIN, "Staff API Admin", "")
        db.touch_user(self.TARGET, "Staff API Target", "")
        db.add_admin(self.ADMIN, self.OWNER)
        self.auth = patch.object(main, "owner_session_uid", return_value=self.OWNER)
        self.origin = patch.object(main, "owner_origin_ok", return_value=True)
        self.auth.start()
        self.origin.start()
        self.addCleanup(self.auth.stop)
        self.addCleanup(self.origin.stop)

    async def asyncTearDown(self):
        db._db.execute("DELETE FROM admins WHERE id IN (?,?)", (self.ADMIN, self.TARGET))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", (self.OWNER, self.ADMIN, self.TARGET))
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    async def test_session_and_origin_are_required(self):
        with patch.object(main, "owner_session_uid", return_value=None):
            response = await main.owner_api_staff(FakeRequest())
        self.assertEqual(response.status, 401)
        with patch.object(main, "owner_origin_ok", return_value=False):
            response = await main.owner_api_staff(FakeRequest())
        self.assertEqual(response.status, 403)

    async def test_lists_staff_and_performs_role_changes(self):
        response = await main.owner_api_staff(FakeRequest("GET"))
        self.assertEqual(response.status, 200)
        payload = json.loads(response.text)
        self.assertIn(self.ADMIN, [item["id"] for item in payload["staff"]])

        response = await main.owner_api_staff(FakeRequest("POST", {
            "action": "appoint_chief", "target": self.ADMIN,
        }))
        self.assertEqual(response.status, 200)
        self.assertEqual(db.role_of(self.ADMIN), "chief")

        response = await main.owner_api_staff(FakeRequest("POST", {
            "action": "remove", "target": self.ADMIN,
        }))
        self.assertEqual(response.status, 200)
        self.assertIsNone(db.role_of(self.ADMIN))

    async def test_add_requires_registered_user_and_balance_is_audited(self):
        with patch.object(db, "user_exists", return_value=False):
            response = await main.owner_api_staff(FakeRequest("POST", {
                "action": "add", "target": 991399,
            }))
        self.assertEqual(response.status, 400)

        response = await main.owner_api_staff(FakeRequest("POST", {
            "action": "set_hearts", "target": self.ADMIN,
            "value": 321, "reason": "Staff balance correction",
        }))
        self.assertEqual(response.status, 200)
        self.assertEqual(db.user_detail(self.ADMIN)["hearts"], 321)

        response = await main.owner_api_staff(FakeRequest("POST", {
            "action": "set_xp", "target": self.ADMIN,
            "value": 456, "reason": "Staff XP correction",
        }))
        self.assertEqual(response.status, 200)
        self.assertEqual(db.user_detail(self.ADMIN)["xp"], 456)


if __name__ == "__main__":
    unittest.main()
