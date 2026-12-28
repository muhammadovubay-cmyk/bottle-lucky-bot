"""Haftalik turnir (dushanba 00:00 UTC dan yakshanba oxirigacha).

Qoidalar:
- kirish to'lovi ENTRY_FEE yurak (hafta tugashidan JOIN_CLOSE_BEFORE soniya oldin yopiladi);
- ball: turnir qatnashchilariga qarshi duelda g'alaba; bir juftlik (g'olib -> mag'lub) uchun kuniga faqat 1 ball
  (ikki akkaunt bilan ball yig'ishning oldini oladi);
- hafta tugagach fond (to'lovlar yig'indisi) dan FEE_PERCENT% yo'qoladi, qolgani top-3 ga PRIZE_SHARES bo'yicha
  bo'linadi (g'olib bo'lsa ball > 0 va bloklanmagan bo'lishi kerak);
- MIN_PLAYERS dan kam qatnashchi yoki ball olgan yo'q bo'lsa, turnir bekor qilinadi va hamma to'lovi qaytariladi.
Barcha pul amallari atomik tranzaksiyada; faqat o'yin ichidagi yurak.
"""
import time

import db

ENTRY_FEE = 20
FEE_PERCENT = 10
JOIN_CLOSE_BEFORE = 12 * 3600
MIN_PLAYERS = 3
PRIZE_SHARES = (50, 30, 20)
WEEK = 7 * 86400
TOP_N = 10

_c = db._db

_c.execute(
    """CREATE TABLE IF NOT EXISTS tournaments(
        id       INTEGER PRIMARY KEY AUTOINCREMENT,
        start_ts INTEGER NOT NULL UNIQUE,
        end_ts   INTEGER NOT NULL,
        state    TEXT    NOT NULL,
        pool     INTEGER NOT NULL DEFAULT 0,
        burned   INTEGER NOT NULL DEFAULT 0
    )"""
)
_c.execute(
    """CREATE TABLE IF NOT EXISTS tournament_entries(
        tid   INTEGER NOT NULL,
        uid   INTEGER NOT NULL,
        ts    INTEGER NOT NULL,
        fee   INTEGER NOT NULL,
        score INTEGER NOT NULL DEFAULT 0,
        prize INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (tid, uid)
    )"""
)
_c.execute(
    """CREATE TABLE IF NOT EXISTS tournament_wins(
        tid INTEGER NOT NULL, winner INTEGER NOT NULL, loser INTEGER NOT NULL, day INTEGER NOT NULL,
        PRIMARY KEY (tid, winner, loser, day)
    )"""
)
_c.commit()


def _valid_id(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def week_start(now: int) -> int:
    """Shu vaqt tegishli haftaning dushanba 00:00 (UTC) vaqti. 1970-01-01 payshanba edi."""
    d = now // 86400
    return (d - (d + 3) % 7) * 86400


def _ensure(now: int):
    """Shu haftaning turniri bo'lmasa yaratadi (tranzaksiya ichida chaqiriladi)."""
    start = week_start(now)
    _c.execute(
        "INSERT OR IGNORE INTO tournaments(start_ts, end_ts, state) VALUES(?, ?, 'open')",
        (start, start + WEEK),
    )
    return _c.execute("SELECT * FROM tournaments WHERE start_ts = ?", (start,)).fetchone()


def join(uid: int, now=None):
    """Joriy turnirga qo'shiladi. Qaytaradi: (True, None) yoki (None, xabar)."""
    if not _valid_id(uid):
        return None, "Noto'g'ri o'yinchi"
    now = int(now if now is not None else time.time())
    try:
        _c.execute("BEGIN IMMEDIATE")
        t = _ensure(now)
        if t["state"] != "open" or now >= t["end_ts"] - JOIN_CLOSE_BEFORE:
            _c.rollback()
            return None, "Ro'yxatdan o'tish yopilgan"
        u = _c.execute("SELECT banned FROM users WHERE id = ?", (uid,)).fetchone()
        if u is None or u["banned"]:
            _c.rollback()
            return None, "O'yinchi topilmadi"
        if _c.execute("SELECT 1 FROM tournament_entries WHERE tid = ? AND uid = ?", (t["id"], uid)).fetchone():
            _c.rollback()
            return None, "Siz allaqachon qatnashyapsiz"
        fee = int(db.get_setting("tournament_entry_fee"))
        cur = _c.execute(
            "UPDATE users SET hearts = hearts - ? WHERE id = ? AND hearts >= ?", (fee, uid, fee)
        )
        if cur.rowcount != 1:
            _c.rollback()
            return None, "Yurak yetarli emas (%d kerak)" % fee
        _c.execute(
            "INSERT INTO tournament_entries(tid, uid, ts, fee) VALUES(?, ?, ?, ?)", (t["id"], uid, now, fee)
        )
        db.record_economy(uid, "tournament_entry", hearts_delta=-fee,
                          reference_type="tournament", reference_id=str(t["id"]), note="Turnirga kirish to'lovi")
        _c.execute("UPDATE tournaments SET pool = pool + ? WHERE id = ?", (fee, t["id"]))
        _c.commit()
        return True, None
    except Exception:
        _c.rollback()
        raise


def record_duel_win(winner: int, loser: int, now=None) -> bool:
    """Duel g'olibiga ball (ikkalasi ham joriy turnirda bo'lsa, juftlik uchun kuniga 1 marta). True = hisoblandi."""
    if not (_valid_id(winner) and _valid_id(loser)) or winner == loser:
        return False
    now = int(now if now is not None else time.time())
    try:
        _c.execute("BEGIN IMMEDIATE")
        t = _c.execute(
            "SELECT * FROM tournaments WHERE state = 'open' AND start_ts <= ? AND end_ts > ?", (now, now)
        ).fetchone()
        if t is None:
            _c.rollback()
            return False
        n = _c.execute(
            "SELECT COUNT(*) FROM tournament_entries WHERE tid = ? AND uid IN (?, ?)", (t["id"], winner, loser)
        ).fetchone()[0]
        if n != 2:
            _c.rollback()
            return False
        cur = _c.execute(
            "INSERT OR IGNORE INTO tournament_wins(tid, winner, loser, day) VALUES(?, ?, ?, ?)",
            (t["id"], winner, loser, now // 86400),
        )
        if cur.rowcount != 1:
            _c.rollback()
            return False
        _c.execute("UPDATE tournament_entries SET score = score + 1 WHERE tid = ? AND uid = ?", (t["id"], winner))
        _c.commit()
        return True
    except Exception:
        _c.rollback()
        raise


def _order_sql():
    return "ORDER BY e.score DESC, e.ts ASC, e.uid ASC"


def info(uid: int, now=None) -> dict:
    """Joriy turnir holati (ekran uchun): vaqt, fond, qatnashchilar, top, mening o'rnim, oxirgi turnir g'oliblari."""
    now = int(now if now is not None else time.time())
    try:
        _c.execute("BEGIN IMMEDIATE")
        t = _ensure(now)
        _c.commit()
    except Exception:
        _c.rollback()
        raise

    n = _c.execute("SELECT COUNT(*) FROM tournament_entries WHERE tid = ?", (t["id"],)).fetchone()[0]
    top = _c.execute(
        f"""SELECT e.uid AS id, u.name AS name, e.score AS score
            FROM tournament_entries e JOIN users u ON u.id = e.uid
            WHERE e.tid = ? AND u.banned = 0 {_order_sql()} LIMIT ?""",
        (t["id"], TOP_N),
    ).fetchall()

    mine = _c.execute("SELECT ts, score FROM tournament_entries WHERE tid = ? AND uid = ?", (t["id"], uid)).fetchone() \
        if _valid_id(uid) else None
    rank = 0
    if mine:
        rank = _c.execute(
            """SELECT COUNT(*) FROM tournament_entries e JOIN users u ON u.id = e.uid
               WHERE e.tid = ? AND u.banned = 0 AND (e.score > ? OR (e.score = ? AND (e.ts < ? OR (e.ts = ? AND e.uid < ?))))""",
            (t["id"], mine["score"], mine["score"], mine["ts"], mine["ts"], uid),
        ).fetchone()[0] + 1

    last = _c.execute(
        "SELECT id, state FROM tournaments WHERE state IN ('done', 'cancelled') ORDER BY id DESC LIMIT 1"
    ).fetchone()
    last_top = []
    if last and last["state"] == "done":
        last_top = [
            {"id": r["id"], "name": r["name"], "prize": r["prize"]}
            for r in _c.execute(
                f"""SELECT e.uid AS id, COALESCE(u.name, '?') AS name, e.prize AS prize
                    FROM tournament_entries e LEFT JOIN users u ON u.id = e.uid
                    WHERE e.tid = ? AND e.prize > 0 ORDER BY e.prize DESC, e.score DESC LIMIT 3""",
                (last["id"],),
            ).fetchall()
        ]

    return {
        "id": t["id"], "start": t["start_ts"], "end": t["end_ts"], "left": max(0, t["end_ts"] - now),
        "fee": int(db.get_setting("tournament_entry_fee")), "pool": t["pool"], "prize_pool": t["pool"] - t["pool"] * FEE_PERCENT // 100,
        "players": n, "min_players": MIN_PLAYERS,
        "joined": mine is not None, "can_join": mine is None and now < t["end_ts"] - JOIN_CLOSE_BEFORE,
        "my_score": mine["score"] if mine else 0, "my_rank": rank,
        "top": [{"id": r["id"], "name": r["name"], "score": r["score"]} for r in top],
        "last": last_top,
    }


def settle_due(now=None) -> list:
    """Muddati tugagan ochiq turnirlarni yopadi. Qaytaradi: [{tid, cancelled, prizes:[{uid, rank, prize}], refunded:[{uid, fee}]}]."""
    now = int(now if now is not None else time.time())
    out = []
    ids = [r["id"] for r in _c.execute("SELECT id FROM tournaments WHERE state = 'open' AND end_ts <= ?", (now,))]
    for tid in ids:
        try:
            _c.execute("BEGIN IMMEDIATE")
            t = _c.execute("SELECT * FROM tournaments WHERE id = ? AND state = 'open'", (tid,)).fetchone()
            if t is None:
                _c.rollback()
                continue
            entries = _c.execute(
                "SELECT e.uid, e.fee, e.score FROM tournament_entries e WHERE e.tid = ? " + _order_sql(), (tid,)
            ).fetchall()
            cand = _c.execute(
                f"""SELECT e.uid FROM tournament_entries e JOIN users u ON u.id = e.uid
                    WHERE e.tid = ? AND e.score > 0 AND u.banned = 0 {_order_sql()} LIMIT {len(PRIZE_SHARES)}""",
                (tid,),
            ).fetchall()

            if len(entries) < MIN_PLAYERS or not cand:
                refunded = []
                for e in entries:
                    cur = _c.execute("UPDATE users SET hearts = hearts + ? WHERE id = ?", (e["fee"], e["uid"]))
                    if cur.rowcount == 1:
                        db.record_economy(e["uid"], "tournament_refund", hearts_delta=e["fee"],
                                          reference_type="tournament", reference_id=str(tid),
                                          note="Turnir bekor qilindi; kirish to'lovi qaytarildi")
                        refunded.append({"uid": e["uid"], "fee": e["fee"]})
                _c.execute("UPDATE tournaments SET state = 'cancelled' WHERE id = ?", (tid,))
                _c.commit()
                out.append({"tid": tid, "cancelled": True, "prizes": [], "refunded": refunded})
                continue

            burned = t["pool"] * FEE_PERCENT // 100
            commission = burned
            payout = t["pool"] - burned
            base = PRIZE_SHARES[:len(cand)]
            amounts = [payout * b // sum(base) for b in base]
            amounts[0] += payout - sum(amounts)  # qoldiq birinchi o'ringa

            prizes = []
            for rank, (row, amt) in enumerate(zip(cand, amounts), start=1):
                cur = _c.execute("UPDATE users SET hearts = hearts + ? WHERE id = ?", (amt, row["uid"]))
                if cur.rowcount == 1:
                    db.record_economy(row["uid"], "tournament_prize", hearts_delta=amt,
                                      reference_type="tournament", reference_id=str(tid),
                                      note="Turnir sovrini, o'rin {}".format(rank))
                    _c.execute("UPDATE tournament_entries SET prize = ? WHERE tid = ? AND uid = ?", (amt, tid, row["uid"]))
                    prizes.append({"uid": row["uid"], "rank": rank, "prize": amt})
                else:
                    burned += amt  # hisob o'chirilgan: sovrin yo'qoladi
            if commission:
                db.record_economy_system(
                    "tournament_commission", commission, reference_type="tournament", reference_id=str(tid),
                    note="Haftalik turnir fondidan tizim komissiyasi",
                )
            unclaimed = burned - commission
            if unclaimed:
                db.record_economy_system(
                    "tournament_unclaimed_prize", unclaimed, reference_type="tournament", reference_id=str(tid),
                    note="Mavjud bo'lmagan o'yinchi hisobiga berilmagan sovrin",
                )
            _c.execute("UPDATE tournaments SET state = 'done', burned = ? WHERE id = ?", (burned, tid))
            _c.commit()
            out.append({"tid": tid, "cancelled": False, "prizes": prizes, "refunded": []})
        except Exception:
            _c.rollback()
            raise
    return out
