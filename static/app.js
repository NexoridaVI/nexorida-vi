// NEXORIDA VI · interacción ligera. Todo es opcional: sin JavaScript la web se ve y funciona igual.
// Marca que hay JavaScript lo antes posible: el CSS solo pliega el menú móvil si existe esta clase.
document.documentElement.classList.add("js");

document.addEventListener("DOMContentLoaded", function () {
  "use strict";
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || document).querySelectorAll(sel)); };
  var reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // «Actualizado hace X»: hora de los datos de los ports, recalculada con el reloj del visitante.
  function hace(s) {
    if (s < 60) return "hace unos segundos";
    if (s < 3600) return "hace " + Math.floor(s / 60) + " min";
    if (s < 86400) return "hace " + Math.floor(s / 3600) + " h";
    var d = Math.floor(s / 86400);
    return "hace " + d + (d === 1 ? " día" : " días");
  }
  function tick() {
    $$("[data-updated]").forEach(function (el) {
      var t = Date.parse(el.getAttribute("data-updated"));
      var b = el.querySelector("b");
      if (isNaN(t) || !b) return;
      b.textContent = hace(Math.max(0, (Date.now() - t) / 1000));
    });
  }
  tick();
  setInterval(tick, 30000);

  // «Hoy» en Madrid (AAAA-MM-DD), igual que en la web generada y en la API.
  var hoyMadrid = (function () {
    try { return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()); }
    catch (e) { var n = new Date(); return n.getFullYear() + "-" + ("0" + (n.getMonth() + 1)).slice(-2) + "-" + ("0" + n.getDate()).slice(-2); }
  })();
  var civil = function (iso) { var p = String(iso).split("-").map(Number); return p.length === 3 && !p.some(isNaN) ? Date.UTC(p[0], p[1] - 1, p[2]) : NaN; };

  // Contador de días desde el lanzamiento en consolas.
  // Portada: últimas noticias rotando. Se pausa al pasar el ratón o con el foco, y si la pestaña no se ve.
  $$("[data-rotate]").forEach(function (box) {
    var slides = $$(".hr-slide", box), dots = $$(".hr-dot", box);
    if (slides.length < 2) return;
    // Con «reducir movimiento» (Windows lo activa al quitar las animaciones) rota más despacio y solo con fundido.
    var ms = Math.max(3000, parseInt(box.getAttribute("data-rotate"), 10) || 6000) * (reduceMotion ? 1.5 : 1);
    var cur = 0, timer = null, paused = false;
    box.style.setProperty("--hr-ms", ms + "ms");
    var wrap = box.querySelector(".hr-dots");
    if (wrap) wrap.hidden = false;
    function show(n) {
      var prev = slides[cur];
      cur = (n + slides.length) % slides.length;
      slides.forEach(function (s, i) {
        var on = i === cur;
        s.classList.toggle("is-on", on);
        s.classList.toggle("is-out", s === prev && !on);
        if (on) { s.removeAttribute("aria-hidden"); s.removeAttribute("tabindex"); }
        else { s.setAttribute("aria-hidden", "true"); s.setAttribute("tabindex", "-1"); }
      });
      dots.forEach(function (d, i) {
        d.classList.remove("is-on");
        d.classList.toggle("is-done", i < cur);
        if (i === cur) { void d.offsetWidth; d.classList.add("is-on"); d.setAttribute("aria-current", "true"); }
        else d.removeAttribute("aria-current");
      });
    }
    function plan() {
      clearTimeout(timer);
      if (!paused && !document.hidden) timer = setTimeout(function () { show(cur + 1); plan(); }, ms);
    }
    function pausa(p) {
      paused = p; box.classList.toggle("is-paused", p);
      if (!p && dots[cur]) { dots[cur].classList.remove("is-on"); void dots[cur].offsetWidth; dots[cur].classList.add("is-on"); }
      plan();
    }
    dots.forEach(function (d, i) { d.addEventListener("click", function () { show(i); plan(); }); });
    box.addEventListener("mouseenter", function () { pausa(true); });
    box.addEventListener("mouseleave", function () { pausa(false); });
    box.addEventListener("focusin", function () { pausa(true); });
    box.addEventListener("focusout", function (e) { if (!box.contains(e.relatedTarget)) pausa(false); });
    document.addEventListener("visibilitychange", plan);
    show(0);
    plan();
  });

  $$("[data-days-since]").forEach(function (el) {
    var days = Math.round((civil(hoyMadrid) - civil(el.getAttribute("data-days-since"))) / 86400000);
    if (days >= 0) el.textContent = String(days);
  });

  // Radar del PC: «si Rockstar lo anunciara el…». Suma a la fecha elegida lo que tardó cada juego del anuncio a la salida.
  var calc = document.querySelector("[data-calc]");
  var calcIn = calc && calc.querySelector("input[type=date]");
  if (calcIn) {
    var MES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
    var pinta = function () {
      var p = (calcIn.value || "").split("-").map(Number);
      if (p.length !== 3 || p.some(isNaN)) return;
      var fechas = [];
      $$("[data-lead]", calc).forEach(function (li) {
        var f = new Date(Date.UTC(p[0], p[1] - 1, p[2] + Number(li.getAttribute("data-lead"))));
        if (isNaN(f)) return;
        var txt = f.getUTCDate() + " " + MES[f.getUTCMonth()] + " " + f.getUTCFullYear();
        var b = li.querySelector(".calc-date");
        if (b) b.textContent = txt;
        fechas.push(txt);
      });
      // La frase de arriba: del caso más rápido al más lento (la lista ya viene ordenada así).
      var mn = calc.querySelector("[data-out=min]"), mx = calc.querySelector("[data-out=max]");
      if (fechas.length && mn && mx) { mn.textContent = fechas[0]; mx.textContent = fechas[fechas.length - 1]; }
    };
    // Si la web se generó otro día, parte de hoy (en Madrid, como el resto del radar).
    if (calcIn.value < hoyMadrid) { calcIn.value = hoyMadrid; calcIn.min = hoyMadrid; }
    calcIn.addEventListener("input", pinta);
    calcIn.addEventListener("change", pinta);
    pinta();
  }

  // Menú móvil.
  var menuBtn = document.querySelector(".menu-btn");
  var nav = document.getElementById("nav-main");
  if (menuBtn && nav) {
    var setMenu = function (open) {
      nav.classList.toggle("open", open);
      menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
      menuBtn.setAttribute("aria-label", open ? "Cerrar menú" : "Abrir menú");
    };
    menuBtn.addEventListener("click", function () { setMenu(!nav.classList.contains("open")); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && nav.classList.contains("open")) { setMenu(false); menuBtn.focus(); }
    });
    document.addEventListener("click", function (e) {
      if (nav.classList.contains("open") && !nav.contains(e.target) && !menuBtn.contains(e.target)) setMenu(false);
    });
  }

  // Clasificación: filtros (GPU, verificados) y orden por columnas.
  $$(".table-tools[data-for]").forEach(function (tools) {
    var table = document.getElementById(tools.getAttribute("data-for"));
    if (!table) return;
    var tbody = table.tBodies[0];
    var rows = $$("tr", tbody);
    var count = tools.querySelector(".table-count");
    var filter = "all";
    tools.hidden = false;

    function apply() {
      var shown = 0;
      rows.forEach(function (r) {
        var ok = filter === "all" ||
          (filter === "verified" && r.getAttribute("data-verified") === "1") ||
          (filter.indexOf("gpu:") === 0 && (" " + r.getAttribute("data-gpu") + " ").indexOf(" " + filter.slice(4) + " ") >= 0) ||
          (filter.indexOf("os:") === 0 && (" " + (r.getAttribute("data-os") || "") + " ").indexOf(" " + filter.slice(3) + " ") >= 0);
        r.hidden = !ok;
        if (ok) shown++;
      });
      if (count) count.textContent = shown + " de " + rows.length + (table.classList.contains("lab") ? " versiones" : " proyectos");
    }
    $$(".fchip", tools).forEach(function (chip) {
      chip.addEventListener("click", function () {
        filter = chip.getAttribute("data-filter");
        $$(".fchip", tools).forEach(function (c) { c.setAttribute("aria-pressed", c === chip ? "true" : "false"); });
        apply();
      });
    });

    var heads = $$("th[data-sort]", table);
    heads.forEach(function (th) {
      th.tabIndex = 0;
      function sort() {
        var key = th.getAttribute("data-sort");
        var cur = th.getAttribute("aria-sort");
        // Primer clic: puesto ascendente; %, fps: de mayor a menor.
        var dir = cur ? (cur === "ascending" ? "descending" : "ascending") : (key === "rank" ? "ascending" : "descending");
        heads.forEach(function (h) { h.removeAttribute("aria-sort"); });
        th.setAttribute("aria-sort", dir);
        var sign = dir === "ascending" ? 1 : -1;
        rows.slice().sort(function (a, b) {
          var va = parseFloat(a.getAttribute("data-" + key)), vb = parseFloat(b.getAttribute("data-" + key));
          if (key === "fps") {  // sin dato de fps: al final en los dos sentidos
            if (!(va > 0) && vb > 0) return 1;
            if (va > 0 && !(vb > 0)) return -1;
          }
          return sign * (va - vb);
        }).forEach(function (r) { tbody.appendChild(r); });
      }
      th.addEventListener("click", sort);
      th.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sort(); } });
    });
    apply();
  });

  // Noticias: filtro por tema.
  $$(".news-tools").forEach(function (tools) {
    var cards = $$(".news-grid .news-card");
    tools.hidden = false;
    $$(".fchip", tools).forEach(function (chip) {
      chip.addEventListener("click", function () {
        var tag = chip.getAttribute("data-tag");
        $$(".fchip", tools).forEach(function (c) { c.setAttribute("aria-pressed", c === chip ? "true" : "false"); });
        cards.forEach(function (c) { c.hidden = !!tag && c.getAttribute("data-tag") !== tag; });
      });
    });
  });

  // Copiar enlace de un artículo.
  if (navigator.clipboard) {
    $$("[data-copy]").forEach(function (btn) {
      btn.hidden = false;
      btn.addEventListener("click", function () {
        var out = btn.querySelector(".copied");
        var say = function (msg) { if (out) { out.textContent = msg; setTimeout(function () { out.textContent = ""; }, 2200); } };
        navigator.clipboard.writeText(btn.getAttribute("data-copy")).then(function () { say("¡Copiado!"); },
          function () { say("No se pudo copiar"); });
      });
    });
  }

  // Cifras que cuentan hacia arriba al aparecer.
  if (!reduceMotion && "IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        io.unobserve(en.target);
        var el = en.target, end = parseInt(el.getAttribute("data-count"), 10), t0 = null;
        if (!(end > 0)) return;
        var step = function (ts) {
          t0 = t0 || ts;
          var k = Math.min(1, (ts - t0) / 900);
          el.textContent = String(Math.round(end * (1 - Math.pow(1 - k, 3))));
          if (k < 1) requestAnimationFrame(step);
        };
        el.textContent = "0";
        requestAnimationFrame(step);
      });
    }, { threshold: 0.6 });
    $$("[data-count]").forEach(function (el) { io.observe(el); });
  }

  // Foco de luz que sigue al ratón sobre las tarjetas (solo con ratón).
  if (!reduceMotion && window.matchMedia && window.matchMedia("(hover: hover)").matches) {
    document.addEventListener("pointermove", function (e) {
      var card = e.target.closest && e.target.closest(".card");
      if (!card) return;
      var r = card.getBoundingClientRect();
      card.style.setProperty("--mx", (e.clientX - r.left) + "px");
      card.style.setProperty("--my", (e.clientY - r.top) + "px");
    }, { passive: true });
  }

  // «Gestionar cookies»: reabre el aviso de consentimiento de Google (solo existe con anuncios activos).
  $$("[data-consent]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      window.googlefc = window.googlefc || {};
      window.googlefc.callbackQueue = window.googlefc.callbackQueue || [];
      window.googlefc.callbackQueue.push(function () {
        if (window.googlefc.showRevocationMessage) window.googlefc.showRevocationMessage();
      });
    });
  });

  // Botón «volver arriba».
  var top = document.querySelector(".to-top");
  if (top) {
    var onScroll = function () { top.hidden = window.scrollY < 900; };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    top.addEventListener("click", function () {
      window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
      var main = document.getElementById("main");
      if (main) main.focus({ preventScroll: true });
    });
  }
});
