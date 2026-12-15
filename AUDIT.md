# Xavfsizlik auditi — holat

## Bajarildi
- [x] Yurak yig'ish kunlik limiti (db.add_stats, `daily_earn_cap`, standart 50)
- [x] int() chaqiruvlarida OverflowError ushlanadi
- [x] ws_handler da umumiy `except Exception` + log.exception
- [x] DEV=1 yoqilsa ogohlantirish logi
- [x] static/index.html: XSS tekshirildi — foydalanuvchi ma'lumotlari (ism, chat, e'lon, ramka) faqat textContent/className orqali; innerHTML faqat 2 joyda va faqat bo'sh qiymat bilan

## Ochiq
- [ ] /api/yt/search limiti request.remote bo'yicha (proxy ortida hamma uchun bitta IP bo'lishi mumkin); endpoint autentifikatsiyasiz
- [ ] Railway'da DEV=1 o'chiq ekanini tekshirish (Variables)
- [ ] Ikki xil index.html: ildizdagi (eski) va static/index.html (jonli, main.py shuni beradi) — ildizdagisini o'chirish yoki sinxron saqlash
- [ ] CSP sarlavhasi yo'q; three.js (cdnjs) uchun SRI yo'q
- [ ] Sovg'alar tarixi va qabul qiluvchiga yurak (roadmap 3-bo'lim)
- [ ] Admin: ADMIN roli o'ziga cheksiz yurak/XP bera oladi (jurnalga yoziladi) — kerak bo'lsa cheklash
