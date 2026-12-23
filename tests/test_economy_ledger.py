"""Yagona iqtisodiy tranzaksiya jurnalining bazaviy sinovlari."""
import unittest

import db


class EconomyLedgerTests(unittest.TestCase):
    UID = 987654321

    def setUp(self):
        db._db.execute("DELETE FROM economy_transactions WHERE uid=?", (self.UID,))
        db._db.execute("DELETE FROM users WHERE id=?", (self.UID,))
        db._db.execute(
            "INSERT INTO users(id, name, photo, hearts, xp, created, last_seen) VALUES(?,?,?,?,?,?,?)",
            (self.UID, "Ledger test", "", 25, 10, 1, 1),
        )
        db._db.commit()

    def tearDown(self):
        db._db.execute("DELETE FROM economy_transactions WHERE uid=?", (self.UID,))
        db._db.execute("DELETE FROM users WHERE id=?", (self.UID,))
        db._db.commit()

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
