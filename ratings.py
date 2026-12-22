"""Reyting: eng ko'p o'pich, eng ko'p olingan sovg'a, XP. Yuraklar faqat balans (reytingga kirmaydi)."""
import db
import gifts  # noqa: F401  (gifts jadvalini yaratadi)
import leagues

_c = db._db
KINDS = ("kisses", "gifts", "xp")

_c.execute("CREATE TABLE IF NOT EXISTS kiss_stats(uid INTEGER PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0)")
_c.commit()


def _valid_id(x) -> bool:
    return isinstance(x, int) and not isinstance(x, bool) and x > 0


def add_kiss(uid: int) -> None:
    """O'zaro o'pich hisobiga +1."""
    if not _valid_id(uid):
        return
    _c.execute(
        "INSERT INTO kiss_stats(uid, n) VALUES(?, 1) ON CONFLICT(uid) DO UPDATE SET n = n + 1",
        (uid,),
    )
    _c.commit()


def top(kind: str, limit: int = 20) -> list:
    """kind: 'kisses' | 'gifts' | 'xp'. Har qator: id, name, photo, level, league, score."""
    if kind not in KINDS:
        return []
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        limit = 20
    limit = min(limit, 100)

    if kind == "kisses":
        sql = """
            SELECT u.id, u.name, u.photo, u.xp, k.n AS score
            FROM kiss_stats k JOIN users u ON u.id = k.uid
            WHERE k.n > 0 AND u.banned = 0
            ORDER BY k.n DESC, u.xp DESC, u.id LIMIT ?"""
    elif kind == "gifts":
        sql = """
            SELECT u.id, u.name, u.photo, u.xp, COUNT(*) AS score
            FROM gifts g JOIN users u ON u.id = g.receiver
            WHERE u.banned = 0
            GROUP BY u.id
            ORDER BY score DESC, u.xp DESC, u.id LIMIT ?"""
    else:
        sql = """
            SELECT id, name, photo, xp, xp AS score
            FROM users WHERE banned = 0
            ORDER BY xp DESC, id LIMIT ?"""

    rows = _c.execute(sql, (limit,)).fetchall()
    return [
        {"id": r["id"], "name": r["name"], "photo": r["photo"],
         "level": db.level_of(r["xp"]), "league": leagues.brief(r["xp"]), "score": r["score"]}
        for r in rows
    ]


def rank_in(kind: str, uid: int) -> int:
    """Reytingdagi aniq o'rin (0 = reytingga kirmagan).

    Teng natijada top() dagi tartib qo'llanadi: avval XP, keyin Telegram ID.
    Shu sabab profil o'rni va reyting ro'yxatidagi raqamlar doim mos keladi.
    """
    if kind not in KINDS or not _valid_id(uid):
        return 0

    user = _c.execute("SELECT xp, banned FROM users WHERE id=?", (uid,)).fetchone()
    if user is None or user["banned"]:
        return 0
    my_xp = user["xp"]

    if kind == "kisses":
        row = _c.execute("SELECT n FROM kiss_stats WHERE uid=?", (uid,)).fetchone()
        mine = row["n"] if row else 0
        if mine <= 0:
            return 0
        higher = _c.execute(
            """SELECT COUNT(*) FROM kiss_stats k
               JOIN users u ON u.id = k.uid
               WHERE u.banned = 0 AND (
                   k.n > ? OR
                   (k.n = ? AND (u.xp > ? OR (u.xp = ? AND u.id < ?)))
               )""",
            (mine, mine, my_xp, my_xp, uid),
        ).fetchone()[0]
    elif kind == "gifts":
        mine = _c.execute("SELECT COUNT(*) FROM gifts WHERE receiver=?", (uid,)).fetchone()[0]
        if mine <= 0:
            return 0
        higher = _c.execute(
            """SELECT COUNT(*) FROM (
                   SELECT g.receiver, COUNT(*) AS score, u.xp
                   FROM gifts g JOIN users u ON u.id = g.receiver
                   WHERE u.banned = 0
                   GROUP BY g.receiver
               ) WHERE score > ? OR
                       (score = ? AND (xp > ? OR (xp = ? AND receiver < ?)))""",
            (mine, mine, my_xp, my_xp, uid),
        ).fetchone()[0]
    else:
        higher = _c.execute(
            """SELECT COUNT(*) FROM users
               WHERE banned = 0 AND (
                   xp > ? OR (xp = ? AND id < ?)
               )""",
            (my_xp, my_xp, uid),
        ).fetchone()[0]

    return higher + 1


def profile_stats(uid: int) -> dict:
    """Profil statistikasi uchun: o'pichlar, sovg'alar soni, XP bo'yicha o'rin va liga."""
    if not _valid_id(uid):
        return {"kisses": 0, "gifts_in": 0, "gifts_out": 0, "xp_rank": 0, "league": leagues.league_of(0)}
    row = _c.execute("SELECT n FROM kiss_stats WHERE uid=?", (uid,)).fetchone()
    xrow = _c.execute("SELECT xp FROM users WHERE id=?", (uid,)).fetchone()
    return {
        "kisses": row["n"] if row else 0,
        "gifts_in": _c.execute("SELECT COUNT(*) FROM gifts WHERE receiver=?", (uid,)).fetchone()[0],
        "gifts_out": _c.execute("SELECT COUNT(*) FROM gifts WHERE sender=?", (uid,)).fetchone()[0],
        "xp_rank": rank_in("xp", uid),
        "league": leagues.league_of(xrow["xp"] if xrow else 0),
    }
