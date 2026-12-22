"""Mavsumiy ligalar uchun izolyatsiyalangan SQLite sinovlari."""
import os
import tempfile
import unittest

_TMP = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(_TMP.name, "league-tests.sqlite3")

import db
import leagues


class SeasonalLeagueTests(unittest.TestCase):
    def setUp(self):
        c = db._db
        c.execute("DELETE FROM league_season_results")
        c.execute("DELETE FROM league_season_scores")
        c.execute("DELETE FROM league_seasons")
        c.execute("DELETE FROM users")
        c.commit()

    def _user(self, uid):
        db.touch_user(uid, "Test %s" % uid, "")

    def test_all_positive_xp_changes_are_counted_but_decreases_are_not(self):
        uid = 111
        self._user(uid)
        db.add_stats(uid, xp=17)
        self.assertEqual(leagues.season_info(uid)["my_xp"], 17)

        db.set_field(uid, "xp", 0)
        db.add_stats(uid, xp=4)
        self.assertEqual(leagues.season_info(uid)["my_xp"], 21)

    def test_monthly_settlement_rewards_top_three_once(self):
        users = (201, 202, 203)
        for uid in users:
            self._user(uid)

        info = leagues.season_info(users[0])
        sid = info["season_id"]
        season = db._db.execute(
            "SELECT ends_at FROM league_seasons WHERE id=?", (sid,)
        ).fetchone()
        scores = ((users[0], 30), (users[1], 50), (users[2], 40))
        db._db.executemany(
            "INSERT INTO league_season_scores(season_id,uid,xp) VALUES(?,?,?)",
            [(sid, uid, xp) for uid, xp in scores],
        )
        db._db.commit()

        before = {uid: db.load_user(uid)["hearts"] for uid in users}
        future = season["ends_at"] + 1
        result = leagues.season_info(users[0], now=future)

        self.assertEqual(result["season_id"], sid[:4] + "-" + str(int(sid[5:]) % 12 + 1).zfill(2)
                         if sid[5:] != "12" else str(int(sid[:4]) + 1) + "-01")
        self.assertEqual(db.load_user(users[1])["hearts"], before[users[1]] + 100)
        self.assertEqual(db.load_user(users[2])["hearts"], before[users[2]] + 60)
        self.assertEqual(db.load_user(users[0])["hearts"], before[users[0]] + 30)

        leagues.season_info(users[0], now=future + 10)
        self.assertEqual(db.load_user(users[1])["hearts"], before[users[1]] + 100)
        rows = db._db.execute(
            "SELECT uid, rank, reward FROM league_season_results WHERE season_id=? ORDER BY rank",
            (sid,),
        ).fetchall()
        self.assertEqual([(r["uid"], r["rank"], r["reward"]) for r in rows],
                         [(users[1], 1, 100), (users[2], 2, 60), (users[0], 3, 30)])

        notices = leagues.pending_notifications()
        self.assertEqual(
            [(n["uid"], n["rank"], n["reward"]) for n in notices],
            [(users[1], 1, 100), (users[2], 2, 60), (users[0], 3, 30)],
        )
        self.assertTrue(leagues.mark_notification_sent(sid, users[1]))
        self.assertFalse(leagues.mark_notification_sent(sid, users[1]))
        self.assertEqual([n["uid"] for n in leagues.pending_notifications()], [users[2], users[0]])


if __name__ == "__main__":
    unittest.main()
