import os, subprocess, sys, unittest
from pathlib import Path

class AdminRequestIntegration(unittest.TestCase):
    def test_telegram_notification_wiring(self):
        import ast
        tree=ast.parse((Path(__file__).resolve().parents[1]/"main.py").read_text())
        fn=next(n for n in tree.body if isinstance(n,ast.AsyncFunctionDef) and n.name=="notify_owner_admin_request")
        calls=[n for n in ast.walk(fn) if isinstance(n,ast.Call)]
        self.assertTrue(any(isinstance(n.func,ast.Attribute) and n.func.attr=="send_message" for n in calls))
        self.assertTrue(any(isinstance(n.func,ast.Attribute) and n.func.attr=="gather" for n in calls))
        self.assertTrue(any(k.arg=="return_exceptions" and isinstance(k.value,ast.Constant) and k.value.value is True for n in calls for k in n.keywords))
        source=(Path(__file__).resolve().parents[1]/"main.py").read_text()
        self.assertLess(source.index("request_id = db.admin_request_submit"),source.index("asyncio.create_task(notify_owner_admin_request"))

    def test_telegram_notification_uses_real_line_breaks(self):
        import ast
        import asyncio
        from types import SimpleNamespace
        from unittest.mock import AsyncMock
        tree = ast.parse((Path(__file__).resolve().parents[1] / "main.py").read_text())
        fn = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "notify_owner_admin_request")
        bot = SimpleNamespace(send_message=AsyncMock())
        namespace = {"BOT": bot, "db": SimpleNamespace(OWNER_IDS=[1, 2]), "asyncio": asyncio}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), "main.py", "exec"), namespace)
        asyncio.run(namespace["notify_owner_admin_request"](7, 3, 4, "add", "valid reason"))
        expected = "🛡️ Adminlik so'rovi #7\nAmal: Admin qo'shish\nSo'rovchi ID: 3\nNomzod ID: 4\nSabab: valid reason\nQaror: EGA kabineti → Tasdiqlar"
        self.assertEqual(bot.send_message.await_count, 2)
        for call in bot.send_message.await_args_list:
            self.assertEqual(call.args[1], expected)
            self.assertNotIn("\\n", call.args[1])
        self.assertEqual(len(expected.splitlines()), 6)

    def test_transactional_approval(self):
        script = """
import db
db._db.execute("INSERT INTO admins(id,added_by,added_at,role) VALUES(2,1,0,'chief')")
db._db.execute("INSERT INTO admins(id,added_by,added_at,role) VALUES(3,1,0,'admin')")
db._db.commit()
for uid in [4,6,*range(1000,1101)]:
    db.touch_user(uid, str(uid), "")
def denied(fn):
    try: fn()
    except (ValueError,PermissionError): return
    raise AssertionError("unexpected success")
denied(lambda:db.admin_request_submit(3,4,'add','valid reason'))
denied(lambda:db.admin_request_submit(2,1,'remove','valid reason'))
denied(lambda:db.admin_request_submit(2,2,'remove','valid reason'))
denied(lambda:db.admin_request_submit(2,3,'add','valid reason'))
denied(lambda:db.admin_request_submit(2,5,'add','x'))
rid=db.admin_request_submit(2,4,'add','valid reason')
assert db.role_of(4) is None
denied(lambda:db.admin_request_submit(2,4,'add','valid reason'))
denied(lambda:db.admin_request_review(2,rid,'approve'))
assert db.role_of(4) is None
db.admin_request_review(1,rid,'approve')
assert db.role_of(4)=='admin'
denied(lambda:db.admin_request_review(1,rid,'approve'))
rid=db.admin_request_submit(2,4,'remove','valid reason')
assert db.role_of(4)=='admin'
db.admin_request_review(1,rid,'reject')
assert db.role_of(4)=='admin'
rid=db.admin_request_submit(2,4,'remove','valid reason')
db.admin_request_review(1,rid,'approve')
assert db.role_of(4) is None
assert len(db.admin_requests_list(1))==3
# A full history page must never hide an older unresolved approval.
old_pending=db.admin_request_submit(2,6,'add','valid reason')
for target in range(1000,1101):
    item=db.admin_request_submit(2,target,'add','valid reason')
    db.admin_request_review(1,item,'reject')
items=db.admin_requests_list(1)
assert len(items)==101
assert items[0]['id']==old_pending and items[0]['status']=='pending'
denied(lambda:db.admin_requests_list(2))
"""
        env=dict(os.environ,DB_PATH=":memory:",OWNER_ID="1")
        subprocess.run([sys.executable,"-c",script],cwd=Path(__file__).resolve().parents[1],env=env,check=True)

if __name__=="__main__": unittest.main()
