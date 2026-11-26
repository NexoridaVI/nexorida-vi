// NEXORIA VI · lo único dinámico: mantener al día el contador de días sin recargar la web.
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
