"""Duel va haftalik turnir iqtisodiy jurnalining regression sinovlari."""
import os
import tempfile
import time
import unittest

_TMP = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(_TMP.name, "competition-ledger.sqlite3")

import db
import duels
import tournaments


class CompetitionLedgerTests(unittest.TestCase):
    USERS = (71001, 71002, 71003)

    def setUp(self):
        c = db._db
        c.execute("DELETE FROM duels")
        c.execute("DELETE FROM tournament_wins")
        c.execute("DELETE FROM tournament_entries")
        c.execute("DELETE FROM tournaments")
        c.execute("DELETE FROM economy_transactions")
        c.execute("DELETE FROM economy_system_events")
        c.execute("DELETE FROM users")
        c.commit()
        for uid in self.USERS:
            db.touch_user(uid, "Player %s" % uid, "")
        c.execute("UPDATE users SET hearts=100")
        c.execute("DELETE FROM economy_transactions")
        c.commit()

    def tearDown(self):
        c = db._db
        c.execute("DELETE FROM duels")
        c.execute("DELETE FROM tournament_wins")
        c.execute("DELETE FROM tournament_entries")
        c.execute("DELETE FROM tournaments")
        c.execute("DELETE FROM economy_transactions")
        c.execute("DELETE FROM economy_system_events")
        c.execute("DELETE FROM users")
        c.commit()

    def test_duel_stakes_payout_and_refund_are_recorded(self):
        duel_id, error = duels.create(71001, 71002, 5)
        self.assertIsNone(error)
        result, error = duels.accept(duel_id, 71002)
        self.assertIsNone(error)
        self.assertIsNotNone(result)
        rows = db._db.execute(
            "SELECT uid, source, hearts_delta FROM economy_transactions WHERE reference_type='duel' AND reference_id=? ORDER BY id",
            (str(duel_id),),
        ).fetchall()
        self.assertEqual(sum(1 for r in rows if r["source"] == "duel_stake"), 2)
        payout = [r for r in rows if r["source"] == "duel_payout"]
        self.assertEqual(len(payout), 1)
        self.assertEqual(payout[0]["uid"], result["winner"])
        self.assertEqual(payout[0]["hearts_delta"], result["payout"])
        commission = db._db.execute(
            "SELECT source, hearts_amount, reference_type, reference_id FROM economy_system_events WHERE reference_type='duel' AND reference_id=?",
            (str(duel_id),),
        ).fetchone()
        self.assertEqual(commission["source"], "duel_commission")
        self.assertEqual(commission["hearts_amount"], result["fee"])

        duel_id, error = duels.create(71001, 71003, 5)
        self.assertIsNone(error)
        self.assertTrue(duels.cancel(duel_id, by=71001))
        refund = db._db.execute(
            "SELECT hearts_delta FROM economy_transactions WHERE source='duel_refund' AND reference_id=?",
            (str(duel_id),),
        ).fetchone()
        self.assertEqual(refund["hearts_delta"], 5)

    def test_tournament_join_closes_at_exact_cutoff(self):
        start = tournaments.week_start(1767571200)
        cutoff = start + tournaments.WEEK - tournaments.JOIN_CLOSE_BEFORE
        self.assertEqual(tournaments.join(71001, now=cutoff - 1), (True, None))
        self.assertEqual(tournaments.join(71002, now=cutoff), (None, "Ro'yxatdan o'tish yopilgan"))
        self.assertEqual(tournaments.join(71003, now=cutoff + 1), (None, "Ro'yxatdan o'tish yopilgan"))
        self.assertEqual(db._db.execute("SELECT COUNT(*) FROM tournament_entries").fetchone()[0], 1)

    def test_tournament_entry_and_cancel_refunds_are_recorded(self):
        now = tournaments.week_start(1767571200) + 86400
        self.assertEqual(tournaments.join(71001, now=now), (True, None))
        self.assertEqual(tournaments.join(71002, now=now), (True, None))
        row = db._db.execute(
            "SELECT id FROM tournaments WHERE state='open' AND start_ts<=? AND end_ts>?",
            (now, now),
        ).fetchone()
        tid = row["id"]
        db._db.execute("UPDATE tournaments SET end_ts=? WHERE id=?", (now-1, tid))
        db._db.commit()
        result = tournaments.settle_due(now=now)
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0]["cancelled"])
        entries = db._db.execute(
            "SELECT uid, source, hearts_delta FROM economy_transactions WHERE reference_type='tournament' AND reference_id=? ORDER BY id",
            (str(tid),),
        ).fetchall()
        self.assertEqual(sum(1 for r in entries if r["source"] == "tournament_entry"), 2)
        self.assertEqual(sum(1 for r in entries if r["source"] == "tournament_refund"), 2)

    def test_tournament_prizes_are_recorded(self):
        now = tournaments.week_start(1767571200) + 86400
        for uid in self.USERS:
            self.assertEqual(tournaments.join(uid, now=now), (True, None))
        row = db._db.execute(
            "SELECT id FROM tournaments WHERE state='open' AND start_ts<=? AND end_ts>?",
            (now, now),
        ).fetchone()
        tid = row["id"]
        db._db.execute("UPDATE tournament_entries SET score=uid-71000 WHERE tid=?", (tid,))
        db._db.execute("UPDATE tournaments SET end_ts=? WHERE id=?", (now-1, tid))
        db._db.commit()
        result = tournaments.settle_due(now=now)
        self.assertEqual(len(result[0]["prizes"]), 3)
        prizes = db._db.execute(
            "SELECT uid, hearts_delta FROM economy_transactions WHERE source='tournament_prize' AND reference_id=?",
            (str(tid),),
        ).fetchall()
        self.assertEqual(len(prizes), 3)
        self.assertTrue(all(r["hearts_delta"] > 0 for r in prizes))
        system = db._db.execute(
            "SELECT source, hearts_amount FROM economy_system_events WHERE reference_type='tournament' AND reference_id=?",
            (str(tid),),
        ).fetchall()
        commission = db._db.execute(
            "SELECT hearts_amount FROM economy_system_events WHERE source='tournament_commission' AND reference_id=?",
            (str(tid),),
        ).fetchone()
        self.assertIsNotNone(commission)
        self.assertEqual(commission["hearts_amount"], sum(e["fee"] for e in db._db.execute(
            "SELECT fee FROM tournament_entries WHERE tid=?", (tid,)
        ).fetchall()) * tournaments.FEE_PERCENT // 100)
        self.assertEqual(sum(r["hearts_amount"] for r in system), commission["hearts_amount"])


if __name__ == "__main__":
    unittest.main()
