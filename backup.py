import asyncio
import logging
import os
import sqlite3
import time
from pathlib import Path
from datetime import datetime, timezone

log = logging.getLogger("bottle.backup")

DB_PATH = Path(os.getenv("DB_PATH", "bottle.db"))
BACKUP_DIR = DB_PATH.parent / "backups"

BACKUP_INTERVAL = 24 * 60 * 60
# Check hourly so restarts cannot postpone the next due backup by a full day.
BACKUP_CHECK_INTERVAL = 60 * 60
KEEP_BACKUPS = 7


def create_backup():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    name = f"{DB_PATH.stem}-{timestamp}.sqlite3"

    final_path = BACKUP_DIR / name
    temp_path = BACKUP_DIR / (name + ".tmp")

    source = None
    target = None

    try:
        source = sqlite3.connect(str(DB_PATH), timeout=30)
        target = sqlite3.connect(str(temp_path))

        source.backup(target)

        result = target.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        if result != "ok":
            raise RuntimeError(f"Backup tekshiruvi xato: {result}")

        target.close()
        target = None

        source.close()
        source = None

        os.replace(temp_path, final_path)

        backups = sorted(
            BACKUP_DIR.glob(f"{DB_PATH.stem}-*.sqlite3"),
            key=lambda p: p.stat().st_mtime,
            reverse=True
        )

        for old_backup in backups[KEEP_BACKUPS:]:
            old_backup.unlink()

        log.info("Backup muvaffaqiyatli: %s", final_path)

    except Exception:
        log.exception("Backup yaratishda xatolik")
        raise

    finally:
        if target:
            target.close()
        if source:
            source.close()
        if temp_path.exists():
            temp_path.unlink()


def backup_if_due():
    """Create a backup only when the latest verified snapshot is due."""
    backups = sorted(
        BACKUP_DIR.glob(f"{DB_PATH.stem}-*.sqlite3"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if backups:
        latest = backups[0]
        age = time.time() - latest.stat().st_mtime
        if 0 <= age < BACKUP_INTERVAL:
            try:
                conn = sqlite3.connect(latest.resolve().as_uri() + "?mode=ro", uri=True)
                try:
                    result = conn.execute("PRAGMA integrity_check").fetchone()
                finally:
                    conn.close()
                if result == ("ok",):
                    log.info("Backup hali yangi va tekshirildi: %s", latest)
                    return False
                log.warning("Oxirgi backup yaxlit emas: %s (%s)", latest, result)
            except sqlite3.Error:
                log.warning("Oxirgi backupni tekshirib bo'lmadi: %s", latest, exc_info=True)
    create_backup()
    return True


async def backup_loop():
    while True:
        try:
            await asyncio.to_thread(backup_if_due)
        except Exception:
            log.exception("Avtomatik backup bajarilmadi")

        await asyncio.sleep(BACKUP_CHECK_INTERVAL)
