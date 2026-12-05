"""Pruebas sin red: python -I -m unittest discover -s tests (desde la carpeta del proyecto)."""
from __future__ import annotations

import sys
import tempfile
import unittest
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402
from web import data as d  # noqa: E402
from web import scoring as sc  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "tracker.json"
NOW = datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)


class ScoringTest(unittest.TestCase):
    def test_ladder(self):
        self.assertEqual(sc.score_effort({"gta": {"loads": 1, "boots": 1, "menu": 0.5}}).score, 25.0)
        self.assertEqual(sc.score_effort({"gta": {"loads": 1}}).reached, "loads")

    def test_playable_quality(self):
        s = sc.score_effort({"gta": {"loads": 1, "boots": 1, "menu": 1, "world": 1, "playable": 1,
                                     "story": 0.5, "render": 0.85, "fps": 22, "stability": "stable"}})
        # 50 + 50 * (0.35*0.5 + 0.25*0.85 + 0.2*22/30 + 0.2*1) = 86.7
        self.assertEqual(s.score, 86.7)
        self.assertTrue(s.playable)

    def test_groundwork_and_manual(self):
        self.assertEqual(sc.score_effort({"groundwork": {"loader": 1, "shaders": 0.5}}).score, 3.4)
        self.assertEqual(sc.score_effort({"manualScore": 120}).score, 100)

    def test_ranking_excludes_private_nuked_watchlist(self):
        data = d.load_tracker_file(FIXTURE)
        ids = [e["id"] for e, _ in sc.ranking(data)]
        self.assertEqual(ids, ["alpha", "beta"])


class DataTest(unittest.TestCase):
    def test_tracker_model(self):
        t = d.build_tracker(d.load_tracker_file(FIXTURE))
        self.assertEqual(t.leader.name, "Alpha")
        self.assertEqual(t.overall.name, "Alpha")
        self.assertEqual([p.name for p in t.private], ["Gamma"])
        self.assertEqual([p.name for p in t.nuked], ["Delta"])
        self.assertEqual([n.id for n in t.news], ["2026-11-26-ejemplo"])  # el id con ../ se descarta
        self.assertEqual(t.flagged[1][0], "Otro patrón sospechoso")  # patrón desconocido: texto genérico
        self.assertEqual(t.counts["tracked"], 3)

    def test_source_urls(self):
        self.assertIsNone(d.safe_source_url("https://github.com/a/b"))
        self.assertIsNone(d.safe_source_url("http://example.com"))
        self.assertIsNone(d.safe_source_url("https://mega.nz/file/x"))
        self.assertEqual(d.safe_source_url("https://www.videogameschronicle.com/x"), "https://www.videogameschronicle.com/x")
        self.assertIsNone(d.safe_portwatch_url("https://portwatch-vi.xyz/../x\"><script>"))

    def test_source_urls_hardened(self):
        bad = ["https://evil.com@github.com/a", "https://github.com.:443/x", "https://user:pw@example.com/",
               "https://example.com:8080/", "https://example.com/juego.exe", "https://sub.mega.nz/f",
               "https://bit.ly/abc", "https://example.com/a b", "javascript:alert(1)", "https:///nohost"]
        for url in bad:
            self.assertIsNone(d.safe_source_url(url), url)
        self.assertEqual(d.safe_social_url("x", "https://x.com/NEXORIAVI"), "https://x.com/NEXORIAVI")
        self.assertIsNone(d.safe_social_url("x", "https://x.com.evil.io/a"))
        self.assertIsNone(d.safe_social_url("discord", "https://discord.gg.evil.io/a"))

    def test_bad_slug(self):
        with self.assertRaises(ValueError):
            d._safe_slug("../../etc")
        with self.assertRaises(ValueError):
            d._safe_slug("Mayúsculas")

    def test_duplicate_and_junk_efforts(self):
        raw = d.load_tracker_file(FIXTURE)
        raw["efforts"] = raw["efforts"] + [raw["efforts"][0], "basura", 42]
        t = d.build_tracker(raw)
        self.assertEqual([p.name for p in t.projects].count("Alpha"), 1)

    def test_bad_tracker(self):
        with self.assertRaises(ValueError):
            d.validate({"efforts": []})


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "_site"
        cls.paths = build.build(cls.out, FIXTURE, now=NOW)
        cls.html = {p: p.read_text(encoding="utf-8") for p in cls.out.rglob("*") if p.suffix in (".html", ".xml", ".txt")}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_pages_exist(self):
        for rel in ("index.html", "gta-6-pc-fecha-de-salida/index.html", "ports/index.html", "ports/alpha/index.html",
                    "ports/gamma/index.html", "ports/delta/index.html", "noticias/index.html", "seguridad/index.html",
                    "requisitos-gta-6-pc/index.html", "acerca/index.html", "404.html", "sitemap.xml", "robots.txt",
                    "feed.xml", "static/style.css", "static/og.png", ".nojekyll"):
            self.assertTrue((self.out / rel).exists(), rel)
        self.assertFalse((self.out / "ports" / "epsilon").exists())  # watchlist: sin ficha

    def test_no_repo_or_download_links(self):
        for path, text in self.html.items():
            for bad in ("github.com", "someone/alpha-port", "other/beta", "gone/delta"):
                self.assertNotIn(bad, text, f"{bad} en {path}")

    def test_escaping(self):
        joined = "".join(self.html.values())
        self.assertNotIn("<script>alert(1)</script>", joined)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", joined)
        self.assertNotIn("<b>bold</b>", joined)

    def test_relative_links_and_404(self):
        ficha = (self.out / "ports" / "alpha" / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="../../static/style.css?v=', ficha)
        notfound = (self.out / "404.html").read_text(encoding="utf-8")
        self.assertIn('href="https://nexorida.es/static/style.css?v=', notfound)
        self.assertIn('<meta name="robots" content="noindex">', notfound)

    def test_social_and_live_pill(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn('href="https://discord.gg/nexoridavi"', home)
        # X está apagado en site.json («x_activo»: false): no debe aparecer en ninguna parte.
        self.assertNotIn("x.com/NEXORIAVI", home)
        self.assertNotIn("Síguenos en X", home)
        self.assertNotIn("twitter:site", home)
        # La hora es la de los datos de los ports (campo 'updated' de PortWatch), no la de generación.
        self.assertIn('data-updated="2026-11-27T08:00:00+00:00"', home)  # último cambio real: hora de PortWatch Lab
        self.assertIn("<span><span class=\"live-w\">Actualizado </span><b>hace 2 h</b></span>", home)

    def test_refuses_foreign_out_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "mis-fotos.txt").write_text("no borrar", encoding="utf-8")
            with self.assertRaises(ValueError):
                build.build(Path(tmp), FIXTURE, now=NOW)
            self.assertTrue((Path(tmp) / "mis-fotos.txt").exists())

    def test_ticker_expires(self):
        # «Última hora» sale hasta 72 h después de la noticia más reciente y luego desaparece.
        latest = max(dt for dt in (d.parse_dt(a["fecha"]) for a in json.loads(
            (ROOT / "content" / "noticias.json").read_text(encoding="utf-8"))))
        with tempfile.TemporaryDirectory() as tmp:
            build.build(Path(tmp) / "a", FIXTURE, now=latest + timedelta(hours=1))
            self.assertIn('class="ticker"', (Path(tmp) / "a" / "index.html").read_text(encoding="utf-8"))
            build.build(Path(tmp) / "b", FIXTURE, now=latest + timedelta(days=4))
            self.assertNotIn('class="ticker"', (Path(tmp) / "b" / "index.html").read_text(encoding="utf-8"))

    def test_sitemap_skips_404(self):
        sitemap = (self.out / "sitemap.xml").read_text(encoding="utf-8")
        self.assertIn("/ports/alpha/</loc>", sitemap)
        self.assertNotIn("404", sitemap)


if __name__ == "__main__":
    unittest.main()
