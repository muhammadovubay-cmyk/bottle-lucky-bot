"""EGA HTTP boshqaruv endpointi uchun integratsion xavfsizlik sinovlari."""
import json
import os
import time
import unittest
from unittest.mock import AsyncMock, patch

# main.py importi ishga tushish vaqtida kerakli sozlamalarni tekshiradi.
os.environ.setdefault("BOT_TOKEN", "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi")
os.environ.setdefault("WEBAPP_URL", "https://example.test")

import db
import main


class FakeRequest:
    content_type = "application/json"

    def __init__(self, payload=None):
        self.payload = payload or {}

    async def read(self):
        return json.dumps(self.payload).encode("utf-8")


class OwnerApiActionTests(unittest.IsolatedAsyncioTestCase):
    OWNER = 991101
    STAFF = 991102
    PLAYER = 991103

    async def asyncSetUp(self):
        db.OWNER_IDS.add(self.OWNER)
        db._db.execute("DELETE FROM admin_log WHERE admin IN (?,?)", (self.OWNER, self.STAFF))
        db._db.execute("DELETE FROM staff_awards WHERE staff_id=? OR target_id=?", (self.STAFF, self.PLAYER))
        db._db.execute(
            "DELETE FROM reports WHERE reporter IN (?,?,?) OR target IN (?,?,?)",
            (self.OWNER, self.STAFF, self.PLAYER, self.OWNER, self.STAFF, self.PLAYER),
        )
        db._db.execute("DELETE FROM admins WHERE id IN (?,?)", (self.STAFF, self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", (self.OWNER, self.STAFF, self.PLAYER))
        db._db.commit()
        db._db.execute(
            "INSERT INTO admins(id,added_by,added_at,role) VALUES(?,?,?,'admin')",
            (self.STAFF, self.OWNER, int(time.time())),
        )
        db._db.commit()
        db.touch_user(self.OWNER, "API Test Owner", "")
        db.touch_user(self.STAFF, "API Test Staff", "")
        db.touch_user(self.PLAYER, "API Test Player", "")
        self.auth = patch.object(main, "owner_session_uid", return_value=self.OWNER)
        self.origin = patch.object(main, "owner_origin_ok", return_value=True)
        self.refresh = patch.object(main, "refresh_online", new_callable=AsyncMock)
        self.auth.start()
        self.origin.start()
        self.refresh.start()
        self.addCleanup(self.auth.stop)
        self.addCleanup(self.origin.stop)
        self.addCleanup(self.refresh.stop)

    async def asyncTearDown(self):
        db._db.execute("DELETE FROM admin_log WHERE admin IN (?,?)", (self.OWNER, self.STAFF))
        db._db.execute("DELETE FROM staff_awards WHERE staff_id=? OR target_id=?", (self.STAFF, self.PLAYER))
        db._db.execute(
            "DELETE FROM reports WHERE reporter IN (?,?,?) OR target IN (?,?,?)",
            (self.OWNER, self.STAFF, self.PLAYER, self.OWNER, self.STAFF, self.PLAYER),
        )
        db._db.execute("DELETE FROM admins WHERE id=?", (self.STAFF,))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", (self.OWNER, self.STAFF, self.PLAYER))
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    async def call_action(self, payload):
        return await main.owner_api_user_action(FakeRequest(payload))

    async def test_all_owner_api_endpoints_reject_missing_session(self):
        request = FakeRequest({})
        endpoints = (
            main.owner_api_users,
            main.owner_api_user,
            main.owner_api_user_action,
            main.owner_api_data,
            main.owner_api_economy,
            main.owner_api_economy_system,
            main.owner_api_economy_system_export,
            main.owner_api_economy_export,
            main.owner_api_limits,
            main.owner_api_review,
        )
        with patch.object(main, "owner_session_uid", return_value=None):
            for endpoint in endpoints:
                with self.subTest(endpoint=endpoint.__name__):
                    response = await endpoint(request)
                    self.assertEqual(response.status, 401)

            # Logout intentionally returns a generic success for an absent
            # session, avoiding disclosure of whether a session existed.
            response = await main.owner_api_logout(request)
            self.assertEqual(response.status, 200)

    async def test_unauthenticated_request_does_not_change_player(self):
        with patch.object(main, "owner_session_uid", return_value=None):
            response = await main.owner_api_user_action(FakeRequest({
                "target_id": self.PLAYER, "action": "ban", "reason": "Test sabab"
            }))
        self.assertEqual(response.status, 401)
        self.assertEqual(db.is_banned(self.PLAYER), (False, ""))

    async def test_invalid_typed_values_are_rejected_without_mutation(self):
        old_limits = (
            db.get_setting("staff_daily_hearts"),
            db.get_setting("staff_daily_xp"),
        )
        player_before = db.user_detail(self.PLAYER)
        audit_before = db._db.execute(
            "SELECT COUNT(*) FROM admin_log WHERE admin=? AND target=?",
            (self.OWNER, self.PLAYER),
        ).fetchone()[0]

        invalid_limits = (
            {"hearts": True, "xp": old_limits[1]},
            {"hearts": old_limits[0], "xp": "12"},
            {"hearts": -1, "xp": old_limits[1]},
            {"hearts": old_limits[0], "xp": 100001},
        )
        for payload in invalid_limits:
            with self.subTest(endpoint="limits", payload=payload):
                response = await main.owner_api_limits(FakeRequest(payload))
                self.assertEqual(response.status, 400)

        invalid_actions = (
            {"target_id": True, "action": "ban", "reason": "Test sabab"},
            {"target_id": self.PLAYER, "action": [], "reason": "Test sabab"},
            {"target_id": self.PLAYER, "action": "set_hearts", "value": True, "reason": "Test sabab"},
            {"target_id": self.PLAYER, "action": "mute", "minutes": True, "reason": "Test sabab"},
            {"target_id": self.PLAYER, "action": "ban", "reason": "  "},
        )
        for payload in invalid_actions:
            with self.subTest(endpoint="user_action", payload=payload):
                response = await main.owner_api_user_action(FakeRequest(payload))
                self.assertEqual(response.status, 400)

        invalid_reviews = (
            {"award_id": True, "decision": "approve"},
            {"award_id": 1, "decision": ["approve"]},
        )
        for payload in invalid_reviews:
            with self.subTest(endpoint="review", payload=payload):
                response = await main.owner_api_review(FakeRequest(payload))
                self.assertEqual(response.status, 400)

        self.assertEqual(
            (db.get_setting("staff_daily_hearts"), db.get_setting("staff_daily_xp")),
            old_limits,
        )
        player_after = db.user_detail(self.PLAYER)
        self.assertEqual(player_after["hearts"], player_before["hearts"])
        self.assertEqual(player_after["xp"], player_before["xp"])
        self.assertEqual(player_after["banned"], player_before["banned"])
        self.assertEqual(player_after["muted_until"], player_before["muted_until"])
        audit_after = db._db.execute(
            "SELECT COUNT(*) FROM admin_log WHERE admin=? AND target=?",
            (self.OWNER, self.PLAYER),
        ).fetchone()[0]
        self.assertEqual(audit_after, audit_before)

    async def test_untrusted_origin_blocks_limits_review_and_logout(self):
        old_hearts = db.get_setting("staff_daily_hearts")
        old_xp = db.get_setting("staff_daily_xp")
        cur = db._db.execute(
            """INSERT INTO staff_awards(ts,staff_id,target_id,kind,amount,reason,status)
               VALUES(?,?,?,?,?,?, 'pending')""",
            (int(time.time()), self.STAFF, self.PLAYER, "hearts", 7, "Origin test"),
        )
        award_id = cur.lastrowid
        db._db.commit()
        try:
            with patch.object(main, "owner_origin_ok", return_value=False):
                limits = await main.owner_api_limits(FakeRequest({
                    "hearts": old_hearts + 1, "xp": old_xp + 1
                }))
                review = await main.owner_api_review(FakeRequest({
                    "award_id": award_id, "decision": "approve"
                }))

                class LogoutRequest(FakeRequest):
                    cookies = {"owner_session": "origin-test-session"}

                logout = await main.owner_api_logout(LogoutRequest())

            self.assertEqual(limits.status, 403)
            self.assertEqual(review.status, 403)
            self.assertEqual(logout.status, 403)
            self.assertEqual(db.get_setting("staff_daily_hearts"), old_hearts)
            self.assertEqual(db.get_setting("staff_daily_xp"), old_xp)
            row = db._db.execute(
                "SELECT status FROM staff_awards WHERE id=?", (award_id,)
            ).fetchone()
            self.assertEqual(row["status"], "pending")
        finally:
            db._db.execute("DELETE FROM staff_awards WHERE id=?", (award_id,))
            db._db.commit()

    async def test_invalid_json_shapes_are_rejected_without_mutation(self):
        old_hearts = db.get_setting("staff_daily_hearts")
        old_xp = db.get_setting("staff_daily_xp")
        cur = db._db.execute(
            """INSERT INTO staff_awards(ts,staff_id,target_id,kind,amount,reason,status)
               VALUES(?,?,?,?,?,?, 'pending')""",
            (int(time.time()), self.STAFF, self.PLAYER, "hearts", 8, "JSON test"),
        )
        award_id = cur.lastrowid
        db._db.commit()

        class InvalidJsonRequest(FakeRequest):
            def __init__(self, content_type, error=None, payload=None):
                self.content_type = content_type
                self.error = error
                self.payload = payload

            async def json(self):
                if self.error:
                    raise self.error
                return self.payload

        try:
            cases = (
                InvalidJsonRequest("text/plain", payload={"target_id": self.PLAYER}),
                InvalidJsonRequest("application/json", error=ValueError("bad json")),
                InvalidJsonRequest("application/json", payload=[]),
            )
            for request in cases:
                with self.subTest(content_type=request.content_type, payload=request.payload):
                    action = await main.owner_api_user_action(request)
                    limits = await main.owner_api_limits(request)
                    review = await main.owner_api_review(request)
                    self.assertEqual(action.status, 400)
                    self.assertEqual(limits.status, 400)
                    self.assertEqual(review.status, 400)

            self.assertEqual(db.is_banned(self.PLAYER), (False, ""))
            self.assertEqual(db.get_setting("staff_daily_hearts"), old_hearts)
            self.assertEqual(db.get_setting("staff_daily_xp"), old_xp)
            row = db._db.execute(
                "SELECT status FROM staff_awards WHERE id=?", (award_id,)
            ).fetchone()
            self.assertEqual(row["status"], "pending")
        finally:
            db._db.execute("DELETE FROM staff_awards WHERE id=?", (award_id,))
            db._db.commit()

    async def test_untrusted_origin_is_rejected_without_mutation(self):
        with patch.object(main, "owner_origin_ok", return_value=False):
            response = await self.call_action({
                "target_id": self.PLAYER, "action": "ban", "reason": "Test sabab"
            })
        self.assertEqual(response.status, 403)
        self.assertEqual(db.is_banned(self.PLAYER), (False, ""))

    async def test_owner_can_moderate_staff_and_reverse_action(self):
        response = await self.call_action({"target_id": self.STAFF, "action": "ban", "reason": "Test sabab"})
        self.assertEqual(response.status, 200)
        self.assertTrue(db.is_banned(self.STAFF)[0])
        self.assertEqual((await self.call_action({"target_id": self.STAFF, "action": "unban", "reason": "Test yakuni"})).status, 200)
        self.assertEqual(db.is_banned(self.STAFF), (False, ""))

    async def test_invalid_mute_duration_does_not_mutate_player(self):
        response = await self.call_action({
            "target_id": self.PLAYER, "action": "mute", "minutes": True,
            "reason": "Test sabab"
        })
        self.assertEqual(response.status, 400)
        self.assertEqual(db.muted_left(self.PLAYER), 0)

    async def test_boolean_target_id_is_rejected(self):
        response = await self.call_action({
            "target_id": True, "action": "ban", "reason": "Test sabab"
        })
        self.assertEqual(response.status, 400)
        self.assertEqual(db.is_banned(self.PLAYER), (False, ""))

    async def test_audit_failure_rolls_back_owner_action(self):
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            response = await self.call_action({
                "target_id": self.PLAYER, "action": "ban", "reason": "Qoidabuzarlik"
            })
        self.assertEqual(response.status, 500)
        self.assertEqual(db.is_banned(self.PLAYER), (False, ""))
        row = db._db.execute(
            "SELECT 1 FROM admin_log WHERE admin=? AND target=?",
            (self.OWNER, self.PLAYER),
        ).fetchone()
        self.assertIsNone(row)

    async def test_refresh_failure_does_not_report_committed_action_as_failed(self):
        with patch.object(main, "refresh_online", new_callable=AsyncMock, side_effect=RuntimeError("socket down")):
            response = await self.call_action({
                "target_id": self.PLAYER, "action": "ban", "reason": "Qoidabuzarlik"
            })
        self.assertEqual(response.status, 200)
        self.assertTrue(db.is_banned(self.PLAYER)[0])
        row = db._db.execute(
            "SELECT 1 FROM admin_log WHERE admin=? AND target=?",
            (self.OWNER, self.PLAYER),
        ).fetchone()
        self.assertIsNotNone(row)

    async def test_staff_limits_audit_failure_rolls_back_both_settings(self):
        old_hearts = db.get_setting("staff_daily_hearts")
        old_xp = db.get_setting("staff_daily_xp")
        try:
            with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
                with self.assertRaises(RuntimeError):
                    db.set_staff_limits(self.OWNER, 777, 888)
            self.assertEqual(db.get_setting("staff_daily_hearts"), old_hearts)
            self.assertEqual(db.get_setting("staff_daily_xp"), old_xp)
        finally:
            db.admin_set_setting(self.OWNER,"staff_daily_hearts", old_hearts)
            db.admin_set_setting(self.OWNER,"staff_daily_xp", old_xp)

    async def test_staff_award_review_audit_failure_keeps_request_pending(self):
        cur = db._db.execute(
            """INSERT INTO staff_awards(ts,staff_id,target_id,kind,amount,reason,status)
               VALUES(?,?,?,?,?,?, 'pending')""",
            (int(time.time()), self.STAFF, self.PLAYER, "hearts", 9, "Test award"),
        )
        award_id = cur.lastrowid
        db._db.commit()
        hearts_before = db.load_user(self.PLAYER)["hearts"]
        try:
            with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
                with self.assertRaises(RuntimeError):
                    db.staff_award_review(self.OWNER, award_id, "approve")
            row = db._db.execute("SELECT status FROM staff_awards WHERE id=?", (award_id,)).fetchone()
            self.assertEqual(row["status"], "pending")
            self.assertEqual(db.load_user(self.PLAYER)["hearts"], hearts_before)
        finally:
            db._db.execute("DELETE FROM staff_awards WHERE id=?", (award_id,))
            db._db.commit()

    async def test_successful_ban_updates_player_and_audit_log(self):
        response = await self.call_action({
            "target_id": self.PLAYER, "action": "ban", "reason": "Qoidabuzarlik"
        })
        self.assertEqual(response.status, 200)
        self.assertTrue(db.is_banned(self.PLAYER)[0])
        row = db._db.execute(
            "SELECT action,target,detail FROM admin_log WHERE admin=? ORDER BY id DESC LIMIT 1",
            (self.OWNER,),
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["action"], "owner_user_ban")
        self.assertEqual(row["target"], self.PLAYER)
        self.assertIn("Qoidabuzarlik", row["detail"])


    async def test_staff_award_audit_failure_rolls_back_award(self):
        hearts_before = db.load_user(self.PLAYER)["hearts"]
        awards_before = db._db.execute(
            "SELECT COUNT(*) FROM staff_awards WHERE staff_id=? AND target_id=?",
            (self.STAFF, self.PLAYER),
        ).fetchone()[0]
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                db.staff_award(self.STAFF, self.PLAYER, "hearts", 1, "Audit test")
        self.assertEqual(db.load_user(self.PLAYER)["hearts"], hearts_before)
        awards_after = db._db.execute(
            "SELECT COUNT(*) FROM staff_awards WHERE staff_id=? AND target_id=?",
            (self.STAFF, self.PLAYER),
        ).fetchone()[0]
        self.assertEqual(awards_after, awards_before)

    async def test_staff_award_writes_audit_once(self):
        result = db.staff_award(self.STAFF, self.PLAYER, "hearts", 1, "Audit test")
        self.assertEqual(result["status"], "applied")
        rows = db._db.execute(
            "SELECT action,target FROM admin_log WHERE admin=? AND target=? AND action='staff_award'",
            (self.STAFF, self.PLAYER),
        ).fetchall()
        self.assertEqual(len(rows), 1)


    async def test_admin_ban_audit_failure_rolls_back_moderation(self):
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                db.admin_moderation_action(self.OWNER, self.PLAYER, "ban", "Test sabab")
        self.assertEqual(db.is_banned(self.PLAYER), (False, ""))

    async def test_admin_mute_audit_failure_rolls_back_moderation(self):
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                db.admin_moderation_action(self.OWNER, self.PLAYER, "mute", minutes=30)
        self.assertEqual(db.muted_left(self.PLAYER), 0)

    async def test_admin_moderation_success_writes_single_audit(self):
        db.admin_moderation_action(self.OWNER, self.PLAYER, "ban", "Test sabab")
        self.assertEqual(db.is_banned(self.PLAYER), (True, "Test sabab"))
        rows = db._db.execute(
            "SELECT action,target,detail FROM admin_log WHERE admin=? AND target=? AND action='ban'",
            (self.OWNER, self.PLAYER),
        ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["detail"], "Test sabab")

    async def test_admin_moderation_rejects_boolean_minutes(self):
        with self.assertRaises(ValueError):
            db.admin_moderation_action(self.OWNER, self.PLAYER, "mute", minutes=True)
        self.assertEqual(db.muted_left(self.PLAYER), 0)

    async def test_admin_add_audit_failure_rolls_back_assignment(self):
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                db.add_admin(self.PLAYER, self.OWNER)
        self.assertIsNone(db.role_of(self.PLAYER))
        row = db._db.execute(
            "SELECT 1 FROM admin_log WHERE admin=? AND target=? AND action='admin_add'",
            (self.OWNER, self.PLAYER),
        ).fetchone()
        self.assertIsNone(row)

    async def test_admin_add_writes_single_audit_entry(self):
        self.assertTrue(db.add_admin(self.PLAYER, self.OWNER))
        self.assertEqual(db.role_of(self.PLAYER), "admin")
        rows = db._db.execute(
            "SELECT action,target,detail FROM admin_log WHERE admin=? AND target=? AND action='admin_add'",
            (self.OWNER, self.PLAYER),
        ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["detail"], "Oddiy admin tayinlandi")

    async def test_admin_add_rejects_owner_id(self):
        with self.assertRaises(ValueError):
            db.add_admin(self.OWNER, self.OWNER)
        self.assertEqual(db.role_of(self.OWNER), "owner")


    async def test_admin_removal_audit_failure_rolls_back_role(self):
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                db.remove_admin(self.STAFF, self.OWNER)
        self.assertEqual(db.role_of(self.STAFF), "admin")
        self.assertEqual(db._db.execute(
            "SELECT COUNT(*) FROM admin_log WHERE admin=? AND target=? AND action='admin_del'",
            (self.OWNER, self.STAFF),
        ).fetchone()[0], 0)

    async def test_owner_removes_admin_and_chief_with_single_audit(self):
        self.assertTrue(db.remove_admin(self.STAFF, self.OWNER))
        self.assertIsNone(db.role_of(self.STAFF))
        self.assertFalse(db.remove_admin(self.STAFF, self.OWNER))
        rows = db._db.execute(
            "SELECT detail FROM admin_log WHERE admin=? AND target=? AND action='admin_del'",
            (self.OWNER, self.STAFF),
        ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertIn("admin", rows[0]["detail"])
        self.assertTrue(db.add_admin(self.STAFF, self.OWNER))
        self.assertTrue(db.set_chief_admin(self.STAFF, self.OWNER))
        self.assertTrue(db.remove_admin(self.STAFF, self.OWNER))
        self.assertIsNone(db.role_of(self.STAFF))

    async def test_chief_removal_requires_owner_approval(self):
        self.assertTrue(db.set_chief_admin(self.STAFF, self.OWNER))
        self.assertTrue(db.add_admin(self.PLAYER, self.OWNER))
        for target in (self.OWNER, self.STAFF, self.PLAYER):
            with self.assertRaises(PermissionError):
                db.remove_admin(target, self.STAFF)
        self.assertEqual(db.role_of(self.PLAYER), "admin")
        request_id = db.admin_request_submit(self.STAFF, self.PLAYER, "remove", "Test sabab")
        with self.assertRaises(PermissionError):
            db.admin_request_review(self.STAFF, request_id, "approve")
        self.assertEqual(db.role_of(self.PLAYER), "admin")
        db.admin_request_review(self.OWNER, request_id, "approve")
        self.assertIsNone(db.role_of(self.PLAYER))
        self.assertEqual(db.role_of(self.STAFF), "chief")

    async def test_ordinary_admin_cannot_remove_and_owner_is_protected(self):
        with self.assertRaises(PermissionError):
            db.remove_admin(self.PLAYER, self.STAFF)
        with self.assertRaises(PermissionError):
            db.remove_admin(self.OWNER, self.OWNER)
        self.assertEqual(db.role_of(self.STAFF), "admin")
        self.assertEqual(db.role_of(self.OWNER), "owner")

    async def test_chief_promotion_audit_failure_rolls_back_role(self):
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                db.set_chief_admin(self.STAFF, self.OWNER)
        self.assertEqual(db.role_of(self.STAFF), "admin")
        rows = db._db.execute(
            "SELECT 1 FROM admin_log WHERE admin=? AND target=? AND action='admin_chief'",
            (self.OWNER, self.STAFF),
        ).fetchall()
        self.assertEqual(rows, [])

    async def test_chief_promotion_writes_single_audit_entry(self):
        self.assertTrue(db.set_chief_admin(self.STAFF, self.OWNER))
        self.assertEqual(db.role_of(self.STAFF), "chief")
        rows = db._db.execute(
            "SELECT detail FROM admin_log WHERE admin=? AND target=? AND action='admin_chief'",
            (self.OWNER, self.STAFF),
        ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["detail"], "Bosh admin tayinlandi")
        self.assertFalse(db.set_chief_admin(self.STAFF, self.OWNER))
        self.assertEqual(len(db._db.execute(
            "SELECT 1 FROM admin_log WHERE admin=? AND target=? AND action='admin_chief'",
            (self.OWNER, self.STAFF),
        ).fetchall()), 1)

    async def test_chief_promotion_rejects_non_owner_and_owner_target(self):
        with self.assertRaises(PermissionError):
            db.set_chief_admin(self.STAFF, self.STAFF)
        with self.assertRaises(ValueError):
            db.set_chief_admin(self.OWNER, self.OWNER)
        self.assertEqual(db.role_of(self.STAFF), "admin")
        self.assertEqual(db.role_of(self.OWNER), "owner")

    async def test_admin_delete_audit_failure_rolls_back_user_deletion(self):
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                db.admin_delete_user(self.OWNER, self.PLAYER)
        self.assertTrue(db.user_exists(self.PLAYER))
        row = db._db.execute(
            "SELECT 1 FROM admin_log WHERE admin=? AND target=? AND action='delete_user'",
            (self.OWNER, self.PLAYER),
        ).fetchone()
        self.assertIsNone(row)

    async def test_admin_delete_user_writes_audit_and_removes_user(self):
        db.admin_delete_user(self.OWNER, self.PLAYER)
        self.assertFalse(db.user_exists(self.PLAYER))
        row = db._db.execute(
            "SELECT action,target,detail FROM admin_log WHERE admin=? AND target=? AND action='delete_user'",
            (self.OWNER, self.PLAYER),
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["detail"], "Hisob o'chirildi")

    async def test_admin_delete_cannot_remove_owner(self):
        with self.assertRaises(PermissionError):
            db.admin_delete_user(self.OWNER, self.OWNER)
        self.assertTrue(db.user_exists(self.OWNER))


    async def test_report_close_audit_failure_rolls_back_closure(self):
        for reporter in (self.OWNER, self.STAFF):
            db._db.execute(
                "INSERT INTO reports(ts,reporter,target,reason,closed) VALUES(?,?,?,?,0)",
                (int(time.time()), reporter, self.PLAYER, "Test report"),
            )
        db._db.commit()

        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                db.admin_close_reports(self.STAFF, self.PLAYER)

        self.assertEqual(
            db._db.execute(
                "SELECT COUNT(*) FROM reports WHERE target=? AND closed=1",
                (self.PLAYER,),
            ).fetchone()[0],
            0,
        )
        self.assertEqual(
            db._db.execute(
                "SELECT COUNT(*) FROM admin_log WHERE admin=? AND target=? AND action='report_close'",
                (self.STAFF, self.PLAYER),
            ).fetchone()[0],
            0,
        )

    async def test_report_close_updates_rows_and_writes_one_audit(self):
        for reporter in (self.OWNER, self.STAFF):
            db._db.execute(
                "INSERT INTO reports(ts,reporter,target,reason,closed) VALUES(?,?,?,?,0)",
                (int(time.time()), reporter, self.PLAYER, "Test report"),
            )
        db._db.commit()

        closed = db.admin_close_reports(self.STAFF, self.PLAYER)
        self.assertEqual(closed, 2)
        self.assertEqual(
            db._db.execute(
                "SELECT COUNT(*) FROM reports WHERE target=? AND closed=1",
                (self.PLAYER,),
            ).fetchone()[0],
            2,
        )
        audit = db._db.execute(
            "SELECT detail FROM admin_log WHERE admin=? AND target=? AND action='report_close'",
            (self.STAFF, self.PLAYER),
        ).fetchone()
        self.assertIsNotNone(audit)
        self.assertEqual(audit["detail"], "2 ta shikoyat yopildi")

    async def test_report_close_rejects_non_staff_and_invalid_ids(self):
        db._db.execute(
            "INSERT INTO reports(ts,reporter,target,reason,closed) VALUES(?,?,?,?,0)",
            (int(time.time()), self.OWNER, self.PLAYER, "Test report"),
        )
        db._db.commit()

        with self.assertRaises(PermissionError):
            db.admin_close_reports(self.PLAYER, self.PLAYER)
        for actor, target in ((True, self.PLAYER), (self.STAFF, True), (0, self.PLAYER)):
            with self.assertRaises(ValueError):
                db.admin_close_reports(actor, target)

        self.assertEqual(
            db._db.execute(
                "SELECT COUNT(*) FROM reports WHERE target=? AND closed=1",
                (self.PLAYER,),
            ).fetchone()[0],
            0,
        )



if __name__ == "__main__":
    unittest.main()


class OwnerSessionHttpBoundaryTests(unittest.IsolatedAsyncioTestCase):
    OWNER = 991104

    def setUp(self):
        db.OWNER_IDS.add(self.OWNER)
        db._db.execute("DELETE FROM owner_sessions WHERE owner_id=?", (self.OWNER,))
        db._db.commit()

    def tearDown(self):
        db._db.execute("DELETE FROM owner_sessions WHERE owner_id=?", (self.OWNER,))
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    def test_owner_session_uid_requires_cookie_and_active_owner_session(self):
        self.assertIsNone(main.owner_session_uid(type("Request", (), {"cookies": {}})()))
        raw = "owner-session-http-test"
        session_hash = __import__("hashlib").sha256(raw.encode()).hexdigest()
        db.create_owner_session(session_hash, self.OWNER, int(time.time()) + 3600)
        request = type("Request", (), {"cookies": {"owner_session": raw}})()
        self.assertEqual(main.owner_session_uid(request), self.OWNER)

        db.OWNER_IDS.discard(self.OWNER)
        try:
            self.assertIsNone(main.owner_session_uid(request))
            self.assertIsNone(db.owner_session_owner(session_hash))
        finally:
            db.OWNER_IDS.add(self.OWNER)

    async def test_login_sets_hardened_session_cookie_and_no_store_headers(self):
        class Request:
            query = {"token": "one-time-login-token"}

        created = {}
        def capture(session_hash, owner_id, expires_at):
            created.update(session_hash=session_hash, owner_id=owner_id, expires_at=expires_at)

        with patch.object(db, "consume_owner_login_token", return_value=self.OWNER), \
             patch.object(db, "create_owner_session", side_effect=capture):
            response = await main.owner_login(Request())

        cookie = response.cookies["owner_session"]
        raw_session = cookie.value
        self.assertTrue(raw_session)
        self.assertNotEqual(raw_session, Request.query["token"])
        self.assertEqual(created["session_hash"], __import__("hashlib").sha256(raw_session.encode()).hexdigest())
        self.assertEqual(created["owner_id"], self.OWNER)
        self.assertGreater(created["expires_at"], int(time.time()))
        self.assertEqual(cookie["path"], "/")
        self.assertEqual(cookie["max-age"], str(main.OWNER_SESSION_TTL))
        self.assertTrue(cookie["secure"])
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")

    async def test_login_rejects_missing_or_consumed_token(self):
        class Request:
            query = {"token": ""}

        with self.assertRaises(main.web.HTTPForbidden):
            await main.owner_login(Request())

        Request.query = {"token": "already-used"}
        with patch.object(db, "consume_owner_login_token", return_value=None):
            with self.assertRaises(main.web.HTTPForbidden):
                await main.owner_login(Request())


    async def test_logout_revokes_active_session_and_clears_cookie(self):
        raw = "owner-session-logout-test"
        session_hash = __import__("hashlib").sha256(raw.encode()).hexdigest()
        db.create_owner_session(session_hash, self.OWNER, int(time.time()) + 3600)

        class Request:
            cookies = {"owner_session": raw}

        with patch.object(main, "owner_origin_ok", return_value=True):
            response = await main.owner_api_logout(Request())

        self.assertEqual(response.status, 200)
        self.assertIsNone(db.owner_session_owner(session_hash))
        self.assertIn("owner_session", response.cookies)
        self.assertEqual(response.cookies["owner_session"]["max-age"], "0")

    def test_login_token_is_one_time_and_expired_tokens_are_rejected(self):
        valid_hash = "a" * 64
        expired_hash = "b" * 64
        db._db.execute(
            "DELETE FROM owner_login_tokens WHERE token_hash IN (?,?)",
            (valid_hash, expired_hash),
        )
        db._db.commit()
        try:
            now = int(time.time())
            db.create_owner_login_token(valid_hash, self.OWNER, now + 120)
            db.create_owner_login_token(expired_hash, self.OWNER, now - 1)

            self.assertEqual(db.consume_owner_login_token(valid_hash), self.OWNER)
            self.assertIsNone(db.consume_owner_login_token(valid_hash))
            self.assertIsNone(db.consume_owner_login_token(expired_hash))
        finally:
            db._db.execute(
                "DELETE FROM owner_login_tokens WHERE token_hash IN (?,?)",
                (valid_hash, expired_hash),
            )
            db._db.commit()

    def test_expired_session_is_rejected_and_removed(self):
        session_hash = "c" * 64
        db._db.execute("DELETE FROM owner_sessions WHERE session_hash=?", (session_hash,))
        db._db.commit()
        db.create_owner_session(session_hash, self.OWNER, int(time.time()) - 1)

        self.assertIsNone(db.owner_session_owner(session_hash))
        self.assertIsNone(
            db._db.execute(
                "SELECT 1 FROM owner_sessions WHERE session_hash=?", (session_hash,)
            ).fetchone()
        )

class OwnerUserActionAuthorizationTests(unittest.TestCase):
    OWNER = 991199
    PLAYER = 991198

    def setUp(self):
        db.OWNER_IDS.add(self.OWNER)
        db._db.execute("DELETE FROM admin_log WHERE admin=? OR target=?", (self.OWNER, self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?)", (self.OWNER, self.PLAYER))
        db._db.commit()
        db.touch_user(self.OWNER, "Authorization Owner", "")
        db.touch_user(self.PLAYER, "Authorization Player", "")

    def tearDown(self):
        db._db.execute("DELETE FROM admin_log WHERE admin=? OR target=?", (self.OWNER, self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?)", (self.OWNER, self.PLAYER))
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    def test_revoked_owner_cannot_execute_user_action(self):
        def revoked_role(actor_id):
            self.assertEqual(actor_id, self.OWNER)
            self.assertTrue(db._db.in_transaction)
            return None

        with patch.object(db, "role_of", side_effect=revoked_role):
            with self.assertRaises(PermissionError):
                db.owner_user_action(
                    self.OWNER, self.PLAYER, "ban", "Vakolat bekor qilindi"
                )

        self.assertEqual(db.is_banned(self.PLAYER), (False, ""))
        audit = db._db.execute(
            "SELECT 1 FROM admin_log WHERE admin=? AND target=?",
            (self.OWNER, self.PLAYER),
        ).fetchone()
        self.assertIsNone(audit)

class OwnerTargetRoleAuthorizationTests(unittest.TestCase):
    OWNER = 991197
    TARGET = 991196

    def setUp(self):
        db.OWNER_IDS.add(self.OWNER)
        db._db.execute("DELETE FROM admin_log WHERE admin=? OR target=?", (self.OWNER, self.TARGET))
        db._db.execute("DELETE FROM admins WHERE id=?", (self.TARGET,))
        db._db.execute("DELETE FROM users WHERE id IN (?,?)", (self.OWNER, self.TARGET))
        db._db.commit()
        db.touch_user(self.OWNER, "Target Role Owner", "")
        db.touch_user(self.TARGET, "Protected Staff", "")

    def tearDown(self):
        db._db.execute("DELETE FROM admin_log WHERE admin=? OR target=?", (self.OWNER, self.TARGET))
        db._db.execute("DELETE FROM admins WHERE id=?", (self.TARGET,))
        db._db.execute("DELETE FROM users WHERE id IN (?,?)", (self.OWNER, self.TARGET))
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)
        db.OWNER_IDS.discard(self.TARGET)

    def test_owner_action_rechecks_target_role_in_transaction(self):
        for target_role in ("admin", "chief", "owner"):
            with self.subTest(target_role=target_role):
                def role_lookup(uid):
                    self.assertTrue(db._db.in_transaction)
                    return "owner" if uid == self.OWNER else target_role
                with patch.object(db, "role_of", side_effect=role_lookup):
                    if target_role == "owner":
                        with self.assertRaises(PermissionError):
                            db.owner_user_action(self.OWNER, self.TARGET, "ban", "EGA hisobi")
                    else:
                        db.owner_user_action(self.OWNER, self.TARGET, "ban", "Xodim hisobi")
                self.assertEqual(db.is_banned(self.TARGET)[0], target_role != "owner")
                if target_role != "owner":
                    db.owner_user_action(self.OWNER, self.TARGET, "unban", "Test yakuni")
                    self.assertEqual(db.is_banned(self.TARGET), (False, ""))

    def test_owner_id_target_is_protected(self):
        db.OWNER_IDS.add(self.TARGET)
        try:
            with patch.object(db, "role_of", return_value="owner"):
                with self.assertRaises(PermissionError):
                    db.owner_user_action(
                        self.OWNER, self.TARGET, "ban", "EGA hisobi"
                    )
            self.assertEqual(db.is_banned(self.TARGET), (False, ""))
        finally:
            db.OWNER_IDS.discard(self.TARGET)

class OwnerDeleteAuthorizationTests(unittest.TestCase):
    OWNER = 991195
    PLAYER = 991194

    def setUp(self):
        db.OWNER_IDS.add(self.OWNER)
        db._db.execute("DELETE FROM admin_log WHERE admin=? OR target=?", (self.OWNER, self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?)", (self.OWNER, self.PLAYER))
        db._db.commit()
        db.touch_user(self.OWNER, "Delete Guard Owner", "")
        db.touch_user(self.PLAYER, "Delete Guard Player", "")

    def tearDown(self):
        db._db.execute("DELETE FROM admin_log WHERE admin=? OR target=?", (self.OWNER, self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?)", (self.OWNER, self.PLAYER))
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    def test_user_delete_rechecks_owner_role_inside_transaction(self):
        def revoked_role(actor_id):
            self.assertEqual(actor_id, self.OWNER)
            self.assertTrue(db._db.in_transaction)
            return None

        with patch.object(db, "role_of", side_effect=revoked_role):
            with self.assertRaises(PermissionError):
                db.admin_delete_user(self.OWNER, self.PLAYER)

        self.assertTrue(db.user_exists(self.PLAYER))
        audit = db._db.execute(
            "SELECT 1 FROM admin_log WHERE admin=? AND target=? AND action='delete_user'",
            (self.OWNER, self.PLAYER),
        ).fetchone()
        self.assertIsNone(audit)

class ModerationTargetRoleTests(unittest.TestCase):
    OWNER = 991193
    ADMIN = 991192
    CHIEF = 991191
    PLAYER = 991190

    def setUp(self):
        db.OWNER_IDS.add(self.OWNER)
        ids = (self.OWNER, self.ADMIN, self.CHIEF, self.PLAYER)
        for uid in ids:
            db._db.execute("DELETE FROM admin_log WHERE admin=? OR target=?", (uid, uid))
        db._db.execute("DELETE FROM admins WHERE id IN (?,?,?)", (self.ADMIN, self.CHIEF, self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?,?)", ids)
        db._db.commit()
        db.touch_user(self.OWNER, "Moderation Owner", "")
        db.touch_user(self.ADMIN, "Moderation Admin", "")
        db.touch_user(self.CHIEF, "Moderation Chief", "")
        db.touch_user(self.PLAYER, "Moderation Player", "")
        now = int(time.time())
        db._db.executemany(
            "INSERT INTO admins(id,added_by,added_at,role) VALUES(?,?,?,?)",
            ((self.ADMIN, self.OWNER, now, "admin"),
             (self.CHIEF, self.OWNER, now, "chief")),
        )
        db._db.commit()

    def tearDown(self):
        ids = (self.OWNER, self.ADMIN, self.CHIEF, self.PLAYER)
        for uid in ids:
            db._db.execute("DELETE FROM admin_log WHERE admin=? OR target=?", (uid, uid))
        db._db.execute("DELETE FROM admins WHERE id IN (?,?,?)", (self.ADMIN, self.CHIEF, self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?,?)", ids)
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    def test_staff_cannot_moderate_other_staff_accounts(self):
        for actor, target in ((self.ADMIN, self.CHIEF), (self.CHIEF, self.ADMIN)):
            with self.subTest(actor=actor, target=target):
                with self.assertRaises(PermissionError):
                    db.admin_moderation_action(actor, target, "ban", "Role boundary")
                self.assertEqual(db.is_banned(target), (False, ""))

    def test_owner_can_moderate_staff_but_nobody_can_moderate_owner(self):
        db.admin_moderation_action(self.OWNER, self.ADMIN, "ban", "Owner review")
        self.assertEqual(db.is_banned(self.ADMIN), (True, "Owner review"))
        with self.assertRaises(PermissionError):
            db.admin_moderation_action(self.ADMIN, self.OWNER, "ban", "Protected owner")
        self.assertEqual(db.is_banned(self.OWNER), (False, ""))



class AdminKickAuthorizationTests(unittest.TestCase):
    OWNER = 991189
    ADMIN = 991188
    CHIEF = 991187
    PLAYER = 991186

    def setUp(self):
        db.OWNER_IDS.add(self.OWNER)
        ids=(self.OWNER,self.ADMIN,self.CHIEF,self.PLAYER)
        db._db.execute("DELETE FROM admin_log WHERE admin IN (?,?,?,?) OR target IN (?,?,?,?)", ids+ids)
        db._db.execute("DELETE FROM admins WHERE id IN (?,?,?)", (self.ADMIN,self.CHIEF,self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?,?)", ids)
        db._db.commit()
        for uid,name in ((self.OWNER,"Kick Owner"),(self.ADMIN,"Kick Admin"),(self.CHIEF,"Kick Chief"),(self.PLAYER,"Kick Player")):
            db.touch_user(uid,name,"")
        now=int(time.time())
        db._db.executemany(
            "INSERT INTO admins(id,added_by,added_at,role) VALUES(?,?,?,?)",
            ((self.ADMIN,self.OWNER,now,"admin"),(self.CHIEF,self.OWNER,now,"chief")),
        )
        db._db.commit()

    def tearDown(self):
        ids=(self.OWNER,self.ADMIN,self.CHIEF,self.PLAYER)
        db._db.execute("DELETE FROM admin_log WHERE admin IN (?,?,?,?) OR target IN (?,?,?,?)", ids+ids)
        db._db.execute("DELETE FROM admins WHERE id IN (?,?,?)", (self.ADMIN,self.CHIEF,self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?,?)", ids)
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    def test_admin_cannot_kick_staff_when_target_role_is_rechecked(self):
        def role_lookup(uid):
            self.assertTrue(db._db.in_transaction)
            return "admin" if uid == self.ADMIN else ("chief" if uid == self.CHIEF else None)
        with patch.object(db,"role_of",side_effect=role_lookup):
            with self.assertRaises(PermissionError):
                db.admin_kick_action(self.ADMIN,self.CHIEF)
        self.assertEqual(
            db._db.execute("SELECT COUNT(*) FROM admin_log WHERE admin=? AND target=? AND action='kick'",
                           (self.ADMIN,self.CHIEF)).fetchone()[0],0
        )

    def test_revoked_admin_cannot_kick_and_no_audit_is_written(self):
        def revoked_role(uid):
            self.assertTrue(db._db.in_transaction)
            return None
        with patch.object(db,"role_of",side_effect=revoked_role):
            with self.assertRaises(PermissionError):
                db.admin_kick_action(self.ADMIN,self.PLAYER)
        self.assertEqual(
            db._db.execute("SELECT COUNT(*) FROM admin_log WHERE admin=? AND target=? AND action='kick'",
                           (self.ADMIN,self.PLAYER)).fetchone()[0],0
        )

    def test_owner_can_kick_staff_and_audit_is_written_once(self):
        db.admin_kick_action(self.OWNER,self.ADMIN)
        rows=db._db.execute(
            "SELECT action,target FROM admin_log WHERE admin=? AND target=? AND action='kick'",
            (self.OWNER,self.ADMIN),
        ).fetchall()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["target"],self.ADMIN)

    def test_staff_cannot_kick_owner(self):
        with self.assertRaises(PermissionError):
            db.admin_kick_action(self.ADMIN,self.OWNER)
        self.assertEqual(
            db._db.execute("SELECT COUNT(*) FROM admin_log WHERE action='kick' AND target=?",
                           (self.OWNER,)).fetchone()[0],0
        )


class AdminAuthorizedAuditTests(unittest.TestCase):
    OWNER = 991185
    ADMIN = 991184
    CHIEF = 991183

    def setUp(self):
        db.OWNER_IDS.add(self.OWNER)
        ids=(self.OWNER,self.ADMIN,self.CHIEF)
        db._db.execute("DELETE FROM admin_log WHERE admin IN (?,?,?)", ids)
        db._db.execute("DELETE FROM admins WHERE id IN (?,?)", (self.ADMIN,self.CHIEF))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", ids)
        db._db.commit()
        for uid,name in ((self.OWNER,"Audit Owner"),(self.ADMIN,"Audit Admin"),(self.CHIEF,"Audit Chief")):
            db.touch_user(uid,name,"")
        now=int(time.time())
        db._db.executemany(
            "INSERT INTO admins(id,added_by,added_at,role) VALUES(?,?,?,?)",
            ((self.ADMIN,self.OWNER,now,"admin"),(self.CHIEF,self.OWNER,now,"chief")),
        )
        db._db.commit()

    def tearDown(self):
        ids=(self.OWNER,self.ADMIN,self.CHIEF)
        db._db.execute("DELETE FROM admin_log WHERE admin IN (?,?,?)", ids)
        db._db.execute("DELETE FROM admins WHERE id IN (?,?)", (self.ADMIN,self.CHIEF))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", ids)
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    def test_authorized_action_checks_actor_role_inside_transaction(self):
        def revoked(uid):
            self.assertTrue(db._db.in_transaction)
            return None
        with patch.object(db,"role_of",side_effect=revoked):
            with self.assertRaises(PermissionError):
                db.admin_authorized_log(self.ADMIN,"announce",detail="Test",allowed_roles=("admin","chief"))
        self.assertEqual(db._db.execute(
            "SELECT COUNT(*) FROM admin_log WHERE admin=? AND action='announce'",(self.ADMIN,)
        ).fetchone()[0],0)

    def test_admin_and_chief_can_audit_staff_actions(self):
        db.admin_authorized_log(self.ADMIN,"announce",detail="Admin e'loni",allowed_roles=("admin","chief"))
        db.admin_authorized_log(self.CHIEF,"closetable",target=12,allowed_roles=("admin","chief"))
        self.assertEqual(db._db.execute(
            "SELECT COUNT(*) FROM admin_log WHERE action IN ('announce','closetable')"
        ).fetchone()[0],2)

    def test_owner_only_action_rejects_staff(self):
        with self.assertRaises(PermissionError):
            db.admin_authorized_log(self.ADMIN,"tgbroadcast",detail="test",allowed_roles=("owner",))
        self.assertEqual(db._db.execute(
            "SELECT COUNT(*) FROM admin_log WHERE admin=? AND action='tgbroadcast'",(self.ADMIN,)
        ).fetchone()[0],0)

    def test_audit_failure_does_not_commit_authorized_action(self):
        with patch.object(db,"_insert_admin_log",side_effect=RuntimeError("audit unavailable")):
            with self.assertRaises(RuntimeError):
                db.admin_authorized_log(self.ADMIN,"announce",detail="Test",allowed_roles=("admin","chief"))
        self.assertEqual(db._db.execute(
            "SELECT COUNT(*) FROM admin_log WHERE admin=? AND action='announce'",(self.ADMIN,)
        ).fetchone()[0],0)


class OwnerApiDataErrorBoundaryTests(unittest.IsolatedAsyncioTestCase):
    OWNER = 991182

    async def asyncSetUp(self):
        db.OWNER_IDS.add(self.OWNER)
        self.auth=patch.object(main,"owner_session_uid",return_value=self.OWNER)
        self.auth.start()
        self.addCleanup(self.auth.stop)

    async def asyncTearDown(self):
        db.OWNER_IDS.discard(self.OWNER)

    async def test_overview_database_failure_returns_generic_json_error(self):
        with patch.object(db,"stats",side_effect=RuntimeError("private database detail")):
            response=await main.owner_api_data(FakeRequest({}))
        self.assertEqual(response.status,500)
        payload=json.loads(response.text)
        self.assertEqual(payload["error"],"Kabinet ma'lumotlari vaqtincha yuklanmadi")
        self.assertNotIn("private database detail",response.text)

    async def test_revoked_owner_role_returns_forbidden_json(self):
        with patch.object(db,"staff_award_report",side_effect=PermissionError("internal role detail")):
            response=await main.owner_api_data(FakeRequest({}))
        self.assertEqual(response.status,403)
        self.assertEqual(json.loads(response.text)["error"],"Ruxsat yo'q")
        self.assertNotIn("internal role detail",response.text)


class OwnerApiPermissionHttpStatusTests(unittest.IsolatedAsyncioTestCase):
    OWNER = 991181
    PLAYER = 991180

    async def asyncSetUp(self):
        self.auth=patch.object(main,"owner_session_uid",return_value=self.OWNER)
        self.origin=patch.object(main,"owner_origin_ok",return_value=True)
        self.exists=patch.object(db,"user_exists",return_value=True)
        self.target_role=patch.object(db,"role_of",return_value=None)
        for p in (self.auth,self.origin,self.exists,self.target_role):
            p.start()
            self.addCleanup(p.stop)

    async def test_user_action_permission_failure_returns_403(self):
        with patch.object(db,"owner_user_action",side_effect=PermissionError("owner role revoked")):
            response=await main.owner_api_user_action(FakeRequest({
                "target_id":self.PLAYER,"action":"ban","reason":"Tekshiruv sababi"
            }))
        self.assertEqual(response.status,403)
        self.assertEqual(json.loads(response.text)["error"],"owner role revoked")

    async def test_limits_permission_failure_returns_403(self):
        with patch.object(db,"set_staff_limits",side_effect=PermissionError("owner role revoked")):
            response=await main.owner_api_limits(FakeRequest({"hearts":10,"xp":20}))
        self.assertEqual(response.status,403)
        self.assertEqual(json.loads(response.text)["error"],"owner role revoked")

    async def test_award_review_permission_failure_returns_403(self):
        with patch.object(db,"staff_award_review",side_effect=PermissionError("owner role revoked")):
            response=await main.owner_api_review(FakeRequest({"award_id":1,"decision":"reject"}))
        self.assertEqual(response.status,403)
        self.assertEqual(json.loads(response.text)["error"],"owner role revoked")


class TelegramBroadcastAuditTests(unittest.IsolatedAsyncioTestCase):
    async def test_broadcast_records_sent_failed_and_total_counts(self):
        actor_id = 991188

        async def send_message(target_id, text):
            if target_id == 2:
                raise RuntimeError("Telegram delivery failed")

        bot = type("FakeBot", (), {"send_message": AsyncMock(side_effect=send_message)})()
        ws = type("FakeWebSocket", (), {"send_str": AsyncMock()})()

        with patch.object(main, "BOT", bot), \
             patch.object(main.db, "all_user_ids", return_value=[1, 2, 3]), \
             patch.object(main.db, "log_action") as audit, \
             patch.object(main.asyncio, "sleep", new=AsyncMock()):
            await main.run_tg_broadcast(ws, 77, "Audit test", actor_id)

        audit.assert_called_once_with(
            actor_id,
            "tgbroadcast_result",
            None,
            "status=completed; sent=2; failed=1; total=3",
        )
        bot.send_message.assert_has_awaits([
            unittest.mock.call(1, "Audit test"),
            unittest.mock.call(2, "Audit test"),
            unittest.mock.call(3, "Audit test"),
        ])
        payload = json.loads(ws.send_str.await_args.args[0])
        self.assertEqual(payload["status"], "completed")
        self.assertEqual(payload["sent"], 2)
        self.assertEqual(payload["failed"], 1)
        self.assertEqual(payload["total"], 3)

    async def test_broadcast_records_unexpected_failure(self):
        actor_id = 991187
        ws = type("FakeWebSocket", (), {"send_str": AsyncMock()})()

        with patch.object(main.db, "all_user_ids", side_effect=RuntimeError("DB unavailable")), \
             patch.object(main.db, "log_action") as audit:
            await main.run_tg_broadcast(ws, 78, "Audit failure test", actor_id)

        audit.assert_called_once_with(
            actor_id,
            "tgbroadcast_result",
            None,
            "status=failed; sent=0; failed=0; total=0",
        )
        payload = json.loads(ws.send_str.await_args.args[0])
        self.assertEqual(payload["status"], "failed")
        self.assertEqual(payload["total"], 0)
