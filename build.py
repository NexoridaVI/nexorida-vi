"""Genera la web estática de NEXORIDA VI en _site/.

    python -I build.py                       # descarga tracker.json de PortWatch en vivo
    python -I build.py --tracker datos.json  # usa un archivo local (pruebas, sin red)
    python -I build.py --out otra_carpeta

Solo usa la biblioteca estándar de Python 3.12. Si PortWatch no responde, el script falla y
GitHub Actions no publica nada: la web que ya estaba online sigue igual.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from web import data as d  # noqa: E402
from web import render as r  # noqa: E402


def build(out: Path, tracker_path: Path | None = None, now: datetime | None = None) -> list[str]:
    now = now or datetime.now(timezone.utc)
    site = d.load_json(ROOT / "content" / "site.json")
    radar = d.load_json(ROOT / "content" / "radar.json")
    articles = d.load_articles(ROOT / "content" / "noticias.json")
    raw = d.load_tracker_file(tracker_path) if tracker_path else d.fetch_tracker()
    tracker = d.build_tracker(raw)
    ctx = r.Ctx(site=site, built=now, tracker=tracker)

    pages = [
        r.page_home(ctx, radar, articles),
        r.page_radar(ctx, radar),
        r.page_ports(ctx),
        r.page_news_index(ctx, articles),
        r.page_security(ctx),
        r.page_requisitos(ctx, radar),
        r.page_about(ctx),
        r.page_404(ctx),
    ]
    shown = {p.id for p in tracker.projects if p.tier == "tracked" or p.nuked}
    pages += [r.page_project(ctx, p) for p in tracker.projects if p.id in shown]
    pages += [r.page_article(ctx, a) for a in articles]

    paths = [p.path for p in pages]
    if len(paths) != len(set(paths)):
        dup = sorted({x for x in paths if paths.count(x) > 1})
        raise ValueError(f"Rutas duplicadas: {dup}")

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for page in pages:
        target = out / (page.path if page.path.endswith(".html") else page.path + "index.html")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(r.layout(ctx, page), encoding="utf-8")

    shutil.copytree(ROOT / "static", out / "static")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    base = ctx.base
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")

    indexable = [p for p in pages if not p.noindex]
    urls = "".join(
        f"<url><loc>{xml_escape(base + '/' + p.path)}</loc><lastmod>{now.date().isoformat()}</lastmod></url>"
        for p in indexable
    )
    (out / "sitemap.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n',
        encoding="utf-8")

    items = "".join(
        f"<item><title>{xml_escape(a.title)}</title><link>{xml_escape(f'{base}/noticias/{a.slug}/')}</link>"
        f"<guid>{xml_escape(f'{base}/noticias/{a.slug}/')}</guid><description>{xml_escape(a.lead)}</description>"
        f"<category>{xml_escape(a.tag)}</category><pubDate>{a.date.strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate></item>"
        for a in articles[:30]
    )
    (out / "feed.xml").write_text(
        f'<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>{xml_escape(site["nombre"])} · Noticias</title>'
        f"<link>{xml_escape(base)}/</link><description>{xml_escape(site['descripcion'])}</description><language>es</language>"
        f"{items}</channel></rss>\n", encoding="utf-8")
    return paths


def main() -> int:
    ap = argparse.ArgumentParser(description="Genera la web de NEXORIDA VI")
    ap.add_argument("--out", default=str(ROOT / "_site"))
    ap.add_argument("--tracker", help="tracker.json local en vez de descargarlo")
    args = ap.parse_args()
    paths = build(Path(args.out), Path(args.tracker) if args.tracker else None)
    print(f"OK: {len(paths)} páginas en {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
