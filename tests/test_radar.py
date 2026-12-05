"""Radar del PC: datos con fuente, cuentas con precedentes, vigilancia de la SEC y estados por fecha (sin red)."""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402
from web import radar as RD  # noqa: E402
from web import sec as S  # noqa: E402

FIX = ROOT / "tests" / "fixtures" / "tracker.json"
NOW = datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)
RADAR = json.loads((ROOT / "content" / "radar.json").read_text(encoding="utf-8"))
SEC = json.loads((ROOT / "tests" / "fixtures" / "sec.json").read_text(encoding="utf-8"))
OFF = {"api_url": "", "comunidad_login": False}


def construir(tmp: str, **over) -> Path:
    out = Path(tmp) / "s"
    build.build(out, FIX, now=NOW, site_overrides={**OFF, **over})
    return out


class DatosTest(unittest.TestCase):
    def test_radar_json_valido(self):
        RD.validar(RADAR)

    def test_precedentes_cuadran(self):
        p = {x["juego"]: x for x in RD.precedentes(RADAR)}
        self.assertEqual((p["GTA IV"]["espera"], p["GTA IV"]["plazo"]), (217, 118))
        self.assertEqual((p["GTA V"]["espera"], p["GTA V"]["plazo"]), (574, 309))
        self.assertEqual((p["Red Dead Redemption 2"]["espera"], p["Red Dead Redemption 2"]["plazo"]), (375, 32))
        self.assertLess(p["GTA San Andreas"]["aviso"], 0)  # se anunció para PC antes de salir en PS2

    def test_validar_rechaza_errores(self):
        casos = []
        r = copy.deepcopy(RADAR); r["vigilancia"][0]["fuentes"][0]["estado"] = "quizas"; casos.append(r)
        r = copy.deepcopy(RADAR); r["vigilancia"][0]["fuentes"][0]["url"] = "https://github.com/x/y"; casos.append(r)
        r = copy.deepcopy(RADAR); r["bitacora"].reverse(); casos.append(r)
        r = copy.deepcopy(RADAR); r["estado"]["fecha_pc"] = "2027-02-01"; casos.append(r)  # fecha sin anuncio
        r = copy.deepcopy(RADAR); r["precedentes"][0]["pc"] = "2001-01-01"; casos.append(r)
        r = copy.deepcopy(RADAR); r["cuenta_anuncio"] = ["Juego inventado"]; casos.append(r)
        for c in casos:
            with self.assertRaises(ValueError):
                RD.validar(c)

    def test_validar_tipos_y_anuncio(self):
        r = copy.deepcopy(RADAR); r["estado"]["anunciado"] = "false"
        with self.assertRaises(ValueError):
            RD.validar(r)
        r = copy.deepcopy(RADAR); r["estado"]["anunciado"] = True   # anunciado sin fecha de anuncio
        with self.assertRaises(ValueError):
            RD.validar(r)
        r["estado"]["fecha_anuncio"] = "2027-01-20"
        RD.validar(r)

    def test_hoy_en_madrid(self):
        self.assertEqual(RD.hoy_madrid(datetime(2027, 4, 1, 22, 30, tzinfo=timezone.utc)), date(2027, 4, 2))   # verano
        self.assertEqual(RD.hoy_madrid(datetime(2026, 12, 31, 22, 59, tzinfo=timezone.utc)), date(2026, 12, 31))  # invierno
        self.assertEqual(RD.hoy_madrid(datetime(2026, 12, 31, 23, 0, tzinfo=timezone.utc)), date(2027, 1, 1))

    def test_estado_ventana_por_fecha(self):
        win = RADAR["ventana_rumor"]
        self.assertEqual(RD.estado_ventana(win, date(2026, 12, 5), False)["cls"], "pend")
        en = RD.estado_ventana(win, date(2027, 2, 14), False)
        self.assertEqual(en["cls"], "live")
        self.assertTrue(0 < en["pct"] < 100)
        self.assertEqual(RD.estado_ventana(win, date(2027, 4, 1), False)["cls"], "late")
        self.assertEqual(RD.estado_ventana(win, date(2027, 2, 1), True, date(2027, 1, 20))["cls"], "done")  # anuncio en plena ventana


class SecTest(unittest.TestCase):
    def test_solo_documentos_relevantes(self):
        docs = S.recientes(SEC, "0000946581")
        self.assertEqual([x["form"] for x in docs], ["8-K", "10-Q", "8-K"])
        self.assertEqual(docs[0]["fecha"], date(2026, 11, 20))
        self.assertTrue(docs[0]["url"].startswith("https://www.sec.gov/Archives/edgar/data/946581/"))
        self.assertEqual(docs[2]["etiqueta"], "Comunicado sobre resultados")

    def test_datos_raros_no_rompen(self):
        self.assertIsNone(S.recientes({}, "0000946581"))           # «no disponible», no «sin documentos»
        tipo = copy.deepcopy(SEC); tipo["filings"]["recent"]["form"] = 7
        self.assertIsNone(S.recientes(tipo, "0000946581"))
        corto = copy.deepcopy(SEC); corto["filings"]["recent"]["filingDate"].pop()
        self.assertIsNone(S.recientes(corto, "0000946581"))
        malo = copy.deepcopy(SEC)
        malo["filings"]["recent"]["primaryDocument"][7] = "../../evil.htm"
        self.assertNotIn("evil", json.dumps(S.recientes(malo, "0000946581"), default=str))

    def test_pendiente_de_revisar(self):
        docs = S.recientes(SEC, "0000946581")
        self.assertEqual(RD.sec_pendiente(RADAR, docs), [])  # revisado el 5 dic, el último es del 20 nov
        viejo = copy.deepcopy(RADAR); viejo["sec"]["revisado"] = "2026-11-15"
        self.assertEqual([x["fecha"] for x in RD.sec_pendiente(viejo, docs)], [date(2026, 11, 20)])
        # Mismo día que la revisión: pendiente salvo que su número esté en la lista de revisados.
        mismo = copy.deepcopy(RADAR); mismo["sec"]["revisado"] = "2026-11-20"; mismo["sec"]["revisados"] = []
        self.assertEqual(len(RD.sec_pendiente(mismo, docs)), 1)
        mismo["sec"]["revisados"] = [docs[0]["acc"]]
        self.assertEqual(RD.sec_pendiente(mismo, docs), [])

    def test_sec_caida(self):
        with tempfile.TemporaryDirectory() as tmp:
            malo = Path(tmp) / "sec.json"
            malo.write_text("{no es json", encoding="utf-8")
            out = Path(tmp) / "s"
            build.build(out, FIX, now=NOW, site_overrides=OFF, sec_path=malo)
            html = (out / "gta-6-pc-fecha-de-salida" / "index.html").read_text(encoding="utf-8")
            self.assertIn("no está disponible ahora", html)


class PaginaTest(unittest.TestCase):
    def test_pagina_del_radar(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = construir(tmp)
            html = (out / "gta-6-pc-fecha-de-salida" / "index.html").read_text(encoding="utf-8")
            for sec in ('id="fuentes"', 'id="historial"', 'id="cuenta"', 'id="bitacora"', 'id="se-sabe"'):
                self.assertIn(sec, html)
            self.assertNotIn("rm-track", html)                  # la línea de tiempo antigua ya no existe
            self.assertNotIn("radar-pred", html)                # sin API no hay predicción
            total = sum(len(g["fuentes"]) for g in RADAR["vigilancia"])
            self.assertEqual(html.count('<li class="vig vig-'), total)
            self.assertIn(f"0 de {total}", html)
            self.assertIn("Comunicado sobre información al mercado", html)   # SEC desde el fixture
            self.assertNotIn("pendiente de revisar", html)
            self.assertIn("1 de 7", html)                       # a 8 días del estreno solo San Andreas estaba anunciado
            self.assertIn("29 dic 2026", html)                  # 27 nov + 32 días (RDR2)
            self.assertEqual(html.count('class="hl-row'), 8)     # 7 precedentes + GTA VI
            self.assertIn("FAQPage", html)

    def test_pagina_tras_un_anuncio(self):
        r = copy.deepcopy(RADAR)
        r["estado"].update(anunciado=True, fecha_anuncio="2026-11-25")
        from web import render as R
        ctx = R.Ctx(site={**json.loads((ROOT / "content" / "site.json").read_text(encoding="utf-8")), **OFF},
                    built=NOW, tracker=None)
        page = RD.page_radar(ctx, r, [])
        self.assertIn("anunció GTA VI para PC el 25 nov 2026", page.description)
        self.assertNotIn('id="cuenta"', page.body)          # sin cuenta «si lo anunciara»
        self.assertIn("PC anunciado el 25 nov 2026", page.body)
        self.assertIn("Superada por el anuncio", page.body)

    def test_portada_resume_el_radar(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = construir(tmp)
            home = (out / "index.html").read_text(encoding="utf-8")
            self.assertIn("home-radar", home)
            self.assertIn('data-days-since="2026-11-19"', home)  # días sin versión de PC desde el estreno
            self.assertIn(">8</b><span>días", home)              # 27 nov − 19 nov
            self.assertIn("data-rotate", home)                   # últimas noticias rotando
            noticias = json.loads((ROOT / "content" / "noticias.json").read_text(encoding="utf-8"))
            ultimas = sorted(noticias, key=lambda a: a["fecha"], reverse=True)[:5]
            self.assertEqual(home.count('class="hr-slide'), len(ultimas))
            self.assertEqual(home.count('class="hr-slide is-on"'), 1)
            self.assertIn(f'noticias/{ultimas[0]["slug"]}/', home)
            self.assertNotIn("Lo que tardó Rockstar", home)


if __name__ == "__main__":
    unittest.main()
