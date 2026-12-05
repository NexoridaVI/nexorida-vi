"""Genera la web estática de NEXORIDA VI en _site/.

    python -I build.py                       # descarga tracker.json de PortWatch en vivo
    python -I build.py --tracker datos.json  # usa un archivo local (pruebas, sin red)
    python -I build.py --out otra_carpeta

Solo usa la biblioteca estándar de Python 3.12. Si PortWatch no responde, el script falla y
GitHub Actions no publica nada: la web que ya estaba online sigue igual.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import shutil
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit
from xml.sax.saxutils import escape as xml_escape, quoteattr

ROOT = Path(__file__).resolve().parent
MARKER = ".nexorida-build"
sys.path.insert(0, str(ROOT))

from web import data as d  # noqa: E402
from web import history as h  # noqa: E402
from web import radar as RD  # noqa: E402
from web import sec as S  # noqa: E402
from web import lab as L  # noqa: E402
from web import render as r  # noqa: E402


class _PageLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[tuple[int, str]] = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if value is None:
                continue
            if name == "id":
                self.ids.add(value)
            elif name in ("href", "src"):
                self.links.append((self.getpos()[0], value.strip()))


def check_internal_links(out: Path, base_url: str) -> None:
    """Valida los archivos y las anclas enlazados desde el HTML generado."""
    base_url = base_url.rstrip("/")
    base = urlsplit(base_url)
    prefix = unquote(base.path).rstrip("/")
    out = out.resolve()
    pages: dict[Path, _PageLinks] = {}
    for path in sorted(out.rglob("*.html")):
        page = _PageLinks()
        page.feed(path.read_text(encoding="utf-8"))
        page.close()
        pages[path] = page

    broken = []
    for path, page in pages.items():
        relative = path.relative_to(out).as_posix()
        source = f"{base_url}/{quote(relative)}"
        for line, link in page.links:
            if link.startswith("#?"):
                continue
            try:
                original = urlsplit(link)
                if original.scheme not in ("", "http", "https"):
                    continue
                target = urlsplit(urljoin(source, link))
                decoded = unquote(target.path)
                public_path = posixpath.normpath(decoded or "/")
                inside = public_path == prefix or public_path.startswith(prefix + "/")
                if original.scheme or original.netloc:
                    if (target.scheme, target.netloc.lower()) != (base.scheme, base.netloc.lower()) or not inside:
                        continue

                if not inside or "\\" in decoded or "\x00" in decoded:
                    raise ValueError("ruta fuera de la salida o no válida")
                local = public_path[len(prefix):].lstrip("/")
                destination = out / local
                if not local or decoded.endswith("/") or destination.is_dir():
                    destination /= "index.html"
                destination = destination.resolve()
                if not destination.is_relative_to(out) or not destination.is_file():
                    raise ValueError("archivo inexistente")
                if target.fragment:
                    parsed = pages.get(destination)
                    if parsed is None or unquote(target.fragment) not in parsed.ids:
                        raise ValueError("id de destino inexistente")
            except (ValueError, OSError) as exc:
                broken.append(f"{relative}:{line}: {link!r} ({exc})")
    if broken:
        raise ValueError("Enlaces internos rotos:\n" + "\n".join(broken))


def _public_project(project: d.Project) -> dict:
    return {
        "nombre": project.name,
        "porcentaje": project.score,
        "fase": project.reached_es,
        "fps": project.fps,
        "verificado": project.verified,
    }


def _public_build(b: L.LabBuild) -> dict:
    return {"nombre": b.name, "porcentaje": b.score, "modo": b.rt_es, "fps": b.fps, "probadores": b.testers,
            "jugable": b.playable, "en_revision": b.review}


def preguntas_con_fecha(cfg: dict) -> list[dict]:
    """Asigna una fecha a cada pregunta, un día tras otro desde cfg['inicio'] (hora de España)."""
    from datetime import date, timedelta
    inicio = date.fromisoformat(cfg["inicio"])
    out = []
    for i, p in enumerate(cfg["preguntas"]):
        texto, opciones = str(p["texto"]).strip(), [str(o).strip() for o in p["opciones"]]
        if not (10 <= len(texto) <= 140) or not (2 <= len(opciones) <= 5) or not all(1 <= len(o) <= 40 for o in opciones):
            raise ValueError(f"Pregunta del día no válida: {texto!r}")
        out.append({"fecha": (inicio + timedelta(days=i)).isoformat(), "texto": texto, "opciones": opciones})
    return out


def build(out: Path, tracker_path: Path | None = None, now: datetime | None = None,
          history_path: Path | None = None, community_path: Path | None = None,
          site_overrides: dict | None = None, sec_path: Path | None = None) -> list[str]:
    """history_path: historial por port (JSON). Si se da, se le añade la foto de ahora y se guarda en el mismo sitio.
    community_path: community.json de PortWatch Lab. Sin él: en vivo, o junto al tracker local si existe.
    sec_path: envíos de Take-Two a la SEC (EDGAR). Sin él: en vivo, o junto al tracker local si existe."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    site = {**d.load_json(ROOT / "content" / "site.json"), **(site_overrides or {})}
    r.adsense_client(site)  # valida la configuración de anuncios (y los datos legales si están encendidos)
    radar = d.load_json(ROOT / "content" / "radar.json")
    online = d.load_json(ROOT / "content" / "online.json")
    comunidad = d.load_json(ROOT / "content" / "comunidad.json")
    articles = d.load_articles(ROOT / "content" / "noticias.json")
    raw = d.load_tracker_file(tracker_path) if tracker_path else d.fetch_tracker()
    tracker = d.build_tracker(raw)
    if community_path is None and tracker_path is not None:
        sibling = Path(tracker_path).parent / "community.json"
        community_path = sibling if sibling.is_file() else None
    if community_path is not None:
        community = L.load_community_file(community_path)
    elif tracker_path is None:
        community = L.fetch_community()  # si falla, no se publica y sigue online la versión anterior
    else:
        community = {"builds": {}}
    nuked_lab = {x["lab"] for x in raw.get("nukedBuilds") or [] if isinstance(x, dict) and isinstance(x.get("lab"), str)}
    lab = L.build_lab(community, nuked_lab)
    effort_slugs = {p.id: p.slug for p in tracker.projects if p.tier == "tracked" or p.nuked}
    taken = set(effort_slugs.values())
    for b in lab.ranked:  # una versión del Lab nunca pisa la ficha de un proyecto del tracker
        if b.slug in taken:
            b.slug += "-lab"
        taken.add(b.slug)
    removed = L.removed_list(raw, effort_slugs)
    sec_docs = None   # None = comprobación no disponible (la página lo dice)
    cik = (radar.get("sec") or {}).get("cik", "")
    if sec_path is None and tracker_path is not None:
        sibling = Path(tracker_path).parent / "sec.json"
        sec_path = sibling if sibling.is_file() else None
    try:
        if sec_path is not None:
            sec_docs = S.recientes(S.load_file(sec_path), cik)
        elif tracker_path is None and cik:
            sec_docs = S.recientes(S.fetch(cik, site.get("contacto_email") or ""), cik)
    except Exception as e:  # noqa: BLE001 — la SEC nunca debe tumbar la web
        print(f"Aviso: sin datos de la SEC ({e.__class__.__name__})")
        sec_docs = None
    hist = h.load(history_path)
    added = h.merge(hist, tracker) + h.merge_lab(hist, lab)
    ctx = r.Ctx(site=site, built=now, tracker=tracker, history=hist, lab=lab, removed=removed,
                last_change=h.last_change(hist),
                asset_v=hashlib.sha256((ROOT / "static" / "style.css").read_bytes()
                                       + (ROOT / "static" / "app.js").read_bytes()
                                       + (ROOT / "static" / "comunidad.js").read_bytes()).hexdigest()[:10])

    pages = [
        r.page_home(ctx, radar, articles, online["estado"]["titulo"]),
        RD.page_radar(ctx, radar, sec_docs),
        r.page_online(ctx, online),
        r.page_community(ctx, comunidad),
        r.page_ports(ctx),
        r.page_news_index(ctx, articles),
        r.page_security(ctx),
        r.page_requisitos(ctx, radar),
        r.page_about(ctx),
        r.page_privacy(ctx),
        r.page_404(ctx),
    ]
    shown = {p.id for p in tracker.projects if p.tier == "tracked" or p.nuked}
    pages += [r.page_project(ctx, p) for p in tracker.projects if p.id in shown]
    pages += [r.page_lab_build(ctx, b) for b in lab.ranked]
    pages += [r.page_article(ctx, a) for a in articles]

    paths = [p.path for p in pages]
    if len(paths) != len(set(paths)):
        dup = sorted({x for x in paths if paths.count(x) > 1})
        raise ValueError(f"Rutas duplicadas: {dup}")

    out = out.resolve()
    if out.exists():
        # Solo se borra una carpeta vacía o una salida anterior de este generador (lleva la marca).
        if any(out.iterdir()) and not (out / MARKER).is_file():
            raise ValueError(f"{out} no está vacía y no es una salida de build.py: no se borra")
        if out in (ROOT, ROOT.parent, Path.home()) or ROOT.is_relative_to(out):
            raise ValueError(f"Carpeta de salida peligrosa: {out}")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / MARKER).write_text("Salida generada por nexorida-web/build.py\n", encoding="utf-8")
    for page in pages:
        target = out / (page.path if page.path.endswith(".html") else page.path + "index.html")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(r.layout(ctx, page), encoding="utf-8")

    shutil.copytree(ROOT / "static", out / "static")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    base = ctx.base
    if ctx.adsense_account:  # archivo que pide AdSense en la raíz del dominio (también para la verificación)
        pub = ctx.adsense_account.removeprefix("ca-")
        (out / "ads.txt").write_text(f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
    contacto = ctx.site.get("contacto_email", "")
    if contacto:  # RFC 9116: a quién avisar si alguien encuentra un fallo de seguridad (caduca y se renueva al publicar)
        wk = out / ".well-known"
        wk.mkdir(exist_ok=True)
        caduca = (ctx.built + timedelta(days=180)).strftime("%Y-%m-%dT00:00:00Z")
        (wk / "security.txt").write_text(
            f"Contact: mailto:{contacto}\nExpires: {caduca}\nPreferred-Languages: es, en\n"
            f"Canonical: {base}/.well-known/security.txt\n", encoding="utf-8")

    indexable = [p for p in pages if not p.noindex]
    frequencies = {p.path: "daily" for p in indexable if p.path.startswith("ports/")}
    frequencies.update({"": "hourly", "ports/": "hourly"})
    article_dates = {f"noticias/{a.slug}/": a.date.date().isoformat() for a in articles}
    generated_date = now.date().isoformat()
    urls = "".join(
        f"<url><loc>{xml_escape(base + '/' + p.path)}</loc>"
        f"<lastmod>{article_dates.get(p.path, generated_date)}</lastmod>"
        f"<changefreq>{frequencies.get(p.path, 'weekly')}</changefreq></url>"
        for p in indexable
    )
    (out / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n',
        encoding="utf-8")

    items = "".join(
        f"<item><title>{xml_escape(a.title)}</title><link>{xml_escape(f'{base}/noticias/{a.slug}/')}</link>"
        f"<guid>{xml_escape(f'{base}/noticias/{a.slug}/')}</guid><description>{xml_escape(a.lead)}</description>"
        f"<category>{xml_escape(a.tag)}</category><pubDate>{format_datetime(a.date)}</pubDate></item>"
        for a in articles[:30]
    )
    (out / "feed.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">'
        f'<channel><title>{xml_escape(site["nombre"])} · Noticias</title>'
        f"<link>{xml_escape(base)}/</link><description>{xml_escape(site['descripcion'])}</description><language>es</language>"
        f'<atom:link href={quoteattr(base + "/feed.xml")} rel="self" type="application/rss+xml"/>'
        f"<lastBuildDate>{format_datetime(now.astimezone(timezone.utc), usegmt=True)}</lastBuildDate><ttl>60</ttl>"
        f"{items}</channel></rss>\n", encoding="utf-8")

    icons = [{"src": "static/favicon.svg", "sizes": "any", "type": "image/svg+xml"}]
    for size in (192, 512):
        icon = f"static/icon-{size}.png"
        if (out / icon).is_file():
            icons.append({"src": icon, "sizes": f"{size}x{size}", "type": "image/png"})
    manifest = {
        "name": site["nombre"],
        "short_name": site.get("nombre_corto") or site.get("short_name") or site["nombre"],
        "lang": "es",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": "#07060d",
        "theme_color": "#07060d",
        "icons": icons,
    }
    (out / "manifest.webmanifest").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    status = {
        "updated": (lab.updated or tracker.updated).isoformat() if (lab.updated or tracker.updated) else None,
        "ultimo_cambio": ctx.last_change.isoformat() if ctx.last_change else None,
        "lider": _public_build(lab.leader) if lab.leader else None,
        "top10": [_public_build(b) for b in lab.ranked[:10]],
        "contadores": {"en_carrera": len(lab.ranked), "probadores": lab.testers_total,
                       "informes": lab.reports_total, "retirados": len(removed)},
    }
    (out / "data").mkdir(exist_ok=True)
    # Pregunta del día: la API de comunidad lee este archivo (fechas consecutivas desde «inicio»).
    (out / "data" / "preguntas.json").write_text(
        json.dumps({"preguntas": preguntas_con_fecha(d.load_json(ROOT / "content" / "preguntas.json"))}, ensure_ascii=False),
        encoding="utf-8")
    (out / "data" / "estado.json").write_text(
        json.dumps(status, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    check_internal_links(out, base)
    # El historial también se publica (sin ninguna URL) y solo se guarda si la web se ha generado entera.
    h.save(hist, out / "data" / "historial.json")
    if history_path and added:
        h.save(hist, Path(history_path))
    return paths


def main() -> int:
    ap = argparse.ArgumentParser(description="Genera la web de NEXORIDA VI")
    ap.add_argument("--out", default=str(ROOT / "_site"))
    ap.add_argument("--tracker", help="tracker.json local en vez de descargarlo")
    ap.add_argument("--historial", help="historial por port: se lee, se le añade la foto de ahora y se guarda")
    ap.add_argument("--community", help="community.json de PortWatch Lab local en vez de descargarlo")
    args = ap.parse_args()
    paths = build(Path(args.out), Path(args.tracker) if args.tracker else None,
                  history_path=Path(args.historial) if args.historial else None,
                  community_path=Path(args.community) if args.community else None)
    print(f"OK: {len(paths)} páginas en {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
