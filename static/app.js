// NEXORIA VI · lo único dinámico: «Actualizado hace X» y el contador de días.
(function () {
  function hace(s) {
    if (s < 60) return "hace unos segundos";
    if (s < 3600) return "hace " + Math.floor(s / 60) + " min";
    if (s < 86400) return "hace " + Math.floor(s / 3600) + " h";
    var d = Math.floor(s / 86400);
    return "hace " + d + (d === 1 ? " día" : " días");
  }
  function tick() {
    document.querySelectorAll("[data-updated]").forEach(function (el) {
      var t = Date.parse(el.getAttribute("data-updated"));
      var b = el.querySelector("b");
      if (isNaN(t) || !b) return;
      var s = Math.max(0, (Date.now() - t) / 1000);
      b.textContent = hace(s);
      el.classList.toggle("stale", s > 3 * 3600);
    });
  }
  tick();
  setInterval(tick, 30000);
})();

(function () {
  document.querySelectorAll("[data-days-since]").forEach(function (el) {
    var p = el.getAttribute("data-days-since").split("-").map(Number);
    if (p.length !== 3 || p.some(isNaN)) return;
    var now = new Date();
    // Fechas del calendario local del visitante, contadas en UTC para evitar líos con el cambio de hora.
    var today = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
    var days = Math.round((today - Date.UTC(p[0], p[1] - 1, p[2])) / 86400000);
    if (days >= 0) el.textContent = String(days);
  });
})();
