# Bottle Lucky Bot

## Fayllar
- `main.py`: Telegram bot + o'yin serveri (WebSocket)
- `db.py`: doimiy saqlash (SQLite): yuraklar, XP, daraja, reyting
- `static/index.html`: Mini App (3D shisha, stol, chat, reyting)

## Ishga tushirish
1. @BotFather'dan bot yarating, tokenni oling.
2. `pip install -r requirements.txt`
3. Serverni https manzilga chiqaring (sinash uchun: `cloudflared tunnel --url http://localhost:8080`).
4. Ishga tushiring:
   BOT_TOKEN=123:ABC WEBAPP_URL=https://sizning-manzil python main.py
5. Botda /start bosing, "O'ynash" tugmasi ochiladi.

Brauzerda sinash: DEV=1 bilan ishga tushiring va WEBAPP_URL manzilini oching (?name=Ali qo'shsangiz ism beriladi).

## Yuraklar va darajalar
- Birinchi kirganda +5 ❤️, har kuni birinchi kirganda +3 ❤️
- Shisha sizni tanlasa: +1 ❤️ va +2 XP; shishani aylantirsangiz: +1 XP
- Daraja: 10·(L−1)² XP kerak (2-daraja 10 XP, 3-daraja 40, 4-daraja 90, ...)
- 🏆 tugmasi: eng ko'p yurak yig'ganlar reytingi (top 20 va sizning o'rningiz)
- 🎡 Omadli baraban: 24 soatda 1 marta bepul (+1, +2, +3, +5, +10 yoki +25 ❤️). Natijani server tanlaydi va bazaga yozadi.
- 😊 Emoji qutisi: chatda emoji tanlash paneli
- 👤 Profil: daraja, XP, yuraklar, reyting o'rni, aylantirgan va tanlangan soni
- ⚙️ Sozlamalar: ovoz va titrash (telefonda saqlanadi)
- 🔀 Stolni almashtirish (pastki o'ng burchak): tasodifiy stol, yopiq stol ochish, raqam bilan kirish, stollar ro'yxati. Stollar o'yinchi kirgan sari ochiladi, bitta stolda 6 tagacha o'yinchi
- 🎞️ YouTube va 💿 radio (chat o'ng chetida): 🔥 mashhur, ⭐ sevimli, 🕐 tarix, 🔍 qidiruv. Tanlangan video/qo'shiqni stoldagi hamma bir vaqtda ko'radi/eshitadi
- iPhone (Apple) emojilari: rasmlar CDN'dan yuklanadi (EMOJI_BASE)

## MUHIM: ma'lumotlar saqlanishi
Hamma narsa `bottle.db` faylida saqlanadi (`DB_PATH` bilan joyini o'zgartirish mumkin).
Ko'p bepul hostinglarda (masalan Render free) fayl tizimi vaqtinchalik: server qayta
ishga tushsa yoki yangilansa, `bottle.db` o'chib ketadi va hamma yurak/daraja yo'qoladi.
Shuning uchun:
- Railway: Volume qo'shing va `DB_PATH=/data/bottle.db` qiling;
- Render: pullik Disk qo'shing (`DB_PATH=/var/data/bottle.db`);
- yoki VPS ishlating (fayl doimiy qoladi).
Bazani vaqti-vaqti bilan nusxalab (backup) turing.

## Deploy
Start buyrug'i: `python main.py`
Muhit o'zgaruvchilari: BOT_TOKEN, WEBAPP_URL, PORT, DB_PATH.
YouTube qidiruvi va "mashhur" ro'yxati uchun (ixtiyoriy): YT_API_KEY (Google Cloud > YouTube Data API v3), YT_REGION (masalan UZ).
Kalit bo'lmasa, "mashhur" bo'limida tayyor ro'yxat chiqadi, qidiruv esa faqat YouTube havolasi bilan ishlaydi.
Eslatma: kunlik kvota cheklangan (qidiruv ~100 ta/kun), shuning uchun natijalar keshlanadi.

## Admin panel (faqat ega va adminlar)
- Ega(lar): muhit o'zgaruvchisi `OWNER_ID=123456789` (bir nechta bo'lsa vergul bilan). ID ni bilish uchun botga `/id` deb yozing.
- Menyu (☰) ichida 🛡️ Admin tugmasi faqat ega/adminlarda chiqadi; huquq serverda Telegram ID bo'yicha tekshiriladi.
- Bo'limlar: statistika, foydalanuvchilar (ID/ism bo'yicha qidirish, yurak/XP, mute, ban, chiqarish, baraban), e'lon (o'yin ichida; ega uchun Telegram xabari va hammaga yurak), stollar, adminlar (ID bo'yicha qo'shish/olib tashlash, faqat ega), sozlamalar (faqat ega), jurnal.

## Ijtimoiy imkoniyatlar
- O'yinchiga bossangiz kartasi ochiladi: 🎁 sovg'a (🌹5 🍫10 🧸20 💎50 ❤; yurak ayriladi, qabul qiluvchi XP oladi), ⚠️ shikoyat (24 soatda 1 marta), 🚫 bloklash (xabarlari yashiriladi, telefonda saqlanadi).
- Shisha tushgach 12 soniya: juftlik 💋 🍸 🍅 reaksiya yuboradi; ikkalasi 💋 bossa, ikkalasiga +2 ❤.
- Aloqa uzilsa o'zi qayta ulanadi.
- Admin panelda 🚩 Shikoyatlar bo'limi.

## Ramkalar, taklif, real vaqt
- 🖼️ Ramkalar (menyuda): 7 ta avatar ramkasi (80-400 ❤), sotib olinadi va kiyiladi; ramkani stoldagi hamma ko'radi. Narxlar serverda (`db.FRAMES`).
- Profilda ID va 📋 nusxalash.
- Haqiqiy serverda (`/health` javob bersa) soxta demo chiqmaydi: ulanish o'zi qayta uriniladi. Demo faqat serversiz ochilganda.
- Stolda yolg'iz qolsangiz 👥 taklif tugmasi chiqadi (botga havola yuboradi). Stollar oynasida 🟢 online soni.
