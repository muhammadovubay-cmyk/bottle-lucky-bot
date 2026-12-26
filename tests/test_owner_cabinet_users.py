"""EGA kabinetidagi o'yinchi qidiruvi va profil ma'lumotlari."""
import unittest

import db


class OwnerCabinetUserTests(unittest.TestCase):
    USER_ID = 780001

    def setUp(self):
        db._db.execute("DELETE FROM users WHERE id=?", (self.USER_ID,))
        db._db.commit()
        db.touch_user(self.USER_ID, "ILX Test Oyinchi", "")
        db._db.execute(
            "UPDATE users SET hearts=123, xp=40, spins=7, picked=3 WHERE id=?",
            (self.USER_ID,),
        )
        db._db.commit()

    def tearDown(self):
        db._db.execute("DELETE FROM users WHERE id=?", (self.USER_ID,))
        db._db.commit()

    def test_search_by_name_returns_expected_player(self):
        rows = db.find_users("ILX Test Oyinchi", limit=25)
        self.assertTrue(any(row["id"] == self.USER_ID for row in rows))

    def test_search_by_telegram_id_prefix_returns_expected_player(self):
        rows = db.find_users("780001", limit=25)
        self.assertTrue(any(row["id"] == self.USER_ID for row in rows))

    def test_owner_directory_empty_and_pagination(self):
        ids = [780100 + i for i in range(31)]
        try:
            for i, uid in enumerate(ids):
                db._db.execute(
                    "INSERT INTO users(id,name,created,last_seen) VALUES(?,?,?,?)",
                    (uid, "ILX Directory QA", 1000, 1000 + i),
                )
            db._db.commit()
            first = db.owner_list_users("ILX Directory QA", limit=25, offset=0)
            second = db.owner_list_users("ILX Directory QA", limit=25, offset=25)
            self.assertEqual(first["total"], 31)
            self.assertEqual(len(first["users"]), 25)
            self.assertEqual(len(second["users"]), 6)
            a = [u["id"] for u in first["users"]]
            b = [u["id"] for u in second["users"]]
            self.assertEqual(a + b, list(reversed(ids)))
            self.assertFalse(set(a) & set(b))
            self.assertEqual(db.owner_list_users("ILX Directory QA", offset=100)["users"], [])
            self.assertEqual(db.owner_list_users("no such ILX player")["total"], 0)
            self.assertEqual(db.owner_list_users("780100")["users"][0]["id"], 780100)
            self.assertEqual(db.owner_list_users("7801")["total"], 31)
            all_users = db.owner_list_users(limit=1)
            self.assertGreaterEqual(all_users["total"], 32)
            self.assertEqual(all_users["offset"], 0)
            for kwargs in ({"limit": 0}, {"limit": 101}, {"limit": True},
                           {"offset": -1}, {"offset": True}):
                with self.assertRaises(ValueError):
                    db.owner_list_users(**kwargs)
        finally:
            db._db.executemany("DELETE FROM users WHERE id=?", [(uid,) for uid in ids])
            db._db.commit()

    def test_user_detail_contains_management_statistics(self):
        row = db.user_detail(self.USER_ID)
        self.assertIsNotNone(row)
        self.assertEqual(row["name"], "ILX Test Oyinchi")
        self.assertEqual(row["hearts"], 123)
        self.assertEqual(row["xp"], 40)
        self.assertEqual(row["level"], 3)
        self.assertEqual(row["spins"], 7)
        self.assertEqual(row["picked"], 3)
        self.assertIn("last_seen", row)
        self.assertIn("banned", row)


if __name__ == "__main__":
    unittest.main()
