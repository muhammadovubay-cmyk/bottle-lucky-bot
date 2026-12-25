"""Sovg'alar yuborish va tarix uchun izolyatsiyalangan SQLite sinovlari."""
import os
import sqlite3
import tempfile
import time
import unittest

_TMP = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(_TMP.name, "gift-tests.sqlite3")

import db
import gifts


class GiftTests(unittest.TestCase):
    def setUp(self):
        db._db.execute("DELETE FROM gifts")
        db._db.execute("DELETE FROM economy_transactions")
        db._db.execute("DELETE FROM users")
        db._db.commit()
        db.OWNER_IDS.add(991201)
        db.admin_set_setting(991201, "daily_earn_cap", 50)
        self.today = time.strftime("%Y-%m-%d", time.gmtime())
        self._user(101)
        self._user(202)
        db._db.execute("UPDATE users SET hearts=100 WHERE id=101")
        db._db.commit()

    def _user(self, uid):
        db.touch_user(uid, "Test %s" % uid, "")

    def test_send_gift_updates_balances_and_history_atomically(self):
        sender_before = db.load_user(101)
        receiver_before = db.load_user(202)

        result = gifts.send_gift(101, 202, "🍫", 10)

        self.assertIsNone(result)
        sender_after = db.load_user(101)
        receiver_after = db.load_user(202)
        self.assertEqual(sender_after["hearts"], sender_before["hearts"] - 10)
        self.assertEqual(receiver_after["hearts"], receiver_before["hearts"] + 5)
        self.assertEqual(receiver_after["xp"], receiver_before["xp"] + 5)

        sent = gifts.list_gifts(101, "sent")
        received = gifts.list_gifts(202, "received")
        self.assertEqual(len(sent), 1)
        self.assertEqual(len(received), 1)
        self.assertEqual(sent[0]["sender"], 101)
        self.assertEqual(sent[0]["receiver"], 202)
        self.assertEqual(sent[0]["got"], 5)
        self.assertEqual(gifts.list_gifts(101, "received"), [])
        self.assertEqual(gifts.list_gifts(202, "sent"), [])
        gift_id = sent[0]["id"]
        ledger = db._db.execute(
            "SELECT uid, source, hearts_delta, xp_delta, reference_id FROM economy_transactions WHERE reference_type='gift' AND reference_id=? ORDER BY id",
            (str(gift_id),),
        ).fetchall()
        self.assertEqual([(r["uid"], r["source"], r["hearts_delta"], r["xp_delta"]) for r in ledger],
                         [(101, "gift_sent", -10, 0), (202, "gift_received", 5, 5)])

    def test_received_hearts_respect_remaining_daily_cap(self):
        db.admin_set_setting(991201,"daily_earn_cap", 3)
        db._db.execute(
            "UPDATE users SET earn_day=?, earn_hearts=2 WHERE id=202",
            (self.today,),
        )
        db._db.commit()
        before = db.load_user(202)

        result = gifts.send_gift(101, 202, "🍫", 10)

        self.assertIsNone(result)
        after = db.load_user(202)
        self.assertEqual(after["hearts"], before["hearts"] + 1)
        self.assertEqual(after["xp"], before["xp"] + 5)
        row = db._db.execute(
            "SELECT earn_hearts FROM users WHERE id=202"
        ).fetchone()
        self.assertEqual(row["earn_hearts"], 3)
        self.assertEqual(gifts.list_gifts(202, "received")[0]["got"], 1)

    def test_insufficient_balance_does_not_change_anything_or_write_history(self):
        db._db.execute("UPDATE users SET hearts=0 WHERE id=101")
        db._db.commit()
        before = db.load_user(202)

        result = gifts.send_gift(101, 202, "🍫", 10)

        self.assertEqual(result, "hearts")
        self.assertEqual(db.load_user(202), before)
        self.assertEqual(gifts.list_gifts(101), [])

    def test_unknown_gift_and_forged_price_are_rejected(self):
        before_sender = db.load_user(101)
        before_receiver = db.load_user(202)

        self.assertEqual(gifts.send_gift(101, 202, "🎁", 10), "user")
        self.assertEqual(gifts.send_gift(101, 202, "🌹", 50), "user")
        self.assertEqual(db.load_user(101), before_sender)
        self.assertEqual(db.load_user(202), before_receiver)
        self.assertEqual(gifts.list_gifts(101), [])

    def test_invalid_history_direction_returns_no_rows(self):
        self.assertIsNone(gifts.send_gift(101, 202, "🌹", 5))
        self.assertEqual(gifts.list_gifts(101, "unexpected"), [])

    def test_failed_history_insert_rolls_back_all_gift_changes(self):
        sender_before = db.load_user(101)
        receiver_before = db.load_user(202)
        db._db.execute(
            """CREATE TRIGGER reject_gift_history
               BEFORE INSERT ON gifts
               BEGIN SELECT RAISE(ABORT, 'simulated history failure'); END"""
        )
        db._db.commit()
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                gifts.send_gift(101, 202, "🍫", 10)
        finally:
            db._db.execute("DROP TRIGGER IF EXISTS reject_gift_history")
            db._db.commit()

        self.assertEqual(db.load_user(101), sender_before)
        self.assertEqual(db.load_user(202), receiver_before)
        self.assertEqual(gifts.list_gifts(101), [])

    def test_invalid_ids_and_self_gifting_are_rejected(self):
        self.assertEqual(gifts.send_gift(True, 202, "🍫", 10), "user")
        self.assertEqual(gifts.send_gift(101, 101, "🍫", 10), "user")
        self.assertEqual(gifts.send_gift(101, 202, "🌹", True), "user")
        self.assertEqual(gifts.list_gifts(True), [])


    def test_exhausted_daily_cap_still_records_gift_and_xp(self):
        db.admin_set_setting(991201,"daily_earn_cap", 0)
        before = db.load_user(202)

        result = gifts.send_gift(101, 202, "🍫", 10)

        self.assertIsNone(result)
        after = db.load_user(202)
        self.assertEqual(after["hearts"], before["hearts"])
        self.assertEqual(after["xp"], before["xp"] + 5)
        history = gifts.list_gifts(202, "received")
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["got"], 0)

    def test_daily_cap_resets_on_new_utc_day(self):
        yesterday = time.strftime(
            "%Y-%m-%d",
            time.gmtime(time.time() - 86400),
        )
        db._db.execute(
            "UPDATE users SET earn_day=?, earn_hearts=50 WHERE id=202",
            (yesterday,),
        )
        db._db.commit()
        before = db.load_user(202)

        result = gifts.send_gift(101, 202, "🍫", 10)

        self.assertIsNone(result)
        after = db.load_user(202)
        self.assertEqual(after["hearts"], before["hearts"] + 5)
        row = db._db.execute(
            "SELECT earn_day, earn_hearts FROM users WHERE id=202"
        ).fetchone()
        self.assertEqual(row["earn_day"], self.today)
        self.assertEqual(row["earn_hearts"], 5)

    def test_history_all_contains_both_names_and_newest_first(self):
        self.assertIsNone(gifts.send_gift(101, 202, "🌹", 5))
        self.assertIsNone(gifts.send_gift(101, 202, "🍫", 10))

        history = gifts.list_gifts(202, "all")

        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["gift"], "🍫")
        self.assertEqual(history[0]["sname"], "Test 101")
        self.assertEqual(history[0]["rname"], "Test 202")
        self.assertIn("ts", history[0])
        self.assertEqual(history[1]["gift"], "🌹")


    def test_admin_history_is_staff_only_and_newest_first(self):
        now = int(time.time())
        db._db.execute(
            "INSERT OR REPLACE INTO admins(id,added_by,added_at,role) VALUES(303,1,?,'admin')",
            (now,),
        )
        db._db.execute(
            "INSERT OR REPLACE INTO admins(id,added_by,added_at,role) VALUES(304,1,?,'chief')",
            (now,),
        )
        db._db.commit()
        self.assertIsNone(gifts.send_gift(101, 202, "🌹", 5))
        self.assertIsNone(gifts.send_gift(101, 202, "🍫", 10))
        rows = gifts.admin_history(303, 1)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["gift"], "🍫")
        self.assertEqual(rows[0]["sname"], "Test 101")
        self.assertEqual(rows[0]["rname"], "Test 202")
        self.assertEqual(gifts.admin_history(304, 10)[0]["gift"], "🍫")
        with self.assertRaises(PermissionError):
            gifts.admin_history(101)
        with self.assertRaises(PermissionError):
            gifts.admin_history(900)

    def test_sender_daily_gift_spend_cap_blocks_extra_gifts_atomically(self):
        self.assertIsNone(gifts.send_gift(101, 202, "💎", 50))
        self.assertIsNone(gifts.send_gift(101, 202, "💎", 50))
        sender_before = db.load_user(101)
        receiver_before = db.load_user(202)
        history_before = gifts.list_gifts(101)

        result = gifts.send_gift(101, 202, "🌹", 5)

        self.assertEqual(result, "limit")
        self.assertEqual(db.load_user(101), sender_before)
        self.assertEqual(db.load_user(202), receiver_before)
        self.assertEqual(gifts.list_gifts(101), history_before)

    def test_sender_daily_gift_spend_cap_resets_after_utc_day(self):
        yesterday = int(time.time()) - 86400
        db._db.execute("UPDATE gifts SET ts=? WHERE sender=101", (yesterday,))
        db._db.commit()
        self.assertIsNone(gifts.send_gift(101, 202, "💎", 50))
        self.assertEqual(len(gifts.list_gifts(101)), 1)

    def test_gift_xp_has_separate_daily_cap(self):
        db._db.execute(
            "UPDATE users SET gift_xp_day=?, gift_xp_earned=98 WHERE id=202",
            (self.today,),
        )
        db._db.commit()
        result = gifts.send_gift(101, 202, "🍫", 10)
        self.assertIsNone(result)
        self.assertEqual(db.load_user(202)["xp"], 2)
        row = db._db.execute(
            "SELECT gift_xp_day, gift_xp_earned FROM users WHERE id=202"
        ).fetchone()
        self.assertEqual(row["gift_xp_day"], self.today)
        self.assertEqual(row["gift_xp_earned"], 100)

    def test_gift_xp_cap_resets_on_new_utc_day(self):
        yesterday = time.strftime("%Y-%m-%d", time.gmtime(time.time() - 86400))
        db._db.execute(
            "UPDATE users SET gift_xp_day=?, gift_xp_earned=100 WHERE id=202",
            (yesterday,),
        )
        db._db.commit()
        result = gifts.send_gift(101, 202, "🍫", 10)
        self.assertIsNone(result)
        self.assertEqual(db.load_user(202)["xp"], 5)
        row = db._db.execute(
            "SELECT gift_xp_day, gift_xp_earned FROM users WHERE id=202"
        ).fetchone()
        self.assertEqual(row["gift_xp_day"], self.today)
        self.assertEqual(row["gift_xp_earned"], 5)


class AdminEconomyPermissionTests(unittest.TestCase):
    def test_only_owner_can_manage_hearts_and_xp(self):
        self.assertTrue(db.economy_action_allowed("owner"))
        self.assertFalse(db.economy_action_allowed("chief"))
        self.assertFalse(db.economy_action_allowed("admin"))
        self.assertFalse(db.economy_action_allowed(None))
        self.assertFalse(db.economy_action_allowed("player"))


if __name__ == "__main__":
    unittest.main()
