"""Regression checks for the HTTP and DB owner target guards."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def target_guard(filename, function):
    tree = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == function)
    guards = [n.test for n in ast.walk(fn) if isinstance(n, ast.If) and any(isinstance(x, ast.Compare) and isinstance(x.left, ast.Name) and x.left.id == "target" for x in ast.walk(n.test))]
    return [ast.unparse(g) for g in guards if "OWNER_IDS" in ast.unparse(g) or "role_of" in ast.unparse(g)]


class OwnerTargetPolicy(unittest.TestCase):
    def test_http_and_db_protect_only_owners(self):
        for filename, fn in (("main.py", "owner_api_user_action"), ("db.py", "owner_user_action")):
            with self.subTest(filename=filename):
                guards = target_guard(filename, fn)
                self.assertEqual(len(guards), 1)
                guard = guards[0]
                self.assertIn("target in ", guard)
                self.assertIn("OWNER_IDS", guard)
                self.assertIn('== \'owner\'', guard)
                self.assertNotIn("chief", guard)
                self.assertNotIn("admin", guard)


if __name__ == "__main__":
    unittest.main()
