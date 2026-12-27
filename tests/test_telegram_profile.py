import sqlite3
import unittest
from unittest.mock import patch

import db


class TelegramProfileDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE users(
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                photo TEXT NOT NULL DEFAULT '',
                hearts INTEGER NOT NULL DEFAULT 0,
                last_bonus TEXT NOT NULL DEFAULT '',
                last_seen INTEGER NOT NULL DEFAULT 0
            );
            INSERT INTO users(id, name, photo, hearts, last_bonus, last_seen)
            VALUES(77, 'Current Name', 'tgfile:current-photo', 12, '2026-12-28', 1);
        """)
        self.conn.commit()
        self.db_patch = patch.object(db, "_db", self.conn)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.addCleanup(self.conn.close)

    def row(self):
        return self.conn.execute(
            "SELECT name, photo, hearts FROM users WHERE id=77"
        ).fetchone()

    def test_stale_init_data_does_not_overwrite_existing_profile(self):
        with patch.object(db.time, "time", return_value=200):
            db.touch_user(
                77, "Old WebApp Name", "https://t.me/i/userpic/old",
                manual_daily=True, update_profile=False,
            )
        row = self.row()
        self.assertEqual(row["name"], "Current Name")
        self.assertEqual(row["photo"], "tgfile:current-photo")
        self.assertEqual(row["hearts"], 12)

    def test_bot_api_profile_update_changes_name_and_photo(self):
        self.assertTrue(db.update_telegram_profile(
            77, name="Fresh Telegram Name", photo="tgfile:fresh-photo"
        ))
        row = self.row()
        self.assertEqual(row["name"], "Fresh Telegram Name")
        self.assertEqual(row["photo"], "tgfile:fresh-photo")
        self.assertEqual(row["hearts"], 12)

    def test_none_preserves_field_and_empty_photo_clears_avatar(self):
        self.assertTrue(db.update_telegram_profile(77, name=None, photo=""))
        row = self.row()
        self.assertEqual(row["name"], "Current Name")
        self.assertEqual(row["photo"], "")

    def test_invalid_values_are_rejected_without_mutation(self):
        for uid, name, photo in [
            (True, "Name", "photo"),
            (77, "   ", "photo"),
            (77, None, 123),
        ]:
            with self.subTest(uid=uid, name=name, photo=photo):
                with self.assertRaises(ValueError):
                    db.update_telegram_profile(uid, name=name, photo=photo)
        self.assertEqual(self.row()["name"], "Current Name")
        self.assertEqual(self.row()["photo"], "tgfile:current-photo")

    def test_missing_user_and_empty_update_are_safe(self):
        self.assertFalse(db.update_telegram_profile(999, name="Nobody"))
        self.assertFalse(db.update_telegram_profile(77))
        self.assertEqual(self.row()["name"], "Current Name")

    def test_database_error_rolls_back_profile_update(self):
        self.conn.executescript("""
            CREATE TRIGGER reject_profile_update
            BEFORE UPDATE ON users
            BEGIN
                SELECT RAISE(ABORT, 'profile update rejected');
            END;
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            db.update_telegram_profile(77, name="Should Not Persist")
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(self.row()["name"], "Current Name")


if __name__ == "__main__":
    unittest.main()
