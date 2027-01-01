import os
import subprocess
import sys
import textwrap
import unittest


class OwnerTargetIntegration(unittest.TestCase):
    def test_isolated_sqlite_permissions_and_rollback(self):
        script = textwrap.dedent("""
            import db
            def user(uid):
                db._db.execute("INSERT INTO users(id,name,created,last_seen) VALUES(?,?,0,0)", (uid,str(uid)))
            for uid in (1,2,3,4,5):
                user(uid)
            for uid, role in ((3,"admin"),(4,"chief")):
                db._db.execute("INSERT INTO admins(id,added_at,role) VALUES(?,0,?)",(uid,role))
            db._db.commit()
            def count():
                return db._db.execute("SELECT count(*) FROM admin_log").fetchone()[0]
            for target in (3,4,5):
                db.owner_user_action(1,target,"set_hearts","test",value=17)
                assert db._db.execute("SELECT hearts FROM users WHERE id=?",(target,)).fetchone()[0] == 17
            assert count() == 3
            for actor,target in ((1,2),(3,5),(4,5)):
                before = count()
                try:
                    db.owner_user_action(actor,target,"set_hearts","test",value=99)
                except PermissionError:
                    pass
                else:
                    raise AssertionError((actor,target))
                assert count() == before
            assert db._db.execute("SELECT hearts FROM users WHERE id=5").fetchone()[0] == 17
            for target in (3,4,5):
                db.owner_user_action(1,target,"set_xp","test",value=42)
                assert db._db.execute("SELECT xp FROM users WHERE id=?",(target,)).fetchone()[0] == 42
                db.owner_user_action(1,target,"ban","test")
                assert db._db.execute("SELECT banned FROM users WHERE id=?",(target,)).fetchone()[0] == 1
                db.owner_user_action(1,target,"unban","test")
                assert db._db.execute("SELECT banned FROM users WHERE id=?",(target,)).fetchone()[0] == 0
                db.owner_user_action(1,target,"mute","test",minutes=5)
                assert db._db.execute("SELECT muted_until FROM users WHERE id=?",(target,)).fetchone()[0] > 0
                db.owner_user_action(1,target,"unmute","test")
                assert db._db.execute("SELECT muted_until FROM users WHERE id=?",(target,)).fetchone()[0] == 0
            for action, kwargs in (("set_hearts",{"value":-1}),("set_xp",{"value":True}),("mute",{"minutes":0}),("unknown",{})):
                before = count()
                try:
                    db.owner_user_action(1,3,action,"test",**kwargs)
                except ValueError:
                    pass
                else:
                    raise AssertionError(action)
                assert count() == before
            before = count()
            try:
                db.owner_user_action(1,999,"set_hearts","test",value=1)
            except ValueError:
                pass
            else:
                raise AssertionError("missing target")
            assert count() == before
            assert count() == 18
        """)
        env = dict(os.environ, DB_PATH=":memory:", OWNER_ID="1,2")
        subprocess.run([sys.executable, "-c", script], env=env, check=True)


if __name__ == "__main__":
    unittest.main()
