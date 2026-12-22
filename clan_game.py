"""Klan: ws xabarlari. Bazaviy (xavfsiz) qism: clans.py.

Mijoz -> server:  clan_info {} | clan_find {q} | clan_create {name, icon} | clan_join {id} | clan_leave {} | clan_kick {id}
Server -> mijoz:  clan_info {clan, cooldown, create_cost, max_members, icons[, list]}, clan_list {list}, clan_err {msg},
                  clan_kicked {} (chiqarilgan o'yinchiga)
"""
import json

import clans


async def handle(ws, uid: int, kind: str, data: dict, notify) -> bool:
    """Xabarni qayta ishlaydi. Qaytaradi: True bo'lsa o'yinchining yuragi o'zgargan (chaqiruvchi yangilaydi).
    notify(uid, msg) - boshqa onlayn o'yinchiga xabar yuborish."""

    async def send(msg):
        await ws.send_str(json.dumps(msg))

    async def err(msg):
        await send({"t": "clan_err", "msg": msg})

    async def info():
        out = clans.info(uid)
        if out["clan"] is None:
            out["list"] = clans.top()  # klansiz o'yinchiga qo'shilish uchun ro'yxat
        await send({"t": "clan_info", **out})

    # ID faqat musbat butun son bo'lishi kerak. bool ham Python'da int
    # hisoblangani uchun alohida rad etiladi; float/string avtomatik aylantirilmaydi.
    if kind == "clan_join":
        clan_id = data.get("id")
        if not isinstance(clan_id, int) or isinstance(clan_id, bool) or clan_id <= 0:
            await err("Noto'g'ri so'rov")
            return False
    elif kind == "clan_kick":
        target = data.get("id")
        if not isinstance(target, int) or isinstance(target, bool) or target <= 0:
            await err("Noto'g'ri so'rov")
            return False

    if kind == "clan_info":
        await info()
    elif kind == "clan_find":
        q = data.get("q")
        await send({"t": "clan_list", "list": clans.find(q if isinstance(q, str) else "")})
    elif kind == "clan_create":
        icon = data.get("icon")
        clan_id, e = clans.create(uid, data.get("name"), icon if isinstance(icon, str) else "")
        if e:
            await err(e)
            return False
        await info()
        return True  # yaratish narxi ayirildi
    elif kind == "clan_join":
        ok, e = clans.join(uid, clan_id)
        if e:
            await err(e)
        else:
            await info()
    elif kind == "clan_leave":
        res, e = clans.leave(uid)
        if e:
            await err(e)
        else:
            await info()
    elif kind == "clan_kick":
        ok, e = clans.kick(uid, target)
        if e:
            await err(e)
        else:
            await notify(target, {"t": "clan_kicked"})
            await info()
    return False
