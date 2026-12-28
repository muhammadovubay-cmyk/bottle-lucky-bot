"""Klanlar: yaratish, qo'shilish, chiqish, a'zolarni chiqarish va klanlar reytingi.

Qoidalar va xavfsizlik:
- klan yaratish CREATE_COST yurak (yo'qoladi), bir o'yinchi faqat bitta klanda bo'lishi mumkin;
- klanda ko'pi bilan MAX_MEMBERS a'zo; klan ochiq (hamma qo'shila oladi);
- chiqqan yoki chiqarilgan o'yinchi LEAVE_COOLDOWN soat boshqa klanga qo'shila olmaydi ("sakrab yurish"ga qarshi);
- faqat lider a'zolarni chiqara oladi; lider chiqsa, lavozim eng eski a'zoga o'tadi, a'zo qolmasa klan o'chadi;
- klan nomi: 3-16 belgi (harf, raqam, bo'sh joy, -, '), katta-kichik harfga bog'liq bo'lmagan holda yagona;
- klanlar reytingi = a'zolar XP yig'indisi (hech qanday qo'shimcha "ball" hisoblanmaydi, shuning uchun aldab bo'lmaydi).
Faqat o'yin ichidagi yurak ishlatiladi.
"""
import re
import sqlite3
import time

import db

CREATE_COST = 100
MAX_MEMBERS = 20
LEAVE_COOLDOWN = 24 * 3600
ICONS = ("🏰", "⚔️", "🐉", "🦁", "🔥", "⭐", "🍀", "🦅")
NAME_RE = re.compile(r"[\w'’ʻʼ\- ]{3,16}")
TOP_LIMIT = 20

_c = db._db

_c.execute(
    """CREATE TABLE IF NOT EXISTS clans(
        id       INTEGER PRIMARY KEY AUTOINCREMENT,
        name     TEXT    NOT NULL,
        name_key TEXT    NOT NULL UNIQUE,
        icon     TEXT    NOT NULL,
        leader   INTEGER NOT NULL,
        created  INTEGER NOT NULL
    )"""
)
_c.execute(
    """CREATE TABLE IF NOT EXISTS clan_members(
        uid     INTEGER PRIMARY KEY,
        clan_id INTEGER NOT NULL,
        role    TEXT    NOT NULL,
        joined  INTEGER NOT NULL
    )"""
)
_c.execute("CREATE INDEX IF NOT EXISTS idx_clan_members_clan ON clan_members(clan_id, joined)")
_c.execute("CREATE TABLE IF NOT EXISTS clan_cooldown(uid INTEGER PRIMARY KEY, until INTEGER NOT NULL)")
_c.commit()


def _valid_id(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def _clean_name(name):
    if not isinstance(name, str):
        return None
    n = " ".join(name.split())
    return n if NAME_RE.fullmatch(n) else None


def _now(now):
    return int(now if now is not None else time.time())


def _cooldown_left(uid: int, now: int) -> int:
    r = _c.execute("SELECT until FROM clan_cooldown WHERE uid = ?", (uid,)).fetchone()
    return max(0, r["until"] - now) if r else 0


def _wait_msg(sec: int) -> str:
    return "Boshqa klanga qo'shilish uchun %d soat kuting" % ((sec + 3599) // 3600)


def _ok_user(uid: int):
    u = _c.execute("SELECT banned FROM users WHERE id = ?", (uid,)).fetchone()
    return u is not None and not u["banned"]


def _member_count(clan_id: int) -> int:
    return _c.execute(
        "SELECT COUNT(*) FROM clan_members cm JOIN users u ON u.id = cm.uid WHERE cm.clan_id = ?", (clan_id,)
    ).fetchone()[0]


def create(uid: int, name, icon: str = "🏰", now=None):
    """Yangi klan. Qaytaradi: (clan_id, None) yoki (None, xabar)."""
    if not _valid_id(uid):
        return None, "Noto'g'ri o'yinchi"
    clean = _clean_name(name)
    if clean is None:
        return None, "Klan nomi 3-16 belgi bo'lsin (harf, raqam, bo'sh joy, - yoki ')"
    if icon not in ICONS:
        icon = ICONS[0]
    now = _now(now)
    try:
        _c.execute("BEGIN IMMEDIATE")
        if not _ok_user(uid):
            _c.rollback()
            return None, "O'yinchi topilmadi"
        if _c.execute("SELECT 1 FROM clan_members WHERE uid = ?", (uid,)).fetchone():
            _c.rollback()
            return None, "Siz allaqachon klandasiz"
        left = _cooldown_left(uid, now)
        if left:
            _c.rollback()
            return None, _wait_msg(left)
        if _c.execute("SELECT 1 FROM clans WHERE name_key = ?", (clean.casefold(),)).fetchone():
            _c.rollback()
            return None, "Bu nom band"
        cost = int(db.get_setting("clan_create_cost"))
        cur = _c.execute(
            "UPDATE users SET hearts = hearts - ? WHERE id = ? AND hearts >= ?", (cost, uid, cost)
        )
        if cur.rowcount != 1:
            _c.rollback()
            return None, "Yurak yetarli emas (%d kerak)" % cost
        cur = _c.execute(
            "INSERT INTO clans(name, name_key, icon, leader, created) VALUES(?, ?, ?, ?, ?)",
            (clean, clean.casefold(), icon, uid, now),
        )
        clan_id = cur.lastrowid
        _c.execute("INSERT INTO clan_members(uid, clan_id, role, joined) VALUES(?, ?, 'leader', ?)", (uid, clan_id, now))
        db.record_economy(uid, "clan_create", hearts_delta=-cost,
                          reference_type="clan", reference_id=str(clan_id), note="Klan yaratish to'lovi")
        _c.commit()
        return clan_id, None
    except sqlite3.IntegrityError:
        _c.rollback()
        return None, "Bu nom band"
    except Exception:
        _c.rollback()
        raise


def join(uid: int, clan_id: int, now=None):
    """Klanga qo'shiladi. Qaytaradi: (True, None) yoki (None, xabar)."""
    if not _valid_id(uid) or not _valid_id(clan_id):
        return None, "Klan topilmadi"
    now = _now(now)
    try:
        _c.execute("BEGIN IMMEDIATE")
        if not _ok_user(uid):
            _c.rollback()
            return None, "O'yinchi topilmadi"
        if _c.execute("SELECT 1 FROM clan_members WHERE uid = ?", (uid,)).fetchone():
            _c.rollback()
            return None, "Siz allaqachon klandasiz"
        left = _cooldown_left(uid, now)
        if left:
            _c.rollback()
            return None, _wait_msg(left)
        if _c.execute("SELECT 1 FROM clans WHERE id = ?", (clan_id,)).fetchone() is None:
            _c.rollback()
            return None, "Klan topilmadi"
        if _member_count(clan_id) >= MAX_MEMBERS:
            _c.rollback()
            return None, "Klan to'lgan (%d/%d)" % (MAX_MEMBERS, MAX_MEMBERS)
        _c.execute("INSERT INTO clan_members(uid, clan_id, role, joined) VALUES(?, ?, 'member', ?)", (uid, clan_id, now))
        _c.commit()
        return True, None
    except Exception:
        _c.rollback()
        raise


def _remove_member(uid: int, clan_id: int, now: int):
    _c.execute("DELETE FROM clan_members WHERE uid = ?", (uid,))
    _c.execute("INSERT OR REPLACE INTO clan_cooldown(uid, until) VALUES(?, ?)", (uid, now + LEAVE_COOLDOWN))


def leave(uid: int, now=None):
    """Klandan chiqadi. Qaytaradi: ("left"|"disbanded", None) yoki (None, xabar)."""
    if not _valid_id(uid):
        return None, "Noto'g'ri o'yinchi"
    now = _now(now)
    try:
        _c.execute("BEGIN IMMEDIATE")
        m = _c.execute("SELECT clan_id, role FROM clan_members WHERE uid = ?", (uid,)).fetchone()
        if m is None:
            _c.rollback()
            return None, "Siz klanda emassiz"
        result = "left"
        if m["role"] == "leader":
            succ = _c.execute(
                """SELECT cm.uid FROM clan_members cm JOIN users u ON u.id = cm.uid
                   WHERE cm.clan_id = ? AND cm.uid != ? ORDER BY cm.joined, cm.uid LIMIT 1""",
                (m["clan_id"], uid),
            ).fetchone()
            if succ:
                _c.execute("UPDATE clans SET leader = ? WHERE id = ?", (succ["uid"], m["clan_id"]))
                _c.execute("UPDATE clan_members SET role = 'leader' WHERE uid = ?", (succ["uid"],))
            else:
                _c.execute("DELETE FROM clan_members WHERE clan_id = ?", (m["clan_id"],))
                _c.execute("DELETE FROM clans WHERE id = ?", (m["clan_id"],))
                result = "disbanded"
        _remove_member(uid, m["clan_id"], now)
        _c.commit()
        return result, None
    except Exception:
        _c.rollback()
        raise


def kick(leader: int, target: int, now=None):
    """Lider a'zoni chiqaradi. Qaytaradi: (True, None) yoki (None, xabar)."""
    if not (_valid_id(leader) and _valid_id(target)) or leader == target:
        return None, "Noto'g'ri o'yinchi"
    now = _now(now)
    try:
        _c.execute("BEGIN IMMEDIATE")
        m = _c.execute("SELECT clan_id, role FROM clan_members WHERE uid = ?", (leader,)).fetchone()
        if m is None or m["role"] != "leader":
            _c.rollback()
            return None, "Faqat klan lideri a'zolarni chiqara oladi"
        t = _c.execute("SELECT clan_id FROM clan_members WHERE uid = ?", (target,)).fetchone()
        if t is None or t["clan_id"] != m["clan_id"]:
            _c.rollback()
            return None, "Bu o'yinchi sizning klaningizda emas"
        _remove_member(target, m["clan_id"], now)
        _c.commit()
        return True, None
    except Exception:
        _c.rollback()
        raise


def _clan_rank(clan_id: int, total_xp: int, member_count: int) -> int:
    """Klan reytingidagi o'rin top() tartibi bilan aynan bir xil bo'ladi."""
    return _c.execute(
        """SELECT COUNT(*) FROM (
               SELECT cm.clan_id AS id, COUNT(cm.uid) AS n, COALESCE(SUM(u.xp), 0) AS xp
               FROM clan_members cm
               JOIN users u ON u.id = cm.uid
               GROUP BY cm.clan_id
           ) WHERE xp > ?
              OR (xp = ? AND n > ?)
              OR (xp = ? AND n = ? AND id < ?)""",
        (total_xp, total_xp, member_count, total_xp, member_count, clan_id),
    ).fetchone()[0] + 1


def info(uid: int, now=None) -> dict:
    """Mening klanim (a'zolar bilan), kutish vaqti va yaratish narxi (ekran uchun)."""
    now = _now(now)
    out = {"clan": None, "cooldown": _cooldown_left(uid, now) if _valid_id(uid) else 0,
           "create_cost": int(db.get_setting("clan_create_cost")), "max_members": MAX_MEMBERS, "icons": list(ICONS)}
    if not _valid_id(uid):
        return out
    m = _c.execute(
        "SELECT cm.clan_id, cm.role, c.name, c.icon, c.leader FROM clan_members cm JOIN clans c ON c.id = cm.clan_id WHERE cm.uid = ?",
        (uid,),
    ).fetchone()
    if m is None:
        return out
    rows = _c.execute(
        """SELECT cm.uid AS id, u.name AS name, u.xp AS xp, cm.role AS role
           FROM clan_members cm JOIN users u ON u.id = cm.uid
           WHERE cm.clan_id = ? ORDER BY (cm.role = 'leader') DESC, u.xp DESC, cm.uid""",
        (m["clan_id"],),
    ).fetchall()
    total = sum(r["xp"] for r in rows)
    out["clan"] = {
        "id": m["clan_id"], "name": m["name"], "icon": m["icon"], "leader": m["leader"],
        "is_leader": m["role"] == "leader", "xp": total, "rank": _clan_rank(m["clan_id"], total, len(rows)), "count": len(rows),
        "members": [{"id": r["id"], "name": r["name"], "level": db.level_of(r["xp"]), "xp": r["xp"],
                     "leader": r["role"] == "leader"} for r in rows],
    }
    return out


_TOP_SQL = """
    SELECT c.id AS id, c.name AS name, c.icon AS icon, COUNT(cm.uid) AS n, COALESCE(SUM(u.xp), 0) AS xp,
           COALESCE(ul.name, '?') AS leader_name
    FROM clans c
    JOIN clan_members cm ON cm.clan_id = c.id
    JOIN users u ON u.id = cm.uid
    LEFT JOIN users ul ON ul.id = c.leader
    {where}
    GROUP BY c.id
    ORDER BY xp DESC, n DESC, c.id
    LIMIT ?"""


def _rows_to_list(rows) -> list:
    return [{"id": r["id"], "name": r["name"], "icon": r["icon"], "members": r["n"], "xp": r["xp"],
             "leader": r["leader_name"], "full": r["n"] >= MAX_MEMBERS} for r in rows]


def top(limit: int = TOP_LIMIT) -> list:
    """Klanlar reytingi (a'zolar XP yig'indisi bo'yicha)."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        limit = TOP_LIMIT
    return _rows_to_list(_c.execute(_TOP_SQL.format(where=""), (min(limit, 50),)).fetchall())


def find(q, limit: int = TOP_LIMIT) -> list:
    """Nom bo'yicha qidirish."""
    if not isinstance(q, str):
        return []
    key = re.sub(r"[%_\\]", "", " ".join(q.split()).casefold())[:16]
    if not key:
        return top(limit)
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        limit = TOP_LIMIT
    return _rows_to_list(
        _c.execute(_TOP_SQL.format(where="WHERE c.name_key LIKE ?"), ("%" + key + "%", min(limit, 50))).fetchall()
    )


def purge_orphans() -> int:
    """O'chirilgan yoki ban qilingan hisoblarni klanlardan chiqaradi va liderlikni tiklaydi."""
    n = 0
    try:
        _c.execute("BEGIN IMMEDIATE")
        n += _c.execute(
            """DELETE FROM clan_members
               WHERE uid NOT IN (SELECT id FROM users)
                  OR uid IN (SELECT id FROM users WHERE banned = 1)"""
        ).rowcount
        for c in _c.execute("SELECT id, leader FROM clans").fetchall():
            ok = _c.execute(
                "SELECT 1 FROM clan_members WHERE uid = ? AND clan_id = ? AND role = 'leader'", (c["leader"], c["id"])
            ).fetchone()
            if ok:
                continue
            succ = _c.execute(
                "SELECT uid FROM clan_members WHERE clan_id = ? ORDER BY joined, uid LIMIT 1", (c["id"],)
            ).fetchone()
            if succ:
                _c.execute("UPDATE clans SET leader = ? WHERE id = ?", (succ["uid"], c["id"]))
                _c.execute("UPDATE clan_members SET role = 'leader' WHERE uid = ?", (succ["uid"],))
            else:
                _c.execute("DELETE FROM clans WHERE id = ?", (c["id"],))
            n += 1
        _c.commit()
        return n
    except Exception:
        _c.rollback()
        raise
