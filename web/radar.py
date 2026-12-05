"""Radar del PC: ¿ha anunciado Rockstar GTA VI para PC?, qué fuentes vigilamos y cómo lo hizo Rockstar antes.

Todo sale de content/radar.json (escrito a mano y con fuente) salvo los documentos de la SEC, que se consultan
solos en cada build. Las cuentas con juegos anteriores son cuentas, nunca predicciones.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from .data import fecha_corta, fecha_larga, safe_source_url
from .render import TIPO, Ctx, Page, esc, head_bg, section_head, time_tag

ESTADOS = {
    # clave: (etiqueta, clase CSS, cuenta como señal de PC)
    "no": ("Sin PC", "no", False),
    "ambiguo": ("Ambiguo", "amb", False),
    "sin_verificar": ("Sin verificar", "unk", False),
    "indicio": ("Indicio", "hint", True),
    "confirmado": ("Confirmado", "yes", True),
}


def d(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def _ultimo_domingo(y: int, m: int) -> date:
    x = date(y, m + 1, 1) - timedelta(days=1)
    return x - timedelta(days=(x.weekday() + 1) % 7)


def hoy_madrid(dt: datetime) -> date:
    """Fecha civil en Madrid. Sin base de zonas horarias (Windows sin tzdata) aplica la regla europea de verano:
    UTC+2 desde el último domingo de marzo a la 01:00 UTC hasta el último domingo de octubre a la 01:00 UTC."""
    try:
        from zoneinfo import ZoneInfo
        return dt.astimezone(ZoneInfo("Europe/Madrid")).date()
    except Exception:  # noqa: BLE001
        u = dt.astimezone(timezone.utc).replace(tzinfo=None)
        ini = datetime.combine(_ultimo_domingo(u.year, 3), datetime.min.time()) + timedelta(hours=1)
        fin = datetime.combine(_ultimo_domingo(u.year, 10), datetime.min.time()) + timedelta(hours=1)
        return (u + timedelta(hours=2 if ini <= u < fin else 1)).date()


def fc(x: date | None) -> str:
    return fecha_corta(x) if x else "—"


def tt(x: date | None) -> str:
    return f'<time datetime="{x.isoformat()}">{esc(fc(x))}</time>' if x else "—"


def fuente_link(src: dict | None, text: str | None = None) -> str:
    src = src or {}
    url = safe_source_url(src.get("url"))
    nombre = esc(text or src.get("nombre", ""))
    return f'<a href="{esc(url)}" rel="noopener" target="_blank">{nombre}</a>' if url else nombre


def dias(n: int) -> str:
    return f"{n} día" if abs(n) == 1 else f"{n} días"


# ---------------------------------------------------------------- validación


def validar(radar: dict) -> None:
    """radar.json se escribe a mano: si algo no cuadra, el build se para antes de publicar algo falso o roto."""
    def fecha(x, donde):
        try:
            return date.fromisoformat(x)
        except (TypeError, ValueError):
            raise ValueError(f"radar.json: fecha no válida en {donde}: {x!r}") from None

    def url_ok(u, donde):
        if u and not safe_source_url(u):
            raise ValueError(f"radar.json: enlace no permitido en {donde}: {u!r}")

    est = radar["estado"]
    for k in ("titulo", "titular", "resumen"):
        if not isinstance(est.get(k), str) or not est[k].strip():
            raise ValueError(f"radar.json: falta estado.{k}")
    for k in ("anunciado", "requisitos"):
        if not isinstance(est.get(k), bool):
            raise ValueError(f"radar.json: estado.{k} tiene que ser true o false")
    fecha(est["revisado"], "estado.revisado")
    if est["anunciado"] != bool(est.get("fecha_anuncio")):
        raise ValueError("radar.json: anunciado=true exige fecha_anuncio (y fecha_anuncio exige anunciado=true)")
    if est.get("fecha_anuncio"):
        fecha(est["fecha_anuncio"], "estado.fecha_anuncio")
    if est.get("fecha_pc"):
        fecha(est["fecha_pc"], "estado.fecha_pc")
        if not est["anunciado"]:
            raise ValueError("radar.json: hay fecha_pc pero anunciado es false")
    url_ok((est.get("fuente") or {}).get("url"), "estado.fuente")
    sec = radar.get("sec") or {}
    if sec:
        fecha(sec.get("revisado"), "sec.revisado")
        if not isinstance(sec.get("revisados", []), list):
            raise ValueError("radar.json: sec.revisados tiene que ser una lista")
    cita = radar.get("proxima_cita") or {}
    if cita.get("fecha"):
        fecha(cita["fecha"], "proxima_cita.fecha")
    url_ok(cita.get("url"), "proxima_cita")
    url_ok(cita.get("url_previa"), "proxima_cita")
    for it in radar["items"]:
        if it.get("fecha"):
            fecha(it["fecha"], it["titulo"])
    fecha(radar["lanzamiento_consolas"], "lanzamiento_consolas")
    for g in radar["vigilancia"]:
        for f in g["fuentes"]:
            if f.get("estado") not in ESTADOS:
                raise ValueError(f"radar.json: estado desconocido en {f.get('nombre')!r}: {f.get('estado')!r}")
            fecha(f["revisado"], f["nombre"])
            url_ok(f.get("url"), f["nombre"])
            url_ok(f.get("precedente_url"), f["nombre"])
    fechas = [fecha(e["fecha"], "bitacora") for e in radar.get("bitacora", [])]
    if fechas != sorted(fechas, reverse=True):
        raise ValueError("radar.json: la bitácora debe ir de la entrada más nueva a la más vieja")
    for e in radar.get("bitacora", []) + radar["items"]:
        url_ok((e.get("fuente") or {}).get("url"), e["titulo"])
    for p in radar["precedentes"]:
        c, a, pc = (fecha(p[k], p["juego"]) for k in ("consola", "anuncio_pc", "pc"))
        if not a <= pc or not c <= pc or p.get("tipo") not in ("port", "simultaneo", "catalogo"):
            raise ValueError(f"radar.json: precedente incoherente: {p['juego']}")
        for s in p.get("fuentes", []):
            url_ok(s.get("url"), p["juego"])
    nombres = {p["juego"] for p in radar["precedentes"]}
    if not set(radar.get("cuenta_anuncio", [])) <= nombres:
        raise ValueError("radar.json: cuenta_anuncio nombra juegos que no están en precedentes")
    win = radar.get("ventana_rumor")
    if win:
        if fecha(win["desde"], "ventana_rumor") > fecha(win["hasta"], "ventana_rumor"):
            raise ValueError("radar.json: la ventana del rumor está al revés")
        url_ok(win.get("url"), "ventana_rumor")


# ---------------------------------------------------------------- datos derivados


def precedentes(radar: dict) -> list[dict]:
    out = []
    for p in radar["precedentes"]:
        c, a, pc = d(p["consola"]), d(p["anuncio_pc"]), d(p["pc"])
        out.append({**p, "c": c, "a": a, "p": pc,
                    "espera": (pc - c).days,          # estreno en consola → salida en PC
                    "aviso": (a - c).days,            # estreno en consola → anuncio del PC (negativo: antes)
                    "plazo": (pc - a).days})          # anuncio del PC → salida en PC
    return out


def resumen_vigilancia(radar: dict) -> dict:
    fuentes = [f for g in radar["vigilancia"] for f in g["fuentes"]]
    return {"total": len(fuentes),
            "confirmado": sum(f["estado"] == "confirmado" for f in fuentes),
            "indicio": sum(f["estado"] == "indicio" for f in fuentes),
            "ambiguo": sum(f["estado"] == "ambiguo" for f in fuentes),
            # Fecha desde la que TODAS están revisadas (la más antigua): no presume una revisión completa.
            "revisado": min(d(f["revisado"]) for f in fuentes) if fuentes else None}


def sec_pendiente(radar: dict, docs: list[dict] | None) -> list[dict]:
    """Documentos de la SEC posteriores a la última revisión manual."""
    sec = radar.get("sec") or {}
    rev, vistos = d(sec.get("revisado")), set(sec.get("revisados") or [])
    if not rev:
        return []
    # Los del mismo día de la revisión cuentan como pendientes salvo que estén en la lista de revisados.
    return [x for x in docs or [] if x["fecha"] > rev or (x["fecha"] == rev and x.get("acc") not in vistos)]


def estado_ventana(win: dict, hoy: date, anunciado: bool, fecha_anuncio: date | None = None) -> dict:
    a, b = d(win["desde"]), d(win["hasta"])
    total = (b - a).days + 1
    if anunciado:
        return {"cls": "done", "etq": "Superada por el anuncio",
                "txt": f"Rockstar anunció la versión de PC el {fc(fecha_anuncio)}. El rumor queda como referencia.",
                "pct": 100}
    if hoy < a:
        return {"cls": "pend", "etq": "Pendiente", "txt": f"Empieza dentro de {dias((a - hoy).days)}.", "pct": 0}
    if hoy <= b:
        hechos = (hoy - a).days + 1
        return {"cls": "live", "etq": "En curso", "txt": f"Quedan {dias((b - hoy).days)} de la ventana.",
                "pct": round(hechos / total * 100, 1)}
    return {"cls": "late", "etq": "Vencida", "txt": f"Terminó el {fc(b)} sin anuncio oficial.", "pct": 100}


# ---------------------------------------------------------------- piezas


def cabecera(ctx: Ctx, radar: dict, hoy: date) -> str:
    est = radar["estado"]
    vig = resumen_vigilancia(radar)
    ultimo = radar["bitacora"][0] if radar.get("bitacora") else None
    launch = d(radar["lanzamiento_consolas"])
    fecha_pc = d(est.get("fecha_pc"))

    def luz(nombre: str, ok: bool, si: str, no: str) -> str:
        return f'<div class="rh-light rh-{"yes" if ok else "no"}"><span>{esc(nombre)}</span><b>{esc(si if ok else no)}</b></div>'

    fecha_anuncio = d(est.get("fecha_anuncio"))
    luces = (luz("Anuncio oficial", est.get("anunciado"), fc(fecha_anuncio), "No")
             + luz("Fecha de salida", bool(fecha_pc), fc(fecha_pc), "No")
             + luz("Requisitos", est.get("requisitos"), "Publicados", "No")
             + f'<div class="rh-light rh-{"yes" if vig["confirmado"] else "no"}"><span>Fuentes que confirman PC</span>'
               f'<b>{vig["confirmado"]} de {vig["total"]}</b>'
               + (f'<em>{vig["indicio"]} con indicios</em>' if vig["indicio"] else "") + '</div>')
    ult = ""
    if ultimo:
        ult = (f'<p class="rh-last"><span class="rh-k">Último cambio</span> {tt(d(ultimo["fecha"]))} · {esc(ultimo["titulo"])} '
               f'<a href="#bitacora">Ver la bitácora</a></p>')
    return f"""<section class="page-head radar-head has-bg">
  {head_bg("radar")}
  <p class="kicker"><span class="dot"></span>Radar del PC · revisado {esc(fc(d(est['revisado'])))}</p>
  <h1>GTA VI para PC: <span class="grad">{esc(est['titulo'].lower())}</span></h1>
  <p class="rh-answer">{esc(est['titular'])}.</p>
  <p class="lead">{esc(est['resumen'])}</p>
  <div class="rh-lights">{luces}</div>
  {ult}
  <p class="rh-days small muted">Día <b data-days-since="{launch.isoformat()}">{(hoy - launch).days}</b> desde el estreno en consolas
  ({esc(fc(launch))}). Fuente oficial: {fuente_link(est.get('fuente'))}.</p>
</section>"""


def fila_fuente(f: dict, radar: dict, docs: list[dict] | None, ctx: Ctx) -> str:
    etq, cls, _ = ESTADOS.get(f["estado"], ESTADOS["sin_verificar"])
    url = safe_source_url(f.get("url"))
    ver = f' · <a href="{esc(url)}" rel="noopener" target="_blank">Ver fuente</a>' if url else ""
    extra = ""
    if f.get("sec"):
        if docs is None:
            extra = '<p class="vig-auto muted">La comprobación automática de la SEC no está disponible ahora.</p>'
        else:
            pend = sec_pendiente(radar, docs)
            ult = docs[0] if docs else None
            ult_url = safe_source_url(ult["url"]) if ult else None
            ult_html = ((f'Último documento: <a href="{esc(ult_url)}" rel="noopener" target="_blank">{esc(ult["etiqueta"])}</a> '
                         if ult_url else f'Último documento: {esc(ult["etiqueta"])} ') + f'del {tt(ult["fecha"])}.') if ult else \
                "Sin documentos recientes."
            aviso = ""
            if pend:
                aviso = (f'<p class="vig-alert"><b>Documento nuevo pendiente de revisar:</b> Take-Two presentó un '
                         f'{esc(pend[0]["etiqueta"].lower())} el {tt(pend[0]["fecha"])}. Aún no lo hemos leído; '
                         f'el estado no cambia hasta que lo revisemos.</p>')
            extra = (f'<p class="vig-auto"><span class="live"><i></i></span>Vigilancia automática de los documentos de '
                     f'Take-Two ante la SEC. {ult_html} Comprobado el {esc(fecha_corta(ctx.built))}.</p>{aviso}')
    prec = ""
    if f.get("precedente"):
        purl = safe_source_url(f.get("precedente_url"))
        plink = f' <a href="{esc(purl)}" rel="noopener" target="_blank">Fuente</a>' if purl else ""
        prec = f'<p class="vig-prec"><span>Precedente</span>{esc(f["precedente"])}{plink}</p>'
    return f"""<li class="vig vig-{cls}">
  <div class="vig-top"><i class="vig-dot" aria-hidden="true"></i><h4>{esc(f['nombre'])}</h4><span class="vig-state">{esc(etq)}</span></div>
  <p class="vig-ev">{esc(f['evidencia'])}</p>{extra}{prec}
  <p class="vig-meta">Revisado el {tt(d(f['revisado']))}{ver}</p>
</li>"""


def vigilancia(ctx: Ctx, radar: dict, docs: list[dict] | None) -> str:
    grupos = "".join(
        f'<div class="card vig-group"><h3>{esc(g["grupo"])}</h3><ul class="plain vig-list">'
        + "".join(fila_fuente(f, radar, docs, ctx) for f in g["fuentes"]) + "</ul></div>"
        for g in radar["vigilancia"]
    )
    leyenda = "".join(f'<li class="vig-{cls}"><i class="vig-dot" aria-hidden="true"></i>{esc(etq)}</li>'
                      for etq, cls, _ in ESTADOS.values())
    return f"""<section id="fuentes">
  {section_head("Fuentes vigiladas", "Dónde aparecería primero la versión de PC")}
  <p class="sec-intro">Con juegos anteriores, el PC asomó antes en clasificaciones por edades, tiendas o resultados
  de Take-Two. Revisamos esas fuentes a mano y anotamos la fecha. Una ficha ambigua o sin verificar no cuenta como señal.</p>
  <div class="vig-grid">{grupos}</div>
  <ul class="plain vig-legend" aria-label="Leyenda">{leyenda}</ul>
</section>"""


def ventana_y_cita(radar: dict, hoy: date) -> str:
    win = radar.get("ventana_rumor")
    cards = []
    if win:
        st = estado_ventana(win, hoy, radar["estado"].get("anunciado", False), d(radar["estado"].get("fecha_anuncio")))
        cards.append(f"""<div class="card rumor-win rw-{st['cls']}">
  <p class="kicker">Ventana que circula · rumor</p>
  <h3>{esc(fc(d(win['desde'])))} – {esc(fc(d(win['hasta'])))}</h3>
  <p>{esc(win['texto'])}</p>
  <div class="rw-bar" role="img" aria-label="{esc(st['etq'])}"><i style="--w:{st['pct']}%"></i></div>
  <p class="rw-state"><span class="tag tag-rumor">{esc(st['etq'])}</span> {esc(st['txt'])}</p>
  <p class="meta">Publicado el {tt(d(win['publicado']))}, actualizado el {tt(d(win['actualizado']))} ·
  {fuente_link({"nombre": win['nombre'], "url": win.get('url')})}</p>
</div>""")
    cita = radar.get("proxima_cita")
    if cita:
        f = d(cita.get("fecha"))
        if f and f > hoy:
            cuando = f'<h3>{tt(f)}</h3><p class="rw-state">Dentro de {esc(dias((f - hoy).days))}.</p>'
        elif f == hoy:
            cuando = f'<h3>{tt(f)}</h3><p class="rw-state">Es hoy.</p>'
        elif f:
            cuando = f'<h3>{tt(f)}</h3><p class="rw-state">Ya se celebró. Pendiente de la siguiente fecha.</p>'
        else:
            cuando = '<h3>Sin fecha publicada</h3>'
        previa = safe_source_url(cita.get("url_previa"))
        previa_html = f' <a href="{esc(previa)}" rel="noopener" target="_blank">Fecha del año pasado</a>.' if previa else ""
        cards.append(f"""<div class="card next-date">
  <p class="kicker">Próxima cita oficial</p>
  {cuando}
  <p><b>{esc(cita['titulo'])}.</b> {esc(cita['texto'])}{previa_html}</p>
  <p class="meta">{fuente_link({"nombre": "Agenda de Take-Two", "url": cita.get('url')})}. Una cita no significa que vaya a haber anuncio.</p>
</div>""")
    if not cards:
        return ""
    return f"""<section>
  {section_head("Fechas", "Lo que tiene fecha")}
  <div class="split">{"".join(cards)}</div>
</section>"""


def bitacora(radar: dict) -> str:
    items = radar.get("bitacora") or []
    if not items:
        return ""

    def li(e: dict) -> str:
        return (f'<li><time datetime="{esc(e["fecha"])}">{esc(fc(d(e["fecha"])))}</time><div><h3>{esc(e["titulo"])}</h3>'
                f'<p>{esc(e["texto"])}</p><p class="meta">Fuente: {fuente_link(e.get("fuente"))}</p></div></li>')

    primeros, resto = items[:4], items[4:]
    mas = (f'<details class="log-more"><summary>Ver {len(resto)} cambios anteriores</summary>'
           f'<ol class="plain log">{"".join(li(e) for e in resto)}</ol></details>') if resto else ""
    return f"""<section id="bitacora">
  {section_head("Bitácora", "Qué ha cambiado y cuándo")}
  <div class="card log-card"><ol class="plain log">{"".join(li(e) for e in primeros)}</ol>{mas}</div>
</section>"""


def historial(radar: dict, prec: list[dict], hoy: date) -> str:
    """Carriles alineados en el estreno en consola: cuándo se anunció el PC y cuándo salió, y dónde está GTA VI."""
    launch = d(radar["lanzamiento_consolas"])
    hoy_n = (hoy - launch).days
    ports = sorted((p for p in prec if p["tipo"] == "port"), key=lambda p: p["c"])
    if not ports:
        return ""
    MES = 30.44
    tope = max(max(p["espera"] for p in ports), hoy_n)
    meses_max = max(3, -(-int(tope / MES + 0.999) // 3) * 3)   # eje en meses, redondeado a múltiplos de 3

    def pos(n: int) -> float:
        return round(max(0, n) / (meses_max * MES) * 100, 2)

    def plazo(n: int) -> str:
        if n < 60:
            return dias(n)
        m = round(n / MES)
        return f"{m} meses"

    def fila(nombre: str, aviso: int | None, fin: int, valor: str, nota: str, sr: str, cls: str = "") -> str:
        # Tramo 1: en consola sin anuncio de PC. Tramo 2: PC ya anunciado, esperando la salida.
        a_ = fin if aviso is None else max(0, aviso)
        t1 = f'<i class="hl-seg hl-s1" style="width:{pos(a_)}%"></i>' if a_ > 0 else ""
        t2 = (f'<i class="hl-seg hl-s2" style="left:{pos(a_)}%;width:{round(pos(fin) - pos(a_), 2)}%"></i>'
              if aviso is not None and fin > a_ else "")
        return (f'<li class="hl-row {cls}" title="{esc(sr)}"><span class="hl-name">{esc(nombre)}</span>'
                f'<div class="hl-track">{t1}{t2}</div>'
                f'<span class="hl-val"><b>{esc(valor)}</b><small>{esc(nota)}</small></span>'
                f'<span class="sr-only">{esc(sr)}</span></li>')

    rows = []
    for p in ports:
        aprox = " aprox." if p.get("anuncio_aprox") else ""
        if p["aviso"] < 0:
            nota = "anunciado antes del estreno"
        else:
            nota = f"anunciado a los {plazo(p['aviso'])}"
        sr = (f"{p['juego']}: salió en consolas el {fc(p['c'])}, Rockstar anunció el PC el {fc(p['a'])}{aprox} "
              f"y llegó a PC el {fc(p['p'])}, {dias(p['espera'])} después del estreno.")
        rows.append(fila(p["corto"], p["aviso"], p["espera"], plazo(p["espera"]), nota, sr))
    fa = d(radar["estado"].get("fecha_anuncio"))
    if fa:
        n_a = (fa - launch).days
        rows.append(fila("GTA VI", n_a, hoy_n, plazo(hoy_n) + " y contando", f"anunciado a los {plazo(n_a)}",
                         f"GTA VI: PC anunciado el {fc(fa)}, {dias(n_a)} después del estreno; todavía sin salida en PC.", "hl-now"))
    else:
        rows.append(fila("GTA VI", None, hoy_n, plazo(hoy_n) + " y contando", "sin anuncio de PC",
                         f"GTA VI: {dias(hoy_n)} desde el estreno en consolas y sin anuncio de PC.", "hl-now"))
    ticks = "".join(f'<span style="left:{pos(round(m * MES))}%">{"Estreno" if not m else f"{m} meses" if m == meses_max else m}</span>'
                    for m in range(0, meses_max + 1, 3))
    hoy_pos = pos(hoy_n)

    ya = [p for p in ports if p["aviso"] <= hoy_n]
    ya_txt = (", ".join(p["corto"] for p in ya)) if ya else ""
    despues = [p for p in ports if p["aviso"] >= 0]
    mn = min(despues, key=lambda p: p["aviso"]) if despues else None
    mx = max(despues, key=lambda p: p["aviso"]) if despues else None
    plazos = sorted(ports, key=lambda p: p["plazo"])
    datos = []
    datos.append(f'<li><b>{len(ya)} de {len(ports)}</b> tenían ya el PC anunciado a los {dias(hoy_n)} del estreno'
                 f'{": " + esc(ya_txt) if ya else ""}{" (se anunció antes de salir en consola)" if ya and all(p["aviso"] < 0 for p in ya) else ""}.</li>')
    if mn and mx:
        datos.append(f'<li>Rockstar anunció el PC entre <b>{dias(mn["aviso"])}</b> ({esc(mn["corto"])}) y '
                     f'<b>{dias(mx["aviso"])}</b> ({esc(mx["corto"])}) después del estreno en consola.</li>')
    datos.append(f'<li>Del anuncio a la salida pasaron entre <b>{dias(plazos[0]["plazo"])}</b> ({esc(plazos[0]["corto"])}) y '
                 f'<b>{dias(plazos[-1]["plazo"])}</b> ({esc(plazos[-1]["corto"])}).</li>')

    filas = "".join(
        f'<tr><th scope="row">{esc(p["juego"])}{"<span class=\"sub\">" + ("Anuncio multiplataforma" if p["tipo"] == "simultaneo" else "Reedición de catálogo") + "</span>" if p["tipo"] != "port" else ""}</th>'
        f'<td>{tt(p["c"])}</td><td>{tt(p["a"])}{" <span class=\"sub\">aprox.</span>" if p.get("anuncio_aprox") else ""}</td><td>{tt(p["p"])}</td>'
        f'<td class="num">{p["espera"]}</td><td class="num">{p["plazo"]}</td>'
        f'<td>{esc(p["como"])}{"<span class=\"sub\">Retrasos: " + esc(p["retrasos"]) + "</span>" if p.get("retrasos") else ""}</td>'
        f'<td>{" · ".join(fuente_link(s) for s in p.get("fuentes", []))}</td></tr>'
        for p in sorted(prec, key=lambda p: p["c"])
    )
    return f"""<section id="historial">
  {section_head("El historial de Rockstar", "¿Cuánto tardó cada juego en llegar a PC?")}
  <div class="card hl-card">
    <p class="hl-intro">Cada barra empieza el día en que el juego salió en consolas y termina el día en que llegó a PC.</p>
    <ul class="plain hl-legend"><li><i class="hl-seg hl-s1"></i>En consolas, sin anuncio de PC</li>
      <li><i class="hl-seg hl-s2"></i>PC ya anunciado, esperando la salida</li><li><i class="hl-key-now"></i>Donde está GTA VI hoy</li></ul>
    <div class="hl-plot" style="--t:{hoy_pos}%">
      <ol class="plain hl" aria-label="Meses desde el estreno en consola hasta la salida en PC">{"".join(rows)}</ol>
      <div class="hl-axis" aria-hidden="true"><span class="hl-axis-in">{ticks}</span></div>
    </div>
    <p class="small muted">Fechas de Norteamérica cuando difieren por región. No aparecen Max Payne 3, anunciado a la vez para
    todas las plataformas, ni Red Dead Redemption, que llegó a PC 14 años después. Las fechas exactas y sus fuentes están en la tabla.</p>
  </div>
  <ul class="plain hl-facts">{"".join(datos)}</ul>
  <details class="card hl-table"><summary>Ver la tabla completa con fuentes</summary>
    <div class="table-wrap scroll"><table class="rank">
      <thead><tr><th scope="col">Juego</th><th scope="col">Consolas</th><th scope="col">Anuncio PC</th><th scope="col">Salida PC</th>
      <th scope="col">Consola → PC (días)</th><th scope="col">Anuncio → PC (días)</th><th scope="col">Cómo se anunció</th><th scope="col">Fuentes</th></tr></thead>
      <tbody>{filas}</tbody>
    </table></div>
  </details>
</section>"""


def calculadora(radar: dict, prec: list[dict], hoy: date) -> str:
    por_nombre = {p["juego"]: p for p in prec}
    casos = sorted((por_nombre[n] for n in radar.get("cuenta_anuncio", []) if n in por_nombre), key=lambda p: p["plazo"])
    if not casos or radar["estado"].get("anunciado"):
        return ""

    def tiempo(n: int) -> str:
        if n < 60:
            return dias(n)
        m = round(n / 30.44)
        return f"{m} meses"

    def etiqueta(i: int) -> str:
        if len(casos) == 1:
            return "Si tarda lo mismo"
        return "Lo más rápido" if i == 0 else "Lo más lento" if i == len(casos) - 1 else "Término medio"

    lis = "".join(
        f'<li data-lead="{p["plazo"]}"><span class="calc-tag">{etiqueta(i)}</span>'
        f'<span class="calc-how">Como {esc(p["corto"])}: salió en PC <b>{tiempo(p["plazo"])}</b> después de anunciarse</span>'
        f'<b class="calc-date">{esc(fc(hoy + timedelta(days=p["plazo"])))}</b></li>'
        for i, p in enumerate(casos)
    )
    primero, ultimo = casos[0], casos[-1]
    return f"""<section id="cuenta">
  {section_head("Haz la cuenta", "¿Cuándo saldría en PC si Rockstar lo anunciara hoy?")}
  <div class="card calc" data-calc>
    <p class="calc-explain">Rockstar suele anunciar la versión de PC unos meses antes de lanzarla. Esta cuenta aplica lo que
    tardaron sus últimos juegos <b>desde el anuncio hasta la salida en PC</b> a la fecha que elijas.</p>
    <label class="calc-q" for="calc-date"><span>Día del anuncio</span>
      <input type="date" id="calc-date" value="{hoy.isoformat()}" min="{hoy.isoformat()}">
      <small>Por defecto, hoy. Cámbialo para probar otra fecha.</small></label>
    <p class="calc-range" aria-live="polite">GTA VI llegaría a PC entre el
      <b data-out="min">{esc(fc(hoy + timedelta(days=primero["plazo"])))}</b> y el
      <b data-out="max">{esc(fc(hoy + timedelta(days=ultimo["plazo"])))}</b>.</p>
    <ol class="plain calc-out">{lis}</ol>
    <p class="small muted">Es una cuenta para hacerse una idea, no una predicción: Rockstar puede anunciar sin fecha o retrasar
    la salida, como pasó con GTA V. Las fechas de cada juego están en la tabla del historial.</p>
  </div>
</section>"""


def prediccion(ctx: Ctx, radar: dict) -> str:
    if not ctx.api or radar["estado"].get("anunciado"):
        return ""
    return f"""<section id="prediccion">
  {section_head("La comunidad opina", "Predicción de la comunidad")}
  <div class="card pred radar-pred" data-api="{esc(ctx.api)}" data-c="prediccion">
    <p class="muted">Cargando la votación…</p>
  </div>
  <p class="small muted note">Opinión de los visitantes, no un dato. Un voto por persona y semana, sin cuenta ni cookies.</p>
</section>"""


def lo_que_se_sabe(radar: dict) -> str:
    items = []
    for it in radar["items"]:
        label, cls = TIPO.get(it["tipo"], ("Dato", "info"))
        fecha = tt(d(it.get("fecha"))) if it.get("fecha") else ""
        items.append(f'<li class="card tl tl-{cls}"><span class="tag tag-{cls}">{label}</span><h3>{esc(it["titulo"])}</h3>'
                     f'<p>{esc(it["texto"])}</p><p class="meta">{fecha}{" · " if fecha else ""}Fuente: {fuente_link(it.get("fuente"))}</p></li>')
    return f"""<section id="se-sabe">
  {section_head("Qué se sabe", "Confirmado, contexto y rumores")}
  <ul class="timeline grid-2">{"".join(items)}</ul>
</section>"""


# ---------------------------------------------------------------- página


def page_radar(ctx: Ctx, radar: dict, sec_docs: list[dict] | None = None) -> Page:
    est = radar["estado"]
    if est["anunciado"]:
        lo = (f"Rockstar anunció GTA VI para PC el {fc(d(est['fecha_anuncio']))}"
              + (f" y saldrá el {fc(d(est['fecha_pc']))}." if est.get("fecha_pc") else ", todavía sin fecha de salida."))
    else:
        lo = "¿Cuándo sale GTA VI en PC? Rockstar aún no lo ha anunciado."
    page = Page("gta-6-pc-fecha-de-salida/", "Fecha de salida de GTA 6 en PC: radar con fuentes vigiladas",
                lo + " Fuentes vigiladas, cómo anunció Rockstar sus otros juegos en PC y bitácora de cambios.", "", nav="radar",
                crumbs=[("Radar del PC", "gta-6-pc-fecha-de-salida/")])
    validar(radar)
    hoy = hoy_madrid(ctx.built)
    prec = precedentes(radar)
    faq = "".join(f'<details class="card faq"><summary>{esc(q["p"])}</summary><p>{esc(q["r"])}</p></details>' for q in radar["faq"])
    pred = prediccion(ctx, radar)
    if pred:
        page.community = True
    page.body = f"""
{cabecera(ctx, radar, hoy)}
{vigilancia(ctx, radar, sec_docs)}
{ventana_y_cita(radar, hoy)}
{historial(radar, prec, hoy)}
{calculadora(radar, prec, hoy)}
{pred}
{bitacora(radar)}
{lo_que_se_sabe(radar)}
<section>
  {section_head("Preguntas frecuentes", "Dudas sobre GTA VI en PC")}
  <div class="faq-list">{faq}</div>
</section>
"""
    page.jsonld = [{
        "@context": "https://schema.org", "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q["p"], "acceptedAnswer": {"@type": "Answer", "text": q["r"]}}
                       for q in radar["faq"]],
    }]
    return page


def home_card(ctx: Ctx, page: Page, radar: dict, articles: list | None = None) -> str:
    """Tarjeta de la portada: días sin versión de PC (o el anuncio) y las últimas noticias rotando."""
    href = page.rel("gta-6-pc-fecha-de-salida/")
    est = radar["estado"]
    launch = d(radar["lanzamiento_consolas"])
    if est.get("anunciado"):
        cabeza = (f'<div class="hr-state"><b>Anunciado</b><span>{esc(est["titular"])}</span></div>')
    else:
        dias = max(0, (hoy_madrid(ctx.built) - launch).days)
        cabeza = (f'<div class="counter-num"><b data-days-since="{launch.isoformat()}">{dias}</b><span>días</span></div>'
                  f'<p class="counter-sub">sin versión de PC desde que salió en consolas ({esc(fc(launch))})</p>')
    recientes = (articles or [])[:5]
    noticias = ""
    if recientes:
        slides = "".join(
            f'<a class="hr-slide{" is-on" if i == 0 else ""}" href="{page.rel("noticias/" + a.slug + "/")}"'
            f'{"" if i == 0 else " aria-hidden=\"true\" tabindex=\"-1\""}>'
            f'<span class="hr-meta"><span class="hr-tag">{esc(a.tag)}</span>{time_tag(a.date)}</span>'
            f'<b>{esc(a.title)}</b></a>'
            for i, a in enumerate(recientes)
        )
        dots = "".join(
            f'<button type="button" class="hr-dot{" is-on" if i == 0 else ""}" aria-label="Noticia {i + 1} de {len(recientes)}"'
            f'{" aria-current=\"true\"" if i == 0 else ""}></button>'
            for i in range(len(recientes))
        ) if len(recientes) > 1 else ""
        noticias = (f'<div class="hr-news" data-rotate="6000" aria-roledescription="carrusel" aria-label="Últimas noticias">'
                    f'<p class="hr-k"><span class="dot"></span>Últimas noticias</p>'
                    f'<div class="hr-stage" aria-live="polite">{slides}</div>'
                    f'{f"<div class=\"hr-dots\" hidden>{dots}</div>" if dots else ""}</div>')
    return f"""<div class="card counter home-radar">
      <p class="kicker">Esperando GTA VI en PC</p>
      {cabeza}
      {noticias}
      <div class="hr-links"><a class="more" href="{href}">Ver el radar →</a><a class="more" href="{page.rel("noticias/")}">Todas las noticias →</a></div>
    </div>"""
