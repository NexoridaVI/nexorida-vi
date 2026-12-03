"""Pruebas de la carrera de PortWatch Lab (sin red)."""
from __future__ import annotations

import copy
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402
from web import data as d  # noqa: E402
from web import history as h  # noqa: E402
from web import lab as L  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
NOW = datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)


class LabRulesTest(unittest.TestCase):
    def setUp(self):
        self.c = L.load_community_file(FIX / "community.json")

    def test_ranking_rules(self):
        lab = L.build_lab(self.c, {"cuatro"})
        self.assertEqual([b.id for b in lab.ranked], ["uno", "dos"])       # «cuatro» retirada, «tres» espera
        self.assertEqual([w.id for w in lab.waiting], ["tres"])
        self.assertEqual(lab.waiting[0].to_go, 15)                        # 25 - 10 probadores
        self.assertEqual(lab.leader.rank, 1)
        self.assertEqual(lab.top3_avg, 65.0)
        # Sin la retirada, «cuatro» lidera
        self.assertEqual(L.build_lab(self.c).leader.id, "cuatro")

    def test_missing_part_keeps_build_waiting(self):
        c = copy.deepcopy(self.c)
        c["builds"]["dos"]["gta"].pop("vramGb")
        c["builds"]["dos"]["gta"].pop("ramGb")
        c["builds"]["dos"]["need"]["memory"] = 4
        lab = L.build_lab(c, {"cuatro"})
        self.assertNotIn("dos", [b.id for b in lab.ranked])
        self.assertIn("dos", [w.id for w in lab.waiting])

    def test_tags_and_details(self):
        uno = L.build_lab(self.c, {"cuatro"}).ranked[0]
        self.assertEqual(uno.gpus, ["AMD"])          # NVIDIA va a menos de la mitad de fps que AMD: sin etiqueta
        self.assertEqual(uno.systems, ["Windows"])
        self.assertTrue(uno.review)
        self.assertEqual(uno.rt_es, "RT activado")
        self.assertEqual(uno.other_mode["score"], 61.0)
        self.assertTrue(uno.ram_more)

    def test_removed_list(self):
        raw = d.load_tracker_file(FIX / "tracker.json")
        removed = L.removed_list(raw, {"delta": "delta"})
        names = [r.name for r in removed]
        self.assertIn("Cuatro", names)
        self.assertIn("Delta", names)                # proyecto del tracker con «nuked»
        cuatro = next(r for r in removed if r.name == "Cuatro")
        self.assertEqual((cuatro.cause, cuatro.last_score), ("dmca", 80.0))

    def test_bad_community(self):
        with self.assertRaises(ValueError):
            L.validate({"builds": []})


class LabHistoryTest(unittest.TestCase):
    def test_merge_and_events(self):
        c = L.load_community_file(FIX / "community.json")
        hist = h.empty()
        t0 = NOW - timedelta(hours=30)
        lab1 = L.build_lab(c, {"cuatro"})
        self.assertEqual(h.merge_lab(hist, lab1, at=t0), 2)
        # «dos» sube 5 puntos y pasa a liderar; «tres» entra en la carrera
        c2 = copy.deepcopy(c)
        c2["builds"]["dos"]["lab"]["score"] = 75.0
        c2["builds"]["dos"]["modes"]["off"]["score"] = 75.0
        c2["builds"]["tres"]["testers"] = 30
        c2["builds"]["tres"]["modes"]["off"]["testers"] = 30
        c2["builds"]["tres"]["need"]["memory"] = 0
        c2["builds"]["tres"]["gta"].update({"vramGb": 12, "ramGb": 20})
        lab2 = L.build_lab(c2, {"cuatro"})
        h.merge_lab(hist, lab2, at=NOW - timedelta(hours=2))
        kinds = {(e["id"], e["kind"]) for e in h.lab_events(hist, NOW - timedelta(days=7))}
        self.assertIn(("dos", "lider"), kinds)
        self.assertIn(("dos", "salto"), kinds)
        self.assertEqual(h.last_change(hist), NOW - timedelta(hours=2))
        # Sin cambios: nada nuevo
        self.assertEqual(h.merge_lab(hist, lab2, at=NOW), 0)


class LabPagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "s"
        build.build(cls.out, FIX / "tracker.json", now=NOW)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_race_on_home_and_ports(self):
        home = (self.out / "index.html").read_text(encoding="utf-8")
        self.assertIn("Líder de la carrera", home)
        self.assertIn('href="ports/uno/"', home)
        ports = (self.out / "ports" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="tabla-ports"', ports)
        self.assertIn("Dos &lt;b&gt;raro&lt;/b&gt;", ports)       # nombre de la comunidad escapado
        self.assertNotIn("<b>raro</b>", ports)
        self.assertIn("faltan 15 informes", ports)
        self.assertIn('id="retirados"', ports)

    def test_build_pages_and_no_repo_links(self):
        ficha = (self.out / "ports" / "uno" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Puesto #1 de 2", ficha)
        self.assertIn("En revisión", ficha)
        for f in self.out.rglob("*.html"):
            text = f.read_text(encoding="utf-8")
            for bad in ("alguien/uno", "otro/dos", "github.com"):
                self.assertNotIn(bad, text, f"{bad} en {f}")


if __name__ == "__main__":
    unittest.main()
