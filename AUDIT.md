# Xavfsizlik auditi — topilmalar

- [ ] Yurak yig'ish (aylantirish + o'pish) kunlik limitsiz: 2 akkaunt bilan cheksiz yurak (db.add_stats ga daily_earn_cap qo'shish)
- [ ] int() chaqiruvlarida OverflowError ushlanmaydi (gift, report, join_table, radio_play, adm)
- [ ] ws_handler da umumiy `except Exception` + log.exception yo'q
- [ ] /api/yt/search limiti request.remote bo'yicha (proxy ortida hamma uchun bitta IP)
- [ ] Railway'da DEV=1 o'chiq ekanini tekshirish
- [ ] static/index.html (XSS: innerHTML bilan ism/chat chiqarish) tekshirilmagan
- [ ] Sovg'alar tarixi va qabul qiluvchiga yurak (roadmap 3-bo'lim)
