/* Bottle Lucky Bot: qo'shimcha frontend (index.html ga tegmasdan).
   Server bu faylni sahifa oxiriga avtomatik qo'shadi (main.py: index()). */
(function () {
  "use strict";

  // index.html dagi kerakli funksiyalar bo'lmasa, hech narsa qilmaymiz (o'yin buzilmasin)
  if (typeof $ !== "function" || typeof renderTop !== "function" || typeof requestTop !== "function" ||
      typeof mkAvatar !== "function" || typeof titleOf !== "function" || typeof fmt !== "function") return;

  /* ===== Yangi reyting oynasi: o'pich / sovg'a / XP (yuraklar faqat balans) ===== */
  var KINDS = [
    { k: "kisses", label: "💋 O'pich", icon: "💋", empty: "Hali hech kim o'pich olmagan" },
    { k: "gifts", label: "🎁 Sovg'a", icon: "🎁", empty: "Hali hech kim sovg'a olmagan" },
    { k: "xp", label: "⭐ XP", icon: "⭐", empty: "Hozircha reyting bo'sh" }
  ];
  var cur = "kisses", lastReq = 0, timer = 0, waiting = false, retried = false, lastK = null;

  // server javobidagi "k" (qaysi reyting) ni aniq bilish uchun: index.html dagi JSON.parse natijasini kuzatamiz
  var origParse = JSON.parse;
  JSON.parse = function (text, reviver) {
    var v = origParse.call(JSON, text, reviver);
    try { if (v && typeof v === "object" && v.t === "top") lastK = typeof v.k === "string" ? v.k : null; } catch (e) {}
    return v;
  };

  function kindDef(k) {
    for (var i = 0; i < KINDS.length; i++) if (KINDS[i].k === k) return KINDS[i];
    return KINDS[0];
  }

  var bar = document.createElement("div");
  bar.id = "lbtabs";
  KINDS.forEach(function (d) {
    var b = document.createElement("button");
    b.type = "button";
    b.textContent = d.label;
    b.setAttribute("data-k", d.k);
    b.onclick = function () { select(d.k); };
    bar.appendChild(b);
  });
  var mine = $("lbmine");
  if (!mine || !mine.parentNode) return;
  mine.parentNode.insertBefore(bar, mine);

  function paint() {
    for (var i = 0; i < bar.children.length; i++) {
      bar.children[i].classList.toggle("on", bar.children[i].getAttribute("data-k") === cur);
    }
  }

  function loading() {
    $("lbmine").textContent = "Yuklanmoqda...";
    $("lbl").textContent = "";
  }

  function select(k) {
    cur = k;
    retried = false;
    paint();
    loading();
    request();
  }

  function request() {
    clearTimeout(timer);
    if (demo) { renderDemo(); return; }
    if (!(ws && ws.readyState === 1)) return;
    var wait = lastReq + 1300 - Date.now(); // server 1 soniyadan tez so'rovlarni tashlab yuboradi
    if (wait > 0) { timer = setTimeout(request, wait); return; }
    lastReq = Date.now();
    waiting = true;
    ws.send(JSON.stringify({ t: "top", k: cur }));
    setTimeout(function () {  // javob kelmasa, bir marta qayta so'raymiz
      if (waiting && !retried && $("lb").classList.contains("on")) { retried = true; waiting = false; request(); }
    }, 3000);
  }

  function render(d, users, rank) {
    $("lbmine").textContent = rank > 0 ? "Sizning o'rningiz: #" + rank : "Siz hali bu reytingda emassiz";
    var box = $("lbl");
    box.textContent = "";
    if (!users.length) {
      var e = document.createElement("div");
      e.className = "empty";
      e.textContent = d.empty;
      box.appendChild(e);
      return;
    }
    users.forEach(function (u, i) {
      var row = document.createElement("div");
      row.className = "lr" + (u.id === me ? " me" : "");
      var rk = document.createElement("div");
      rk.className = "rk";
      rk.textContent = i < 3 ? ["🥇", "🥈", "🥉"][i] : String(i + 1);
      var nn = document.createElement("div");
      nn.className = "nn";
      var b = document.createElement("b");
      b.textContent = u.name;
      var sm = document.createElement("small");
      sm.textContent = u.league ? u.league.icon + " " + u.league.name + " · ⭐ " + u.level
                                : "⭐ " + u.level + " · " + titleOf(u.level);
      nn.append(b, sm);
      var sc = document.createElement("div");
      sc.className = "hh";
      sc.textContent = d.icon + " " + fmt(u.score);
      row.append(rk, mkAvatar(u), nn, sc);
      box.appendChild(row);
    });
  }

  function renderDemo() {
    var arr = [];
    if (cur === "xp") {
      arr = players.slice().sort(function (a, b) { return (b.xp || 0) - (a.xp || 0); })
        .map(function (p) { return { id: p.id, name: p.name, photo: "", level: p.level || 1, score: p.xp || 0 }; });
    }
    var idx = -1;
    for (var i = 0; i < arr.length; i++) if (arr[i].id === me) idx = i;
    render(kindDef(cur), arr, idx + 1);
  }

  // index.html shu nomdagi funksiyalarni global chaqiradi, shuning uchun almashtirish yetarli
  window.requestTop = function () { paint(); request(); };
  window.renderTop = function (users, rank) {
    waiting = false;
    if (lastK !== cur) return; // boshqa tabning (eskirgan) javobi
    render(kindDef(cur), users || [], rank | 0);
  };

  /* ===== Profil: liga, o'pichlar, sovg'alar va XP bo'yicha o'rin ===== */
  function extendProfile(d) {
    var box = $("profbody");
    var grid = box && box.querySelector(".pg");
    if (!grid || !grid.parentNode) return;
    if (typeof d.xp_rank === "number") { // "Reyting o'rni" endi yuraklar bo'yicha emas, XP bo'yicha
      var cells = grid.querySelectorAll(".pc");
      for (var i = 0; i < cells.length; i++) {
        var sp = cells[i].querySelector("span"), bb = cells[i].querySelector("b");
        if (sp && bb && sp.textContent === "Reyting o'rni") {
          bb.textContent = "🏆 #" + (d.xp_rank || "-");
          sp.textContent = "XP bo'yicha o'rin";
        }
      }
    }
    var lgv = d.league;
    if (lgv && typeof lgv === "object") { // liga kartasi
      var card = document.createElement("div");
      card.style.cssText = "padding:10px 12px;margin-bottom:10px;border-radius:14px;background:#fff1d6;font-weight:700;font-size:14px;";
      var txt = lgv.icon + " " + lgv.name + " ligasi";
      txt += typeof lgv.next === "number"
        ? " · keyingi: " + lgv.next_name + " (yana " + Math.max(0, lgv.next - (d.xp || 0)) + " XP)"
        : " · eng yuqori liga";
      card.textContent = txt;
      grid.parentNode.insertBefore(card, grid);
    }
    var g2 = document.createElement("div");
    g2.className = "pg";
    g2.style.gridTemplateColumns = "repeat(3, 1fr)";
    g2.style.marginTop = "10px";
    [["💋", d.kisses || 0, "O'pichlar"], ["🎁", d.gifts_in || 0, "Olingan sovg'a"], ["🎀", d.gifts_out || 0, "Yuborilgan sovg'a"]]
      .forEach(function (c) {
        var cell = document.createElement("div");
        cell.className = "pc";
        var v = document.createElement("b");
        v.textContent = c[0] + " " + fmt(c[1]);
        var l = document.createElement("span");
        l.textContent = c[2];
        cell.append(v, l);
        g2.appendChild(cell);
      });
    grid.parentNode.insertBefore(g2, grid.nextSibling);
  }

  if (typeof renderProfile === "function") {
    var origProfile = renderProfile;
    window.renderProfile = function (d) {
      origProfile(d);
      try { extendProfile(d || {}); } catch (e) {}
    };
  }
  paint();
})();

/* ===== Liga menyusi: ⚔️ Duel (bottle challenge) ===== */
(function () {
  "use strict";

  if (typeof $ !== "function" || typeof mkAvatar !== "function" || typeof fmt !== "function") return;

  var STAKES = [5, 10, 20, 50], FEE = 10; // FEE serverdagi komissiya bilan bir xil (faqat ko'rsatish uchun)
  var stake = 10, waiting = 0, status = "", sig = "", listTimer = 0, invTimer = 0, closeTimer = 0, cur = null;

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function btn(cls, text, fn) {
    var b = el("button", cls, text);
    b.type = "button";
    if (fn) b.onclick = fn;
    return b;
  }
  function send(o) { if (typeof ws !== "undefined" && ws && ws.readyState === 1) ws.send(JSON.stringify(o)); }
  function overlay(id) { var o = el("div", "ov mid duelov"); o.id = id; document.body.appendChild(o); return o; }
  function findP(id) { for (var i = 0; i < players.length; i++) if (players[i].id === id) return players[i]; return null; }
  function myHearts() { var p = findP(me); return p ? (p.hearts || 0) : 0; }
  function prize(s) { return Math.floor(s * 2 * (100 - FEE) / 100); }

  /* --- Liga oynasi (⚔️ Duel / 🏆 Turnir) --- */
  var panel = overlay("duelpanel"), card = el("div", "mcard duelcard");
  var heartsLine = el("div", "dhearts"), chips = el("div", "dchips"), listBox = el("div", "dlist"), stat = el("div", "dstat");
  var duelView = el("div", "dview"), tourView = el("div", "dview"), seasonView = el("div", "dview");
  var tourBox = el("div", "tbox"), seasonBox = el("div", "tbox");
  var tabs = el("div", "dtabs");
  var tabDuel = btn("on", "⚔️ Duel", function () { showTab("duel"); });
  var tabTour = btn("", "🏆 Turnir", function () { showTab("tour"); });
  var tabSeason = btn("", "🌟 Mavsum", function () { showTab("season"); });
  tabs.append(tabDuel, tabTour, tabSeason);
  var STAKE_BTNS = STAKES.map(function (s) {
    var b = btn("", s + " ❤", function () { stake = s; paintChips(); renderList(true); });
    chips.appendChild(b);
    return b;
  });
  duelView.append(heartsLine, chips,
    el("div", "dnote", "G'olib bankning " + (100 - FEE) + "% ini oladi. Chaqiruv 30 soniya amal qiladi."), listBox, stat);
  tourView.appendChild(tourBox);
  tourView.style.display = "none";
  seasonView.appendChild(seasonBox);
  seasonView.style.display = "none";
  card.append(btn("mx", "✕", closePanel), el("div", "mt", "🏅 Liga"), tabs, duelView, tourView, seasonView);
  panel.appendChild(card);
  panel.onclick = function (e) { if (e.target === panel) closePanel(); };

  function paintChips() {
    for (var i = 0; i < STAKE_BTNS.length; i++) STAKE_BTNS[i].classList.toggle("on", STAKES[i] === stake);
  }

  function renderList(force) {
    var others = players.filter(function (p) { return p.id !== me; });
    var s = [stake, waiting, status, demo, myHearts()].concat(others.map(function (p) { return p.id + ":" + p.name + ":" + (p.level || 1); })).join("|");
    if (!force && s === sig) return; // o'zgarmagan bo'lsa qayta chizmaymiz (bosish yo'qolmasligi uchun)
    sig = s;
    heartsLine.textContent = "Sizda: ❤ " + fmt(myHearts());
    stat.textContent = status;
    listBox.textContent = "";
    if (demo) { listBox.appendChild(el("div", "dempty", "Duel faqat onlayn rejimda ishlaydi")); return; }
    if (!others.length) { listBox.appendChild(el("div", "dempty", "Stolda boshqa o'yinchi yo'q")); return; }
    others.forEach(function (p) {
      var row = el("div", "drow"), nn = el("div", "dnn");
      nn.append(el("b", null, p.name), el("small", null, "⭐ " + (p.level || 1)));
      var go = btn("dgo", "⚔️", function () { send({ t: "duel_challenge", to: p.id, stake: stake }); });
      go.disabled = !!waiting || myHearts() < stake;
      row.append(mkAvatar(p, 36), nn, go);
      listBox.appendChild(row);
    });
    if (waiting) listBox.appendChild(btn("dcancel", "Chaqiruvni bekor qilish", function () { send({ t: "duel_decline", id: waiting }); }));
  }

  function openPanel() {
    paintChips();
    panel.classList.add("on");
    showTab(curTab);
    clearInterval(listTimer);
    listTimer = setInterval(function () { if (curTab === "duel") renderList(false); }, 1200);
  }
  function closePanel() { panel.classList.remove("on"); clearInterval(listTimer); clearInterval(tourTimer); }

  /* --- 🏆 Turnir --- */
  var curTab = "duel", tourInfo = null, tourAt = 0, tourTimer = 0, tourTick = 0, lastTourSend = 0, tourLeftEl = null, tourStat = "";
  var seasonInfo = null, seasonAt = 0;
  function tourSend(kind) {
    var wait = lastTourSend + 1200 - Date.now(); // server 1 soniyadan tez so'rovlarni tashlab yuboradi
    if (wait > 0) { setTimeout(function () { tourSend(kind); }, wait); return; }
    lastTourSend = Date.now();
    send({ t: kind });
  }
  function leftText(sec) {
    var d = Math.floor(sec / 86400), h = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60);
    return d > 0 ? d + " kun " + h + " soat" : h > 0 ? h + " soat " + m + " daq" : m + " daq";
  }
  function leftNow() { return tourInfo ? Math.max(0, tourInfo.left - Math.floor((Date.now() - tourAt) / 1000)) : 0; }
  function showTab(name) {
    curTab = name;
    tabDuel.classList.toggle("on", name === "duel");
    tabTour.classList.toggle("on", name === "tour");
    tabSeason.classList.toggle("on", name === "season");
    duelView.style.display = name === "duel" ? "" : "none";
    tourView.style.display = name === "tour" ? "" : "none";
    seasonView.style.display = name === "season" ? "" : "none";
    clearInterval(tourTimer);
    if (name === "duel") { renderList(true); return; }
    if (name === "season") {
      seasonBox.textContent = "";
      seasonBox.appendChild(el("div", "dempty", "Mavsum ma'lumotlari yuklanmoqda..."));
      send({ t: "season_info" });
      return;
    }
    tourBox.textContent = "";
    tourBox.appendChild(el("div", "dempty", "Yuklanmoqda..."));
    tourSend("tour_info");
    tourTick = 0;
    tourTimer = setInterval(function () {
      tourTick += 1;
      if (tourLeftEl) tourLeftEl.textContent = leftText(leftNow());
      if (tourTick % 30 === 0) tourSend("tour_info"); // 30 soniyada bir yangilab turamiz
    }, 1000);
  }
  function renderSeason() {
    var m = seasonInfo;
    seasonBox.textContent = "";
    if (!m) { seasonBox.appendChild(el("div", "dempty", "Mavsum ma'lumotlari hozircha yo'q")); return; }
    var grid = el("div", "pg tgrid");
    function cell(label, value) {
      var c = el("div", "pc");
      c.append(el("b", null, value), el("span", null, label));
      grid.appendChild(c);
    }
    cell("Mavsum", m.season_id);
    cell("Tugashiga", leftText(Math.max(0, m.ends_at - Math.floor(Date.now() / 1000))));
    cell("Mavsumiy XP", fmt(m.my_xp));
    cell("O'rningiz", m.my_rank ? "#" + m.my_rank : "Hali yo'q");
    seasonBox.appendChild(grid);
    seasonBox.appendChild(el("div", "dnote",
      m.league.icon + " " + m.league.name + " ligasi · Sovrinlar: 1-o'rin +❤ 100, 2-o'rin +❤ 60, 3-o'rin +❤ 30"));
    seasonBox.appendChild(el("div", "dh", "Mavsum reytingi"));
    if (!m.top.length) seasonBox.appendChild(el("div", "dempty", "Hali mavsumiy XP yig'ilmagan"));
    m.top.forEach(function (r) {
      var row = el("div", "drow" + (r.id === me ? " me" : ""));
      var nn = el("div", "dnn");
      nn.append(el("b", null, (r.rank <= 3 ? ["🥇", "🥈", "🥉"][r.rank - 1] : r.rank + ".") + " " + r.name),
        el("small", null, r.league.icon + " " + r.league.name));
      row.append(nn, el("div", "dsc", fmt(r.xp) + " XP"));
      seasonBox.appendChild(row);
    });
    if (m.history && m.history.length) {
      seasonBox.appendChild(el("div", "dh", "Oldingi mavsum natijalaringiz"));
      m.history.forEach(function (h) {
        seasonBox.appendChild(el("div", "drow",
          "🏅 " + h.season_id + " · #" + h.rank + " · " + fmt(h.xp) + " XP · +❤ " + h.reward));
      });
    }
  }

  function renderTour() {
    var m = tourInfo;
    tourBox.textContent = "";
    if (!m) return;
    var grid = el("div", "pg tgrid");
    tourLeftEl = el("b", null, leftText(leftNow()));
    function cell(label, valueNode) { var c = el("div", "pc"); c.append(valueNode, el("span", null, label)); grid.appendChild(c); }
    cell("Tugashiga", tourLeftEl);
    cell("Sovrin fondi", el("b", null, "❤ " + fmt(m.prize_pool)));
    cell("Qatnashchilar", el("b", null, "👥 " + m.players + " (kamida " + m.min_players + ")"));
    cell("Kirish to'lovi", el("b", null, "❤ " + m.fee));
    tourBox.appendChild(grid);

    var me1 = el("div", "tme");
    if (m.joined) {
      me1.textContent = "Siz qatnashyapsiz · o'rningiz: #" + (m.my_rank || "-") + " · ball: " + m.my_score;
    } else if (m.can_join) {
      var enough = myHearts() >= m.fee;
      var j = btn("tjoin", enough ? "Qatnashish (❤ " + m.fee + ")" : "Yurak yetarli emas", function () { tourSend("tour_join"); });
      j.disabled = !enough;
      me1.appendChild(j);
    } else {
      me1.textContent = "Ro'yxatdan o'tish yopilgan (hafta oxiriga 12 soatdan kam qoldi)";
    }
    tourBox.appendChild(me1);
    if (tourStat) tourBox.appendChild(el("div", "dstat", tourStat));

    tourBox.appendChild(el("div", "dnote", "Ball: turnir qatnashchisiga duelda g'alaba (bir raqibga kuniga 1 ball). Top-3: 50/30/20%. 3 tadan kam qatnashchi bo'lsa, to'lov qaytariladi."));
    tourBox.appendChild(el("div", "dh", "Turnir jadvali"));
    if (!m.top.length) tourBox.appendChild(el("div", "dempty", "Hali qatnashchi yo'q"));
    m.top.forEach(function (r, i) {
      var row = el("div", "drow" + (r.id === me ? " me" : ""));
      var nn = el("div", "dnn");
      nn.appendChild(el("b", null, (i < 3 ? ["🥇", "🥈", "🥉"][i] : String(i + 1) + ".") + " " + r.name));
      row.append(nn, el("div", "dsc", r.score + " ball"));
      tourBox.appendChild(row);
    });
    if (m.last && m.last.length) {
      tourBox.appendChild(el("div", "dh", "Oxirgi turnir g'oliblari"));
      m.last.forEach(function (r, i) {
        var row = el("div", "drow");
        var nn = el("div", "dnn");
        nn.appendChild(el("b", null, ["🥇", "🥈", "🥉"][i] + " " + r.name));
        row.append(nn, el("div", "dsc", "+❤ " + r.prize));
        tourBox.appendChild(row);
      });
    }
  }
  var toast = el("div", "dtoast"), toastTimer = 0;
  toast.id = "dtoast";
  document.body.appendChild(toast);
  function say(text) {
    toast.textContent = text;
    toast.classList.add("on");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.classList.remove("on"); }, 6000);
  }

  /* --- kiruvchi chaqiruv --- */
  var inv = overlay("duelinv");
  function hideInvite() { inv.classList.remove("on"); inv.textContent = ""; clearInterval(invTimer); }
  function showInvite(m) {
    hideInvite();
    var c = el("div", "mcard duelcard dcenter"), left = m.ttl | 0, note = el("div", "dstat", left + " soniya");
    var yes = btn("dyes", "✅ Qabul qilish", function () { send({ t: "duel_accept", id: m.id }); });
    var no = btn("dno", "❌ Rad etish", function () { send({ t: "duel_decline", id: m.id }); hideInvite(); });
    c.append(el("div", "dbig", "⚔️"), el("div", "mt", "Duelga chaqiruv!"),
      el("div", "dtxt", m.name + " sizni duelga chaqirdi"),
      el("div", "dstake", "Tikish: ❤ " + m.stake + " · g'olib ❤ " + prize(m.stake) + " oladi"), note, el("div", "dbtns"));
    c.lastChild.append(yes, no);
    inv.appendChild(c);
    inv.classList.add("on");
    inv.setAttribute("data-id", String(m.id));
    invTimer = setInterval(function () {
      left -= 1;
      note.textContent = left > 0 ? left + " soniya" : "Vaqt tugadi";
      if (left <= -2) hideInvite();
    }, 1000);
  }

  /* --- duel maydoni (barcha stol ko'radi) --- */
  var ar = overlay("duelarena"), arRes = null, arSides = {}, arBottle = null;
  ar.onclick = function () { if (closeTimer) hideArena(); };
  function hideArena() { clearTimeout(closeTimer); closeTimer = 0; ar.classList.remove("on"); ar.textContent = ""; }
  function side(id, name) {
    var d = el("div", "dside"), p = findP(id) || { id: id, name: name || "?", photo: "" };
    d.append(mkAvatar(p, 64), el("b", null, name || p.name || "?"));
    arSides[id] = d;
    return d;
  }
  function showArena(m) {
    hideArena();
    cur = { a: m.a, b: m.b, an: m.an, bn: m.bn, stake: m.stake };
    arSides = {};
    var c = el("div", "mcard duelcard dcenter"), row = el("div", "darena");
    arBottle = el("div", "dbottle", "🍾");
    row.append(side(m.a, m.an), arBottle, side(m.b, m.bn));
    arRes = el("div", "dres", "Shisha aylanmoqda...");
    c.append(el("div", "mt", "⚔️ Duel"), row, el("div", "dstake", "Tikish: ❤ " + m.stake + " + ❤ " + m.stake), arRes);
    ar.appendChild(c);
    ar.classList.add("on");
  }
  function showResult(m) {
    if (!ar.classList.contains("on") || !cur || cur.a + cur.b !== m.winner + m.loser) {
      var pw = findP(m.winner), pl = findP(m.loser);
      showArena({ a: m.winner, b: m.loser, an: pw ? pw.name : "?", bn: pl ? pl.name : "?", stake: m.stake });
    }
    if (arBottle) arBottle.classList.add("stop");
    if (arSides[m.winner]) arSides[m.winner].classList.add("win");
    var wname = (cur && (m.winner === cur.a ? cur.an : cur.bn)) || "?";
    if (arRes) {
      arRes.textContent = m.winner === me ? "🎉 Siz yutdingiz! +❤ " + m.payout
        : m.loser === me ? "😔 Yutqazdingiz: −❤ " + m.stake
        : "🏆 " + wname + " yutdi (+❤ " + m.payout + ")";
    }
    clearTimeout(closeTimer);
    closeTimer = setTimeout(hideArena, 4500);
  }

  /* --- server xabarlari --- */
  var END = {
    declined: "Rad etildi. Tikish qaytarildi.", expired: "Javob kelmadi. Tikish qaytarildi.",
    left: "O'yinchi stoldan chiqdi. Tikish qaytarildi.", cancelled: "Bekor qilindi. Tikish qaytarildi."
  };
  function onMsg(m) {
    if (m.t === "season_info") { seasonInfo = m; seasonAt = Date.now(); if (curTab === "season" && panel.classList.contains("on")) renderSeason(); return; }
    if (m.t === "tour_info") { tourInfo = m; tourAt = Date.now(); tourStat = ""; if (curTab === "tour" && panel.classList.contains("on")) renderTour(); return; }
    if (m.t === "tour_err") { tourStat = String(m.msg || "Xatolik"); if (curTab === "tour" && panel.classList.contains("on")) renderTour(); return; }
    if (m.t === "tour_prize") { say("🏆 Turnirda " + m.rank + "-o'rin! Sovrin: +❤ " + m.prize); return; }
    if (m.t === "tour_refund") { say("Turnir bekor qilindi: kirish to'lovi qaytarildi (+❤ " + m.fee + ")"); return; }
    if (m.t === "duel_sent") { waiting = m.id; status = "⏳ " + m.name + " javobi kutilmoqda..."; }
    else if (m.t === "duel_invite") { showInvite(m); return; }
    else if (m.t === "duel_start") {
      waiting = 0; status = ""; hideInvite(); closePanel(); showArena(m); return;
    }
    else if (m.t === "duel_result") { showResult(m); return; }
    else if (m.t === "duel_end") {
      if (m.id === waiting) waiting = 0;
      if (inv.getAttribute("data-id") === String(m.id)) hideInvite();
      status = END[m.reason] || "Duel tugadi.";
    }
    else if (m.t === "duel_err") { status = String(m.msg || "Xatolik"); }
    else return;
    renderList(true);
  }

  var prevParse = JSON.parse;
  JSON.parse = function (text, reviver) {
    var v = prevParse.call(JSON, text, reviver);
    try { if (v && typeof v === "object" && typeof v.t === "string" && (v.t.indexOf("duel_") === 0 || v.t.indexOf("tour_") === 0 || v.t === "season_info")) onMsg(v); } catch (e) {}
    return v;
  };

  /* --- menyudagi "Liga" bandini yoqamiz (menyu index.html da oldindan chizilgan) --- */
  var items = document.querySelectorAll("#mgrid .mt2");
  for (var i = 0; i < items.length; i++) {
    var lab = items[i].children[1];
    if (lab && lab.textContent === "Liga") {
      var b = items[i], sm = b.querySelector("small");
      b.classList.remove("soon");
      if (sm) sm.remove();
      b.onclick = function () { $("menu").classList.remove("on"); openPanel(); };
    }
  }
})();

/* ===== Klan menyusi: 🏰 yaratish, qo'shilish, a'zolar, klanlar reytingi ===== */
(function () {
  "use strict";

  if (typeof $ !== "function" || typeof fmt !== "function") return;

  var info = null, list = null, tab = "my", status = "", icon = "🏰", confirmKey = "", confirmTimer = 0;
  var queue = [], qTimer = 0, lastSend = 0;

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function btn(cls, text, fn) {
    var b = el("button", cls, text);
    b.type = "button";
    if (fn) b.onclick = fn;
    return b;
  }
  function findP(id) { for (var i = 0; i < players.length; i++) if (players[i].id === id) return players[i]; return null; }
  function myHearts() { var p = findP(me); return p ? (p.hearts || 0) : 0; }
  function say(text) {
    var t = document.getElementById("dtoast");
    if (!t) return;
    t.textContent = text;
    t.classList.add("on");
    setTimeout(function () { t.classList.remove("on"); }, 5000);
  }

  // server 1 soniyadan tez so'rovlarni tashlab yuboradi: so'rovlar navbat bilan, oralig'i 1.2 soniya
  function cq(msg) { queue.push(msg); pump(); }
  function pump() {
    if (qTimer || !queue.length) return;
    qTimer = setTimeout(function () {
      qTimer = 0;
      lastSend = Date.now();
      var m = queue.shift();
      if (typeof ws !== "undefined" && ws && ws.readyState === 1) ws.send(JSON.stringify(m));
      pump();
    }, Math.max(0, lastSend + 1200 - Date.now()));
  }

  /* --- oyna --- */
  var panel = el("div", "ov mid duelov"), card = el("div", "mcard duelcard"), body = el("div", "cbody"), stat = el("div", "dstat");
  panel.id = "clanpanel";
  document.body.appendChild(panel);
  var tabs = el("div", "dtabs");
  var tabMy = btn("on", "🏰 Klan", function () { showTab("my"); });
  var tabTop = btn("", "🏆 Reyting", function () { showTab("top"); });
  tabs.append(tabMy, tabTop);
  card.append(btn("mx", "✕", close), el("div", "mt", "🏰 Klan"), tabs, body, stat);
  panel.appendChild(card);
  panel.onclick = function (e) { if (e.target === panel) close(); };

  var nameInput = el("input", "cinput"), searchInput = el("input", "cinput");
  nameInput.maxLength = 16; nameInput.placeholder = "Klan nomi (3-16 belgi)"; nameInput.setAttribute("autocomplete", "off");
  searchInput.maxLength = 16; searchInput.placeholder = "Klan nomi bo'yicha qidirish"; searchInput.setAttribute("autocomplete", "off");

  function open() {
    panel.classList.add("on");
    showTab("my");
  }
  function close() { panel.classList.remove("on"); confirmKey = ""; }

  function showTab(name) {
    tab = name;
    tabMy.classList.toggle("on", name === "my");
    tabTop.classList.toggle("on", name === "top");
    status = "";
    confirmKey = "";
    if (name === "my") cq({ t: "clan_info" }); else { list = null; cq({ t: "clan_find", q: "" }); }
    render();
  }

  // ikki bosqichli tasdiqlash (chiqish / chiqarish): birinchi bosishda "Aniqmi?", ikkinchisida bajariladi
  function confirmed(key, fn) {
    if (confirmKey === key) { confirmKey = ""; fn(); return; }
    confirmKey = key;
    clearTimeout(confirmTimer);
    confirmTimer = setTimeout(function () { confirmKey = ""; render(); }, 4000);
    render();
  }

  function render() {
    stat.textContent = status;
    body.textContent = "";
    if (tab === "my") renderMy(); else renderTop();
  }

  function renderMy() {
    if (!info) { body.appendChild(el("div", "dempty", "Yuklanmoqda...")); return; }
    var c = info.clan;
    if (!c) {
      if (info.cooldown > 0) body.appendChild(el("div", "dnote", "Boshqa klanga qo'shilish uchun " + Math.ceil(info.cooldown / 3600) + " soat kuting"));
      var cc = el("div", "ccard");
      cc.append(el("div", "dh", "Klan yaratish"), nameInput);
      var row = el("div", "dchips");
      (info.icons || [icon]).forEach(function (ic) {
        row.appendChild(btn(ic === icon ? "on" : "", ic, function () { icon = ic; render(); }));
      });
      cc.appendChild(row);
      var enough = myHearts() >= info.create_cost;
      var mk = btn("tjoin", enough ? "Yaratish (❤ " + info.create_cost + ")" : "Yurak yetarli emas", function () {
        var n = nameInput.value.trim();
        if (n.length < 3) { status = "Klan nomi kamida 3 belgi bo'lsin"; render(); return; }
        status = "";
        cq({ t: "clan_create", name: n, icon: icon });
      });
      mk.disabled = !enough;
      cc.appendChild(mk);
      body.appendChild(cc);
      body.appendChild(el("div", "dnote", "Klanda " + info.max_members + " tagacha o'yinchi bo'ladi. Klan reytingi a'zolar XP yig'indisi bo'yicha. Tayyor klanga \"Reyting\" bo'limidan ham qo'shilishingiz mumkin."));
      return;
    }
    var head = el("div", "chead");
    head.append(el("span", "cicon", c.icon), el("b", null, c.name));
    body.appendChild(head);
    var grid = el("div", "pg tgrid");
    grid.style.gridTemplateColumns = "repeat(3, 1fr)";
    [["Reyting o'rni", "🏆 #" + c.rank], ["Klan XP", "⭐ " + fmt(c.xp)], ["A'zolar", "👥 " + c.count + "/" + info.max_members]].forEach(function (x) {
      var cell = el("div", "pc");
      cell.append(el("b", null, x[1]), el("span", null, x[0]));
      grid.appendChild(cell);
    });
    body.appendChild(grid);
    c.members.forEach(function (m) {
      var r = el("div", "drow" + (m.id === me ? " me" : "")), nn = el("div", "dnn");
      nn.append(el("b", null, (m.leader ? "👑 " : "") + m.name), el("small", null, "⭐ " + m.level + " · " + fmt(m.xp) + " XP"));
      r.appendChild(nn);
      if (c.is_leader && !m.leader) {
        var key = "kick:" + m.id;
        r.appendChild(btn("ckick", confirmKey === key ? "Aniqmi?" : "✖", function () {
          confirmed(key, function () { cq({ t: "clan_kick", id: m.id }); });
        }));
      }
      body.appendChild(r);
    });
    body.appendChild(btn("cdanger", confirmKey === "leave" ? "Aniqmi? Chiqish" : "Klandan chiqish", function () {
      confirmed("leave", function () { cq({ t: "clan_leave" }); });
    }));
  }

  function renderTop() {
    var sr = el("div", "csearch");
    sr.append(searchInput, btn("", "🔍", function () { list = null; render(); cq({ t: "clan_find", q: searchInput.value }); }));
    body.appendChild(sr);
    if (list === null) { body.appendChild(el("div", "dempty", "Yuklanmoqda...")); return; }
    if (!list.length) { body.appendChild(el("div", "dempty", "Klan topilmadi")); return; }
    var canJoin = info && !info.clan && info.cooldown <= 0;
    list.forEach(function (r, i) {
      var row = el("div", "drow"), nn = el("div", "dnn");
      nn.append(el("b", null, (i < 3 ? ["🥇", "🥈", "🥉"][i] + " " : "") + r.icon + " " + r.name),
        el("small", null, "👑 " + r.leader + " · 👥 " + r.members + "/" + (info ? info.max_members : 20) + " · ⭐ " + fmt(r.xp)));
      row.appendChild(nn);
      if (canJoin && !r.full) row.appendChild(btn("dgo", "➕", function () { cq({ t: "clan_join", id: r.id }); }));
      body.appendChild(row);
    });
  }

  /* --- server xabarlari --- */
  function onMsg(m) {
    if (m.t === "clan_info") { info = m; status = ""; confirmKey = ""; if (!m.clan && Array.isArray(m.list)) list = m.list; }
    else if (m.t === "clan_list") { list = Array.isArray(m.list) ? m.list : []; }
    else if (m.t === "clan_err") { status = String(m.msg || "Xatolik"); }
    else if (m.t === "clan_kicked") { say("Siz klandan chiqarildingiz"); cq({ t: "clan_info" }); }
    else return;
    if (panel.classList.contains("on")) render();
  }

  var prevParse = JSON.parse;
  JSON.parse = function (text, reviver) {
    var v = prevParse.call(JSON, text, reviver);
    try { if (v && typeof v === "object" && typeof v.t === "string" && v.t.indexOf("clan_") === 0) onMsg(v); } catch (e) {}
    return v;
  };

  /* --- menyudagi "Klan" bandini yoqamiz --- */
  var items = document.querySelectorAll("#mgrid .mt2");
  for (var i = 0; i < items.length; i++) {
    var lab = items[i].children[1];
    if (lab && lab.textContent === "Klan") {
      var b = items[i], sm = b.querySelector("small");
      b.classList.remove("soon");
      if (sm) sm.remove();
      b.onclick = function () { $("menu").classList.remove("on"); open(); };
    }
  }
})();

/* ===== Missiyalar: 🎯 kunlik va haftalik vazifalar ===== */
(function () {
  "use strict";

  if (typeof $ !== "function" || typeof fmt !== "function") return;

  var info = null, at = 0, tab = "daily", status = "", leftEl = null, tick = 0;
  var queue = [], qTimer = 0, lastSend = 0;

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function btn(cls, text, fn) {
    var b = el("button", cls, text);
    b.type = "button";
    if (fn) b.onclick = fn;
    return b;
  }
  function say(text) {
    var t = document.getElementById("dtoast");
    if (!t) return;
    t.textContent = text;
    t.classList.add("on");
    setTimeout(function () { t.classList.remove("on"); }, 5000);
  }
  function leftText(sec) {
    var d = Math.floor(sec / 86400), h = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60);
    return d > 0 ? d + " kun " + h + " soat" : h > 0 ? h + " soat " + m + " daq" : m + " daq";
  }

  // Server so'rovlarni tez-tez tashlab yubormasligi uchun navbat 0.9 soniya oralig'ida ishlaydi.
  // WebSocket uzilgan bo'lsa, so'rov navbatdan o'chirilmaydi: qayta ulanishni kutadi.
  function cq(msg) {
    if (msg && msg.t === "mission_info" && queue.some(function (x) { return x.t === "mission_info"; })) return;
    if (msg && msg.t === "mission_claim" && queue.some(function (x) { return x.t === "mission_claim" && x.id === msg.id; })) return;
    if (queue.length >= 12) {
      status = "So'rovlar navbati band. Birozdan keyin qayta urinib ko'ring.";
      render();
      return;
    }
    queue.push(msg);
    pump();
  }
  function pump() {
    if (qTimer || !queue.length) return;
    qTimer = setTimeout(function () {
      qTimer = 0;
      if (!(typeof ws !== "undefined" && ws && ws.readyState === 1)) {
        qTimer = setTimeout(function () { qTimer = 0; pump(); }, 1000);
        return;
      }
      var m = queue[0];
      try {
        ws.send(JSON.stringify(m));
        queue.shift();
        lastSend = Date.now();
      } catch (e) {
        qTimer = setTimeout(function () { qTimer = 0; pump(); }, 1000);
        return;
      }
      pump();
    }, Math.max(0, lastSend + 900 - Date.now()));
  }

  /* --- oyna --- */
  var panel = el("div", "ov mid duelov"), card = el("div", "mcard duelcard"), body = el("div", "cbody"), stat = el("div", "dstat");
  panel.id = "missionpanel";
  document.body.appendChild(panel);
  var tabs = el("div", "dtabs");
  var tabD = btn("on", "☀️ Kunlik", function () { showTab("daily"); });
  var tabW = btn("", "📅 Haftalik", function () { showTab("weekly"); });
  tabs.append(tabD, tabW);
  card.append(btn("mx", "✕", close), el("div", "mt", "🎯 Missiyalar"), tabs, body, stat);
  panel.appendChild(card);
  panel.onclick = function (e) { if (e.target === panel) close(); };

  function open() {
    panel.classList.add("on");
    showTab(tab);
    cq({ t: "mission_info" });
    clearInterval(tick);
    tick = setInterval(function () {
      if (!info || !leftEl) return;
      var left = (tab === "daily" ? info.daily_left : info.weekly_left) - Math.floor((Date.now() - at) / 1000);
      leftEl.textContent = "Yangilanishiga: " + leftText(Math.max(0, left));
      if (left === 0) cq({ t: "mission_info" });  // davr tugadi: yangi missiyalarni olamiz
    }, 1000);
  }
  function close() { panel.classList.remove("on"); clearInterval(tick); }

  function showTab(name) {
    tab = name;
    tabD.classList.toggle("on", name === "daily");
    tabW.classList.toggle("on", name === "weekly");
    status = "";
    render();
  }

  function render() {
    stat.textContent = status;
    body.textContent = "";
    leftEl = null;
    if (!info) { body.appendChild(el("div", "dempty", "Yuklanmoqda...")); return; }
    var left = (tab === "daily" ? info.daily_left : info.weekly_left) - Math.floor((Date.now() - at) / 1000);
    leftEl = el("div", "dnote", "Yangilanishiga: " + leftText(Math.max(0, left)));
    body.appendChild(leftEl);
    var got = 0, total = 0;
    info.missions.forEach(function (m) {
      if (m.period !== tab) return;
      total += 1;
      if (m.claimed) got += 1;
      var row = el("div", "mrow" + (m.claimed ? " done" : "")), top = el("div", "mtop");
      top.append(el("b", null, m.title), el("span", "mrew", "+❤ " + m.hearts + " · +" + m.xp + " XP"));
      var bar = el("div", "mbar"), fill = el("div", "mfill");
      fill.style.width = Math.min(100, Math.round(100 * m.progress / m.goal)) + "%";
      bar.appendChild(fill);
      var foot = el("div", "mfoot");
      foot.appendChild(el("small", null, Math.min(m.progress, m.goal) + " / " + m.goal));
      if (m.claimed) {
        foot.appendChild(el("span", "mdone", "✓ Olindi"));
      } else {
        var b = btn("mclaim", "Olish", function () { status = ""; cq({ t: "mission_claim", id: m.id }); });
        b.disabled = !m.done;
        foot.appendChild(b);
      }
      row.append(top, bar, foot);
      body.appendChild(row);
    });
    body.appendChild(el("div", "dnote", "Olingan mukofotlar: " + got + " / " + total));
  }

  /* --- server xabarlari --- */
  function onMsg(m) {
    if (m.t === "mission_info") { info = m; at = Date.now(); status = ""; }
    else if (m.t === "mission_claimed") { say("🎉 Mukofot: +❤ " + m.hearts + ", +" + m.xp + " XP"); return; }
    else if (m.t === "mission_err") { status = String(m.msg || "Xatolik"); }
    else return;
    if (panel.classList.contains("on")) render();
  }

  var prevParse = JSON.parse;
  JSON.parse = function (text, reviver) {
    var v = prevParse.call(JSON, text, reviver);
    try { if (v && typeof v === "object" && typeof v.t === "string" && v.t.indexOf("mission_") === 0) onMsg(v); } catch (e) {}
    return v;
  };

  /* --- menyudagi "Missiyalar" bandini yoqamiz --- */
  var items = document.querySelectorAll("#mgrid .mt2");
  for (var i = 0; i < items.length; i++) {
    var lab = items[i].children[1];
    if (lab && lab.textContent === "Missiyalar") {
      var b2 = items[i], sm = b2.querySelector("small");
      b2.classList.remove("soon");
      if (sm) sm.remove();
      b2.onclick = function () { $("menu").classList.remove("on"); open(); };
    }
  }
})();


/* ===== Profil: sovg'alar tarixi ===== */
(function () {
  "use strict";

  if (typeof $ !== "function" || typeof window.renderProfile !== "function") return;

  var currentDirection = "all";
  var historyBox = null;

  function sendHistory(direction) {
    currentDirection = direction;
    if (historyBox) historyBox.textContent = "Yuklanmoqda...";
    if (typeof demo !== "undefined" && demo) {
      if (historyBox) historyBox.textContent = "Demo rejimida sovg'alar tarixi mavjud emas.";
      return;
    }
    if (typeof ws !== "undefined" && ws && ws.readyState === 1) {
      ws.send(JSON.stringify({ t: "gift_history", direction: direction }));
    } else if (historyBox) {
      historyBox.textContent = "Server bilan aloqa yo'q. Qayta urinib ko'ring.";
    }
  }

  function renderHistory(data) {
    if (!historyBox) return;
    historyBox.textContent = "";

    var tabs = document.createElement("div");
    tabs.style.cssText = "display:flex;gap:6px;flex-wrap:wrap;margin:10px 0;";
    [
      ["all", "Hammasi"],
      ["sent", "Yuborilgan"],
      ["received", "Qabul qilingan"]
    ].forEach(function (item) {
      var b = document.createElement("button");
      b.type = "button";
      b.className = "abtn gray";
      b.textContent = item[1];
      b.style.opacity = item[0] === currentDirection ? "1" : ".65";
      b.onclick = function () { sendHistory(item[0]); };
      tabs.appendChild(b);
    });
    historyBox.appendChild(tabs);

    var items = Array.isArray(data.items) ? data.items : [];
    if (!items.length) {
      var empty = document.createElement("div");
      empty.className = "note";
      empty.textContent = "Hozircha sovg'alar tarixi bo'sh.";
      historyBox.appendChild(empty);
      return;
    }

    items.forEach(function (item) {
      var row = document.createElement("div");
      row.className = "pc";
      row.style.cssText = "display:block;text-align:left;margin:7px 0;padding:10px;";
      var outgoing = Number(item.sender) === Number(me);
      var title = document.createElement("b");
      title.textContent = (outgoing ? "🎀 Yuborildi " : "🎁 Qabul qilindi ") + (item.gift || "🎁");
      var names = document.createElement("div");
      names.style.cssText = "font-size:12px;margin-top:4px;";
      names.textContent = outgoing
        ? "Kimga: " + (item.rname || "?")
        : "Kimdan: " + (item.sname || "?");
      var details = document.createElement("div");
      details.style.cssText = "font-size:12px;margin-top:3px;";
      details.textContent = (outgoing ? "-" : "") + fmt(item.cost || 0) + " ❤️ · qabul qiluvchi +" +
        fmt(item.got || 0) + " ❤️";
      var date = document.createElement("div");
      date.style.cssText = "font-size:11px;opacity:.65;margin-top:3px;";
      date.textContent = item.ts ? new Date(item.ts * 1000).toLocaleString("uz-UZ") : "";
      row.append(title, names, details, date);
      historyBox.appendChild(row);
    });
  }

  window.onGiftHistory = renderHistory;

  var originalRenderProfile = window.renderProfile;
  window.renderProfile = function (data) {
    originalRenderProfile(data);
    var box = $("profbody");
    if (!box) return;

    var button = document.createElement("button");
    button.id = "giftHistoryBtn";
    button.type = "button";
    button.className = "abtn gray";
    button.style.cssText = "width:100%;margin-top:12px;";
    button.textContent = "🎁 Sovg'alar tarixi";
    button.onclick = function () { sendHistory("all"); };

    historyBox = document.createElement("div");
    historyBox.id = "giftHistoryBox";
    historyBox.style.marginTop = "8px";
    box.append(button, historyBox);
  };
})();
