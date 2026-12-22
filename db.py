"""Doimiy saqlash (SQLite): o'yinchilar, yuraklar, XP/daraja, reyting."""
import os
import random
import re
import sqlite3
import time

DB_PATH = os.getenv("DB_PATH", "bottle.db")  # hostingda doimiy disk (volume) yo'lini bering

WELCOME_HEARTS = 5   # birinchi kirganda
DAILY_HEARTS = 3     # har kuni birinchi kirganda

# Omadli baraban: 8 ta bo'lak (mukofot = yurak), kuniga 1 marta
WHEEL_PRIZES = [1, 2, 3, 5, 1, 2, 10, 25]
WHEEL_WEIGHTS = [25, 20, 15, 10, 25, 20, 4, 1]
WHEEL_COOLDOWN = 24 * 3600  # standart; haqiqiysi sozlamalardan olinadi (wheel_cooldown())

# Ega(lar): Telegram ID'lari, vergul bilan. Masalan: OWNER_ID=123456789,987654321
OWNER_IDS = {int(x) for x in re.split(r"[,\s]+", os.getenv("OWNER_ID", "")) if x.strip().isdigit()}

# Admin panel orqali o'zgartiriladigan sozlamalar (standart qiymatlar)
SETTING_DEFAULTS = {
    "welcome_hearts": 5,      # birinchi kirganda beriladigan yurak
    "daily_hearts": 3,        # har kungi bonus
    "wheel_hours": 24,        # baraban qayta aylantirish oralig'i (soat)
    "daily_earn_cap": 50,     # o'yin (aylantirish/o'pish) orqali kuniga eng ko'pi bilan yig'iladigan yurak
    "chat_enabled": 1,        # 1 = chat yoqiq
    "maintenance": 0,         # 1 = texnik ish rejimi (faqat adminlar kira oladi)
    "maintenance_msg": "Texnik ishlar olib borilmoqda. Tez orada qaytamiz!",
}

_db = sqlite3.connect(DB_PATH, check_same_thread=False)
_db.row_factory = sqlite3.Row
_db.execute("PRAGMA journal_mode=WAL")
_db.execute(
    """CREATE TABLE IF NOT EXISTS users(
        id         INTEGER PRIMARY KEY,
        name       TEXT    NOT NULL,
        photo      TEXT    NOT NULL DEFAULT '',
        hearts     INTEGER NOT NULL DEFAULT 0,
        xp         INTEGER NOT NULL DEFAULT 0,
        spins      INTEGER NOT NULL DEFAULT 0,
        picked     INTEGER NOT NULL DEFAULT 0,
        last_bonus TEXT    NOT NULL DEFAULT '',
        created    INTEGER NOT NULL,
        last_seen  INTEGER NOT NULL
    )"""
)
# eski bazalar uchun yangi ustun
if "last_wheel" not in [r[1] for r in _db.execute("PRAGMA table_info(users)")]:
    _db.execute("ALTER TABLE users ADD COLUMN last_wheel INTEGER NOT NULL DEFAULT 0")
_cols = [r[1] for r in _db.execute("PRAGMA table_info(users)")]
for _name, _ddl in (("banned", "INTEGER NOT NULL DEFAULT 0"), ("ban_reason", "TEXT NOT NULL DEFAULT ''"),
                    ("muted_until", "INTEGER NOT NULL DEFAULT 0"),
                    ("earn_day", "TEXT NOT NULL DEFAULT ''"), ("earn_hearts", "INTEGER NOT NULL DEFAULT 0"),
                    ("gift_xp_day", "TEXT NOT NULL DEFAULT ''"), ("gift_xp_earned", "INTEGER NOT NULL DEFAULT 0")):
    if _name not in _cols:
        _db.execute(f"ALTER TABLE users ADD COLUMN {_name} {_ddl}")
_db.execute("CREATE TABLE IF NOT EXISTS admins(id INTEGER PRIMARY KEY, added_by INTEGER, added_at INTEGER NOT NULL)")
# Adminlar uchun rol ustuni (eski bazalarni ham saqlab qoladi)
_admin_cols = [r[1] for r in _db.execute("PRAGMA table_info(admins)")]

if "role" not in _admin_cols:
    _db.execute(
        "ALTER TABLE admins ADD COLUMN role TEXT NOT NULL DEFAULT 'admin'"
    )
_db.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
_db.execute("""CREATE TABLE IF NOT EXISTS admin_log(
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, admin INTEGER NOT NULL,
    action TEXT NOT NULL, target INTEGER, detail TEXT NOT NULL DEFAULT '')""")
_db.execute("CREATE INDEX IF NOT EXISTS idx_users_rank ON users(hearts DESC, xp DESC)")
_db.commit()


def level_of(xp: int) -> int:
    """Darajani XP qiymati asosida hisoblaydi."""

    if isinstance(xp, bool) or not isinstance(xp, int):
        raise ValueError("XP qiymati butun son bo'lishi kerak")

    return 1 + int((max(xp, 0) / 10) ** 0.5)

def touch_user(uid: int, name: str, photo: str) -> int:
    """Foydalanuvchini yaratadi/yangilaydi va bonusni atomik beradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Foydalanuvchi nomi noto'g'ri")

    if not isinstance(photo, str):
        raise ValueError("Rasm ma'lumoti noto'g'ri")

    name = name.strip()[:100]
    photo = photo[:500]

    now = int(time.time())
    today = time.strftime("%Y-%m-%d", time.gmtime(now))

    try:
        _db.execute("BEGIN IMMEDIATE")

        row = _db.execute(
            "SELECT photo, last_bonus FROM users WHERE id=?",
            (uid,)
        ).fetchone()

        if row is None:
            bonus = get_setting("welcome_hearts")

            _db.execute(
                """
                INSERT INTO users(
                    id, name, photo, hearts,
                    created, last_seen, last_bonus
                )
                VALUES(?,?,?,?,?,?,?)
                """,
                (uid, name, photo, bonus, now, now, today)
            )

        else:
            bonus = (
                get_setting("daily_hearts")
                if row["last_bonus"] != today
                else 0
            )

            _db.execute(
                """
                UPDATE users
                SET name=?, photo=?, hearts=hearts+?,
                    last_seen=?, last_bonus=?
                WHERE id=?
                """,
                (name, photo or row["photo"], bonus, now, today, uid)
            )

        _db.commit()
        return bonus

    except Exception:
        _db.rollback()
        raise

def load_user(uid: int) -> dict:
    """Foydalanuvchi ma'lumotlarini xavfsiz yuklaydi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return {"name": "?", "photo": "", "hearts": 0, "xp": 0}

    row = _db.execute(
        "SELECT name, photo, hearts, xp FROM users WHERE id=?",
        (uid,)
    ).fetchone()

    if row is None:
        return {"name": "?", "photo": "", "hearts": 0, "xp": 0}

    return dict(row)
    
def add_stats(uid: int, hearts: int = 0, xp: int = 0, spins: int = 0, picked: int = 0) -> int:
    """O'yin natijasini yozadi. Yurak kunlik limit (daily_earn_cap) bilan cheklanadi.

    Qaytaradi: haqiqatda berilgan yurak soni.
    """
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    values = (hearts, xp, spins, picked)

    if any(
        isinstance(v, bool) or not isinstance(v, int) or v < 0
        for v in values
    ):
        raise ValueError("Statistika qiymatlari manfiy bo'lishi mumkin emas")

    today = time.strftime("%Y-%m-%d", time.gmtime())

    try:
        _db.execute("BEGIN IMMEDIATE")

        row = _db.execute(
            "SELECT earn_day, earn_hearts FROM users WHERE id=?",
            (uid,)
        ).fetchone()

        if row is None:
            _db.rollback()
            return 0

        used = row["earn_hearts"] if row["earn_day"] == today else 0
        granted = min(hearts, max(0, int(get_setting("daily_earn_cap")) - used))

        _db.execute(
            """
            UPDATE users
            SET hearts=hearts+?, xp=xp+?, spins=spins+?, picked=picked+?,
                earn_day=?, earn_hearts=?
            WHERE id=?
            """,
            (granted, xp, spins, picked, today, used + granted, uid),
        )

        _db.commit()
        return granted

    except Exception:
        _db.rollback()
        raise


def top_users(limit: int = 20) -> list:
    """Reytingdagi foydalanuvchilarni xavfsiz qaytaradi."""

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit <= 0
    ):
        limit = 20

    limit = min(limit, 100)

    rows = _db.execute(
        "SELECT id, name, photo, hearts, xp FROM users ORDER BY hearts DESC, xp DESC, id LIMIT ?",
        (limit,),
    ).fetchall()

    return [
        {
            "id": r["id"],
            "name": r["name"],
            "photo": r["photo"],
            "hearts": r["hearts"],
            "level": level_of(r["xp"]),
        }
        for r in rows
    ]


def rank_of(uid: int) -> int:
    """Foydalanuvchining reytingdagi o'rnini qaytaradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return 0

    me = _db.execute(
        "SELECT hearts, xp FROM users WHERE id=?",
        (uid,)
    ).fetchone()

    if me is None:
        return 0

    return _db.execute(
        """
        SELECT COUNT(*) + 1
        FROM users
        WHERE hearts > ? OR (hearts = ? AND xp > ?)
        """,
        (me["hearts"], me["hearts"], me["xp"]),
    ).fetchone()[0]

def wheel_left(uid: int) -> int:
    """Baraban qayta aylantirilguncha qolgan soniyalar (0 = tayyor)."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return 0

    row = _db.execute(
        "SELECT last_wheel FROM users WHERE id=?",
        (uid,)
    ).fetchone()

    if row is None or row["last_wheel"] is None:
        return 0

    return max(
        0,
        int(row["last_wheel"] + wheel_cooldown() - time.time())
    )


def spin_wheel(uid: int):
    """Natijani atomik tanlaydi va bazaga saqlaydi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return None

    try:
        _db.execute("BEGIN IMMEDIATE")

        row = _db.execute(
            "SELECT last_wheel FROM users WHERE id=?",
            (uid,)
        ).fetchone()

        if row is None:
            _db.rollback()
            return None

        now = int(time.time())
        last = row["last_wheel"]

        if last is not None and now - last < wheel_cooldown():
            _db.rollback()
            return None

        idx = random.choices(
            range(len(WHEEL_PRIZES)),
            weights=WHEEL_WEIGHTS
        )[0]

        prize = WHEEL_PRIZES[idx]

        _db.execute(
            "UPDATE users SET hearts=hearts+?, last_wheel=? WHERE id=?",
            (prize, now, uid)
        )

        _db.commit()
        return idx, prize

    except Exception:
        _db.rollback()
        raise


def profile(uid: int) -> dict:
    """Profil ma'lumotlarini xavfsiz qaytaradi."""

    empty = {
        "name": "?",
        "photo": "",
        "hearts": 0,
        "xp": 0,
        "spins": 0,
        "picked": 0,
        "level": 1,
        "rank": 0
    }

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return empty.copy()

    row = _db.execute(
        "SELECT name, photo, hearts, xp, spins, picked FROM users WHERE id=?",
        (uid,)
    ).fetchone()

    if row is None:
        return empty.copy()

    out = dict(row)
    out["level"] = level_of(out["xp"])
    out["rank"] = rank_of(uid)

    return out


# ====================== SOZLAMALAR ======================
_settings = dict(SETTING_DEFAULTS)

for _r in _db.execute("SELECT key, value FROM settings"):
    key = _r["key"]

    if key not in SETTING_DEFAULTS:
        continue

    default = SETTING_DEFAULTS[key]

    try:
        if isinstance(default, int):
            value = int(_r["value"])

            if key in ("chat_enabled", "maintenance"):
                value = 1 if value else 0
            elif key == "wheel_hours":
                value = max(1, min(value, 720))
            else:
                value = max(0, min(value, 100000))
        else:
            value = str(_r["value"])[:200]

    except (ValueError, TypeError, OverflowError):
        value = default

    _settings[key] = value

def get_setting(key: str):
    return _settings[key]


def all_settings() -> dict:
    return dict(_settings)


def set_setting(key: str, value):
    """Qiymatni tekshirib, xavfsiz saqlaydi."""

    if key not in SETTING_DEFAULTS:
        raise ValueError("Noma'lum sozlama")

    default = SETTING_DEFAULTS[key]

    if isinstance(default, int):
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise ValueError("Sozlama qiymati noto'g'ri")

        try:
            if isinstance(value, str):
                value = value.strip()
                if not value or not value.lstrip("+-").isdigit():
                    raise ValueError
            value = int(value)
        except (ValueError, TypeError):
            raise ValueError("Butun son talab qilinadi")

        if key in ("chat_enabled", "maintenance"):
            value = 1 if value else 0

        elif key == "wheel_hours":
            value = max(1, min(value, 24 * 30))

        else:
            value = max(0, min(value, 100000))

    else:
        value = str(value)[:200]

    try:
        _db.execute("BEGIN IMMEDIATE")

        _db.execute(
            """
            INSERT INTO settings(key, value)
            VALUES(?, ?)
            ON CONFLICT(key)
            DO UPDATE SET value=excluded.value
            """,
            (key, str(value))
        )

        _db.commit()

    except Exception:
        _db.rollback()
        raise

    _settings[key] = value
    return value


def wheel_cooldown() -> int:
    return int(get_setting("wheel_hours")) * 3600


def role_of(uid: int):
    """Foydalanuvchining rolini aniqlaydi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return None

    if uid in OWNER_IDS:
        return "owner"

    row = _db.execute(
        "SELECT role FROM admins WHERE id=?",
        (uid,)
    ).fetchone()

    if row is None:
        return None

    role = row["role"]

    if role in ("admin", "chief"):
        return role

    return None


def economy_action_allowed(role: str) -> bool:
    """Yurak va XP balansini faqat EGA boshqarishi mumkin."""
    return role == "owner"


def add_admin(uid: int, by: int) -> bool:
    """Faqat OWNER yangi oddiy admin tayinlaydi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Admin ID noto'g'ri")

    if isinstance(by, bool) or not isinstance(by, int) or by <= 0:
        raise ValueError("Tayinlovchi ID noto'g'ri")

    if role_of(by) not in ("owner", "chief"):
        raise PermissionError("Sizda admin tayinlash huquqi yo'q")
        
    if uid == by:
        raise ValueError("O'zingizni admin qila olmaysiz")

    cur = _db.execute(
        """
        INSERT OR IGNORE INTO admins(id, added_by, added_at, role)
        VALUES(?,?,?,'admin')
        """,
        (uid, by, int(time.time()))
    )

    _db.commit()
    return cur.rowcount == 1


def set_chief_admin(uid: int, by: int) -> bool:
    """Faqat OWNER oddiy adminni CHIEF darajasiga ko'taradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Admin ID noto'g'ri")

    if isinstance(by, bool) or not isinstance(by, int) or by <= 0:
        raise ValueError("Tayinlovchi ID noto'g'ri")

    if role_of(by) != "owner":
        raise PermissionError("Faqat OWNER bosh admin tayinlay oladi")

    cur = _db.execute(
        """
        UPDATE admins
        SET role='chief'
        WHERE id=? AND role='admin'
        """,
        (uid,)
    )

    _db.commit()
    return cur.rowcount == 1


def remove_admin(uid: int, by: int) -> bool:
    """OWNER barcha adminlarni, CHIEF esa faqat oddiy adminni o'chiradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Admin ID noto'g'ri")

    if isinstance(by, bool) or not isinstance(by, int) or by <= 0:
        raise ValueError("O'chiruvchi ID noto'g'ri")

    actor_role = role_of(by)
    target_role = role_of(uid)

    if actor_role == "owner":
        if target_role == "owner":
            raise PermissionError("OWNER huquqini o'chirib bo'lmaydi")

    elif actor_role == "chief":
        if target_role != "admin":
            raise PermissionError("CHIEF faqat oddiy adminni o'chira oladi")

    else:
        raise PermissionError("Sizda admin o'chirish huquqi yo'q")

    cur = _db.execute(
        "DELETE FROM admins WHERE id=?",
        (uid,)
    )

    _db.commit()
    return cur.rowcount == 1


def list_admins():
    """Barcha adminlarni rollari bilan qaytaradi."""

    rows = _db.execute(
        """
        SELECT id, added_by, added_at, role
        FROM admins
        ORDER BY
            CASE role
                WHEN 'chief' THEN 0
                WHEN 'admin' THEN 1
                ELSE 2
            END,
            added_at ASC
        """
    ).fetchall()

    return [
        {
            "id": row["id"],
            "added_by": row["added_by"],
            "added_at": row["added_at"],
            "role": row["role"]
        }
        for row in rows
    ]
# ====================== FOYDALANUVCHILAR (admin uchun) ======================
def user_exists(uid: int) -> bool:
    """Foydalanuvchi mavjudligini xavfsiz tekshiradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return False

    return (
        _db.execute(
            "SELECT 1 FROM users WHERE id=?",
            (uid,)
        ).fetchone() is not None
    )


def find_users(q: str, limit: int = 20) -> list:
    """Foydalanuvchilarni xavfsiz qidiradi."""

    if not isinstance(q, str):
        q = ""

    q = q.strip()[:40]

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit <= 0
    ):
        limit = 20

    limit = min(limit, 100)

    if not q:
        rows = _db.execute(
            "SELECT * FROM users ORDER BY last_seen DESC LIMIT ?",
            (limit,)
        ).fetchall()

    elif q.isdigit():
        rows = _db.execute(
            """
            SELECT * FROM users
            WHERE CAST(id AS TEXT) LIKE ?
            ORDER BY (CAST(id AS TEXT) = ?) DESC, last_seen DESC
            LIMIT ?
            """,
            (q + "%", q, limit)
        ).fetchall()

    else:
        rows = _db.execute(
            "SELECT * FROM users WHERE name LIKE ? ORDER BY last_seen DESC LIMIT ?",
            ("%" + q + "%", limit)
        ).fetchall()

    return [_brief(r) for r in rows]


def _brief(r) -> dict:
    return {"id": r["id"], "name": r["name"], "hearts": r["hearts"], "level": level_of(r["xp"]),
            "banned": bool(r["banned"]), "muted": r["muted_until"] > time.time()}


def user_detail(uid: int):
    """Foydalanuvchi ma'lumotlarini xavfsiz qaytaradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return None

    r = _db.execute(
        "SELECT * FROM users WHERE id=?",
        (uid,)
    ).fetchone()

    if r is None:
        return None

    d = dict(r)
    d["level"] = level_of(d["xp"])
    d["muted_left"] = max(0, int(d["muted_until"] - time.time()))
    d["wheel_left"] = wheel_left(uid)
    d["rank"] = rank_of(uid)

    return d


def adjust_hearts(uid: int, delta: int) -> None:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    if isinstance(delta, bool) or not isinstance(delta, int):
        raise ValueError("Yurak miqdori butun son bo'lishi kerak")

    _db.execute(
        "UPDATE users SET hearts = MAX(0, hearts + ?) WHERE id=?",
        (delta, uid)
    )
    _db.commit()

def set_field(uid: int, field: str, value: int) -> None:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    if field not in ("hearts", "xp"):
        raise ValueError("Noto'g'ri maydon")

    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Qiymat butun son bo'lishi kerak")

    _db.execute(
        f"UPDATE users SET {field} = ? WHERE id=?",
        (max(0, value), uid)
    )
    _db.commit()


def reset_wheel(uid: int) -> bool:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    cur = _db.execute(
        "UPDATE users SET last_wheel = 0 WHERE id=?",
        (uid,)
    )
    _db.commit()

    return cur.rowcount == 1


def set_ban(uid: int, banned: bool, reason: str = "") -> bool:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    if not isinstance(banned, bool):
        raise ValueError("Ban qiymati True yoki False bo'lishi kerak")

    if not isinstance(reason, str):
        raise ValueError("Ban sababi matn bo'lishi kerak")

    reason = reason.strip()[:100] if banned else ""

    cur = _db.execute(
        "UPDATE users SET banned=?, ban_reason=? WHERE id=?",
        (int(banned), reason, uid)
    )

    _db.commit()
    return cur.rowcount == 1

def is_banned(uid: int):
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return False, ""

    r = _db.execute(
        "SELECT banned, ban_reason FROM users WHERE id=?",
        (uid,)
    ).fetchone()

    return (bool(r["banned"]), r["ban_reason"]) if r else (False, "")


def set_mute(uid: int, minutes: int) -> None:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    if isinstance(minutes, bool) or not isinstance(minutes, int):
        raise ValueError("Mute muddati butun son bo'lishi kerak")

    if minutes < 0:
        raise ValueError("Mute muddati manfiy bo'lishi mumkin emas")

    until = int(time.time()) + minutes * 60 if minutes > 0 else 0

    _db.execute(
        "UPDATE users SET muted_until=? WHERE id=?",
        (until, uid)
    )
    _db.commit()

def muted_left(uid: int) -> int:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return 0

    r = _db.execute(
        "SELECT muted_until FROM users WHERE id=?",
        (uid,)
    ).fetchone()

    return max(0, int(r["muted_until"] - time.time())) if r else 0

def delete_user(uid: int) -> None:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    try:
        _db.execute("BEGIN IMMEDIATE")

        _db.execute("DELETE FROM user_frames WHERE uid=?", (uid,))
        _db.execute("DELETE FROM reports WHERE reporter=? OR target=?", (uid, uid))
        _db.execute("DELETE FROM admins WHERE id=?", (uid,))
        _db.execute("DELETE FROM users WHERE id=?", (uid,))

        _db.commit()

    except Exception:
        _db.rollback()
        raise

def give_all(hearts: int) -> int:
    if (
        isinstance(hearts, bool)
        or not isinstance(hearts, int)
        or hearts < 0
    ):
        raise ValueError("Yurak miqdori noto'g'ri")

    if hearts == 0:
        return 0

    try:
        _db.execute("BEGIN IMMEDIATE")

        cur = _db.execute(
            "UPDATE users SET hearts = hearts + ? WHERE banned = 0",
            (hearts,)
        )

        _db.commit()
        return cur.rowcount

    except Exception:
        _db.rollback()
        raise


def all_user_ids() -> list:
    return [r["id"] for r in _db.execute("SELECT id FROM users WHERE banned = 0")]


def stats() -> dict:
    now = int(time.time())
    one = lambda sql, *a: _db.execute(sql, a).fetchone()[0] or 0
    return {
        "users": one("SELECT COUNT(*) FROM users"),
        "new_today": one("SELECT COUNT(*) FROM users WHERE created >= ?", now - now % 86400),
        "active_24h": one("SELECT COUNT(*) FROM users WHERE last_seen >= ?", now - 86400),
        "hearts": one("SELECT SUM(hearts) FROM users"),
        "spins": one("SELECT SUM(spins) FROM users"),
        "banned": one("SELECT COUNT(*) FROM users WHERE banned = 1"),
        "admins": len(list_admins()),
    }


# ====================== JURNAL ======================
def log_action(admin: int, action: str, target=None, detail: str = "") -> None:
    """Admin harakatini xavfsiz jurnalga yozadi."""

    if isinstance(admin, bool) or not isinstance(admin, int) or admin <= 0:
        raise ValueError("Admin ID noto'g'ri")

    if not isinstance(action, str) or not action.strip():
        raise ValueError("Harakat nomi noto'g'ri")

    if target is not None:
        if isinstance(target, bool) or not isinstance(target, int) or target <= 0:
            raise ValueError("Maqsad ID noto'g'ri")

    if not isinstance(detail, str):
        raise ValueError("Tafsilot noto'g'ri")

    _db.execute(
        """
        INSERT INTO admin_log(ts, admin, action, target, detail)
        VALUES(?,?,?,?,?)
        """,
        (int(time.time()), admin, action.strip()[:100], target, detail[:200])
    )
    _db.commit()


def get_log(limit: int = 50) -> list:
    """Admin jurnalini xavfsiz qaytaradi."""

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or limit <= 0
    ):
        limit = 50

    limit = min(limit, 100)

    rows = _db.execute(
        """
        SELECT l.ts, l.admin, COALESCE(u.name, '') AS aname,
               l.action, l.target, l.detail
        FROM admin_log l
        LEFT JOIN users u ON u.id = l.admin
        ORDER BY l.id DESC
        LIMIT ?
        """,
        (limit,)
    ).fetchall()

    return [dict(r) for r in rows]


# ---------- shikoyatlar va sovg'alar ----------
_db.execute("""CREATE TABLE IF NOT EXISTS reports(
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, reporter INTEGER NOT NULL,
    target INTEGER NOT NULL, reason TEXT NOT NULL, closed INTEGER NOT NULL DEFAULT 0)""")
_db.commit()


def spend_hearts(uid: int, n: int) -> bool:
    """Yurak yetarli bo'lsagina xavfsiz ayiradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return False

    if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
        return False

    cur = _db.execute(
        "UPDATE users SET hearts = hearts - ? WHERE id = ? AND hearts >= ?",
        (n, uid, n)
    )
    _db.commit()

    return cur.rowcount == 1


def add_report(reporter: int, target: int, reason: str) -> bool:
    """Bir foydalanuvchi bir kishiga 24 soatda 1 marta shikoyat qila oladi."""

    for uid in (reporter, target):
        if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
            raise ValueError("Foydalanuvchi ID noto'g'ri")

    if reporter == target:
        return False

    if not isinstance(reason, str):
        raise ValueError("Shikoyat sababi matn bo'lishi kerak")

    reason = reason.strip()[:500]

    if not reason:
        return False

    now = int(time.time())

    try:
        _db.execute("BEGIN IMMEDIATE")

        users = _db.execute(
            "SELECT id FROM users WHERE id IN (?, ?)",
            (reporter, target)
        ).fetchall()

        if len(users) != 2:
            _db.rollback()
            return False

        dup = _db.execute(
            "SELECT 1 FROM reports WHERE reporter=? AND target=? AND ts > ?",
            (reporter, target, now - 86400)
        ).fetchone()

        if dup:
            _db.rollback()
            return False

        _db.execute(
            "INSERT INTO reports(ts, reporter, target, reason) VALUES(?,?,?,?)",
            (now, reporter, target, reason)
        )

        _db.commit()
        return True

    except Exception:
        _db.rollback()
        raise

def list_reports(limit: int = 50) -> list:
    if isinstance(limit, bool) or not isinstance(limit, int):
        raise ValueError("Limit butun son bo'lishi kerak")

    limit = max(1, min(limit, 100))

    rows = _db.execute(
        """
        SELECT r.id, r.ts, r.reporter, r.target, r.reason,
               ur.name AS rname, ut.name AS tname,
               (
                   SELECT COUNT(*)
                   FROM reports x
                   WHERE x.target = r.target AND x.closed = 0
               ) AS cnt
        FROM reports r
        LEFT JOIN users ur ON ur.id = r.reporter
        LEFT JOIN users ut ON ut.id = r.target
        WHERE r.closed = 0
        ORDER BY r.id DESC
        LIMIT ?
        """,
        (limit,)
    ).fetchall()

    return [dict(r) for r in rows]



def close_reports_for(target: int) -> int:
    if isinstance(target, bool) or not isinstance(target, int) or target <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    cur = _db.execute(
        "UPDATE reports SET closed = 1 WHERE target = ? AND closed = 0",
        (target,)
    )
    _db.commit()

    return cur.rowcount

# ---------- ramkalar do'koni ----------
FRAMES = {"rose": 80, "gold": 100, "ice": 120, "neon": 150, "fire": 200, "royal": 300, "rainbow": 400}   # narx (yurak); xizmatda ham shu
if "frame" not in [r[1] for r in _db.execute("PRAGMA table_info(users)")]:
    _db.execute("ALTER TABLE users ADD COLUMN frame TEXT NOT NULL DEFAULT ''")
_db.execute("""CREATE TABLE IF NOT EXISTS user_frames(
    uid INTEGER NOT NULL, frame TEXT NOT NULL, ts INTEGER NOT NULL, PRIMARY KEY(uid, frame))""")
_db.commit()


def owned_frames(uid: int) -> list:
    """Foydalanuvchining ramkalarini xavfsiz qaytaradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return []

    rows = _db.execute(
        "SELECT frame FROM user_frames WHERE uid=? ORDER BY ts",
        (uid,)
    ).fetchall()

    return [r["frame"] for r in rows]

def get_frame(uid: int) -> str:
    """Foydalanuvchining tanlangan ramkasini xavfsiz qaytaradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return ""

    row = _db.execute(
        "SELECT frame FROM users WHERE id=?",
        (uid,)
    ).fetchone()

    return row["frame"] if row else ""

def buy_frame(uid: int, frame: str):
    """Ramkani yurak evaziga atomik sotib oladi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return "Foydalanuvchi ID noto'g'ri"

    if not isinstance(frame, str):
        return "Ramka nomi noto'g'ri"

    price = FRAMES.get(frame)

    if price is None:
        return "Bunday ramka yo'q"

    try:
        _db.execute("BEGIN IMMEDIATE")

        owned = _db.execute(
            "SELECT 1 FROM user_frames WHERE uid=? AND frame=?",
            (uid, frame)
        ).fetchone()

        if owned:
            _db.rollback()
            return "Bu ramka sizda bor"

        cur = _db.execute(
            "UPDATE users SET hearts=hearts-? WHERE id=? AND hearts>=?",
            (price, uid, price)
        )

        if cur.rowcount != 1:
            _db.rollback()
            return "Yurak yetarli emas (%d kerak)" % price

        _db.execute(
            "INSERT INTO user_frames(uid, frame, ts) VALUES(?,?,?)",
            (uid, frame, int(time.time()))
        )

        _db.commit()
        return None

    except Exception:
        _db.rollback()
        raise

def set_frame(uid: int, frame: str) -> bool:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return False

    if not isinstance(frame, str):
        return False

    if frame != "" and frame not in owned_frames(uid):
        return False

    cur = _db.execute(
        "UPDATE users SET frame=? WHERE id=?",
        (frame, uid)
    )
    _db.commit()

    return cur.rowcount == 1
