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
- [x] Ildizdagi eskirgan index.html olib tashlandi; ilova faqat static/index.html faylini xizmat qiladi
- [ ] CSP'ni majburiy rejimga o'tkazish va buzilishlarni bartaraf etish; three.js uchun SRI
- [x] Mini App va EGA kabinetiga bloklamaydigan CSP Report-Only kuzatuv sarlavhasi qo'shildi; tashqi manbalar dastlabki ro'yxat asosida belgilandi
- [x] Yurak/XP boshqaruvi faqat EGA uchun; ADMIN va BOSH ADMIN serverda rad etiladi, UI boshqaruvlarini yashiradi
- [x] Iqtisodiy vakolat uchun avtomatik rol testi qo'shildi
- [x] Xodimlar mukofoti: 100 yurak / 100 XP kunlik UTC limiti
- [x] Sabab majburiy, o'ziga yoki boshqa xodimga mukofot berish taqiqlangan
- [x] Limitdan oshgan mukofot EGA tasdig'iga yuboriladi
- [x] EGA kabinetida xodimlar hisoboti, pending tasdiqlash/rad etish va limit sozlamalari
- [x] Har bir mukofot append-only audit jadvaliga yoziladi; xodim faqat o'z hisobotini ko'radi
- [x] Mini App Admin paneliga faqat ADMIN va BOSH ADMIN kira oladi; EGA WebSocket admin amallaridan ajratildi
- [x] /kabinet buyrug'i faqat EGA Telegram ID uchun, shaxsiy chatda ishlaydi
- [x] EGA kabineti Mini App tashqarisida alohida brauzer sahifasi sifatida ochiladi
- [x] Bir martalik kirish tokeni (2 daqiqa), HttpOnly/Secure/SameSite cookie va 8 soatlik sessiya
- [x] EGA ro'yxatidan chiqarilgan ID uchun avvalgi brauzer sessiyasi ham bekor qilinadi; DB tekshiruvi avtomatik test bilan tasdiqlangan
- [x] EGA kabinetidagi limit sozlash va mukofot tasdiqlash endpointlari owner-role hamda Origin tekshiruvi bilan himoyalangan
- [x] EGA kabineti POST endpointlari JSON obyektini va raqamli maydonlarni qat'iy tekshiradi; noto'g'ri format xavfsiz 400 javob qaytaradi
- [x] EGA kabineti JSON endpointlari Content-Type, buzilgan JSON va JSON obyekt turini tekshiradi; mijoz format xatolari 500 emas, 400 qaytaradi
- [x] EGA kabinetidan chiqish o'yinning `/` sahifasiga yo'naltirmaydi; sessiya yopilgach xavfsiz tasdiq sahifasi ko'rsatiladi va avtomatik yangilanish to'xtaydi
- [x] WebSocket ulanishida Origin serverning WEBAPP_URL manbasi bilan solishtiriladi; noto'g'ri/manbasiz Origin rad etiladi
- [x] EGA kabinetining o'zgarish kirituvchi POST endpointlari ham ayni Origin normalizatsiya qoidasidan foydalanadi; standart portlar to'g'ri tenglashtiriladi
- [x] EGA login tokeni ishlatilgandan keyingi redirect va kabinet sahifasi Referrer-Policy: no-referrer bilan himoyalangan

## 3-bo'lim (jarayonda)
- [x] EGA kabinetidan o'yinchiga sabab bilan BAN/MUTE berish va bekor qilish
- [x] EGA kabinetidan yurak va XP balansini aniq qiymatga o'rnatish
- [x] EGA kabineti boshqaruv amallarini admin jurnaliga yozish
- [x] EGA va xodim hisoblarini o'yinchi boshqaruv amallaridan himoyalash
- [x] EGA kabinetida o'yinchilarni ism yoki Telegram ID bo'yicha qidirish
- [x] EGA kabinetida o'yinchi statistikasi, faolligi va moderatsiya holatini ko'rish
- [x] O'yinchi qidiruvi/profili uchun avtomatik DB testlari
- [x] Sovg'a atomik tranzaksiya + tarix (gifts.py), avtomatik testlar qo'shildi
- [x] Qabul qiluvchiga yurak kunlik `daily_earn_cap` limiti bilan beriladi
- [x] Sovg'a suiiste'moliga qarshi: yuboruvchi uchun kunlik 100 yurak sarf limiti, qabul qiluvchi uchun kunlik 100 XP limiti va atomik tranzaksiya testlari
- [x] Admin panelda sovg'a tranzaksiyalari: ADMIN/BOSH ADMIN uchun server tekshiruvi, oxirgi 50 yozuv va yuboruvchi/qabul qiluvchi nomlari; ruxsat testlari mavjud
- [ ] Barcha iqtisodiy amallarni yagona filtrlanadigan jurnal ko'rinishida EGA kabinetiga chiqarish; tarix filtrlari va sahifalash
  - [x] economy_transactions jadvali va faqat mavjud SQLite tranzaksiyasi ichida yozadigan db.record_economy() yordamchisi
  - [x] Yangi/kundalik bonus, o'yin mukofoti, baraban, ramka xaridi va EGA balans o'zgarishlari
  - [x] Sovg'a yuborish/qabul qilish, missiya va liga mukofotlari
  - [x] Duel tikishi/yutug'i/qaytarilishi, turnir kirish to'lovi/sovrin/qaytarish, klan yaratish
  - [x] Xodim mukofoti va EGA tasdig'i; umumiy bonus va alohida yurak sarflash yordamchisi
  - [x] Jurnal yozuvi balans yangilanishi bilan birga rollback bo'lishi va asosiy yo'llar uchun avtomatik testlar
  - [x] Yakuniy statik audit: asosiy yurak/XP UPDATE yo'llari tekshirildi; barcha topilgan balans o'zgarishlari ledger bilan bog'langan
  - [x] Duel komissiyasi va turnir komissiyasi alohida `economy_system_events` tizim jurnaliga asosiy tranzaksiya bilan atomik yoziladi; mavjud bo'lmagan hisobga berilmagan turnir sovrini ham alohida qayd etiladi
  - [x] Tizim jurnali EGA uchun owner-only API, UTC sana/manba filtrlari, sahifalash va formula-injection himoyalangan CSV eksport bilan kabinetga chiqarildi
  - [x] Tizim komissiyasi/yo'qotishlari uchun tranzaksiya rollback, owner ruxsati, filtrlar, duel va turnir komissiyalarini tekshiruvchi regression testlar
  - [x] EGA uchun server tomonda faqat owner-role bilan filtrlanadigan, limit/offset sahifalashli iqtisodiy jurnal API
  - [x] EGA kabinetida alohida Iqtisodiyot bo'limi: o'yinchi ID, amal turi, UTC sana oralig'i va sahifalash filtrlari
  - [x] Har bir yozuvda foydalanuvchi, bajaruvchi, yurak/XP delta, balansdan keyingi holat va bog'langan operatsiya ko'rsatiladi
  - [x] EGA iqtisodiy jurnalini CSV formatida eksport qilish: joriy filtrlar saqlanadi, maksimal 5000 yozuv, sessiya/owner tekshiruvi va formula-injection himoyasi
  - [ ] EGA kabinetida tarixni kengaytirilgan tahlil qilish va yakuniy UX tekshiruvi
  - [x] Xodim mukofoti/tasdig'i, duel tikishi/yutug'i/qaytarilishi, turnir kirish/sovrin/qaytarish hamda klan/missiya/liga yozuvlari uchun regression testlar
