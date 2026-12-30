# ILX — BOTTLE LUCKY BOT YAGONA LOYIHA REJASI
> Infinity Lab Excellence — chegara yo‘q, to‘xtash yo‘q, faqat rivojlanish.
> Versiya: 1.0 | Boshlangan: 2026-12-30 | Holat: faol
> Bu fayl hujjatdir. O‘yin runtime, baza yoki deploy sozlamasi emas.

## 0. Barcha AI va ishlab chiquvchilar uchun majburiy qoida
1. Ish boshlashdan OLDIN shu faylni oxirigacha o‘qi. Keyin README, tegishli kod, test va Git tarixini tekshir.
2. Foydalanuvchi tasdiqlagan qarorlarni qayta so‘rab vaqt yo‘qotma. Noaniq, xavfli yoki ma’lumot yo‘qotishiga olib keladigan amallarni alohida tasdiqlat.
3. Har bir bajarilgan ishni shu faylga yoz: sana, vazifa, o‘zgargan fayl, commit, test natijasi, deploy holati, qolgan ish, xavf.
4. Rejadan hech narsani o‘chirma. O‘zgarsa sababini yoz va eski qarorni tarixda saqla.
5. STATUS: [ ] reja; [~] jarayonda; [x] kod yoki vazifa bajarilgan (dalil bilan); [T] avtomatik test o‘tgan; [D] deploy tasdiqlangan; [U] foydalanuvchi real tekshirgan; [!] bloklangan/xato.
6. Kod yozish, test, commit, merge, deploy va real foydalanuvchi tasdig‘i — alohida holatlar. Hech qachon bittasini boshqasiga tenglashtirma.
7. Production ma’lumotlarini himoya qil. Backup va rollback yo‘lini tekshir. Real token, parol, ID, shaxsiy ma’lumot va maxfiy konfiguratsiyani hujjatga yozma.
8. Hech qachon bosh admin huquqini EGA tasdig‘isiz olib tashlama. Bosh admin admin qo‘shish/o‘chirish so‘rovi yuborishi mumkin; har biri EGA tomonidan alohida tasdiqlanishi kerak.
9. O‘yin iqtisodiyotini himoya qil: premium ramka, yuraklar va pullik imkoniyatlarni oddiy o‘yin orqali cheksiz yoki bepul berma.
10. O‘zgarishdan oldin GitHub branch, commit va production holatini tekshir. Kichik bosqich, diff audit, test, xavfsiz deploy, foydalanuvchi tekshiruvi.
11. Ish tugaganda shu faylni yangilashni unutma. AI o‘zgarishi bu qoidani bekor qilmaydi.
12. Agar dalil yo‘q bo‘lsa «tekshirilmagan» deb yoz. Taxminni bajarilgan ish sifatida ko‘rsatma.

## 1. Loyiha va arxitektura
- Nomi: Bottle Lucky Bot / ILX.
- Telegram Mini App, aiogram + aiohttp, WebSocket, SQLite.
- GitHub: muhammedov nomi taxmin qilinmasin; repository GitHub metadata orqali tekshirilsin. Amaldagi repository: muhammadovubay-cmyk/bottle-lucky-bot.
- Asosiy fayllar: main.py, db.py, static/index.html, static/kabinet.html, tests/, .github/workflows/.
- Railway: GitHub main branch orqali deploy; persistent volume /data; DB_PATH=/data/bottle.db. Real konfiguratsiya qiymatlarini bu yerga yozma.
- O‘yin: 6 o‘rinli stol, public va 4 raqamli private xona, WebSocket, qayta ulanish, YouTube/radio navbati (30).
- XP daraja formulasi: 1 + floor(sqrt(XP/10)) mazmunida tekshirilsin; README formulasi bilan kodni solishtirish kerak.
- Hearts — o‘yin iqtisodiyoti valyutasi; XP — rivojlanish. HP tizimi yo‘q.

## 2. Holatni belgilash mezonlari
- Kod bor: fayl va commit bilan tasdiqlanadi.
- Test o‘tgan: workflow yoki test natijasi yoziladi.
- Deploy: Railway deployment ID, commit va /health tekshiruvi bilan tasdiqlanadi.
- Real QA: foydalanuvchi yoki vakolatli testchi natijasi yoziladi.
- Bajarilgan deb faqat tegishli mezon bilan belgilanadi.
- Quyidagi tarixiy ma’lumotlar mavjud suhbat va GitHub tekshiruviga asoslanadi; ayrim eski ishlar uchun aniq commit/test/deploy dalili hali to‘liq yig‘ilmagan.

## 3. Bajarilgan va mavjud asosiy o‘yin ishlari
### 3.1 Asosiy tizim
- [x] Telegram bot va Mini App asoslari mavjud (README, main.py, static/index.html).
- [x] SQLite saqlash, hearts, XP, daraja, reyting (README/db.py).
- [x] 3D shisha, stol, chat, profil, reyting, emoji, ovoz/titrash sozlamalari (README).
- [x] Public/private stol, xona kodi, 6 o‘rin, stol ro‘yxati (README).
- [x] YouTube/radio navbati, qidiruv, tarix va sinxron ijro (README).
- [x] Sovg‘a, shikoyat, bloklash, o‘yinchi kartasi (README).
- [x] Reaksiyalar, kiss va mukofot mexanikasi (README).
- [x] Omadli baraban va server tomonidagi natija (README).
- [x] Ramkalar sotib olish va taqish (README).
- [x] Profil ID nusxalash, ulanish qayta tiklash (README).
- [ ] Har bir funksiyaning bugungi production QA va regression testini qayta tasdiqlash.

### 3.2 Missiyalar, klan, liga va o‘yin iqtisodiyoti
- [x] main.py da missions, mission_game, clans, clan_game, leagues modullari importi mavjud.
- [x] Spin, wheel, kiss hodisalari missiya hisobiga yozilishi main.py da mavjud.
- [x] Liga mavsumini avtomatik yopish chaqiruvi mavjud.
- [x] Ban/o‘chirilgan foydalanuvchi klan a’zoligini tozalash chaqiruvi mavjud.
- [x] Klan tark etish va qayta qo‘shilish foydalanuvchi tomonidan ishlashi tushunilgan/tekshirilgan.
- [ ] Missiyalar: har bir missiya, mukofot, qayta hisoblash, kunlik/haftalik holat, server tekshiruvi va suiiste’mol himoyasini audit qilish.
- [ ] Klan: yaratish narxi, qo‘shilish/tark etish, qayta kirish, rollar, a’zolar limiti, nom, chat, o‘chirish, orphan tozalash, mukofot va tranzaksiya auditini tekshirish.
- [ ] Liga: mavsum chegarasi, duel tikishlari, komissiya, qaytarish, natija, reyting, tenglik, takroriy hisob-kitob va mukofotlarni tekshirish.
- [ ] Turnirlar: kirish narxi, komissiya, sovrin, qaytarish, g‘oliblar, takroriy to‘lov, haftalik/mavsumiy rejim, EGA mukofot ro‘yxati.
- [ ] Narxlar: klan yaratish, turnir kirishi, liga duel tikishlari, sovg‘alar, ramkalar va boshqa mahsulotlar uchun EGA boshqaruvi.
- [ ] Oddiy o‘yin orqali premium ramka va hearts iqtisodiyotini chetlab o‘tish yo‘llarini yopish.
- [ ] Hall of Champions, g‘oliblar tarixi, RP reyting, haftalik va mavsumiy turnirlarni keyingi bosqichda ishlab chiqish.
- [ ] Telegram Premium/NFT kabi tashqi mukofotlarni alohida keyingi bosqichga qoldirish.
- [ ] Har bir yuqoridagi band bo‘yicha mavjud kod va tarixni tekshirib, aniq bajarilgan/qolgan holatni yangilash.

### 3.3 Bonus va profil
- [x] Welcome va daily bonus mexanikasi mavjud (README).
- [ ] Daily bonus avtomatik berilmasin; foydalanuvchi claim modal orqali olsin.
- [!] Claim modal «Mukofot olindi» holatida katta qolishi/avtomatik yopilmasligi xatosi. Alohida test rejimida tekshirilsin; production bonusga zarar bermaslik.
- [ ] Telegram profil nomi va fotosi yangilanishini tekshirish. Oldingi sinovda deploydan keyin ham ishlamagan.
- [ ] Profil statistikasi: hearts/kisses, jami olingan sovg‘alar, XP va reyting ko‘rinishini yakunlash.
- [ ] Bo‘sh XP kiritilganda Number("") = 0 xatosini yopish; double-submit/in-flight himoyasi.

## 4. EGA kabineti — eng yuqori ustuvorlik
### 4.1 Kabinet poydevori
- [x] EGA kabineti alohida /kabinet yo‘nalishida.
- [x] EGA Control Center Navigation Foundation bo‘yicha ish main commit 60c433b6 ga yetgan (GitHub main).
- [x] Oldingi aniq deployment uchun 059ab53a4ddede79ad7810660d126e71be5ecfa6 ko‘rsatilgan; foydalanuvchi ishlashini tasdiqlagan.
- [x] Chiqish tugmasi va birinchi bo‘lim ochilishi xatolari oldingi suhbatda tuzatilgan.
- [x] ID qidirish va Telegram test oldingi foydalanuvchi sinovida ishlagan.
- [ ] Kabinet dizayni professional, silliq animatsiyali, bolalarcha bo‘lmagan uslubda yakunlansin.
- [ ] Barcha bo‘limlar, mobil UX, loading, empty/error holatlar va session/origin himoyasi QA.
- [ ] Barcha o‘yinchilar ro‘yxati: faqat ID emas, ism, Telegram profil, rol, holat, qidiruv/filtr.
- [ ] Narx boshqaruvi: barcha mahsulot, klan, turnir va liga.
- [ ] Hisobotlar: bosh admin/admin faoliyati, shikoyatlar, moderatsiya, iqtisodiy harakatlar, audit log.

### 4.2 Himoyalangan hisoblar va EGA vakolati
- [x] Ishchi branchda owner target guard va server/database darajasidagi himoya o‘zgarishlari mavjud.
- [x] Policy, integration va admin request test fayllari qo‘shilgan.
- [ ] EGA oddiy o‘yinchi, admin, bosh admin va himoyalangan hisoblar bo‘yicha tasdiqlangan huquqlarni yakuniy audit qilish.
- [ ] EGA admin hisobiga hearts qo‘shish.
- [ ] EGA admin hisobiga XP qo‘shish.
- [ ] EGA yangi admin qo‘shish.
- [ ] EGA bosh admin tayinlash.
- [ ] EGA adminni ishdan chetlatish.
- [ ] Har bir amal uchun server-side ruxsat, target tekshiruvi, audit, aniq xato xabari, takroriy yuborish himoyasi.
- [ ] Boshqa EGA hisoblari bo‘yicha xavfsizlik siyosatini foydalanuvchi qarori bilan yakunlash; ishchi branchda qo‘shimcha himoya mavjud.
- [ ] EGA kabinetida staff boshqaruvi alohida aniq UI sifatida yakunlash va real QA.

### 4.3 Bosh admin so‘rovlari va EGA tasdig‘i
- [x] admin_requests jadvali, pending/approved/rejected holatlari, requester, target, reason, reviewed_by/at.
- [x] Pending target uchun unique index.
- [x] Bosh admin admin qo‘shish/olib tashlash so‘rovi; sabab 5–200 belgi; self/owner va noto‘g‘ri rol himoyasi.
- [x] EGA tasdiqlash/rad etish, rolni qayta tekshirish, tranzaksiya va audit.
- [x] EGA kabinetida pending/history ro‘yxati va tasdiqlash/rad etish tugmalari.
- [x] Bosh admin UI da sabab so‘rash; EGA to‘g‘ridan-to‘g‘ri boshqaruvi saqlangan.
- [x] EGA Telegram xabarnomasi best-effort sifatida kodlangan; yetkazilmasa asosiy amal bekor qilinmaydi.
- [x] Owner remove tugmasi ortiqcha bosish xatosi ishchi branchda tuzatilgan.
- [x] Pending so‘rovlar tarix limiti sabab yashirinib qolishi xatosi tuzatilgan; regression test qo‘shilgan.
- [ ] Telegram real yetkazilishi, EGA kabineti API, bosh admin va oddiy admin real sessiyalari bilan QA.
- [ ] Bir vaqtning o‘zida ikki tasdiqlash, role o‘zgarishi, duplicate va rollback sinovlari.
- [ ] Ishchi branchning so‘nggi CI natijasini tekshirish, xavfsiz deploy va foydalanuvchi QA.
- [ ] Chief promotion/demotion bo‘yicha EGA bevosita boshqaruvi va bosh admin so‘rov doirasini alohida tasdiqlash.
- [!] Oldingi noto‘g‘ri qaror: bosh admin UI dan admin boshqaruvi yashirilgan (96791a20...). Bu foydalanuvchi talabiga zid. Keyingi ishchi branchda UI qayta tiklanib, so‘rov/tasdiq modeli yozilgan. Noto‘g‘ri commitni productionga alohida olib chiqma.

## 5. Ishchi branch va tekshiruvlar (2026-12-30)
- Branch: feat/ega-player-controls-audit.
- Main bazasi: 60c433b6ccb10744754182065c7f3461989d6af5.
- GitHub compare: 20 commit oldinda, 0 ortda; 8 ta o‘zgargan fayl (bu hujjat yaratilishidan oldin).
- O‘zgargan fayllar: db.py, main.py, static/index.html, static/kabinet.html, .github/workflows/ega-target-tests.yml, 3 test fayli.
- [x] fb86ee6... DB owner target guard.
- [x] cd1fa091... HTTP guard.
- [x] c9dc847... static policy test.
- [x] 860277... integration test.
- [x] c563935... GitHub Actions.
- [x] 862750... integration kengaytirish.
- [x] a91fd9... kabinet ogohlantirish.
- [x] 905195c57bf3d515a3a2074a9fede8d2a75121dc — admin request DB.
- [x] 5d3b8b7e03ee9eafd5fe6e5922ec396ed1854f4b — owner API/chief interception.
- [x] 05012c2105abd3b90a207660f90f295c83ca28b6 — admin UI.
- [x] e4e32e4b39a3811bb87158ed7310354d62702efe — EGA kabinet so‘rovlari.
- [x] 1d51c9d542803372ed00b6afa381a2b272e344a5 — request integration test.
- [T] GitHub Actions run 52502428540 — success (oldingi qayd).
- [x] 25e2d39e5e3cc095a44194218ad654bf03bbb401 — Telegram notification.
- [x] b5594f5c864f0d51b5620201de65df418ea86d80 — notification static test.
- [T] GitHub Actions run 52502698896 — success (oldingi qayd).
- [x] ff3352d93a2efb1cdad0207dfc08c5b2158c03b4 — owner remove click fix.
- [x] 816988f4113b76f03019b836a93690a910b9b75b — pending/history query fix.
- [x] 9f647e78391badcc963bf03912936f4026a774e2 — 101 tarix regression test.
- [ ] So‘nggi workflow run 52503475370 va tegishli commit holatini qayta tekshirish (oldingi kuzatuvda in_progress).
- [ ] Barcha 20 commit tarixini GitHub orqali tekshirib, bu ro‘yxatni to‘liq SHA va test dalillari bilan yakunlash.
- [ ] Draft PR #13 ni audit qilish; main bilan merge faqat xavfsizlik va QA talablaridan keyin.
- [!] Production deploy hali tasdiqlanmagan. Railway service main branchga ulangan; ishchi branch kodini productionda deb aytma.
- [!] Sandbox dry-run: real token izolyatsiyasi kafolatlanmagan, shuning uchun real bot token bilan test deploy qilinmagan.
- [ ] Test uchun alohida dummy bot token, alohida test DB va real secretlardan izolyatsiyalangan muhit.
- [ ] /health, session, EGA, chief, admin, player, Telegram, DB persistence, rollback va real foydalanuvchi QA.
- [ ] Faqat tekshiruvdan so‘ng foydalanuvchi aniq deploy tasdig‘i bilan productionga chiqarish.

## 6. EGA iqtisodiyot va analytics
- [x] Kabinetda iqtisodiy hodisalar nomlari mavjud: mission_reward, league_reward, duel_stake, tournament_prize/refund/commission, clan_create, duel_commission.
- [ ] Analytics rejasi: analytics_overview va EGA-only endpoint.
- [ ] Bo‘sh DB, income/expense, transaction count, owner 200, unauthorized/admin/player 401.
- [ ] Analytics hech qanday DB mutatsiyasi qilmasligi va mavjud EGA funksiyalarini buzmasligi.
- [ ] EGA kabinetida umumiy daromad, xarajat, mahsulotlar, foydalanuvchilar, klan/liga/turnir, trend va anomaliya.
- [ ] ILX Analytics: GitHub audit va dizayn rejalari; commit/merge/deploy/integration test holatini alohida tekshirish.
- [ ] PostHog o‘rniga avval sodda ILX analytics; maxfiylik va minimal ma’lumot yig‘ish.
- [ ] EGA narx o‘zgartirishi: validation, audit log, eski/yangi narx, rollback va real vaqt yangilanishi.
- [ ] Premium hearts/ramkalar monetizatsiyasi uchun iqtisodiy muvozanat va suiiste’mol himoyasi.

## 7. Xavfsizlik va sifat
- [ ] Server-side Telegram ID va rol tekshiruvi; UI yashirishni xavfsizlik deb hisoblama.
- [ ] OWNER_ID konfiguratsiyasini tekshirish, maxfiy qiymatlarni yozmaslik.
- [ ] CSRF/origin/session, auth, input validation, rate limit, duplicate va race condition.
- [ ] SQL transaction, migration, backup, rollback, SQLite WAL va volume saqlanishi.
- [ ] Har bir admin amaliga audit: kim, qachon, kimga, nima, sabab, natija.
- [ ] Testlar: unit, integration, role matrix, empty DB, error path, regression, frontend/mobile, deployment smoke.
- [ ] Test DB hech qachon production DB emas; real token testga ko‘chirilmaydi.
- [ ] CI muvaffaqiyatini oxirgi commit bilan bog‘lab tekshirish.
- [ ] Production health, log, DB backup va rollback tekshiruvi.
- [ ] GitHub secrets, Railway vars, private repo va ruxsatlarni audit qilish.
- [ ] Boshqa AI/agentlar uchun private, izolyatsiyalangan yordamchi loyiha; o‘yin ichiga qo‘shilmaydi. API xarajati sabab hozircha keyinga qoldirilgan.
- [ ] Replica Skill GitHub auditidan faqat foydali va xavfsiz qismlarni ILX DEV TEAMga moslashtirish; maxfiy repo va ma’lumotni tashqi agentga bermaslik.

## 8. ILX DEV TEAM ish tartibi
- Virtual rollar: arxitektura, backend, frontend/UI, o‘yin iqtisodiyoti, security, QA, DevOps.
- Sifat tezlikdan ustun. Kichik bosqichlar, risk/yon ta’sir, diff va test.
- «Tekshir va boshla» — tegishli vazifani tekshir, kodla, testla, hujjatla. Xavfli amallar uchun aniq tasdiq kerak.
- «Boshla» — kelishilgan bosqichda ishlashni davom ettir; foydalanuvchini takroriy ruxsat bilan charchatma.
- Har bir yakuniy hisobot: bajarilgan, commit, test, deploy, qolgan, xavf va keyingi bitta amaliy qadam.
- Telefon orqali GitHub/Railway ishlashni hisobga ol; keraksiz qo‘lda kod ko‘chirishni kamaytir.
- Foydalanuvchi shaxsiy ma’lumotlarini, maxfiy kalitlarni va real IDlarni boshqa AIga bermaslik.

## 9. Ishlar ustuvorligi
1. EGA kabineti va kritik xatolar.
2. Bosh admin tasdiqlash oqimi va staff boshqaruvi xavfsizligi.
3. Admin hisobiga hearts/XP va EGA rollarini yakunlash.
4. Test izolatsiyasi, DB saqlanishi, backup, rollback, final QA.
5. Missiyalar/klan/liga/turnir va iqtisodiyotdagi kritik kamchiliklar.
6. EGA analytics va narx boshqaruvi.
7. UX animatsiya va professional dizayn.
8. Hall of Champions, kengaytirilgan turnirlar, tashqi mukofotlar, AI agent yordamchi loyiha.
- Maqsad: 2027-01-01 atrofida barqaror birinchi versiya; sifat va xavfsizlik talabidan voz kechilmaydi. Muddat holatini keyingi yangilanishda qayta bahola.

## 10. Har bir yangi ish uchun jurnal shabloni
### YYYY-MM-DD — [vazifa]
- Status: [ ] / [~] / [x] / [T] / [D] / [U] / [!]
- Talab va sabab:
- O‘zgargan fayllar:
- Branch:
- Commit SHA:
- Test va natija:
- Xavfsizlik / DB / iqtisodiyot ta’siri:
- Deploy ID va /health:
- Foydalanuvchi QA:
- Qolgan ish:
- Xato va tuzatish:
- Keyingi qadam:
- Hujjat yangilangan sana:

## 11. Ochiq masalalar va tekshiruv qarzlari
- [ ] Barcha eski suhbatlardagi #12 va boshqa raqamli vazifalarni aniq nomi va holati bilan inventarizatsiya qilish.
- [ ] GitHub tarixidagi qolgan commitlar va PRlar bo‘yicha yo‘qolgan vazifalarni aniqlash.
- [ ] README eski bonus, narx va admin vakolati tavsiflarini amaldagi kod bilan solishtirish.
- [ ] Production va branch farqlarini doim yangilab borish.
- [ ] Foydalanuvchi keyingi suhbatda yangi reja aytsa, shu faylga qo‘shish.
- [ ] Har bir yangi AI shu faylga yozish qoidasini bajarishi va bajarilmagan ishni bajarilgan deb belgilamasligi.
- [ ] Hech bir reja bandi yo‘qolmasligi uchun har yangilanishda ochiq bandlar soni va bo‘limlarini ko‘zdan kechirish.
- [ ] Ushbu dastlabki reja to‘liq tarix emas; eski chatlar, issue, PR va koddan qo‘shimcha bandlar topilsa, shu faylga qo‘shilsin.

## 12. Dastlabki hujjat yaratish qaydi
### 2026-12-30 — ILX_REJA.md
- Status: hujjat yaratish amali bajarilayotgan paytda yozildi; commit SHA keyingi yangilanishda qo‘shilsin.
- Manbalar: GitHub README, db.py, main.py, static/kabinet.html, main...ishchi branch compare, mavjud loyiha suhbatlari va avvalgi tekshiruv qaydlari.
- Xavfsizlik: faqat Markdown; runtime, DB, secret, deploy yoki o‘yin kodiga o‘zgartirish yo‘q.
- Branch: feat/ega-player-controls-audit.
- Test: hujjat mavjudligi va diff tekshiriladi; runtime test talab qilinmaydi, lekin branch CI holati alohida tekshiriladi.
- Deploy: yo‘q; productionga ta’sir qilmaslik uchun ishchi branchda.
- Qolgan: barcha eski chatlar va commitlar bo‘yicha inventarizatsiya; hujjatni keyingi har bir ishda yangilash.
