"""Yagona iqtisodiy tranzaksiya jurnalining bazaviy sinovlari."""
import os
import tempfile
import unittest

_TMP = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(_TMP.name, "economy-tests.sqlite3")

import db


class EconomyLedgerTests(unittest.TestCase):
    UID = 987654321

    def setUp(self):
        db.OWNER_IDS.add(900)
        db.admin_set_setting(900, "daily_earn_cap", 50)
        db._db.execute("DELETE FROM economy_transactions WHERE uid=?", (self.UID,))
        db._db.execute("DELETE FROM economy_system_events")
        db._db.execute("DELETE FROM users WHERE id=?", (self.UID,))
        db._db.execute(
            "INSERT INTO users(id, name, photo, hearts, xp, created, last_seen) VALUES(?,?,?,?,?,?,?)",
            (self.UID, "Ledger test", "", 25, 10, 1, 1),
        )
        db._db.commit()

    def tearDown(self):
        db._db.execute("DELETE FROM economy_transactions WHERE uid=?", (self.UID,))
        db._db.execute("DELETE FROM economy_system_events")
        db._db.execute("DELETE FROM users WHERE id=?", (self.UID,))
        db._db.commit()
        db.OWNER_IDS.discard(900)


    def test_give_all_owner_and_audit_rollback(self):
        from unittest.mock import patch
        def balance():
            return db._db.execute("SELECT hearts FROM users WHERE id=?", (self.UID,)).fetchone()[0]
        before = balance()
        with self.assertRaises(PermissionError):
            db.give_all(5, self.UID)
        for invalid in (True, 0, -1, 100001, "5"):
            with self.assertRaises(ValueError):
                db.give_all(invalid, 900)
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("injected")):
            with self.assertRaises(RuntimeError):
                db.give_all(5, 900)
        self.assertEqual(balance(), before)
        self.assertEqual(db._db.execute("SELECT COUNT(*) FROM economy_transactions WHERE uid=?", (self.UID,)).fetchone()[0], 0)
        count = db.give_all(5, 900)
        self.assertGreaterEqual(count, 1)
        self.assertEqual(balance(), before + 5)
        row = db._db.execute("SELECT * FROM economy_transactions WHERE uid=? AND source='owner_give_all'", (self.UID,)).fetchone()
        self.assertEqual(row["hearts_delta"], 5)
        audit = db._db.execute("SELECT * FROM admin_log WHERE admin=900 AND action='give_all' ORDER BY id DESC LIMIT 1").fetchone()
        self.assertIsNotNone(audit)
        self.assertIn(str(count), audit["detail"])

    def test_admin_reset_wheel_atomic_and_owner_only(self):
        from unittest.mock import patch
        def wheel():
            return db._db.execute("SELECT last_wheel FROM users WHERE id=?", (self.UID,)).fetchone()[0]
        def audits():
            return db._db.execute("SELECT COUNT(*) FROM admin_log WHERE admin=900 AND action='resetwheel' AND target=?", (self.UID,)).fetchone()[0]
        db._db.execute("UPDATE users SET last_wheel=12345 WHERE id=?", (self.UID,))
        db._db.execute("DELETE FROM admin_log WHERE admin=900 AND action='resetwheel' AND target=?", (self.UID,))
        db._db.commit()
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("injected")):
            with self.assertRaises(RuntimeError):
                db.admin_reset_wheel(900, self.UID)
        self.assertEqual(wheel(), 12345)
        self.assertEqual(audits(), 0)
        with self.assertRaises(PermissionError):
            db.admin_reset_wheel(self.UID, self.UID)
        for invalid in (True, 0, "900"):
            with self.assertRaises(ValueError):
                db.admin_reset_wheel(invalid, self.UID)
        with self.assertRaises(ValueError):
            db.admin_reset_wheel(900, self.UID + 1)
        self.assertEqual(wheel(), 12345)
        self.assertEqual(audits(), 0)
        db.admin_reset_wheel(900, self.UID)
        self.assertEqual(wheel(), 0)
        self.assertEqual(audits(), 1)
        db.admin_reset_wheel(900, self.UID)
        self.assertEqual(audits(), 2)

    def test_records_balance_snapshot_inside_existing_transaction(self):
        db._db.execute("BEGIN IMMEDIATE")
        db._db.execute("UPDATE users SET hearts=hearts-5, xp=xp+3 WHERE id=?", (self.UID,))
        row_id = db.record_economy(
            self.UID, "test_purchase", hearts_delta=-5, xp_delta=3,
            actor_id=self.UID, reference_type="test", reference_id="case-1", note="ledger test",
        )
        db._db.commit()
        row = db._db.execute("SELECT * FROM economy_transactions WHERE id=?", (row_id,)).fetchone()
        self.assertEqual(row["hearts_delta"], -5)
        self.assertEqual(row["xp_delta"], 3)
        self.assertEqual(row["hearts_after"], 20)
        self.assertEqual(row["xp_after"], 13)
        self.assertEqual(row["source"], "test_purchase")

    def test_owner_history_filters_and_rejects_staff(self):
        db._db.execute("BEGIN IMMEDIATE")
        db._db.execute("UPDATE users SET hearts=hearts+4 WHERE id=?", (self.UID,))
        db.record_economy(self.UID, "history_test", hearts_delta=4, actor_id=900)
        db._db.execute("UPDATE users SET xp=xp+2 WHERE id=?", (self.UID,))
        db.record_economy(self.UID, "history_xp", xp_delta=2, actor_id=900)
        db._db.commit()
        result = db.economy_history(900, target_uid=self.UID, source="history_test", limit=1, offset=0)
        self.assertEqual(result["total"], 1)
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["hearts_delta"], 4)
        self.assertEqual(result["items"][0]["actor_name"], "Tizim")
        with self.assertRaises(PermissionError):
            db.economy_history(12345)
        with self.assertRaises(ValueError):
            db.economy_history(900, from_ts=20, to_ts=10)

    def test_history_export_limit_is_bounded_at_5000(self):
        result = db.economy_history(900, target_uid=self.UID, limit=9000, offset=0)
        self.assertEqual(result["limit"], 5000)

    def test_system_event_requires_transaction_and_rolls_back_atomically(self):
        with self.assertRaises(RuntimeError):
            db.record_economy_system("duel_commission", 2, reference_type="duel", reference_id="9")
        db._db.execute("BEGIN IMMEDIATE")
        event_id = db.record_economy_system(
            "duel_commission", 2, reference_type="duel", reference_id="9", note="test fee",
        )
        db._db.rollback()
        self.assertIsNone(db._db.execute(
            "SELECT id FROM economy_system_events WHERE id=?", (event_id,)
        ).fetchone())

    def test_system_history_is_owner_only_and_filterable(self):
        db._db.execute("BEGIN IMMEDIATE")
        db.record_economy_system(
            "tournament_commission", 7, reference_type="tournament", reference_id="11",
        )
        db.record_economy_system(
            "duel_commission", 3, reference_type="duel", reference_id="12",
        )
        db._db.commit()
        result = db.economy_system_history(900, source="duel_commission", limit=10)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["hearts_total"], 3)
        self.assertEqual(result["items"][0]["reference_id"], "12")
        bounded = db.economy_system_history(900, limit=9000)
        self.assertEqual(bounded["limit"], 5000)
        with self.assertRaises(PermissionError):
            db.economy_system_history(12345)
        with self.assertRaises(ValueError):
            db.economy_system_history(900, from_ts=20, to_ts=10)

    def test_system_event_rejects_invalid_amount(self):
        db._db.execute("BEGIN IMMEDIATE")
        try:
            with self.assertRaises(ValueError):
                db.record_economy_system("duel_commission", 0)
            with self.assertRaises(ValueError):
                db.record_economy_system("duel_commission", True)
        finally:
            db._db.rollback()

    def test_rejects_call_outside_transaction(self):
        with self.assertRaises(RuntimeError):
            db.record_economy(self.UID, "test", hearts_delta=1)

    def test_rejects_empty_and_boolean_deltas(self):
        db._db.execute("BEGIN IMMEDIATE")
        try:
            with self.assertRaises(ValueError):
                db.record_economy(self.UID, "test")
            with self.assertRaises(ValueError):
                db.record_economy(self.UID, "test", hearts_delta=True)
        finally:
            db._db.rollback()


    def test_game_reward_records_only_actual_hearts_and_all_xp(self):
        db.admin_set_setting(900, "daily_earn_cap", 2)
        today = __import__("time").strftime("%Y-%m-%d", __import__("time").gmtime())
        db._db.execute("UPDATE users SET earn_day=?, earn_hearts=1 WHERE id=?", (today, self.UID))
        db._db.commit()
        granted = db.add_stats(self.UID, hearts=5, xp=7)
        self.assertEqual(granted, 1)
        row = db._db.execute(
            "SELECT hearts_delta, xp_delta, hearts_after, xp_after FROM economy_transactions WHERE uid=? ORDER BY id DESC LIMIT 1",
            (self.UID,),
        ).fetchone()
        self.assertEqual(tuple(row), (1, 7, 26, 17))

    def test_wheel_reward_is_recorded(self):
        db._db.execute("UPDATE users SET last_wheel=0 WHERE id=?", (self.UID,))
        db._db.commit()
        result = db.spin_wheel(self.UID)
        self.assertIsNotNone(result)
        prize = result[1]
        row = db._db.execute(
            "SELECT hearts_delta, hearts_after FROM economy_transactions WHERE uid=? AND source='wheel_reward' ORDER BY id DESC LIMIT 1",
            (self.UID,),
        ).fetchone()
        self.assertEqual(row["hearts_delta"], prize)
        self.assertEqual(row["hearts_after"], 25 + prize)

    def test_frame_purchase_records_debit(self):
        db._db.execute("UPDATE users SET hearts=500 WHERE id=?", (self.UID,))
        db._db.commit()
        self.assertIsNone(db.buy_frame(self.UID, "rose"))
        row = db._db.execute(
            "SELECT hearts_delta, hearts_after, reference_id FROM economy_transactions WHERE uid=? AND source='frame_purchase'",
            (self.UID,),
        ).fetchone()
        self.assertEqual(row["hearts_delta"], -80)
        self.assertEqual(row["hearts_after"], 420)
        self.assertEqual(row["reference_id"], "rose")

    def test_owner_adjustment_records_actual_clamped_delta_and_actor(self):
        db.adjust_hearts(self.UID, -100, actor_id=900)
        row = db._db.execute(
            "SELECT hearts_delta, hearts_after, actor_id FROM economy_transactions WHERE uid=? AND source='owner_adjust_hearts'",
            (self.UID,),
        ).fetchone()
        self.assertEqual(row["hearts_delta"], -25)
        self.assertEqual(row["hearts_after"], 0)
        self.assertEqual(row["actor_id"], 900)

    def test_admin_hearts_audit_failure_rolls_back_everything(self):
        from unittest.mock import patch
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit failure")):
            with self.assertRaises(RuntimeError):
                db.admin_adjust_hearts(900, self.UID, 10)
        self.assertEqual(db._db.execute("SELECT hearts FROM users WHERE id=?", (self.UID,)).fetchone()[0], 25)
        self.assertEqual(db._db.execute("SELECT COUNT(*) FROM economy_transactions WHERE uid=? AND source='owner_adjust_hearts'", (self.UID,)).fetchone()[0], 0)

    def test_admin_hearts_writes_one_audit_and_rejects_nonowner(self):
        before = db._db.execute("SELECT COUNT(*) FROM admin_log WHERE admin=900 AND action='hearts' AND target=?", (self.UID,)).fetchone()[0]
        db.admin_adjust_hearts(900, self.UID, 10)
        after = db._db.execute("SELECT COUNT(*) FROM admin_log WHERE admin=900 AND action='hearts' AND target=?", (self.UID,)).fetchone()[0]
        self.assertEqual(after - before, 1)
        with self.assertRaises(PermissionError):
            db.admin_adjust_hearts(self.UID, self.UID, 10)
        self.assertEqual(db._db.execute("SELECT hearts FROM users WHERE id=?", (self.UID,)).fetchone()[0], 35)

    def test_admin_set_hearts_atomic_and_authorized(self):
        from unittest.mock import patch
        def counts():
            return (
                db._db.execute("SELECT COUNT(*) FROM economy_transactions WHERE uid=?", (self.UID,)).fetchone()[0],
                db._db.execute("SELECT COUNT(*) FROM admin_log WHERE admin=900 AND action='sethearts' AND target=?", (self.UID,)).fetchone()[0],
            )
        before = counts()
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit failure")):
            with self.assertRaises(RuntimeError):
                db.admin_set_hearts(900, self.UID, 80)
        self.assertEqual(counts(), before)
        self.assertEqual(db._db.execute("SELECT hearts FROM users WHERE id=?", (self.UID,)).fetchone()[0], 25)
        for invalid in (True, -1, 10_000_001, "80"):
            with self.assertRaises(ValueError):
                db.admin_set_hearts(900, self.UID, invalid)
        with self.assertRaises(PermissionError):
            db.admin_set_hearts(self.UID, self.UID, 80)
        with self.assertRaises(ValueError):
            db.admin_set_hearts(900, self.UID + 1, 80)
        self.assertEqual(counts(), before)
        db.admin_set_hearts(900, self.UID, 80)
        row = db._db.execute("SELECT hearts_delta, hearts_after, actor_id FROM economy_transactions WHERE uid=? AND source='owner_set_hearts' ORDER BY id DESC", (self.UID,)).fetchone()
        self.assertEqual(tuple(row), (55, 80, 900))
        self.assertEqual(counts(), (before[0]+1, before[1]+1))
        db.admin_set_hearts(900, self.UID, 80)
        self.assertEqual(counts(), (before[0]+1, before[1]+2))

    def test_admin_set_xp_atomic_and_authorized(self):
        from unittest.mock import patch
        def counts():
            return (
                db._db.execute("SELECT COUNT(*) FROM economy_transactions WHERE uid=?", (self.UID,)).fetchone()[0],
                db._db.execute("SELECT COUNT(*) FROM admin_log WHERE admin=900 AND action='setxp' AND target=?", (self.UID,)).fetchone()[0],
            )
        def xp():
            return db._db.execute("SELECT xp FROM users WHERE id=?", (self.UID,)).fetchone()[0]
        before = counts()
        with patch.object(db, "_insert_admin_log", side_effect=RuntimeError("audit failure")):
            with self.assertRaises(RuntimeError):
                db.admin_set_xp(900, self.UID, 100)
        self.assertEqual(xp(), 10)
        self.assertEqual(counts(), before)
        for invalid in (True, -1, 10_000_001, "100"):
            with self.assertRaises(ValueError):
                db.admin_set_xp(900, self.UID, invalid)
        with self.assertRaises(PermissionError):
            db.admin_set_xp(self.UID, self.UID, 100)
        with self.assertRaises(ValueError):
            db.admin_set_xp(900, self.UID + 1, 100)
        self.assertEqual(xp(), 10)
        self.assertEqual(counts(), before)
        db.admin_set_xp(900, self.UID, 100)
        row = db._db.execute("SELECT xp_delta, xp_after, actor_id FROM economy_transactions WHERE uid=? AND source='owner_set_xp' ORDER BY id DESC", (self.UID,)).fetchone()
        self.assertEqual(tuple(row), (90, 100, 900))
        self.assertEqual(counts(), (before[0]+1, before[1]+1))
        db.admin_set_xp(900, self.UID, 100)
        self.assertEqual(counts(), (before[0]+1, before[1]+2))
        db.admin_set_xp(900, self.UID, 0)
        self.assertEqual(xp(), 0)
        self.assertEqual(counts(), (before[0]+2, before[1]+3))

    def test_ledger_row_rolls_back_with_balance(self):
        db._db.execute("BEGIN IMMEDIATE")
        db._db.execute("UPDATE users SET hearts=hearts-2 WHERE id=?", (self.UID,))
        db.record_economy(self.UID, "test_rollback", hearts_delta=-2)
        db._db.rollback()
        user = db._db.execute("SELECT hearts FROM users WHERE id=?", (self.UID,)).fetchone()
        count = db._db.execute(
            "SELECT COUNT(*) FROM economy_transactions WHERE uid=? AND source='test_rollback'", (self.UID,)
        ).fetchone()[0]
        self.assertEqual(user["hearts"], 25)
        self.assertEqual(count, 0)
