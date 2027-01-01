"""Fail-closed isolation for EGA API tests; never use the project database."""
import os
import sys
import tempfile
from pathlib import Path

_REPO_DB = (Path(__file__).resolve().parents[1] / "bottle.db").resolve()


def ensure_isolated_db():
    configured = os.environ.get("DB_PATH")
    if configured:
        selected = Path(configured).expanduser().resolve()
    else:
        selected = Path(tempfile.mkdtemp(prefix="bottle-ega-tests-")) / "test.sqlite3"
        os.environ["DB_PATH"] = str(selected)

    if selected == _REPO_DB:
        raise RuntimeError("Refusing to run EGA tests against the project bottle.db")

    loaded_db = sys.modules.get("db")
    if loaded_db is not None:
        loaded_path = Path(loaded_db.DB_PATH).expanduser().resolve()
        if loaded_path == _REPO_DB or loaded_path != selected:
            raise RuntimeError(
                "db was imported before test DB isolation; refusing unsafe test execution"
            )

    selected.parent.mkdir(parents=True, exist_ok=True)
    return selected
