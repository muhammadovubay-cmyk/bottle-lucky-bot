"""Missiyalar: kunlik va haftalik vazifalar (UTC bo'yicha). Mukofot: yurak va XP, serverda hisoblanadi.

Xavfsizlik:
- progress faqat serverdagi haqiqiy harakatlardan (record) oshadi, mijozdan ball qabul qilinmaydi;
- mukofot qat'iy belgilangan va har missiya uchun davrda bir marta olinadi (claim atomik: bajarilgan + olinmagan bo'lsa);
- davr tugagach (kun/hafta) olinmagan missiya yo'qoladi;
- record() hech qachon istisno ko'tarmaydi: o'yin harakatiga xalaqit bermaydi.
"""
import logging
import time

import db

log = logging.getLogger("bottle")

DAY = 86400
WEEK = 7 * DAY

MISSIONS = [
    {"id": "d_spin", "kind": "spin", "period": "daily", "goal": 5, "hearts": 2, "xp": 5, "title": "Shishani 5 marta aylantiring"},
    {"id": "d_kiss", "kind": "kiss", "period": "daily", "goal": 2, "hearts": 2, "xp": 5, "title": "2 marta o'zaro o'pishing"},
    {"id": "d_gift", "kind": "gift", "period": "daily", "goal": 1, "hearts": 1, "xp": 5, "title": "1 ta sovg'a yuboring"},
    {"id": "d_wheel", "kind": "wheel", "period": "daily", "goal": 1, "hearts": 1, "xp": 3, "title": "Omadli barabanni aylantiring"},
    {"id": "d_duel", "kind": "duel_win", "period": "daily", "goal": 1, "hearts": 3, "xp": 10, "title": "Duelda 1 marta g'alaba qozoning"},
    {"id": "w_spin", "kind": "spin", "period": "weekly", "goal": 40, "hearts": 10, "xp": 30, "title": "Shishani 40 marta aylantiring"},
    {"id": "w_kiss", "kind": "kiss", "period": "weekly", "goal": 10, "hearts": 10, "xp": 30, "title": "10 marta o'zaro o'pishing"},
    {"id": "w_gift", "kind": "gift", "period": "weekly", "goal": 5, "hearts": 8, "xp": 30, "title": "5 ta sovg'a yuboring"},
    {"id": "w_duel", "kind": "duel_win", "period": "weekly", "goal": 5, "hearts": 15, "xp": 50, "title": "Duelda 5 marta g'alaba qozoning"},
]
BY_ID = {m["id"]: m for m in MISSIONS}
KINDS = {m["kind"] for m in MISSIONS}

_c = db._db

_c.execute(
    """CREATE TABLE IF NOT EXISTS mission_progress(
        uid      INTEGER NOT NULL,
        mid      TEXT    NOT NULL,
        period   TEXT    NOT NULL,
        progress INTEGER NOT NULL DEFAULT 0,
        claimed  INTEGER NOT NULL DEFAULT 0,
        ts       INTEGER NOT NULL,
        PRIMARY KEY (uid, mid, period)
    )"""
)
_c.commit()


def _valid_id(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def _now(now):
    return int(now if now is not None else time.time())


def week_start(now: int) -> int:
    d = now // DAY
    return (d - (d + 3) % 7) * DAY  # 1970-01-01 payshanba edi


def period_key(period: str, now: int) -> str:
    return "d%d" % (now // DAY) if period == "daily" else "w%d" % week_start(now)


def record(uid: int, kind: str, n: int = 1, now=None) -> None:
    """Haqiqiy harakat bo'lganda chaqiriladi. Hech qachon istisno ko'tarmaydi."""
    try:
        if not _valid_id(uid) or not isinstance(kind, str) or kind not in KINDS or isinstance(n, bool) or not isinstance(n, int) or n <= 0:
            return
        now = _now(now)
        _c.execute("BEGIN IMMEDIATE")
        for m in MISSIONS:
            if m["kind"] != kind:
                continue
            key = period_key(m["period"], now)
            _c.execute(
                "INSERT OR IGNORE INTO mission_progress(uid, mid, period, progress, claimed, ts) VALUES(?, ?, ?, 0, 0, ?)",
                (uid, m["id"], key, now),
            )
            _c.execute(
                "UPDATE mission_progress SET progress = MIN(?, progress + ?), ts = ? "
                "WHERE uid = ? AND mid = ? AND period = ? AND claimed = 0",
                (m["goal"], n, now, uid, m["id"], key),
            )
        _c.commit()
    except Exception:
        try:
            _c.rollback()
        except Exception:
            pass
        log.exception("Missiya hisobi yozilmadi (uid=%s, kind=%s)", uid, kind)


def info(uid: int, now=None) -> dict:
    """Missiyalar holati (ekran uchun)."""
    now = _now(now)
    dkey, wkey = period_key("daily", now), period_key("weekly", now)
    rows = {}
    if _valid_id(uid):
        for r in _c.execute(
            "SELECT mid, period, progress, claimed FROM mission_progress WHERE uid = ? AND period IN (?, ?)", (uid, dkey, wkey)
        ):
            rows[(r["mid"], r["period"])] = r
    out = []
    for m in MISSIONS:
        key = dkey if m["period"] == "daily" else wkey
        r = rows.get((m["id"], key))
        prog = r["progress"] if r else 0
        out.append({
            "id": m["id"], "period": m["period"], "title": m["title"], "goal": m["goal"], "progress": prog,
            "done": prog >= m["goal"], "claimed": bool(r["claimed"]) if r else False,
            "hearts": m["hearts"], "xp": m["xp"],
        })
    return {"missions": out, "daily_left": (now // DAY + 1) * DAY - now, "weekly_left": week_start(now) + WEEK - now}


def claim(uid: int, mid, now=None):
    """Bajarilgan missiya mukofotini oladi. Qaytaradi: ({"id","hearts","xp"}, None) yoki (None, xabar)."""
    if not _valid_id(uid) or not isinstance(mid, str) or mid not in BY_ID:
        return None, "Missiya topilmadi"
    m = BY_ID[mid]
    now = _now(now)
    key = period_key(m["period"], now)
    try:
        _c.execute("BEGIN IMMEDIATE")
        r = _c.execute(
            "SELECT progress, claimed FROM mission_progress WHERE uid = ? AND mid = ? AND period = ?", (uid, mid, key)
        ).fetchone()
        if r is None or r["progress"] < m["goal"]:
            _c.rollback()
            return None, "Missiya hali bajarilmagan"
        if r["claimed"]:
            _c.rollback()
            return None, "Mukofot allaqachon olingan"
        cur = _c.execute(
            "UPDATE mission_progress SET claimed = 1 WHERE uid = ? AND mid = ? AND period = ? AND claimed = 0", (uid, mid, key)
        )
        if cur.rowcount != 1:
            _c.rollback()
            return None, "Mukofot allaqachon olingan"
        cur = _c.execute("UPDATE users SET hearts = hearts + ?, xp = xp + ? WHERE id = ?", (m["hearts"], m["xp"], uid))
        if cur.rowcount != 1:
            _c.rollback()
            return None, "O'yinchi topilmadi"
        db.record_economy(uid, "mission_reward", hearts_delta=m["hearts"], xp_delta=m["xp"],
                          reference_type="mission", reference_id=mid, note="Missiya mukofoti")
        _c.commit()
        return {"id": mid, "hearts": m["hearts"], "xp": m["xp"]}, None
    except Exception:
        _c.rollback()
        raise


def purge_old(now=None, keep_days: int = 30) -> int:
    """Eski yozuvlarni tozalaydi (server startida)."""
    now = _now(now)
    cur = _c.execute("DELETE FROM mission_progress WHERE ts < ?", (now - keep_days * DAY,))
    _c.commit()
    return cur.rowcount
