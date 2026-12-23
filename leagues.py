"""Doimiy va mavsumiy ligalar. Mavsumiy XP umrboqiy XPdan alohida hisoblanadi."""
import time

import db

LEAGUES = [
    {"id": "bronze", "name": "Bronza", "icon": "🥉", "min": 0},
    {"id": "silver", "name": "Kumush", "icon": "🥈", "min": 100},
    {"id": "gold", "name": "Oltin", "icon": "🥇", "min": 400},
    {"id": "platinum", "name": "Platina", "icon": "💠", "min": 1000},
    {"id": "diamond", "name": "Olmos", "icon": "💎", "min": 2500},
    {"id": "champion", "name": "Chempion", "icon": "👑", "min": 6000},
]

# Har oy UTC bo'yicha yangi mavsum boshlanadi. Sovrinlar faqat top-3 ga beriladi.
SEASON_REWARDS = (100, 60, 30)
SEASON_TOP_LIMIT = 20
_c = db._db


def _index(xp) -> int:
    if isinstance(xp, bool) or not isinstance(xp, int):
        xp = 0
    idx = 0
    for i, lg in enumerate(LEAGUES):
        if xp >= lg["min"]:
            idx = i
    return idx


def league_of(xp) -> dict:
    """Umumiy XP bo'yicha liga."""
    i = _index(xp)
    cur = LEAGUES[i]
    nxt = LEAGUES[i + 1] if i + 1 < len(LEAGUES) else None
    return {
        "id": cur["id"], "name": cur["name"], "icon": cur["icon"], "min": cur["min"],
        "next": nxt["min"] if nxt else None, "next_name": nxt["name"] if nxt else None,
    }


def brief(xp) -> dict:
    """Reyting qatorlari uchun qisqa ko'rinish."""
    cur = LEAGUES[_index(xp)]
    return {"icon": cur["icon"], "name": cur["name"]}


def _init_seasons() -> None:
    """Jadval va triggerlar: barcha XP berish yo'llari mavsumga ham yoziladi."""
    _c.execute(
        """CREATE TABLE IF NOT EXISTS league_seasons(
            id TEXT PRIMARY KEY,
            starts_at INTEGER NOT NULL,
            ends_at INTEGER NOT NULL,
            settled INTEGER NOT NULL DEFAULT 0
        )"""
    )
    _c.execute(
        """CREATE TABLE IF NOT EXISTS league_season_scores(
            season_id TEXT NOT NULL,
            uid INTEGER NOT NULL,
            xp INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(season_id, uid)
        )"""
    )
    _c.execute(
        """CREATE TABLE IF NOT EXISTS league_season_results(
            season_id TEXT NOT NULL,
            rank INTEGER NOT NULL,
            uid INTEGER NOT NULL,
            xp INTEGER NOT NULL,
            reward INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY(season_id, rank),
            UNIQUE(season_id, uid)
        )"""
    )
    _c.execute(
        """CREATE TABLE IF NOT EXISTS league_season_notifications(
            season_id TEXT NOT NULL,
            uid INTEGER NOT NULL,
            rank INTEGER NOT NULL,
            reward INTEGER NOT NULL,
            sent_at INTEGER,
            PRIMARY KEY(season_id, uid)
        )"""
    )
    # Trigger DB orqali XP oshiriladigan barcha yo'llarni qamrab oladi.
    # XP kamaytirilsa, mavsumiy natija kamaymaydi.
    _c.execute(
        """CREATE TRIGGER IF NOT EXISTS trg_league_season_xp
        AFTER UPDATE OF xp ON users
        WHEN NEW.xp > OLD.xp
        BEGIN
            INSERT OR IGNORE INTO league_seasons(id, starts_at, ends_at, settled)
            VALUES(
                strftime('%Y-%m', 'now'),
                CAST(strftime('%s', date('now', 'start of month')) AS INTEGER),
                CAST(strftime('%s', date('now', 'start of month', '+1 month')) AS INTEGER),
                0
            );
            INSERT INTO league_season_scores(season_id, uid, xp)
            VALUES(strftime('%Y-%m', 'now'), NEW.id, NEW.xp - OLD.xp)
            ON CONFLICT(season_id, uid) DO UPDATE
            SET xp = league_season_scores.xp + excluded.xp;
        END"""
    )
    _c.commit()


_init_seasons()


def _ensure_current(now: int) -> str:
    """Joriy UTC oy mavsumini yaratadi; mavjud natijalarga tegmaydi."""
    row = _c.execute(
        """SELECT strftime('%Y-%m', ?, 'unixepoch') AS sid,
                  CAST(strftime('%s', date(?, 'unixepoch', 'start of month')) AS INTEGER) AS starts,
                  CAST(strftime('%s', date(?, 'unixepoch', 'start of month', '+1 month')) AS INTEGER) AS ends""",
        (now, now, now),
    ).fetchone()
    sid = row["sid"]
    _c.execute(
        "INSERT OR IGNORE INTO league_seasons(id, starts_at, ends_at, settled) VALUES(?,?,?,0)",
        (sid, row["starts"], row["ends"]),
    )
    _c.commit()
    return sid


def _settle_due(now: int) -> None:
    """Tugagan mavsumlarni bir martalik tranzaksiyada yopadi va top-3 ga sovrin beradi."""
    try:
        _c.execute("BEGIN IMMEDIATE")
        seasons = _c.execute(
            "SELECT id FROM league_seasons WHERE ends_at <= ? AND settled = 0 ORDER BY starts_at",
            (now,),
        ).fetchall()
        for season in seasons:
            sid = season["id"]
            rows = _c.execute(
                """SELECT s.uid, s.xp
                   FROM league_season_scores s
                   JOIN users u ON u.id = s.uid
                   WHERE s.season_id = ? AND u.banned = 0
                   ORDER BY s.xp DESC, s.uid ASC
                   LIMIT 100""",
                (sid,),
            ).fetchall()
            for rank, row in enumerate(rows, 1):
                reward = SEASON_REWARDS[rank - 1] if rank <= len(SEASON_REWARDS) else 0
                _c.execute(
                    """INSERT OR IGNORE INTO league_season_results(season_id, rank, uid, xp, reward)
                       VALUES(?,?,?,?,?)""",
                    (sid, rank, row["uid"], row["xp"], reward),
                )
                if reward:
                    cur = _c.execute(
                        "UPDATE users SET hearts = hearts + ? WHERE id = ? AND banned = 0",
                        (reward, row["uid"]),
                    )
                    if cur.rowcount == 1:
                        db.record_economy(row["uid"], "league_reward", hearts_delta=reward,
                                          reference_type="league_season", reference_id=sid,
                                          note="Liga mavsumi sovrini")
                    _c.execute(
                        """INSERT OR IGNORE INTO league_season_notifications
                           (season_id, uid, rank, reward, sent_at) VALUES(?,?,?,?,NULL)""",
                        (sid, row["uid"], rank, reward),
                    )
            # Natijalar jadvalga ko'chdi; batafsil ball qatorlarini saqlab o'tirish shart emas.
            _c.execute("DELETE FROM league_season_scores WHERE season_id = ?", (sid,))
            _c.execute("UPDATE league_seasons SET settled = 1 WHERE id = ?", (sid,))
        _c.commit()
    except Exception:
        _c.rollback()
        raise


def settle_due(now=None) -> None:
    """Serverga kirishda tugagan mavsumlarni yopadi; mukofotlar qayta berilmaydi."""
    now = int(time.time() if now is None else now)
    _ensure_current(now)
    _settle_due(now)


def season_info(uid: int, now=None) -> dict:
    """Joriy mavsum, shaxsiy natija, jadval va oxirgi mavsumlardagi o'rinlarni qaytaradi."""
    if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
        return {"season_id": "", "starts_at": 0, "ends_at": 0, "left": 0,
                "my_xp": 0, "my_rank": 0, "league": league_of(0), "top": [], "history": []}
    now = int(time.time() if now is None else now)
    sid = _ensure_current(now)
    _settle_due(now)
    season = _c.execute(
        "SELECT starts_at, ends_at FROM league_seasons WHERE id = ?", (sid,)
    ).fetchone()
    me = _c.execute(
        """SELECT s.xp FROM league_season_scores s
           JOIN users u ON u.id = s.uid
           WHERE s.season_id = ? AND s.uid = ? AND u.banned = 0""",
        (sid, uid),
    ).fetchone()
    my_xp = me["xp"] if me else 0
    my_rank = 0
    if me:
        my_rank = _c.execute(
            """SELECT COUNT(*) + 1
               FROM league_season_scores s JOIN users u ON u.id = s.uid
               WHERE s.season_id = ? AND u.banned = 0
                 AND (s.xp > ? OR (s.xp = ? AND s.uid < ?))""",
            (sid, my_xp, my_xp, uid),
        ).fetchone()[0]
    rows = _c.execute(
        """SELECT s.uid, u.name, s.xp
           FROM league_season_scores s JOIN users u ON u.id = s.uid
           WHERE s.season_id = ? AND u.banned = 0
           ORDER BY s.xp DESC, s.uid ASC LIMIT ?""",
        (sid, SEASON_TOP_LIMIT),
    ).fetchall()
    top = [
        {"id": row["uid"], "name": row["name"], "xp": row["xp"],
         "league": brief(row["xp"]), "rank": i}
        for i, row in enumerate(rows, 1)
    ]
    history_rows = _c.execute(
        """SELECT r.season_id, r.rank, r.xp, r.reward
           FROM league_season_results r
           WHERE r.uid = ?
           ORDER BY r.season_id DESC LIMIT 6""",
        (uid,),
    ).fetchall()
    history = [
        {"season_id": row["season_id"], "rank": row["rank"],
         "xp": row["xp"], "reward": row["reward"]}
        for row in history_rows
    ]
    return {
        "season_id": sid, "starts_at": season["starts_at"], "ends_at": season["ends_at"],
        "left": max(0, season["ends_at"] - now), "my_xp": my_xp, "my_rank": my_rank,
        "league": league_of(my_xp), "top": top, "history": history,
    }


def pending_notifications(limit: int = 50) -> list:
    """Telegramga yuborilishi kerak bo'lgan mavsum sovrinlari xabarlari."""
    if isinstance(limit, bool) or not isinstance(limit, int):
        limit = 50
    limit = max(1, min(limit, 100))
    rows = _c.execute(
        """SELECT season_id, uid, rank, reward
           FROM league_season_notifications
           WHERE sent_at IS NULL
           ORDER BY season_id, rank
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [
        {"season_id": r["season_id"], "uid": r["uid"], "rank": r["rank"], "reward": r["reward"]}
        for r in rows
    ]


def mark_notification_sent(season_id: str, uid: int) -> bool:
    """Xabar Telegram tomonidan qabul qilingach navbatdan chiqaradi."""
    if not isinstance(season_id, str) or not season_id or not _valid_uid(uid):
        return False
    cur = _c.execute(
        """UPDATE league_season_notifications SET sent_at = ?
           WHERE season_id = ? AND uid = ? AND sent_at IS NULL""",
        (int(time.time()), season_id, uid),
    )
    _c.commit()
    return cur.rowcount == 1


def _valid_uid(uid) -> bool:
    return isinstance(uid, int) and not isinstance(uid, bool) and uid > 0
