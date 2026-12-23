"""Sovg'alar: atomik yuborish va tarix (yurak ayirish + qabul qiluvchiga XP/yurak + yozuv bitta tranzaksiyada)."""
import time

import db

# Qabul qiluvchi sovg'a narxining shuncha foizini YURAK va XP sifatida oladi (qolgani yo'qoladi).
# Yo'qolish akkauntlar o'rtasida sovg'a aylantirib XP/yurak yig'ishning oldini oladi.
RECEIVER_HEART_PERCENT = 50
RECEIVER_XP_PERCENT = 50
DAILY_GIFT_XP_CAP = 100  # sovg'alardan bir kunda olinadigan eng ko'p XP
DAILY_GIFT_SPEND_CAP = 100  # yuboruvchi bir UTC kunida sovg'alarga sarflaydigan eng ko'p yurak
# Sovg'a nomi va narxi faqat serverdagi ushbu ro'yxatga mos bo'lishi shart.
GIFT_COSTS = {"🌹": 5, "🍫": 10, "🧸": 20, "💎": 50}

_c = db._db  # db.py dagi umumiy ulanish (bitta oqim, asyncio)

_c.execute(
    """CREATE TABLE IF NOT EXISTS gifts(
        id       INTEGER PRIMARY KEY AUTOINCREMENT,
        ts       INTEGER NOT NULL,
        sender   INTEGER NOT NULL,
        receiver INTEGER NOT NULL,
        gift     TEXT    NOT NULL,
        cost     INTEGER NOT NULL
    )"""
)
# qabul qiluvchi olgan yurak (eski yozuvlar uchun 0)
if "got" not in [r[1] for r in _c.execute("PRAGMA table_info(gifts)")]:
    _c.execute("ALTER TABLE gifts ADD COLUMN got INTEGER NOT NULL DEFAULT 0")
_c.execute("CREATE INDEX IF NOT EXISTS idx_gifts_sender ON gifts(sender, id DESC)")
_c.execute("CREATE INDEX IF NOT EXISTS idx_gifts_receiver ON gifts(receiver, id DESC)")
_c.commit()


def _valid_id(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def send_gift(sender: int, receiver: int, gift: str, cost: int):
    """Sovg'ani atomik yuboradi.

    Qaytaradi: None = muvaffaqiyatli, "hearts" = yurak yetarli emas, "user" = noto'g'ri foydalanuvchi.
    Yuboruvchidan `cost` yurak ayiriladi; qabul qiluvchi `cost` ning RECEIVER_XP_PERCENT foizini XP,
    RECEIVER_HEART_PERCENT foizini yurak sifatida oladi; hammasi tarixga yoziladi.
    """
    if not (_valid_id(sender) and _valid_id(receiver)) or sender == receiver:
        return "user"
    if not isinstance(gift, str) or not _valid_id(cost):
        return "user"
    if GIFT_COSTS.get(gift) != cost:
        return "user"

    requested_hearts = cost * RECEIVER_HEART_PERCENT // 100
    requested_xp = cost * RECEIVER_XP_PERCENT // 100
    today = time.strftime("%Y-%m-%d", time.gmtime())

    day_start = int(time.time()) - (int(time.time()) % 86400)

    try:
        _c.execute("BEGIN IMMEDIATE")

        spent_row = _c.execute(
            "SELECT COALESCE(SUM(cost), 0) AS spent FROM gifts WHERE sender=? AND ts>=?",
            (sender, day_start),
        ).fetchone()
        spent = int(spent_row["spent"] or 0)
        if spent + cost > DAILY_GIFT_SPEND_CAP:
            _c.rollback()
            return "limit"

        cur = _c.execute(
            "UPDATE users SET hearts = hearts - ? WHERE id = ? AND hearts >= ?",
            (cost, sender, cost),
        )
        if cur.rowcount != 1:
            _c.rollback()
            return "hearts"

        receiver_row = _c.execute(
            "SELECT earn_day, earn_hearts, gift_xp_day, gift_xp_earned FROM users WHERE id = ?",
            (receiver,),
        ).fetchone()
        if receiver_row is None:
            _c.rollback()
            return "user"

        used = receiver_row["earn_hearts"] if receiver_row["earn_day"] == today else 0
        daily_cap = int(db.get_setting("daily_earn_cap"))
        got = min(requested_hearts, max(0, daily_cap - used))
        xp_used = receiver_row["gift_xp_earned"] if receiver_row["gift_xp_day"] == today else 0
        got_xp = min(requested_xp, max(0, DAILY_GIFT_XP_CAP - xp_used))

        cur = _c.execute(
            """UPDATE users
               SET xp = xp + ?, hearts = hearts + ?,
                   earn_day = ?, earn_hearts = ?,
                   gift_xp_day = ?, gift_xp_earned = ?
               WHERE id = ?""",
            (got_xp, got, today, used + got, today, xp_used + got_xp, receiver),
        )
        if cur.rowcount != 1:
            _c.rollback()
            return "user"

        gift_cur = _c.execute(
            "INSERT INTO gifts(ts, sender, receiver, gift, cost, got) VALUES(?,?,?,?,?,?)",
            (int(time.time()), sender, receiver, gift[:16], cost, got),
        )
        gift_id = str(gift_cur.lastrowid)
        db.record_economy(sender, "gift_sent", hearts_delta=-cost,
                          reference_type="gift", reference_id=gift_id, note="Sovg'a yuborildi")
        if got or got_xp:
            db.record_economy(receiver, "gift_received", hearts_delta=got, xp_delta=got_xp,
                              reference_type="gift", reference_id=gift_id, note="Sovg'a qabul qilindi")
        _c.commit()
        return None

    except Exception:
        _c.rollback()
        raise



def admin_history(actor_id: int, limit: int = 50) -> list:
    """Admin va bosh admin uchun umumiy sovg'a tranzaksiyalari tarixi."""
    if not _valid_id(actor_id):
        raise PermissionError("Ruxsat yo'q")
    if db.role_of(actor_id) not in ("admin", "chief"):
        raise PermissionError("Tranzaksiyalar tarixini faqat xodimlar ko'ra oladi")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        limit = 50
    limit = min(limit, 100)
    rows = _c.execute(
        """SELECT g.id, g.ts, g.sender, g.receiver, g.gift, g.cost, g.got,
                  COALESCE(us.name, '?') AS sname,
                  COALESCE(ur.name, '?') AS rname
           FROM gifts g
           LEFT JOIN users us ON us.id = g.sender
           LEFT JOIN users ur ON ur.id = g.receiver
           ORDER BY g.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def list_gifts(uid: int, direction: str = "all", limit: int = 50) -> list:
    """Foydalanuvchining sovg'alar tarixi. direction: 'sent' | 'received' | 'all'."""
    if not _valid_id(uid):
        return []
    if direction not in ("all", "sent", "received"):
        return []
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        limit = 50
    limit = min(limit, 100)

    if direction == "sent":
        where, args = "g.sender = ?", (uid,)
    elif direction == "received":
        where, args = "g.receiver = ?", (uid,)
    else:
        where, args = "(g.sender = ? OR g.receiver = ?)", (uid, uid)

    rows = _c.execute(
        f"""
        SELECT g.id, g.ts, g.sender, g.receiver, g.gift, g.cost, g.got,
               COALESCE(us.name, '?') AS sname, COALESCE(ur.name, '?') AS rname
        FROM gifts g
        LEFT JOIN users us ON us.id = g.sender
        LEFT JOIN users ur ON ur.id = g.receiver
        WHERE {where}
        ORDER BY g.id DESC
        LIMIT ?
        """,
        args + (limit,),
    ).fetchall()

    return [dict(r) for r in rows]
