"""HTTP authorization and approval tests for EGA admin requests."""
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


class OwnerAdminRequestApiTests(unittest.IsolatedAsyncioTestCase):
    OWNER = 991201
    CHIEF = 991202
    TARGET = 991203

    async def asyncSetUp(self):
        db.OWNER_IDS.add(self.OWNER)
        db._db.execute(
            "DELETE FROM admin_requests WHERE requester IN (?,?) OR target IN (?,?,?)",
            (self.OWNER, self.CHIEF, self.OWNER, self.CHIEF, self.TARGET),
        )
        db._db.execute("DELETE FROM admins WHERE id IN (?,?)", (self.CHIEF, self.TARGET))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", (self.OWNER, self.CHIEF, self.TARGET))
        db._db.commit()
        db._db.execute(
            "INSERT INTO admins(id,added_by,added_at,role) VALUES(?,?,?,'chief')",
            (self.CHIEF, self.OWNER, int(time.time())),
        )
        db._db.commit()
        db.touch_user(self.OWNER, "API Test Owner", "")
        db.touch_user(self.CHIEF, "API Test Chief", "")
        db.touch_user(self.TARGET, "API Test Target", "")
        self.auth = patch.object(main, "owner_session_uid", return_value=self.OWNER)
        self.origin = patch.object(main, "owner_origin_ok", return_value=True)
        self.auth.start()
        self.origin.start()
        self.addCleanup(self.auth.stop)
        self.addCleanup(self.origin.stop)

    async def asyncTearDown(self):
        db._db.execute(
            "DELETE FROM admin_requests WHERE requester IN (?,?) OR target IN (?,?,?)",
            (self.OWNER, self.CHIEF, self.OWNER, self.CHIEF, self.TARGET),
        )
        db._db.execute("DELETE FROM admins WHERE id IN (?,?)", (self.CHIEF, self.TARGET))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", (self.OWNER, self.CHIEF, self.TARGET))
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    async def test_missing_session_and_bad_origin_are_rejected(self):
        request = FakeRequest()
        with patch.object(main, "owner_session_uid", return_value=None):
            response = await main.owner_api_admin_requests(request)
        self.assertEqual(response.status, 401)

        with patch.object(main, "owner_origin_ok", return_value=False):
            response = await main.owner_api_admin_requests(request)
        self.assertEqual(response.status, 403)

    async def test_unregistered_target_cannot_be_requested_or_approved(self):
        with self.assertRaisesRegex(ValueError, "ro'yxatdan o'tgan"):
            db.admin_request_submit(self.CHIEF, 991299, "add", "Unregistered target")

        request_id = db.admin_request_submit(
            self.CHIEF, self.TARGET, "add", "Registered target"
        )
        db._db.execute("DELETE FROM users WHERE id=?", (self.TARGET,))
        db._db.commit()
        with self.assertRaisesRegex(ValueError, "ro'yxatdan o'tmagan"):
            db.admin_request_review(self.OWNER, request_id, "approve")
        self.assertIsNone(db.role_of(self.TARGET))

    async def test_only_owner_can_list_and_approve_requests(self):
        request_id = db.admin_request_submit(
            self.CHIEF, self.TARGET, "add", "API integration test"
        )
        response = await main.owner_api_admin_requests(FakeRequest("GET"))
        self.assertEqual(response.status, 200)
        payload = json.loads(response.text)
        self.assertEqual([item["id"] for item in payload["requests"]], [request_id])

        with patch.object(main, "owner_session_uid", return_value=self.CHIEF):
            response = await main.owner_api_admin_requests(FakeRequest("GET"))
        self.assertEqual(response.status, 403)
        self.assertIsNone(db.role_of(self.TARGET))

        response = await main.owner_api_admin_requests(
            FakeRequest("POST", {"request_id": request_id, "decision": "approve"})
        )
        self.assertEqual(response.status, 200)
        self.assertEqual(db.role_of(self.TARGET), "admin")


if __name__ == "__main__":
    unittest.main()
