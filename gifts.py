"""Sovg'alar: atomik yuborish va tarix (yurak ayirish + XP berish + yozuv bitta tranzaksiyada)."""
import time

import db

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
_c.execute("CREATE INDEX IF NOT EXISTS idx_gifts_sender ON gifts(sender, id DESC)")
_c.execute("CREATE INDEX IF NOT EXISTS idx_gifts_receiver ON gifts(receiver, id DESC)")
_c.commit()


def _valid_id(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def send_gift(sender: int, receiver: int, gift: str, cost: int):
    """Sovg'ani atomik yuboradi.

    Qaytaradi: None = muvaffaqiyatli, "hearts" = yurak yetarli emas, "user" = noto'g'ri foydalanuvchi.
    Yuboruvchidan `cost` yurak ayiriladi, qabul qiluvchiga `cost` XP beriladi va tarixga yoziladi.
    """
    if not (_valid_id(sender) and _valid_id(receiver)) or sender == receiver:
        return "user"
    if not isinstance(gift, str) or not gift or not _valid_id(cost):
        return "user"

    try:
        _c.execute("BEGIN IMMEDIATE")

        cur = _c.execute(
            "UPDATE users SET hearts = hearts - ? WHERE id = ? AND hearts >= ?",
            (cost, sender, cost),
        )
        if cur.rowcount != 1:
            _c.rollback()
            return "hearts"

        cur = _c.execute("UPDATE users SET xp = xp + ? WHERE id = ?", (cost, receiver))
        if cur.rowcount != 1:
            _c.rollback()
            return "user"

        _c.execute(
            "INSERT INTO gifts(ts, sender, receiver, gift, cost) VALUES(?,?,?,?,?)",
            (int(time.time()), sender, receiver, gift[:16], cost),
        )
        _c.commit()
        return None

    except Exception:
        _c.rollback()
        raise


def list_gifts(uid: int, direction: str = "all", limit: int = 50) -> list:
    """Foydalanuvchining sovg'alar tarixi. direction: 'sent' | 'received' | 'all'."""
    if not _valid_id(uid):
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
        SELECT g.id, g.ts, g.sender, g.receiver, g.gift, g.cost,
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
