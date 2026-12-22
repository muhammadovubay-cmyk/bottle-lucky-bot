# Xavfsizlik auditi — holat

## Bajarildi (2-bo'lim yopildi)
- [x] Yurak yig'ish kunlik limiti (db.add_stats, `daily_earn_cap`, standart 50)
- [x] int() chaqiruvlarida OverflowError ushlanadi
- [x] ws_handler da umumiy `except Exception` + log.exception
- [x] DEV=1 yoqilsa ogohlantirish logi
- [x] static/index.html: XSS tekshirildi — foydalanuvchi ma'lumotlari faqat textContent/className orqali
- [x] /api/yt/search limiti haqiqiy mijoz IP'si bo'yicha (X-Forwarded-For oxirgi qiymati)

## Ochiq (keyinga)
- [ ] Ko'p foydalanuvchili sinov (11-bo'lim bilan birga, qo'lda)
- [ ] Railway'da DEV=1 o'chiq ekanini tekshirish (Variables)
- [ ] Ildizdagi eski index.html ni o'chirish (jonli fayl: static/index.html)
- [ ] CSP sarlavhasi; three.js uchun SRI
- [ ] Admin: ADMIN roli o'ziga cheksiz yurak/XP bera oladi (jurnalga yoziladi)

## 3-bo'lim (jarayonda)
- [x] Sovg'a atomik tranzaksiya + tarix (gifts.py), avtomatik testlar qo'shildi
- [x] Qabul qiluvchiga yurak kunlik `daily_earn_cap` limiti bilan beriladi
- [ ] Soxta sovg'a / XP orqali aldashga qarshi limitlar
- [ ] Admin panelda tranzaksiyalar
