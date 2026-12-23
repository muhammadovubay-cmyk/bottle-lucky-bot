"""Duel (bottle challenge): ikki o'yinchi yurak tikib shisha aylantiradi, g'olib hammasini oladi (komissiya bilan).

Xavfsizlik:
- tikish "eskrow": taklif yuborilganda yuboruvchining yuragi darhol ayiriladi, rad/vaqt tugashi/chiqib ketishda qaytariladi;
- qabul qilinganda ikkinchi tikish ayiriladi, g'olib tanlanadi va to'lov bitta atomik tranzaksiyada bajariladi;
- kunlik limitlar (umumiy va bir juftlik uchun) va "bir vaqtda bitta duel" qoidasi;
- server qayta ishga tushganda tugallanmagan takliflar qaytariladi (refund_stale).
Faqat o'yin ichidagi yurak ishlatiladi, haqiqiy pul yo'q.
"""
import secrets
import time

import db

STAKES = (5, 10, 20, 50)
FEE_PERCENT = 10          # umumiy bankning shuncha foizi yo'qoladi (yurak iqtisodiyotidan chiqadi)
OPEN_TTL = 30             # taklif amal qilish vaqti (soniya)
MAX_PER_DAY = 30          # bir o'yinchining kunlik duellari (ochiq + tugagan)
MAX_PER_PAIR_DAY = 5      # bir juftlikning kunlik duellari

_c = db._db  # db.py dagi umumiy ulanish (bitta oqim, asyncio)

_c.execute(
    """CREATE TABLE IF NOT EXISTS duels(
        id       INTEGER PRIMARY KEY AUTOINCREMENT,
        ts       INTEGER NOT NULL,
        a        INTEGER NOT NULL,
        b        INTEGER NOT NULL,
        stake    INTEGER NOT NULL,
        state    TEXT    NOT NULL,
        winner   INTEGER NOT NULL DEFAULT 0,
        fee      INTEGER NOT NULL DEFAULT 0,
        done_ts  INTEGER NOT NULL DEFAULT 0
    )"""
)
_c.execute("CREATE INDEX IF NOT EXISTS idx_duels_a ON duels(a, ts)")
_c.execute("CREATE INDEX IF NOT EXISTS idx_duels_b ON duels(b, ts)")
_c.execute("CREATE INDEX IF NOT EXISTS idx_duels_state ON duels(state)")
_c.commit()


def _valid_id(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def _day_start(now: int) -> int:
    return now - now % 86400


def create(a: int, b: int, stake: int):
    """a -> b ga duel taklifi. Qaytaradi: (duel_id, None) yoki (None, xabar)."""
    if not (_valid_id(a) and _valid_id(b)) or a == b:
        return None, "Noto'g'ri o'yinchi"
    if isinstance(stake, bool) or not isinstance(stake, int) or stake not in STAKES:
        return None, "Noto'g'ri tikish miqdori"

    now = int(time.time())
    day = _day_start(now)
    try:
        _c.execute("BEGIN IMMEDIATE")

        found = _c.execute("SELECT id FROM users WHERE id IN (?, ?) AND banned = 0", (a, b)).fetchall()
        if len(found) != 2:
            _c.rollback()
            return None, "O'yinchi topilmadi"

        busy = _c.execute(
            "SELECT 1 FROM duels WHERE state = 'open' AND (a IN (?, ?) OR b IN (?, ?)) LIMIT 1",
            (a, b, a, b),
        ).fetchone()
        if busy:
            _c.rollback()
            return None, "Duel allaqachon kutilmoqda"

        used = _c.execute(
            "SELECT COUNT(*) FROM duels WHERE ts >= ? AND state IN ('open', 'done') AND (a = ? OR b = ?)",
            (day, a, a),
        ).fetchone()[0]
        if used >= MAX_PER_DAY:
            _c.rollback()
            return None, "Kunlik duel limiti tugadi"

        pair = _c.execute(
            """SELECT COUNT(*) FROM duels WHERE ts >= ? AND state IN ('open', 'done')
               AND ((a = ? AND b = ?) OR (a = ? AND b = ?))""",
            (day, a, b, b, a),
        ).fetchone()[0]
        if pair >= MAX_PER_PAIR_DAY:
            _c.rollback()
            return None, "Bu o'yinchi bilan bugungi limit tugadi"

        cur = _c.execute(
            "UPDATE users SET hearts = hearts - ? WHERE id = ? AND hearts >= ?", (stake, a, stake)
        )
        if cur.rowcount != 1:
            _c.rollback()
            return None, "Yurak yetarli emas"

        cur = _c.execute(
            "INSERT INTO duels(ts, a, b, stake, state) VALUES(?, ?, ?, ?, 'open')", (now, a, b, stake)
        )
        duel_id = cur.lastrowid
        db.record_economy(a, "duel_stake", hearts_delta=-stake, reference_type="duel", reference_id=str(duel_id), note="Duel tikishi")
        _c.commit()
        return duel_id, None

    except Exception:
        _c.rollback()
        raise


def accept(duel_id: int, b: int):
    """b taklifni qabul qiladi: ikkinchi tikish ayiriladi, g'olib tanlanadi va to'lov bajariladi.
    Qaytaradi: (natija dict, None) yoki (None, xabar). Xato bo'lsa taklif ochiq qoladi (muddatigacha)."""
    if not _valid_id(duel_id) or not _valid_id(b):
        return None, "Duel topilmadi"

    now = int(time.time())
    day = _day_start(now)
    try:
        _c.execute("BEGIN IMMEDIATE")

        d = _c.execute("SELECT * FROM duels WHERE id = ?", (duel_id,)).fetchone()
        if d is None or d["state"] != "open" or d["b"] != b:
            _c.rollback()
            return None, "Duel topilmadi yoki tugagan"
        if now - d["ts"] > OPEN_TTL + 5:
            _c.rollback()
            return None, "Taklif muddati tugagan"

        ban = _c.execute("SELECT banned FROM users WHERE id = ?", (b,)).fetchone()
        if ban is None or ban["banned"]:
            _c.rollback()
            return None, "O'yinchi topilmadi"

        used = _c.execute(
            "SELECT COUNT(*) FROM duels WHERE ts >= ? AND state IN ('open', 'done') AND (a = ? OR b = ?)",
            (day, b, b),
        ).fetchone()[0]
        if used > MAX_PER_DAY:  # shu taklifning o'zi ham hisobda
            _c.rollback()
            return None, "Kunlik duel limiti tugadi"

        stake = d["stake"]
        cur = _c.execute(
            "UPDATE users SET hearts = hearts - ? WHERE id = ? AND hearts >= ?", (stake, b, stake)
        )
        if cur.rowcount != 1:
            _c.rollback()
            return None, "Yurak yetarli emas"

        db.record_economy(b, "duel_stake", hearts_delta=-stake, reference_type="duel", reference_id=str(duel_id), note="Duel tikishi")
        winner = secrets.choice((d["a"], d["b"]))
        pot = 2 * stake
        fee = pot * FEE_PERCENT // 100
        payout = pot - fee

        cur = _c.execute("UPDATE users SET hearts = hearts + ? WHERE id = ?", (payout, winner))
        if cur.rowcount != 1:
            _c.rollback()
            return None, "O'yinchi topilmadi"
        db.record_economy(winner, "duel_payout", hearts_delta=payout, reference_type="duel",
                          reference_id=str(duel_id), note="Duel yutug'i; komissiya {}".format(fee))

        cur = _c.execute(
            "UPDATE duels SET state = 'done', winner = ?, fee = ?, done_ts = ? WHERE id = ? AND state = 'open'",
            (winner, fee, now, duel_id),
        )
        if cur.rowcount != 1:
            _c.rollback()
            return None, "Duel tugagan"
        if fee:
            db.record_economy_system(
                "duel_commission", fee, reference_type="duel", reference_id=str(duel_id),
                note="Duel bankidan tizim komissiyasi",
            )

        _c.commit()
        return {"id": duel_id, "a": d["a"], "b": d["b"], "stake": stake,
                "winner": winner, "payout": payout, "fee": fee}, None

    except Exception:
        _c.rollback()
        raise


def cancel(duel_id: int, by=None) -> bool:
    """Ochiq taklifni bekor qiladi va tikishni qaytaradi. by=None: tizim (muddat tugadi / chiqib ketdi),
    aks holda faqat duel qatnashchisi (a yoki b: rad etish yoki bekor qilish)."""
    if not _valid_id(duel_id):
        return False
    if by is not None and not _valid_id(by):
        return False

    try:
        _c.execute("BEGIN IMMEDIATE")

        d = _c.execute("SELECT * FROM duels WHERE id = ?", (duel_id,)).fetchone()
        if d is None or d["state"] != "open" or (by is not None and by not in (d["a"], d["b"])):
            _c.rollback()
            return False

        _c.execute("UPDATE users SET hearts = hearts + ? WHERE id = ?", (d["stake"], d["a"]))
        db.record_economy(d["a"], "duel_refund", hearts_delta=d["stake"], reference_type="duel",
                          reference_id=str(duel_id), note="Duel bekor qilindi")
        _c.execute(
            "UPDATE duels SET state = 'cancelled', done_ts = ? WHERE id = ? AND state = 'open'",
            (int(time.time()), duel_id),
        )
        _c.commit()
        return True

    except Exception:
        _c.rollback()
        raise


def refund_stale() -> int:
    """Server qayta ishga tushganda: tugallanmagan ochiq takliflarni bekor qilib, tikishni qaytaradi."""
    try:
        _c.execute("BEGIN IMMEDIATE")
        stale = _c.execute("SELECT id, a, stake FROM duels WHERE state='open'").fetchall()
        n = len(stale)
        for duel in stale:
            cur = _c.execute("UPDATE users SET hearts=hearts+? WHERE id=?", (duel["stake"], duel["a"]))
            if cur.rowcount == 1:
                db.record_economy(duel["a"], "duel_refund", hearts_delta=duel["stake"],
                                  reference_type="duel", reference_id=str(duel["id"]),
                                  note="Server qayta ishga tushganda tikish qaytarildi")
            _c.execute("UPDATE duels SET state='cancelled', done_ts=? WHERE id=? AND state='open'",
                       (int(time.time()), duel["id"]))
        _c.commit()
        return n
    except Exception:
        _c.rollback()
        raise


def stats(uid: int) -> dict:
    """O'yinchining duel statistikasi: o'ynagan va yutgan soni."""
    if not _valid_id(uid):
        return {"duels": 0, "wins": 0}
    played = _c.execute(
        "SELECT COUNT(*) FROM duels WHERE state = 'done' AND (a = ? OR b = ?)", (uid, uid)
    ).fetchone()[0]
    wins = _c.execute("SELECT COUNT(*) FROM duels WHERE state = 'done' AND winner = ?", (uid,)).fetchone()[0]
    return {"duels": played, "wins": wins}
