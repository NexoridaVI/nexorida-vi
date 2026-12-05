// NEXORIDA VI · comunidad interactiva (pregunta del día, «Busco grupo», aportes, cuenta con Discord).
// Habla con la API de api.nexorida.es. Si la API no responde, la página sigue funcionando sin estas partes.
// Todo el texto que viene de la API se inserta con textContent (nunca como HTML).
(function () {
  "use strict";
  var root = document.querySelector("[data-api]");
  if (!root || !window.fetch) return;
  var API = root.getAttribute("data-api");
  var DISCORD = root.getAttribute("data-discord") || "";
  var PRIVACY = root.getAttribute("data-privacy") || "/privacidad/";
  var LOGIN = root.getAttribute("data-login") === "1";  // sin login: solo pregunta del día y datos del Discord
  var state = { me: null, catalogo: null, grupos: [], filtro: { region: "", actividad: "" } };

  // ------------------------------------------------------------ utilidades
  function h(tag, attrs) {
    var el = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v == null || v === false) return;
      if (k === "text") el.textContent = v;
      else if (k === "on") Object.keys(v).forEach(function (ev) { el.addEventListener(ev, v[ev]); });
      else if (k === "class") el.className = v;
      else el.setAttribute(k, v === true ? "" : v);
    });
    for (var i = 2; i < arguments.length; i++) {
      var c = arguments[i];
      if (c == null || c === false) continue;
      (Array.isArray(c) ? c : [c]).forEach(function (x) {
        if (x == null || x === false) return;
        el.appendChild(typeof x === "string" ? document.createTextNode(x) : x);
      });
    }
    return el;
  }
  function $(sel) { return document.querySelector(sel); }
  function fill(el, node) { if (!el) return; el.textContent = ""; if (node) el.appendChild(node); el.hidden = false; }

  function api(path, opts) {
    opts = opts || {};
    var ctrl = window.AbortController ? new AbortController() : null;
    var t = ctrl ? setTimeout(function () { ctrl.abort(); }, 8000) : null;
    var init = { method: opts.method || "GET", credentials: opts.credentials || (LOGIN ? "include" : "omit"),  // sin cuentas no se envían cookies
      signal: ctrl ? ctrl.signal : undefined, headers: {} };
    if (opts.body !== undefined) { init.headers["content-type"] = "application/json"; init.body = JSON.stringify(opts.body); }
    return fetch(API + path, init).then(function (r) {
      if (t) clearTimeout(t);
      return r.json().catch(function () { return {}; }).then(function (d) {
        if (!r.ok) { var e = new Error(d.error || "Algo ha fallado. Inténtalo de nuevo."); e.status = r.status; throw e; }
        return d;
      });
    }, function () {
      if (t) clearTimeout(t);
      throw new Error("No se pudo conectar. Inténtalo en un rato.");
    });
  }

  var fmtHora = new Intl.DateTimeFormat("es-ES", { hour: "2-digit", minute: "2-digit" });
  var fmtDia = new Intl.DateTimeFormat("es-ES", { weekday: "long", day: "numeric", month: "short" });
  function cuandoTxt(ms) {
    if (!ms) return "Ahora";
    var d = new Date(ms), hoy = new Date(), man = new Date(); man.setDate(hoy.getDate() + 1);
    var same = function (a, b) { return a.toDateString() === b.toDateString(); };
    var dia = same(d, hoy) ? "Hoy" : same(d, man) ? "Mañana" : fmtDia.format(d);
    return dia.charAt(0).toUpperCase() + dia.slice(1) + " · " + fmtHora.format(d) + " (tu hora)";
  }
  function fechaTxt(ms) { return new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short" }).format(new Date(ms)); }

  function avatar(a, size) {
    if (a && a.avatar) return h("img", { class: "av", src: a.avatar, alt: "", width: size || 32, height: size || 32, loading: "lazy" });
    return h("span", { class: "av av-x", "aria-hidden": "true", text: (a && a.nombre ? a.nombre.charAt(0) : "?").toUpperCase() });
  }

  function aviso(el, msg, ok) {
    var p = el.querySelector(".form-msg") || el.appendChild(h("p", { class: "form-msg", role: "status" }));
    p.textContent = msg;
    p.className = "form-msg " + (ok ? "ok" : "err");
  }

  function loginUrl() { return API + "/auth/login?next=" + encodeURIComponent(location.pathname); }

  // ------------------------------------------------------------ pregunta del día
  function renderPregunta(el, data) {
    var hoy = data.hoy, ant = data.anterior;
    var box = h("div");
    if (hoy) {
      box.appendChild(h("p", { class: "poll-q", text: hoy.texto }));
      if (hoy.votada === null) {
        var opts = h("div", { class: "poll-opts" });
        hoy.opciones.forEach(function (o, i) {
          opts.appendChild(h("button", { type: "button", class: "btn btn-ghost poll-btn", text: o, on: { click: function () {
            [].forEach.call(opts.querySelectorAll("button"), function (b) { b.disabled = true; });
            api("/pregunta", { method: "POST", body: { id: hoy.id, opcion: i } }).then(function (r) {
              renderPregunta(el, { hoy: r.pregunta, anterior: ant });
            }, function (e) { aviso(el, e.message); [].forEach.call(opts.querySelectorAll("button"), function (b) { b.disabled = false; }); });
          } } }));
        });
        box.appendChild(opts);
        box.appendChild(h("p", { class: "small muted", text: "Vota para ver qué opina la comunidad. Un voto por persona; no hace falta cuenta." }));
      } else {
        box.appendChild(barras(hoy, hoy.votada));
        box.appendChild(h("p", { class: "small muted", text: hoy.votos + (hoy.votos === 1 ? " voto" : " votos") + " · Mañana, una pregunta nueva." }));
      }
    } else {
      box.appendChild(h("p", { class: "muted", text: "Hoy no hay pregunta. Vuelve mañana." }));
    }
    if (ant && ant.votos > 0) {
      box.appendChild(h("div", { class: "poll-prev" },
        h("p", { class: "kicker", text: "Resultado anterior · " + fechaTxt(Date.parse(ant.fecha + "T12:00:00Z")) }),
        h("p", { class: "poll-q sm", text: ant.texto }),
        barras(ant, null),
        h("p", { class: "small muted", text: ant.votos + (ant.votos === 1 ? " voto" : " votos") })));
    }
    fill(el, box);
  }

  function barras(p, mia) {
    var max = Math.max.apply(null, p.totales);
    var ul = h("ul", { class: "poll-bars" });
    p.opciones.forEach(function (o, i) {
      var n = p.totales[i], pct = p.votos ? Math.round((n / p.votos) * 100) : 0;
      var li = h("li", { class: (n === max && n > 0 ? "top " : "") + (i === mia ? "mine" : "") },
        h("span", { class: "poll-label", text: o + (i === mia ? " · tu voto" : "") }),
        h("span", { class: "poll-pct", text: pct + " %" }),
        h("span", { class: "poll-bar", "aria-hidden": "true" }, h("i", { style: "width:" + pct + "%" })));
      ul.appendChild(li);
    });
    return ul;
  }

  // ------------------------------------------------------------ busco grupo
  function chips(tipo, dic) {
    var wrap = h("div", { class: "table-tools", role: "group", "aria-label": tipo === "region" ? "Filtrar por país" : "Filtrar por actividad" });
    var all = h("button", { type: "button", class: "fchip", "aria-pressed": state.filtro[tipo] ? "false" : "true", text: tipo === "region" ? "Todos los países" : "Todo", "data-v": "" });
    wrap.appendChild(all);
    Object.keys(dic).forEach(function (k) {
      if (!state.grupos.some(function (g) { return g[tipo] === k; })) return;
      wrap.appendChild(h("button", { type: "button", class: "fchip", "aria-pressed": state.filtro[tipo] === k ? "true" : "false", text: dic[k], "data-v": k }));
    });
    wrap.addEventListener("click", function (e) {
      var b = e.target.closest && e.target.closest(".fchip");
      if (!b) return;
      state.filtro[tipo] = b.getAttribute("data-v");
      renderGrupos();
    });
    return wrap;
  }

  function tarjetaGrupo(g, propio) {
    var a = g.autor || {};
    var copiar = h("button", { type: "button", class: "btn btn-ghost btn-sm", text: "Copiar @" + (a.usuario || ""), on: { click: function () {
      if (navigator.clipboard) navigator.clipboard.writeText(a.usuario || "").then(function () { copiar.textContent = "¡Copiado!"; });
    } } });
    return h("li", { class: "card grupo" + (propio ? " propio" : "") },
      h("div", { class: "grupo-top" },
        h("span", { class: "tag tag-info", text: g.actividad_es }),
        h("span", { class: "grupo-when", text: cuandoTxt(g.cuando) })),
      h("p", { class: "grupo-meta", text: g.region_es + " · " + g.juego_es + " · " + g.plazas + (g.plazas === 1 ? " plaza" : " plazas") }),
      g.nota ? h("p", { class: "grupo-nota", text: g.nota }) : null,
      propio
        ? h("div", { class: "grupo-autor" },
            h("span", { class: "tag " + (g.estado === "aprobado" ? "tag-ok" : "tag-rumor"), text: g.estado === "aprobado" ? "Publicado" : "Pendiente de revisión" }),
            h("button", { type: "button", class: "btn btn-ghost btn-sm", text: "Retirar", on: { click: function () {
              api("/grupos/" + g.id, { method: "DELETE", body: {} }).then(cargarTodo, function (e) { alert(e.message); });
            } } }))
        : h("div", { class: "grupo-autor" }, avatar(a, 28),
            h("span", { class: "grupo-name" }, h("b", { text: a.nombre }), h("span", { class: "muted", text: " @" + a.usuario })),
            copiar,
            DISCORD ? h("a", { class: "btn btn-discord btn-sm", href: DISCORD, rel: "noopener", target: "_blank", text: "Abrir Discord" }) : null));
  }

  function renderGrupos() {
    var el = root.querySelector('[data-c="grupos"]');
    if (!el || !state.catalogo) return;
    var box = h("div");
    var mios = (state.me && state.me.grupos) || [];
    if (mios.length) {
      box.appendChild(h("p", { class: "kicker", text: "Tus anuncios" }));
      box.appendChild(h("ul", { class: "grupos plain" }, mios.map(function (g) { return tarjetaGrupo(g, true); })));
    }
    if (state.grupos.length) {
      box.appendChild(chips("region", state.catalogo.regiones));
      box.appendChild(chips("actividad", state.catalogo.actividades));
      var propios = mios.map(function (g) { return g.id; });
      var lista = state.grupos.filter(function (g) {
        return propios.indexOf(g.id) < 0 && (!state.filtro.region || g.region === state.filtro.region) && (!state.filtro.actividad || g.actividad === state.filtro.actividad);
      });
      box.appendChild(h("ul", { class: "grupos plain" }, lista.map(function (g) { return tarjetaGrupo(g, false); })));
    } else {
      box.appendChild(h("div", { class: "card empty" },
        h("p", { text: "Ahora mismo no hay anuncios publicados." }),
        h("p", { class: "muted", text: "Sé el primero: publica tu anuncio y saldrá aquí en cuanto lo aprobemos." })));
    }
    box.appendChild(h("p", { class: "cta-row" },
      h("a", { class: "btn btn-primary", href: "#participa", text: "Publicar un anuncio" })));
    fill(el, box);
  }

  // ------------------------------------------------------------ cuenta y formularios
  function renderCuenta() {
    var el = root.querySelector('[data-c="cuenta"]');
    var u = state.me && state.me.usuario;
    if (!u) {
      fill(el, h("div", { class: "participa-in" },
        h("div", null,
          h("p", { class: "participa-t", text: "Entra con Discord para publicar en «Busco grupo» y enviar aportes." }),
          h("p", { class: "small muted" }, "Solo vemos tu nombre de usuario y tu avatar, nunca tu correo ni tus mensajes. ",
            h("a", { href: PRIVACY, text: "Cómo tratamos tus datos" }), ".")),
        h("a", { class: "btn btn-discord", href: loginUrl(), text: "Entrar con Discord" })));
      root.querySelector('[data-c="form-grupo"]').hidden = true;
      root.querySelector('[data-c="form-aporte"]').hidden = true;
      return;
    }
    fill(el, h("div", { class: "participa-in" },
      h("div", { class: "participa-user" }, avatar(u, 40), h("span", null, h("b", { text: u.nombre }), h("span", { class: "muted", text: " @" + u.usuario }))),
      h("div", { class: "cta-row" },
        h("button", { type: "button", class: "btn btn-ghost btn-sm", text: "Cerrar sesión", on: { click: function () {
          api("/auth/logout", { method: "POST", body: {} }).then(cargarTodo, cargarTodo);
        } } }),
        h("button", { type: "button", class: "btn btn-ghost btn-sm danger", text: "Borrar mi cuenta", on: { click: function () {
          if (!confirm("Se borrarán tu cuenta, tus anuncios, tus aportes y tus votos. No se puede deshacer. ¿Continuar?")) return;
          api("/me", { method: "DELETE", body: {} }).then(cargarTodo, function (e) { alert(e.message); });
        } } }))));
    if (u.bloqueado) {
      el.appendChild(h("p", { class: "form-msg err", text: "Tu cuenta no puede publicar en la comunidad." }));
      return;
    }
    renderFormGrupo();
    renderFormAporte();
  }

  function select(name, dic, label) {
    var s = h("select", { name: name, required: true }, h("option", { value: "", text: "Elige…" }));
    Object.keys(dic).forEach(function (k) { s.appendChild(h("option", { value: k, text: dic[k] })); });
    return h("label", { class: "field" }, h("span", { text: label }), s);
  }

  function renderFormGrupo() {
    var el = root.querySelector('[data-c="form-grupo"]');
    var c = state.catalogo, L = c.limites;
    var juegos = c.juegos, unico = Object.keys(juegos).length === 1 ? Object.keys(juegos)[0] : null;
    var fecha = h("input", { type: "datetime-local", name: "fecha", disabled: true });
    var nota = h("textarea", { name: "nota", maxlength: L.notaMax, rows: 2, placeholder: "Ej.: Busco gente tranquila para el golpe del Cayo, con micro." });
    var cont = h("span", { class: "small muted", text: "0/" + L.notaMax });
    nota.addEventListener("input", function () { cont.textContent = nota.value.length + "/" + L.notaMax; });
    var form = h("form", { class: "com-form", novalidate: true },
      h("h3", { text: "Publica tu anuncio en «Busco grupo»" }),
      unico ? h("input", { type: "hidden", name: "juego", value: unico }) : select("juego", juegos, "Juego"),
      unico ? h("p", { class: "small muted", text: "Juego: " + juegos[unico] + ". GTA 6 Online se añadirá cuando exista en PC." }) : null,
      h("div", { class: "field-row" }, select("region", c.regiones, "Tu país"), select("actividad", c.actividades, "Qué quieres hacer")),
      h("div", { class: "field-row" },
        h("label", { class: "field" }, h("span", { text: "Plazas libres" }), h("input", { type: "number", name: "plazas", min: 1, max: L.plazasMax, value: 3, required: true })),
        h("fieldset", { class: "field" }, h("legend", { text: "Cuándo" }),
          h("label", { class: "radio" }, h("input", { type: "radio", name: "cuando", value: "ahora", checked: true }), " Ahora"),
          h("label", { class: "radio" }, h("input", { type: "radio", name: "cuando", value: "fecha" }), " Programar"),
          fecha)),
      h("label", { class: "field" }, h("span", { text: "Nota (opcional)" }), nota, cont),
      h("label", { class: "check" }, h("input", { type: "checkbox", name: "acepto", required: true }),
        " Acepto que se muestre mi nombre de Discord en el anuncio para que me puedan escribir."),
      h("p", { class: "small muted", text: "Sin enlaces, teléfonos ni nada relacionado con copias del juego, trampas o menús. Lo revisamos antes de publicarlo." }),
      h("button", { type: "submit", class: "btn btn-primary", text: "Enviar a revisión" }));
    form.addEventListener("change", function () { fecha.disabled = form.cuando.value !== "fecha"; });
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var body = {
        juego: form.juego.value, region: form.region.value, actividad: form.actividad.value,
        plazas: parseInt(form.plazas.value, 10), nota: nota.value, acepto: form.acepto.checked,
        cuando: form.cuando.value === "fecha" ? (fecha.value ? new Date(fecha.value).toISOString() : "x") : "ahora",
      };
      var btn = form.querySelector("[type=submit]"); btn.disabled = true;
      api("/grupos", { method: "POST", body: body }).then(function (r) {
        form.reset(); fecha.disabled = true; cont.textContent = "0/" + L.notaMax;
        aviso(form, r.mensaje, true); btn.disabled = false; cargarTodo(true);
      }, function (err) {
        if (err.status === 401) { location.href = loginUrl(); return; }
        aviso(form, err.message); btn.disabled = false;
      });
    });
    fill(el, form);
  }

  function renderFormAporte() {
    var el = root.querySelector('[data-c="form-aporte"]');
    var c = state.catalogo, L = c.limites;
    var texto = h("textarea", { name: "texto", minlength: L.aporteMin, maxlength: L.aporteMax, rows: 4, required: true,
      placeholder: "Una pregunta para la comunidad, un aviso útil o una idea para la web o el Discord." });
    var cont = h("span", { class: "small muted", text: "0/" + L.aporteMax });
    texto.addEventListener("input", function () { cont.textContent = texto.value.length + "/" + L.aporteMax; });
    var form = h("form", { class: "com-form", novalidate: true },
      h("h3", { text: "Envía un aporte" }),
      select("tipo", c.tipos, "Tipo"),
      h("label", { class: "field" }, h("span", { text: "Tu aporte" }), texto, cont),
      h("p", { class: "small muted", text: "Si se aprueba, saldrá en la web con tu nombre de Discord." }),
      h("button", { type: "submit", class: "btn btn-primary", text: "Enviar" }));
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var btn = form.querySelector("[type=submit]"); btn.disabled = true;
      api("/aportes", { method: "POST", body: { tipo: form.tipo.value, texto: texto.value } }).then(function (r) {
        form.reset(); cont.textContent = "0/" + L.aporteMax; aviso(form, r.mensaje, true); btn.disabled = false;
      }, function (err) {
        if (err.status === 401) { location.href = loginUrl(); return; }
        aviso(form, err.message); btn.disabled = false;
      });
    });
    fill(el, form);
  }

  function renderAportes(lista) {
    var el = root.querySelector('[data-c="aportes"]');
    if (!lista.length) {
      fill(el, h("div", { class: "card empty" }, h("p", { text: "Todavía no hay aportes publicados." }),
        h("p", { class: "muted", text: "Envía una pregunta, un aviso o una idea desde «Participa»." })));
      return;
    }
    fill(el, h("ul", { class: "aportes plain" }, lista.map(function (a) {
      return h("li", { class: "card aporte" },
        h("div", { class: "grupo-top" }, h("span", { class: "tag tag-info", text: a.tipo_es }), h("span", { class: "muted small", text: fechaTxt(a.fecha) })),
        h("p", { text: a.texto }),
        h("div", { class: "grupo-autor" }, avatar(a.autor, 24), h("span", { class: "grupo-name" }, h("b", { text: a.autor.nombre }))));
    })));
  }

  // ------------------------------------------------------------ portada
  function renderHome() {
    var el = document.querySelector('[data-c="home"]');
    if (!el) return;
    var href = el.getAttribute("data-href") || "/comunidad/";
    Promise.all([api("/pregunta").catch(function () { return null; }), LOGIN ? api("/grupos").catch(function () { return null; }) : null]).then(function (r) {
      var p = r[0] && r[0].hoy, g = r[1] && r[1].grupos;
      if (!p && !g) return;
      fill(el, h("div", { class: "home-com-in" },
        p ? h("a", { class: "card answer", href: href + "#pregunta" },
          h("span", { class: "answer-q", text: "Pregunta del día" }), h("b", { class: "sm", text: p.texto }),
          h("span", { class: "answer-more", text: p.votada === null ? "Vota y mira qué opina la comunidad →" : "Ver resultados →" })) : null,
        g ? h("a", { class: "card answer", href: href + "#grupos" },
          h("span", { class: "answer-q", text: "Busco grupo · GTA Online PC" }),
          h("b", { text: g.length ? g.length + (g.length === 1 ? " anuncio activo" : " anuncios activos") : "Publica el primero" }),
          h("span", { class: "answer-more", text: "Encuentra gente para jugar →" })) : null));
    });
  }

  // ------------------------------------------------------------ arranque
  function cargarTodo(soloMios) {
    var pMe = api("/me").catch(function () { return { usuario: null }; });
    if (soloMios === true) {
      return pMe.then(function (me) { state.me = me; renderGrupos(); });
    }
    return Promise.all([pMe, api("/grupos").catch(function () { return { grupos: [] }; })]).then(function (r) {
      state.me = r[0]; state.grupos = r[1].grupos || [];
      renderCuenta(); renderGrupos();
    });
  }

  // ------------------------------------------------------------ predicción del radar del PC
  // Fechas civiles de la ronda (AAAA-MM-DD): se formatean en UTC para que no cambien con la zona del visitante.
  var fmtCivil = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short", timeZone: "UTC" });
  function semanaTxt(iso) { return fmtCivil.format(new Date(iso + "T00:00:00Z")); }
  // La predicción nunca manda cookies: el voto va siempre por IP, aunque haya sesión de Discord.
  function apiPred(opts) { opts = opts || {}; opts.credentials = "omit"; return api("/prediccion", opts); }
  function prediccionValida(d) {
    return d && typeof d.texto === "string" && /^\d{4}-\d{2}-\d{2}$/.test(d.ronda) && /^\d{4}-\d{2}-\d{2}$/.test(d.hasta) &&
      Array.isArray(d.opciones) && Array.isArray(d.totales) && d.opciones.length === d.totales.length &&
      d.opciones.every(function (o) { return o && typeof o.texto === "string" && typeof o.i === "number"; }) &&
      d.totales.every(function (n) { return typeof n === "number" && n >= 0; }) && typeof d.votos === "number";
  }
  function cargarPrediccion(el) {
    return apiPred().then(function (d) {
      if (!prediccionValida(d)) throw new Error("respuesta no válida");
      renderPrediccion(el, d);
    }).catch(function () {
      fill(el, h("p", { class: "muted", text: "La votación no está disponible ahora mismo. Vuelve en un rato." }));
    });
  }
  function pct(n, total) { return total ? Math.round((n / total) * 100) : 0; }

  function renderPrediccion(el, d) {
    var box = h("div");
    var rango = semanaTxt(d.ronda) + " – " + semanaTxt(d.hasta);
    box.appendChild(h("p", { class: "pred-q", text: d.texto }));
    if (d.activa && d.votada === null) {
      var opts = h("div", { class: "pred-opts" });
      var botones = function (on) { [].forEach.call(opts.querySelectorAll("button"), function (b) { b.disabled = !on; }); };
      d.opciones.forEach(function (o) {
        if (!o.abierta) return;
        opts.appendChild(h("button", { type: "button", class: "btn btn-ghost poll-btn", text: o.texto, on: { click: function () {
          botones(false);
          apiPred({ method: "POST", body: { ronda: d.ronda, opcion: o.i } })
            .then(function () { return cargarPrediccion(el); }, function (e) {
              if (e.status === 409) return cargarPrediccion(el);   // ha empezado otra ronda: se recarga sola
              aviso(el, e.message); botones(true);
            });
        } } }));
      });
      box.appendChild(opts);
      box.appendChild(h("p", { class: "small muted", text: "Vota para ver qué cree la comunidad esta semana (" + rango + ")." }));
    } else {
      box.appendChild(barras({ opciones: d.opciones.map(function (o) { return o.texto; }), totales: d.totales, votos: d.votos }, d.votada));
      box.appendChild(h("p", { class: "small muted", text: d.votos + (d.votos === 1 ? " voto" : " votos") + " esta semana (" + rango + ")" +
        (d.activa ? ". El lunes empieza una ronda nueva y puedes volver a votar." : ". La votación está cerrada.") }));
    }
    var hist = (Array.isArray(d.historial) ? d.historial : []).filter(function (r) {
      return r && typeof r.ronda === "string" && Array.isArray(r.totales) && r.totales.length === d.opciones.length && r.votos > 0;
    });
    if (hist.length) {
      var ol = h("ol", { class: "plain" });
      hist.forEach(function (r) {
        var stack = h("span", { class: "pred-stack", "aria-hidden": "true" });
        var resumen = [];
        r.totales.forEach(function (n, i) {
          if (!n) return;
          stack.appendChild(h("i", { class: "pc" + i, style: "width:" + ((n / r.votos) * 100).toFixed(1) + "%", title: d.opciones[i].texto + ": " + pct(n, r.votos) + " %" }));
          resumen.push(d.opciones[i].texto + " " + pct(n, r.votos) + " %");
        });
        ol.appendChild(h("li", null, h("span", { text: "Sem. " + semanaTxt(r.ronda) }), stack,
          h("span", { text: r.votos + (r.votos === 1 ? " voto" : " votos") }), h("span", { class: "sr-only", text: resumen.join(", ") })));
      });
      var key = h("div", { class: "pred-key", "aria-hidden": "true" }, d.opciones.map(function (o) {
        return h("span", null, h("i", { class: "pc" + o.i }), o.texto);
      }));
      box.appendChild(h("div", { class: "pred-hist" }, h("p", { class: "kicker", text: "Cómo ha cambiado la opinión" }), ol, key));
    }
    fill(el, box);
  }

  if (root.classList.contains("radar-pred")) { cargarPrediccion(root); return; }

  if (root.classList.contains("home-com")) { renderHome(); return; }

  var params = new URLSearchParams(location.search);
  if (params.get("login")) {
    var msg = { ok: "Sesión iniciada con Discord.", cancelado: "Has cancelado el inicio de sesión.", error: "No se pudo iniciar sesión. Inténtalo de nuevo." }[params.get("login")];
    history.replaceState(null, "", location.pathname + location.hash);
    if (msg) document.addEventListener("DOMContentLoaded", function () {
      var t = h("p", { class: "toast", role: "status", text: msg });
      document.body.appendChild(t); setTimeout(function () { t.remove(); }, 4000);
    });
  }

  if (LOGIN) api("/catalogo").then(function (c) {
    state.catalogo = c;
    cargarTodo();
  }, function () {
    [].forEach.call(root.querySelectorAll("[data-c]"), function (el) {
      fill(el, h("p", { class: "muted", text: "Esta parte no está disponible ahora mismo. Vuelve en un rato o entra en nuestro Discord." }));
    });
  });
  api("/pregunta").then(function (d) { renderPregunta(root.querySelector('[data-c="pregunta"]'), d); }, function () {
    fill(root.querySelector('[data-c="pregunta"]'), h("p", { class: "muted", text: "La pregunta del día no está disponible ahora mismo." }));
  });
  if (LOGIN) api("/aportes").then(function (d) { renderAportes(d.aportes || []); }, function () {
    fill(root.querySelector('[data-c="aportes"]'), h("p", { class: "muted", text: "Los aportes no están disponibles ahora mismo." }));
  });
  api("/discord").then(function (d) {
    var el = document.querySelector('[data-c="discord"]');
    if (!el || !d.discord || !d.discord.miembros) return;
    fill(el, h("span", null, h("i", { class: "dot", "aria-hidden": "true" }),
      h("b", { text: String(d.discord.conectados || 0) }), " conectados ahora · ",
      h("b", { text: String(d.discord.miembros) }), " miembros en el Discord"));
  }, function () {});
})();
