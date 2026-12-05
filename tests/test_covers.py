"""Portadas propias de las noticias: SVG generado, sin imágenes externas y estable por slug."""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402
from web import covers as CV  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "tracker.json"
NOW = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)


class PortadaTest(unittest.TestCase):
    def test_estable_y_decorativa(self):
        a = CV.portada("una-noticia", "DMCA", "Take-Two retira 3.007 copias")
        self.assertEqual(a, CV.portada("una-noticia", "DMCA", "Take-Two retira 3.007 copias"))
        self.assertNotEqual(a, CV.portada("otra-noticia", "DMCA", "Take-Two retira 3.007 copias"))
        self.assertIn('aria-hidden="true"', a)
        self.assertIn(">3.007<", a)
        self.assertNotRegex(a, r"<image|href=|<script")    # nada de fotos ni enlaces de terceros

    def test_cifras(self):
        self.assertEqual(CV.cifra("Belobug lidera con un 91,3 %"), "91,3\u202f%")
        self.assertEqual(CV.cifra("casi 13.900 repositorios"), "13.900")
        self.assertEqual(CV.cifra("desde el 17 de diciembre"), "")

    def test_escapa_el_titulo(self):
        self.assertNotIn("<b>", CV.portada("x", "Ports", "<b>1.000</b>"))

    def test_pagina_de_noticias(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "s"
            build.build(out, FIX, now=NOW, site_overrides={"api_url": "", "comunidad_login": False})
            html = (out / "noticias" / "index.html").read_text(encoding="utf-8")
            tarjetas = html.count('class="card news-card"')
            self.assertGreater(tarjetas, 0)
            self.assertEqual(html.count('class="news-cover"'), tarjetas)
            ids = re.findall(r'<linearGradient id="([^"]+)"', html)
            self.assertEqual(len(ids), len(set(ids)))           # ids únicos aunque haya varias portadas
            art = next((out / "noticias").glob("*/index.html")).read_text(encoding="utf-8")
            self.assertIn('class="article-cover"', art)


if __name__ == "__main__":
    unittest.main()
