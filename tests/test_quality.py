"""Pruebas de publicación sin red y con salida temporal."""
from __future__ import annotations

import json
import unittest
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

from test_build import FIXTURE, NOW, ROOT, build, d


class PageMetadata(HTMLParser):
    def __init__(self, path: Path):
        super().__init__()
        self.lang = None
        self.h1_count = 0
        self.titles: list[str] = []
        self.descriptions: list[str] = []
        self.noindex = False
        self.in_head = False
        self.in_title = False
        self.feed(path.read_text(encoding="utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "html":
            self.lang = attrs.get("lang")
        elif tag == "head":
            self.in_head = True
        elif tag == "h1":
            self.h1_count += 1
        elif self.in_head and tag == "title":
            self.in_title = True
            self.titles.append("")
        elif self.in_head and tag == "meta":
            name = (attrs.get("name") or "").lower()
            content = attrs.get("content") or ""
            if name == "description":
                self.descriptions.append(content.strip())
            elif name == "robots":
                self.noindex |= "noindex" in content.lower().replace(",", " ").split()

    def handle_endtag(self, tag):
        if tag == "head":
            self.in_head = False
        elif tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.titles[-1] += data


class QualityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.out = Path(tmp.name) / "site"
        cls.site = json.loads((ROOT / "content/site.json").read_text(encoding="utf-8"))
        cls.base = cls.site["base_url"].rstrip("/")
        build.build(cls.out, FIXTURE, now=NOW)
        cls.pages = {
            path.relative_to(cls.out).as_posix(): PageMetadata(path)
            for path in sorted(cls.out.rglob("*.html"))
        }

    def test_internal_links_pass(self):
        build.check_internal_links(self.out, self.base)

    def test_build_reports_broken_links_and_fragments(self):
        layout = build.r.layout

        def inject_links(ctx, page):
            html = layout(ctx, page)
            if page.path == "ports/alpha/":
                injected = f"""
<a href="../../noticias/?orden=fecha#main">Válido</a>
<a href="{self.base}/ports/#%6dain">Válido</a>
<a href="#?vista=tabla">Ignorado</a>
<a href="mailto:pruebas@example.invalid">Ignorado</a>
<img src="https://example.invalid/externo.png">
<img src="../../static/inexistente.png">
<a href="../../noticias/#id-inexistente">Fragmento roto</a>
"""
                html = html.replace("</body>", injected + "</body>")
            return html

        with TemporaryDirectory() as tmp, patch.object(build.r, "layout", side_effect=inject_links):
            with self.assertRaises(ValueError) as raised:
                build.build(Path(tmp) / "site", FIXTURE, now=NOW)
        header, *errors = str(raised.exception).splitlines()
        self.assertEqual(header, "Enlaces internos rotos:")
        self.assertEqual(len(errors), 2, errors)
        self.assertTrue(all(line.startswith("ports/alpha/index.html:") for line in errors), errors)
        self.assertIn("../../static/inexistente.png", errors[0])
        self.assertIn("../../noticias/#id-inexistente", errors[1])

    def test_sitemap(self):
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        sitemap = ET.parse(self.out / "sitemap.xml")
        urls = {
            entry.findtext("s:loc", namespaces=ns): (
                entry.findtext("s:lastmod", namespaces=ns),
                entry.findtext("s:changefreq", namespaces=ns),
            )
            for entry in sitemap.findall("s:url", ns)
        }
        date = NOW.date().isoformat()
        self.assertNotIn(f"{self.base}/404.html", urls)
        self.assertEqual(urls[f"{self.base}/"], (date, "hourly"))
        self.assertEqual(urls[f"{self.base}/ports/"], (date, "hourly"))
        self.assertEqual(urls[f"{self.base}/ports/alpha/"], (date, "daily"))
        self.assertEqual(urls[f"{self.base}/noticias/"], (date, "weekly"))
        articles = json.loads((ROOT / "content/noticias.json").read_text(encoding="utf-8"))
        self.assertTrue(articles)
        for article in articles:
            slug = article.get("slug") or d.slugify(article["titulo"])
            url = f"{self.base}/noticias/{slug}/"
            with self.subTest(url=url):
                self.assertEqual(urls[url], (article["fecha"][:10], "weekly"))

    def test_feed(self):
        rss = ET.parse(self.out / "feed.xml").getroot()
        self.assertEqual(rss.tag, "rss")
        channel = rss.find("channel")
        self.assertIsNotNone(channel)
        self_link = channel.find("{http://www.w3.org/2005/Atom}link[@rel='self']")
        self.assertIsNotNone(self_link)
        self.assertEqual(self_link.get("href"), f"{self.base}/feed.xml")
        self.assertEqual(self_link.get("type"), "application/rss+xml")
        self.assertEqual(parsedate_to_datetime(channel.findtext("lastBuildDate")), NOW)
        self.assertEqual(channel.findtext("ttl"), "60")

    def test_manifest(self):
        manifest = json.loads((self.out / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(manifest["name"], self.site["nombre"])
        self.assertEqual(manifest["short_name"], self.site.get("nombre_corto")
                         or self.site.get("short_name") or self.site["nombre"])
        for key, value in {
            "lang": "es", "start_url": "./", "scope": "./", "display": "standalone",
            "background_color": "#07060d", "theme_color": "#07060d",
        }.items():
            self.assertEqual(manifest[key], value, key)
        icons = [{"src": "static/favicon.svg", "sizes": "any", "type": "image/svg+xml"}]
        for size in (192, 512):
            src = f"static/icon-{size}.png"
            if (ROOT / src).is_file():
                icons.append({"src": src, "sizes": f"{size}x{size}", "type": "image/png"})
        self.assertEqual(manifest["icons"], icons)
        for icon in icons:
            self.assertTrue((self.out / icon["src"]).is_file(), icon["src"])

    def test_public_status(self):
        raw = (self.out / "data/estado.json").read_text(encoding="utf-8")
        self.assertNotIn("github.com", raw.lower())
        status = json.loads(raw)
        self.assertEqual(set(status), {"updated", "ultimo_cambio", "lider", "top10", "contadores"})
        self.assertEqual(status["updated"], "2026-11-27T08:00:00+00:00")  # hora de community.json (PortWatch Lab)
        # La carrera del Lab: «cuatro» está retirada y «tres» no tiene probadores suficientes
        self.assertEqual([entry["nombre"] for entry in status["top10"]], ["Uno", "Dos <b>raro</b>"])
        self.assertEqual(status["lider"], status["top10"][0])
        for entry in status["top10"]:
            self.assertEqual(set(entry), {"nombre", "porcentaje", "modo", "fps", "probadores", "jugable", "en_revision"})
        self.assertEqual(status["contadores"]["en_carrera"], 2)

    def test_indexable_titles_and_descriptions(self):
        titles = {}
        descriptions = {}
        for path, page in self.pages.items():
            if page.noindex:
                continue
            with self.subTest(path=path):
                self.assertEqual(len(page.titles), 1)
                self.assertEqual(len(page.descriptions), 1)
                title = page.titles[0].strip()
                description = page.descriptions[0]
                self.assertTrue(title)
                self.assertNotIn(title, titles, f"Título repetido en {titles.get(title)}")
                self.assertNotIn(description, descriptions,
                                 f"Descripción repetida en {descriptions.get(description)}")
                titles[title] = descriptions[description] = path
                self.assertTrue(50 <= len(description) <= 170, f"Descripción de {len(description)} caracteres")
        self.assertTrue(titles)

    def test_headings_and_language(self):
        for path, page in self.pages.items():
            with self.subTest(path=path):
                self.assertEqual(page.lang, "es")
                self.assertEqual(page.h1_count, 1)
