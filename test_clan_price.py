import os
import subprocess
import sys
import tempfile
import unittest


class ClanPriceTest(unittest.TestCase):
    def test_isolated_database(self):
        script = r"""
import db, clans
assert db.get_setting('clan_create_cost') == 1000
assert clans.info(2)['create_cost'] == 1000
db.touch_user(2, 'Player', '')
db._db.execute('UPDATE users SET hearts=999 WHERE id=2')
db._db.commit()
cid, error = clans.create(2, 'Test Clan')
assert cid is None and error
assert db._db.execute('SELECT hearts FROM users WHERE id=2').fetchone()[0] == 999
assert db._db.execute('SELECT COUNT(*) FROM clans').fetchone()[0] == 0
try:
    db.admin_set_setting(2, 'clan_create_cost', 1200)
    raise AssertionError('non-owner accepted')
except PermissionError:
    pass
assert db.admin_set_setting(1, 'clan_create_cost', 1200) == 1200
assert clans.info(2)['create_cost'] == 1200
db._db.execute('UPDATE users SET hearts=1200 WHERE id=2')
db._db.commit()
cid, error = clans.create(2, 'Test Clan')
assert cid and error is None
assert db._db.execute('SELECT hearts FROM users WHERE id=2').fetchone()[0] == 0
assert clans.create(2, 'Other Clan')[0] is None
db.touch_user(3, 'Other Player', '')
db._db.execute('UPDATE users SET hearts=1200 WHERE id=3')
db._db.commit()
assert clans.create(3, 'test clan')[0] is None
assert db._db.execute('SELECT hearts FROM users WHERE id=3').fetchone()[0] == 1200
assert db._db.execute('SELECT COUNT(*) FROM clans').fetchone()[0] == 1
assert db._db.execute('SELECT COUNT(*) FROM clan_members').fetchone()[0] == 1
assert db._db.execute("SELECT value FROM settings WHERE key='clan_create_cost'").fetchone()[0] == '1200'
assert db._db.execute("SELECT COUNT(*) FROM admin_log WHERE action='settings_set'").fetchone()[0] == 1
db._db.close()
"""
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, DB_PATH=os.path.join(tmp, "test.sqlite3"), OWNER_ID="1")
            subprocess.run([sys.executable, "-c", script], env=env, check=True)
            subprocess.run([sys.executable, "-c", "import db; assert db.get_setting('clan_create_cost') == 1200"], env=env, check=True)


if __name__ == "__main__":
    unittest.main()
