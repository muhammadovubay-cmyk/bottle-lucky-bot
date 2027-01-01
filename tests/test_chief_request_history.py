import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class ChiefRequestHistory(unittest.TestCase):
    def test_own_history_and_role_isolation(self):
        script = """
import db
for uid in (2, 3):
    db._db.execute("INSERT INTO admins(id,added_by,added_at,role) VALUES(?,1,0,'chief')",(uid,))
db._db.execute("INSERT INTO admins(id,added_by,added_at,role) VALUES(4,1,0,'admin')")
db._db.commit()
for uid in [10,11,12,*range(1000,1102)]:
    db.touch_user(uid, str(uid), "")
def denied(fn):
    try: fn()
    except PermissionError: return
    raise AssertionError("unauthorized")
a=db.admin_request_submit(2,10,'add','valid reason')
b=db.admin_request_submit(3,11,'add','valid reason')
c=db.admin_request_submit(2,12,'add','valid reason')
db.admin_request_review(1,a,'approve')
db.admin_request_review(1,c,'reject')
rows=db.admin_requests_mine(2)
assert [x['id'] for x in rows]==[c,a]
assert [x['status'] for x in rows]==['rejected','approved']
assert all(x['reviewed_at'] is not None and 'reviewed_by' not in x for x in rows)
assert [x['id'] for x in db.admin_requests_mine(3)]==[b]
assert db.admin_requests_mine(3)[0]['status']=='pending'
denied(lambda:db.admin_requests_mine(4))
denied(lambda:db.admin_requests_mine(1))
# An old pending request must survive a full page of newer history.
old=db.admin_request_submit(2,1000,'add','old pending request')
for target in range(1001,1102):
    rid=db.admin_request_submit(2,target,'add','history request')
    db.admin_request_review(1,rid,'reject')
mine=db.admin_requests_mine(2)
assert len(mine)==101
assert mine[0]['id']==old and mine[0]['status']=='pending'
assert all(x['id']!=b for x in mine)
db._db.execute("DELETE FROM admins WHERE id=2")
db._db.commit()
denied(lambda:db.admin_requests_mine(2))
"""
        env = dict(os.environ, DB_PATH=":memory:", OWNER_ID="1")
        subprocess.run([sys.executable, "-c", script], cwd=ROOT, env=env, check=True)

if __name__ == "__main__":
    unittest.main()
