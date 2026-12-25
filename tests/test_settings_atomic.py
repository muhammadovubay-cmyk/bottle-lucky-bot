import sqlite3
import unittest
from unittest.mock import patch

import db


class SettingsAtomicTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript("""
            CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE admins(id INTEGER PRIMARY KEY, role TEXT NOT NULL);
            CREATE TABLE admin_log(id INTEGER PRIMARY KEY, ts INTEGER, admin INTEGER,
                                   action TEXT, target INTEGER, detail TEXT);
            INSERT INTO settings VALUES('wheel_hours', '24');
        """)
        self.addCleanup(self.conn.close)
        self.db_patch = patch.object(db, "_db", self.conn)
        self.cache_patch = patch.object(db, "_settings", dict(db.SETTING_DEFAULTS))
        self.owner_patch = patch.object(db, "OWNER_IDS", {101})
        for p in (self.db_patch, self.cache_patch, self.owner_patch):
            p.start()
            self.addCleanup(p.stop)

    def stored(self):
        return self.conn.execute("SELECT value FROM settings WHERE key='wheel_hours'").fetchone()[0]

    def test_owner_updates_database_cache_and_audit(self):
        self.assertEqual(db.admin_set_setting(101, "wheel_hours", 36), 36)
        self.assertEqual(self.stored(), "36")
        self.assertEqual(db.get_setting("wheel_hours"), 36)
        row = self.conn.execute("SELECT admin, action, detail FROM admin_log").fetchone()
        self.assertEqual(tuple(row), (101, "settings_set", "wheel_hours=36"))

    def test_audit_failure_rolls_back_database_and_cache(self):
        with patch.object(db, "_insert_admin_log", side_effect=sqlite3.OperationalError("audit failed")):
            with self.assertRaises(sqlite3.OperationalError):
                db.admin_set_setting(101, "wheel_hours", 36)
        self.assertEqual(self.stored(), "24")
        self.assertEqual(db.get_setting("wheel_hours"), 24)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM admin_log").fetchone()[0], 0)

    def test_non_owner_and_invalid_input_do_not_mutate(self):
        for actor, key, value, error in [(202, "wheel_hours", 36, PermissionError),
                                          (True, "wheel_hours", 36, ValueError),
                                          (101, [], 36, ValueError),
                                          (101, "unknown", 36, ValueError),
                                          (101, "wheel_hours", True, ValueError)]:
            with self.subTest(actor=actor, key=key, value=value):
                with self.assertRaises(error):
                    db.admin_set_setting(actor, key, value)
                self.assertEqual(self.stored(), "24")
                self.assertEqual(db.get_setting("wheel_hours"), 24)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM admin_log").fetchone()[0], 0)

    def test_existing_normalization_is_preserved(self):
        self.assertEqual(db.admin_set_setting(101, "wheel_hours", 900), 720)
        self.assertEqual(db.get_setting("wheel_hours"), 720)
        self.assertEqual(db.admin_set_setting(101, "maintenance", 0), 0)
        self.assertEqual(db.get_setting("maintenance"), 0)


if __name__ == "__main__":
    unittest.main()
