"""Missiyalar: ws xabarlari. Bazaviy (xavfsiz) qism: missions.py.

Mijoz -> server:  mission_info {} | mission_claim {id}
Server -> mijoz:  mission_info {missions[], daily_left, weekly_left}, mission_claimed {id, hearts, xp}, mission_err {msg}
"""
import json

import missions


async def handle(ws, uid: int, kind: str, data: dict) -> bool:
    """Qaytaradi: True bo'lsa o'yinchining yurak/XP si o'zgargan (chaqiruvchi yangilaydi)."""

    async def send(msg):
        await ws.send_str(json.dumps(msg))

    changed = False
    if kind == "mission_claim":
        res, err = missions.claim(uid, data.get("id"))
        if err:
            await send({"t": "mission_err", "msg": err})
        else:
            await send({"t": "mission_claimed", **res})
            changed = True
    await send({"t": "mission_info", **missions.info(uid)})
    return changed
