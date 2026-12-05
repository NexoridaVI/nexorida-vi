"""Plantillas HTML de NEXORIDA VI. Todo texto que entra aquí se escapa con esc()."""
from __future__ import annotations

import html
import json
import re
import urllib.parse
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import covers as CV
from . import history as hist_mod
from .data import (PORTWATCH, Article, Project, Tracker, fecha_corta, fecha_larga, parse_dt, pct,
                   safe_social_url, safe_source_url)


def esc(v) -> str:
    return html.escape("" if v is None else str(v), quote=True)


@dataclass
class Ctx:
    site: dict
    built: datetime
    tracker: Tracker
    # Las rellenan page_home()/page_news_index(), que build.py llama antes de maquetar ninguna página:
    # sirven para la franja de «Última hora» y las noticias relacionadas.
    articles: list[Article] = field(default_factory=list)
    history: dict = field(default_factory=dict)   # historial por port (web/history.py)
    lab: object = None                            # web.lab.Lab: la carrera de PortWatch Lab
    removed: list = field(default_factory=list)   # web.lab.Removed: versiones y proyectos retirados
    last_change: datetime | None = None           # último cambio real de las cifras (historial)
    asset_v: str = ""                             # huella de style.css + app.js para saltarse la caché

    @property
    def base(self) -> str:
        return self.site["base_url"].rstrip("/")

    @property
    def adsense(self) -> str | None:
        """ID de cliente de AdSense (ca-pub-…) si los anuncios están activos; si no, None."""
        return adsense_client(self.site)

    @property
    def api(self) -> str | None:
        """URL de la API de comunidad (login con Discord, tablón, aportes) o None si está apagada."""
        return api_url(self.site)

    @property
    def login(self) -> bool:
        """Tablón «Busco grupo» y aportes con login de Discord encendidos."""
        return login_activo(self.site)

    @property
    def adsense_account(self) -> str | None:
        """ID de AdSense para verificar la web (metaetiqueta y ads.txt), aunque los anuncios estén apagados."""
        return adsense_account(self.site)

    @property
    def x_url(self) -> str | None:
        """Perfil de X, solo si «x_activo» está encendido en site.json (apagado: X no aparece en ninguna parte)."""
        if self.site.get("x_activo") is not True:
            return None
        return safe_social_url("x", self.site.get("x"))

    @property
    def x_handle(self) -> str | None:
        m = re.match(r"https://(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/?$", self.x_url or "")
        return "@" + m.group(1) if m else None


class Page:
    """Una página: su ruta pública ('' = portada, 'ports/' = /ports/) y su HTML."""

    def __init__(self, path: str, title: str, description: str, body: str, *,
                 jsonld: list[dict] | None = None, og_type: str = "website", nav: str = "",
                 noindex: bool = False, abs_base: str | None = None,
                 crumbs: list[tuple[str, str]] | None = None, published: datetime | None = None):
        self.path, self.title, self.description = path, title, description
        self.body, self.jsonld, self.og_type, self.nav, self.noindex = body, jsonld or [], og_type, nav, noindex
        # La 404 se sirve en cualquier ruta: sus enlaces tienen que ser absolutos.
        self.abs_base = abs_base
        # Migas para BreadcrumbList: [(nombre, ruta)], sin la portada (se añade sola).
        self.crumbs = crumbs or []
        # Carga comunidad.js (partes interactivas) si la API de comunidad está encendida.
        self.community = False
        self.published = published
        self.og_image: tuple[str, int, int, str] | None = None   # (url absoluta, ancho, alto, alt); por defecto og.png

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
    ("", "Inicio", "inicio"),
    ("comunidad/", "Comunidad", "comunidad"),
    ("noticias/", "Noticias", "noticias"),
    ("ports/", "Ports", "ports"),
    ("gta-6-online/", "GTA 6 Online", "online"),
    ("gta-6-pc-fecha-de-salida/", "Radar PC", "radar"),
    ("seguridad/", "Seguridad", "seguridad"),
]

def logo(uid: str) -> str:
    """Logo en SVG; cada copia en la página necesita su propio id de degradado."""
    return (
        '<svg class="logo-mark" viewBox="0 0 32 32" aria-hidden="true">'
        f'<defs><linearGradient id="lg-{uid}" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#ff4fa3"/><stop offset=".55" stop-color="#8b5cf6"/>'
        '<stop offset="1" stop-color="#22d3ee"/></linearGradient></defs>'
        f'<rect x="2" y="2" width="28" height="28" rx="9" fill="url(#lg-{uid})"/>'
        '<path d="M10 22V10h2.6l6.8 8V10H22v12h-2.6l-6.8-8v8z" fill="#0b0a12"/></svg>'
    )

ICON_X = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M17.8 3h3.1l-6.8 7.7L22 21h-6.2l-4.9-6.3L5.3 21H2.2'
          'l7.3-8.3L2 3h6.4l4.4 5.8zm-1.1 16.2h1.7L7.4 4.7H5.6z"/></svg>')
ICON_DISCORD = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M19.6 5.3A17 17 0 0 0 15.4 4l-.5 1.1a15.7 15.7 0 0 0-5.8 0L8.6 4'
                'a17 17 0 0 0-4.2 1.3C1.8 9.3 1 13.2 1.4 17a17 17 0 0 0 5.2 2.6l1.1-1.8c-.6-.2-1.2-.5-1.7-.8l.4-.3a12.2 12.2 0 0 0 11.2 0l.4.3'
                'c-.5.3-1.1.6-1.7.8l1.1 1.8a17 17 0 0 0 5.2-2.6c.5-4.4-.8-8.3-3-11.7M8.5 14.7c-1 0-1.9-1-1.9-2.1s.8-2.1 1.9-2.1 1.9 1 1.9 2.1'
                '-.8 2.1-1.9 2.1m7 0c-1 0-1.9-1-1.9-2.1s.8-2.1 1.9-2.1 1.9 1 1.9 2.1-.8 2.1-1.9 2.1"/></svg>')
ICON_WA = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 2a10 10 0 0 0-8.6 15.1L2 22l5-1.3A10 10 0 1 0 12 2m0 18.2'
           'a8.2 8.2 0 0 1-4.2-1.2l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2m4.5-6.1c-.2-.1-1.5-.7-1.7-.8s-.4-.1-.6.1-.6.8-.8 1'
           '-.3.2-.5.1a6.7 6.7 0 0 1-3.3-2.9c-.3-.4.3-.4.7-1.4a.5.5 0 0 0 0-.5l-.8-1.9c-.2-.5-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-.9'
           ' 2.2 5.2 5.2 0 0 0 1.1 2.7 11.8 11.8 0 0 0 4.5 4c1.7.7 2.3.8 3.2.6a2.7 2.7 0 0 0 1.8-1.2 2.2 2.2 0 0 0 .1-1.3c0-.1-.2-.2-.4-.3"/></svg>')
ICON_TG = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M21.9 4.3 18.7 19.4c-.2 1-.9 1.3-1.7.8l-4.8-3.6-2.3 2.2'
           'c-.3.3-.5.5-1 .5l.3-4.9 8.9-8c.4-.3-.1-.5-.6-.2l-11 6.9-4.7-1.5c-1-.3-1-1 .2-1.5L20.6 3c.9-.3 1.6.2 1.3 1.3"/></svg>')
ICON_LINK = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
             'd="M10 14a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-1 1M14 10a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l1-1"/></svg>')
ICON_CHECK = ('<svg viewBox="0 0 20 20" aria-hidden="true"><path fill="currentColor" d="M10 1.7 12.3 3l2.6-.2 1 2.4 2.2 1.4-.6 2.6.6 2.6'
              '-2.2 1.4-1 2.4-2.6-.2L10 18.3 7.7 17l-2.6.2-1-2.4-2.2-1.4.6-2.6-.6-2.6 2.2-1.4 1-2.4 2.6.2zM8.8 13.2l5-5-1.2-1.2-3.8 3.8'
              '-1.6-1.6L6 10.4z"/></svg>')


ADSENSE_RE = re.compile(r"ca-pub-\d{16}")
PRIVACY_REVISED = "2026-12-05"   # cambiar a mano al modificar la política de privacidad


LEGAL_FIELDS = ("responsable_nombre", "responsable_nif", "responsable_domicilio", "contacto_email")


def legal_ready(site: dict) -> bool:
    """La LSSI (art. 10) exige identificar al responsable de una web con ingresos: nombre, NIF, domicilio y correo."""
    return all((site.get(k) or "").strip() for k in LEGAL_FIELDS)


API_RE = re.compile(r"(?:http://localhost:\d{2,5})|https://[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")


def api_url(site: dict) -> str | None:
    """API de comunidad. Sin login (pregunta del día y datos del Discord) basta un correo de contacto."""
    u = (site.get("api_url") or "").strip().rstrip("/")
    if not u:
        return None
    if not API_RE.fullmatch(u):
        raise ValueError(f"api_url no válida: {u!r} (debe ser https://dominio, sin ruta)")
    if not (site.get("contacto_email") or "").strip():
        raise ValueError("La comunidad necesita contacto_email en site.json")
    return u


def login_activo(site: dict) -> bool:
    """Login con Discord (tablón y aportes): trata datos personales, así que exige identificar al responsable (RGPD)."""
    if not site.get("comunidad_login"):
        return False
    if not api_url(site):
        raise ValueError("comunidad_login necesita api_url")
    if not legal_ready(site):
        raise ValueError("El login de la comunidad necesita " + ", ".join(LEGAL_FIELDS) + " en site.json (RGPD y LSSI)")
    return True


def adsense_account(site: dict) -> str | None:
    """ID de AdSense válido o None. Solo sirve para verificar la web: no carga anuncios ni cookies."""
    c = (site.get("adsense_client") or "").strip()
    if not c:
        return None
    if not ADSENSE_RE.fullmatch(c):
        raise ValueError(f"adsense_client no válido: {c!r} (debe ser ca-pub- seguido de 16 cifras)")
    return c


def adsense_client(site: dict) -> str | None:
    """ID de AdSense si los anuncios están encendidos («anuncios_activos»); si no, None."""
    c = adsense_account(site)
    if not c or not site.get("anuncios_activos"):
        return None
    if not legal_ready(site):
        raise ValueError("No se activan anuncios sin " + ", ".join(LEGAL_FIELDS) + " en site.json (LSSI)")
    return c


def csp(ctx: "Ctx") -> str:
    if ctx.adsense:
        # AdSense y su aviso de consentimiento cargan scripts, marcos e imágenes de varios dominios de Google.
        return ("default-src 'self'; script-src 'self' 'unsafe-inline' https:; img-src 'self' data: https:; "
                "style-src 'self' 'unsafe-inline'; frame-src https:; connect-src https:; object-src 'none'; "
                "base-uri 'none'; form-action 'none'")
    connect = f"'self' {ctx.api}" if ctx.api else "'none'"
    img = "'self' data: https://cdn.discordapp.com" if ctx.api else "'self' data:"
    return (f"default-src 'self'; img-src {img}; style-src 'self' 'unsafe-inline'; script-src 'self'; "
            f"connect-src {connect}; object-src 'none'; base-uri 'none'; form-action 'none'")


def ads_head(ctx: "Ctx") -> str:
    if not ctx.adsense:
        # Solo verificación: la metaetiqueta no carga nada ni pone cookies.
        acc = ctx.adsense_account
        return f'<meta name="google-adsense-account" content="{esc(acc)}">' if acc else ""
    return (f'<meta name="google-adsense-account" content="{esc(ctx.adsense)}">'
            f'<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={esc(ctx.adsense)}" '
            'crossorigin="anonymous"></script>')


def discord_cta_sm(ctx: "Ctx") -> str:
    """Botón de Discord de la barra superior (X no va arriba para que quepa el menú)."""
    url = safe_social_url("discord", ctx.site.get("discord"))
    if not url:
        return ""
    return (f'<a class="btn btn-discord btn-sm" href="{esc(url)}" rel="noopener" target="_blank" aria-label="Únete al Discord">'
            f'{ICON_DISCORD}<span>Únete al Discord</span></a>')


def x_button(ctx: "Ctx", cls: str = "") -> str:
    url = ctx.x_url
    if not url:
        return ""
    return (f'<a class="btn btn-ghost {cls}" href="{esc(url)}" rel="noopener" target="_blank" aria-label="Síguenos en X">'
            f'{ICON_X}<span>Síguenos en X</span></a>')


def social_buttons(ctx: Ctx, cls: str = "") -> str:
    out = []
    if ctx.x_url:
        out.append(f'<a class="btn btn-ghost {cls}" href="{esc(ctx.x_url)}" rel="noopener" target="_blank" aria-label="Síguenos en X">{ICON_X}<span>Síguenos en X</span></a>')
    if safe_social_url("discord", ctx.site.get("discord")):
        out.append(f'<a class="btn btn-discord {cls}" href="{esc(ctx.site["discord"])}" rel="noopener" target="_blank" aria-label="Únete al Discord">{ICON_DISCORD}<span>Únete al Discord</span></a>')
    return "".join(out)


def nav_state(page: "Page", href: str, key: str) -> str:
    if page.path == href:
        return ' aria-current="page"'
    return ' class="active"' if key == page.nav else ""


def has_page(p: Project) -> bool:
    """build.py genera ficha para los proyectos seguidos y los retirados (mismo criterio que aquí)."""
    return p.tier == "tracked" or p.nuked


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
    """Circulito verde: cuándo cambiaron de verdad las cifras que enseña la web (no cuándo se regeneró)."""
    built = ctx.built
    src = ctx.last_change or ctx.tracker.updated or built
    title = (f"Último cambio real en los datos: {fecha_corta(src)} a las {src:%H:%M} UTC · "
             f"comprobado por última vez el {fecha_corta(built)} a las {built:%H:%M} UTC")
    return (f'<span class="live {cls}" data-updated="{src.isoformat()}" title="{esc(title)}">'
            f'<i aria-hidden="true"></i><span><span class="live-w">Actualizado </span><b>{esc(hace((built - src).total_seconds()))}</b></span></span>')


def layout(ctx: Ctx, page: Page) -> str:
    url = f"{ctx.base}/{page.path}"
    title = page.title if page.path == "" else f"{page.title} | {ctx.site['nombre']}"
    nav = "".join(
        f'<a href="{page.rel(href)}"{nav_state(page, href, key)}>{esc(label)}</a>'
        for href, label, key in NAV
    )
    ld = list(page.jsonld)
    if page.crumbs:
        items = [("Inicio", "")] + page.crumbs
        ld.append({
            "@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i, "name": n, "item": f"{ctx.base}/{p}"}
                                for i, (n, p) in enumerate(items, 1)],
        })
    jsonld = "".join(
        f'<script type="application/ld+json">{json.dumps(j, ensure_ascii=False).replace("</", "<\\/")}</script>'
        for j in ld
    )
    updated = ctx.last_change or ctx.tracker.updated
    robots = '<meta name="robots" content="noindex">' if page.noindex else '<meta name="robots" content="index, follow, max-image-preview:large">'
    handle = ctx.x_handle
    twitter = f'<meta name="twitter:site" content="{esc(handle)}">' if handle else ""
    article_meta = (f'<meta property="article:published_time" content="{page.published.isoformat()}">'
                    if page.published else "")
    og_img = page.og_image or (f"{ctx.base}/static/og.png", 1200, 630, f"{ctx.site['nombre']}: {ctx.site['lema']}")
    latest = ctx.articles[0] if ctx.articles else None
    ticker = ""
    if latest and page.path != f"noticias/{latest.slug}/" and ctx.built - latest.date <= timedelta(hours=72):
        ticker = (f'<div class="ticker"><div class="wrap ticker-in"><span class="ticker-tag"><i></i>Última hora</span>'
                  f'<a href="{page.rel("noticias/" + latest.slug + "/")}">{esc(latest.title)}</a>'
                  f'<span class="ticker-date">{time_tag(latest.date)}</span></div></div>')
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="{csp(ctx)}">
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
<meta property="og:image" content="{esc(og_img[0])}">
<meta property="og:image:width" content="{og_img[1]}">
<meta property="og:image:height" content="{og_img[2]}">
<meta property="og:image:alt" content="{esc(og_img[3])}">
{article_meta}
<meta name="twitter:card" content="summary_large_image">
{twitter}
<link rel="icon" href="{page.rel('static/favicon.svg')}" type="image/svg+xml">
<link rel="apple-touch-icon" href="{page.rel('static/icon-192.png')}">
<link rel="manifest" href="{page.rel('manifest.webmanifest')}">
<link rel="alternate" type="application/rss+xml" title="{esc(ctx.site['nombre'])} · Noticias" href="{page.rel('feed.xml')}">
<link rel="stylesheet" href="{page.rel('static/style.css')}{'?v=' + ctx.asset_v if ctx.asset_v else ''}">
<script src="{page.rel('static/app.js')}{'?v=' + ctx.asset_v if ctx.asset_v else ''}"></script>
{f'<script src="{page.rel("static/comunidad.js")}{"?v=" + ctx.asset_v if ctx.asset_v else ""}" defer></script>' if page.community and ctx.api else ''}
{ads_head(ctx)}
{jsonld}
</head>
<body>
<div class="aurora" aria-hidden="true"><i></i><i></i><i></i></div>
<a class="skip" href="#main">Saltar al contenido</a>
<header class="topbar">
  <div class="wrap topbar-in">
    <a class="brand" href="{page.rel('')}" aria-label="NEXORIDA VI, portada">{logo("h")}<span>NEXORIDA <b>VI</b></span></a>
    <button class="menu-btn" type="button" aria-expanded="false" aria-controls="nav-main" aria-label="Abrir menú"><span></span><span></span><span></span></button>
    <nav class="nav" id="nav-main" aria-label="Principal">{nav}<div class="nav-social">{social_buttons(ctx, "btn-sm")}</div></nav>
    <div class="topbar-cta">{live_pill(ctx)}{discord_cta_sm(ctx)}</div>
  </div>
</header>
{ticker}
<main id="main" class="wrap" tabindex="-1">
{page.body}
</main>
<footer class="footer">
  <div class="wrap footer-in">
    <div>
      <a class="brand" href="{page.rel('')}">{logo("f")}<span>NEXORIDA <b>VI</b></span></a>
      <p class="muted">{esc(ctx.site['lema'])}. Web de fans, no afiliada a Rockstar Games ni a Take-Two Interactive.
      Grand Theft Auto y GTA son marcas de sus propietarios.</p>
      <p class="muted small">No enlazamos ni alojamos descargas, ejecutables, repositorios de ports ni material filtrado.
      Datos de la carrera: pruebas de la comunidad recopiladas por PortWatch VI{f" (último cambio: {esc(fecha_corta(updated))}, {updated:%H:%M} UTC)" if updated else ""}.
      <a href="{page.rel('acerca/')}">Fuentes y metodología</a>.</p>
      <div class="cta-row footer-social">{social_buttons(ctx, "btn-sm")}</div>
    </div>
    <nav class="footer-links" aria-label="Secundaria">
      <p class="footer-title">Explora</p>
      <a href="{page.rel('gta-6-pc-fecha-de-salida/')}">¿Cuándo sale en PC?</a>
      <a href="{page.rel('ports/')}">Clasificación de ports</a>
      <a href="{page.rel('gta-6-online/')}">¿Existe GTA 6 Online?</a>
      <a href="{page.rel('requisitos-gta-6-pc/')}">Requisitos para PC</a>
      <a href="{page.rel('comunidad/')}">Comunidad</a>
      <a href="{page.rel('noticias/')}">Noticias</a>
      <a href="{page.rel('seguridad/')}">Evita estafas</a>
      <a href="{page.rel('acerca/')}">Quiénes somos y aviso legal</a>
      <a href="{page.rel('privacidad/')}">Privacidad y cookies</a>{'<button type="button" class="link-btn" data-consent>Gestionar cookies</button>' if ctx.adsense else ''}
      <a href="{page.rel('feed.xml')}">RSS</a>
    </nav>
  </div>
</footer>
<button class="to-top" type="button" aria-label="Volver arriba" hidden>↑</button>
</body>
</html>
"""


def badge_verified(p: Project) -> str:
    if p.verified:
        return f'<span class="badge badge-ok" title="Cifras comprobadas, no solo declaradas por el proyecto">{ICON_CHECK}Verificado</span>'
    return '<span class="badge" title="Datos que publica el propio proyecto">Sin verificar</span>'


def scorebar(score: float, big: bool = False, mark: int = 50) -> str:
    w = max(0.0, min(100.0, score))
    return (f'<div class="bar{" bar-big" if big else ""}" role="img" aria-label="{esc(pct(score))} de progreso">'
            f'<span style="--w:{w:.1f}%"></span><em class="bar-mark" style="left:{mark}%" title="Jugable ({mark} %)"></em></div>')


def fmt_fps(fps) -> str:
    if not fps:
        return "—"
    return (f"{fps:g}" if fps == int(fps) else f"{fps:.1f}".replace(".", ",")) + " fps"


def time_tag(dt: datetime | None, long: bool = False) -> str:
    if not dt:
        return "—"
    return f'<time datetime="{dt.isoformat()}">{esc(fecha_larga(dt) if long else fecha_corta(dt))}</time>'


def head_bg(nombre: str, credito: str = "") -> str:
    """Imagen de fondo detrás de la cabecera de una página (la define la clase .pbg-<nombre> en style.css)."""
    cred = f'<p class="bg-credit">Imagen de fondo: {esc(credito)}</p>' if credito else ""
    return f'<div class="page-bg pbg-{nombre}" aria-hidden="true"></div>{cred}'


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
<figcaption><b>Puntuación del líder cada día</b><span class="muted"> · % de progreso; el líder puede cambiar de un día a otro</span></figcaption>
<svg viewBox="0 0 {W} {H}" role="img" aria-label="Del {esc(pct(history[0]['leader']))} el {esc(fecha_corta(history[0]['date']))} al {esc(pct(last['leader']))} el {esc(fecha_corta(last['date']))}">
<defs><linearGradient id="ga" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff4fa3" stop-opacity=".45"/><stop offset="1" stop-color="#8b5cf6" stop-opacity="0"/></linearGradient>
<linearGradient id="gl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#22d3ee"/><stop offset="1" stop-color="#ff4fa3"/></linearGradient></defs>
{grid}<polygon points="{area}" fill="url(#ga)"/><polyline points="{line}" class="ln"/><g class="dots">{dots}</g>
</svg>
</figure>"""


def delta_badge(ctx: "Ctx | None", p: Project) -> str:
    if not ctx or not ctx.history:
        return ""
    dv = hist_mod.delta(ctx.history, p.id, ctx.built)
    if dv is None or abs(dv) < 0.1:
        return ""
    up = dv > 0
    txt = ("+" if up else "−") + f"{abs(dv):.1f}".replace(".", ",")
    return (f'<span class="delta {"up" if up else "down"}" title="Cambio en las últimas 24 horas">'
            f'{"▲" if up else "▼"} {txt}<span class="sr-only"> puntos en 24 horas</span></span>')


def ranking_table(page: Page, rows: list[Project], show_rank: bool = True, limit: int | None = None,
                  tools: str | None = None, caption: str = "Clasificación de ports", ctx: "Ctx | None" = None) -> str:
    """Tabla de clasificación. Con tools='id' añade filtros y orden (static/app.js); sin JS se ve igual, sin filtros."""
    rows = rows[:limit] if limit else rows
    trs = []
    for p in rows:
        rank = f'<td class="rk" data-label="Puesto">{p.rank or "·"}</td>' if show_rank else ""
        gpu = " ".join(g.lower() for g in p.gpu)
        trs.append(
            f'<tr data-gpu="{esc(gpu)}" data-verified="{1 if p.verified else 0}" data-score="{p.score:.1f}" '
            f'data-fps="{(p.fps or 0):.1f}" data-rank="{p.rank or 999}">{rank}'
            f'<td data-label="Proyecto"><a class="pname" href="{page.rel("ports/" + p.slug + "/")}">{esc(p.name)}</a>'
            f'<span class="sub">{esc(p.reached_es)}{" · " + esc(", ".join(p.gpu)) if p.gpu else ""}</span></td>'
            f'<td class="sc" data-label="Progreso"><b>{esc(pct(p.score))}</b>{delta_badge(ctx, p)}{scorebar(p.score)}</td>'
            f'<td class="num" data-label="FPS">{esc(fmt_fps(p.fps))}</td><td data-label="Estado">{badge_verified(p)}</td></tr>'
        )
    head = '<th scope="col" data-sort="rank" aria-sort="ascending">#</th>' if show_rank else ""
    sortable = ' data-sort="score"' if tools else ""
    sortable_fps = ' data-sort="fps"' if tools else ""
    bar = ""
    if tools:
        gpus = sorted({g for p in rows for g in p.gpu})
        chips = "".join(f'<button type="button" class="fchip" data-filter="gpu:{esc(g.lower())}" aria-pressed="false">{esc(g)}</button>' for g in gpus)
        bar = (f'<div class="table-tools" data-for="{esc(tools)}" hidden><span class="muted small">Filtrar:</span>'
               f'<button type="button" class="fchip" data-filter="all" aria-pressed="true">Todos</button>{chips}'
               f'<button type="button" class="fchip" data-filter="verified" aria-pressed="false">Verificados</button>'
               f'<span class="table-count muted small" aria-live="polite"></span></div>')
    tid = f' id="{esc(tools)}"' if tools else ""
    return (f'{bar}<div class="table-wrap card"><table class="rank"{tid}><caption class="sr-only">{esc(caption)}</caption>'
            f'<thead><tr>{head}<th scope="col">Proyecto</th>'
            f'<th scope="col"{sortable}>Progreso</th><th scope="col"{sortable_fps}>FPS</th><th scope="col">Estado</th></tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table></div>')


def news_image(page: Page, a: Article, cls: str = "news-cover", sizes: str = "(max-width: 700px) 100vw, 400px",
               eager: bool = False) -> str:
    """Captura oficial de la noticia (servida desde la propia web) o, si no tiene, la portada SVG."""
    if not a.image:
        return CV.portada(a.slug, a.tag, a.title, cls)
    base = page.rel(f"static/noticias/{a.image['id']}")
    carga = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return (f'<img class="{cls}" src="{base}-640.jpg" srcset="{base}-640.jpg 640w, {base}-1280.jpg 1280w" sizes="{sizes}" '
            f'width="1280" height="720" alt="{esc(a.image["alt"])}" {carga} decoding="async">')


def article_card(page: Page, a: Article) -> str:
    return (f'<a class="card news-card" data-tag="{esc(a.tag)}" href="{page.rel("noticias/" + a.slug + "/")}">'
            f'{news_image(page, a)}'
            f'<span class="chip">{esc(a.tag)}</span><h3>{esc(a.title)}</h3><p>{esc(a.lead)}</p>'
            f'<span class="meta">{time_tag(a.date)}</span></a>')


def days_between(a: datetime, b: datetime) -> int:
    return (b.date() - a.date()).days


def mes_anio(dt: datetime) -> str:
    return fecha_larga(dt).split(" de ", 1)[1]


STAGE_ES = {"groundwork": "Trabajo previo", "loads": "El ejecutable arranca", "boots": "Primeros fotogramas",
            "menu": "Menú principal", "world": "Dentro del mundo", "playable": "Jugable", "complete": "Completo"}


def fecha_hora(dt: datetime) -> str:
    return f"{fecha_corta(dt)}, {dt:%H:%M} UTC"


def project_chart(pts: list[dict], now: datetime) -> str:
    """Gráfica escalonada del % de PortWatch en el tiempo (cada valor se mantiene hasta el siguiente cambio)."""
    W, H, L, R, T, B = 640, 210, 34, 14, 12, 28
    times = [parse_dt(p["t"]) for p in pts]
    t0, t1 = times[0], max(now, times[-1])
    span = max((t1 - t0).total_seconds(), 3600)

    def x(t):
        return L + (t - t0).total_seconds() / span * (W - L - R)

    def y(v):
        return T + (100 - v) * (H - T - B) / 100

    path = f"M{x(times[0]):.1f},{y(pts[0]['s']):.1f}"
    for t, p in zip(times[1:], pts[1:]):
        path += f" H{x(t):.1f} V{y(p['s']):.1f}"
    path += f" H{x(t1):.1f}"
    area = path + f" V{y(0):.1f} H{x(times[0]):.1f} Z"
    grid = "".join(
        f'<line x1="{L}" x2="{W - R}" y1="{y(v):.1f}" y2="{y(v):.1f}" class="g{" g50" if v == 50 else ""}"/>'
        f'<text x="{L - 6}" y="{y(v) + 4:.1f}" class="ax" text-anchor="end">{v}</text>'
        for v in (0, 25, 50, 75, 100)
    )
    days, d = [], t0.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)
    while d <= t1:
        days.append(d)
        d += timedelta(days=1)
    step = max(1, -(-len(days) // 7))  # como mucho 7 marcas en el eje
    ticks = "".join(f'<text x="{x(dd):.1f}" y="{H - 8}" class="ax" text-anchor="middle">{dd.day}/{dd.month}</text>'
                    for dd in days[::step])
    dots = "".join(
        f'<circle cx="{x(t):.1f}" cy="{y(p["s"]):.1f}" r="3.5"><title>{esc(fecha_hora(t))}: {esc(pct(p["s"]))}'
        f'{" · " + esc(fmt_fps(p["f"])) if p.get("f") else ""} · {esc(STAGE_ES.get(p["e"], p["e"]))}</title></circle>'
        for t, p in zip(times, pts)
    )
    first, last = pts[0], pts[-1]
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="De {esc(pct(first["s"]))} el {esc(fecha_corta(times[0]))} '
            f'a {esc(pct(last["s"]))} ahora">'
            '<defs><linearGradient id="pa" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8b5cf6" stop-opacity=".45"/>'
            '<stop offset="1" stop-color="#8b5cf6" stop-opacity="0"/></linearGradient>'
            '<linearGradient id="pl" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#22d3ee"/>'
            '<stop offset="1" stop-color="#ff4fa3"/></linearGradient></defs>'
            f'{grid}{ticks}<path d="{area}" fill="url(#pa)"/><path d="{path}" class="ln ln-step"/><g class="dots">{dots}</g></svg>')


def event_text(e: dict) -> tuple[str, str]:
    """(icono, texto) de un cambio destacado del historial."""
    k = e["kind"]
    if k == "fase":
        return ("▲" if e["up"] else "▼"), f"{'Sube a' if e['up'] else 'Baja a'} «{STAGE_ES.get(e['to'], e['to'])}»"
    if k == "verificado":
        return "✓", "Pasa a verificado"
    if k == "puesto":
        return ("▲" if e["up"] else "▼"), f"{'Sube' if e['up'] else 'Baja'} al puesto #{e['to']} (antes #{e['from']})"
    return ("▲" if e["up"] else "▼"), f"{pct(e['from'])} → {pct(e['to'])}"


def project_history(ctx: Ctx, p: Project) -> str:
    pts = hist_mod.points(ctx.history, p.id)
    if len(pts) < 2:
        return ('<section class="card history"><p class="kicker">Historial</p>'
                '<p class="muted">Todavía no hay cambios registrados para este proyecto. Guardamos una foto cada vez que '
                'cambian sus cifras, así que su evolución aparecerá aquí.</p></section>')
    evs = hist_mod.events(ctx.history, p.id)
    items = "".join(
        f'<li class="{"up" if e.get("up", True) else "down"}"><i aria-hidden="true">{icon}</i><span>{esc(text)}</span>'
        f'<time datetime="{e["t"].isoformat()}">{esc(fecha_hora(e["t"]))}</time></li>'
        for e in evs for icon, text in [event_text(e)]
    )
    dv = hist_mod.delta(ctx.history, p.id, ctx.built)
    since = parse_dt(pts[0]["t"])
    resumen = f"Desde el {fecha_corta(since)}: de {pct(pts[0]['s'])} a {pct(pts[-1]['s'])}"
    if dv:
        resumen += f" · últimas 24 h: {'+' if dv > 0 else '−'}{abs(dv):.1f} puntos".replace(".", ",")
    events_html = f'<ol class="events">{items}</ol>' if items else '<p class="muted">Sin cambios destacados todavía.</p>'
    return f"""<section class="split history-split">
  <figure class="card chart project-chart">
    <figcaption><b>Evolución</b><span class="muted"> · % de progreso</span></figcaption>
    {project_chart(pts, ctx.built)}
    <p class="small muted">{esc(resumen)}.</p>
  </figure>
  <div class="card history">
    <p class="kicker">Últimos cambios</p>
    {events_html}
    <p class="small muted">Registro propio de NEXORIDA VI. Solo se apunta cuando algo cambia.</p>
  </div>
</section>"""


# ---------------------------------------------------------------- PortWatch Lab (la carrera)

LAB_NOTE = ("Puntuación de la comunidad: informes de probadores a 1440p reescalado a 4K, sin generación de fotogramas. "
            "Jugable = 30 %; el resto, rendimiento, fidelidad gráfica y memoria. No son versiones oficiales y aquí no se enlaza ninguna.")


def fmt_num(n) -> str:
    return f"{int(n):,}".replace(",", ".")


def fmt_dec(x, nd: int = 1) -> str:
    return f"{x:.{nd}f}".replace(".", ",")


def fmt_gb(x, more: bool = False) -> str:
    if x is None:
        return "—"
    v = f"{x:g}".replace(".", ",") if x == int(x) else fmt_dec(x)
    return f"{'más de ' if more else ''}{v} GB"


def lab_hist_key(b) -> str:
    return hist_mod.LAB_PREFIX + b.id


def lab_delta_badge(ctx: "Ctx", b) -> str:
    if not ctx.history:
        return ""
    dv = hist_mod.delta(ctx.history, lab_hist_key(b), ctx.built)
    if dv is None or abs(dv) < 0.1:
        return ""
    up = dv > 0
    txt = ("+" if up else "−") + fmt_dec(abs(dv))
    return (f'<span class="delta {"up" if up else "down"}" title="Cambio en las últimas 24 horas">'
            f'{"▲" if up else "▼"} {txt}<span class="sr-only"> puntos en 24 horas</span></span>')


def lab_tags(b) -> str:
    tags = [f'<span class="tag-sm tag-rt-{esc(b.rt)}">{esc(b.rt_es)}</span>'] if b.rt else []
    tags += [f'<span class="tag-sm">{esc(s)}</span>' for s in b.systems]
    tags += [f'<span class="tag-sm tag-{esc(g.lower())}">{esc(g)}</span>' for g in b.gpus]
    if b.review:
        tags.append('<span class="tag-sm tag-review" title="Muchas cuentas nuevas han informado en poco tiempo: '
                    'se está revisando">En revisión</span>')
    return "".join(tags)


def lab_table(page: Page, ctx: "Ctx", builds: list, limit: int | None = None, tools: str | None = None) -> str:
    rows = builds[:limit] if limit else builds
    trs = []
    for b in rows:
        fps = fmt_fps(b.fps)
        rng = f'<span class="sub">{fmt_dec(b.fps_range[0])}–{fmt_dec(b.fps_range[1])}</span>' if b.fps_range else ""
        trs.append(
            f'<tr data-gpu="{esc(" ".join(g.lower() for g in b.gpus))}" data-os="{esc(" ".join(s.lower() for s in b.systems))}" '
            f'data-verified="0" data-score="{b.score:.1f}" data-fps="{(b.fps or 0):.1f}" data-testers="{b.testers}" '
            f'data-rank="{b.rank or 999}">'
            f'<td class="rk" data-label="Puesto">{b.rank}</td>'
            f'<td data-label="Versión"><a class="pname" href="{page.rel("ports/" + b.slug + "/")}">{esc(b.name)}</a>'
            f'<span class="tags">{lab_tags(b)}</span></td>'
            f'<td class="sc" data-label="Progreso"><b>{esc(pct(b.score))}</b>{lab_delta_badge(ctx, b)}{scorebar(b.score, mark=30)}</td>'
            f'<td class="num" data-label="FPS">{esc(fps)}{rng}</td>'
            f'<td class="num" data-label="Probadores">{fmt_num(b.testers)}</td></tr>'
        )
    bar = ""
    if tools:
        chips = "".join(f'<button type="button" class="fchip" data-filter="{f}" aria-pressed="false">{esc(lbl)}</button>'
                        for f, lbl in (("gpu:amd", "AMD"), ("gpu:nvidia", "NVIDIA"), ("os:windows", "Windows"), ("os:linux", "Linux")))
        bar = (f'<div class="table-tools" data-for="{esc(tools)}" hidden><span class="muted small">Funciona en:</span>'
               f'<button type="button" class="fchip" data-filter="all" aria-pressed="true">Todas</button>{chips}'
               f'<span class="table-count muted small" aria-live="polite"></span></div>')
    tid = f' id="{esc(tools)}"' if tools else ""
    srt = (lambda k: f' data-sort="{k}"') if tools else (lambda k: "")
    head = '<th scope="col" data-sort="rank" aria-sort="ascending">#</th>' if tools else '<th scope="col">#</th>'
    return (f'{bar}<div class="table-wrap card"><table class="rank lab"{tid}><caption class="sr-only">La carrera de los ports de GTA VI para PC</caption>'
            f'<thead><tr>{head}<th scope="col">Versión</th><th scope="col"{srt("score")}>Progreso</th>'
            f'<th scope="col"{srt("fps")}>FPS</th><th scope="col"{srt("testers")}>Probadores</th></tr></thead>'
            f'<tbody>{"".join(trs)}</tbody></table></div>')


def recent_changes(ctx: "Ctx", page: Page, days: int = 7) -> list[dict]:
    """Lo último que ha cambiado, solo con datos reales: la carrera (historial), retiradas y noticias publicadas."""
    since = ctx.built - timedelta(days=days)
    out = []
    lab_slugs = {b.id: b.slug for b in (ctx.lab.ranked if ctx.lab else [])}
    removed_names = {r.name.lower() for r in ctx.removed}
    for e in hist_mod.lab_events(ctx.history, since):
        href = page.rel(f"ports/{lab_slugs[e['id']]}/") if e["id"] in lab_slugs else None
        if e["kind"] == "lider":
            text = f"{e['name']} pasa a liderar la carrera con un {pct(e['score'])}"
        elif e["kind"] == "entra":
            text = f"{e['name']} entra en la carrera: puesto #{e['rank']} con un {pct(e['score'])}"
        elif e["kind"] == "sale":
            if e["name"].lower() in removed_names:
                continue
            text = f"{e['name']} sale de la carrera"
        else:
            text = f"{e['name']}: {pct(e['from'])} → {pct(e['to'])}"
        out.append({"t": e["t"], "kind": e["kind"], "text": text, "href": href})
    for r in ctx.removed:
        if r.at and r.at >= since:
            href = page.rel(f"ports/{r.effort_slug}/") if r.effort_slug else None
            out.append({"t": r.at, "kind": "retirada", "text": f"{r.name} retirada: {r.cause_es}", "href": href, "date_only": True})
    for a in ctx.articles:
        if a.date >= since:
            out.append({"t": a.date, "kind": "noticia", "text": a.title, "href": page.rel(f"noticias/{a.slug}/")})
    out.sort(key=lambda x: x["t"], reverse=True)
    return out


CHANGE_ICON = {"lider": "★", "entra": "＋", "sale": "−", "salto": "↕", "retirada": "✕", "noticia": "✎"}


def changes_card(ctx: "Ctx", page: Page, limit: int = 6, title: str = "Últimos cambios") -> str:
    items = recent_changes(ctx, page)[:limit]
    if not items:
        return ""
    def li(c: dict) -> str:
        text = esc(c["text"])
        label = f'<a href="{esc(c["href"])}">{text}</a>' if c["href"] else text
        when = fecha_corta(c["t"]) if c.get("date_only") else fecha_hora(c["t"])
        return (f'<li class="ch-{c["kind"]}"><i aria-hidden="true">{CHANGE_ICON[c["kind"]]}</i><span>{label}</span>'
                f'<time datetime="{c["t"].isoformat()}">{esc(when)}</time></li>')

    lis = "".join(li(c) for c in items)
    return (f'<div class="card changes"><p class="kicker">{esc(title)}</p>'
            f'<ol class="ch-list">{lis}</ol>'
            '<p class="small muted">De la carrera, las retiradas y nuestras noticias. Solo cambios reales.</p></div>')


def lab_leader_card(ctx: "Ctx", page: Page) -> str:
    lab = ctx.lab
    lead = lab.leader if lab else None
    if not lead:
        return ""
    return f"""<a class="card glow lead-card" href="{page.rel('ports/' + lead.slug + '/')}">
  <p class="kicker">Líder de la carrera</p>
  <div class="lead-top"><h3>{esc(lead.name)}</h3><span class="tags">{lab_tags(lead)}</span></div>
  <div class="big-num">{esc(pct(lead.score))}{lab_delta_badge(ctx, lead)}</div>
  {scorebar(lead.score, big=True, mark=30)}
  <dl class="facts"><div><dt>Rendimiento</dt><dd>{esc(fmt_fps(lead.fps))}</dd></div><div><dt>Fidelidad</dt><dd>{esc(pct(lead.fidelity * 100) if lead.fidelity is not None else "—")}</dd></div>
  <div><dt>Probadores</dt><dd>{fmt_num(lead.testers)}</dd></div></dl>
  <p class="small muted">Media del top 3: {esc(pct(lab.top3_avg))} · {fmt_num(lab.testers_total)} probadores en total.</p>
</a>"""


def page_lab_build(ctx: "Ctx", b) -> Page:
    lab = ctx.lab
    title = f"{b.name}: rendimiento de este port de GTA 6 en PC"
    desc = (f"{b.name}: {pct(b.score)} en la carrera de los ports, puesto #{b.rank}, {fmt_fps(b.fps)} con {b.rt_es}, "
            f"según {fmt_num(b.testers)} probadores de la comunidad.")
    page = Page(f"ports/{b.slug}/", title, desc, "", nav="ports", crumbs=[("Ports", "ports/"), (b.name, f"ports/{b.slug}/")])
    fps = fmt_fps(b.fps) + (f" ({fmt_dec(b.fps_range[0])}–{fmt_dec(b.fps_range[1])})" if b.fps_range else "")
    mem = f"{fmt_gb(b.vram, b.vram_more)} de vídeo · {fmt_gb(b.ram, b.ram_more)} de RAM" if (b.vram or b.ram) else "—"
    other = ""
    if b.other_mode and b.other_mode.get("score") is not None:
        om = b.other_mode
        other = (f'<p>Con {"RT activado" if om["rt"] == "on" else "RT desactivado"}: {esc(pct(om["score"]))} '
                 f'({fmt_num(om["testers"])} probadores). Compite con su mejor modo, {esc(b.rt_es)}.</p>')
    review = ('<p class="review-note">Muchas cuentas nuevas han informado de esta versión en poco tiempo: '
              'se está revisando.</p>') if b.review else ""
    evidence = f" · {fmt_num(b.with_evidence)} con pruebas" if b.with_evidence else ""
    works = (f'{fmt_dec(b.works_share * 100, 0)} % de los PC probados llega a «Jugable»' if b.works_share is not None else "")
    pts = hist_mod.points(ctx.history, lab_hist_key(b))
    history = ""
    if len(pts) >= 2:
        dv = hist_mod.delta(ctx.history, lab_hist_key(b), ctx.built)
        res = f"Desde el {fecha_corta(parse_dt(pts[0]['t']))}: de {pct(pts[0]['s'])} a {pct(pts[-1]['s'])}"
        if dv:
            res += f" · últimas 24 h: {'+' if dv > 0 else '−'}{fmt_dec(abs(dv))} puntos"
        history = f"""<section><figure class="card chart project-chart">
    <figcaption><b>Evolución en la carrera</b><span class="muted"> · % de progreso</span></figcaption>
    {project_chart(pts, ctx.built)}
    <p class="small muted">{esc(res)}. Los días anteriores al 3 dic están reconstruidos con las reglas actuales del Lab.</p>
  </figure></section>"""
    page.body = f"""
<nav class="crumbs" aria-label="Migas"><a href="{page.rel('ports/')}">Ports</a> / <span>{esc(b.name)}</span></nav>
<section class="page-head">
  <p class="kicker"><span class="dot"></span>Puesto #{b.rank} de {len(lab.ranked)} en la carrera</p>
  <h1>{esc(b.name)}</h1>
  <p class="lead">{esc(b.name)} es una versión no oficial que intenta ejecutar GTA VI en PC. La comunidad le da un
  {esc(pct(b.score))} con {esc(b.rt_es)}: {esc("ya es jugable" if b.playable else "todavía no es jugable")} y va a {esc(fmt_fps(b.fps))}.</p>
</section>
<section class="split">
  <div class="card glow">
    <div class="lead-top"><p class="kicker">Puntuación de la comunidad</p><span class="tags">{lab_tags(b)}</span></div>
    <div class="big-num">{esc(pct(b.score))}{lab_delta_badge(ctx, b)}</div>
    {scorebar(b.score, big=True, mark=30)}
    <dl class="facts"><div><dt>Fase</dt><dd>{esc(STAGE_ES.get(b.reached or "", "—"))}</dd></div><div><dt>FPS</dt><dd>{esc(fps)}</dd></div>
    <div><dt>Fidelidad gráfica</dt><dd>{esc(pct(b.fidelity * 100) if b.fidelity is not None else "—")}</dd></div></dl>
    {review}
  </div>
  <div class="card"><p class="kicker">Lo que miden los probadores</p>
  <dl class="facts facts-col"><div><dt>Memoria</dt><dd>{esc(mem)}</dd></div>
  <div><dt>Fallos por hora</dt><dd>{esc(fmt_dec(b.crashes_h, 2) if b.crashes_h is not None else "—")}</dd></div>
  <div><dt>Probadores</dt><dd>{fmt_num(b.testers)} en este modo{esc(evidence)}</dd></div>
  <div><dt>Funciona en</dt><dd>{esc(" · ".join(b.systems + b.gpus) or "—")}</dd></div></dl>
  {f'<p class="small muted">{esc(works)}.</p>' if works else ''}
  {other}
  </div>
</section>
{history}
<section class="card prose">
  <p class="small muted">Datos de pruebas de la comunidad (equipo de referencia: {esc(lab.reference or "—")}).
  NEXORIDA VI no enlaza el código, los vídeos ni las descargas de ninguna versión.</p>
</section>
"""
    return page


# ---------------------------------------------------------------- páginas


def page_home(ctx: Ctx, radar: dict, articles: list[Article], online_titulo: str = "Todavía no existe") -> Page:
    t = ctx.tracker
    ctx.articles = articles
    page = Page("", f"¿Cuándo sale GTA 6 en PC? Radar y ports | {ctx.site['nombre']}", ctx.site["descripcion"], "")
    from .radar import home_card  # aquí para evitar la importación circular (radar.py usa este módulo)
    est = radar["estado"]

    leader_card = lab_leader_card(ctx, page)
    lab = ctx.lab

    news = "".join(article_card(page, a) for a in articles[:3])
    home_com = ""
    if ctx.api:
        page.community = True
        home_com = (f'<div class="home-com" data-api="{esc(ctx.api)}" data-login="{"1" if ctx.login else "0"}" data-c="home" '
                    f'data-href="{page.rel("comunidad/")}" hidden></div>')
    recent_removed = "".join(
        f'<li><span>{esc(r.name)}<span class="sub">{esc(r.cause_es[:1].upper() + r.cause_es[1:])}</span></span><span class="meta">{time_tag(r.at) if r.at else "sin fecha"}</span></li>'
        for r in ctx.removed[:5]
    ) or '<li class="muted">Ninguno por ahora.</li>'

    body = f"""
<section class="hero">
  <div class="hero-bg" aria-hidden="true"></div>
  <div class="hero-copy">
    <p class="kicker"><span class="dot"></span>Radar del PC · revisado {esc(fecha_corta(parse_dt(est['revisado'])))}</p>
    <h1>¿Cuándo sale GTA VI en PC? <span class="grad">{esc(est['titulo'])}.</span></h1>
    <p class="lead">{esc(est['resumen'])}</p>
    <div class="answers">
      <a class="card answer" href="{page.rel('gta-6-pc-fecha-de-salida/')}"><span class="answer-q">¿Cuándo sale en PC?</span>
        <b>{esc(est['titulo'])}</b><span class="answer-more">Ver el radar del PC →</span></a>
      <a class="card answer" href="{page.rel('gta-6-online/')}"><span class="answer-q">¿Existe GTA 6 Online?</span>
        <b>{esc(online_titulo)}</b><span class="answer-more">Qué se sabe →</span></a>
    </div>
    <div class="cta-row">{discord_cta(ctx)}{x_button(ctx)}</div>
    {home_com}
  </div>
  <div class="hero-side">
    {home_card(ctx, page, radar, articles)}
    {leader_card}
  </div>
</section>

<section class="stats" aria-label="La escena en cifras">
  <a class="card stat" href="{page.rel('ports/')}"><b data-count="{len(lab.ranked)}">{len(lab.ranked)}</b><span>versiones en la carrera</span></a>
  <a class="card stat" href="{page.rel('ports/')}"><b data-count="{lab.testers_total}">{fmt_num(lab.testers_total)}</b><span>probadores de la comunidad</span></a>
  <a class="card stat" href="{page.rel('ports/')}"><b data-count="{lab.reports_total}">{fmt_num(lab.reports_total)}</b><span>informes de pruebas</span></a>
  <a class="card stat" href="{page.rel('ports/')}#retirados"><b data-count="{len(ctx.removed)}">{len(ctx.removed)}</b><span>retirados (DMCA o GitHub)</span></a>
</section>

<section class="race-split">
  <div>
    {section_head("Probado por la comunidad", "La carrera", (page.rel("ports/"), "Ver las " + str(len(lab.ranked))))}
    {lab_table(page, ctx, lab.ranked, limit=5)}
    <p class="small muted note">{esc(LAB_NOTE)}</p>
  </div>
  {changes_card(ctx, page, limit=7)}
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
    <p class="kicker">DMCA y retiradas</p>
    <h2>Retirados recientemente</h2>
    <ul class="link-list">{recent_removed}</ul>
    <a class="more" href="{page.rel('ports/')}#retirados">Ver todos los retirados →</a>
  </div>
</section>
"""
    page.body = body
    same_as = [u for u in (ctx.x_url, ctx.site.get("discord")) if u]
    page.jsonld = [
        {"@context": "https://schema.org", "@type": "WebSite", "name": ctx.site["nombre"],
         "url": ctx.base + "/", "inLanguage": "es", "description": ctx.site["descripcion"]},
        {"@context": "https://schema.org", "@type": "Organization", "name": ctx.site["nombre"],
         "url": ctx.base + "/", "logo": f"{ctx.base}/static/icon-512.png", "sameAs": same_as},
    ]
    return page


TIPO = {
    "confirmado": ("Confirmado", "ok"),
    "rumor": ("Rumor", "rumor"),
    "contexto": ("Contexto", "info"),
    "opinion": ("Opinión", "info"),
    "falso": ("Falso", "bad"),
}


def timeline_html(items_data: list[dict]) -> str:
    items = []
    for it in items_data:
        label, cls = TIPO.get(it["tipo"], ("Dato", "info"))
        src = it.get("fuente") or {}
        url = safe_source_url(src.get("url"))
        fuente = f'<a href="{esc(url)}" rel="noopener" target="_blank">{esc(src.get("nombre"))}</a>' if url else esc(src.get("nombre", ""))
        fecha = time_tag(parse_dt(it.get("fecha"))) if it.get("fecha") else ""
        items.append(f"""<li class="card tl tl-{cls}"><span class="tag tag-{cls}">{label}</span>
<h3>{esc(it['titulo'])}</h3><p>{esc(it['texto'])}</p><p class="meta">{fecha}{" · " if fecha else ""}Fuente: {fuente}</p></li>""")
    return f'<ul class="timeline">{"".join(items)}</ul>'


def discord_cta(ctx: "Ctx", text: str = "Avísame en Discord") -> str:
    url = safe_social_url("discord", ctx.site.get("discord"))
    if not url:
        return ""
    return (f'<a class="btn btn-discord" href="{esc(url)}" rel="noopener" target="_blank">{ICON_DISCORD}'
            f'<span>{esc(text)}</span></a>')


def page_online(ctx: "Ctx", online: dict) -> Page:
    page = Page("gta-6-online/", "¿Existe GTA 6 Online? Fecha, PC y lo que se sabe",
                "GTA 6 Online todavía no existe: estado por plataforma, qué es oficial y qué es rumor, la diferencia con el GTA Online de GTA 5 "
                "y respuestas a las dudas más comunes.", "", nav="online", crumbs=[("GTA 6 Online", "gta-6-online/")])
    est = online["estado"]
    marca = {"Disponible": "ok", "Sin anunciar": "rumor"}
    rows = "".join(
        f'<tr><th scope="row">{esc(r["plataforma"])}</th>'
        f'<td><span class="tag tag-{marca.get(r["juego"], "info")}">{esc(r["juego"])}</span></td>'
        f'<td><span class="tag tag-{marca.get(r["online"], "info")}">{esc(r["online"])}</span></td></tr>'
        for r in online["plataformas"]
    )
    faq = "".join(f'<details class="card faq"><summary>{esc(q["p"])}</summary><p>{esc(q["r"])}</p></details>' for q in online["faq"])
    page.body = f"""
<section class="page-head has-bg">
  {head_bg("online", "Rockstar Games")}
  <p class="kicker"><span class="dot"></span>GTA 6 Online · revisado {esc(fecha_corta(parse_dt(est['revisado'])))}</p>
  <h1>¿Existe GTA 6 Online? <span class="grad">{esc(est['titulo'])}.</span></h1>
  <p class="lead">{esc(est['resumen'])}</p>
  <div class="cta-row">{discord_cta(ctx, "Avísame cuando salga")}<a class="btn btn-ghost" href="{page.rel('gta-6-pc-fecha-de-salida/')}">¿Y la versión de PC?</a></div>
</section>

<section>
  {section_head("Por plataforma", "Dónde se puede jugar hoy")}
  <div class="table-wrap card scroll"><table class="rank">
    <thead><tr><th scope="col">Plataforma</th><th scope="col">GTA VI (un jugador)</th><th scope="col">GTA 6 Online</th></tr></thead>
    <tbody>{rows}</tbody>
  </table></div>
</section>

<section>
  {section_head("Qué se sabe", "Oficial, rumores y falsos")}
  {timeline_html(online["items"])}
</section>

<section class="card prose">
  <figure class="card-figure">
    <img src="{page.rel('static/secciones/gta-online-640.jpg')}" srcset="{page.rel('static/secciones/gta-online-640.jpg')} 640w, {page.rel('static/secciones/gta-online-1280.jpg')} 1280w"
      sizes="(max-width: 900px) 100vw, 900px" width="1280" height="500" loading="lazy" decoding="async"
      alt="Ilustración oficial del golpe al Kortz Center, la última actualización de GTA Online">
    <figcaption>Imagen: Rockstar Games (GTA Online)</figcaption>
  </figure>
  <h2>GTA Online no es GTA 6 Online</h2>
  <p>El <b>GTA Online</b> que se juega hoy es el modo online de <b>GTA V</b>. Sigue funcionando aparte y no forma parte de GTA VI.</p>
  <p><b>GTA 6 Online</b> es como la gente llama al futuro modo online de GTA VI. Rockstar todavía no lo ha anunciado, así que no tiene nombre
  oficial, fecha ni plataformas. Tampoco se ha anunciado si los personajes, el dinero o el progreso de GTA Online pasarán a él.</p>
</section>

<section>
  {section_head("Preguntas frecuentes", "Dudas sobre GTA 6 Online")}
  <div class="faq-list">{faq}</div>
</section>
"""
    page.jsonld = [{
        "@context": "https://schema.org", "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q["p"], "acceptedAnswer": {"@type": "Answer", "text": q["r"]}}
                       for q in online["faq"]],
    }]
    return page


ESTADO_COM = {"activo": ("Ya disponible", "ok"), "proximamente": ("Próximamente", "info"),
              "online": ("Cuando salga el Online en PC", "rumor")}


def page_community(ctx: "Ctx", com: dict) -> Page:
    page = Page("comunidad/", "Comunidad de GTA 6 para PC en español: busca grupo y participa",
                "La comunidad en español de GTA VI en PC: busca gente para jugar a GTA Online en PC, vota la pregunta del día, "
                "envía tus aportes y únete al Discord. España y LatAm.", "", nav="comunidad", crumbs=[("Comunidad", "comunidad/")])
    cards = "".join(
        f'<li class="card com-card"><span class="tag tag-{ESTADO_COM[est][1]}">{esc(ESTADO_COM[est][0])}</span>'
        f'<h3>{esc(f["titulo"])}</h3><p>{esc(f["texto"])}</p></li>'
        for f in com["funciones"]
        # lo que depende de la API de comunidad solo cuenta como disponible si está encendida
        for est in [("proximamente" if (f.get("requiere_api") and not ctx.api) or (f.get("requiere_login") and not ctx.login)
                     else f["estado"])]
    )
    normas = "".join(f"<li>{esc(n)}</li>" for n in com["normas"])
    normas_html = f"""<section id="normas" class="com-sec">
  {section_head("Para que esto funcione", "Normas")}
  <div class="card prose com-normas">
  <ul class="checks ok">{normas}</ul>
  <p class="small muted">Como en toda la web: nunca compartimos ni enlazamos el juego, versiones filtradas ni nada que permita obtenerlo.
  Todo lo que publica la comunidad pasa antes por moderación.</p>
  </div>
</section>"""
    interactivo = ""
    if ctx.api:
        page.community = True
        discord_url = safe_social_url("discord", ctx.site.get("discord")) or ""
        login_html = ""
        if ctx.login:
            login_html = f"""<section id="grupos" class="com-sec">
  {section_head("GTA Online en PC", "Busco grupo")}
  <p class="muted com-intro">Encuentra gente para jugar a GTA Online (GTA V) en PC, en español. Cada anuncio lo revisa una persona antes de publicarse
  y caduca solo. Cuando exista GTA 6 Online en PC, también estará aquí.</p>
  <div data-c="grupos"><p class="muted">Cargando anuncios…</p></div>
</section>

<section id="participa" class="com-sec">
  {section_head("Tu cuenta", "Participa")}
  <div class="card participa" data-c="cuenta"><p class="muted">Cargando…</p></div>
  <div class="com-forms">
    <div class="card" data-c="form-grupo" hidden></div>
    <div class="card" data-c="form-aporte" hidden></div>
  </div>
</section>

<section id="aportes" class="com-sec">
  {section_head("Lo que envía la comunidad", "Aportes")}
  <div data-c="aportes"><p class="muted">Cargando aportes…</p></div>
</section>"""
        interactivo = f"""
<div class="com-app" data-api="{esc(ctx.api)}" data-login="{'1' if ctx.login else '0'}" data-discord="{esc(discord_url)}" data-privacy="{page.rel('privacidad/')}">
<noscript><p class="card small">Para votar, buscar grupo o enviar aportes necesitas activar JavaScript.</p></noscript>

<div class="com-duo">
<section id="pregunta" class="com-sec">
  {section_head("Cada día una nueva", "La pregunta del día")}
  <div class="card poll" data-c="pregunta"><p class="muted">Cargando la pregunta de hoy…</p></div>
</section>
{normas_html}
</div>

{login_html}
</div>"""
    page.body = f"""
<section class="page-head has-bg">
  {head_bg("comunidad")}
  <p class="kicker"><span class="dot"></span>Comunidad NEXORIDA VI</p>
  <h1>La comunidad de <span class="grad">GTA 6 en PC</span></h1>
  <p class="lead">{esc(com['intro'])}</p>
  <div class="cta-row">{discord_cta(ctx, "Únete al Discord")}{x_button(ctx)}</div>
  {'<p class="com-live" data-c="discord" hidden></p>' if ctx.api else ''}
</section>
<section>
  {section_head("Qué encontrarás", "Lo que hay y lo que viene")}
  <ul class="grid-3 plain">{cards}</ul>
</section>
{interactivo or normas_html}
"""
    return page


def page_ports(ctx: Ctx) -> Page:
    t, lab = ctx.tracker, ctx.lab
    page = Page("ports/", "Ports de GTA 6 para PC: la carrera, probada por la comunidad",
                "Clasificación de las versiones de GTA VI para PC que prueba la comunidad: progreso, fps, "
                "probadores y retiradas. En español y sin enlaces a descargas.", "", nav="ports", crumbs=[("Ports", "ports/")])
    waiting = "".join(
        f'<li><span>{esc(w.name)}</span><span class="meta">{fmt_num(w.testers)} probadores · faltan {w.to_go} informes</span></li>'
        for w in lab.waiting if w.testers > 0
    )
    removed = "".join(
        f'<li><span>{(f"<a href=" + chr(34) + page.rel("ports/" + r.effort_slug + "/") + chr(34) + ">" + esc(r.name) + "</a>") if r.effort_slug else esc(r.name)}'
        f'<span class="sub">{esc(r.cause_es)}{(" · último " + esc(pct(r.last_score))) if r.last_score is not None else ""}'
        f'{(" · " + fmt_num(r.last_testers) + " probadores") if r.last_testers else ""}</span></span>'
        f'<span class="meta">{time_tag(r.at) if r.at else "sin fecha"}</span></li>'
        for r in ctx.removed
    )
    watch = sorted([p for p in t.projects if p.tier == "tracked" and not p.nuked], key=lambda p: -p.score)
    watch_table = ranking_table(page, watch, show_rank=False, caption="Proyectos en observación", ctx=ctx) if watch else ""
    page.body = f"""
<section class="page-head has-bg">
  {head_bg("ports")}
  <p class="kicker"><span class="dot"></span>Probado por la comunidad</p>
  <h1>Ports de GTA VI para PC: <span class="grad">la carrera</span></h1>
  <p class="lead">Desde el 30 de noviembre, la clasificación la decide la comunidad: {fmt_num(lab.testers_total)} probadores han enviado
  {fmt_num(lab.reports_total)} informes sobre cómo va cada versión. Aquí la tienes en español. No son versiones oficiales y no enlazamos ninguna.</p>
</section>

<section class="race-split">
  <div>
    {section_head("Probado por la comunidad", f"La carrera: {len(lab.ranked)} versiones")}
    {lab_table(page, ctx, lab.ranked, tools="tabla-ports")}
    <p class="small muted note">{esc(LAB_NOTE)}</p>
  </div>
  {changes_card(ctx, page, limit=12)}
</section>

<section class="split">
  <div class="card">
    <p class="kicker">Cómo se calcula</p>
    <h2>¿Qué significa el %?</h2>
    <p>Hasta el <b>30 %</b> es una escalera: el ejecutable arranca, primeros fotogramas, menú, dentro del mundo y <b>jugable</b> (30 %).</p>
    <p>El resto suma <b>rendimiento</b> (40 %, con 30 fps como máximo), <b>fidelidad gráfica</b> (40 %, entera desde 20 fps) y
    <b>memoria</b> (20 %). Cada versión se mide con trazado de rayos activado y desactivado, y compite con su mejor modo.</p>
    <p>Entra en la carrera cuando un modo tiene <b>25 probadores</b> y medidas las tres partes.</p>
    <a class="more" href="{page.rel('noticias/como-funciona-la-carrera-de-ports/')}">Explicación completa →</a>
  </div>
  <div class="card">
    <p class="kicker">Esperando probadores</p>
    <h2>Aún no entran en la carrera</h2>
    <p class="muted small">Versiones a las que les faltan probadores o medidas en sus dos modos.</p>
    <ul class="link-list">{waiting or '<li class="muted">Ninguna ahora mismo.</li>'}</ul>
  </div>
</section>

<section class="card" id="retirados">
  <p class="kicker">Retiradas</p>
  <h2>Versiones y proyectos que ya no están</h2>
  <p class="muted">Por avisos DMCA de Take-Two, por GitHub o porque sus autores los cerraron. Avisos DMCA publicados: {t.dmca_notices}.</p>
  <ul class="link-list removed-list">{removed or '<li class="muted">Ninguno por ahora.</li>'}</ul>
</section>

<section>
  {section_head("Evaluación anterior", "En observación")}
  <p class="muted">Proyectos que se siguen y se puntúan a mano, con la escala anterior a la carrera (jugable = 50 %). No compiten en ella.</p>
  {watch_table}
</section>
"""
    page.jsonld = [{
        "@context": "https://schema.org", "@type": "ItemList", "name": "La carrera de los ports de GTA VI para PC",
        "itemListElement": [{"@type": "ListItem", "position": b.rank, "name": b.name,
                             "url": f"{ctx.base}/ports/{b.slug}/"} for b in lab.ranked],
    }]
    return page


def page_project(ctx: Ctx, p: Project) -> Page:
    t = ctx.tracker
    tipo = "build privada (sin código público)" if p.private else "proyecto con código público"
    estado = (f"retirado el {fecha_larga(p.nuked_at)}" if p.nuked and p.nuked_at else "retirado") if p.nuked else "activo"
    desc = (f"{p.name}: {pct(p.score)} en la evaluación anterior, fase «{p.reached_es}», {fmt_fps(p.fps)}. "
            f"Estado del port de GTA VI para PC, en español.")
    page = Page(f"ports/{p.slug}/", f"{p.name}: estado del port de GTA VI para PC", desc, "", nav="ports",
                crumbs=[("Ports", "ports/"), (p.name, f"ports/{p.slug}/")])
    intro = (f"{esc(p.name)} es un {tipo} que intenta ejecutar GTA VI en PC. En la evaluación anterior estaba en la fase "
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
            f'<a href="{page.rel("ports/" + names[b].slug + "/")}">{esc(names[b].name)}</a>' if b in names and has_page(names[b])
            else esc(names[b].name if b in names else b)
            for b in p.based_on
        )
        based = f'<p>Se basa en: {links}.</p>'
    rank = f"#{p.rank} de la clasificación pública" if p.rank else ("Build privada: no entra en la clasificación" if p.private else "Fuera de la clasificación")
    page.body = f"""
<nav class="crumbs" aria-label="Migas"><a href="{page.rel('ports/')}">Ports</a> / <span>{esc(p.name)}</span></nav>
<section class="page-head">
  <p class="kicker"><span class="dot"></span>{esc(rank)}</p>
  <h1>{esc(p.name)}</h1>
  <p class="lead">{intro}</p>
</section>
<section class="split">
  <div class="card glow">
    <div class="lead-top"><p class="kicker">Evaluación anterior · escala de jugable = 50 %</p>{badge_verified(p)}</div>
    <div class="big-num">{esc(pct(p.score))}</div>
    {scorebar(p.score, big=True)}
    <dl class="facts"><div><dt>Fase</dt><dd>{esc(p.reached_es)}</dd></div><div><dt>FPS</dt><dd>{esc(fmt_fps(p.fps))}</dd></div>
    <div><dt>Gráfica</dt><dd>{esc(", ".join(p.gpu) or "—")}</dd></div><div><dt>Revisado</dt><dd>{time_tag(p.assessed_at)}</dd></div>{metodo}</dl>
  </div>
  {quality or '<div class="card"><p class="kicker">Calidad</p><p class="muted">La historia, los gráficos y la estabilidad solo se puntúan cuando el proyecto llega a jugable.</p></div>'}
</section>
{project_history(ctx, p)}
<section class="card prose">
  <p>{esc(p.verification_es)}.{' Las cifras las publica el propio proyecto y no están comprobadas.' if not p.verified else ''}</p>
  {based}
  <p class="small muted">NEXORIDA VI no enlaza el código, los vídeos ni las pruebas de ningún port.</p>
</section>
"""
    return page


def page_news_index(ctx: Ctx, articles: list[Article]) -> Page:
    ctx.articles = articles
    page = Page("noticias/", "Noticias de GTA VI en PC: ports, fecha y estafas",
                "Noticias de GTA VI para PC y de la escena de los ports, resumidas en español y siempre con su fuente.",
                "", nav="noticias", crumbs=[("Noticias", "noticias/")])
    tags = sorted({a.tag for a in articles})
    chips = "".join(f'<button type="button" class="fchip" data-tag="{esc(t)}" aria-pressed="false">{esc(t)}</button>' for t in tags)
    page.body = f"""
<section class="page-head"><p class="kicker"><span class="dot"></span>NEXORIDA VI</p>
<h1>Noticias de <span class="grad">GTA VI en PC</span></h1>
<p class="lead">Lo importante de la versión de PC y de los ports, resumido en español y siempre con su fuente.</p></section>
<section>
  <h2 class="sr-only">Todas las noticias</h2>
  <div class="table-tools news-tools" hidden><span class="muted small">Tema:</span>
  <button type="button" class="fchip" data-tag="" aria-pressed="true">Todas</button>{chips}</div>
  <div class="grid-3 news-grid">{"".join(article_card(page, a) for a in articles)}</div>
</section>
"""
    return page


def reading_minutes(a: Article) -> int:
    words = len(" ".join([a.title, a.lead] + a.body).split())
    return max(1, round(words / 200))


def share_links(ctx: Ctx, url: str, title: str) -> str:
    q = urllib.parse.quote
    via = f"&via={q(ctx.x_handle[1:])}" if ctx.x_handle else ""
    links = [
        *([("X", f"https://twitter.com/intent/tweet?text={q(title)}&url={q(url)}{via}", ICON_X)] if ctx.x_url else []),
        ("WhatsApp", f"https://wa.me/?text={q(title + ' ' + url)}", ICON_WA),
        ("Telegram", f"https://t.me/share/url?url={q(url)}&text={q(title)}", ICON_TG),
    ]
    out = "".join(
        f'<a class="share-btn" href="{esc(href)}" rel="noopener nofollow" target="_blank" aria-label="Compartir en {name}">{icon}</a>'
        for name, href, icon in links
    )
    out += (f'<button class="share-btn" type="button" data-copy="{esc(url)}" aria-label="Copiar enlace" hidden>{ICON_LINK}'
            f'<span class="copied" aria-live="polite"></span></button>')
    return f'<div class="share"><span class="muted small">Compartir</span>{out}</div>'


def page_article(ctx: Ctx, a: Article) -> Page:
    page = Page(f"noticias/{a.slug}/", a.title, a.lead, "", nav="noticias", og_type="article",
                crumbs=[("Noticias", "noticias/"), (a.title, f"noticias/{a.slug}/")], published=a.date)
    url = f"{ctx.base}/noticias/{a.slug}/"
    body = "".join(f"<p>{esc(par)}</p>" for par in a.body)
    sources = "".join(f'<li><a href="{esc(u)}" rel="noopener" target="_blank">{esc(n)}</a></li>' for n, u in a.sources)
    others = [o for o in ctx.articles if o.slug != a.slug]
    related = sorted(others, key=lambda o: (o.tag != a.tag, -o.date.timestamp()))[:3]
    related_html = (f'<section>{section_head("Sigue leyendo", "Más noticias")}'
                    f'<div class="grid-3">{"".join(article_card(page, o) for o in related)}</div></section>') if related else ""
    cta = social_buttons(ctx)
    cover = news_image(page, a, "article-cover", "(max-width: 900px) 100vw, 900px", eager=True)
    if a.image:
        credito = f'<figcaption>Imagen: {esc(a.image["credito"])}</figcaption>' if a.image["credito"] else ""
        cover = f'<figure class="article-figure">{cover}{credito}</figure>'
        page.og_image = (f"{ctx.base}/static/noticias/{a.image['id']}-1280.jpg", 1280, 720, a.image["alt"])
    page.body = f"""
<nav class="crumbs" aria-label="Migas"><a href="{page.rel('noticias/')}">Noticias</a> / <span>{esc(a.tag)}</span></nav>
<article class="article">
  {cover}
  <header><span class="chip">{esc(a.tag)}</span><h1>{esc(a.title)}</h1><p class="lead">{esc(a.lead)}</p>
  <p class="meta">{time_tag(a.date, long=True)} · {reading_minutes(a)} min de lectura · NEXORIDA VI</p>
  {share_links(ctx, url, a.title)}</header>
  <div class="card prose">{body}
  {f'<h2>Fuentes</h2><ul>{sources}</ul>' if sources else ''}</div>
  {f'<div class="card article-cta"><div><b>¿Quieres enterarte antes que nadie?</b><p class="muted small">Avisamos al momento de cada novedad de GTA VI en PC.</p></div><div class="cta-row">{cta}</div></div>' if cta else ''}
</article>
{related_html}
"""
    page.jsonld = [{
        "@context": "https://schema.org", "@type": "NewsArticle", "headline": a.title[:110], "description": a.lead,
        "datePublished": a.date.isoformat(), "dateModified": a.date.isoformat(), "inLanguage": "es",
        "image": [page.og_image[0] if page.og_image else f"{ctx.base}/static/og.png"],
        "author": {"@type": "Organization", "name": ctx.site["nombre"], "url": ctx.base + "/"},
        "publisher": {"@type": "Organization", "name": ctx.site["nombre"],
                      "logo": {"@type": "ImageObject", "url": f"{ctx.base}/static/icon-512.png"}},
        "mainEntityOfPage": url,
    }]
    return page


def page_security(ctx: Ctx) -> Page:
    t = ctx.tracker
    page = Page("seguridad/", "Estafas de GTA VI para PC: cómo detectarlas",
                "No existe ninguna descarga de GTA VI para PC. Los instaladores, cracks y vídeos virales son estafas o malware. Cómo reconocerlos.",
                "", nav="seguridad", crumbs=[("Seguridad", "seguridad/")])
    flagged = "".join(
        f'<li class="card"><h3>{esc(title)}</h3><p>{esc(text)}</p>{f"<span class=\"chip chip-warn\">{esc(label)}</span>" if label else ""}</li>'
        for title, text, label in t.flagged
    )
    trampas = "".join(
        f'<li class="card trap"><img src="{page.rel("static/secciones/" + icono + ".jpg")}" width="96" height="96" alt="" loading="lazy" decoding="async">'
        f'<div><h3>{esc(titulo)}</h3><p>{esc(texto)}</p>'
        + (f'<a class="more" href="{page.rel(enlace)}">Ver un caso real →</a>' if enlace else "") + '</div></li>'
        for icono, titulo, texto, enlace in [
            ("icono-instalador", "Instaladores falsos",
             "Prometen GTA VI para PC en un .exe, un .zip o un «repack». Lo que instalan suele ser malware para robar contraseñas y cuentas.",
             "noticias/estafas-gta-vi-pc-instaladores-falsos/"),
            ("icono-verificacion", "Verificaciones falsas",
             "Una supuesta comprobación de «no soy un robot» te pide pegar y ejecutar una orden en Windows. Ninguna web legítima hace eso.",
             "noticias/falso-gta-vi-nube-malware-windows/"),
            ("icono-video", "Vídeos virales",
             "Clips de «GTA VI funcionando en PC» sin fuente que llevan a descargas o encuestas. Si Rockstar no lo ha anunciado, no es real.", ""),
        ])
    page.body = f"""
<section class="page-head has-bg">{head_bg("seguridad")}<p class="kicker"><span class="dot dot-warn"></span>Seguridad</p>
<h1>No existe ninguna descarga de <span class="grad">GTA VI para PC</span></h1>
<p class="lead">Rockstar no ha lanzado GTA VI en PC y ningún proyecto serio de la comunidad ofrece el juego. Si algo promete lo contrario, es una estafa.</p></section>

<section>
  {section_head("Las trampas más comunes", "Así intentan engañarte")}
  <ul class="grid-3 plain">{trampas}</ul>
</section>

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
  {section_head("Detectado en la escena", "Estafas que circulan ahora mismo")}
  <ul class="grid-3 plain">{flagged}</ul>
  <p class="small muted note">Patrones de estafa detectados por quienes siguen la escena. No enlazamos ninguno de estos sitios.</p>
</section>
"""
    return page


def lab_requirements(ctx: Ctx) -> str:
    """Memoria y fps que miden los probadores en las 5 primeras versiones de la carrera (datos reales del Lab)."""
    lab = ctx.lab
    top = [b for b in (lab.ranked[:5] if lab else []) if b.vram and b.ram and b.fps]
    if not top:
        return ""
    vr = (min(b.vram for b in top), max(b.vram for b in top))
    rm = (min(b.ram for b in top), max(b.ram for b in top))
    fp = (min(b.fps for b in top), max(b.fps for b in top))
    return f"""<section class="card">
  <p class="kicker">Medido por la comunidad · no oficial</p>
  <h2>Lo que piden hoy los ports</h2>
  <p>En las 5 versiones que lideran la carrera, los probadores miden entre <b>{fmt_gb(vr[0])} y {fmt_gb(vr[1])}</b> de memoria de vídeo,
  entre <b>{fmt_gb(rm[0])} y {fmt_gb(rm[1])}</b> de RAM y entre <b>{fmt_dec(fp[0])} y {fmt_dec(fp[1])} fps</b>, a 1440p reescalado a 4K y sin generación de fotogramas.</p>
  <p class="small muted">Equipo de referencia del Lab: {esc(lab.reference or "—")}. Son versiones no oficiales traducidas desde Xbox: la versión de PC de Rockstar puede pedir algo muy distinto.</p>
</section>"""


def page_requisitos(ctx: Ctx, radar: dict) -> Page:
    t = ctx.tracker
    page = Page("requisitos-gta-6-pc/", "Requisitos de GTA 6 para PC: lo que se sabe",
                "Rockstar no ha publicado los requisitos de GTA VI para PC. Qué se sabe, qué es estimación y qué hardware usan los ports.",
                "", nav="requisitos", crumbs=[("Requisitos", "requisitos-gta-6-pc/")])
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
  <dl class="facts facts-col"><div><dt>Mayor puntuación con AMD</dt><dd>{best(best_amd)}</dd></div><div><dt>Mayor puntuación con NVIDIA</dt><dd>{best(best_nv)}</dd></div></dl>
  <p class="small muted">Los ports no reflejan cómo irá la versión oficial: traducen un juego hecho para Xbox y todavía van muy lentos.</p></div>
</section>
{lab_requirements(ctx)}
"""
    return page


ABOUT_SECCIONES = [
    ("gta-6-pc-fecha-de-salida/", "Radar del PC", "Vigilamos las fuentes oficiales para avisar en cuanto se anuncie la versión de PC."),
    ("noticias/", "Noticias", "Lo importante sobre GTA VI en PC, cada noticia con su fuente."),
    ("ports/", "Carrera de ports", "El progreso de los proyectos de la comunidad, medido con pruebas públicas."),
    ("seguridad/", "Estafas", "Cómo reconocer descargas falsas y webs fraudulentas antes de caer."),
    ("requisitos-gta-6-pc/", "Requisitos", "Lo que se sabe, y lo que no, sobre lo que pedirá en PC."),
    ("comunidad/", "Comunidad", "Pregunta del día, predicción semanal y nuestro Discord."),
]


def page_about(ctx: Ctx) -> Page:
    page = Page("acerca/", "Quiénes somos y aviso legal",
                "NEXORIDA VI es una web de fans en español sobre GTA VI en PC: qué ofrecemos, cómo verificamos, cómo contactar y aviso legal.", "",
                crumbs=[("Quiénes somos", "acerca/")])
    secciones = "".join(
        f'<li><a class="card com-card about-link" href="{page.rel(ruta)}"><h3>{esc(titulo)} <span aria-hidden="true">→</span></h3>'
        f'<p>{esc(texto)}</p></a></li>'
        for ruta, titulo, texto in ABOUT_SECCIONES)
    discord = (f'en <a href="{esc(ctx.site["discord"])}" rel="noopener" target="_blank">Discord</a> o '
               if safe_social_url("discord", ctx.site.get("discord")) else "")
    seg = (f' (también figura en <a href="{page.rel(".well-known/security.txt")}">security.txt</a>)'
           if (ctx.site.get("contacto_email") or "").strip() else "")
    privacidad = ("Mostramos anuncios de Google AdSense, que solo usan cookies si lo aceptas."
                  if ctx.adsense else "Sin cookies ni analítica: no seguimos lo que haces en la web.")
    page.body = f"""
<section class="page-head"><p class="kicker"><span class="dot"></span>NEXORIDA VI</p><h1>Quiénes somos</h1>
<p class="lead">Una comunidad en español que sigue la llegada de GTA VI a PC: la versión oficial y los proyectos de la comunidad, con datos verificados y sin humo.</p>
<div class="cta-row">{social_buttons(ctx)}</div></section>
<section>
  {section_head("Qué encontrarás", "Todo sobre GTA VI en PC, en un sitio")}
  <ul class="grid-3 plain">{secciones}</ul>
</section>
<section class="card prose">
<h2>Cómo trabajamos</h2>
<ul class="checks ok">
<li><b>Siempre con fuente.</b> Cada dato enlaza a su origen: comunicados de Rockstar y Take-Two, documentos oficiales y medios reconocidos. Lo que no está confirmado, lo decimos.</li>
<li><b>Sin rumores como hechos.</b> Una filtración o un «me han dicho» no es una noticia. Si algo resulta ser falso, lo explicamos.</li>
<li><b>Nada de descargas.</b> No enlazamos ni alojamos el juego, ejecutables, repositorios de ports, vídeos filtrados ni nada que permita obtener el juego.</li>
<li><b>Números sin retocar.</b> La carrera de ports usa las pruebas y reglas públicas de la comunidad, tal cual. Los datos los recopila <a href="{PORTWATCH}" rel="noopener" target="_blank">PortWatch VI</a>.</li>
<li><b>Tu privacidad, primero.</b> {privacidad} Las votaciones son anónimas y no necesitan cuenta.</li>
</ul>
<h2>¿Has visto un error?</h2>
<p>Avísanos {discord}{contacto_html(ctx)}. Lo revisamos y, si tienes razón, lo corregimos cuanto antes.
Si encuentras un fallo de seguridad en la web, escríbenos por la misma vía{seg}.</p>
</section>
<section class="card prose">
<h2>Aviso legal</h2>
{titular_html(ctx)}
<p>NEXORIDA VI es una web de fans sin relación con Rockstar Games ni con Take-Two Interactive. Grand Theft Auto, GTA y sus logotipos son marcas de sus propietarios.
Si eres titular de derechos y crees que algún contenido de esta web te afecta, {contacto_html(ctx)} y lo revisaremos.</p>
<p>Más detalles sobre los datos que tratamos en la <a href="{page.rel('privacidad/')}">política de privacidad y cookies</a>.</p>
<h2 id="condiciones">Condiciones de uso</h2>
<p>Al usar esta web aceptas estas condiciones:</p>
<ul>
<li><b>Información y enlaces.</b> La información se ofrece con fines informativos y procuramos que sea exacta, pero puede cambiar sin
aviso. Enlazamos a webs externas como fuente; no somos responsables de su contenido ni de sus políticas.</li>
<li><b>Propiedad intelectual.</b> Los textos y el diseño de esta web son de NEXORIDA VI. Puedes citarlos
con un enlace a la página original; para cualquier otro uso, pídenos permiso. Las imágenes de GTA VI y GTA Online son de
Rockstar Games: las usamos para ilustrar la información, siempre indicando su autoría, y no son nuestras. Las marcas y contenidos
de terceros son de sus propietarios.</li>
<li><b>Comunidad.</b> En las votaciones y en nuestro Discord se aplican las <a href="{page.rel('comunidad/')}#normas">normas de la comunidad</a>
(respeto, nada de descargas, trampas ni datos personales) y no se permiten votos automatizados. Podemos retirar contenido o limitar el acceso
a quien las incumpla.</li>
<li><b>Ley aplicable.</b> Estas condiciones se rigen por la legislación española.</li>
</ul>
</section>
"""
    return page


def titular_html(ctx: "Ctx") -> str:
    s = ctx.site
    if not legal_ready(s):
        return ""
    return (f'<p><b>Titular:</b> {esc(s["responsable_nombre"])} · <b>NIF:</b> {esc(s["responsable_nif"])} · '
            f'<b>Domicilio:</b> {esc(s["responsable_domicilio"])} · <b>Contacto:</b> <a href="mailto:{esc(s["contacto_email"])}">{esc(s["contacto_email"])}</a></p>')


def contacto_html(ctx: "Ctx") -> str:
    mail = (ctx.site.get("contacto_email") or "").strip()
    if mail:
        return f'escríbenos a <a href="mailto:{esc(mail)}">{esc(mail)}</a>'
    return "escríbenos por X" if ctx.x_url else "escríbenos por Discord"


def page_privacy(ctx: "Ctx") -> Page:
    page = Page("privacidad/", "Política de privacidad y cookies",
                "Qué datos trata NEXORIDA VI, qué cookies usa (y cuándo), quién aloja la web y cómo ejercer tus derechos.", "",
                crumbs=[("Privacidad y cookies", "privacidad/")])
    s = ctx.site
    resp = (f"{esc(s['responsable_nombre'])} (NIF {esc(s['responsable_nif'])})" if legal_ready(s)
            else "el titular de NEXORIDA VI")
    if ctx.adsense:
        cookies = f"""<h2>Cookies y anuncios</h2>
<p>Esta web muestra anuncios de <b>Google AdSense</b>. Google y sus socios pueden usar cookies e identificadores para mostrar
anuncios (personalizados o no), medir su rendimiento y evitar el fraude. <b>Solo se usan para anuncios personalizados si lo aceptas</b>
en el aviso de consentimiento que aparece en tu primera visita.</p>
<p>Puedes cambiar tu elección cuando quieras con el botón <button type="button" class="link-btn" data-consent>Gestionar cookies</button>
(también en el pie de cada página). Cómo usa Google estos datos:
<a href="https://policies.google.com/technologies/partner-sites" rel="noopener" target="_blank">policies.google.com/technologies/partner-sites</a>.</p>
<p>Aparte de los anuncios, NEXORIDA VI no usa cookies propias ni herramientas de analítica que te identifiquen.</p>"""
    else:
        cookies = """<h2>Cookies</h2>
<p><b>Esta web no usa cookies</b>, ni propias ni de terceros, y no tiene analítica ni anuncios. Por eso no ves ningún aviso de cookies.
Si algún día añadimos anuncios, lo indicaremos aquí y te pediremos permiso antes de usar ninguna cookie.</p>"""
    if ctx.login:
        cookies = cookies.replace("<b>Esta web no usa cookies</b>, ni propias ni de terceros",
                                  "<b>Esta web no usa cookies</b> de terceros ni de seguimiento")
        cookies = cookies.replace("Por eso no ves ningún aviso de cookies.",
                                  "La única excepción es la cookie técnica de sesión de la comunidad (abajo), que no necesita aviso porque "
                                  "solo se crea si tú inicias sesión.")
        cookies = cookies.replace("NEXORIDA VI no usa cookies propias ni herramientas de analítica que te identifiquen.",
                                  "NEXORIDA VI solo usa la cookie técnica de sesión de la comunidad (abajo) y ninguna herramienta de analítica que te identifique.")
        comunidad = f"""<h2>Comunidad: inicio de sesión con Discord</h2>
<p>Para publicar en «Busco grupo» o enviar aportes tienes que <b>iniciar sesión con Discord</b>. Discord solo nos da tu
<b>ID, nombre de usuario, nombre visible y avatar</b> (permiso «identify»): nunca tu correo, tus servidores ni tus mensajes.</p>
<ul>
<li><b>Para qué:</b> mostrar tus anuncios y aportes con tu nombre de Discord para que te puedan contactar, evitar abusos y moderar.
Base legal: prestarte el servicio que pides (art. 6.1.b RGPD) y nuestro interés legítimo en la seguridad (art. 6.1.f).</li>
<li><b>Qué se publica:</b> en los anuncios aprobados se ven tu nombre visible, tu nombre de usuario de Discord y tu avatar, y lo que escribes.
Lo aceptas expresamente al publicar. Antes de salir en la web, un moderador lo revisa en un canal privado de nuestro Discord.</li>
<li><b>Cookie de sesión:</b> <code>__Host-nx_s</code>, técnica y necesaria, solo en <code>api.nexorida.es</code>, dura 30 días o hasta que cierres sesión.
No sirve para publicidad ni seguimiento.</li>
<li><b>Pregunta del día:</b> se puede votar sin cuenta. Para que cada persona vote una vez guardamos un identificador seudónimo calculado con HMAC a partir de tu IP (en IPv6, del prefijo de tu red), distinto en cada pregunta o ronda. No guardamos tu IP en la tabla de votos y el identificador se elimina con una tarea automática pasados 8 días (las copias de seguridad de la base de datos de Cloudflare lo conservan hasta 7 días más); solo quedan los totales. La web no muestra qué opción eligió cada red.</li>
<li><b>Predicción del radar del PC:</b> se vota una vez por semana y siempre sin cuenta, aunque hayas iniciado sesión: la web no
envía tu cookie y el voto no se asocia a tu Discord. Usamos el mismo identificador seudónimo que en la pregunta del día,
distinto en cada ronda. En redes compartidas varias personas pueden contar como una.</li>
<li><b>Cuánto tiempo:</b> los anuncios se borran 7 días después de caducar; los aportes rechazados, a los 30 días; tu cuenta,
cuando la borres. Puedes <b>borrar tu cuenta y todo lo que has publicado</b> al momento desde la propia página de Comunidad.</li>
<li><b>Proveedores:</b> Cloudflare (servidor y base de datos de la API) y Discord (inicio de sesión y moderación). Pueden tratar datos
fuera del Espacio Económico Europeo con las garantías del Marco de Privacidad de Datos UE-EE. UU. y cláusulas contractuales tipo.</li>
</ul>"""
    elif ctx.api:
        comunidad = """<h2>Comunidad: pregunta del día y predicción del radar</h2>
<p>La pregunta del día y la predicción semanal del radar del PC se votan <b>sin cuenta</b>. Para que cada persona vote una vez
guardamos un identificador seudónimo calculado con HMAC a partir de tu IP (en IPv6, del prefijo de tu red), distinto en cada pregunta o ronda. No guardamos tu IP en la tabla de votos y el identificador se elimina con una tarea automática pasados 8 días (las copias de seguridad de la base de datos de Cloudflare lo conservan hasta 7 días más); solo quedan los totales. La web no muestra qué opción eligió cada red. No usamos cookies para esto. En redes compartidas varias personas pueden contar como una, así que los resultados son
orientativos.
Base legal: nuestro interés legítimo en que la votación sea justa (art. 6.1.f RGPD). La votación funciona sobre Cloudflare.</p>"""
    else:
        comunidad = ""
    contacto = contacto_html(ctx)
    # La web va directa a GitHub Pages; con el dominio propio Cloudflare solo da el DNS (y aloja la API de votación)
    hosts = ("<b>GitHub Pages</b> (alojamiento)" if "github.io" in ctx.base
             else "<b>GitHub Pages</b> (alojamiento de la web) y <b>Cloudflare</b> (DNS del dominio)")
    page.body = f"""
<section class="page-head"><p class="kicker"><span class="dot"></span>NEXORIDA VI</p><h1>Privacidad y cookies</h1>
<p class="lead">Qué datos se tratan cuando visitas esta web, qué cookies se usan y cómo ejercer tus derechos.</p></section>
<section class="card prose">
<h2>Responsable</h2>
<p>El responsable de esta web es {resp}. Para cualquier cuestión sobre privacidad, {contacto}.</p>
<h2>Qué datos se tratan</h2>
{'<p>Para leer la web <b>no te pedimos ningún dato personal</b>. Solo si participas en la comunidad tratamos los datos que se explican más abajo.</p>' if ctx.login else '<p>NEXORIDA VI no tiene registro de usuarios, formularios ni comentarios: <b>no te pedimos ningún dato personal</b>. La pregunta del día y la predicción del radar se votan sin cuenta (más abajo).</p>' if ctx.api else '<p>NEXORIDA VI no tiene registro de usuarios, formularios ni comentarios: <b>no te pedimos ningún dato personal</b>.</p>'}
<p>Como en cualquier web, los servidores que la alojan y la protegen reciben datos técnicos de tu visita (dirección IP, navegador,
página solicitada) para servirla y defenderla de abusos: {hosts}.
Nosotros no usamos esos registros para identificarte. Base legal: nuestro interés legítimo en que la web funcione y esté
protegida frente a ataques (art. 6.1.f RGPD).</p>
{cookies}
{comunidad}
<h2>Transferencias internacionales</h2>
<p>GitHub y Cloudflare son empresas de Estados Unidos, así que parte de esos datos técnicos (y, en el caso de Cloudflare, los de la
votación) pueden tratarse fuera del Espacio Económico Europeo. Ambas están adheridas al <b>Marco de Privacidad de Datos UE-EE. UU.</b>,
que la Comisión Europea reconoce con un nivel de protección equivalente al europeo (Decisión de Ejecución (UE) 2023/1795).</p>
<h2>Enlaces externos</h2>
<p>Las fuentes de las noticias y los botones de {"X, " if ctx.x_url else ""}Discord, WhatsApp o Telegram llevan a otras webs con sus propias políticas de privacidad.
Al pulsar «Compartir» no enviamos nada: es tu navegador el que abre esa web.</p>
<h2>Tus derechos</h2>
<p>Puedes ejercer tus derechos de acceso, rectificación, supresión, oposición, limitación y portabilidad contactando con nosotros,
y reclamar ante la <a href="https://www.aepd.es/" rel="noopener" target="_blank">Agencia Española de Protección de Datos</a>.</p>
<p class="small muted">Última revisión: {esc(fecha_larga(parse_dt(PRIVACY_REVISED)))}.</p>
</section>
"""
    return page


def page_404(ctx: Ctx) -> Page:
    page = Page("404.html", "Página no encontrada", "Esta página no existe.", "", noindex=True, abs_base=ctx.base)
    page.body = f"""<section class="page-head center"><p class="kicker">Error 404</p><h1>Esta página <span class="grad">no existe</span></h1>
<p class="lead">Puede que se haya movido. Prueba desde la portada.</p><div class="cta-row center"><a class="btn btn-primary" href="{page.rel('')}">Ir a la portada</a></div></section>"""
    return page
