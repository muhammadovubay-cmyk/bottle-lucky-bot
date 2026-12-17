"""Ligalar: XP bo'yicha avtomatik (Bronza -> Chempion). Faqat unvon, o'yin balansiga ta'sir qilmaydi."""

LEAGUES = [
    {"id": "bronze", "name": "Bronza", "icon": "🥉", "min": 0},
    {"id": "silver", "name": "Kumush", "icon": "🥈", "min": 100},
    {"id": "gold", "name": "Oltin", "icon": "🥇", "min": 400},
    {"id": "platinum", "name": "Platina", "icon": "💠", "min": 1000},
    {"id": "diamond", "name": "Olmos", "icon": "💎", "min": 2500},
    {"id": "champion", "name": "Chempion", "icon": "👑", "min": 6000},
]


def _index(xp) -> int:
    if isinstance(xp, bool) or not isinstance(xp, int):
        xp = 0
    idx = 0
    for i, lg in enumerate(LEAGUES):
        if xp >= lg["min"]:
            idx = i
    return idx


def league_of(xp) -> dict:
    """To'liq ma'lumot: id, name, icon, min, next (keyingi liga uchun kerakli XP yoki None), next_name."""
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
