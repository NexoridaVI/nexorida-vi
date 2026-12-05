"""Anuncios (AdSense) apagados por defecto y bien protegidos al encenderlos (sin red)."""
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
NOW = datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)
LEGAL = {"responsable_nombre": "Persona de Prueba", "responsable_nif": "00000000T",
         "responsable_domicilio": "Calle de Prueba 1, Madrid", "contacto_email": "contacto@example.com"}
NO_LEGAL = {k: "" for k in LEGAL}
CLIENT = "ca-pub-1234567890123456"


class AdsOffTest(unittest.TestCase):
    def test_default_has_no_ads_and_strict_csp(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "s"
            build.build(out, FIX, now=NOW, site_overrides={"adsense_client": "", "anuncios_activos": False,
                                                           "base_url": "https://nexoridavi.github.io/nexorida-vi"})
            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("googlesyndication", home)
            self.assertIn("script-src 'self';", home)
            self.assertNotIn("data-consent", home)
            self.assertFalse((out / "ads.txt").exists())
            priv = (out / "privacidad" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Esta web no usa cookies", priv)
            self.assertNotIn("Cloudflare</b>", priv)  # en github.io no pasa por Cloudflare


class AdsVerifyOnlyTest(unittest.TestCase):
    def test_verification_without_ads(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "s"
            build.build(out, FIX, now=NOW, site_overrides={"adsense_client": CLIENT, "anuncios_activos": False, "api_url": "", **NO_LEGAL})
            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'<meta name="google-adsense-account" content="{CLIENT}">', home)
            self.assertNotIn("googlesyndication", home)
            self.assertIn("script-src 'self';", home)
            self.assertNotIn("data-consent", home)
            self.assertEqual((out / "ads.txt").read_text(encoding="utf-8"),
                             "google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0\n")
            priv = (out / "privacidad" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Esta web no usa cookies", priv)


class AdsOnTest(unittest.TestCase):
    def test_refuses_without_legal_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                build.build(Path(tmp) / "s", FIX, now=NOW,
                            site_overrides={"adsense_client": CLIENT, "anuncios_activos": True, **NO_LEGAL})

    def test_refuses_bad_client(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                build.build(Path(tmp) / "s", FIX, now=NOW, site_overrides={"adsense_client": "pub-123", **LEGAL})

    def test_ads_enabled(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "s"
            build.build(out, FIX, now=NOW, site_overrides={"adsense_client": CLIENT, "anuncios_activos": True, **LEGAL,
                                                           "base_url": "https://nexorida.example"})
            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn(f"adsbygoogle.js?client={CLIENT}", home)
            self.assertIn('name="google-adsense-account"', home)
            self.assertIn("frame-src https:", home)
            self.assertIn("data-consent", home)
            self.assertEqual((out / "ads.txt").read_text(encoding="utf-8"),
                             "google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0\n")
            priv = (out / "privacidad" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Google AdSense", priv)
            self.assertIn("Persona de Prueba", priv)
            self.assertIn("Cloudflare</b>", priv)
            about = (out / "acerca" / "index.html").read_text(encoding="utf-8")
            self.assertIn("00000000T", about)
            self.assertIn("Calle de Prueba 1, Madrid", about)


if __name__ == "__main__":
    unittest.main()
