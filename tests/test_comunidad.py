"""Comunidad interactiva: apagada sin API, encendida con API y datos del responsable (sin red)."""
from __future__ import annotations

import json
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
API = "https://api.nexorida.example"


class ComunidadOffTest(unittest.TestCase):
    def test_sin_api_no_hay_partes_interactivas(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "s"
            build.build(out, FIX, now=NOW, site_overrides={"api_url": "", "comunidad_login": False, **NO_LEGAL})
            com = (out / "comunidad" / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("data-api", com)
            self.assertNotIn("comunidad.js", com)
            self.assertIn("connect-src 'none'", com)
            self.assertIn("Busco grupo", com)  # aparece como función próxima
            self.assertNotIn("Ya disponible</span><h3>Busco grupo", com)
            priv = (out / "privacidad" / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("nx_s", priv)

    def test_preguntas_con_fecha(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "s"
            build.build(out, FIX, now=NOW, site_overrides={"api_url": "", "comunidad_login": False, **NO_LEGAL})
            data = json.loads((out / "data" / "preguntas.json").read_text(encoding="utf-8"))["preguntas"]
            self.assertGreaterEqual(len(data), 30)
            fechas = [p["fecha"] for p in data]
            self.assertEqual(len(set(fechas)), len(fechas))
            self.assertEqual(fechas, sorted(fechas))
            self.assertTrue(all(2 <= len(p["opciones"]) <= 5 for p in data))


class ComunidadOnTest(unittest.TestCase):
    def test_login_exige_datos_del_responsable(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                build.build(Path(tmp) / "s", FIX, now=NOW, site_overrides={"api_url": API, "comunidad_login": True,
                                                                           **NO_LEGAL, "contacto_email": "c@example.com"})

    def test_api_sin_correo_no(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                build.build(Path(tmp) / "s", FIX, now=NOW, site_overrides={"api_url": API, **NO_LEGAL})

    def test_sin_login_solo_pregunta(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "s"
            build.build(out, FIX, now=NOW, site_overrides={"api_url": API, "comunidad_login": False, "adsense_client": "",
                                                           **NO_LEGAL, "contacto_email": "c@example.com"})
            com = (out / "comunidad" / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-login="0"', com)
            self.assertIn('id="pregunta"', com)
            self.assertNotIn('id="grupos"', com)
            self.assertNotIn('id="participa"', com)
            self.assertNotIn("Ya disponible</span><h3>Busco grupo", com)
            priv = (out / "privacidad" / "index.html").read_text(encoding="utf-8")
            self.assertIn("pregunta del día", priv)
            self.assertNotIn("nx_s", priv)
            self.assertIn("Esta web no usa cookies</b>, ni propias", priv)
            self.assertIn("c@example.com", priv)

    def test_api_mal_formada(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                build.build(Path(tmp) / "s", FIX, now=NOW, site_overrides={"api_url": "http://api.nexorida.example", **LEGAL})

    def test_con_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "s"
            build.build(out, FIX, now=NOW, site_overrides={"api_url": API, "comunidad_login": True, "adsense_client": "", **LEGAL})
            com = (out / "comunidad" / "index.html").read_text(encoding="utf-8")
            self.assertIn(f'data-api="{API}"', com)
            self.assertIn("static/comunidad.js?v=", com)
            self.assertIn(f"connect-src 'self' {API}", com)
            self.assertIn("img-src 'self' data: https://cdn.discordapp.com", com)
            for sec in ('id="pregunta"', 'id="grupos"', 'id="participa"', 'id="aportes"'):
                self.assertIn(sec, com)
            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn('data-c="home"', home)
            self.assertIn("comunidad.js", home)
            radar = (out / "gta-6-pc-fecha-de-salida" / "index.html").read_text(encoding="utf-8")
            self.assertIn('class="card pred radar-pred"', radar)  # la predicción del radar usa la API
            self.assertIn("comunidad.js", radar)
            noticias = (out / "noticias" / "index.html").read_text(encoding="utf-8")
            self.assertNotIn("comunidad.js", noticias)
            priv = (out / "privacidad" / "index.html").read_text(encoding="utf-8")
            self.assertIn("nx_s", priv)
            self.assertIn("identify", priv)
            self.assertIn("Persona de Prueba", priv)


if __name__ == "__main__":
    unittest.main()
