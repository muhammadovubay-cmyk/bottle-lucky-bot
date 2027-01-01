import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class StaleAdminRequests(unittest.TestCase):
    def test_former_chief_cannot_approve_but_owner_can_reject(self):
        script = """
import db
db._db.execute("INSERT INTO admins(id,added_by,added_at,role) VALUES(2,1,0,'chief')")
db._db.execute("INSERT INTO admins(id,added_by,added_at,role) VALUES(3,1,0,'admin')")
db._db.commit()
db.touch_user(10, "Target", "")
add=db.admin_request_submit(2,10,'add','valid reason')
remove=db.admin_request_submit(2,3,'remove','valid reason')
db._db.execute("DELETE FROM admins WHERE id=2")
db._db.commit()
for rid,target,expected in ((add,10,None),(remove,3,'admin')):
    try:
        db.admin_request_review(1,rid,'approve')
    except ValueError as e:
        assert 'bosh admin emas' in str(e)
    else:
        raise AssertionError('stale approval succeeded')
    assert db.role_of(target)==expected
    assert db._db.execute("SELECT status FROM admin_requests WHERE id=?",(rid,)).fetchone()['status']=='pending'
    assert db.admin_request_review(1,rid,'reject')['status']=='rejected'
    try:
        db.admin_request_review(1,rid,'reject')
    except ValueError:
        pass
    else:
        raise AssertionError('duplicate review succeeded')
assert db.role_of(10) is None and db.role_of(3)=='admin'
"""
        subprocess.run([sys.executable,"-c",script],cwd=ROOT,
                       env=dict(os.environ,DB_PATH=":memory:",OWNER_ID="1"),check=True)

if __name__ == "__main__":
    unittest.main()
