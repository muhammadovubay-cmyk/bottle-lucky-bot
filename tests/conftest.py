"""Pytest bootstrap: isolate DB before collecting test modules."""
from test_db_isolation import ensure_isolated_db

ensure_isolated_db()
