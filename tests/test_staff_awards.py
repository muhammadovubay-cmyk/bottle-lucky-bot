"""Xodim mukofotlari, limitlar va EGA tasdig'i uchun sinovlar."""
import time
import unittest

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


if __name__ == "__main__":
    unittest.main()
