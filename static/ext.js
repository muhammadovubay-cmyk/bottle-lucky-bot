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
