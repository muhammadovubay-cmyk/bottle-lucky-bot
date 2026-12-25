import asyncio
import os
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import AsyncMock, patch

import backup


class BackupRestartTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "bottle.db"
        self.backups = self.root / "backups"
        self.backups.mkdir()
        self.db_patch = patch.object(backup, "DB_PATH", self.db)
        self.dir_patch = patch.object(backup, "BACKUP_DIR", self.backups)
        self.db_patch.start()
        self.dir_patch.start()
        self.addCleanup(self.db_patch.stop)
        self.addCleanup(self.dir_patch.stop)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("CREATE TABLE sample (id INTEGER)")
            conn.execute("INSERT INTO sample VALUES (1)")

    def snapshot(self, name, age=0, corrupt=False):
        path = self.backups / name
        if corrupt:
            path.write_bytes(b"not a sqlite database")
        else:
            with closing(sqlite3.connect(path)) as conn, conn:
                conn.execute("CREATE TABLE sample (id INTEGER)")
        stamp = time.time() - age
        os.utime(path, (stamp, stamp))
        return path

    def test_no_backup_creates_verified_snapshot(self):
        self.assertTrue(backup.backup_if_due())
        files = list(self.backups.glob("*.sqlite3"))
        self.assertEqual(len(files), 1)
        with closing(sqlite3.connect(files[0])) as conn, conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    def test_recent_valid_backup_skips_restart(self):
        self.snapshot("bottle-20260101_000000.sqlite3", age=60)
        with patch.object(backup, "create_backup") as create:
            self.assertFalse(backup.backup_if_due())
            create.assert_not_called()

    def test_stale_backup_creates_new(self):
        self.snapshot("bottle-20260101_000000.sqlite3", age=backup.BACKUP_INTERVAL + 60)
        self.assertTrue(backup.backup_if_due())
        self.assertEqual(len(list(self.backups.glob("*.sqlite3"))), 2)

    def test_recent_corrupt_backup_does_not_block_replacement(self):
        self.snapshot("bottle-20260101_000000.sqlite3", age=60, corrupt=True)
        self.assertTrue(backup.backup_if_due())
        files = list(self.backups.glob("*.sqlite3"))
        self.assertEqual(len(files), 2)
        valid = [p for p in files if p.stat().st_size > 100]
        self.assertEqual(len(valid), 1)
        with closing(sqlite3.connect(valid[0])) as conn, conn:
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone(), ("ok",))


class BackupScheduleTests(unittest.IsolatedAsyncioTestCase):
    async def test_loop_rechecks_hourly(self):
        sleep = AsyncMock(side_effect=asyncio.CancelledError)
        with patch.object(backup, "backup_if_due", return_value=False) as check, patch.object(backup.asyncio, "sleep", sleep):
            with self.assertRaises(asyncio.CancelledError):
                await backup.backup_loop()
        check.assert_called_once_with()
        sleep.assert_awaited_once_with(backup.BACKUP_CHECK_INTERVAL)
        self.assertEqual(backup.BACKUP_CHECK_INTERVAL, 3600)


if __name__ == "__main__":
    unittest.main()
