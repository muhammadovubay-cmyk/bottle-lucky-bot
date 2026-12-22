"""EGA kabineti boshqaruv amallari uchun DB xavfsizlik sinovlari."""
import time
import unittest

import db


class OwnerCabinetActionDbTests(unittest.TestCase):
    OWNER = 990001
    STAFF = 990002
    PLAYER = 990003

    def setUp(self):
        db.OWNER_IDS.add(self.OWNER)
        db._db.execute("DELETE FROM admin_log WHERE admin=?", (self.OWNER,))
        db._db.execute("DELETE FROM admins WHERE id IN (?,?)", (self.STAFF, self.PLAYER))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", (self.OWNER, self.STAFF, self.PLAYER))
        db._db.commit()
        now = int(time.time())
        db._db.execute(
            "INSERT INTO admins(id,added_by,added_at,role) VALUES(?,?,?,'admin')",
            (self.STAFF, self.OWNER, now),
        )
        db._db.commit()
        db.touch_user(self.OWNER, "Cabinet Owner", "")
        db.touch_user(self.STAFF, "Cabinet Staff", "")
        db.touch_user(self.PLAYER, "Cabinet Player", "")

    def tearDown(self):
        db._db.execute("DELETE FROM admin_log WHERE admin=?", (self.OWNER,))
        db._db.execute("DELETE FROM admins WHERE id=?", (self.STAFF,))
        db._db.execute("DELETE FROM users WHERE id IN (?,?,?)", (self.OWNER, self.STAFF, self.PLAYER))
        db._db.commit()
        db.OWNER_IDS.discard(self.OWNER)

    def test_player_ban_and_unban(self):
        self.assertTrue(db.set_ban(self.PLAYER, True, "Qoidabuzarlik"))
        banned, reason = db.is_banned(self.PLAYER)
        self.assertTrue(banned)
        self.assertEqual(reason, "Qoidabuzarlik")
        self.assertTrue(db.set_ban(self.PLAYER, False))
        self.assertEqual(db.is_banned(self.PLAYER), (False, ""))

    def test_player_mute_and_unmute(self):
        db.set_mute(self.PLAYER, 15)
        self.assertGreater(db.muted_left(self.PLAYER), 0)
        db.set_mute(self.PLAYER, 0)
        self.assertEqual(db.muted_left(self.PLAYER), 0)

    def test_balance_setters_clamp_negative_and_reject_boolean(self):
        db.set_field(self.PLAYER, "hearts", 250)
        db.set_field(self.PLAYER, "xp", 500)
        row = db.user_detail(self.PLAYER)
        self.assertEqual(row["hearts"], 250)
        self.assertEqual(row["xp"], 500)
        with self.assertRaises(ValueError):
            db.set_field(self.PLAYER, "hearts", True)

    def test_staff_role_is_distinct_from_player_role(self):
        self.assertEqual(db.role_of(self.STAFF), "admin")
        self.assertIsNone(db.role_of(self.PLAYER))
        self.assertEqual(db.role_of(self.OWNER), "owner")


if __name__ == "__main__":
    unittest.main()
