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
    "staff_daily_hearts": 100,
    "staff_daily_xp": 100,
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
_db.execute("""CREATE TABLE IF NOT EXISTS staff_awards(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    staff_id INTEGER NOT NULL,
    target_id INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('hearts','xp')),
    amount INTEGER NOT NULL CHECK(amount > 0),
    reason TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('applied','pending','approved','rejected')),
    reviewed_by INTEGER,
    reviewed_at INTEGER
)""")
_db.execute("""CREATE TABLE IF NOT EXISTS admin_requests(id INTEGER PRIMARY KEY AUTOINCREMENT,ts INTEGER NOT NULL,requester INTEGER NOT NULL,target INTEGER NOT NULL,action TEXT NOT NULL CHECK(action IN ('add','remove')),reason TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','approved','rejected')),reviewed_by INTEGER,reviewed_at INTEGER)""")
_db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_admin_request_pending ON admin_requests(target) WHERE status='pending'")
_db.execute("CREATE INDEX IF NOT EXISTS idx_staff_awards_day ON staff_awards(staff_id, ts, kind, status)")
_db.execute("CREATE INDEX IF NOT EXISTS idx_staff_awards_status ON staff_awards(status, ts)")

_db.execute("""CREATE TABLE IF NOT EXISTS economy_transactions(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    uid INTEGER NOT NULL,
    actor_id INTEGER,
    source TEXT NOT NULL,
    hearts_delta INTEGER NOT NULL DEFAULT 0,
    xp_delta INTEGER NOT NULL DEFAULT 0,
    hearts_after INTEGER NOT NULL,
    xp_after INTEGER NOT NULL,
    reference_type TEXT NOT NULL DEFAULT '',
    reference_id TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT ''
)""")
_db.execute("CREATE INDEX IF NOT EXISTS idx_economy_uid_ts ON economy_transactions(uid, ts DESC, id DESC)")
_db.execute("CREATE INDEX IF NOT EXISTS idx_economy_source_ts ON economy_transactions(source, ts DESC, id DESC)")
_db.execute("""CREATE TABLE IF NOT EXISTS economy_system_events(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts INTEGER NOT NULL,
    source TEXT NOT NULL,
    hearts_amount INTEGER NOT NULL CHECK(hearts_amount > 0),
    reference_type TEXT NOT NULL DEFAULT '',
    reference_id TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT ''
)""")
_db.execute("CREATE INDEX IF NOT EXISTS idx_economy_system_source_ts ON economy_system_events(source, ts DESC, id DESC)")

_db.execute("CREATE INDEX IF NOT EXISTS idx_users_rank ON users(hearts DESC, xp DESC)")
_db.execute("""CREATE TABLE IF NOT EXISTS owner_login_tokens(
    token_hash TEXT PRIMARY KEY,
    owner_id INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
)""")
_db.execute("""CREATE TABLE IF NOT EXISTS owner_sessions(
    session_hash TEXT PRIMARY KEY,
    owner_id INTEGER NOT NULL,
    expires_at INTEGER NOT NULL
)""")
_db.execute("CREATE INDEX IF NOT EXISTS idx_owner_login_expiry ON owner_login_tokens(expires_at)")
_db.execute("CREATE INDEX IF NOT EXISTS idx_owner_session_expiry ON owner_sessions(expires_at)")
_db.commit()


def create_owner_login_token(token_hash: str, owner_id: int, expires_at: int):
    if not isinstance(token_hash, str) or len(token_hash) != 64 or owner_id not in OWNER_IDS:
        raise ValueError("EGA kirish tokeni noto'g'ri")
    _db.execute("DELETE FROM owner_login_tokens WHERE expires_at<=?", (int(time.time()),))
    _db.execute(
        "INSERT OR REPLACE INTO owner_login_tokens(token_hash,owner_id,expires_at) VALUES(?,?,?)",
        (token_hash, owner_id, int(expires_at)),
    )
    _db.commit()


def consume_owner_login_token(token_hash: str):
    if not isinstance(token_hash, str) or len(token_hash) != 64:
        return None
    now = int(time.time())
    try:
        _db.execute("BEGIN IMMEDIATE")
        row = _db.execute(
            "SELECT owner_id,expires_at FROM owner_login_tokens WHERE token_hash=?",
            (token_hash,),
        ).fetchone()
        _db.execute("DELETE FROM owner_login_tokens WHERE token_hash=?", (token_hash,))
        if row is None or row["expires_at"] <= now or row["owner_id"] not in OWNER_IDS:
            _db.commit()
            return None
        _db.commit()
        return int(row["owner_id"])
    except Exception:
        _db.rollback()
        raise


def create_owner_session(session_hash: str, owner_id: int, expires_at: int):
    if not isinstance(session_hash, str) or len(session_hash) != 64 or owner_id not in OWNER_IDS:
        raise ValueError("EGA sessiyasi noto'g'ri")
    now = int(time.time())
    _db.execute("DELETE FROM owner_sessions WHERE expires_at<=?", (now,))
    _db.execute(
        "INSERT OR REPLACE INTO owner_sessions(session_hash,owner_id,expires_at) VALUES(?,?,?)",
        (session_hash, owner_id, int(expires_at)),
    )
    _db.commit()


def owner_session_owner(session_hash: str):
    if not isinstance(session_hash, str) or len(session_hash) != 64:
        return None
    row = _db.execute(
        "SELECT owner_id,expires_at FROM owner_sessions WHERE session_hash=?",
        (session_hash,),
    ).fetchone()
    if row is None:
        return None
    if row["expires_at"] <= int(time.time()) or row["owner_id"] not in OWNER_IDS:
        _db.execute("DELETE FROM owner_sessions WHERE session_hash=?", (session_hash,))
        _db.commit()
        return None
    return int(row["owner_id"])


def revoke_owner_session(session_hash: str):
    if isinstance(session_hash, str) and len(session_hash) == 64:
        _db.execute("DELETE FROM owner_sessions WHERE session_hash=?", (session_hash,))
        _db.commit()


def cleanup_owner_auth():
    now = int(time.time())
    _db.execute("DELETE FROM owner_login_tokens WHERE expires_at<=?", (now,))
    _db.execute("DELETE FROM owner_sessions WHERE expires_at<=?", (now,))
    _db.commit()


def level_of(xp: int) -> int:
    """Darajani XP qiymati asosida hisoblaydi."""

    if isinstance(xp, bool) or not isinstance(xp, int):
        raise ValueError("XP qiymati butun son bo'lishi kerak")

    return 1 + int((max(xp, 0) / 10) ** 0.5)

def touch_user(uid: int, name: str, photo: str, manual_daily: bool = False, update_profile: bool = True) -> int:
    """Foydalanuvchini yaratadi/bonus beradi; update_profile=False eskirgan initData profilini yozmaydi."""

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
            if bonus:
                record_economy(uid, "welcome_bonus", hearts_delta=bonus, note="Yangi foydalanuvchi bonusi")

        else:
            bonus = (
                get_setting("daily_hearts")
                if not manual_daily and row["last_bonus"] != today
                else 0
            )

            # Eski WebApp initData qayta ulanishda eskirgan bo'lishi mumkin.
            # Profilni yangilash alohida, Telegram Bot API tasdig'i bilan bajariladi.
            if update_profile:
                _db.execute(
                    """
                    UPDATE users SET name=?, photo=COALESCE(NULLIF(?, ''), photo)
                    WHERE id=? AND (name IS NOT ? OR (? <> '' AND photo IS NOT ?))
                    """,
                    (name, photo, uid, name, photo, photo)
                )
            _db.execute(
                """
                UPDATE users SET hearts=hearts+?, last_seen=?, last_bonus=?
                WHERE id=?
                """,
                (bonus, now, row["last_bonus"] if manual_daily else today, uid)
            )
            if bonus:
                record_economy(uid, "daily_bonus", hearts_delta=bonus, note="Kunlik kirish bonusi")

        _db.commit()
        return bonus

    except Exception:
        _db.rollback()
        raise


def update_telegram_profile(uid: int, name=None, photo=None) -> bool:
    """Telegram Bot API'dan olingan profil ma'lumotlarini atomik yangilaydi.

    None — maydonni o'zgartirmaslik; bo'sh photo — avatar olib tashlanganini bildiradi.
    """
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")

    fields = []
    values = []
    if name is not None:
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Foydalanuvchi nomi noto'g'ri")
        fields.append("name=?")
        values.append(name.strip()[:100])
    if photo is not None:
        if not isinstance(photo, str):
            raise ValueError("Rasm ma'lumoti noto'g'ri")
        fields.append("photo=?")
        values.append(photo[:500])
    if not fields:
        return False

    try:
        _db.execute("BEGIN IMMEDIATE")
        cur = _db.execute(
            "UPDATE users SET " + ", ".join(fields) + " WHERE id=?",
            (*values, uid),
        )
        _db.commit()
        return cur.rowcount > 0
    except Exception:
        _db.rollback()
        raise


def daily_bonus_status(uid: int) -> dict:
    """UTC kunlik bonus holati; balansni o'zgartirmaydi."""
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")
    today = time.strftime("%Y-%m-%d", time.gmtime())
    row = _db.execute("SELECT last_bonus FROM users WHERE id=?", (uid,)).fetchone()
    if row is None:
        raise ValueError("Foydalanuvchi topilmadi")
    amount = max(0, int(get_setting("daily_hearts")))
    return {"available": row["last_bonus"] != today and amount > 0, "amount": amount}


def claim_daily_bonus(uid: int) -> dict:
    """Bonusni bir marta atomik olish; takroriy so'rov balansni o'zgartirmaydi."""
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")
    today = time.strftime("%Y-%m-%d", time.gmtime())
    try:
        _db.execute("BEGIN IMMEDIATE")
        row = _db.execute("SELECT last_bonus FROM users WHERE id=?", (uid,)).fetchone()
        if row is None:
            raise ValueError("Foydalanuvchi topilmadi")
        amount = max(0, int(get_setting("daily_hearts")))
        if row["last_bonus"] == today or amount == 0:
            _db.commit()
            return {"ok": False, "amount": 0}
        _db.execute("UPDATE users SET hearts=hearts+?, last_bonus=? WHERE id=?", (amount, today, uid))
        record_economy(uid, "daily_bonus", hearts_delta=amount, note="Kunlik kirish bonusi")
        _db.commit()
        return {"ok": True, "amount": amount}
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
        if granted or xp:
            record_economy(uid, "game_reward", hearts_delta=granted, xp_delta=xp,
                           note="O'yin natijasi")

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
        record_economy(uid, "wheel_reward", hearts_delta=prize, note="Omadli baraban")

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


def admin_set_setting(actor_id: int, key: str, value):
    """Qiymatni tekshirib, xavfsiz saqlaydi."""
    if isinstance(actor_id, bool) or not isinstance(actor_id, int) or actor_id <= 0:
        raise ValueError("Admin ID noto'g'ri")
    if not isinstance(key, str):
        raise ValueError("Noma'lum sozlama")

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
        if role_of(actor_id) != "owner":
            raise PermissionError("Sozlamalar faqat EGA uchun")

        _db.execute(
            """
            INSERT INTO settings(key, value)
            VALUES(?, ?)
            ON CONFLICT(key)
            DO UPDATE SET value=excluded.value
            """,
            (key, str(value))
        )

        _insert_admin_log(actor_id, "settings_set", None, f"{key}={value}")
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
    """Admin tayinlash va audit yozuvini bitta tranzaksiyada bajaradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Admin ID noto'g'ri")
    if isinstance(by, bool) or not isinstance(by, int) or by <= 0:
        raise ValueError("Tayinlovchi ID noto'g'ri")
    if uid in OWNER_IDS:
        raise ValueError("Bu ID allaqachon ega")
    if uid == by:
        raise ValueError("O'zingizni admin qila olmaysiz")

    try:
        _db.execute("BEGIN IMMEDIATE")
        actor_role = role_of(by)
        if actor_role != "owner":
            raise PermissionError("Sizda admin tayinlash huquqi yo'q")
        if not user_exists(uid):
            raise ValueError("Admin nomzodi avval botda ro'yxatdan o'tgan bo'lishi kerak")

        cur = _db.execute(
            """
            INSERT OR IGNORE INTO admins(id, added_by, added_at, role)
            VALUES(?,?,?,'admin')
            """,
            (uid, by, int(time.time()))
        )
        if cur.rowcount == 1:
            _insert_admin_log(by, "admin_add", uid, "Oddiy admin tayinlandi")
        _db.commit()
        return cur.rowcount == 1
    except Exception:
        _db.rollback()
        raise


def set_chief_admin(uid: int, by: int) -> bool:
    """Faqat OWNER oddiy adminni CHIEF darajasiga ko'taradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Admin ID noto'g'ri")

    if isinstance(by, bool) or not isinstance(by, int) or by <= 0:
        raise ValueError("Tayinlovchi ID noto'g'ri")

    if uid in OWNER_IDS:
        raise ValueError("Bu ID allaqachon ega")
    try:
        _db.execute("BEGIN IMMEDIATE")
        if role_of(by) != "owner":
            raise PermissionError("Faqat OWNER bosh admin tayinlay oladi")
        if not user_exists(uid):
            raise ValueError("Bosh admin nomzodi avval botda ro'yxatdan o'tgan bo'lishi kerak")
        cur = _db.execute(
            "UPDATE admins SET role='chief' WHERE id=? AND role='admin'",
            (uid,)
        )
        if cur.rowcount == 1:
            _insert_admin_log(by, "admin_chief", uid, "Bosh admin tayinlandi")
        _db.commit()
        return cur.rowcount == 1
    except Exception:
        _db.rollback()
        raise


def remove_admin(uid: int, by: int) -> bool:
    """Faqat OWNER adminlarni o'chiradi."""

    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Admin ID noto'g'ri")

    if isinstance(by, bool) or not isinstance(by, int) or by <= 0:
        raise ValueError("O'chiruvchi ID noto'g'ri")

    try:
        _db.execute("BEGIN IMMEDIATE")
        actor_role = role_of(by)
        target_role = role_of(uid)
        if actor_role == "owner":
            if target_role == "owner":
                raise PermissionError("OWNER huquqini o'chirib bo'lmaydi")

        else:
            raise PermissionError("Sizda admin o'chirish huquqi yo'q")

        cur = _db.execute("DELETE FROM admins WHERE id=?", (uid,))
        if cur.rowcount == 1:
            _insert_admin_log(by, "admin_del", uid, f"Admin huquqi olib tashlandi ({target_role})")
        _db.commit()
        return cur.rowcount == 1
    except Exception:
        _db.rollback()
        raise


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



def owner_list_users(q: str = "", limit: int = 25, offset: int = 0) -> dict:
    """EGA uchun sahifalangan o'yinchilar ro'yxati."""
    if not isinstance(q, str):
        q = ""
    q = q.strip()[:40]
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("Limit noto'g'ri")
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
        raise ValueError("Sahifa noto'g'ri")
    where, args = "", []
    if q.isdigit():
        where, args = " WHERE CAST(id AS TEXT) LIKE ?", [q + "%"]
        order, order_args = "(CAST(id AS TEXT) = ?) DESC, last_seen DESC, id DESC", [q]
    elif q:
        where, args = " WHERE name LIKE ?", ["%" + q + "%"]
        order, order_args = "last_seen DESC, id DESC", []
    else:
        order, order_args = "last_seen DESC, id DESC", []
    total = _db.execute("SELECT COUNT(*) FROM users" + where, args).fetchone()[0]
    rows = _db.execute("SELECT * FROM users" + where + " ORDER BY " + order + " LIMIT ? OFFSET ?", args + order_args + [limit, offset]).fetchall()
    return {"users": [_brief(row) for row in rows], "total": total, "offset": offset, "limit": limit}


def record_economy(uid: int, source: str, hearts_delta: int = 0, xp_delta: int = 0,
                   actor_id=None, reference_type: str = "", reference_id: str = "",
                   note: str = "") -> int:
    """Joriy SQLite tranzaksiyasi ichida balans o'zgarishini qayd etadi."""
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")
    if actor_id is not None and (isinstance(actor_id, bool) or not isinstance(actor_id, int) or actor_id <= 0):
        raise ValueError("Amal bajaruvchi ID noto'g'ri")
    if not isinstance(source, str) or not source.strip() or len(source.strip()) > 40:
        raise ValueError("Tranzaksiya manbasi noto'g'ri")
    for value, label in ((hearts_delta, "Yurak"), (xp_delta, "XP")):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(label + " o'zgarishi butun son bo'lishi kerak")
    if hearts_delta == 0 and xp_delta == 0:
        raise ValueError("Bo'sh tranzaksiya yozib bo'lmaydi")
    if not all(isinstance(v, str) for v in (reference_type, reference_id, note)):
        raise ValueError("Tranzaksiya tafsilotlari noto'g'ri")
    if not _db.in_transaction:
        raise RuntimeError("Tranzaksiya jurnali balans bilan bir SQLite tranzaksiyasida yozilishi kerak")
    row = _db.execute("SELECT hearts, xp FROM users WHERE id=?", (uid,)).fetchone()
    if row is None:
        raise ValueError("Tranzaksiya foydalanuvchisi topilmadi")
    cur = _db.execute(
        """INSERT INTO economy_transactions(
            ts, uid, actor_id, source, hearts_delta, xp_delta,
            hearts_after, xp_after, reference_type, reference_id, note
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (int(time.time()), uid, actor_id, source.strip(), hearts_delta, xp_delta,
         int(row["hearts"]), int(row["xp"]), reference_type[:40], reference_id[:80], note[:200]),
    )
    return int(cur.lastrowid)



def record_economy_system(source: str, hearts_amount: int, reference_type: str = "",
                            reference_id: str = "", note: str = "") -> int:
    """Tizim daromadi/yo'qotilishini mavjud SQLite tranzaksiyasi ichida qayd etadi."""
    if not isinstance(source, str) or not source.strip() or len(source.strip()) > 40:
        raise ValueError("Tizim hodisasi manbasi noto'g'ri")
    if isinstance(hearts_amount, bool) or not isinstance(hearts_amount, int) or hearts_amount <= 0:
        raise ValueError("Tizim yurak miqdori musbat butun son bo'lishi kerak")
    if not all(isinstance(v, str) for v in (reference_type, reference_id, note)):
        raise ValueError("Tizim hodisasi tafsilotlari noto'g'ri")
    if not _db.in_transaction:
        raise RuntimeError("Tizim iqtisodiy hodisasi asosiy tranzaksiya ichida yozilishi kerak")
    cur = _db.execute(
        """INSERT INTO economy_system_events(
            ts, source, hearts_amount, reference_type, reference_id, note
        ) VALUES(?,?,?,?,?,?)""",
        (int(time.time()), source.strip(), hearts_amount,
         reference_type[:40], reference_id[:80], note[:200]),
    )
    return int(cur.lastrowid)


def economy_system_history(actor_id: int, source=None, from_ts=None, to_ts=None,
                           limit: int = 50, offset: int = 0) -> dict:
    """Faqat EGA uchun tizim komissiya/yo'qotishlari jurnali."""
    if role_of(actor_id) != "owner":
        raise PermissionError("Tizim iqtisodiy jurnali faqat EGA uchun")
    if source is not None and (not isinstance(source, str) or len(source) > 40):
        raise ValueError("Amal turi noto'g'ri")
    for value, label in ((from_ts, "Boshlanish vaqti"), (to_ts, "Tugash vaqti")):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise ValueError(label + " noto'g'ri")
    if from_ts is not None and to_ts is not None and from_ts > to_ts:
        raise ValueError("Sana oralig'i noto'g'ri")
    if isinstance(limit, bool) or not isinstance(limit, int):
        limit = 50
    limit = max(1, min(limit, 5000))
    if isinstance(offset, bool) or not isinstance(offset, int):
        offset = 0
    offset = max(0, min(offset, 1_000_000))
    where, args = [], []
    if source:
        where.append("source=?")
        args.append(source)
    if from_ts is not None:
        where.append("ts>=?")
        args.append(from_ts)
    if to_ts is not None:
        where.append("ts<=?")
        args.append(to_ts)
    clause = " WHERE " + " AND ".join(where) if where else ""
    total, amount = _db.execute(
        "SELECT COUNT(*), COALESCE(SUM(hearts_amount),0) FROM economy_system_events" + clause, args
    ).fetchone()
    rows = _db.execute(
        "SELECT id, ts, source, hearts_amount, reference_type, reference_id, note "
        "FROM economy_system_events" + clause + " ORDER BY id DESC LIMIT ? OFFSET ?",
        args + [limit, offset],
    ).fetchall()
    return {"total": int(total), "hearts_total": int(amount), "limit": limit, "offset": offset,
            "items": [dict(r) for r in rows]}


def economy_history(actor_id: int, target_uid=None, source=None,
                    from_ts=None, to_ts=None, limit: int = 50, offset: int = 0) -> dict:
    """Faqat EGA uchun filtrlanadigan iqtisodiy jurnal va sahifalash."""
    if role_of(actor_id) != "owner":
        raise PermissionError("Iqtisodiy jurnal faqat EGA uchun")
    if target_uid is not None and (isinstance(target_uid, bool) or not isinstance(target_uid, int) or target_uid <= 0):
        raise ValueError("O'yinchi ID noto'g'ri")
    if source is not None and (not isinstance(source, str) or len(source) > 40):
        raise ValueError("Amal turi noto'g'ri")
    for value, label in ((from_ts, "Boshlanish vaqti"), (to_ts, "Tugash vaqti")):
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise ValueError(label + " noto'g'ri")
    if from_ts is not None and to_ts is not None and from_ts > to_ts:
        raise ValueError("Sana oralig'i noto'g'ri")
    if isinstance(limit, bool) or not isinstance(limit, int):
        limit = 50
    limit = max(1, min(limit, 5000))
    if isinstance(offset, bool) or not isinstance(offset, int):
        offset = 0
    offset = max(0, min(offset, 1_000_000))
    where, args = [], []
    if target_uid is not None:
        where.append("t.uid=?")
        args.append(target_uid)
    if source:
        where.append("t.source=?")
        args.append(source)
    if from_ts is not None:
        where.append("t.ts>=?")
        args.append(from_ts)
    if to_ts is not None:
        where.append("t.ts<=?")
        args.append(to_ts)
    clause = " WHERE " + " AND ".join(where) if where else ""
    total = _db.execute("SELECT COUNT(*) FROM economy_transactions t" + clause, args).fetchone()[0]
    rows = _db.execute(
        """SELECT t.id, t.ts, t.uid, COALESCE(u.name, '?') AS user_name,
                  t.actor_id, COALESCE(a.name, 'Tizim') AS actor_name, t.source,
                  t.hearts_delta, t.xp_delta, t.hearts_after, t.xp_after,
                  t.reference_type, t.reference_id, t.note
           FROM economy_transactions t
           LEFT JOIN users u ON u.id=t.uid
           LEFT JOIN users a ON a.id=t.actor_id
        """ + clause + " ORDER BY t.id DESC LIMIT ? OFFSET ?",
        args + [limit, offset],
    ).fetchall()
    return {"total": int(total), "limit": limit, "offset": offset, "items": [dict(r) for r in rows]}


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


def adjust_hearts(uid: int, delta: int, actor_id=None) -> None:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")
    if isinstance(delta, bool) or not isinstance(delta, int):
        raise ValueError("Yurak miqdori butun son bo'lishi kerak")
    try:
        _db.execute("BEGIN IMMEDIATE")
        row = _db.execute("SELECT hearts FROM users WHERE id=?", (uid,)).fetchone()
        if row is None:
            _db.rollback()
            raise ValueError("Foydalanuvchi topilmadi")
        before = int(row["hearts"])
        _db.execute("UPDATE users SET hearts=MAX(0, hearts+?) WHERE id=?", (delta, uid))
        after = int(_db.execute("SELECT hearts FROM users WHERE id=?", (uid,)).fetchone()["hearts"])
        if after != before:
            record_economy(uid, "owner_adjust_hearts", hearts_delta=after-before,
                           actor_id=actor_id, note="EGA balansni o'zgartirdi")
        _db.commit()
    except Exception:
        _db.rollback()
        raise


def admin_adjust_hearts(actor_id: int, uid: int, delta: int) -> None:
    """Admin balans o'zgarishi, iqtisodiy jurnal va auditni atomik saqlaydi."""
    for value in (actor_id, uid):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError("Foydalanuvchi ID noto'g'ri")
    if isinstance(delta, bool) or not isinstance(delta, int) or not -1_000_000 <= delta <= 1_000_000:
        raise ValueError("Yurak miqdori noto'g'ri")
    try:
        _db.execute("BEGIN IMMEDIATE")
        if role_of(actor_id) != "owner":
            raise PermissionError("Yurak boshqaruvi faqat EGA uchun")
        row = _db.execute("SELECT hearts FROM users WHERE id=?", (uid,)).fetchone()
        if row is None:
            raise ValueError("Foydalanuvchi topilmadi")
        before = int(row["hearts"])
        _db.execute("UPDATE users SET hearts=MAX(0, hearts+?) WHERE id=?", (delta, uid))
        after = int(_db.execute("SELECT hearts FROM users WHERE id=?", (uid,)).fetchone()["hearts"])
        if after != before:
            record_economy(uid, "owner_adjust_hearts", hearts_delta=after-before,
                           actor_id=actor_id, note="EGA balansni o'zgartirdi")
        _insert_admin_log(actor_id, "hearts", uid, f"{delta:+d}")
        _db.commit()
    except Exception:
        _db.rollback()
        raise


def admin_set_hearts(actor_id: int, uid: int, value: int) -> None:
    """EGA hearts qiymatini va auditni bitta tranzaksiyada saqlaydi."""
    for ident in (actor_id, uid):
        if isinstance(ident, bool) or not isinstance(ident, int) or ident <= 0:
            raise ValueError("Foydalanuvchi ID noto'g'ri")
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10_000_000:
        raise ValueError("Yurak miqdori 0–10000000 oralig'ida bo'lishi kerak")
    try:
        _db.execute("BEGIN IMMEDIATE")
        if role_of(actor_id) != "owner":
            raise PermissionError("Yurak boshqaruvi faqat EGA uchun")
        row = _db.execute("SELECT hearts FROM users WHERE id=?", (uid,)).fetchone()
        if row is None:
            raise ValueError("Foydalanuvchi topilmadi")
        delta = value - int(row["hearts"])
        _db.execute("UPDATE users SET hearts=? WHERE id=?", (value, uid))
        if delta:
            record_economy(uid, "owner_set_hearts", hearts_delta=delta,
                           actor_id=actor_id, note="EGA balans qiymatini belgiladi")
        _insert_admin_log(actor_id, "sethearts", uid, str(value))
        _db.commit()
    except Exception:
        _db.rollback()
        raise


def admin_set_xp(actor_id: int, uid: int, value: int) -> None:
    """EGA XP qiymatini va auditni bitta tranzaksiyada saqlaydi."""
    for ident in (actor_id, uid):
        if isinstance(ident, bool) or not isinstance(ident, int) or ident <= 0:
            raise ValueError("Foydalanuvchi ID noto'g'ri")
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10_000_000:
        raise ValueError("XP miqdori 0–10000000 oralig'ida bo'lishi kerak")
    try:
        _db.execute("BEGIN IMMEDIATE")
        if role_of(actor_id) != "owner":
            raise PermissionError("XP boshqaruvi faqat EGA uchun")
        row = _db.execute("SELECT xp FROM users WHERE id=?", (uid,)).fetchone()
        if row is None:
            raise ValueError("Foydalanuvchi topilmadi")
        delta = value - int(row["xp"])
        _db.execute("UPDATE users SET xp=? WHERE id=?", (value, uid))
        if delta:
            record_economy(uid, "owner_set_xp", xp_delta=delta,
                           actor_id=actor_id, note="EGA XP qiymatini belgiladi")
        _insert_admin_log(actor_id, "setxp", uid, str(value))
        _db.commit()
    except Exception:
        _db.rollback()
        raise


def set_field(uid: int, field: str, value: int, actor_id=None) -> None:
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        raise ValueError("Foydalanuvchi ID noto'g'ri")
    if field not in ("hearts", "xp"):
        raise ValueError("Noto'g'ri maydon")
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("Qiymat butun son bo'lishi kerak")
    try:
        _db.execute("BEGIN IMMEDIATE")
        row = _db.execute(f"SELECT {field} FROM users WHERE id=?", (uid,)).fetchone()
        if row is None:
            _db.rollback()
            raise ValueError("Foydalanuvchi topilmadi")
        before = int(row[field])
        after = max(0, value)
        _db.execute(f"UPDATE users SET {field}=? WHERE id=?", (after, uid))
        delta = after - before
        if delta:
            record_economy(uid, "owner_set_"+field,
                           hearts_delta=delta if field == "hearts" else 0,
                           xp_delta=delta if field == "xp" else 0,
                           actor_id=actor_id, note="EGA balans qiymatini belgiladi")
        _db.commit()
    except Exception:
        _db.rollback()
        raise


def admin_reset_wheel(actor_id: int, uid: int) -> None:
    if any(isinstance(v, bool) or not isinstance(v, int) or v <= 0 for v in (actor_id, uid)):
        raise ValueError("Foydalanuvchi ID noto'g'ri")
    _db.execute("BEGIN IMMEDIATE")
    try:
        if role_of(actor_id) != "owner":
            raise PermissionError("Bu amal faqat ega uchun")
        cur = _db.execute("UPDATE users SET last_wheel=0 WHERE id=?", (uid,))
        if cur.rowcount != 1:
            raise ValueError("Foydalanuvchi topilmadi")
        _insert_admin_log(actor_id, "resetwheel", uid)
        _db.commit()
    except Exception:
        _db.rollback()
        raise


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


def admin_moderation_action(admin: int, target: int, action: str,
                            reason: str = "", minutes: int = 0) -> None:
    """Ban/unban/mute va audit yozuvini bitta tranzaksiyada bajaradi."""
    for value, label in ((admin, "Admin"), (target, "Foydalanuvchi")):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{label} ID noto'g'ri")
    if action not in ("ban", "unban", "mute"):
        raise ValueError("Noma'lum moderatsiya amali")
    if not isinstance(reason, str):
        raise ValueError("Sabab matn bo'lishi kerak")
    reason = reason.strip()[:100]
    if isinstance(minutes, bool) or not isinstance(minutes, int) or not 0 <= minutes <= 60 * 24 * 365:
        raise ValueError("Mute muddati noto'g'ri")
    try:
        _db.execute("BEGIN IMMEDIATE")
        actor_role = role_of(admin)
        if actor_role not in ("owner", "admin", "chief"):
            raise PermissionError("Moderatsiya huquqi yo'q")
        target_role = role_of(target)
        if target_role == "owner":
            raise PermissionError("EGA hisobiga moderatsiya qilib bo'lmaydi")
        if target_role in ("admin", "chief") and actor_role != "owner":
            raise PermissionError("Xodim hisobiga faqat EGA moderatsiya qila oladi")
        exists = _db.execute("SELECT 1 FROM users WHERE id=?", (target,)).fetchone()
        if exists is None:
            raise ValueError("Foydalanuvchi topilmadi")
        if action == "ban":
            _db.execute("UPDATE users SET banned=1, ban_reason=? WHERE id=?", (reason, target))
            detail = reason
        elif action == "unban":
            _db.execute("UPDATE users SET banned=0, ban_reason='' WHERE id=?", (target,))
            detail = ""
        else:
            until = int(time.time()) + minutes * 60 if minutes else 0
            _db.execute("UPDATE users SET muted_until=? WHERE id=?", (until, target))
            detail = f"{minutes} daqiqa"
        _insert_admin_log(admin, action, target, detail)
        _db.commit()
    except Exception:
        _db.rollback()
        raise


def admin_kick_action(admin: int, target: int) -> None:
    """Kick vakolati, himoyalangan nishon va auditni bitta tranzaksiyada tekshiradi."""
    for value, label in ((admin, "Admin"), (target, "Foydalanuvchi")):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{label} ID noto'g'ri")
    try:
        _db.execute("BEGIN IMMEDIATE")
        actor_role = role_of(admin)
        if actor_role not in ("owner", "admin", "chief"):
            raise PermissionError("Kick qilish huquqi yo'q")
        target_role = role_of(target)
        if target_role == "owner":
            raise PermissionError("EGA hisobini o'yindan chiqarib bo'lmaydi")
        if target_role in ("admin", "chief") and actor_role != "owner":
            raise PermissionError("Xodim hisobini faqat EGA o'yindan chiqarishi mumkin")
        exists = _db.execute("SELECT 1 FROM users WHERE id=?", (target,)).fetchone()
        if exists is None:
            raise ValueError("Foydalanuvchi topilmadi")
        _insert_admin_log(admin, "kick", target, "")
        _db.commit()
    except Exception:
        _db.rollback()
        raise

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

def admin_delete_user(admin: int, uid: int) -> None:
    """Foydalanuvchini o'chirish va audit yozuvini bitta tranzaksiyada bajaradi."""
    for value, label in ((admin, "EGA ID"), (uid, "Foydalanuvchi ID")):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{label} noto'g'ri")
    try:
        _db.execute("BEGIN IMMEDIATE")
        # Vakolat va himoyalangan nishonni o'chirish tranzaksiyasi ichida
        # tekshiramiz; sessiya tekshiruvi bilan DELETE orasida poyga bo'lmasin.
        if role_of(admin) != "owner":
            raise PermissionError("Foydalanuvchini faqat EGA o'chira oladi")
        if uid in OWNER_IDS:
            raise PermissionError("EGA hisobini o'chirib bo'lmaydi")
        exists = _db.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone()
        if exists is None:
            raise ValueError("Foydalanuvchi topilmadi")

        _insert_admin_log(admin, "delete_user", uid, "Hisob o'chirildi")
        _db.execute("DELETE FROM user_frames WHERE uid=?", (uid,))
        _db.execute("DELETE FROM reports WHERE reporter=? OR target=?", (uid, uid))
        _db.execute("DELETE FROM admins WHERE id=?", (uid,))
        _db.execute("DELETE FROM users WHERE id=?", (uid,))
        _db.commit()
    except Exception:
        _db.rollback()
        raise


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

def give_all(hearts: int, actor_id=None) -> int:
    if isinstance(hearts, bool) or not isinstance(hearts, int) or not 1 <= hearts <= 100_000:
        raise ValueError("Yurak miqdori 1 dan 100000 gacha bo'lishi kerak")
    if isinstance(actor_id, bool) or not isinstance(actor_id, int) or actor_id <= 0:
        raise ValueError("Amal bajaruvchi ID noto'g'ri")
    _db.execute("BEGIN IMMEDIATE")
    try:
        if role_of(actor_id) != "owner":
            raise PermissionError("Bu amal faqat ega uchun")
        targets = _db.execute("SELECT id FROM users WHERE banned=0 ORDER BY id").fetchall()
        for target in targets:
            uid = int(target["id"])
            _db.execute("UPDATE users SET hearts=hearts+? WHERE id=?", (hearts, uid))
            record_economy(uid, "owner_give_all", hearts_delta=hearts, actor_id=actor_id,
                           reference_type="broadcast", note="EGA umumiy bonus berdi")
        _insert_admin_log(actor_id, "give_all", None, f"+{hearts} ({len(targets)} kishi)")
        _db.commit()
        return len(targets)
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
def _insert_admin_log(admin: int, action: str, target=None, detail: str = "") -> None:
    """Audit yozuvini joriy tranzaksiyaga kiritadi; commit qilmaydi."""
    if isinstance(admin, bool) or not isinstance(admin, int) or admin <= 0:
        raise ValueError("Admin ID noto'g'ri")
    if not isinstance(action, str) or not action.strip():
        raise ValueError("Harakat nomi noto'g'ri")
    if target is not None and (isinstance(target, bool) or not isinstance(target, int) or target <= 0):
        raise ValueError("Maqsad ID noto'g'ri")
    if not isinstance(detail, str):
        raise ValueError("Tafsilot noto'g'ri")
    _db.execute(
        """INSERT INTO admin_log(ts, admin, action, target, detail)
           VALUES(?,?,?,?,?)""",
        (int(time.time()), admin, action.strip()[:100], target, detail[:200]),
    )


def log_action(admin: int, action: str, target=None, detail: str = "") -> None:
    """Admin harakatini xavfsiz jurnalga yozadi."""
    try:
        _insert_admin_log(admin, action, target, detail)
        _db.commit()
    except Exception:
        _db.rollback()
        raise



def admin_authorized_log(admin: int, action: str, target=None, detail: str = "",
                         allowed_roles=("owner", "admin", "chief")) -> None:
    """Admin tashqi amali boshlanishidan oldin rolni tranzaksiyada tekshiradi va auditlaydi."""
    if isinstance(admin, bool) or not isinstance(admin, int) or admin <= 0:
        raise ValueError("Admin ID noto'g'ri")
    if not isinstance(action, str) or not action or len(action) > 40:
        raise ValueError("Amal turi noto'g'ri")
    if target is not None and (isinstance(target, bool) or not isinstance(target, int) or target < 0):
        raise ValueError("Amal nishoni noto'g'ri")
    if not isinstance(detail, str):
        raise ValueError("Audit tafsiloti matn bo'lishi kerak")
    if not isinstance(allowed_roles, (tuple, list, set)) or not allowed_roles:
        raise ValueError("Ruxsat etilgan rollar noto'g'ri")
    try:
        _db.execute("BEGIN IMMEDIATE")
        if role_of(admin) not in allowed_roles:
            raise PermissionError("Bu amal uchun vakolat yo'q")
        _insert_admin_log(admin, action, target, detail[:500])
        _db.commit()
    except Exception:
        _db.rollback()
        raise

def owner_user_action(admin: int, target: int, action: str, reason: str,
                      value=None, minutes=None) -> None:
    """EGA amalini va audit yozuvini bitta SQLite tranzaksiyasida bajaradi."""
    if isinstance(admin, bool) or not isinstance(admin, int) or admin <= 0:
        raise ValueError("EGA ID noto'g'ri")
    if isinstance(target, bool) or not isinstance(target, int) or target <= 0:
        raise ValueError("O'yinchi ID noto'g'ri")
    if not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 100:
        raise ValueError("Sabab 3–100 belgi oralig'ida bo'lishi kerak")
    reason = reason.strip()
    actions = {
        "ban": "owner_user_ban", "unban": "owner_user_unban",
        "mute": "owner_user_mute", "unmute": "owner_user_unmute",
        "set_hearts": "owner_user_set_hearts", "set_xp": "owner_user_set_xp",
    }
    if action not in actions:
        raise ValueError("Noma'lum boshqaruv amali")
    try:
        _db.execute("BEGIN IMMEDIATE")
        # Vakolatni aynan amal bajariladigan tranzaksiya ichida tekshiramiz:
        # EGA huquqi bekor qilingan bo'lsa, avvalgi HTTP sessiya tekshiruvi
        # asosida moderatsiya yoki balans o'zgarishi bajarilmasin.
        if role_of(admin) != "owner":
            raise PermissionError("O'yinchi boshqaruvi faqat EGA uchun")
        # Faqat boshqa EGA akkauntlari himoyalanadi; owner xodimlarni boshqarishi mumkin.
        if target in OWNER_IDS or role_of(target) == "owner":
            raise PermissionError("EGA akkauntiga bu bo'limdan amal bajarilmaydi")
        row = _db.execute("SELECT hearts,xp FROM users WHERE id=?", (target,)).fetchone()
        if row is None:
            raise ValueError("O'yinchi topilmadi")
        if action == "ban":
            _db.execute("UPDATE users SET banned=1,ban_reason=? WHERE id=?", (reason[:100], target))
            detail = "Sabab: " + reason
        elif action == "unban":
            _db.execute("UPDATE users SET banned=0,ban_reason='' WHERE id=?", (target,))
            detail = "BAN bekor qilindi. Sabab: " + reason
        elif action == "mute":
            if isinstance(minutes, bool) or not isinstance(minutes, int) or not 1 <= minutes <= 10080:
                raise ValueError("Mute muddati 1–10080 daqiqa oralig'ida bo'lishi kerak")
            until = int(time.time()) + minutes * 60
            _db.execute("UPDATE users SET muted_until=? WHERE id=?", (until, target))
            detail = "{} daqiqa. Sabab: {}".format(minutes, reason)
        elif action == "unmute":
            _db.execute("UPDATE users SET muted_until=0 WHERE id=?", (target,))
            detail = "Mute bekor qilindi. Sabab: " + reason
        else:
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100000000:
                raise ValueError("Qiymat 0–100000000 oralig'idagi butun son bo'lishi kerak")
            field = "hearts" if action == "set_hearts" else "xp"
            before = int(row[field])
            _db.execute("UPDATE users SET {}=? WHERE id=?".format(field), (value, target))
            delta = value - before
            if delta:
                record_economy(
                    target, "owner_set_" + field,
                    hearts_delta=delta if field == "hearts" else 0,
                    xp_delta=delta if field == "xp" else 0,
                    actor_id=admin, note="EGA balans qiymatini belgiladi",
                )
            detail = "{} yangi qiymat: {}. Sabab: {}".format(field, value, reason)
        _insert_admin_log(admin, actions[action], target, detail)
        _db.commit()
    except Exception:
        _db.rollback()
        raise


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


def spend_hearts(uid: int, n: int, source: str = "heart_spend",
                reference_type: str = "", reference_id: str = "", note: str = "") -> bool:
    """Yurakni atomik ayiradi va balans o'zgarishini yagona jurnalga yozadi."""
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return False
    if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
        return False
    try:
        _db.execute("BEGIN IMMEDIATE")
        cur = _db.execute(
            "UPDATE users SET hearts=hearts-? WHERE id=? AND hearts>=?",
            (n, uid, n),
        )
        if cur.rowcount != 1:
            _db.rollback()
            return False
        record_economy(uid, source, hearts_delta=-n, reference_type=reference_type,
                       reference_id=reference_id, note=note)
        _db.commit()
        return True
    except Exception:
        _db.rollback()
        raise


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



def admin_close_reports(admin: int, target: int) -> int:
    """Shikoyatlarni yopish va audit yozuvini bitta tranzaksiyada bajaradi."""
    for value, label in ((admin, "Admin"), (target, "Foydalanuvchi")):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{label} ID noto'g'ri")
    try:
        _db.execute("BEGIN IMMEDIATE")
        # Rolni tranzaksiya ichida tekshiramiz: ruxsat tekshiruvi va amal
        # orasida admin huquqi bekor qilinishi bilan bog'liq race condition bo'lmaydi.
        if role_of(admin) not in ("owner", "admin", "chief"):
            raise PermissionError("Shikoyatlarni yopish huquqi yo'q")

        cur = _db.execute(
            "UPDATE reports SET closed=1 WHERE target=? AND closed=0",
            (target,),
        )
        _insert_admin_log(
            admin, "report_close", target,
            f"{cur.rowcount} ta shikoyat yopildi",
        )
        _db.commit()
        return cur.rowcount
    except Exception:
        _db.rollback()
        raise


def close_reports_for(target: int) -> int:
    """Legacy ichki yordamchi; yangi admin amallarida admin_close_reports ishlatiladi."""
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
        record_economy(uid, "frame_purchase", hearts_delta=-price,
                       reference_type="frame", reference_id=frame, note="Ramka xaridi")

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



# ====================== XODIMLAR MUKOFOTLARI ======================
def staff_award(staff_id: int, target_id: int, kind: str, amount: int, reason: str) -> dict:
    """Xodim mukofotini limit, rol va audit bilan atomik qayd etadi."""
    if any(isinstance(v, bool) or not isinstance(v, int) or v <= 0 for v in (staff_id, target_id)):
        raise ValueError("ID noto'g'ri")
    if kind not in ("hearts", "xp"):
        raise ValueError("Mukofot turi noto'g'ri")
    if isinstance(amount, bool) or not isinstance(amount, int) or not 1 <= amount <= 100000:
        raise ValueError("Miqdor 1 dan 100000 gacha bo'lishi kerak")
    if not isinstance(reason, str) or not 5 <= len(reason.strip()) <= 200:
        raise ValueError("Sabab 5–200 belgi bo'lishi shart")
    reason = reason.strip()
    now = int(time.time())
    today = time.strftime("%Y-%m-%d", time.gmtime(now))
    try:
        _db.execute("BEGIN IMMEDIATE")
        role = role_of(staff_id)
        if role not in ("admin", "chief"):
            raise PermissionError("Faqat admin va bosh admin mukofot bera oladi")
        if target_id == staff_id:
            raise PermissionError("O'zingizga mukofot bera olmaysiz")
        if role_of(target_id) is not None:
            raise PermissionError("Mukofot faqat oddiy o'yinchiga beriladi")
        target = _db.execute("SELECT id FROM users WHERE id=?", (target_id,)).fetchone()
        if target is None:
            raise ValueError("O'yinchi topilmadi")
        pending = _db.execute(
            "SELECT COUNT(*) FROM staff_awards WHERE staff_id=? AND status='pending'",
            (staff_id,),
        ).fetchone()[0]
        if pending >= 10:
            raise ValueError("Tasdiq kutayotgan 10 ta so'rov bor. Avval EGA ko'rib chiqsin.")
        setting = "staff_daily_hearts" if kind == "hearts" else "staff_daily_xp"
        limit = int(get_setting(setting))
        used = _db.execute(
            """SELECT COALESCE(SUM(amount),0) FROM staff_awards
               WHERE staff_id=? AND kind=? AND status IN ('applied','approved')
               AND strftime('%Y-%m-%d', ts, 'unixepoch')=?""",
            (staff_id, kind, today),
        ).fetchone()[0]
        status = "applied" if used + amount <= limit else "pending"
        if status == "applied":
            field = "hearts" if kind == "hearts" else "xp"
            _db.execute("UPDATE users SET {0}={0}+? WHERE id=?".format(field), (amount, target_id))
        cur = _db.execute(
            """INSERT INTO staff_awards(ts,staff_id,target_id,kind,amount,reason,status)
               VALUES(?,?,?,?,?,?,?)""",
            (now, staff_id, target_id, kind, amount, reason, status),
        )
        if status == "applied":
            record_economy(target_id, "staff_award", hearts_delta=amount if kind == "hearts" else 0,
                           xp_delta=amount if kind == "xp" else 0, actor_id=staff_id,
                           reference_type="staff_award", reference_id=str(cur.lastrowid), note=reason)
        _insert_admin_log(
            staff_id, "staff_award", target_id,
            "{} +{} · {}".format(kind, amount, reason),
        )
        _db.commit()
        return {"id": cur.lastrowid, "status": status, "used": used + (amount if status == "applied" else 0),
                "limit": limit, "remaining": max(0, limit - used - (amount if status == "applied" else 0))}
    except Exception:
        _db.rollback()
        raise


def staff_award_review(actor_id: int, award_id: int, decision: str) -> dict:
    """EGA pending mukofotni tasdiqlaydi yoki rad etadi."""
    if isinstance(actor_id, bool) or not isinstance(actor_id, int) or actor_id <= 0:
        raise ValueError("EGA ID noto'g'ri")
    if isinstance(award_id, bool) or not isinstance(award_id, int) or award_id <= 0:
        raise ValueError("So'rov ID noto'g'ri")
    if decision not in ("approve", "reject"):
        raise ValueError("Qaror noto'g'ri")
    try:
        _db.execute("BEGIN IMMEDIATE")
        if role_of(actor_id) != "owner":
            raise PermissionError("Faqat EGA tasdiqlashi mumkin")
        row = _db.execute("SELECT * FROM staff_awards WHERE id=? AND status='pending'", (award_id,)).fetchone()
        if row is None:
            raise ValueError("Kutilayotgan so'rov topilmadi")
        if decision == "approve":
            if role_of(row["target_id"]) is not None:
                raise ValueError("Qabul qiluvchi endi oddiy o'yinchi emas")
            field = "hearts" if row["kind"] == "hearts" else "xp"
            cur = _db.execute("UPDATE users SET {0}={0}+? WHERE id=?".format(field), (row["amount"], row["target_id"]))
            if cur.rowcount != 1:
                raise ValueError("Qabul qiluvchi topilmadi")
            record_economy(row["target_id"], "staff_award_approved",
                           hearts_delta=row["amount"] if field == "hearts" else 0,
                           xp_delta=row["amount"] if field == "xp" else 0,
                           actor_id=actor_id, reference_type="staff_award",
                           reference_id=str(award_id), note=row["reason"])
            status = "approved"
        else:
            status = "rejected"
        now = int(time.time())
        _db.execute(
            "UPDATE staff_awards SET status=?, reviewed_by=?, reviewed_at=? WHERE id=?",
            (status, actor_id, now, award_id),
        )
        _insert_admin_log(actor_id, "staff_" + status, row["target_id"], "so'rov #{}".format(award_id))
        _db.commit()
        return {"id": award_id, "status": status, "target_id": row["target_id"]}
    except Exception:
        _db.rollback()
        raise


def staff_award_report(actor_id: int) -> dict:
    """Xodim faqat o'z hisobotini, EGA esa umumiy hisobotni ko'radi."""
    role = role_of(actor_id)
    if role not in ("owner", "admin", "chief"):
        raise PermissionError("Ruxsat yo'q")
    today = time.strftime("%Y-%m-%d", time.gmtime())
    params = () if role == "owner" else (actor_id,)
    where = "" if role == "owner" else "WHERE a.staff_id=?"
    rows = _db.execute(
        """SELECT a.*, s.name AS staff_name, t.name AS target_name
            FROM staff_awards a
            LEFT JOIN users s ON s.id=a.staff_id
            LEFT JOIN users t ON t.id=a.target_id
            {0}
            ORDER BY a.ts DESC, a.id DESC LIMIT 100""".format(where),
        params,
    ).fetchall()
    summary_rows = _db.execute(
        """SELECT a.staff_id, s.name AS staff_name,
            SUM(CASE WHEN a.kind='hearts' AND a.status IN ('applied','approved')
                AND strftime('%Y-%m-%d',a.ts,'unixepoch')=? THEN a.amount ELSE 0 END) AS hearts_today,
            SUM(CASE WHEN a.kind='xp' AND a.status IN ('applied','approved')
                AND strftime('%Y-%m-%d',a.ts,'unixepoch')=? THEN a.amount ELSE 0 END) AS xp_today,
            SUM(CASE WHEN a.status='pending' THEN 1 ELSE 0 END) AS pending
            FROM staff_awards a LEFT JOIN users s ON s.id=a.staff_id
            {0} GROUP BY a.staff_id ORDER BY a.staff_id""".format(where),
        ((today, today) if role == "owner" else (today, today, actor_id)),
    ).fetchall()
    return {
        "role": role,
        "limits": {"hearts": int(get_setting("staff_daily_hearts")), "xp": int(get_setting("staff_daily_xp"))},
        "items": [dict(r) for r in rows],
        "staff": [dict(r) for r in summary_rows],
        "today": today,
    }


def set_staff_limits(actor_id: int, hearts: int, xp: int) -> dict:
    """Xodim limitlari va audit yozuvini bitta tranzaksiyada saqlaydi."""
    if isinstance(actor_id, bool) or not isinstance(actor_id, int) or actor_id <= 0:
        raise ValueError("EGA ID noto'g'ri")
    for value in (hearts, xp):
        if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100000:
            raise ValueError("Limit 0 dan 100000 gacha bo'lishi kerak")
    try:
        _db.execute("BEGIN IMMEDIATE")
        if role_of(actor_id) != "owner":
            raise PermissionError("Limitlarni faqat EGA o'zgartiradi")
        for key, value in (("staff_daily_hearts", hearts), ("staff_daily_xp", xp)):
            _db.execute(
                """INSERT INTO settings(key,value) VALUES(?,?)
                   ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                (key, str(value)),
            )
        _insert_admin_log(
            actor_id, "staff_limits_set", None,
            "heart={} xp={}".format(hearts, xp),
        )
        _db.commit()
    except Exception:
        _db.rollback()
        raise
    _settings["staff_daily_hearts"] = hearts
    _settings["staff_daily_xp"] = xp
    return {"hearts": hearts, "xp": xp}

def admin_request_submit(actor, target, action, reason):
    if isinstance(target,bool) or not isinstance(target,int) or target<=0 or action not in ("add","remove"):
        raise ValueError("So'rov noto'g'ri")
    if not isinstance(reason,str) or not 5<=len(reason.strip())<=200:
        raise ValueError("Sabab 5–200 belgi bo'lsin")
    reason=reason.strip()
    try:
        _db.execute("BEGIN IMMEDIATE")
        if role_of(actor)!="chief":
            raise PermissionError("Faqat bosh admin so'rov yuboradi")
        role=role_of(target)
        if action == "add" and not user_exists(target):
            raise ValueError("Admin nomzodi avval botda ro'yxatdan o'tgan bo'lishi kerak")
        if target in OWNER_IDS or target==actor or (action=="add" and role is not None) or (action=="remove" and role!="admin"):
            raise ValueError("Hisob holati bu amalga mos emas")
        if _db.execute("SELECT 1 FROM admin_requests WHERE target=? AND status='pending'",(target,)).fetchone():
            raise ValueError("Bu hisob bo'yicha so'rov kutilmoqda")
        cur=_db.execute("INSERT INTO admin_requests(ts,requester,target,action,reason) VALUES(?,?,?,?,?)",(int(time.time()),actor,target,action,reason))
        _insert_admin_log(actor,"admin_request_"+action,target,reason)
        _db.commit()
        return cur.lastrowid
    except Exception:
        _db.rollback()
        raise


def admin_requests_list(actor):
    if role_of(actor)!="owner":
        raise PermissionError("Faqat EGA so'rovlarni ko'radi")
    # Never hide pending approvals behind a bounded history page.
    base = "SELECT r.*,u.name AS target_name,s.name AS requester_name FROM admin_requests r LEFT JOIN users u ON u.id=r.target LEFT JOIN users s ON s.id=r.requester "
    pending = _db.execute(base + "WHERE r.status='pending' ORDER BY r.id DESC").fetchall()
    history = _db.execute(base + "WHERE r.status!='pending' ORDER BY r.id DESC LIMIT 100").fetchall()
    return [dict(r) for r in (*pending, *history)]


def admin_requests_mine(actor):
    """Chief sees only their own requests, without reviewer or other staff data."""
    if role_of(actor) != "chief":
        raise PermissionError("Faqat bosh admin o'z so'rovlarini ko'radi")
    fields = "SELECT id, ts, target, action, reason, status, reviewed_at FROM admin_requests "
    pending = _db.execute(
        fields + "WHERE requester=? AND status='pending' ORDER BY id DESC",
        (actor,),
    ).fetchall()
    history = _db.execute(
        fields + "WHERE requester=? AND status!='pending' ORDER BY id DESC LIMIT 100",
        (actor,),
    ).fetchall()
    return [dict(row) for row in (*pending, *history)]


def admin_request_review(actor, request_id, decision):
    if isinstance(request_id,bool) or not isinstance(request_id,int) or request_id<=0 or decision not in ("approve","reject"):
        raise ValueError("Qaror noto'g'ri")
    try:
        _db.execute("BEGIN IMMEDIATE")
        if role_of(actor)!="owner":
            raise PermissionError("Faqat EGA tasdiqlaydi")
        row=_db.execute("SELECT * FROM admin_requests WHERE id=? AND status='pending'",(request_id,)).fetchone()
        if row is None:
            raise ValueError("So'rov topilmadi yoki ko'rib chiqilgan")
        if decision=="approve":
            # A former chief cannot authorize staff changes through an old request.
            # EGA can still explicitly reject and close it.
            if role_of(row["requester"]) != "chief":
                raise ValueError("So'rovchi endi bosh admin emas; so'rovni rad eting")
            target,action=row["target"],row["action"]
            if action == "add" and not user_exists(target):
                raise ValueError("Nomzod endi botda ro'yxatdan o'tmagan; so'rovni rad eting")
            if target in OWNER_IDS or (action=="add" and role_of(target) is not None) or (action=="remove" and role_of(target)!="admin"):
                raise ValueError("Hisob holati o'zgargan; so'rovni rad eting")
            if action=="add":
                _db.execute("INSERT INTO admins(id,added_by,added_at,role) VALUES(?,?,?,'admin')",(target,actor,int(time.time())))
            else:
                _db.execute("DELETE FROM admins WHERE id=? AND role='admin'",(target,))
        status="approved" if decision=="approve" else "rejected"
        _db.execute("UPDATE admin_requests SET status=?,reviewed_by=?,reviewed_at=? WHERE id=?",(status,actor,int(time.time()),request_id))
        _insert_admin_log(actor,"admin_request_"+status,row["target"],row["reason"])
        _db.commit()
        return {"status":status,"target":row["target"]}
    except Exception:
        _db.rollback()
        raise
