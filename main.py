import asyncio
import csv
import io
import hashlib
import hmac
import json
import os
import random
import re
import secrets
import time
import zlib
from urllib.parse import parse_qsl

import logging

import aiohttp
from aiohttp import web, WSMsgType
from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    WebAppInfo,
)

import clan_game
import clans
import db
import duel_game
import duels
import gifts
import leagues
import mission_game
import missions
import ratings
import security
import tournament_game
import tournaments
from backup import backup_loop
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bottle")

def need(name: str) -> str:
    v = os.getenv(name, "").strip().strip('"').strip("'").strip()
    if not v:
        raise SystemExit(f"{name} berilmagan: Railway > Variables ichiga {name} ni yozing")
    return v


BOT_TOKEN = need("BOT_TOKEN")
WEBAPP_URL = need("WEBAPP_URL")  # https://... manzil
PORT = int(os.getenv("PORT", "8080"))
DEV = os.getenv("DEV") == "1"  # brauzerda sinash uchun


def _dev_auth_enabled(dev_flag: bool, environ=None) -> bool:
    """Unsigned dev identities are allowed only outside Railway deployments."""
    env = os.environ if environ is None else environ
    railway_markers = (
        "RAILWAY_ENVIRONMENT",
        "RAILWAY_ENVIRONMENT_NAME",
        "RAILWAY_PUBLIC_DOMAIN",
        "RAILWAY_STATIC_URL",
    )
    return bool(dev_flag) and not any(str(env.get(key, "")).strip() for key in railway_markers)


DEV_AUTH = _dev_auth_enabled(DEV)
MAX_SEATS = 6  # bitta stolda eng ko'pi bilan 6 o'yinchi
SPIN_SECONDS = 5
PHOTO_PREFIX = "https://t.me/i/userpic/"
YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
MEDIA_KINDS = {"yt", "yt_stop", "radio_add", "radio_play", "radio_stop", "media_end"}
MAX_QUEUE = 30
BOT_USERNAME = ""  # taklif havolasi uchun (main() da o'rnatiladi)
BOT = None  # Telegram bot obyekti (admin e'lonlari uchun), main() da o'rnatiladi
_PROFILE_REFRESH_AT = {}
_PROFILE_REFRESH_TTL = 45
_AVATAR_CACHE = {}
_AVATAR_CACHE_TTL = 300


async def notify_owner_admin_request(request_id, requester, target, action, reason):
    """Best effort: a failed Telegram delivery never reverses the saved request."""
    if BOT is None:
        log.warning("Admin request %s saved but Telegram bot is unavailable", request_id)
        return
    text = (
        "🛡️ Adminlik so'rovi #" + str(request_id) + "\n"
        + ("Amal: Admin qo'shish" if action == "add" else "Amal: Adminni chetlatish")
        + "\nSo'rovchi ID: " + str(requester)
        + "\nNomzod ID: " + str(target)
        + "\nSabab: " + reason
        + "\nQaror: EGA kabineti → Tasdiqlar"
    )
    results = await asyncio.gather(
        *(BOT.send_message(owner_id, text) for owner_id in db.OWNER_IDS),
        return_exceptions=True,
    )
    for owner_id, result in zip(db.OWNER_IDS, results):
        if isinstance(result, Exception):
            log.warning("Admin request %s Telegram delivery failed for owner %s: %s", request_id, owner_id, type(result).__name__)


async def refresh_telegram_profile(uid: int) -> bool:
    """Telegram Bot API'dan hozirgi ism/avatarni oladi; initData'ga qayta ishonmaydi."""
    now = time.monotonic()
    last_checked = _PROFILE_REFRESH_AT.get(uid)
    if last_checked is not None and now - last_checked < _PROFILE_REFRESH_TTL:
        return False
    _PROFILE_REFRESH_AT[uid] = now
    if len(_PROFILE_REFRESH_AT) > 5000:
        cutoff = now - (_PROFILE_REFRESH_TTL * 2)
        for old_uid, checked_at in list(_PROFILE_REFRESH_AT.items()):
            if checked_at < cutoff:
                _PROFILE_REFRESH_AT.pop(old_uid, None)
    if BOT is None:
        return False

    try:
        chat = await BOT.get_chat(uid)
        name = (getattr(chat, "first_name", "") or "").strip()[:100] or None
        photo = None
        try:
            photos = await BOT.get_user_profile_photos(uid, limit=1)
            if photos.total_count and photos.photos:
                sizes = photos.photos[0]
                best = max(
                    sizes,
                    key=lambda item: (
                        getattr(item, "file_size", 0) or 0,
                        (getattr(item, "width", 0) or 0) * (getattr(item, "height", 0) or 0),
                    ),
                )
                photo = "tgfile:" + best.file_id
            else:
                photo = ""  # foydalanuvchi avatarni olib tashlagan
        except Exception as exc:
            log.warning("Telegram avatarini yangilab bo'lmadi (uid=%s): %s", uid, exc)

        return db.update_telegram_profile(uid, name=name, photo=photo)
    except Exception as exc:
        log.warning("Telegram profilini yangilab bo'lmadi (uid=%s): %s", uid, exc)
        return False


async def apply_profile_refresh(uid: int, room) -> bool:
    """Tasdiqlangan profil o'zgarishini o'yin xonasiga va faol staff panellariga tarqatadi."""
    if not await refresh_telegram_profile(uid) or not room or uid not in room.players:
        return False

    fresh = db.load_user(uid)
    if not isinstance(fresh, dict):
        return False

    room.players[uid]["name"] = fresh["name"]
    room.players[uid]["photo"] = fresh["photo"]
    await room.broadcast(room.state())
    changed_msg = json.dumps({
        "t": "profile_changed", "id": uid,
        "name": fresh["name"], "photo": fresh["photo"],
    })
    # Ochiq admin ro'yxatlaridagi profil ham deploysiz yangilanadi.
    for active_room in list(rooms):
        for staff_uid, staff in list(active_room.players.items()):
            if db.role_of(staff_uid) in ("owner", "chief", "admin"):
                try:
                    await staff["ws"].send_str(changed_msg)
                except Exception:
                    pass
    return True


async def user_avatar(request):
    """Telegram file_id'ni serverda yuklab, tokenni mijozga oshkor qilmasdan beradi."""
    try:
        uid = int(request.match_info.get("uid", ""))
    except (TypeError, ValueError):
        return web.Response(status=404)

    profile = db.load_user(uid)
    if not isinstance(profile, dict):
        return web.Response(status=404)
    marker = profile.get("photo", "")
    if not isinstance(marker, str) or not marker.startswith("tgfile:"):
        return web.Response(status=404)

    file_id = marker[7:]
    if not file_id:
        return web.Response(status=404)

    cached = _AVATAR_CACHE.get(file_id)
    now = time.monotonic()
    if cached and now - cached[0] < _AVATAR_CACHE_TTL:
        payload = cached[1]
    else:
        if BOT is None:
            return web.Response(status=503)
        try:
            tg_file = await BOT.get_file(file_id)
            file_size = getattr(tg_file, "file_size", None)
            if isinstance(file_size, int) and file_size > 512 * 1024:
                return web.Response(status=502)
            buffer = io.BytesIO()
            await BOT.download_file(tg_file.file_path, destination=buffer)
            payload = buffer.getvalue()
            if not payload or len(payload) > 512 * 1024:
                return web.Response(status=502)
            if len(_AVATAR_CACHE) >= 64:
                _AVATAR_CACHE.pop(next(iter(_AVATAR_CACHE)))
            _AVATAR_CACHE[file_id] = (now, payload)
        except Exception as exc:
            log.warning("Avatar faylini yuklab bo'lmadi (uid=%s): %s", uid, exc)
            return web.Response(status=502)

    return web.Response(
        body=payload,
        content_type="image/jpeg",
        headers={
            "Cache-Control": "public, max-age=300",
            "X-Content-Type-Options": "nosniff",
        },
    )

# EGA kabineti uchun qisqa muddatli, bir martalik kirish va brauzer sessiyalari.
_OWNER_LOGIN_TOKENS = {}
_OWNER_SESSIONS = {}
OWNER_LOGIN_TTL = 120
OWNER_SESSION_TTL = 8 * 3600
YT_API_KEY = os.getenv("YT_API_KEY", "").strip().strip('"').strip("'").strip()  # YouTube Data API v3 kaliti (qidiruv va mashhurlar ro'yxati uchun)
YT_REGION = (os.getenv("YT_REGION", "UZ").strip().strip('"').strip("'").strip() or "UZ").upper()   # "mashhur" ro'yxati qaysi davlat bo'yicha

# Frontend: index.html ga tegmasdan, qo'shimcha fayllar sahifaga serverda qo'shiladi.
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
EXT_TAGS = '<link rel="stylesheet" href="/ext.css"><script src="/ext.js"></script>'
SAFE_HEADERS = {"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
# Dastlabki CSP kuzatuv rejimi: hech narsani bloklamaydi, faqat brauzer konsolida buzilishlarni ko'rsatadi.
CSP_REPORT_ONLY = (
    "default-src 'self'; "
    "base-uri 'self'; object-src 'none'; form-action 'self'; "
    "script-src 'self' 'unsafe-inline' https://telegram.org https://cdnjs.cloudflare.com https://www.youtube.com; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: blob: https://t.me https://*.t.me https://i.ytimg.com https://*.ytimg.com https://cdn.jsdelivr.net; "
    "connect-src 'self' wss: https://telegram.org https://www.youtube.com https://fonts.googleapis.com; "
    "frame-src 'self' https://www.youtube.com https://www.youtube-nocookie.com"
)


# ---------- Telegram initData tekshiruvi ----------
def check_init_data(init_data: str):
    if not isinstance(init_data, str) or not init_data:
        return None

    if DEV_AUTH and init_data.startswith("dev:"):
        name = init_data[4:][:20] or "Mehmon"
        return {
            "id": zlib.crc32(name.encode()),
            "first_name": name
        }

    try:
        pairs = parse_qsl(
            init_data,
            keep_blank_values=True,
            max_num_fields=100
        )

        keys = [key for key, value in pairs]

        if len(keys) != len(set(keys)):
            return None

        data = dict(pairs)

        received = data.pop("hash", None)
        if not received:
            return None

        check = "\n".join(
            f"{k}={v}" for k, v in sorted(data.items())
        )

        secret = hmac.new(
            b"WebAppData",
            BOT_TOKEN.encode(),
            hashlib.sha256
        ).digest()

        calc = hmac.new(
            secret,
            check.encode(),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(calc, received):
            return None

        auth_date = int(data.get("auth_date", ""))
        now = int(time.time())

        if auth_date <= 0 or auth_date > now + 60:
            return None

        if now - auth_date > 86400:
            return None

        user = json.loads(data.get("user", ""))

        if not isinstance(user, dict):
            return None

        uid = user.get("id")

        if isinstance(uid, bool) or not isinstance(uid, int) or uid <= 0:
            return None

        return user

    except (ValueError, TypeError, KeyError):
        return None


# ---------- Xonalar ----------
class Room:
    def __init__(self):
        self.players = {}  # uid -> {"name","photo","hearts","xp","ws"}
        self.order = []  # o'tirish tartibi
        self.turn = None
        self.spinning = False
        self.num = None       # stol raqami (ochiq stol: 1, 2, 3...; yopiq stol: 4 xonali kod)
        self.private = False
        self.rid = secrets.token_hex(3)  # xona belgisi (mijoz xonalarni adashtirmasligi uchun)
        # stoldagi umumiy media: video yoki radio (navbat), hamma bir vaqtda eshitadi
        self.media = {"mode": None, "id": None, "by": None, "byname": "", "seq": 0, "ts": 0.0, "queue": [], "now": -1}

    def media_bump(self):
        self.media["seq"] += 1
        self.media["ts"] = time.time()

    def media_snapshot(self):
        mm = self.media
        cur = None
        if mm["mode"] == "video":
            cur = mm["id"]
        elif mm["mode"] == "radio" and 0 <= mm["now"] < len(mm["queue"]):
            cur = mm["queue"][mm["now"]]["id"]
        return {
            "t": "media", "rid": self.rid, "mode": mm["mode"], "id": cur, "by": mm["by"], "byname": mm["byname"],
            "seq": mm["seq"], "start": round(max(0.0, time.time() - mm["ts"]), 1) if mm["mode"] else 0,
            "queue": mm["queue"], "now": mm["now"],
        }

    def state(self):
        return {
            "t": "state",
            "players": [
                {
                    "id": u,
                    "name": self.players[u]["name"],
                    "photo": self.players[u]["photo"],
                    "hearts": self.players[u]["hearts"],
                    "xp": self.players[u]["xp"],
                    "level": db.level_of(self.players[u]["xp"]),
                    "frame": self.players[u].get("frame", ""),
                }
                for u in self.order if u in self.players
            ],
            "turn": self.turn,
            "table": {"num": self.num, "private": self.private, "max": MAX_SEATS},
        }

    async def broadcast(self, msg):
        text = json.dumps(msg)
        for p in list(self.players.values()):
            try:
                await p["ws"].send_str(text)
            except Exception:
                pass

    def next_turn(self, after=None):
        if not self.order:
            self.turn = None
            return
        if after in self.order:
            i = self.order.index(after)
            self.turn = self.order[(i + 1) % len(self.order)]
        else:
            self.turn = self.order[0]


rooms: list[Room] = []


def new_room(private: bool = False) -> Room:
    """Yangi stol faqat kerak bo'lganda ochiladi (oldindan tayyor stollar yo'q)."""
    r = Room()
    r.private = private
    used = {x.num for x in rooms}
    if private:
        while True:
            r.num = random.randint(1000, 9999)
            if r.num not in used:
                break
    else:
        r.num = 1
        while r.num in used:
            r.num += 1
    rooms.append(r)
    return r


def find_room() -> Room:
    """Kirgan o'yinchini birinchi bo'sh ochiq stolga o'tkazadi; hammasi to'lsa yangi stol ochadi."""
    for r in sorted((x for x in rooms if not x.private), key=lambda x: x.num):
        if len(r.order) < MAX_SEATS:
            return r
    return new_room()


async def leave_room(room: Room, uid: int, ws):
    """O'yinchini stoldan chiqaradi (ulanish uzilganda yoki boshqa stolga o'tganda)."""
    if uid in room.players and room.players[uid]["ws"] is ws:
        del room.players[uid]
        room.order.remove(uid)
        await duel_game.drop_duels(uid)  # ochiq duel takliflari bekor qilinadi, tikish qaytariladi
        if room.turn == uid:
            room.next_turn(None)
        if not room.order:
            if room in rooms:
                rooms.remove(room)
        else:
            await room.broadcast(room.state())


def online_count() -> int:
    return sum(len(r.order) for r in rooms)


def frames_payload(uid: int) -> dict:
    return {"t": "frames", "prices": db.FRAMES, "owned": db.owned_frames(uid), "sel": db.get_frame(uid)}


def sit(room: Room, uid: int, entry: dict):
    room.players[uid] = entry
    if uid not in room.order:
        room.order.append(uid)
    if room.turn is None:
        room.turn = uid


async def handle_media(room: Room, uid: int, kind: str, data: dict):
    mm = room.media
    name = room.players[uid]["name"]
    vid = str(data.get("id", ""))
    changed = True
    if kind == "yt":
        if not YT_ID.match(vid):
            return
        mm.update(mode="video", id=vid, by=uid, byname=name)
        room.media_bump()
    elif kind == "yt_stop":
        if mm["mode"] == "video" and (mm["by"] == uid or mm["by"] not in room.players):
            mm["mode"] = None
            room.media_bump()
        else:
            return
    elif kind == "radio_add":
        if not YT_ID.match(vid) or len(mm["queue"]) >= MAX_QUEUE:
            return
        mm["queue"].append({"id": vid, "by": name})
        if mm["mode"] is None:  # hech narsa ijro etilmayotgan bo'lsa radio o'zi boshlanadi
            mm.update(mode="radio", now=len(mm["queue"]) - 1, by=uid, byname=name)
            room.media_bump()
    elif kind == "radio_play":
        try:
            i = int(data.get("i", -1))
        except (TypeError, ValueError, OverflowError):
            return
        if not 0 <= i < len(mm["queue"]):
            return
        mm.update(mode="radio", now=i, by=uid, byname=name)
        room.media_bump()
    elif kind == "radio_stop":
        if mm["mode"] != "radio":
            return
        mm["mode"] = None
        room.media_bump()
    elif kind == "media_end":
        # hamma mijozlar "tugadi" deb yuboradi, faqat birinchisi hisobga olinadi (seq mos kelsa)
        if data.get("seq") != mm["seq"] or mm["mode"] is None:
            return
        if mm["mode"] == "radio" and mm["queue"]:
            mm["now"] = (mm["now"] + 1) % len(mm["queue"])
        else:
            mm["mode"] = None
        room.media_bump()
    else:
        changed = False
    if changed:
        await room.broadcast(room.media_snapshot())


async def finish_spin(room: Room, spinner: int, target: int):
    await asyncio.sleep(SPIN_SECONDS)
    room.spinning = False
    before = {u: db.level_of(db.load_user(u)["xp"]) for u in (spinner, target)}
    # mukofotlar: aylantirgan +1 XP, tanlangan +1 ❤️ va +2 XP (bazaga saqlanadi)
    db.add_stats(spinner, xp=1, spins=1)
    db.add_stats(target, hearts=1, xp=2, picked=1)
    missions.record(spinner, "spin")  # missiya hisobi
    up = []
    for u in (spinner, target):
        st = db.load_user(u)
        lv = db.level_of(st["xp"])
        if lv > before[u]:
            up.append({"id": u, "level": lv})
        if u in room.players:
            room.players[u]["hearts"] = st["hearts"]
            room.players[u]["xp"] = st["xp"]
    await room.broadcast({"t": "result", "from": spinner, "target": target, "up": up})
    room.pair = {"a": spinner, "b": target, "until": time.time() + 12, "sent": {}}
    # shisha kimga tushsa, keyingi aylantirish navbati o'shaniki (u ketib qolgan bo'lsa, ro'yxatdagi keyingisiga)
    if target in room.players:
        room.turn = target
    else:
        room.next_turn(spinner)
    await room.broadcast(room.state())


async def sync_hearts_later(room: Room, uid: int):
    await asyncio.sleep(4.8)
    if uid in room.players:
        st = db.load_user(uid)
        room.players[uid]["hearts"] = st["hearts"]
        await room.broadcast(room.state())


# ====================== ADMIN PANEL (faqat ega va adminlar, Telegram ID bo'yicha) ======================
REACTIONS = {"kiss", "cocktail", "tomato"}
GIFTS = {"rose": ("🌹", 5), "choco": ("🍫", 10), "bear": ("🧸", 20), "gem": ("💎", 50)}
REPORT_REASONS = {"spam", "haqorat", "soxta", "boshqa"}
OWNER_ONLY = {"settings_set", "tgbroadcast", "give_all", "delete_user", "admin_chief", "staff_limits_set", "staff_review"}
MOD_ACTIONS = {"ban", "unban", "mute", "kick", "delete_user"}


def find_online(uid: int):
    for r in rooms:
        if uid in r.players:
            return r, r.players[uid]
    return None, None


async def kick_online(uid: int, msg: str):
    r, e = find_online(uid)
    if e:
        try:
            await e["ws"].send_str(json.dumps({"t": "kicked", "msg": msg}))
            await e["ws"].close()
        except Exception:
            pass


async def refresh_online(uid: int):
    """Bazadagi yangi yurak/XP ni jonli o'yinchiga ham ko'rsatadi."""
    r, e = find_online(uid)
    if e:
        st = db.load_user(uid)
        e["hearts"], e["xp"] = st["hearts"], st["xp"]
        await r.broadcast(r.state())


async def notify_user(uid: int, msg: dict):
    """Onlayn o'yinchiga (qaysi stolda bo'lishidan qat'i nazar) xabar yuboradi."""
    r, e = find_online(uid)
    if e:
        try:
            await e["ws"].send_str(json.dumps(msg))
        except Exception:
            pass


async def on_tour_settled(res: dict):
    """Turnir yakunlandi: onlayn g'oliblarga sovrin, bekor bo'lsa qatnashchilarga qaytarilgan to'lov haqida xabar."""
    notes = [(p["uid"], {"t": "tour_prize", "rank": p["rank"], "prize": p["prize"]}) for p in res["prizes"]]
    notes += [(u, {"t": "tour_refund", "fee": tournaments.ENTRY_FEE}) for u in res["refunded"]]
    for u, msg in notes:
        r, e = find_online(u)
        if e:
            try:
                await e["ws"].send_str(json.dumps(msg))
            except Exception:
                pass
            await refresh_online(u)


async def run_tg_broadcast(ws, rid, text: str, actor_id: int = None):
    sent = failed = total = 0
    status = "completed"
    try:
        for tid in db.all_user_ids():
            total += 1
            try:
                await BOT.send_message(tid, text)
                sent += 1
            except Exception:
                failed += 1
            await asyncio.sleep(0.05)  # Telegram limiti (~30 xabar/soniya) dan oshmaslik uchun
    except asyncio.CancelledError:
        status = "interrupted"
        raise
    except Exception:
        status = "failed"
        log.exception("Telegram ommaviy e'loni kutilmagan xato bilan to'xtadi (actor=%s)", actor_id)
    finally:
        if actor_id is not None:
            try:
                db.log_action(
                    actor_id, "tgbroadcast_result", None,
                    "status={}; sent={}; failed={}; total={}".format(status, sent, failed, total),
                )
            except Exception:
                log.exception("Telegram e'loni natijasini auditga yozib bo'lmadi (actor=%s)", actor_id)
        try:
            await ws.send_str(json.dumps({
                "t": "adm", "rid": rid, "a": "tgbroadcast", "done": True,
                "status": status, "sent": sent, "failed": failed, "total": total,
            }))
        except Exception:
            pass


async def handle_admin(ws, uid: int, data: dict):
    role = db.role_of(uid)
    if not role:
        return
    a = str(data.get("a", ""))
    # EGA kabineti alohida; WebSocket orqali faqat rollarni boshqarish.
    if role == "owner" and a not in ("admins", "admin_add", "admin_del", "admin_chief"):
        return
    rid = data.get("rid")

    async def out(**kw):
        await ws.send_str(json.dumps({"t": "adm", "rid": rid, "a": a, **kw}))

    if a in OWNER_ONLY and role != "owner":
        return await out(err="Bu amal faqat ega uchun")

    if a in ("hearts", "sethearts", "setxp") and not db.economy_action_allowed(role):
        return await out(err="Yurak va XP boshqaruvi faqat EGA uchun")

    if a in ("admin_add", "admin_del") and role not in ("owner", "chief"):
        return await out(err="Sizda admin boshqarish huquqi yo'q")

    if a == "staff_award" and role not in ("admin", "chief"):
        return await out(err="Mukofot berish faqat xodimlar uchun")
    if a == "staff_report" and role not in ("owner", "admin", "chief"):
        return await out(err="Xodim kabinetiga ruxsat yo'q")

    if a == "staff_award" and isinstance(data.get("id"), bool):
        return await out(err="O'yinchi ID noto'g'ri")
    try:
        tid = int(data.get("id")) if data.get("id") not in (None, "") else None
    except (TypeError, ValueError, OverflowError):
        return await out(err="ID noto'g'ri")
    if tid is not None and a in MOD_ACTIONS:
        trole = db.role_of(tid)
        if trole == "owner":
            return await out(err="Egaga bu amalni qilib bo'lmaydi")
        if trole in ("admin", "chief") and role != "owner":
            return await out(err="Xodim hisobiga faqat ega bu amalni qila oladi")

    async def detail():
        d = db.user_detail(tid)
        if d:
            r, _ = find_online(tid)
            d["online"] = r is not None
            d["table"] = r.num if r else None
            d["role"] = db.role_of(tid)
        return d

    def need_user():
        return tid is not None and db.user_exists(tid)

    if a == "staff_award":
        if not need_user():
            return await out(err="Foydalanuvchi topilmadi")
        try:
            if isinstance(data.get("amount"), bool):
                raise ValueError("Mukofot miqdori noto'g'ri")
            kind = str(data.get("kind", ""))
            amount = int(data.get("amount"))
            result = db.staff_award(uid, tid, kind, amount, str(data.get("reason", "")))
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))
        if result["status"] == "applied":
            try:
                await refresh_online(tid)
            except Exception:
                log.exception("Xodim mukofoti saqlandi, ammo online yangilash bajarilmadi (uid=%s)", tid)
        return await out(ok=True, award=result, user=await detail() if result["status"] == "applied" else None)

    if a == "gift_transactions":
        try:
            return await out(items=gifts.admin_history(uid, 50))
        except PermissionError as e:
            return await out(err=str(e))

    if a == "staff_report":
        try:
            return await out(report=db.staff_award_report(uid))
        except PermissionError as e:
            return await out(err=str(e))

    if a == "staff_limits_set":
        try:
            hearts_limit = int(data.get("hearts"))
            xp_limit = int(data.get("xp"))
            limits = db.set_staff_limits(uid, hearts_limit, xp_limit)
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))
        return await out(ok=True, limits=limits)

    if a == "staff_review":
        try:
            award_id = int(data.get("award_id"))
            result = db.staff_award_review(uid, award_id, str(data.get("decision", "")))
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))
        if result["status"] == "approved":
            try:
                await refresh_online(result["target_id"])
            except Exception:
                log.exception("Xodim mukofoti tasdiqlandi, ammo online yangilash bajarilmadi (uid=%s)", result["target_id"])
        return await out(ok=True, result=result)

    if a == "stats":
        s = db.stats()
        s["online"] = sum(len(r.order) for r in rooms)
        s["tables"] = len(rooms)
        return await out(stats=s)
    if a == "users":
        users = db.find_users(str(data.get("q", "")))
        for u in users:
            u["role"] = db.role_of(u["id"])
            u["online"] = find_online(u["id"])[0] is not None
        return await out(users=users)
    if a == "user":
        d = await detail()
        return await out(user=d) if d else await out(err="Foydalanuvchi topilmadi")
    if a in ("hearts", "sethearts", "setxp", "resetwheel", "ban", "unban", "mute", "kick", "delete_user"):
        if not need_user():
            return await out(err="Foydalanuvchi topilmadi")
        if a == "hearts":
            delta = max(-1_000_000, min(1_000_000, int(data.get("n", 0))))
            try:
                db.admin_adjust_hearts(uid, tid, delta)
            except (ValueError, PermissionError) as e:
                return await out(err=str(e))
            except Exception:
                log.exception("Admin hearts adjustment failed (uid=%s)", tid)
                return await out(err="Yurak o'zgartirilmadi. Qayta urinib ko'ring")
        elif a == "sethearts":
            try:
                n = data.get("n", 0)
                if isinstance(n, bool) or not isinstance(n, int):
                    raise ValueError("Yurak miqdori butun son bo'lishi kerak")
                db.admin_set_hearts(uid, tid, n)
            except (ValueError, PermissionError) as e:
                return await out(err=str(e))
            except Exception:
                log.exception("Admin sethearts failed (uid=%s)", tid)
                return await out(err="Yurak saqlanmadi. Qayta urinib ko'ring")
        elif a == "setxp":
            try:
                n = data.get("n", 0)
                if isinstance(n, bool) or not isinstance(n, int):
                    raise ValueError("XP miqdori butun son bo'lishi kerak")
                db.admin_set_xp(uid, tid, n)
            except (ValueError, PermissionError) as e:
                return await out(err=str(e))
            except Exception:
                log.exception("Admin setxp failed (uid=%s)", tid)
                return await out(err="XP saqlanmadi. Qayta urinib ko'ring")
        elif a == "resetwheel":
            try:
                db.admin_reset_wheel(uid, tid)
            except (ValueError, PermissionError) as e:
                return await out(err=str(e))
            except Exception:
                log.exception("Admin wheel reset failed (uid=%s)", tid)
                return await out(err="G'ildirak qayta ochilmadi. Qayta urinib ko'ring")
        elif a in ("ban", "unban", "mute"):
            try:
                if a == "mute":
                    raw_minutes = data.get("minutes", 0)
                    if isinstance(raw_minutes, bool):
                        raise ValueError("Mute muddati noto'g'ri")
                    mins = int(raw_minutes)
                else:
                    mins = 0
                why = str(data.get("reason", ""))[:100] if a == "ban" else ""
                db.admin_moderation_action(uid, tid, a, why, mins)
            except (ValueError, TypeError, OverflowError, PermissionError) as e:
                return await out(err=str(e))
            if a == "ban":
                try:
                    clans.purge_orphans()  # ban qilingan o'yinchi klan tarkibidan ham chiqariladi
                except Exception:
                    log.exception("Ban saqlandi, ammo klan tozalash bajarilmadi (uid=%s)", tid)
                try:
                    await kick_online(tid, "Siz bloklandingiz" + (f": {why}" if why else ""))
                except Exception:
                    log.exception("Ban saqlandi, ammo online foydalanuvchini chiqarish bajarilmadi (uid=%s)", tid)
        elif a == "kick":
            try:
                db.admin_kick_action(uid, tid)
            except (ValueError, TypeError, OverflowError, PermissionError) as e:
                return await out(err=str(e))
            except Exception:
                log.exception("Kick vakolati va auditini tekshirish bajarilmadi (actor=%s, target=%s)", uid, tid)
                return await out(err="O'yinchini chiqarish vaqtincha bajarilmadi")
            await kick_online(tid, "Admin sizni o'yindan chiqardi")
        elif a == "delete_user":
            try:
                db.admin_delete_user(uid, tid)
            except (ValueError, TypeError, OverflowError, PermissionError) as e:
                return await out(err=str(e))
            try:
                await kick_online(tid, "Hisobingiz o'chirildi")
            except Exception:
                log.exception("Hisob o'chirildi, ammo online ulanishni uzish bajarilmadi (uid=%s)", tid)
            try:
                clans.purge_orphans()  # o'chirilgan hisobning klan a'zoligi tozalanadi
            except Exception:
                log.exception("Hisob o'chirildi, ammo klan tozalash bajarilmadi (uid=%s)", tid)
            return await out(ok=True, deleted=True)
        try:
            await refresh_online(tid)
        except Exception:
            log.exception("Admin amali saqlandi, ammo online yangilash bajarilmadi (uid=%s, action=%s)", tid, a)
        return await out(ok=True, user=await detail())
    if a == "tables":
        return await out(tables=[
            {"num": r.num, "private": r.private, "n": len(r.order), "max": MAX_SEATS,
             "players": [{"id": u, "name": r.players[u]["name"], "role": db.role_of(u)} for u in r.order]}
            for r in sorted(rooms, key=lambda r: (r.private, r.num))])
    if a == "closetable":
        room = next((r for r in rooms if r.num == tid), None)
        if room is None:
            return await out(err="Stol topilmadi")
        try:
            db.admin_authorized_log(uid, a, tid, allowed_roles=("admin", "chief"))
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))
        except Exception:
            log.exception("Stol yopish auditi bajarilmadi (actor=%s, table=%s)", uid, tid)
            return await out(err="Stolni yopish vaqtincha bajarilmadi")
        for u in list(room.order):
            await kick_online(u, "Stol admin tomonidan yopildi")
        return await out(ok=True)
    if a == "announce":
        text = str(data.get("text", "")).strip()[:300]
        if not text:
            return await out(err="Matn bo'sh")
        try:
            db.admin_authorized_log(uid, a, None, text, allowed_roles=("admin", "chief"))
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))
        except Exception:
            log.exception("E'lon auditi bajarilmadi (actor=%s)", uid)
            return await out(err="E'lon yuborish vaqtincha bajarilmadi")
        n = 0
        sender = db.load_user(uid)
        sender_name = sender["name"] if sender else "Admin"
        for r in rooms:
            n += len(r.order)
            await r.broadcast({"t": "announce", "text": text, "from": sender_name})
        return await out(ok=True, sent=n)
    if a == "tgbroadcast":
        text = str(data.get("text", "")).strip()[:1000]
        if not text:
            return await out(err="Matn bo'sh")
        if BOT is None:
            return await out(err="Bot ulanmagan")
        try:
            db.admin_authorized_log(uid, a, None, text, allowed_roles=("owner",))
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))
        except Exception:
            log.exception("Telegram e'lon auditi bajarilmadi (actor=%s)", uid)
            return await out(err="Telegram e'lonini boshlash vaqtincha bajarilmadi")
        asyncio.create_task(run_tg_broadcast(ws, rid, text, uid))
        return await out(ok=True, started=len(db.all_user_ids()))
    if a == "give_all":
        try:
            n = data.get("n")
            if isinstance(n, bool) or not isinstance(n, int):
                raise ValueError("Yurak miqdori butun son bo'lishi kerak")
            count = db.give_all(n, actor_id=uid)
        except (ValueError, PermissionError) as e:
            return await out(err=str(e))
        except Exception:
            log.exception("Admin mass bonus failed (actor=%s)", uid)
            return await out(err="Umumiy bonus saqlanmadi. Qayta urinib ko'ring")
        for r in rooms:
            for u in list(r.order):
                st = db.load_user(u)
                r.players[u]["hearts"], r.players[u]["xp"] = st["hearts"], st["xp"]
            await r.broadcast(r.state())
        return await out(ok=True, count=count)
    if a in ("admin_add", "admin_del") and role == "chief":
        try:
            target = data.get("id")
            reason = data.get("reason")
            request_id = db.admin_request_submit(uid, target, "add" if a == "admin_add" else "remove", reason)
            asyncio.create_task(notify_owner_admin_request(request_id, uid, target, "add" if a == "admin_add" else "remove", reason))
            return await out(ok=True, pending=True, request_id=request_id)
        except (ValueError, TypeError, PermissionError) as e:
            return await out(err=str(e))
        except Exception:
            log.exception("Admin so'rovi saqlanmadi")
            return await out(err="So'rov vaqtincha saqlanmadi")
    if a == "admin_requests_mine":
        try:
            return await out(items=db.admin_requests_mine(uid))
        except PermissionError as e:
            return await out(err=str(e))
        except Exception:
            log.exception("Chief request history failed")
            return await out(err="So'rovlar vaqtincha yuklanmadi")
    if a == "admins":
        return await out(admins=db.list_admins())
        
    if a == "admin_chief":
        if tid is None:
            return await out(err="ID noto'g'ri")

        try:
            promoted = db.set_chief_admin(tid, uid)
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))

        except Exception:
            log.exception("Bosh admin tayinlash va audit bajarilmadi (actor=%s, target=%s)", uid, tid)
            return await out(err="Bosh admin tayinlash vaqtincha bajarilmadi")

        if not promoted:
            return await out(err="Bu foydalanuvchi oddiy admin emas")

        return await out(ok=True, admins=db.list_admins())
    if a == "admin_add":
        if tid is None or tid in db.OWNER_IDS:
            return await out(err="ID noto'g'ri yoki u allaqachon ega")

        try:
            added = db.add_admin(tid, uid)
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))
        except Exception:
            log.exception("Admin tayinlash va audit yozish bajarilmadi (actor=%s, target=%s)", uid, tid)
            return await out(err="Admin tayinlash vaqtincha bajarilmadi")

        if not added:
            return await out(err="Bu foydalanuvchi allaqachon admin")

        return await out(ok=True, admins=db.list_admins())

    if a == "admin_del":
        if tid is None:
            return await out(err="ID noto'g'ri")

        try:
            removed = db.remove_admin(tid, uid)
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))

        except Exception:
            log.exception("Admin huquqini olib tashlash va audit bajarilmadi (actor=%s, target=%s)", uid, tid)
            return await out(err="Admin huquqini olib tashlash vaqtincha bajarilmadi")

        if not removed:
            return await out(err="Admin topilmadi")

        return await out(ok=True, admins=db.list_admins())

    if a == "settings_get":
        return await out(settings=db.all_settings())
    if a == "settings_set":
        try:
            db.admin_set_setting(uid, data.get("key"), data.get("value"))
        except (ValueError, TypeError, PermissionError) as e:
            return await out(err=str(e))
        except Exception:
            log.exception("Sozlamani saqlashda xatolik")
            return await out(err="Sozlamani saqlab bo'lmadi")
        return await out(ok=True, settings=db.all_settings())
    if a == "log":
        return await out(log=db.get_log(50))
    if a == "reports":
        return await out(reports=db.list_reports(50))
    if a == "report_close":
        if tid is None:
            return await out(err="ID kerak")
        try:
            closed = db.admin_close_reports(uid, tid)
        except (ValueError, TypeError, OverflowError, PermissionError) as e:
            return await out(err=str(e))
        except Exception:
            log.exception("Shikoyatlarni yopish va audit bajarilmadi (actor=%s, target=%s)", uid, tid)
            return await out(err="Shikoyatlarni yopib bo'lmadi")
        return await out(ok=True, closed=closed)
    await out(err="Noma'lum amal")

async def ws_handler(request):
    if not security.websocket_origin_allowed(request.headers.get("Origin", ""), WEBAPP_URL, dev=DEV_AUTH):
        return web.Response(status=403, text="Origin ruxsat etilmagan")

    ws = web.WebSocketResponse(
        heartbeat=25,
        max_msg_size=65536
    )

    await ws.prepare(request)
    room = None
    uid = None
    last_top = 0.0
    last_prof = 0.0
    last_profile_refresh = 0.0
    last_media = 0.0
    last_switch = 0.0
    last_gift = 0.0
    last_frame = 0.0
    last_chat = 0.0
    last_report = 0.0
    last_duel = 0.0
    last_tour = 0.0
    last_clan = 0.0
    last_mission = 0.0
    last_season = 0.0
    last_gift_history = 0.0
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue

            try:
                data = json.loads(msg.data)
            except (json.JSONDecodeError, TypeError):
                continue

            if not isinstance(data, dict):
                continue

            kind = data.get("t")

            if kind == "join" and room is None:
                user = check_init_data(data.get("initData", ""))
                if not user:
                    await ws.close()
                    break
                uid = user["id"]
                name = (user.get("first_name") or "Mehmon")[:20]
                photo = user.get("photo_url") or ""
                if not photo.startswith(PHOTO_PREFIX):
                    photo = ""
                role = db.role_of(uid)  # 'owner' / 'admin' / None (ID bo'yicha, serverda aniqlanadi)
                banned, why = db.is_banned(uid)
                if banned and role != "owner":
                    await ws.send_str(json.dumps({"t": "banned", "reason": why}))
                    await ws.close()
                    break
                if db.get_setting("maintenance") and not role:
                    await ws.send_str(json.dumps({"t": "maint", "msg": db.get_setting("maintenance_msg")}))
                    await ws.close()
                    break
                # initData sessiya davomida eskirishi mumkin: u faqat yangi user uchun fallback.
                bonus = db.touch_user(uid, name, photo, manual_daily=True, update_profile=False)
                await refresh_telegram_profile(uid)
                leagues.settle_due()  # yangi oy boshlangan bo'lsa, oldingi mavsumni avtomatik yopadi
                st = db.load_user(uid)
                name, photo = st["name"], st["photo"]
                # eski ulanishni yopamiz va eski o'rinni darhol bo'shatamiz (stolda ikki marta yozilib qolmasligi uchun)
                for r in list(rooms):
                    if uid in r.players:
                        old_ws = r.players[uid]["ws"]
                        await leave_room(r, uid, old_ws)
                        try:
                            await old_ws.close()
                        except Exception:
                            pass
                room = find_room()
                sit(room, uid, {
                    "name": name, "photo": photo, "hearts": st["hearts"], "xp": st["xp"], "ws": ws,
                    "frame": db.get_frame(uid),
                })
                await ws.send_str(
                    json.dumps({"t": "me", "id": uid, "bonus": bonus, "daily": db.daily_bonus_status(uid), "wheel": db.wheel_left(uid), "role": role,
                                "bot": BOT_USERNAME, "online": online_count()})
                )
                await room.broadcast(room.state())
                await ws.send_str(json.dumps(room.media_snapshot()))

            elif room is None:
                continue

            elif kind == "daily_claim":
                result = db.claim_daily_bonus(uid)
                if result["ok"]:
                    room.players[uid]["hearts"] = db.load_user(uid)["hearts"]
                    await room.broadcast(room.state())
                await ws.send_str(json.dumps({"t": "daily_claim", **result}))

            elif kind == "spin":
                if room.turn == uid and not room.spinning and len(room.order) > 1:
                    room.spinning = True
                    target = random.choice([u for u in room.order if u != uid])
                    await room.broadcast({"t": "spin", "from": uid, "target": target})
                    asyncio.create_task(finish_spin(room, uid, target))

            elif kind == "chat":
                now = time.time()
                if now - last_chat < 1:
                    continue
                last_chat = now

                text = str(data.get("text", ""))[:200].strip()
                left = db.muted_left(uid)
                if not db.get_setting("chat_enabled") and not db.role_of(uid):
                    await ws.send_str(json.dumps({"t": "chat_denied", "msg": "Chat vaqtincha o'chirilgan"}))
                elif left > 0:
                    await ws.send_str(json.dumps({"t": "chat_denied", "msg": f"Siz chatdan o'chirilgansiz ({(left + 59) // 60} daqiqa)"}))
                elif text:
                    await room.broadcast(
                        {"t": "chat", "id": uid, "name": room.players[uid]["name"], "text": text}
                    )

            elif kind == "wheel":
                res = db.spin_wheel(uid)
                if res is None:
                    await ws.send_str(json.dumps({"t": "wheel", "ok": False, "left": db.wheel_left(uid)}))
                else:
                    idx, prize = res
                    missions.record(uid, "wheel")  # missiya hisobi
                    await ws.send_str(
                        json.dumps({"t": "wheel", "ok": True, "index": idx, "prize": prize,
                                    "left": db.wheel_cooldown()})
                    )
                    # boshqalar yangi yurak sonini baraban to'xtagach ko'radi
                    asyncio.create_task(sync_hearts_later(room, uid))

            elif kind in MEDIA_KINDS:
                now = time.time()
                if now - last_media < 0.4:
                    continue
                last_media = now
                await handle_media(room, uid, kind, data)

            elif kind == "tables":
                pub = sorted((r for r in rooms if not r.private), key=lambda r: r.num)
                await ws.send_str(json.dumps({
                    "t": "tables", "max": MAX_SEATS, "cur": room.num, "online": online_count(),
                    "list": [{"num": r.num, "n": len(r.order)} for r in pub],
                    "private": [{"num": r.num, "n": len(r.order)} for r in rooms if r.private and uid in r.players],
                }))

            elif kind in ("switch", "create_private", "join_table"):
                now = time.time()
                if now - last_switch < 1:
                    continue
                last_switch = now
                old = room
                if kind == "switch":  # tasodifiy ochiq stol
                    cand = [r for r in rooms if r is not old and not r.private and len(r.order) < MAX_SEATS]
                    if cand:
                        new = random.choice(cand)
                    elif len(old.order) == 1 and not old.private:
                        await ws.send_str(json.dumps({"t": "table_err", "msg": "Hozircha boshqa stol yo'q"}))
                        continue
                    else:
                        new = new_room()
                elif kind == "create_private":
                    new = new_room(private=True)
                else:  # raqam bilan kirish
                    try:
                        num = int(data.get("num"))
                    except (TypeError, ValueError, OverflowError):
                        await ws.send_str(json.dumps({"t": "table_err", "msg": "Stol raqamini kiriting"}))
                        continue
                    new = next((r for r in rooms if r.num == num), None)
                    if new is None:
                        await ws.send_str(json.dumps({"t": "table_err", "msg": "Bunday stol topilmadi"}))
                        continue
                    if new is old:
                        await ws.send_str(json.dumps({"t": "table_err", "msg": "Siz allaqachon shu stoldasiz"}))
                        continue
                    if len(new.order) >= MAX_SEATS:
                        await ws.send_str(json.dumps({"t": "table_err", "msg": "Stol to'lgan (6/6)"}))
                        continue
                entry = old.players[uid]
                await leave_room(old, uid, ws)
                sit(new, uid, entry)
                room = new
                await ws.send_str(json.dumps({"t": "switched", "num": room.num, "private": room.private}))
                await room.broadcast(room.state())
                await ws.send_str(json.dumps(room.media_snapshot()))

            elif kind == "react":
                e = str(data.get("e", ""))
                pr = getattr(room, "pair", None)
                if e not in REACTIONS or not pr or time.time() > pr["until"] or uid not in (pr["a"], pr["b"]) or uid in pr["sent"]:
                    continue
                other = pr["b"] if uid == pr["a"] else pr["a"]
                if other not in room.players:
                    continue
                pr["sent"][uid] = e
                await room.broadcast({"t": "react", "from": uid, "to": other, "e": e})
                if len(pr["sent"]) == 2 and all(v == "kiss" for v in pr["sent"].values()):
                    for u in (pr["a"], pr["b"]):  # ikkalasi ham o'pdi: ikkalasiga +2 yurak
                        db.add_stats(u, hearts=2, xp=1)
                        ratings.add_kiss(u)  # o'pichlar reytingi uchun hisob
                        missions.record(u, "kiss")  # missiya hisobi
                        if u in room.players:
                            st2 = db.load_user(u)
                            room.players[u]["hearts"] = st2["hearts"]
                            room.players[u]["xp"] = st2["xp"]
                    await room.broadcast({"t": "pair", "a": pr["a"], "b": pr["b"], "hearts": 2})
                    await room.broadcast(room.state())

            elif kind == "gift":
                now = time.time()
                if now - last_gift < 1:
                    continue
                last_gift = now
                g = GIFTS.get(str(data.get("g", "")))
                try:
                    to = int(data.get("to"))
                except (TypeError, ValueError, OverflowError):
                    continue
                if not g or to == uid or to not in room.players:
                    continue
                emoji, cost = g
                # yurak ayirish + qabul qiluvchiga XP + tarixga yozish: bitta atomik tranzaksiya
                res = gifts.send_gift(uid, to, emoji, cost)
                if res == "hearts":
                    await ws.send_str(json.dumps({"t": "gift_err", "msg": "Yurak yetarli emas"}))
                    continue
                if res == "limit":
                    await ws.send_str(json.dumps({"t": "gift_err", "msg": "Kunlik sovg'a yuborish limiti (100 ❤) tugadi"}))
                    continue
                if res is not None:
                    continue
                missions.record(uid, "gift")  # missiya hisobi
                for u in (uid, to):
                    st2 = db.load_user(u)
                    room.players[u]["hearts"] = st2["hearts"]
                    room.players[u]["xp"] = st2["xp"]
                await room.broadcast({"t": "gift", "from": uid, "to": to, "g": emoji, "name": room.players[uid]["name"], "cost": cost})
                await room.broadcast(room.state())

            elif kind in ("duel_challenge", "duel_accept", "duel_decline"):
                now = time.time()
                if now - last_duel < 1:
                    continue
                last_duel = now
                await duel_game.handle(ws, room, uid, kind, data)

            elif kind in ("tour_info", "tour_join"):
                now = time.time()
                if now - last_tour < 1:
                    continue
                last_tour = now
                if await tournament_game.handle(ws, uid, kind):  # qo'shilganda kirish to'lovi ayiriladi
                    await refresh_online(uid)

            elif kind in ("clan_info", "clan_find", "clan_create", "clan_join", "clan_leave", "clan_kick"):
                now = time.time()
                if now - last_clan < 1:
                    continue
                last_clan = now
                if await clan_game.handle(ws, uid, kind, data, notify_user):  # klan yaratishda yurak ayiriladi
                    await refresh_online(uid)

            elif kind in ("mission_info", "mission_claim"):
                now = time.time()
                if now - last_mission < 0.7:
                    continue
                last_mission = now
                if await mission_game.handle(ws, uid, kind, data):  # mukofot olinganda yurak/XP yangilanadi
                    await refresh_online(uid)

            elif kind == "frames":
                await ws.send_str(json.dumps(frames_payload(uid)))

            elif kind in ("buy_frame", "set_frame"):
                now = time.time()
                if now - last_frame < 0.5:
                    continue
                last_frame = now
                f = str(data.get("f", ""))
                if kind == "buy_frame":
                    err = db.buy_frame(uid, f)
                    if err:
                        await ws.send_str(json.dumps({"t": "frame_err", "msg": err}))
                        continue
                    db.set_frame(uid, f)  # sotib olingach darhol kiyiladi
                elif not db.set_frame(uid, f):
                    await ws.send_str(json.dumps({"t": "frame_err", "msg": "Bu ramka sizda yo'q"}))
                    continue
                st2 = db.load_user(uid)
                room.players[uid]["hearts"] = st2["hearts"]
                room.players[uid]["frame"] = db.get_frame(uid)
                await ws.send_str(json.dumps(frames_payload(uid)))
                await room.broadcast(room.state())

            elif kind == "report":
                now = time.time()
                if now - last_report < 10:
                    continue
                last_report = now

                try:
                    to = int(data.get("to"))
                except (TypeError, ValueError, OverflowError):
                    continue
                reason = str(data.get("reason", ""))
                if reason not in REPORT_REASONS or to == uid or not db.user_exists(to):
                    continue
                ok = db.add_report(uid, to, reason)
                await ws.send_str(json.dumps({"t": "report_ok" if ok else "report_dup"}))

            elif kind == "adm":
                try:
                    await handle_admin(ws, uid, data)
                except (TypeError, ValueError, OverflowError):
                    await ws.send_str(json.dumps({"t": "adm", "rid": data.get("rid"), "a": data.get("a"), "err": "Qiymat noto'g'ri"}))

            elif kind == "profile":
                now = time.time()
                if now - last_prof < 0.5:
                    continue
                last_prof = now
                await ws.send_str(json.dumps({"t": "profile", **db.profile(uid), **ratings.profile_stats(uid)}))

            elif kind == "profile_refresh":
                now = time.time()
                if now - last_profile_refresh < 60:
                    continue
                last_profile_refresh = now
                await apply_profile_refresh(uid, room)

            elif kind == "gift_history":
                now = time.time()
                if now - last_gift_history < 1:
                    continue
                last_gift_history = now
                direction = data.get("direction", "all")
                if direction not in ("all", "sent", "received"):
                    direction = "all"
                await ws.send_str(json.dumps({
                    "t": "gift_history",
                    "direction": direction,
                    "items": gifts.list_gifts(uid, direction=direction, limit=30),
                }))

            elif kind == "season_info":
                now = time.time()
                if now - last_season < 1:
                    continue
                last_season = now
                await ws.send_str(json.dumps({"t": "season_info", **leagues.season_info(uid)}))

            elif kind == "top":
                now = time.time()
                if now - last_top < 1:
                    continue
                last_top = now
                rk = data.get("k")
                if isinstance(rk, str) and rk in ratings.KINDS:
                    # yangi reytinglar: "kisses" | "gifts" | "xp"
                    await ws.send_str(json.dumps({
                        "t": "top", "k": rk, "users": ratings.top(rk, 20), "rank": ratings.rank_in(rk, uid)
                    }))
                else:
                    await ws.send_str(
                        json.dumps({"t": "top", "users": db.top_users(20), "rank": db.rank_of(uid)})
                    )
    except Exception:
        log.exception("WebSocket xatosi (uid=%s)", uid)
    finally:
        if room:
            await leave_room(room, uid, ws)
    return ws


# ---------- Telegram bot ----------
dp = Dispatcher()


@dp.message(Command("id"))
async def my_id(m):
    await m.answer(f"Sizning Telegram ID raqamingiz: <code>{m.from_user.id}</code>", parse_mode="HTML")


@dp.message(Command("kabinet"))
async def owner_cabinet_command(m):
    uid = m.from_user.id
    if m.chat.type != "private":
        await m.answer("Xavfsizlik uchun /kabinet buyrug'ini bot bilan shaxsiy chatda yuboring.")
        return
    if uid not in db.OWNER_IDS:
        await m.answer("⛔ Bu kabinet faqat loyiha EGAsi uchun.")
        return
    now = int(time.time())
    db.cleanup_owner_auth()
    token = secrets.token_urlsafe(32)
    digest = hashlib.sha256(token.encode()).hexdigest()
    db.create_owner_login_token(digest, uid, now + OWNER_LOGIN_TTL)
    url = WEBAPP_URL.rstrip("/") + "/kabinet/login?token=" + token
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔐 EGA kabinetini ochish", url=url)]
    ])
    await m.answer(
        "👑 <b>EGA kabineti</b>\n\n"
        "Kirish havolasi 2 daqiqa amal qiladi va faqat bir marta ishlatiladi. "
        "Sessiya 8 soatdan keyin tugaydi. Havolani boshqalarga yubormang.",
        reply_markup=kb,
        parse_mode="HTML",
    )


@dp.message(CommandStart())
async def start(m):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎮 O'ynash", web_app=WebAppInfo(url=WEBAPP_URL))]
        ]
    )
    text = (
        "Salom! 🍾 Bottle Lucky Bot: yangi odamlar bilan tanishing, "
        "yuraklar yig'ing va reytingda yuqoriga chiqing.\n\n"
        "💬 Jonli chat\n🍾 Shisha aylantirish\n❤️ Yuraklar va darajalar\n\n"
        "O'ynash tugmasini bosing!"
    )
    try:
        await m.answer(text, reply_markup=kb)
    except Exception as e:  # odatda WEBAPP_URL https emas yoki noto'g'ri
        log.error("/start tugmasi yuborilmadi (WEBAPP_URL=%r): %s", WEBAPP_URL, e)
        await m.answer(text + "\n\n⚠️ O'yin manzili (WEBAPP_URL) noto'g'ri sozlangan.")


# ---------- YouTube qidiruv / mashhurlar (server orqali, kalit mijozga chiqmaydi) ----------
_yt_cache: dict = {}
_yt_hits: dict = {}


def client_ip(request) -> str:
    """Haqiqiy mijoz IP'si. Proxy (Railway) X-Forwarded-For ning OXIRGI qiymatini o'zi qo'shadi,
    shuning uchun mijoz yuborgan soxta qiymatlarga ishonmaymiz."""
    xff = request.headers.get("X-Forwarded-For", "")
    if xff:
        last = xff.split(",")[-1].strip()
        if last:
            return last[:64]
    return request.remote or "?"


def yt_duration(iso: str) -> str:
    m = re.fullmatch(r"P(?:\d+D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return ""
    h, mi, s = (int(x or 0) for x in m.groups())
    return f"{h}:{mi:02d}:{s:02d}" if h else f"{mi:02d}:{s:02d}"


def yt_items(j: dict) -> list:
    if "error" in j:
        raise RuntimeError("youtube api error")
    out = []
    for v in j.get("items", []):
        if v.get("status", {}).get("embeddable") is False:
            continue  # joylashtirib bo'lmaydigan videolarni ko'rsatmaymiz
        out.append({
            "id": v["id"],
            "title": v["snippet"]["title"][:120],
            "dur": yt_duration(v.get("contentDetails", {}).get("duration", "")),
        })
    return out


async def yt_get(path: str, params: dict) -> dict:
    params = {**params, "key": YT_API_KEY}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s:
        async with s.get("https://www.googleapis.com/youtube/v3/" + path, params=params) as r:
            j = await r.json()
    if isinstance(j, dict) and "error" in j:  # sababni Railway loglarida ko'rish uchun (kalit yozilmaydi)
        e = j["error"]
        msg = e.get("message") if isinstance(e, dict) else e
        reason = ""
        if isinstance(e, dict) and e.get("errors"):
            reason = str(e["errors"][0].get("reason", ""))
        log.warning("YouTube API xatosi (%s): %s [%s]", path, str(msg)[:200], reason)
    return j


async def yt_cached(key: str, ttl: int, make):
    hit = _yt_cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    data = await make()  # xato bo'lsa keshga yozilmaydi
    if len(_yt_cache) > 200:
        _yt_cache.pop(min(_yt_cache, key=lambda k: _yt_cache[k][0]))
    _yt_cache[key] = (time.time(), data)
    return data


async def yt_popular(request):
    if not YT_API_KEY:
        log.warning("YT_API_KEY berilmagan: Railway > Variables ga YT_API_KEY ni qo'shing")
        return web.json_response({"error": "no_key"})

    async def make():
        base = {"part": "snippet,contentDetails,status", "chart": "mostPopular", "maxResults": 24}
        # ba'zi davlatlarda musiqa toifasi bo'yicha trend yo'q bo'lishi mumkin: zaxira variantlar ketma-ket sinaladi
        for extra in (
            {"regionCode": YT_REGION, "videoCategoryId": "10"},   # tanlangan davlat, musiqa
            {"regionCode": YT_REGION},                            # shu davlatning umumiy trendlari
            {"regionCode": "US", "videoCategoryId": "10"},        # zaxira: AQSh musiqa trendlari
        ):
            j = await yt_get("videos", {**base, **extra})
            if "error" in j:
                continue
            items = yt_items(j)
            if items:
                return items
        raise RuntimeError("trend topilmadi")

    try:
        return web.json_response({"items": await yt_cached("pop", 900, make)})
    except Exception:
        return web.json_response({"error": "fail"})


async def yt_search(request):
    if not YT_API_KEY:
        return web.json_response({"error": "no_key"})
    q = request.query.get("q", "").strip()[:80]
    if len(q) < 2:
        return web.json_response({"items": []})
    ip = client_ip(request)
    now = time.time()
    if len(_yt_hits) > 2000:  # xotira to'lib ketmasligi uchun
        _yt_hits.clear()
    hits = [t for t in _yt_hits.get(ip, []) if now - t < 60]
    if len(hits) >= 10:  # bir IP daqiqasiga 10 ta qidiruv (kvotani asrash uchun)
        return web.json_response({"error": "rate"})
    _yt_hits[ip] = hits + [now]
    music = request.query.get("music") == "1"

    async def make():
        params = {"part": "snippet", "type": "video", "videoEmbeddable": "true", "maxResults": 20, "q": q}
        if music:
            params["videoCategoryId"] = "10"
        s = await yt_get("search", params)
        if "error" in s:
            raise RuntimeError("youtube api error")
        ids = ",".join(i["id"]["videoId"] for i in s.get("items", []) if i.get("id", {}).get("videoId"))
        if not ids:
            return []
        return yt_items(await yt_get("videos", {"part": "snippet,contentDetails,status", "id": ids}))

    try:
        return web.json_response({"items": await yt_cached(f"s:{int(music)}:{q.lower()}", 3600, make)})
    except Exception:
        return web.json_response({"error": "fail"})


async def health(_):
    return web.Response(text="ok")


def owner_session_uid(request):
    raw = request.cookies.get("owner_session", "")
    if not raw:
        return None
    key = hashlib.sha256(raw.encode()).hexdigest()
    uid = db.owner_session_owner(key)
    # EGA ro'yxatidan chiqarilgan ID eski sessiya bilan kabinetga kira olmasin.
    return uid if uid in db.OWNER_IDS else None


def owner_origin_ok(request):
    return security.websocket_origin_allowed(
        request.headers.get("Origin", ""),
        WEBAPP_URL,
        dev=DEV_AUTH,
    )


async def owner_login(request):
    token = request.query.get("token", "")
    if not token or len(token) > 128:
        raise web.HTTPForbidden(text="Kirish havolasi noto'g'ri yoki muddati tugagan.")
    key = hashlib.sha256(token.encode()).hexdigest()
    uid = db.consume_owner_login_token(key)
    if uid is None:
        raise web.HTTPForbidden(text="Kirish havolasi ishlatilgan yoki muddati tugagan. Botdan /kabinet yuboring.")
    session = secrets.token_urlsafe(32)
    session_hash = hashlib.sha256(session.encode()).hexdigest()
    db.create_owner_session(session_hash, uid, int(time.time()) + OWNER_SESSION_TTL)
    response = web.HTTPFound("/kabinet")
    response.set_cookie(
        "owner_session", session, max_age=OWNER_SESSION_TTL, path="/",
        secure=True, httponly=True, samesite="Lax",
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


async def owner_cabinet_page(request):
    if owner_session_uid(request) is None:
        return web.Response(
            text="Ruxsat yo'q. Telegram botga shaxsiy chatda /kabinet yuboring.",
            status=401, content_type="text/plain", headers={"Cache-Control": "no-store"},
        )
    path = os.path.join(STATIC_DIR, "kabinet.html")
    if not os.path.isfile(path):
        raise web.HTTPNotFound()
    return web.FileResponse(path, headers={**SAFE_HEADERS, "Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "Content-Security-Policy-Report-Only": CSP_REPORT_ONLY})


async def owner_api_users(request):
    """EGA uchun o'yinchilarni nomi yoki Telegram ID bo'yicha qidiradi."""
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    query = request.query.get("q", "")
    if not isinstance(query, str):
        query = ""
    query = query.strip()[:40]
    try:
        offset_text = request.query.get("offset", "0")
        if not isinstance(offset_text, str) or not offset_text.isascii() or not offset_text.isdigit() or len(offset_text) > 9:
            return web.json_response({"error": "Sahifa noto'g'ri"}, status=400, headers={"Cache-Control": "no-store"})
        result = db.owner_list_users(query, limit=25, offset=int(offset_text))
        return web.json_response(
            result,
            headers={"Cache-Control": "no-store"},
        )
    except Exception:
        log.exception("EGA kabinetida o'yinchi qidiruvi xatosi")
        return web.json_response({"error": "Qidiruv vaqtincha bajarilmadi"}, status=500, headers={"Cache-Control": "no-store"})


async def owner_api_user(request):
    """Bitta o'yinchining boshqaruv uchun zarur profilini qaytaradi."""
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    try:
        target = int(request.query.get("id", ""))
        if target <= 0:
            raise ValueError
    except (ValueError, TypeError, OverflowError):
        return web.json_response({"error": "Telegram ID noto'g'ri"}, status=400, headers={"Cache-Control": "no-store"})
    try:
        row = db.user_detail(target)
        if row is None:
            return web.json_response({"error": "O'yinchi topilmadi"}, status=404, headers={"Cache-Control": "no-store"})
        fields = (
            "id", "name", "hearts", "xp", "level", "rank", "spins", "picked",
            "created", "last_seen", "banned", "ban_reason", "muted_until",
            "muted_left", "wheel_left",
        )
        return web.json_response(
            {"user": {key: row.get(key) for key in fields}},
            headers={"Cache-Control": "no-store"},
        )
    except Exception:
        log.exception("EGA kabinetida o'yinchi profili xatosi")
        return web.json_response({"error": "Profilni yuklash vaqtincha bajarilmadi"}, status=500, headers={"Cache-Control": "no-store"})


async def owner_api_user_action(request):
    """EGA uchun o'yinchi moderatsiyasi va balans boshqaruvi."""
    owner_uid = owner_session_uid(request)
    if owner_uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    if not owner_origin_ok(request):
        return web.json_response({"error": "origin"}, status=403, headers={"Cache-Control": "no-store"})
    try:
        data = await security.read_json_object(request)
        target = data.get("target_id")
        if isinstance(target, bool) or not isinstance(target, int) or target <= 0:
            raise ValueError("Telegram ID noto'g'ri")
        action = data.get("action")
        if not isinstance(action, str):
            raise ValueError("Amal turi noto'g'ri")
        reason = data.get("reason", "")
        if not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 100:
            raise ValueError("Har bir amal uchun 3–100 belgili sabab kiriting")
        if not db.user_exists(target):
            return web.json_response({"error": "O'yinchi topilmadi"}, status=404, headers={"Cache-Control": "no-store"})
        if target in db.OWNER_IDS or db.role_of(target) == "owner":
            return web.json_response({"error": "EGA akkauntiga bu bo'limdan amal bajarilmaydi"}, status=403, headers={"Cache-Control": "no-store"})
        db.owner_user_action(
            owner_uid, target, action, reason,
            value=data.get("value"), minutes=data.get("minutes"),
        )
        try:
            await refresh_online(target)
        except Exception:
            # DB va audit allaqachon atomik saqlangan; websocket yangilanishi
            # muvaffaqiyatsizligi bajarilgan amalni 500 sifatida ko'rsatmasin.
            log.exception("EGA amali saqlandi, ammo online yangilash bajarilmadi (uid=%s)", target)
        row = db.user_detail(target)
        return web.json_response(
            {"ok": True, "message": "Amal bajarildi va audit jurnaliga yozildi.", "user": {
                "id": row["id"], "name": row["name"], "hearts": row["hearts"],
                "xp": row["xp"], "banned": bool(row["banned"]),
                "muted_left": row["muted_left"], "level": row["level"],
                "rank": row["rank"],
            }},
            headers={"Cache-Control": "no-store"},
        )
    except PermissionError as e:
        return web.json_response({"error": str(e)}, status=403, headers={"Cache-Control": "no-store"})
    except (ValueError, TypeError, OverflowError) as e:
        return web.json_response({"error": str(e)}, status=400, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("EGA kabinetida o'yinchi boshqaruvi xatosi")
        return web.json_response({"error": "Amal vaqtincha bajarilmadi"}, status=500, headers={"Cache-Control": "no-store"})


async def owner_api_data(request):
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    try:
        payload = {"stats": db.stats(), "report": db.staff_award_report(uid)}
        return web.json_response(payload, headers={"Cache-Control": "no-store"})
    except PermissionError:
        return web.json_response({"error": "Ruxsat yo'q"}, status=403, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("EGA kabineti umumiy ma'lumotlarini yuklash xatosi")
        return web.json_response(
            {"error": "Kabinet ma'lumotlari vaqtincha yuklanmadi"},
            status=500,
            headers={"Cache-Control": "no-store"},
        )


async def owner_api_economy(request):
    """EGA uchun filtrlanadigan yagona yurak/XP tranzaksiyalar jurnali."""
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    try:
        def query_int(key, default=None):
            raw = request.query.get(key)
            if raw is None or raw == "":
                return default
            if not raw.isdigit():
                raise ValueError("Filtr qiymati noto'g'ri: " + key)
            return int(raw)
        target = query_int("uid")
        from_ts = query_int("from")
        to_ts = query_int("to")
        limit = query_int("limit", 50)
        offset = query_int("offset", 0)
        source = request.query.get("source") or None
        result = db.economy_history(
            uid, target_uid=target, source=source, from_ts=from_ts, to_ts=to_ts,
            limit=limit, offset=offset,
        )
        return web.json_response(result, headers={"Cache-Control": "no-store"})
    except (ValueError, TypeError, OverflowError, PermissionError) as e:
        return web.json_response({"error": str(e)}, status=400, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("EGA iqtisodiy jurnalini yuklash xatosi")
        return web.json_response({"error": "Tranzaksiyalarni yuklash vaqtincha bajarilmadi"}, status=500,
                                 headers={"Cache-Control": "no-store"})


async def owner_api_economy_system(request):
    """EGA uchun tizim komissiya va berilmagan sovrinlar jurnali."""
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    try:
        def query_int(key, default=None):
            raw = request.query.get(key)
            if raw is None or raw == "":
                return default
            if not raw.isdigit():
                raise ValueError("Filtr qiymati noto'g'ri: " + key)
            return int(raw)
        result = db.economy_system_history(
            uid, source=request.query.get("source") or None,
            from_ts=query_int("from"), to_ts=query_int("to"),
            limit=query_int("limit", 50), offset=query_int("offset", 0),
        )
        return web.json_response(result, headers={"Cache-Control": "no-store"})
    except (ValueError, TypeError, OverflowError, PermissionError) as e:
        return web.json_response({"error": str(e)}, status=400, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("EGA tizim iqtisodiy jurnalini yuklash xatosi")
        return web.json_response({"error": "Tizim jurnali vaqtincha yuklanmadi"}, status=500,
                                 headers={"Cache-Control": "no-store"})


async def owner_api_economy_system_export(request):
    """Tizim komissiya va yo'qotishlari uchun CSV eksport."""
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    try:
        def query_int(key):
            raw = request.query.get(key)
            if raw is None or raw == "":
                return None
            if not raw.isdigit():
                raise ValueError("Filtr qiymati noto'g'ri: " + key)
            return int(raw)
        result = db.economy_system_history(
            uid, source=request.query.get("source") or None,
            from_ts=query_int("from"), to_ts=query_int("to"), limit=5000, offset=0,
        )
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["ID", "Vaqt UTC", "Amal", "Yurak miqdori", "Bog'lanish turi", "Bog'lanish ID", "Izoh"])
        def safe_cell(value):
            value = "" if value is None else str(value)
            if value.startswith(("=", "+", "-", "@", "\t", "\r")):
                return "'" + value
            return value
        for item in result["items"]:
            writer.writerow([
                item["id"], time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(item["ts"])),
                safe_cell(item["source"]), item["hearts_amount"], safe_cell(item["reference_type"]),
                safe_cell(item["reference_id"]), safe_cell(item["note"]),
            ])
        return web.Response(
            text="\ufeff" + output.getvalue(), content_type="text/csv", charset="utf-8",
            headers={"Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="bottle-lucky-system-economy.csv"'},
        )
    except (ValueError, TypeError, OverflowError, PermissionError) as e:
        return web.json_response({"error": str(e)}, status=400, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("EGA tizim iqtisodiy jurnal eksporti xatosi")
        return web.json_response({"error": "Tizim eksporti vaqtincha bajarilmadi"}, status=500,
                                 headers={"Cache-Control": "no-store"})


async def owner_api_economy_export(request):
    """EGA uchun filtrlangan, formuladan himoyalangan va hajmi cheklangan CSV eksport."""
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    try:
        def query_int(key):
            raw = request.query.get(key)
            if raw is None or raw == "":
                return None
            if not raw.isdigit():
                raise ValueError("Filtr qiymati noto'g'ri: " + key)
            return int(raw)
        target = query_int("uid")
        from_ts = query_int("from")
        to_ts = query_int("to")
        source = request.query.get("source") or None
        result = db.economy_history(
            uid, target_uid=target, source=source, from_ts=from_ts, to_ts=to_ts,
            limit=5000, offset=0,
        )
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(["ID", "Vaqt UTC", "O'yinchi ID", "O'yinchi", "Bajaruvchi ID",
                         "Bajaruvchi", "Amal", "Yurak delta", "XP delta", "Yurak balansi",
                         "XP balansi", "Bog'lanish turi", "Bog'lanish ID", "Izoh"])
        def safe_cell(value):
            value = "" if value is None else str(value)
            if value.startswith(("=", "+", "-", "@", "\t", "\r")):
                return "'" + value
            return value
        for item in result["items"]:
            writer.writerow([
                item["id"], time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(item["ts"])),
                item["uid"], safe_cell(item["user_name"]), item["actor_id"] or "",
                safe_cell(item["actor_name"]), safe_cell(item["source"]),
                item["hearts_delta"], item["xp_delta"], item["hearts_after"], item["xp_after"],
                safe_cell(item["reference_type"]), safe_cell(item["reference_id"]), safe_cell(item["note"]),
            ])
        body = "\ufeff" + output.getvalue()
        return web.Response(
            text=body, content_type="text/csv", charset="utf-8",
            headers={"Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="bottle-lucky-economy.csv"'},
        )
    except (ValueError, TypeError, OverflowError, PermissionError) as e:
        return web.json_response({"error": str(e)}, status=400, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("EGA iqtisodiy jurnal eksporti xatosi")
        return web.json_response({"error": "Eksport vaqtincha bajarilmadi"}, status=500,
                                 headers={"Cache-Control": "no-store"})


async def owner_api_limits(request):
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    if not owner_origin_ok(request):
        return web.json_response({"error": "origin"}, status=403, headers={"Cache-Control": "no-store"})
    try:
        data = await security.read_json_object(request)
        hearts, xp = data.get("hearts"), data.get("xp")
        if (
            isinstance(hearts, bool) or not isinstance(hearts, int)
            or isinstance(xp, bool) or not isinstance(xp, int)
        ):
            raise ValueError("Limitlar butun son bo'lishi kerak")
        limits = db.set_staff_limits(uid, hearts, xp)
        return web.json_response(
            {"ok": True, "limits": limits},
            headers={"Cache-Control": "no-store"},
        )
    except PermissionError as e:
        return web.json_response({"error": str(e)}, status=403, headers={"Cache-Control": "no-store"})
    except (ValueError, TypeError, OverflowError) as e:
        return web.json_response({"error": str(e)}, status=400, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("EGA kabinetida limit sozlash xatosi")
        return web.json_response({"error": "Limitlarni saqlash vaqtincha bajarilmadi"}, status=500, headers={"Cache-Control": "no-store"})


async def owner_api_staff(request):
    """EGA-only staff directory and role/balance management."""
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    if not owner_origin_ok(request):
        return web.json_response({"error": "origin"}, status=403, headers={"Cache-Control": "no-store"})
    try:
        if request.method == "GET":
            if db.role_of(uid) != "owner":
                raise PermissionError("Faqat EGA xodimlarni boshqaradi")
            staff = []
            for item in db.list_admins():
                profile = db.user_detail(item["id"]) or {}
                staff.append({
                    "id": item["id"], "role": item["role"],
                    "name": profile.get("name") or ("ID " + str(item["id"])),
                    "hearts": profile.get("hearts", 0), "xp": profile.get("xp", 0),
                    "added_at": item.get("added_at"),
                })
            return web.json_response({"staff": staff}, headers={"Cache-Control": "no-store"})

        data = await security.read_json_object(request)
        action = data.get("action")
        target = data.get("target")
        if isinstance(target, bool) or not isinstance(target, int) or target <= 0:
            raise ValueError("Telegram ID noto'g'ri")
        if action == "add":
            changed = db.add_admin(target, uid)
        elif action == "appoint_chief":
            changed = db.set_chief_admin(target, uid)
        elif action == "remove":
            changed = db.remove_admin(target, uid)
        elif action in ("set_hearts", "set_xp"):
            reason = data.get("reason", "")
            if not isinstance(reason, str) or not 3 <= len(reason.strip()) <= 100:
                raise ValueError("Sabab 3–100 belgi bo'lishi kerak")
            value = data.get("value")
            if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100000000:
                raise ValueError("Balans 0–100000000 oralig'ida bo'lishi kerak")
            if not db.user_exists(target):
                raise ValueError("Xodim botda ro'yxatdan o'tmagan")
            db.owner_user_action(uid, target, action, reason, value=value)
            try:
                await refresh_online(target)
            except Exception:
                log.exception("EGA xodim balansi saqlandi, online yangilash bajarilmadi (uid=%s)", target)
            changed = True
        else:
            raise ValueError("Noma'lum xodim boshqaruv amali")
        return web.json_response({"ok": True, "changed": bool(changed)}, headers={"Cache-Control": "no-store"})
    except PermissionError as e:
        return web.json_response({"error": str(e)}, status=403, headers={"Cache-Control": "no-store"})
    except (ValueError, TypeError, OverflowError) as e:
        return web.json_response({"error": str(e)}, status=400, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("EGA xodim boshqaruvi xatosi")
        return web.json_response({"error": "Xodim amali vaqtincha bajarilmadi"}, status=500, headers={"Cache-Control": "no-store"})


async def owner_api_admin_requests(request):
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error":"unauthorized"},status=401,headers={"Cache-Control":"no-store"})
    if not owner_origin_ok(request):
        return web.json_response({"error":"origin"},status=403,headers={"Cache-Control":"no-store"})
    try:
        if request.method == "GET":
            return web.json_response({"requests":db.admin_requests_list(uid)},headers={"Cache-Control":"no-store"})
        data=await security.read_json_object(request)
        result=db.admin_request_review(uid,data.get("request_id"),data.get("decision"))
        return web.json_response({"ok":True,"result":result},headers={"Cache-Control":"no-store"})
    except PermissionError as e:
        return web.json_response({"error":str(e)},status=403,headers={"Cache-Control":"no-store"})
    except (ValueError,TypeError,OverflowError) as e:
        return web.json_response({"error":str(e)},status=400,headers={"Cache-Control":"no-store"})
    except Exception:
        log.exception("Admin so'rovini ko'rib chiqish xatosi")
        return web.json_response({"error":"So'rov vaqtincha bajarilmadi"},status=500,headers={"Cache-Control":"no-store"})


async def owner_api_review(request):
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"error": "unauthorized"}, status=401, headers={"Cache-Control": "no-store"})
    if not owner_origin_ok(request):
        return web.json_response({"error": "origin"}, status=403, headers={"Cache-Control": "no-store"})
    try:
        data = await security.read_json_object(request)
        award_id = data.get("award_id")
        decision = data.get("decision")
        if isinstance(award_id, bool) or not isinstance(award_id, int) or award_id <= 0:
            raise ValueError("So'rov ID noto'g'ri")
        if decision not in ("approve", "reject"):
            raise ValueError("Qaror noto'g'ri")
        result = db.staff_award_review(uid, award_id, decision)
        if result["status"] == "approved":
            try:
                await refresh_online(result["target_id"])
            except Exception:
                log.exception("Xodim mukofoti tasdiqlandi, ammo online yangilash bajarilmadi (uid=%s)", result["target_id"])
        return web.json_response({"ok": True, "result": result}, headers={"Cache-Control": "no-store"})
    except PermissionError as e:
        return web.json_response({"error": str(e)}, status=403, headers={"Cache-Control": "no-store"})
    except (ValueError, TypeError, OverflowError) as e:
        return web.json_response({"error": str(e)}, status=400, headers={"Cache-Control": "no-store"})
    except Exception:
        log.exception("EGA kabinetida mukofot so'rovini ko'rib chiqish xatosi")
        return web.json_response({"error": "So'rovni ko'rib chiqish vaqtincha bajarilmadi"}, status=500, headers={"Cache-Control": "no-store"})


async def owner_api_logout(request):
    uid = owner_session_uid(request)
    if uid is None:
        return web.json_response({"ok": True}, headers={"Cache-Control": "no-store"})
    if not owner_origin_ok(request):
        return web.json_response({"error": "origin"}, status=403, headers={"Cache-Control": "no-store"})
    raw = request.cookies.get("owner_session", "")
    db.revoke_owner_session(hashlib.sha256(raw.encode()).hexdigest())
    response = web.json_response({"ok": True}, headers={"Cache-Control": "no-store"})
    response.del_cookie("owner_session", path="/")
    return response


_index_cache = {"mtime": None, "html": ""}


async def index(request):
    """static/index.html ni beradi; oxiriga kengaytma fayllari (ext.css/ext.js) teglarini qo'shadi."""
    path = os.path.join(STATIC_DIR, "index.html")
    try:
        mtime = os.path.getmtime(path)
        if _index_cache["mtime"] != mtime:
            with open(path, encoding="utf-8") as f:
                html = f.read()
            i = html.rfind("</body>")
            html = (html[:i] + EXT_TAGS + html[i:]) if i != -1 else html + EXT_TAGS
            _index_cache.update(mtime=mtime, html=html)
    except OSError:
        raise web.HTTPNotFound()
    return web.Response(text=_index_cache["html"], content_type="text/html", charset="utf-8", headers={**SAFE_HEADERS, "Content-Security-Policy-Report-Only": CSP_REPORT_ONLY})


def ext_file(name: str):
    """Faqat bitta aniq faylni beradi (papka ochilmaydi, yo'l ko'rsatib bo'lmaydi)."""
    path = os.path.join(STATIC_DIR, name)

    async def handler(request):
        if not os.path.isfile(path):
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers=SAFE_HEADERS)

    return handler


async def league_notice_loop(bot, interval: float = 60):
    """Mavsum sovrinlari xabarlarini yuboradi; muvaffaqiyatsizlari navbatda qoladi."""
    rank_names = {1: "🥇 1-o'rin", 2: "🥈 2-o'rin", 3: "🥉 3-o'rin"}
    while True:
        try:
            for item in leagues.pending_notifications():
                rank_label = rank_names.get(item["rank"], f"{item['rank']}-o'rin")
                message = (
                    f"🎉 Tabriklaymiz! {item['season_id']} mavsumida {rank_label}ni egalladingiz!\n"
                    f"🏆 Sovrin: +{item['reward']} ❤️ yurak"
                )
                try:
                    await bot.send_message(item["uid"], message)
                except Exception:
                    log.exception("Mavsum sovrini xabari yuborilmadi (uid=%s)", item["uid"])
                    continue
                leagues.mark_notification_sent(item["season_id"], item["uid"])
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Mavsum xabarlari navbatida xato")
        await asyncio.sleep(interval)


async def main():
    stale = duels.refund_stale()  # server qayta ishga tushdi: tugallanmagan duel tikishlari qaytariladi
    if stale:
        log.warning("Tugallanmagan %d ta duel taklifi bekor qilindi, tikishlar qaytarildi", stale)
    orphans = clans.purge_orphans()  # o'chirilgan hisoblarning klan a'zoligi tozalanadi
    if orphans:
        log.info("Klanlardan %d ta eskirgan yozuv tozalandi", orphans)
    old_missions = missions.purge_old()  # 30 kundan eski missiya yozuvlari tozalanadi
    if old_missions:
        log.info("Eski missiya yozuvlaridan %d tasi tozalandi", old_missions)

    app = web.Application(client_max_size=security.MAX_JSON_BODY_BYTES)
    app.router.add_get("/ws", ws_handler)
    app.router.add_get("/health", health)
    app.router.add_get("/kabinet/login", owner_login)
    app.router.add_get("/kabinet", owner_cabinet_page)
    app.router.add_get("/kabinet/api/data", owner_api_data)
    app.router.add_get("/kabinet/api/users", owner_api_users)
    app.router.add_get("/kabinet/api/user", owner_api_user)
    app.router.add_get("/kabinet/api/economy", owner_api_economy)
    app.router.add_get("/kabinet/api/economy/system", owner_api_economy_system)
    app.router.add_get("/kabinet/api/economy/system/export", owner_api_economy_system_export)
    app.router.add_get("/kabinet/api/economy/export", owner_api_economy_export)
    app.router.add_post("/kabinet/api/user/action", owner_api_user_action)
    app.router.add_post("/kabinet/api/limits", owner_api_limits)
    app.router.add_post("/kabinet/api/review", owner_api_review)
    app.router.add_get("/kabinet/api/staff", owner_api_staff)
    app.router.add_post("/kabinet/api/staff", owner_api_staff)
    app.router.add_get("/kabinet/api/admin-requests", owner_api_admin_requests)
    app.router.add_post("/kabinet/api/admin-requests", owner_api_admin_requests)
    app.router.add_post("/kabinet/api/logout", owner_api_logout)
    app.router.add_get("/api/avatar/{uid}", user_avatar)
    app.router.add_get("/api/yt/popular", yt_popular)
    app.router.add_get("/api/yt/search", yt_search)
    app.router.add_get("/", index)
    app.router.add_get("/ext.js", ext_file("ext.js"))
    app.router.add_get("/ext.css", ext_file("ext.css"))

    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()

    global BOT
    bot = BOT = Bot(BOT_TOKEN)

    try:
        me = await bot.get_me()
        global BOT_USERNAME
        BOT_USERNAME = me.username or ""
        log.info("Bot ulandi: @%s", me.username)
    except Exception as e:
        log.error("BOT_TOKEN noto'g'ri yoki Telegram'ga ulanib bo'lmadi: %s", e)
        raise

    if DEV:
        if DEV_AUTH:
            log.warning("DEV=1 yoqilgan: lokal dev autentifikatsiyasi faol.")
        else:
            log.warning("DEV=1 yoqilgan, ammo Railway muhiti aniqlandi: soxta dev: autentifikatsiyasi bloklandi.")

    if YT_API_KEY:
        log.info("YouTube API kaliti topildi (region: %s)", YT_REGION)
    else:
        log.warning("YT_API_KEY berilmagan: trendlar va qidiruv ishlamaydi (faqat havola orqali)")

    if not WEBAPP_URL.startswith("https://"):
        log.warning(
            "WEBAPP_URL https:// bilan boshlanishi kerak, hozir: %r",
            WEBAPP_URL
        )

    try:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="O'ynash",
                web_app=WebAppInfo(url=WEBAPP_URL)
            )
        )
    except Exception as e:
        log.warning(
            "Menyu tugmasi o'rnatilmadi (bot baribir ishlaydi): %s",
            e
        )

    try:
        await bot.delete_webhook()
    except Exception:
        pass

    log.info("Polling boshlandi, server port %s", PORT)

    backup_task = asyncio.create_task(backup_loop())
    tour_task = asyncio.create_task(tournament_game.settle_loop(on_tour_settled))  # haftalik turnirni avtomatik yakunlash
    league_notice_task = asyncio.create_task(league_notice_loop(bot))

    try:
        await dp.start_polling(bot)
    finally:
        backup_task.cancel()
        tour_task.cancel()
        league_notice_task.cancel()
        await asyncio.gather(backup_task, tour_task, league_notice_task, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(main())
