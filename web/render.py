"""Plantillas HTML de NEXORIDA VI. Todo texto que entra aquí se escapa con esc()."""
from __future__ import annotations

import html
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .data import (PORTWATCH, Article, Project, Tracker, fecha_corta, fecha_larga, parse_dt, pct,
                   safe_source_url)


def esc(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


@dataclass
class Ctx:
    site: dict
    built: datetime
    tracker: Tracker

    @property
    def base(self) -> str:
        return self.site["base_url"].rstrip("/")


class Page:
    """Una página: su ruta pública ('' = portada, 'ports/' = /ports/) y su HTML."""

    def __init__(self, path: str, title: str, description: str, body: str, *,
                 jsonld: list[dict] | None = None, og_type: str = "website", nav: str = "",
                 noindex: bool = False, abs_base: str | None = None):
        self.path, self.title, self.description = path, title, description
        self.body, self.jsonld, self.og_type, self.nav, self.noindex = body, jsonld or [], og_type, nav, noindex
        # La 404 se sirve en cualquier ruta: sus enlaces tienen que ser absolutos.
        self.abs_base = abs_base

    @property
    def depth(self) -> int:
        return self.path.count("/")

    def rel(self, target: str) -> str:
        if self.abs_base:
            return f"{self.abs_base}/{target}"
        up = "../" * self.depth
        return (up + target) or "./"


# ---------------------------------------------------------------- piezas


NAV = [
    ("gta-6-pc-fecha-de-salida/", "Radar PC", "radar"),
    ("ports/", "Ports", "ports"),
    ("noticias/", "Noticias", "noticias"),
    ("seguridad/", "Seguridad", "seguridad"),
    ("requisitos-gta-6-pc/", "Requisitos", "requisitos"),
]

LOGO = (
    '<svg class="logo-mark" viewBox="0 0 32 32" aria-hidden="true">'
    '<defs><linearGradient id="lg" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#ff4fa3"/><stop offset=".55" stop-color="#8b5cf6"/>'
    '<stop offset="1" stop-color="#22d3ee"/></linearGradient></defs>'
    '<rect x="2" y="2" width="28" height="28" rx="9" fill="url(#lg)"/>'
    '<path d="M10 22V10h2.6l6.8 8V10H22v12h-2.6l-6.8-8v8z" fill="#0b0a12"/></svg>'
)

ICON_X = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M17.8 3h3.1l-6.8 7.7L22 21h-6.2l-4.9-6.3L5.3 21H2.2'
          'l7.3-8.3L2 3h6.4l4.4 5.8zm-1.1 16.2h1.7L7.4 4.7H5.6z"/></svg>')
ICON_DISCORD = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M19.6 5.3A17 17 0 0 0 15.4 4l-.5 1.1a15.7 15.7 0 0 0-5.8 0L8.6 4'
                'a17 17 0 0 0-4.2 1.3C1.8 9.3 1 13.2 1.4 17a17 17 0 0 0 5.2 2.6l1.1-1.8c-.6-.2-1.2-.5-1.7-.8l.4-.3a12.2 12.2 0 0 0 11.2 0l.4.3'
                'c-.5.3-1.1.6-1.7.8l1.1 1.8a17 17 0 0 0 5.2-2.6c.5-4.4-.8-8.3-3-11.7M8.5 14.7c-1 0-1.9-1-1.9-2.1s.8-2.1 1.9-2.1 1.9 1 1.9 2.1'
                '-.8 2.1-1.9 2.1m7 0c-1 0-1.9-1-1.9-2.1s.8-2.1 1.9-2.1 1.9 1 1.9 2.1-.8 2.1-1.9 2.1"/></svg>')
ICON_CHECK = ('<svg viewBox="0 0 20 20" aria-hidden="true"><path fill="currentColor" d="M10 1.7 12.3 3l2.6-.2 1 2.4 2.2 1.4-.6 2.6.6 2.6'
              '-2.2 1.4-1 2.4-2.6-.2L10 18.3 7.7 17l-2.6.2-1-2.4-2.2-1.4.6-2.6-.6-2.6 2.2-1.4 1-2.4 2.6.2zM8.8 13.2l5-5-1.2-1.2-3.8 3.8'
              '-1.6-1.6L6 10.4z"/></svg>')


def social_buttons(ctx: Ctx, cls: str = "") -> str:
    out = []
    if ctx.site.get("x"):
        out.append(f'<a class="btn btn-ghost {cls}" href="{esc(ctx.site["x"])}" rel="noopener" target="_blank">{ICON_X}<span>Síguenos en X</span></a>')
    if ctx.site.get("discord"):
        out.append(f'<a class="btn btn-discord {cls}" href="{esc(ctx.site["discord"])}" rel="noopener" target="_blank">{ICON_DISCORD}<span>Únete al Discord</span></a>')
    return "".join(out)


def hace(delta_s: float) -> str:
    """Texto relativo en español; app.js lo recalcula con la hora del visitante."""
    s = max(0, int(delta_s))
    if s < 60:
        return "hace unos segundos"
    if s < 3600:
        return f"hace {s // 60} min"
    if s < 86400:
        return f"hace {s // 3600} h"
    d = s // 86400
    return f"hace {d} día{'s' if d != 1 else ''}"


def live_pill(ctx: Ctx, cls: str = "") -> str:
    """Circulito verde: cuándo cambiaron por última vez los datos de los ports (campo 'updated' de PortWatch)."""
    built = ctx.built
    src = ctx.tracker.updated or built
    title = (f"Datos de los ports actualizados el {fecha_corta(src)} a las {src:%H:%M} UTC · "
             f"comprobado por última vez el {fecha_corta(built)} a las {built:%H:%M} UTC")
    return (f'<span class="live {cls}" data-updated="{src.isoformat()}" title="{esc(title)}">'
            f'<i aria-hidden="true"></i><span>Actualizado <b>{esc(hace((built - src).total_seconds()))}</b></span></span>')


def layout(ctx: Ctx, page: Page) -> str:
    url = f"{ctx.base}/{page.path}"
    title = page.title if page.path == "" else f"{page.title} · {ctx.site['nombre']}"
    nav = "".join(
        f'<a href="{page.rel(href)}"{" aria-current=\"page\"" if key == page.nav else ""}>{esc(label)}</a>'
        for href, label, key in NAV
    )
    jsonld = "".join(
        f'<script type="application/ld+json">{json.dumps(j, ensure_ascii=False).replace("</", "<\\/")}</script>'
        for j in page.jsonld
    )
    updated = ctx.tracker.updated
    robots = '<meta name="robots" content="noindex">' if page.noindex else ""
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="strict-origin-when-cross-origin">
<title>{esc(title)}</title>
<meta name="description" content="{esc(page.description)}">
<link rel="canonical" href="{esc(url)}">
{robots}
<meta name="theme-color" content="#07060d">
<meta property="og:site_name" content="{esc(ctx.site['nombre'])}">
<meta property="og:locale" content="es_ES">
<meta property="og:type" content="{esc(page.og_type)}">
<meta property="og:title" content="{esc(page.title)}">
<meta property="og:description" content="{esc(page.description)}">
<meta property="og:url" content="{esc(url)}">
<meta property="og:image" content="{esc(ctx.base)}/static/og.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@NEXORIAVI">
<link rel="icon" href="{page.rel('static/favicon.svg')}" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="{esc(ctx.site['nombre'])} · Noticias" href="{page.rel('feed.xml')}">
<link rel="stylesheet" href="{page.rel('static/style.css')}">
<script src="{page.rel('static/app.js')}" defer></script>
{jsonld}
</head>
<body>
<div class="aurora" aria-hidden="true"><i></i><i></i><i></i></div>
<a class="skip" href="#main">Saltar al contenido</a>
<header class="topbar">
  <div class="wrap topbar-in">
    <a class="brand" href="{page.rel('')}">{LOGO}<span>NEXORIDA <b>VI</b></span></a>
    <nav class="nav" aria-label="Principal">{nav}</nav>
    <div class="topbar-cta">{live_pill(ctx)}{social_buttons(ctx, "btn-sm")}</div>
  </div>
</header>
<main id="main" class="wrap">
{page.body}
</main>
<footer class="footer">
  <div class="wrap footer-in">
    <div>
      <a class="brand" href="{page.rel('')}">{LOGO}<span>NEXORIDA <b>VI</b></span></a>
      <p class="muted">{esc(ctx.site['lema'])}. Web de fans, no afiliada a Rockstar Games ni a Take-Two Interactive.
      Grand Theft Auto y GTA son marcas de sus propietarios.</p>
      <p class="muted small">No enlazamos ni alojamos descargas, ejecutables, repositorios de ports ni material filtrado.
      Datos de ports: <a href="{PORTWATCH}" rel="noopener" target="_blank">PortWatch VI</a>{f" (actualizados {esc(fecha_corta(updated))}, {updated:%H:%M} UTC)" if updated else ""}.</p>
    </div>
    <div class="footer-links">
      <a href="{page.rel('gta-6-pc-fecha-de-salida/')}">¿Cuándo sale en PC?</a>
      <a href="{page.rel('ports/')}">Clasificación de ports</a>
      <a href="{page.rel('noticias/')}">Noticias</a>
      <a href="{page.rel('seguridad/')}">Evita estafas</a>
      <a href="{page.rel('acerca/')}">Quiénes somos y aviso legal</a>
      <a href="{page.rel('feed.xml')}">RSS</a>
    </div>
  </div>
</footer>
</body>
</html>
"""


def badge_verified(p: Project) -> str:
    if p.verified:
        return f'<span class="badge badge-ok" title="Verificado por PortWatch">{ICON_CHECK}Verificado</span>'
    return '<span class="badge" title="Datos que publica el propio proyecto">Sin verificar</span>'


def scorebar(score: float, big: bool = False) -> str:
    w = max(0.0, min(100.0, score))
    return (f'<div class="bar{" bar-big" if big else ""}" role="img" aria-label="{esc(pct(score))} en la escala de PortWatch">'
            f'<span style="--w:{w:.1f}%"></span><em class="bar-mark" title="Jugable (50 %)"></em></div>')


def fmt_fps(fps) -> str:
    if not fps:
        return "—"
    return (f"{fps:g}" if fps == int(fps) else f"{fps:.1f}".replace(".", ",")) + " fps"


def time_tag(dt: datetime | None, long: bool = False) -> str:
    if not dt:
        return "—"
    return f'<time datetime="{dt.isoformat()}">{esc(fecha_larga(dt) if long else fecha_corta(dt))}</time>'


def section_head(kicker: str, title: str, more: tuple[str, str] | None = None) -> str:
    link = f'<a class="more" href="{more[0]}">{esc(more[1])} →</a>' if more else ""
    return f'<div class="sec-head"><div><p class="kicker">{esc(kicker)}</p><h2>{esc(title)}</h2></div>{link}</div>'


def history_chart(history: list[dict]) -> str:
    """Gráfico SVG del porcentaje del líder por día."""
    if len(history) < 2:
        return ""
    W, H, L, R, T, B = 640, 220, 36, 12, 14, 30
    n = len(history)
    xs = [L + i * (W - L - R) / (n - 1) for i in range(n)]
    ys = [T + (100 - h["leader"]) * (H - T - B) / 100 for h in history]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    area = f"{xs[0]:.1f},{H - B} " + line + f" {xs[-1]:.1f},{H - B}"
    grid = "".join(
        f'<line x1="{L}" x2="{W - R}" y1="{T + (100 - v) * (H - T - B) / 100:.1f}" y2="{T + (100 - v) * (H - T - B) / 100:.1f}" class="g{" g50" if v == 50 else ""}"/>'
        f'<text x="{L - 6}" y="{T + (100 - v) * (H - T - B) / 100 + 4:.1f}" class="ax" text-anchor="end">{v}</text>'
        for v in (0, 25, 50, 75, 100)
    )
    dots = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4"><title>{esc(fecha_corta(h["date"]))}: {esc(pct(h["leader"]))} ({esc(h["leader_name"])})</title></circle>'
        f'<text x="{x:.1f}" y="{H - 10}" class="ax" text-anchor="middle">{h["date"].day}/{h["date"].month}</text>'
        for x, y, h in zip(xs, ys, history)
    )
    last = history[-1]
    return f"""<figure class="chart card">
<figcaption><b>Así ha subido el proyecto líder</b><span class="muted"> · % en la escala de PortWatch, por día</span></figcaption>
<svg viewBox="0 0 {W} {H}" role="img" aria-label="Del {esc(pct(history[0]['leader']))} el {esc(fecha_corta(history[0]['date']))} al {esc(pct(last['leader']))} el {esc(fecha_corta(last['date']))}">
<defs><linearGradient id="ga" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff4fa3" stop-opacity=".45"/><stop offset="1" stop-color="#8b5cf6" stop-opacity="0"/></linearGradient>
<linearGradient id="gl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#ff4fa3"/></linearGradient></defs>
{grid}<polygon points="{area}" fill="url(#ga)"/><polyline points="{line}" class="ln"/><g class="dots">{dots}</g>
</svg>
</figure>"""


def ranking_table(page: Page, rows: list[Project], show_rank: bool = True, limit: int | None = None) -> str:
    rows = rows[:limit] if limit else rows
    trs = []
    for p in rows:
        rank = f'<td class="rk">{p.rank or "·"}</td>' if show_rank else ""
        trs.append(
            f'<tr>{rank}<td><a class="pname" href="{page.rel("ports/" + p.slug + "/")}">{esc(p.name)}</a>'
            f'<span class="sub">{esc(p.reached_es)}{" · " + esc(", ".join(p.gpu)) if p.gpu else ""}</span></td>'
            f'<td class="sc"><b>{esc(pct(p.score))}</b>{scorebar(p.score)}</td>'
            f'<td class="num">{esc(fmt_fps(p.fps))}</td><td>{badge_verified(p)}</td></tr>'
        )
    head = '<th scope="col">#</th>' if show_rank else ""
    return (f'<div class="table-wrap card"><table class="rank"><thead><tr>{head}<th scope="col">Proyecto</th>'
            f'<th scope="col">Progreso</th><th scope="col">FPS</th><th scope="col">Estado</th></tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table></div>')


def article_card(page: Page, a: Article) -> str:
    return (f'<a class="card news-card" href="{page.rel("noticias/" + a.slug + "/")}">'
            f'<span class="chip">{esc(a.tag)}</span><h3>{esc(a.title)}</h3><p>{esc(a.lead)}</p>'
            f'<span class="meta">{time_tag(a.date)}</span></a>')


def days_between(a: datetime, b: datetime) -> int:
    return (b.date() - a.date()).days


def precedentes(radar: dict) -> list[dict]:
    launch = parse_dt(radar["lanzamiento_consolas"])
    out = []
    for p in radar["precedentes"]:
        c, pc = parse_dt(p["consola"]), parse_dt(p["pc"])
        gap = days_between(c, pc)
        out.append({"juego": p["juego"], "consola": c, "pc": pc, "dias": gap,
                    "meses": round(gap / 30.44), "proyeccion": launch + timedelta(days=gap)})
    return out


def mes_anio(dt: datetime) -> str:
    return fecha_larga(dt).split(" de ", 1)[1]


# ---------------------------------------------------------------- páginas


def page_home(ctx: Ctx, radar: dict, articles: list[Article]) -> Page:
    t = ctx.tracker
    page = Page("", f"{ctx.site['nombre']}: ¿cuándo sale GTA VI en PC?", ctx.site["descripcion"], "")
    launch = parse_dt(radar["lanzamiento_consolas"])
    days = days_between(launch, ctx.built)
    lead, over = t.leader, t.overall
    est = radar["estado"]

    leader_card = ""
    if lead:
        leader_card = f"""<a class="card glow lead-card" href="{page.rel('ports/' + lead.slug + '/')}">
  <div class="lead-top"><p class="kicker">Líder de los ports</p>{live_pill(ctx, "live-sm")}</div>
  <div class="lead-top"><h3>{esc(lead.name)}</h3>{badge_verified(lead)}</div>
  <div class="big-num">{esc(pct(lead.score))}</div>
  {scorebar(lead.score, big=True)}
  <dl class="facts"><div><dt>Fase</dt><dd>{esc(lead.reached_es)}</dd></div><div><dt>Rendimiento</dt><dd>{esc(fmt_fps(lead.fps))}</dd></div>
  <div><dt>Gráfica</dt><dd>{esc(", ".join(lead.gpu) or "—")}</dd></div></dl>
  {f'<p class="small muted">Contando builds privadas, el más avanzado es <b>{esc(over.name)}</b> con {esc(pct(over.score))}.</p>' if over and over.id != lead.id else ''}
</a>"""

    news = "".join(article_card(page, a) for a in articles[:3])
    pw_news = "".join(
        f'<li><a href="{esc(n.url)}" rel="noopener" target="_blank" lang="en">{esc(n.title)}</a><span class="meta">{time_tag(n.date)}</span></li>'
        for n in t.news[:5]
    )

    body = f"""
<section class="hero">
  <div class="hero-copy">
    <p class="kicker"><span class="dot"></span>Radar del PC · revisado {esc(fecha_corta(parse_dt(est['revisado'])))}</p>
    <h1>¿Cuándo sale GTA VI en PC? <span class="grad">{esc(est['titulo'])}.</span></h1>
    <p class="lead">{esc(est['resumen'])}</p>
    <div class="cta-row"><a class="btn btn-primary" href="{page.rel('gta-6-pc-fecha-de-salida/')}">Ver el radar del PC</a>{social_buttons(ctx)}</div>
  </div>
  <div class="hero-side">
    <div class="card counter">
      <p class="kicker">GTA VI en consolas desde el {esc(fecha_corta(launch))}</p>
      <div class="counter-num"><b data-days-since="{launch.date().isoformat()}">{days}</b><span>días esperando la versión de PC</span></div>
      <p class="small muted">Rockstar tardó 7 meses con GTA IV, 12 con Red Dead Redemption 2 y 19 con GTA V.</p>
    </div>
    {leader_card}
  </div>
</section>

<section class="stats">
  <div class="card stat"><b>{t.counts['tracked']}</b><span>ports seguidos</span></div>
  <div class="card stat"><b>{t.counts['playable']}</b><span>ya son jugables</span></div>
  <div class="card stat"><b>{t.counts['verified']}</b><span>verificados por PortWatch</span></div>
  <div class="card stat"><b>{t.counts['nuked']}</b><span>retirados (DMCA o cierre)</span></div>
</section>

<section>
  {section_head("La escena de los ports", "Clasificación de PortWatch VI", (page.rel("ports/"), "Ver todos"))}
  {ranking_table(page, t.ranking, limit=5)}
  <p class="small muted note">El % mide lo cerca que está cada proyecto de jugar GTA VI entero en PC (jugable = 50 %), con la fórmula pública de PortWatch VI. No son versiones oficiales y aquí no se enlaza ninguna.</p>
</section>

<section>
  {section_head("NEXORIDA VI", "Últimas noticias", (page.rel("noticias/"), "Todas las noticias"))}
  <div class="grid-3">{news}</div>
</section>

<section class="split">
  <div class="card warn">
    <p class="kicker">Seguridad</p>
    <h2>No existe ninguna descarga de GTA VI para PC</h2>
    <p>Los «instaladores», cracks y vídeos virales que prometen GTA VI en PC son estafas o malware. Ningún proyecto serio ofrece el juego.</p>
    <a class="btn btn-ghost" href="{page.rel('seguridad/')}">Cómo detectar las estafas</a>
  </div>
  <div class="card">
    <p class="kicker">En inglés · PortWatch VI</p>
    <h2>Lo último de la fuente</h2>
    <ul class="link-list">{pw_news}</ul>
  </div>
</section>
"""
    page.body = body
    page.jsonld = [{
        "@context": "https://schema.org", "@type": "WebSite", "name": ctx.site["nombre"],
        "url": ctx.base + "/", "inLanguage": "es", "description": ctx.site["descripcion"],
    }]
    return page


TIPO = {
    "confirmado": ("Confirmado", "ok"),
    "rumor": ("Rumor", "rumor"),
    "contexto": ("Contexto", "info"),
    "opinion": ("Opinión", "info"),
    "falso": ("Falso", "bad"),
}


def page_radar(ctx: Ctx, radar: dict) -> Page:
    page = Page("gta-6-pc-fecha-de-salida/", "GTA VI para PC: fecha de salida y lo que hay confirmado",
                "¿Cuándo sale GTA VI en PC? Lo confirmado, los rumores y lo falso, con fuentes. "
                "Rockstar aún no ha anunciado la versión de PC.", "", nav="radar")
    est = radar["estado"]
    items = []
    for it in radar["items"]:
        label, cls = TIPO.get(it["tipo"], ("Dato", "info"))
        src = it.get("fuente") or {}
        url = safe_source_url(src.get("url"))
        fuente = f'<a href="{esc(url)}" rel="noopener" target="_blank">{esc(src.get("nombre"))}</a>' if url else esc(src.get("nombre", ""))
        fecha = time_tag(parse_dt(it.get("fecha"))) if it.get("fecha") else ""
        items.append(f"""<li class="card tl tl-{cls}"><span class="tag tag-{cls}">{label}</span>
<h3>{esc(it['titulo'])}</h3><p>{esc(it['texto'])}</p><p class="meta">{fecha}{" · " if fecha else ""}Fuente: {fuente}</p></li>""")

    prec = precedentes(radar)
    rows = "".join(
        f'<tr><th scope="row">{esc(p["juego"])}</th><td>{time_tag(p["consola"])}</td><td>{time_tag(p["pc"])}</td>'
        f'<td class="num">{p["meses"]} meses</td><td>{esc(mes_anio(p["proyeccion"]))}</td></tr>'
        for p in prec
    )
    faq = "".join(f'<details class="card faq"><summary>{esc(q["p"])}</summary><p>{esc(q["r"])}</p></details>' for q in radar["faq"])

    page.body = f"""
<section class="page-head">
  <p class="kicker"><span class="dot"></span>Radar del PC · revisado {esc(fecha_corta(parse_dt(est['revisado'])))}</p>
  <h1>GTA VI para PC: <span class="grad">{esc(est['titulo'].lower())}</span></h1>
  <p class="lead">{esc(est['resumen'])}</p>
</section>

<section>
  {section_head("Qué se sabe", "Confirmado, rumores y falsos")}
  <ul class="timeline">{"".join(items)}</ul>
</section>

<section>
  {section_head("Si se repite la historia", "Cuánto tardó Rockstar en sacar sus juegos en PC")}
  <div class="table-wrap card"><table class="rank">
    <thead><tr><th scope="col">Juego</th><th scope="col">Consolas</th><th scope="col">PC</th><th scope="col">Espera</th><th scope="col">Aplicado a GTA VI</th></tr></thead>
    <tbody>{rows}</tbody>
  </table></div>
  <p class="small muted note">La última columna solo suma la misma espera al 19 de noviembre de 2026. Es una cuenta, no una predicción.</p>
</section>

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


def page_ports(ctx: Ctx) -> Page:
    t = ctx.tracker
    page = Page("ports/", "Ports de GTA VI para PC: clasificación en directo",
                "Clasificación de los proyectos que intentan ejecutar GTA VI en PC, con el % de PortWatch VI, "
                "fps y verificación. En español, sin enlaces a descargas.", "", nav="ports")
    private = ranking_table(page, sorted(t.private, key=lambda p: -p.score), show_rank=False) if t.private else ""
    nuked = "".join(
        f'<li><a href="{page.rel("ports/" + p.slug + "/")}">{esc(p.name)}</a><span class="meta">retirado el {time_tag(p.nuked_at)}</span></li>'
        for p in t.nuked
    )
    page.body = f"""
<section class="page-head">
  <p class="kicker">{live_pill(ctx)}<span>Datos de PortWatch VI</span></p>
  <h1>Ports de GTA VI para PC: <span class="grad">la clasificación</span></h1>
  <p class="lead">Tras la filtración de una versión de Xbox Series, decenas de proyectos intentan que GTA VI funcione en PC.
  Aquí tienes su progreso en español, con la misma escala que PortWatch VI. No son versiones oficiales y no enlazamos ninguna.</p>
</section>

<section>
  {section_head("Código público", "Clasificación oficial de PortWatch")}
  {ranking_table(page, t.ranking)}
</section>

{history_chart(t.history)}

<section>
  {section_head("Sin código público", "Builds privadas")}
  <p class="muted">Grupos que enseñan avances en vídeo o directo pero no publican su código. PortWatch las sigue, pero no entran en la clasificación.</p>
  {private}
</section>

<section class="split">
  <div class="card">
    <p class="kicker">Cómo se calcula</p>
    <h2>¿Qué significa el %?</h2>
    <p>Hasta el <b>50 %</b> es una escalera: trabajo previo (hasta 10 %), el ejecutable arranca (10 %), primeros fotogramas (20 %), menú (30 %), dentro del mundo (40 %) y jugable (50 %).</p>
    <p>La otra mitad suma <b>historia</b> (35 %), <b>gráficos</b> (25 %), <b>rendimiento</b> (20 %, con 30 fps como máximo) y <b>estabilidad</b> (20 %).</p>
    <a class="more" href="{page.rel('noticias/que-significa-porcentaje-portwatch/')}">Explicación completa →</a>
  </div>
  <div class="card">
    <p class="kicker">Retirados</p>
    <h2>Proyectos que ya no están</h2>
    <p class="muted">Por avisos DMCA de Take-Two o porque sus autores los cerraron. Avisos DMCA registrados por PortWatch: {t.dmca_notices}.</p>
    <ul class="link-list">{nuked or '<li class="muted">Ninguno por ahora.</li>'}</ul>
  </div>
</section>
"""
    page.jsonld = [{
        "@context": "https://schema.org", "@type": "ItemList", "name": "Clasificación de ports de GTA VI para PC",
        "itemListElement": [{"@type": "ListItem", "position": p.rank, "name": p.name,
                             "url": f"{ctx.base}/ports/{p.slug}/"} for p in t.ranking],
    }]
    return page


def page_project(ctx: Ctx, p: Project) -> Page:
    t = ctx.tracker
    tipo = "build privada (sin código público)" if p.private else "proyecto con código público"
    estado = (f"retirado el {fecha_larga(p.nuked_at)}" if p.nuked and p.nuked_at else "retirado") if p.nuked else "activo"
    desc = (f"{p.name}: {pct(p.score)} en PortWatch VI, fase «{p.reached_es}», {fmt_fps(p.fps)}. "
            f"Estado del port de GTA VI para PC, en español.")
    page = Page(f"ports/{p.slug}/", f"{p.name}: estado del port de GTA VI para PC", desc, "", nav="ports")
    intro = (f"{esc(p.name)} es un {tipo} que intenta ejecutar GTA VI en PC. Según PortWatch VI está en la fase "
             f"«{esc(p.reached_es)}» con un {esc(pct(p.score))}. Estado: {esc(estado)}.")
    metodo = f'<div><dt>Método</dt><dd>{esc(p.approach_es[:1].upper() + p.approach_es[1:])}</dd></div>' if p.approach_es else ""
    quality = ""
    if p.playable:
        quality = f"""<div class="card"><p class="kicker">Calidad (solo cuenta a partir de jugable)</p>
<dl class="facts facts-col"><div><dt>Historia</dt><dd>{esc(p.story_es)}</dd></div><div><dt>Gráficos</dt><dd>{esc(p.render_es)}</dd></div>
<div><dt>Estabilidad</dt><dd>{esc(p.stability_es)}</dd></div><div><dt>Rendimiento</dt><dd>{esc(fmt_fps(p.fps))}</dd></div></dl></div>"""
    based = ""
    if p.based_on:
        names = {q.id: q for q in t.projects}
        links = ", ".join(
            f'<a href="{page.rel("ports/" + names[b].slug + "/")}">{esc(names[b].name)}</a>' if b in names else esc(b)
            for b in p.based_on
        )
        based = f'<p>Se basa en: {links}.</p>'
    rank = f"#{p.rank} de la clasificación pública" if p.rank else ("Build privada: no entra en la clasificación" if p.private else "Fuera de la clasificación")
    page.body = f"""
<nav class="crumbs" aria-label="Migas"><a href="{page.rel('ports/')}">Ports</a> / <span>{esc(p.name)}</span></nav>
<section class="page-head">
  <p class="kicker"><span class="dot"></span>{esc(rank)}</p>
  <h1>{esc(p.name)}</h1>
  <p>{live_pill(ctx)}</p>
  <p class="lead">{intro}</p>
</section>
<section class="split">
  <div class="card glow">
    <div class="lead-top"><p class="kicker">Progreso en la escala de PortWatch</p>{badge_verified(p)}</div>
    <div class="big-num">{esc(pct(p.score))}</div>
    {scorebar(p.score, big=True)}
    <dl class="facts"><div><dt>Fase</dt><dd>{esc(p.reached_es)}</dd></div><div><dt>FPS</dt><dd>{esc(fmt_fps(p.fps))}</dd></div>
    <div><dt>Gráfica</dt><dd>{esc(", ".join(p.gpu) or "—")}</dd></div><div><dt>Revisado</dt><dd>{time_tag(p.assessed_at)}</dd></div>{metodo}</dl>
  </div>
  {quality or '<div class="card"><p class="kicker">Calidad</p><p class="muted">La historia, los gráficos y la estabilidad solo se puntúan cuando el proyecto llega a jugable.</p></div>'}
</section>
<section class="card prose">
  <p>{esc(p.verification_es)}.{' Las cifras las publica el propio proyecto y PortWatch no las ha comprobado.' if not p.verified else ''}</p>
  {based}
  <p class="small muted">NEXORIDA VI no enlaza el código, los vídeos ni las pruebas de ningún port. La ficha completa, en inglés, está en
  <a href="{PORTWATCH}" rel="noopener" target="_blank">PortWatch VI</a>.</p>
</section>
"""
    return page


def page_news_index(ctx: Ctx, articles: list[Article]) -> Page:
    page = Page("noticias/", "Noticias de GTA VI en PC", "Noticias de GTA VI para PC y de la escena de los ports, en español y con fuentes.",
                "", nav="noticias")
    page.body = f"""
<section class="page-head"><p class="kicker"><span class="dot"></span>NEXORIDA VI</p>
<h1>Noticias de <span class="grad">GTA VI en PC</span></h1>
<p class="lead">Lo importante de la versión de PC y de los ports, resumido en español y siempre con su fuente.</p></section>
<section><div class="grid-3">{"".join(article_card(page, a) for a in articles)}</div></section>
"""
    return page


def page_article(ctx: Ctx, a: Article) -> Page:
    page = Page(f"noticias/{a.slug}/", a.title, a.lead, "", nav="noticias", og_type="article")
    body = "".join(f"<p>{esc(par)}</p>" for par in a.body)
    sources = "".join(f'<li><a href="{esc(u)}" rel="noopener" target="_blank">{esc(n)}</a></li>' for n, u in a.sources)
    page.body = f"""
<nav class="crumbs" aria-label="Migas"><a href="{page.rel('noticias/')}">Noticias</a> / <span>{esc(a.tag)}</span></nav>
<article class="article">
  <header><span class="chip">{esc(a.tag)}</span><h1>{esc(a.title)}</h1><p class="lead">{esc(a.lead)}</p>
  <p class="meta">{time_tag(a.date, long=True)} · NEXORIDA VI</p></header>
  <div class="card prose">{body}
  {f'<h2>Fuentes</h2><ul>{sources}</ul>' if sources else ''}</div>
</article>
"""
    page.jsonld = [{
        "@context": "https://schema.org", "@type": "NewsArticle", "headline": a.title, "description": a.lead,
        "datePublished": a.date.isoformat(), "inLanguage": "es",
        "author": {"@type": "Organization", "name": ctx.site["nombre"]},
        "publisher": {"@type": "Organization", "name": ctx.site["nombre"]},
        "mainEntityOfPage": f"{ctx.base}/noticias/{a.slug}/",
    }]
    return page


def page_security(ctx: Ctx) -> Page:
    t = ctx.tracker
    page = Page("seguridad/", "Estafas de GTA VI para PC: cómo detectarlas",
                "No existe ninguna descarga de GTA VI para PC. Los instaladores, cracks y vídeos virales son estafas o malware. Cómo reconocerlos.",
                "", nav="seguridad")
    flagged = "".join(
        f'<li class="card"><h3>{esc(title)}</h3><p>{esc(text)}</p>{f"<span class=\"chip chip-warn\">{esc(label)}</span>" if label else ""}</li>'
        for title, text, label in t.flagged
    )
    page.body = f"""
<section class="page-head"><p class="kicker"><span class="dot dot-warn"></span>Seguridad</p>
<h1>No existe ninguna descarga de <span class="grad">GTA VI para PC</span></h1>
<p class="lead">Rockstar no ha lanzado GTA VI en PC y ningún proyecto serio de la comunidad ofrece el juego. Si algo promete lo contrario, es una estafa.</p></section>

<section class="split">
  <div class="card warn"><p class="kicker">Señales de alarma</p><h2>Huye si te piden…</h2>
  <ul class="checks bad">
    <li>Descargar un «instalador», un .exe o un «crack» de GTA VI para PC.</li>
    <li>Desactivar el antivirus o Windows Defender «para que funcione».</li>
    <li>Iniciar sesión con tu cuenta de Rockstar, Steam, Epic o Discord en una web rara.</li>
    <li>Pagar o completar encuestas para «desbloquear» la descarga.</li>
    <li>Fiarte de un vídeo viral sin ninguna fuente que lo verifique.</li>
  </ul></div>
  <div class="card"><p class="kicker">Qué hacer</p><h2>Cómo protegerte</h2>
  <ul class="checks ok">
    <li>La versión oficial de PC, cuando exista, se anunciará en la web de Rockstar y saldrá en tiendas conocidas.</li>
    <li>Sigue el estado real en el <a href="{page.rel('gta-6-pc-fecha-de-salida/')}">radar del PC</a>.</li>
    <li>Si ya ejecutaste algo sospechoso: cambia tus contraseñas desde otro dispositivo, activa la verificación en dos pasos y analiza el PC.</li>
    <li>Ante la duda, pregunta en nuestra comunidad antes de descargar nada.</li>
  </ul></div>
</section>

<section>
  {section_head("Detectado por PortWatch VI", "Estafas que circulan ahora mismo")}
  <ul class="grid-3 plain">{flagged}</ul>
  <p class="small muted note">Lista basada en los avisos de <a href="{PORTWATCH}" rel="noopener" target="_blank">PortWatch VI</a>. No enlazamos ninguno de estos sitios.</p>
</section>
"""
    return page


def page_requisitos(ctx: Ctx, radar: dict) -> Page:
    t = ctx.tracker
    page = Page("requisitos-gta-6-pc/", "Requisitos de GTA VI para PC: lo que se sabe",
                "Rockstar no ha publicado los requisitos de GTA VI para PC. Qué se sabe, qué es estimación y qué hardware usan los ports.",
                "", nav="requisitos")
    alive = [p for p in t.projects if p.tier == "tracked" and not p.nuked and p.playable]
    amd = sum(1 for p in alive if "AMD" in p.gpu)
    nv = sum(1 for p in alive if "NVIDIA" in p.gpu)
    best_amd = max((p for p in alive if "AMD" in p.gpu), key=lambda p: p.score, default=None)
    best_nv = max((p for p in alive if "NVIDIA" in p.gpu), key=lambda p: p.score, default=None)

    def best(p):
        return f'<a href="{page.rel("ports/" + p.slug + "/")}">{esc(p.name)}</a> ({esc(pct(p.score))}, {esc(fmt_fps(p.fps))})' if p else "—"

    page.body = f"""
<section class="page-head"><p class="kicker"><span class="dot"></span>Requisitos</p>
<h1>Requisitos de GTA VI para PC: <span class="grad">aún no hay oficiales</span></h1>
<p class="lead">Rockstar no ha anunciado la versión de PC, así que tampoco hay requisitos mínimos ni recomendados. Las tablas que circulan son estimaciones.</p></section>

<section class="split">
  <div class="card"><p class="kicker">Confirmado</p><h2>Lo que sí se sabe</h2>
  <ul class="checks ok"><li>GTA VI salió el 19 de noviembre de 2026 solo en PS5 y Xbox Series X|S.</li>
  <li>No hay ficha de PC en ninguna tienda ni requisitos publicados por Rockstar.</li>
  <li>Cuando se anuncien, los tendrás aquí y en el <a href="{page.rel('gta-6-pc-fecha-de-salida/')}">radar del PC</a>.</li></ul></div>
  <div class="card"><p class="kicker">De los ports · no oficial</p><h2>Qué gráficas usan los ports</h2>
  <p>De los {len(alive)} ports que ya son jugables, {amd} funcionan con gráficas AMD y {nv} con NVIDIA.</p>
  <dl class="facts facts-col"><div><dt>Mejor en AMD</dt><dd>{best(best_amd)}</dd></div><div><dt>Mejor en NVIDIA</dt><dd>{best(best_nv)}</dd></div></dl>
  <p class="small muted">Los ports no reflejan cómo irá la versión oficial: traducen un juego hecho para Xbox y todavía van muy lentos.</p></div>
</section>
"""
    return page


def page_about(ctx: Ctx) -> Page:
    page = Page("acerca/", "Quiénes somos y aviso legal",
                "NEXORIDA VI es una web de fans en español sobre GTA VI en PC. Fuentes, política de enlaces y aviso legal.", "")
    page.body = f"""
<section class="page-head"><p class="kicker"><span class="dot"></span>NEXORIDA VI</p><h1>Quiénes somos</h1>
<p class="lead">Una comunidad en español que sigue la llegada de GTA VI a PC: la versión oficial y los proyectos de la comunidad, con datos verificados y sin humo.</p></section>
<section class="card prose">
<h2>Nuestras reglas</h2>
<ul><li><b>Siempre con fuente.</b> Cada dato enlaza a su origen. Lo que no está confirmado, lo decimos.</li>
<li><b>Nada de descargas.</b> No enlazamos ni alojamos el juego, ejecutables, repositorios de ports, vídeos filtrados ni nada que permita obtener el juego.</li>
<li><b>Mismos números que la fuente.</b> Los % de los ports se calculan con la fórmula pública de PortWatch VI.</li></ul>
<h2>Fuentes</h2>
<p>Los datos de los ports vienen de <a href="{PORTWATCH}" rel="noopener" target="_blank">PortWatch VI</a>, que verifica los proyectos y publica su metodología.
Las noticias sobre la versión oficial citan a cada medio en su artículo.</p>
<h2>Aviso legal</h2>
<p>NEXORIDA VI es una web de fans sin relación con Rockstar Games ni con Take-Two Interactive. Grand Theft Auto, GTA y sus logotipos son marcas de sus propietarios.
Si eres titular de derechos y crees que algún contenido de esta web te afecta, escríbenos por X y lo revisaremos.</p>
<p>Esta web no usa cookies ni analítica.</p>
</section>
<div class="cta-row center">{social_buttons(ctx)}</div>
"""
    return page


def page_404(ctx: Ctx) -> Page:
    page = Page("404.html", "Página no encontrada", "Esta página no existe.", "", noindex=True, abs_base=ctx.base)
    page.body = f"""<section class="page-head center"><p class="kicker">Error 404</p><h1>Esta página <span class="grad">no existe</span></h1>
<p class="lead">Puede que se haya movido. Prueba desde la portada.</p><div class="cta-row center"><a class="btn btn-primary" href="{page.rel('')}">Ir a la portada</a></div></section>"""
    return page
