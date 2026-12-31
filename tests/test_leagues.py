"""Mavsumiy ligalar uchun izolyatsiyalangan SQLite sinovlari."""
import os
import tempfile
import unittest

_TMP = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(_TMP.name, "league-tests.sqlite3")

import db
import leagues
import missions
import clans


class MissionEdgeCaseTests(unittest.TestCase):
    def setUp(self):
        db._db.execute("DELETE FROM mission_progress")
        db._db.execute("DELETE FROM users")
        db._db.commit()

    def _user(self, uid):
        db.touch_user(uid, "Mission %s" % uid, "")

    def test_record_ignores_invalid_inputs(self):
        missions.record(True, "spin", now=1_800_000_000)
        missions.record(501, "unknown", now=1_800_000_000)
        missions.record(501, "spin", n=True, now=1_800_000_000)
        missions.record(501, "spin", n=0, now=1_800_000_000)
        missions.record(501, "spin", n=1.5, now=1_800_000_000)
        self.assertEqual(
            db._db.execute("SELECT COUNT(*) FROM mission_progress").fetchone()[0],
            0,
        )

    def test_progress_is_capped_and_daily_weekly_periods_roll_independently(self):
        uid, now = 502, 1_800_000_000
        self._user(uid)
        missions.record(uid, "spin", n=100, now=now)
        state = missions.info(uid, now=now)["missions"]
        daily = next(m for m in state if m["id"] == "d_spin")
        weekly = next(m for m in state if m["id"] == "w_spin")
        self.assertEqual(daily["progress"], daily["goal"])
        self.assertEqual(weekly["progress"], weekly["goal"])

        next_day = (now // missions.DAY + 1) * missions.DAY
        next_week = missions.week_start(now) + missions.WEEK
        self.assertEqual(
            next(m for m in missions.info(uid, now=next_day)["missions"] if m["id"] == "d_spin")["progress"],
            0,
        )
        self.assertEqual(
            next(m for m in missions.info(uid, now=next_day)["missions"] if m["id"] == "w_spin")["progress"],
            weekly["goal"],
        )
        self.assertEqual(
            next(m for m in missions.info(uid, now=next_week)["missions"] if m["id"] == "w_spin")["progress"],
            0,
        )

    def test_claim_rejects_invalid_ids_and_incomplete_missions(self):
        self._user(503)
        self.assertEqual(missions.claim(True, "d_spin")[1], "Missiya topilmadi")
        self.assertEqual(missions.claim(503, "not_a_mission")[1], "Missiya topilmadi")
        self.assertEqual(missions.claim(503, "d_spin")[1], "Missiya hali bajarilmagan")

    def test_missing_user_claim_rolls_back_claimed_flag(self):
        uid, now = 504, 1_800_000_000
        missions.record(uid, "spin", n=5, now=now)
        reward, error = missions.claim(uid, "d_spin", now=now)
        self.assertIsNone(reward)
        self.assertEqual(error, "O'yinchi topilmadi")
        row = db._db.execute(
            "SELECT claimed FROM mission_progress WHERE uid=? AND mid=?",
            (uid, "d_spin"),
        ).fetchone()
        self.assertEqual(row["claimed"], 0)

    def test_purge_old_removes_only_rows_past_retention_window(self):
        old_now, now = 1_700_000_000, 1_800_000_000
        self._user(505)
        missions.record(505, "spin", now=old_now)
        missions.record(505, "spin", now=now)
        removed = missions.purge_old(now=now, keep_days=30)
        self.assertEqual(removed, 2)
        rows = db._db.execute(
            "SELECT ts FROM mission_progress WHERE uid=505"
        ).fetchall()
        self.assertEqual([r["ts"] for r in rows], [now, now])

    def test_week_start_is_monday_utc(self):
        self.assertEqual(missions.week_start(4 * missions.DAY), 4 * missions.DAY)


class SeasonalLeagueTests(unittest.TestCase):
    def setUp(self):
        c = db._db
        c.execute("DELETE FROM league_season_notifications")
        c.execute("DELETE FROM league_season_results")
        c.execute("DELETE FROM league_season_scores")
        c.execute("DELETE FROM league_seasons")
        c.execute("DELETE FROM mission_progress")
        c.execute("DELETE FROM clan_members")
        c.execute("DELETE FROM clan_cooldown")
        c.execute("DELETE FROM clans")
        c.execute("DELETE FROM economy_transactions")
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

    def test_mission_progress_is_server_recorded_and_claimed_once(self):
        uid = 301
        self._user(uid)

        missions.record(uid, "spin", n=5, now=1_800_000_000)
        state = missions.info(uid, now=1_800_000_000)
        daily = next(m for m in state["missions"] if m["id"] == "d_spin")
        weekly = next(m for m in state["missions"] if m["id"] == "w_spin")
        self.assertEqual(daily["progress"], 5)
        self.assertEqual(weekly["progress"], 5)
        self.assertTrue(daily["done"])

        before = db.load_user(uid)
        reward, error = missions.claim(uid, "d_spin", now=1_800_000_000)
        self.assertIsNone(error)
        self.assertEqual(reward, {"id": "d_spin", "hearts": 2, "xp": 5})
        after = db.load_user(uid)
        self.assertEqual(after["hearts"], before["hearts"] + 2)
        self.assertEqual(after["xp"], before["xp"] + 5)
        mission_ledger = db._db.execute(
            "SELECT hearts_delta, xp_delta, source FROM economy_transactions WHERE uid=? AND source='mission_reward'",
            (uid,),
        ).fetchone()
        self.assertEqual(tuple(mission_ledger), (2, 5, "mission_reward"))

        reward, error = missions.claim(uid, "d_spin", now=1_800_000_000)
        self.assertIsNone(reward)
        self.assertIn("allaqachon", error)

    def test_mission_daily_progress_resets_at_utc_day_boundary(self):
        uid = 302
        self._user(uid)
        before_midnight = 1_800_000_000
        next_day = (before_midnight // missions.DAY + 1) * missions.DAY
        missions.record(uid, "wheel", now=before_midnight)
        old = missions.info(uid, now=before_midnight)
        new = missions.info(uid, now=next_day)
        self.assertEqual(next(m for m in old["missions"] if m["id"] == "d_wheel")["progress"], 1)
        self.assertEqual(next(m for m in new["missions"] if m["id"] == "d_wheel")["progress"], 0)

    def test_clan_leadership_transfers_when_leader_leaves(self):
        leader, member = 401, 402
        self._user(leader)
        self._user(member)
        db._db.execute("UPDATE users SET hearts = ? WHERE id = ?", (clans.CREATE_COST, leader))
        db._db.commit()
        clan_id, error = clans.create(leader, "Orion", now=1_000)
        self.assertIsNone(error)
        self.assertIsNotNone(clan_id)

        joined, error = clans.join(member, clan_id, now=1_001)
        self.assertIsNotNone(joined)
        self.assertIsNone(error)

        result, error = clans.leave(leader, now=2_000)
        self.assertEqual(result, "left")
        self.assertIsNone(error)
        state = clans.info(member, now=2_000)["clan"]
        self.assertEqual(state["leader"], member)
        self.assertTrue(next(m for m in state["members"] if m["id"] == member)["leader"])
        clan_ledger = db._db.execute(
            "SELECT hearts_delta, source, reference_type FROM economy_transactions WHERE uid=? AND source='clan_create'",
            (leader,),
        ).fetchone()
        self.assertEqual((clan_ledger["hearts_delta"], clan_ledger["source"], clan_ledger["reference_type"]),
                         (-clans.CREATE_COST, "clan_create", "clan"))

        joined, error = clans.join(leader, clan_id, now=2_001)
        self.assertIsNone(joined)
        self.assertIn("kuting", error)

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
        rewards = db._db.execute(
            "SELECT uid, hearts_delta, source FROM economy_transactions WHERE source='league_reward' ORDER BY hearts_delta DESC"
        ).fetchall()
        self.assertEqual([(r["uid"], r["hearts_delta"]) for r in rewards],
                         [(users[1], 100), (users[2], 60), (users[0], 30)])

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


    def test_mission_week_rollover_and_daily_independence(self):
        uid = 303
        self._user(uid)
        start = missions.week_start(1_800_000_000)
        end = start + missions.WEEK
        missions.record(uid, "spin", n=3, now=end-1)
        old = {m["id"]: m for m in missions.info(uid, now=end-1)["missions"]}
        new = {m["id"]: m for m in missions.info(uid, now=end)["missions"]}
        self.assertEqual(old["w_spin"]["progress"], 3)
        self.assertEqual(new["w_spin"]["progress"], 0)
        self.assertEqual(new["d_spin"]["progress"], 0)
        missions.record(uid, "spin", now=end)
        state = {m["id"]: m for m in missions.info(uid, now=end)["missions"]}
        self.assertEqual(state["w_spin"]["progress"], 1)
        self.assertEqual(state["d_spin"]["progress"], 1)

    def test_mission_invalid_input_and_incomplete_claim_do_not_pay(self):
        uid = 304
        self._user(uid)
        now = 1_800_000_000
        before = db.load_user(uid)
        for n in (True, 0, -1, "5"):
            missions.record(uid, "spin", n=n, now=now)
        missions.record(uid, "unknown", n=5, now=now)
        reward, error = missions.claim(uid, "d_spin", now=now)
        self.assertIsNone(reward)
        self.assertTrue(error)
        reward, error = missions.claim(uid, "missing", now=now)
        self.assertIsNone(reward)
        self.assertTrue(error)
        after = db.load_user(uid)
        self.assertEqual((before["hearts"], before["xp"]), (after["hearts"], after["xp"]))
        count = db._db.execute("SELECT COUNT(*) FROM economy_transactions WHERE uid=? AND source='mission_reward'", (uid,)).fetchone()[0]
        self.assertEqual(count, 0)

    def test_mission_claim_once_per_period_and_progress_capped(self):
        uid = 305
        self._user(uid)
        now = 1_800_000_000
        next_day = (now // missions.DAY + 1) * missions.DAY
        before = db.load_user(uid)
        for ts in (now, next_day):
            missions.record(uid, "spin", n=100, now=ts)
            state = {m["id"]: m for m in missions.info(uid, now=ts)["missions"]}
            self.assertEqual(state["d_spin"]["progress"], state["d_spin"]["goal"])
            reward, error = missions.claim(uid, "d_spin", now=ts)
            self.assertIsNone(error)
            self.assertEqual(reward["hearts"], 2)
            self.assertEqual(reward["xp"], 5)
            reward, error = missions.claim(uid, "d_spin", now=ts)
            self.assertIsNone(reward)
            self.assertTrue(error)
        after = db.load_user(uid)
        self.assertEqual(after["hearts"] - before["hearts"], 4)
        self.assertEqual(after["xp"] - before["xp"], 10)
        rows = db._db.execute("SELECT hearts_delta,xp_delta FROM economy_transactions WHERE uid=? AND source='mission_reward'", (uid,)).fetchall()
        self.assertEqual([tuple(x) for x in rows], [(2,5),(2,5)])


if __name__ == "__main__":
    unittest.main()
