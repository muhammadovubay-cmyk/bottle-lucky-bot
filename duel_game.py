"""Duel o'yin mantiqi: ws xabarlari, taymerlar va bildirishnomalar. Bazaviy (xavfsiz) qism: duels.py.

Mijoz -> server:  duel_challenge {to, stake} | duel_accept {id} | duel_decline {id}
Server -> mijoz:  duel_sent, duel_invite, duel_start, duel_result, duel_end, duel_err
"""
import asyncio
import json
import logging

import db
import duels
import missions
import tournaments

log = logging.getLogger("bottle")

DUEL_SPIN_SECONDS = 4
pending: dict = {}  # duel_id -> {"a", "b", "room", "task"}


async def _send(room, uid, msg):
    p = room.players.get(uid)
    if p:
        try:
            await p["ws"].send_str(json.dumps(msg))
        except Exception:
            pass


async def _sync(room, *uids):
    """Bazadagi yangi yurak/XP ni stoldagi o'yinchilarga ko'rsatadi."""
    for u in uids:
        if u in room.players:
            st = db.load_user(u)
            room.players[u]["hearts"] = st["hearts"]
            room.players[u]["xp"] = st["xp"]
    await room.broadcast(room.state())


async def _expire(duel_id: int):
    await asyncio.sleep(duels.OPEN_TTL)
    info = pending.pop(duel_id, None)
    if not info:
        return
    if duels.cancel(duel_id):
        for u in (info["a"], info["b"]):
            await _send(info["room"], u, {"t": "duel_end", "id": duel_id, "reason": "expired"})
        await _sync(info["room"], info["a"])


async def drop_duels(uid: int):
    """O'yinchi stoldan chiqsa (uzildi, boshqa stolga o'tdi): uning ochiq duellari bekor qilinadi, tikish qaytariladi."""
    for duel_id, info in list(pending.items()):
        if uid in (info["a"], info["b"]):
            pending.pop(duel_id, None)
            info["task"].cancel()
            if duels.cancel(duel_id):
                other = info["b"] if uid == info["a"] else info["a"]
                await _send(info["room"], other, {"t": "duel_end", "id": duel_id, "reason": "left"})
                await _sync(info["room"], info["a"])


async def _finish(room, res: dict):
    await asyncio.sleep(DUEL_SPIN_SECONDS)
    loser = res["b"] if res["winner"] == res["a"] else res["a"]
    await _sync(room, res["a"], res["b"])
    await room.broadcast({"t": "duel_result", "id": res["id"], "winner": res["winner"], "loser": loser,
                          "stake": res["stake"], "payout": res["payout"], "fee": res["fee"]})


async def handle(ws, room, uid: int, kind: str, data: dict):
    async def err(msg):
        await ws.send_str(json.dumps({"t": "duel_err", "msg": msg}))

    try:
        if kind == "duel_challenge":
            to = int(data.get("to"))
            stake = int(data.get("stake"))
        else:
            duel_id = int(data.get("id"))
    except (TypeError, ValueError, OverflowError):
        return

    if kind == "duel_challenge":
        if to == uid or to not in room.players:
            return await err("O'yinchi stolda emas")
        duel_id, e = duels.create(uid, to, stake)
        if e:
            return await err(e)
        pending[duel_id] = {"a": uid, "b": to, "room": room, "task": asyncio.create_task(_expire(duel_id))}
        an, bn = room.players[uid]["name"], room.players[to]["name"]
        await ws.send_str(json.dumps({"t": "duel_sent", "id": duel_id, "to": to, "name": bn,
                                      "stake": stake, "ttl": duels.OPEN_TTL}))
        await _send(room, to, {"t": "duel_invite", "id": duel_id, "from": uid, "name": an,
                               "stake": stake, "ttl": duels.OPEN_TTL})
        await _sync(room, uid)  # tikish ayirildi

    elif kind == "duel_accept":
        info = pending.get(duel_id)
        if not info or info["b"] != uid or info["room"] is not room or info["a"] not in room.players:
            return await err("Duel topilmadi yoki tugagan")
        res, e = duels.accept(duel_id, uid)
        if e:
            return await err(e)
        pending.pop(duel_id, None)
        info["task"].cancel()
        try:  # turnir balli (xato bo'lsa duelga ta'sir qilmaydi)
            tournaments.record_duel_win(res["winner"], res["b"] if res["winner"] == res["a"] else res["a"])
        except Exception:
            log.exception("Turnir balli yozilmadi")
        missions.record(res["winner"], "duel_win")  # missiya hisobi (hech qachon istisno ko'tarmaydi)
        await room.broadcast({"t": "duel_start", "id": duel_id, "a": res["a"], "b": res["b"],
                              "an": room.players[res["a"]]["name"], "bn": room.players[res["b"]]["name"],
                              "stake": res["stake"], "secs": DUEL_SPIN_SECONDS})
        asyncio.create_task(_finish(room, res))

    else:  # duel_decline: B rad etadi yoki A bekor qiladi
        info = pending.get(duel_id)
        if not info or uid not in (info["a"], info["b"]):
            return
        if duels.cancel(duel_id, by=uid):
            pending.pop(duel_id, None)
            info["task"].cancel()
            reason = "declined" if uid == info["b"] else "cancelled"
            for u in (info["a"], info["b"]):
                await _send(info["room"], u, {"t": "duel_end", "id": duel_id, "reason": reason})
            await _sync(info["room"], info["a"])
