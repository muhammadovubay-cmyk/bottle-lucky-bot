"""Focused API regression tests for EGA staff and approval boundaries."""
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

    def __init__(self, method="POST", payload=None, raw=None):
        self.method = method
        self.payload = {} if payload is None else payload
        self.raw = raw

    async def read(self):
        if self.raw is not None:
            return self.raw
        return json.dumps(self.payload).encode("utf-8")


class OwnerApiSecurityRegressionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.owner, self.chief, self.staff, self.target = self._allocate_ids()
        db.OWNER_IDS.add(self.owner)
        now = int(time.time())
        for uid, name in (
            (self.owner, "Regression Owner"),
            (self.chief, "Regression Chief"),
            (self.staff, "Regression Staff"),
            (self.target, "Regression Target"),
        ):
            db.touch_user(uid, name, "")
        db._db.executemany(
            "INSERT INTO admins(id,added_by,added_at,role) VALUES(?,?,?,?)",
            [
                (self.chief, self.owner, now, "chief"),
                (self.staff, self.owner, now, "admin"),
            ],
        )
        db._db.commit()
        self.auth = patch.object(main, "owner_session_uid", return_value=self.owner)
        self.origin = patch.object(main, "owner_origin_ok", return_value=True)
        self.auth.start()
        self.origin.start()
        self.addCleanup(self.auth.stop)
        self.addCleanup(self.origin.stop)

    async def asyncTearDown(self):
        ids = (self.owner, self.chief, self.staff, self.target)
        marks = ",".join("?" for _ in ids)
        db._db.execute(
            f"DELETE FROM admin_requests WHERE requester IN ({marks}) OR target IN ({marks})",
            ids + ids,
        )
        db._db.execute(
            f"DELETE FROM admin_log WHERE admin IN ({marks}) OR target IN ({marks})",
            ids + ids,
        )
        db._db.execute(f"DELETE FROM admins WHERE id IN ({marks})", ids)
        db._db.execute(f"DELETE FROM users WHERE id IN ({marks})", ids)
        db._db.commit()
        db.OWNER_IDS.discard(self.owner)

    @staticmethod
    def _allocate_ids():
        candidate = time.time_ns() // 1000
        while True:
            ids = tuple(candidate + offset for offset in range(4))
            marks = ",".join("?" for _ in ids)
            existing = any(
                db._db.execute(
                    f"SELECT 1 FROM {table} WHERE {column} IN ({marks}) LIMIT 1",
                    ids,
                ).fetchone()
                for table, column in (
                    ("users", "id"),
                    ("admins", "id"),
                    ("admin_requests", "requester"),
                    ("admin_requests", "target"),
                    ("admin_log", "admin"),
                    ("admin_log", "target"),
                )
            )
            if not existing:
                return ids
            candidate += 4

    def _admin_request_rows(self):
        return [
            tuple(row)
            for row in db._db.execute(
                "SELECT id,requester,target,action,reason,status,reviewed_by,reviewed_at "
                "FROM admin_requests WHERE requester IN (?,?,?,?) OR target IN (?,?,?,?) "
                "ORDER BY id",
                (self.owner, self.chief, self.staff, self.target) * 2,
            ).fetchall()
        ]

    def _admin_rows(self):
        return [
            tuple(row)
            for row in db._db.execute(
                "SELECT id,role FROM admins WHERE id IN (?,?,?,?) ORDER BY id",
                (self.owner, self.chief, self.staff, self.target),
            ).fetchall()
        ]

    def _user_rows(self):
        return [
            tuple(row)
            for row in db._db.execute(
                "SELECT id,hearts,xp FROM users WHERE id IN (?,?,?,?) ORDER BY id",
                (self.owner, self.chief, self.staff, self.target),
            ).fetchall()
        ]

    def _audit_rows(self):
        return [
            tuple(row)
            for row in db._db.execute(
                "SELECT admin,action,target,detail FROM admin_log "
                "WHERE admin IN (?,?,?,?) OR target IN (?,?,?,?) ORDER BY id",
                (self.owner, self.chief, self.staff, self.target) * 2,
            ).fetchall()
        ]

    async def test_staff_api_rejects_non_owner_session(self):
        with patch.object(main, "owner_session_uid", return_value=self.chief):
            response = await main.owner_api_staff(FakeRequest("GET"))
        self.assertEqual(response.status, 403)
        with patch.object(main, "owner_session_uid", return_value=self.chief):
            response = await main.owner_api_staff(
                FakeRequest(payload={"action": "remove", "target": self.staff})
            )
        self.assertEqual(response.status, 403)
        self.assertEqual(db.role_of(self.staff), "admin")

    async def test_invalid_staff_payloads_return_400_without_mutation(self):
        invalid_requests = (
            FakeRequest(raw=b"{"),
            FakeRequest(raw=b"[]"),
            FakeRequest(payload={"action": "remove", "target": True}),
            FakeRequest(payload={"action": "remove", "target": -1}),
            FakeRequest(payload={
                "action": "set_hearts", "target": self.staff,
                "value": True, "reason": "Valid reason",
            }),
            FakeRequest(payload={
                "action": "set_xp", "target": self.staff,
                "value": 100000001, "reason": "Valid reason",
            }),
            FakeRequest(payload={
                "action": "set_hearts", "target": self.staff,
                "value": 1, "reason": 42,
            }),
        )
        initial = (self._user_rows(), self._admin_rows(), self._audit_rows())
        for request in invalid_requests:
            with self.subTest(payload=request.payload, raw=request.raw):
                response = await main.owner_api_staff(request)
                self.assertEqual(response.status, 400)
                self.assertEqual(
                    (self._user_rows(), self._admin_rows(), self._audit_rows()),
                    initial,
                )

    async def test_invalid_admin_request_payloads_return_400_without_mutation(self):
        request_id = db.admin_request_submit(
            self.chief, self.target, "add", "Regression test request"
        )
        invalid_requests = (
            FakeRequest(raw=b"{"),
            FakeRequest(raw=b"[]"),
            FakeRequest(payload={"request_id": True, "decision": "approve"}),
            FakeRequest(payload={"request_id": 0, "decision": "approve"}),
            FakeRequest(payload={"request_id": request_id, "decision": []}),
        )
        initial = (
            self._admin_request_rows(),
            self._user_rows(),
            self._admin_rows(),
            self._audit_rows(),
        )
        for request in invalid_requests:
            with self.subTest(payload=request.payload, raw=request.raw):
                response = await main.owner_api_admin_requests(request)
                self.assertEqual(response.status, 400)
                self.assertEqual(
                    (
                        self._admin_request_rows(),
                        self._user_rows(),
                        self._admin_rows(),
                        self._audit_rows(),
                    ),
                    initial,
                )

    async def test_non_owner_cannot_post_admin_request_decision(self):
        request_id = db.admin_request_submit(
            self.chief, self.target, "add", "Regression test request"
        )
        initial_audit = self._audit_rows()
        with patch.object(main, "owner_session_uid", return_value=self.chief):
            response = await main.owner_api_admin_requests(
                FakeRequest(payload={"request_id": request_id, "decision": "approve"})
            )
        self.assertEqual(response.status, 403)
        row = db._db.execute(
            "SELECT status,reviewed_by,reviewed_at FROM admin_requests WHERE id=?",
            (request_id,),
        ).fetchone()
        self.assertEqual(tuple(row), ("pending", None, None))
        self.assertIsNone(db.role_of(self.target))
        self.assertEqual(self._audit_rows(), initial_audit)

    async def test_audit_failure_rolls_back_staff_and_approval_actions(self):
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            staff_response = await main.owner_api_staff(
                FakeRequest(payload={"action": "appoint_chief", "target": self.staff})
            )
        self.assertEqual(staff_response.status, 500)
        self.assertEqual(db.role_of(self.staff), "admin")
        self.assertFalse(any(row[1] == "admin_chief" for row in self._audit_rows()))

        request_id = db.admin_request_submit(
            self.chief, self.target, "add", "Regression test request"
        )
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            approval_response = await main.owner_api_admin_requests(
                FakeRequest(payload={"request_id": request_id, "decision": "approve"})
            )
        self.assertEqual(approval_response.status, 500)
        self.assertIsNone(db.role_of(self.target))
        row = db._db.execute(
            "SELECT status,reviewed_by,reviewed_at FROM admin_requests WHERE id=?",
            (request_id,),
        ).fetchone()
        self.assertEqual(tuple(row), ("pending", None, None))
        self.assertFalse(
            any(row[1] == "admin_request_approved" for row in self._audit_rows())
        )


if __name__ == "__main__":
    unittest.main()
