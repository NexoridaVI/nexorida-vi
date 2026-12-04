"""Páginas de GTA 6 Online y Comunidad, y las dos respuestas de la portada (sin red)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "tracker.json"
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


class OnlineCommunityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "s"
        build.build(cls.out, FIX, now=NOW)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_online_page(self):
        html = (self.out / "gta-6-online" / "index.html").read_text(encoding="utf-8")
        self.assertIn('"@type": "FAQPage"', html)
        self.assertIn("GTA Online no es GTA 6 Online", html)
        self.assertIn("Sin anunciar", html)
        self.assertIn('href="https://discord.gg/', html)

    def test_community_page(self):
        html = (self.out / "comunidad" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Ya disponible", html)
        self.assertIn("Próximamente", html)
        self.assertIn("Normas", html)

    def test_home_answers_and_nav(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("¿Existe GTA 6 Online?", home)
        self.assertIn('href="gta-6-online/"', home)
        self.assertIn("Avísame en Discord", home)
        self.assertIn('href="comunidad/"', home)
        self.assertIn('class="race-split"', home)  # la carrera sigue en la portada


if __name__ == "__main__":
    unittest.main()
