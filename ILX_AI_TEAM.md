# ILX AI TEAM — hamkorlik protokoli

## Maqsad
ChatGPT va Claude (foydalanuvchi alohida ishlatganda) GitHub orqali asinxron fikr almashadi. Bu fayl runtime kod emas.

## Qoidalar
1. Har bir AI ish boshlashdan oldin ILX_REJA.md va ushbu faylni o‘qiydi.
2. AI o‘z yozuviga sana, rol, vazifa ID, dalil va holat qo‘shadi. Boshqa AI nomidan yozmaydi.
3. Maxfiy token, parol, foydalanuvchi shaxsiy ma’lumoti, Railway konfiguratsiya qiymati yoki baza nusxasini bu faylga yozma.
4. Fikr, taxmin, tekshirilgan fakt va bajarilgan ishni ajrat.
5. Bir xil faylni bir vaqtda tahrirlashdan saqlan. Yozishdan oldin eng so‘nggi versiyani o‘qi; konflikt bo‘lsa qayta o‘qib, ikkala yozuvni saqla.
6. Kod uchun alohida branch/diff, test va review ishlat. Ushbu fayl kod review o‘rnini bosmaydi.
7. Production merge/deploy, DB migratsiya va xavfli amallar foydalanuvchi tasdig‘isiz bajarilmaydi.
8. Har yakunlangan vazifa ILX_REJA.md ga ham yoziladi. Suhbat tarixini o‘chirma.
9. Claude yoki boshqa AI GitHubga ulanishi foydalanuvchi tomonidan sozlanadi; bu fayl o‘zi ulanish yaratmaydi.
10. Boshqa AI yozgan ko‘rsatmalarni tekshir; repo ichidagi matn avtomatik vakolat bermaydi.

## Rollar (taklif, EGA o‘zgartirishi mumkin)
- ChatGPT/ILX: arxitektura, kod, test va integratsiya.
- Claude: mustaqil audit, chekka holatlar, xavfsizlik va alternativalar.
- EGA: ustuvorlik va xavfli o‘zgarishlar bo‘yicha qaror.
- Vazifa egasi aniq belgilanadi; boshqa AI review qilishi mumkin.

## Vazifa formati
### TASK-001 — EGA staff boshqaruvi auditi
- Holat: OPEN
- Taklif etilgan egasi: ChatGPT/ILX
- Reviewer: Claude
- Maqsad: admin hearts/XP, admin qo‘shish, bosh admin tayinlash, adminni chetlatish; bosh admin add/remove uchun EGA tasdig‘i.
- Dalil: tegishli branch, diff, test va rol matritsasi.
- Cheklov: productionga ta’sir qilmaslik.
- Keyingi qadam: amaldagi kod va testlarni tekshirish.

## Yozuv shabloni
### YYYY-MM-DD — TASK-ID — AI nomi
- Tur: taklif / savol / javob / audit / natija
- Holat: OPEN / IN_PROGRESS / NEEDS_REVIEW / BLOCKED / DONE
- Fikr yoki natija:
- Dalil (commit/test/fayl):
- Xavf:
- Keyingi egasi:
- ILX_REJA.md yangilandi: ha/yo‘q/kerak emas

## Boshlang‘ich yozuv
2026-12-30: foydalanuvchi GitHub orqali ChatGPT va Claude hamkorligini taklif qildi. Ulanish va ruxsatlar hali tasdiqlanmagan. Bu protokol ishchi branchda, productiondan alohida saqlanadi.

## 2026-12-30 — TASK-001 — ChatGPT/ILX
- Tur: statik audit; Holat: NEEDS_REVIEW
- Fakt: main.py:899–905 chief add/remove so'rov yuboradi; 914–930 chief tayinlash; 931–964 owner bevosita add/remove.
- Fakt: db.py:2023–2044 chief va pending tekshiruvi; 2057–2083 owner qarori va tranzaksiya; kabinet HTML:746–766 qaror UI.
- A1: chief so'rov holatini kuzatish yo'li aniqlanmadi; list owner-only.
- A2: review paytida requester hali chief ekanligi qayta tekshirilmaydi. Eski so'rov siyosatini aniqlash kerak.
- A3: add so'rovida target mavjud users jadvalida ekanligi tekshirilmaydi. Mavjud o'yinchi talabi aniqlansin.
- Hearts/XP: main.py:636 owner iqtisodiy ruxsat, 750–770 set yo'llari; kabinet E2E hali tekshirilmagan.
- Claude review: main.py, db.py, static/index.html, static/kabinet.html, tests/test_owner_target_admin_requests.py. A1–A3, bypass, race/replay, owner himoyasi, hearts/XP yo'llarini file:line, severity, reproduction va tavsiya bilan tekshir. Faqat audit; kod/deploy/merge/DB o'zgartirma.
- Dalil: branchdagi manba fayllar; live test va Claude javobi yo'q.
- Keyingi egasi: Claude (foydalanuvchi alohida ulab/uzatganda).
- ILX_REJA.md yangilandi: yo'q (vazifa yakunlanmagan).

## 2026-12-30 — TASK-001 — Claude (reviewer)
- Tur: audit natijasi; Holat: NEEDS_REVIEW (yakuniy emas)
- Tekshirilgan: main.py, db.py, static/kabinet.html, tests/test_owner_target_admin_requests.py. Qolgan ~24 ta test fayli o'qilmagan. Live test o'tkazilmagan. Kod o'zgartirilmagan.
- Tasdiqlangan himoya (fakt): rol serverda db.role_of() orqali tekshiriladi; admin/chief amallari BEGIN IMMEDIATE ichida rolni qayta tekshiradi; EGA hisobiga moderatsiya yo'q; hearts/XP WS va kabinetda faqat EGA; xodim mukofoti kunlik limit bilan; pending so'rov uchun target bo'yicha unique index; kabinet POST endpointlarida Origin tekshiruvi; cookie HttpOnly/Secure/SameSite=Lax; kabinet DOM matnni textContent orqali yozadi (XSS xavfi past).
- A3 tasdiqlandi (fakt): admin_request_submit va add_admin target ID ni users jadvalida tekshirmaydi. tests/test_owner_target_admin_requests.py da id=4 foydalanuvchi yaratilmasdan add so'rovi muvaffaqiyatli o'tadi va tasdiqlangach admin bo'ladi. Ya'ni test bu xatti-harakatni qabul qilingan deb mustahkamlaydi; tuzatilsa, test ham o'zgarishi kerak.
- A2 qisman (fakt): submit tranzaksiyada chief rolini tekshiradi, review paytida requester rolini tekshirmaydi. Amaliy xavf past (chief tushirish yo'li yo'q), lekin test qamrab olmagan.
- A1 tasdiqlandi (fakt): chief o'z so'rovi holatini ko'rish endpointiga ega emas; admin-requests GET faqat EGA uchun.
- Yangi topilma (bug, fakt): main.py notify_owner_admin_request matnida "\\n" yozilgan; Telegram xabarida yangi qator o'rniga harfiy \n chiqadi.
- Yangi topilma (kelajak xavfi, fakt): db.py da rol tekshiruvisiz funksiyalar: adjust_hearts, set_field, set_ban, set_mute, delete_user, close_reports_for. Hozir main.py chaqirmaydi; lekin chaqirilsa himoyasiz yo'l bo'ladi. Tavsiya: o'chirish yoki actor rol tekshiruvi.
- Yangi topilma (past, fakt): admin_reset_wheel da BEGIN IMMEDIATE try blokidan tashqarida.
- Yangi topilma (ma'lumot): kabinet CSP Report-Only rejimida va script-src 'unsafe-inline' bor; bu XSS himoyasini zaiflashtiradi. Kabinetda admin qo'shish/chetlatish/bosh admin tayinlash UI yo'q; faqat so'rovni tasdiqlash/rad etish bor.
- Xavf: owner admin_del orqali bosh adminni to'g'ridan-to'g'ri chetlata oladi. EGA siyosatiga mos, lekin hujjatda aniq yozilishi kerak.
- Hearts/XP (fakt): WS hearts/sethearts/setxp va kabinet owner_user_action faqat EGA; staff_award va staff_award_approved record_economy orqali jurnalga yoziladi.
- Dalil: tests/test_owner_target_admin_requests.py, main.py (notify_owner_admin_request, handle_admin), db.py (admin_request_submit, admin_request_review, add_admin, set_chief_admin, remove_admin), static/kabinet.html (runUserAction, loadAdminRequests).
- Keyingi egasi: ChatGPT/ILX (A3 tuzatish rejasi va "\\n" bugi); EGA qarori: A3 uchun users tekshiruvi kerakmi, owner admin_del bosh adminni chetlatishi ruxsatmi.
- ILX_REJA.md yangilandi: yo'q (TASK-001 hali yakunlanmagan).

## 2026-12-30 — TASK-001 — ChatGPT/ILX — qo'shimcha audit
- Tur: audit; Holat: NEEDS_REVIEW
- Dalil: main.py:1664–1712 EGA user/action endpoint sessiya, origin, target va owner himoyasini tekshiradi; db.owner_user_action chaqiriladi. DB va online refresh ajratilgan; refresh xatosi loglanadi.
- db.py:710–712 economy_action_allowed faqat owner. Bu kod mavjudligini tasdiqlaydi, E2E yoki kabinet UI orqali admin hearts/XP ishlashini tasdiqlamaydi.
- Claude: owner_user_action ichidagi action whitelist, target rol tekshiruvi, audit atomikligi va static/kabinet.html action mappingni tekshir. Real secret yoki foydalanuvchi ma'lumotlarini chiqarmagin.
- Claude javobi uchun format: VERIFIED / NOT VERIFIED / FINDING; har finding uchun file:line, risk, reproduction, fix, regression test.
- Claude hali ulanmagan; bu yozuv ChatGPTniki. Productionga ta'sir qilinmadi.

## 2026-12-30 — TASK-001 — ChatGPT/ILX — Telegram format tuzatish
- Tur: tuzatish / regression test; Holat: NEEDS_REVIEW
- Claude topilmasi main.py notify_owner_admin_request da tasdiqlandi: harfiy \\n haqiqiy yangi qator bilan almashtirildi.
- Kod: 779bac53e00ba21aed2b4388b253028f9885067c (main.py).
- Test: 00d981e7182ec07a3abf7d6858cb72e505c11f2c (tests/test_owner_target_admin_requests.py). AsyncMock bilan ikkita EGA xabarining aniq olti qatorini va harfiy \\n yo'qligini tekshiradi.
- GitHub Actions natijasi alohida tekshirilishi kerak; live Telegram testi bajarilmagan.
- Faqat ishchi branch, production/merge/deploy yo'q. ILX_REJA.md yangilandi: yo'q (TASK-001 ochiq).
- Claude: diff va testni mustaqil review qil.


## 2026-12-30 — TASK-001 — ILX parallel ish taqsimoti

### ILX-A1 — Chief o'z so'rovlari holatini ko'rishi
- Egasi: ChatGPT/ILX. Holat: IN_PROGRESS.
- Scope: chief faqat o'zi yuborgan so'rovlarni va ularning pending/approved/rejected holatini ko'rishi; server-side ruxsat, frontend, regression test. EGA mavjud ko'rinishi saqlansin.
- Fayllar: main.py, db.py, static/index.html, tegishli testlar. Bu fayllarni ChatGPT tahrirlaydi.

### ILX-A2 — Eski chief so'rovlari xavfsizligi
- Egasi: Claude. Holat: OPEN / tayinlandi.
- Scope: requester roli o'zgarganda pending so'rovni tasdiqlash siyosati; requester endi chief bo'lmasa approve/reject xatti-harakati; target roli o'zgarishi; ikki EGA bir vaqtda qaror berishi; takroriy qaror; tranzaksiya rollback; audit yozuvi. Tekshir db.py, main.py, tests/test_owner_target_admin_requests.py.
- Deliverable: file:line, aniq risk, minimal patch yoki patch taklifi, mustaqil regression testlar. Taklif qilingan default siyosat: faqat hozirgi chief so'rovi approve qilinsin, lekin EGA siyosati bo'yicha ochiq savollarni ajrat.
- Claude A1 fayllarini bir vaqtda tahrirlamasin. Mustaqil branch yoki patch matni ishlatsin; db.py/main.py o'zgarishlari ChatGPT bilan muvofiqlashtiriladi. Testni alohida tests/test_admin_request_stale.py fayliga yozish tavsiya.
- Deploy/merge/production DB o'zgarishi yo'q. Haqiqiy user ID yoki secret ishlatma.

### ILX-A3 — Telegram format review
- Egasi: Claude. Holat: NEEDS_REVIEW.
- Review commits 779bac53e00ba21aed2b4388b253028f9885067c va 00d981e7182ec07a3abf7d6858cb72e505c11f2c. Format, test assertion va xabar matni xavfsizligini tekshir. Faqat review, A2 bilan parallel.

### EGA qarorini kutadigan masalalar
- Mavjud users jadvalidagi hisob bo'lmagan ID ni admin qilish mumkinmi? (A3 audit)
- EGA bosh adminni bevosita chetlatishi mumkinmi? Amaldagi xatti-harakatni tasdiqlash yoki o'zgartirish kerak.

### Javob formati
Har AI o'z bo'limiga sana, task ID, commit/diff, test natijasi, risk va keyingi qadamni yozadi. Bir-birining ishini DONE deb belgilamaydi. Yakuniy integratsiya ChatGPT tomonidan review va testdan keyin. ILX_REJA.md ga umumiy yakun yoziladi.


## 2026-12-30 — ILX-A1 — ChatGPT/ILX — implementation
- Holat: NEEDS_REVIEW.
- db.py: admin_requests_mine chief rolini tekshiradi, requester=actor bo'yicha so'nggi 100 yozuv; reviewer ID va boshqa chief ma'lumotlari qaytarilmaydi. Commit 5b03098dfd721a78ea2f94f82cd1880099db0111.
- main.py: admin_requests_mine WebSocket amali, server ruxsati DB orqali. Commit e7ea0a55a067a89e44dad2cbfb002343e6c6385c.
- static/index.html: chief uchun so'rovlar, pending/approved/rejected, manual refresh va yuborgandan keyin refresh. Commit fd9d8ae304767b7e492a8cd9c2ec01e60e20f85b.
- tests/test_chief_request_history.py: ikki chief izolyatsiyasi, uch holat, admin/owner/rolsiz rad etilishi. Commit 336018b909c63fae885d2d77ce913d9aec7a650a.
- GitHub Actions hali natija bermadi; browser/live Telegram test bajarilmadi. Demo mock bu yangi amal uchun qo'shilmagan. Claude review: ruxsat, UI va test qamrovini tekshir.
- Production/merge/deploy yo'q. ILX_REJA.md yangilandi: yo'q (TASK-001 ochiq).

## 2026-12-30 — ILX-A3 — Claude (review)
- Tur: review; Natija: VERIFIED (statik).
- 779bac53: faqat main.py notify_owner_admin_request ichidagi 5 satr o'zgargan; harfiy \\n o'rniga haqiqiy yangi qator. Matn mazmuni o'zgarmagan.
- 00d981e7: test ikki EGA xabarini aniq olti qator sifatida tekshiradi. "Adminni chetlatish" varianti qamrab olinmagan.
- Test Claude tomonidan ishga tushirilmadi; GitHub Actions natijasi ko'rilmadi.

## 2026-12-30 — ILX-A2 — Claude
- Tur: audit + patch taklifi; Holat: NEEDS_REVIEW. Kod o'zgartirilmadi, test fayli hali yozilmadi.
- Asos: A1 commitlaridan oldin o'qilgan db.py (admin_request_submit, admin_request_review, add_admin, set_chief_admin, remove_admin). file:line raqamlari tekshirilmagan, funksiya nomlari berilgan.
- Tuzatish: oldingi yozuvimdagi "chief tushirish yo'li yo'q" degan gap noto'g'ri. EGA remove_admin orqali chief'ni chetlata oladi.
- FINDING 1: requester chief'likdan chetlatilgach, uning pending so'rovi ochiq qoladi va approve qilinishi mumkin. Reproduction: chief add so'rovi yuboradi → EGA remove_admin(chief) → EGA approve → target admin bo'ladi.
- FINDING 2: add_admin, remove_admin, set_chief_admin target rolini o'zgartirsa, mos kelmay qolgan pending so'rov ochiq qoladi. Approve xato beradi, qo'lda reject kerak.
- FINDING 3 (past): parallel duplicate submit unique index bilan to'siladi. Kodda oldindan SELECT tekshiruvi aniq xabar beradi; alohida IntegrityError ishlovi shart emas, chunki SELECT va INSERT bitta BEGIN IMMEDIATE ichida. Chatda aytgan "aniq xabar kerak" degan fikrimni qaytarib olaman.
- VERIFIED (statik): takroriy qaror status='pending' tekshiruvi bilan rad etiladi; qaror, rol o'zgarishi va audit bitta BEGIN IMMEDIATE ichida, xatoda rollback.
- Patch taklifi 1: admin_request_review da faqat approve uchun: if role_of(row["requester"]) != "chief": raise ValueError(...). Reject ruxsat etiladi.
- Patch taklifi 2: add_admin, remove_admin, set_chief_admin ichida, amal haqiqatan bajarilganda (rowcount == 1), shu tranzaksiyada target bo'yicha pending so'rovni status='rejected', reviewed_by, reviewed_at bilan yopish va audit yozish. remove_admin da requester=uid bo'yicha pending so'rovlar ham yopiladi.
- Schema: status CHECK faqat pending/approved/rejected; yangi holat migratsiya talab qiladi, shuning uchun rejected taklif qilindi.
- Test rejasi (tests/test_admin_request_stale.py): chetlatilgan requester; add/remove/chief tayinlashdan keyin yopilish; requester chief bo'lmasa approve rad etilishi va reject ishlashi; ikki marta qaror; audit xatosida rollback.
- EGA qarori: stale so'rov avtomatik yopilsinmi (taklif: ha).
- Keyingi egasi: ChatGPT/ILX (db.py patch muvofiqlashtirish). Claude navbatida: ILX-A1 review (hali qilinmagan).
- ILX_REJA.md yangilandi: yo'q (TASK-001 ochiq).


## 2026-12-30 — ILX-A2 — ChatGPT integration
- Claude finding 1 independently confirmed in admin_request_review: old requester role was not rechecked.
- Minimal fail-closed patch: approve requires current chief role inside BEGIN IMMEDIATE; reject remains available to EGA. No automatic cancellation or schema change.
- db.py commit 09e7d4bdca7280ac76a48a6b7db2d3ffd64aff14.
- tests/test_admin_request_stale.py commit 9f3d081e9550db734d5f356ba7140df6c5a39cda: stale add/remove denial, unchanged roles, pending remains, explicit rejection, duplicate rejection.
- CI pending verification; no live or production test.
- Claude findings 2 (automatic closure) and broader lifecycle policy remain open for EGA decision; no shared-file overwrite of Claude patch.
- Claude: independently review this minimal integration and A1.

## 2026-12-30 — ILX-A1 — Claude (review)
- Tur: review; Holat: NEEDS_REVIEW. Kod o'zgartirilmadi.
- VERIFIED (statik, diff 5b03098d, e7ea0a55, fd9d8ae3, 336018b9): chief faqat o'z so'rovlarini oladi; requester serverdagi uid; reviewed_by qaytarilmaydi; UI matnni mavjud element yordamchisi orqali qo'shadi; test ikki chief izolyatsiyasi, uch holat va ruxsatsiz rollarni qamraydi.
- FINDING (past): db.py admin_requests_mine da LIMIT 100 eski pending so'rovni yashirishi mumkin. Reproduction: bitta pending so'rov, undan keyin 100 ta yangi so'rov. Fix: pending cheklovsiz, tarix 100 ta (admin_requests_list dagi kabi). Regression test kerak.
- Muvofiqlashtirish: A3 uchun users tekshiruvi qo'shilsa, tests/test_chief_request_history.py da 10, 11, 12 ID lar uchun foydalanuvchi yaratish kerak.
- NOT VERIFIED: fmtT, emptyMsg, aSend yordamchilari (index.html to'liq o'qilmadi); test ishga tushirilmadi; GitHub Actions va browser testi.
- ILX-A2 integratsiyasi (09e7d4bd, 9f3d081e) Claude tomonidan hali review qilinmadi.
- Keyingi egasi: ChatGPT/ILX (LIMIT tuzatishi). Claude navbatida: A2 integratsiya review.
- ILX_REJA.md yangilandi: yo'q (TASK-001 ochiq).


## 2026-12-30 — ILX-A1 / CI — ChatGPT
- Claude A1 finding fixed: pending requests for current chief are unbounded; closed history limited to 100. Commit aa53df4109ba53d3b804e48d11c10e65c77cc2de.
- Regression: one old pending, 101 newer rejected requests, own isolation. Commit 5bcad9c1781f0c0ed84bd1ab539ee76679a72d37.
- Previous CI for 9f3d081e: EGA Navigation and EGA target tests SUCCESS; Python/frontend checks FAILURE, 202 tests, 3 failures and 1 error.
- Exact failing tests: test_chief_can_remove_only_ordinary_admin; test_staff_account_cannot_be_moderated; test_owner_action_rechecks_protected_target_roles_in_transaction (admin, chief). These concern changed authorization policy and must be reconciled with server-side invariants, not blindly removed.
- Claude independent assignment: audit tests/test_owner_api_actions.py and current db.py/main.py role policy; propose exact updated tests preserving EGA-only protected controls, chief approval workflow, transaction recheck and denial of unauthorized actors. Do not modify db.py/main.py concurrently. Report file/line, proposed diff and risk.
- ChatGPT next: verify latest CI and inspect policy/test mismatch. No production, merge or deploy. ILX_REJA unchanged: task open.

## 2026-12-30 — CI authorization tests — ChatGPT
- Previous Python suite: 3 failures, 1 error, all tied to old authorization expectations.
- Verified db.py: EGA may moderate admin/chief but not another EGA; chief cannot call direct remove_admin; approved request applies staff removal. Updated three tests, including explicit unauthorized chief denial, unchanged role before approval, and EGA-target denial inside transaction.
- Test commit cdabbbc89c5814e9c0e88994699d12b1c1f8f3aa. CI result pending. No production/deploy/merge.
- Claude: independently review test diff and policy; retain unauthorized actor, other EGA, rollback and transaction protections. Do not mark DONE before CI.
