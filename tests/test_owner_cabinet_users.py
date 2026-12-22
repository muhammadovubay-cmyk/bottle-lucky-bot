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
