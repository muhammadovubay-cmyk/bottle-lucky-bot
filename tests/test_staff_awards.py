"""Xodim mukofotlari, limitlar va EGA tasdig'i uchun sinovlar."""
import time
import unittest
from unittest.mock import patch

import db


class StaffAwardTests(unittest.TestCase):
    def setUp(self):
        db.OWNER_IDS.add(900)
        db._db.execute("DELETE FROM staff_awards")
        db._db.execute("DELETE FROM admins")
        db._db.execute("DELETE FROM economy_transactions")
        db._db.execute("DELETE FROM users")
        db._db.commit()
        now = int(time.time())
        db._db.execute("INSERT INTO admins(id,added_by,added_at,role) VALUES(301,900,?,'admin')", (now,))
        db._db.execute("INSERT INTO admins(id,added_by,added_at,role) VALUES(302,900,?,'chief')", (now,))
        db._db.commit()
        db.touch_user(301, "Admin", "")
        db.touch_user(302, "Chief", "")
        db.touch_user(401, "Player A", "")
        db.touch_user(402, "Player B", "")
        db.set_staff_limits(900, 100, 100)

    def test_staff_award_is_applied_and_audited(self):
        before = db.load_user(401)
        result = db.staff_award(301, 401, "hearts", 40, "Faolligi uchun")
        self.assertEqual(result["status"], "applied")
        self.assertEqual(db.load_user(401)["hearts"], before["hearts"] + 40)
        report = db.staff_award_report(301)
        self.assertEqual(len(report["items"]), 1)
        self.assertEqual(report["items"][0]["reason"], "Faolligi uchun")
        self.assertEqual(report["items"][0]["staff_id"], 301)
        ledger = db._db.execute(
            "SELECT uid, actor_id, hearts_delta, source, reference_type FROM economy_transactions WHERE source='staff_award'"
        ).fetchone()
        self.assertEqual((ledger["uid"], ledger["actor_id"], ledger["hearts_delta"], ledger["reference_type"]),
                         (401, 301, 40, "staff_award"))

    def test_over_limit_goes_to_owner_approval_without_balance_change(self):
        before_a = db.load_user(401)["hearts"]
        before_b = db.load_user(402)["hearts"]
        db.staff_award(301, 401, "hearts", 80, "Birinchi mukofot")
        result = db.staff_award(301, 402, "hearts", 30, "Ikkinchi mukofot")
        self.assertEqual(result["status"], "pending")
        self.assertEqual(db.load_user(402)["hearts"], before_b)
        self.assertEqual(db.load_user(401)["hearts"], before_a + 80)
        owner_report = db.staff_award_report(900)
        pending = [x for x in owner_report["items"] if x["status"] == "pending"]
        self.assertEqual(len(pending), 1)
        approved = db.staff_award_review(900, pending[0]["id"], "approve")
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(db.load_user(402)["hearts"], before_b + 30)
        ledger = db._db.execute(
            "SELECT actor_id, hearts_delta, source FROM economy_transactions WHERE uid=402 ORDER BY id DESC LIMIT 1"
        ).fetchone()
        self.assertEqual((ledger["actor_id"], ledger["hearts_delta"], ledger["source"]),
                         (900, 30, "staff_award_approved"))

    def test_rejected_request_never_changes_balance(self):
        db.staff_award(301, 401, "xp", 101, "Maxsus topshiriq")
        item = db.staff_award_report(900)["items"][0]
        before = db.load_user(401)["xp"]
        result = db.staff_award_review(900, item["id"], "reject")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(db.load_user(401)["xp"], before)

    def test_staff_cannot_award_self_or_other_staff(self):
        with self.assertRaises(PermissionError):
            db.staff_award(301, 301, "hearts", 1, "O'zimga")
        with self.assertRaises(PermissionError):
            db.staff_award(301, 302, "hearts", 1, "Xodimga")

    def test_reason_and_amount_are_validated(self):
        with self.assertRaises(ValueError):
            db.staff_award(301, 401, "hearts", 1, "yo'q")
        with self.assertRaises(ValueError):
            db.staff_award(301, 401, "hearts", True, "Yaxshi ish uchun")

    def test_boolean_target_id_is_rejected(self):
        with self.assertRaises(ValueError):
            db.staff_award(301, True, "hearts", 1, "Tekshiruv uchun")

    def test_only_owner_can_review_or_change_limits(self):
        with self.assertRaises(PermissionError):
            db.set_staff_limits(301, 200, 200)
        with self.assertRaises(PermissionError):
            db.staff_award_review(301, 1, "approve")

    def test_staff_report_is_private_to_each_staff_member(self):
        db.staff_award(301, 401, "xp", 10, "Yaxshi yordam")
        db.staff_award(302, 402, "xp", 10, "Faollik uchun")
        self.assertEqual({x["staff_id"] for x in db.staff_award_report(301)["items"]}, {301})
        self.assertEqual({x["staff_id"] for x in db.staff_award_report(302)["items"]}, {302})
        self.assertEqual({x["staff_id"] for x in db.staff_award_report(900)["items"]}, {301, 302})


    def test_owner_review_checks_role_inside_transaction(self):
        db.staff_award(301, 401, "xp", 101, "Kutilayotgan mukofot")
        award_id = db.staff_award_report(900)["items"][0]["id"]
        original_role_of = db.role_of

        def role_check(uid):
            if uid == 900:
                self.assertTrue(db._db.in_transaction)
            return original_role_of(uid)

        with patch.object(db, "role_of", side_effect=role_check):
            result = db.staff_award_review(900, award_id, "approve")
        self.assertEqual(result["status"], "approved")

    def test_staff_limits_check_owner_inside_transaction(self):
        def role_check(uid):
            self.assertTrue(db._db.in_transaction)
            return "owner"
        with patch.object(db, "role_of", side_effect=role_check):
            result = db.set_staff_limits(900, 123, 456)
        self.assertEqual(result, {"hearts": 123, "xp": 456})

    def test_moderation_checks_role_inside_transaction(self):
        def role_check(uid):
            self.assertTrue(db._db.in_transaction)
            return "owner" if uid == 900 else None
        with patch.object(db, "role_of", side_effect=role_check):
            db.admin_moderation_action(900, 401, "ban", "Sinov")
        self.assertEqual(db.is_banned(401), (True, "Sinov"))

    def test_revoked_owner_cannot_review_or_change_limits(self):
        db.staff_award(301, 401, "xp", 101, "Kutilayotgan mukofot")
        award_id = db.staff_award_report(900)["items"][0]["id"]
        with patch.object(db, "role_of", return_value=None):
            with self.assertRaises(PermissionError):
                db.staff_award_review(900, award_id, "approve")
            with self.assertRaises(PermissionError):
                db.set_staff_limits(900, 999, 999)
        row = db._db.execute("SELECT status FROM staff_awards WHERE id=?", (award_id,)).fetchone()
        self.assertEqual(row["status"], "pending")

    def test_revoked_admin_cannot_moderate(self):
        with patch.object(db, "role_of", return_value=None):
            with self.assertRaises(PermissionError):
                db.admin_moderation_action(301, 401, "ban", "Sinov")
        self.assertEqual(db.is_banned(401), (False, ""))



if __name__ == "__main__":
    unittest.main()
