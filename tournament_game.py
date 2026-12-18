"""Turnir: ws xabarlari va hafta oxirida avtomatik yakunlash. Bazaviy (xavfsiz) qism: tournaments.py.

Mijoz -> server:  tour_info {} | tour_join {}
Server -> mijoz:  tour_info {...holat}, tour_err {msg}, tour_prize {rank, prize}, tour_refund {fee}
"""
import asyncio
import json
import logging

import tournaments

log = logging.getLogger("bottle")


async def handle(ws, uid: int, kind: str) -> bool:
    """Xabarni qayta ishlaydi. Qaytaradi: True bo'lsa o'yinchining yuragi o'zgargan (chaqiruvchi yangilaydi)."""
    changed = False
    if kind == "tour_join":
        ok, err = tournaments.join(uid)
        if err:
            await ws.send_str(json.dumps({"t": "tour_err", "msg": err}))
            return False
        changed = True
    await ws.send_str(json.dumps({"t": "tour_info", **tournaments.info(uid)}))
    return changed


async def settle_loop(on_settled, interval: float = 60):
    """Har daqiqada muddati tugagan turnirlarni yopadi; har bir natija uchun on_settled(res) chaqiriladi."""
    while True:
        try:
            for res in tournaments.settle_due():
                try:
                    await on_settled(res)
                except Exception:
                    log.exception("Turnir natijasini yuborishda xato")
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Turnirni yakunlashda xato")
        await asyncio.sleep(interval)
