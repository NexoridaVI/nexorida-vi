"""Pruebas del historial por port (sin red)."""
from __future__ import annotations

import copy
import json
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

FIXTURE = ROOT / "tests" / "fixtures" / "tracker.json"
T0 = datetime(2026, 11, 26, 22, 7, 44, 715000, tzinfo=timezone.utc)


def tracker_at(raw: dict, when: datetime, alpha_fps: float | None = None):
    raw = copy.deepcopy(raw)
    raw["updated"] = when.isoformat()
    if alpha_fps is not None:
        raw["efforts"][0]["gta"]["fps"] = alpha_fps
    return d.build_tracker(d.validate(raw))


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.raw = d.load_tracker_file(FIXTURE)

    def test_merge_only_on_change(self):
        hist = h.empty()
        self.assertEqual(h.merge(hist, tracker_at(self.raw, T0)), 5)
        # Misma foto una hora después: nada nuevo
        self.assertEqual(h.merge(hist, tracker_at(self.raw, T0 + timedelta(hours=1))), 0)
        # Alpha cambia de fps (y de %): solo Alpha suma un punto
        self.assertEqual(h.merge(hist, tracker_at(self.raw, T0 + timedelta(hours=2), alpha_fps=30)), 1)
        self.assertEqual(len(h.points(hist, "alpha")), 2)
        # Datos más viejos que el último punto: no reescriben la historia
        self.assertEqual(h.merge(hist, tracker_at(self.raw, T0 - timedelta(days=1), alpha_fps=5)), 0)

    def test_delta_and_events(self):
        hist = h.empty()
        h.merge(hist, tracker_at(self.raw, T0))
        h.merge(hist, tracker_at(self.raw, T0 + timedelta(hours=30), alpha_fps=30))
        now = T0 + timedelta(hours=31)
        self.assertGreater(h.delta(hist, "alpha", now), 0)
        self.assertIsNone(h.delta(hist, "beta", now))  # un solo punto: sin cambio que mostrar
        kinds = [e["kind"] for e in h.events(hist, "alpha")]
        self.assertIn("pct", kinds)

    def test_validate_drops_junk(self):
        raw = {"version": 1, "proyectos": {
            "ok": {"n": "Ok", "p": [{"t": "2026-11-26T10:00:00Z", "s": 50, "f": 3, "e": "playable", "v": 1, "r": 1}]},
            "malo": {"n": "Malo", "p": [{"t": "no-fecha", "s": 50}, {"t": "2026-11-26T10:00:00Z", "s": 500}, "x"]},
            "raro": "no es un objeto"}}
        out = h.validate(raw)
        self.assertEqual(list(out["proyectos"]), ["ok"])
        self.assertEqual(h.validate("basura"), h.empty())

    def test_build_saves_history_and_publishes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            hp = Path(tmp) / "historial.json"
            out = Path(tmp) / "site"
            build.build(out, FIXTURE, now=T0 + timedelta(hours=1), history_path=hp)
            saved = json.loads(hp.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["proyectos"]), 7)  # 5 proyectos del tracker + 2 versiones del Lab
            published = (out / "data" / "historial.json").read_text(encoding="utf-8")
            self.assertNotIn("github", published.lower())
            # Segunda pasada sin cambios: el archivo no cambia
            before = hp.read_bytes()
            build.build(Path(tmp) / "site2", FIXTURE, now=T0 + timedelta(hours=2), history_path=hp)
            self.assertEqual(hp.read_bytes(), before)

    def test_history_not_saved_if_build_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            hp = Path(tmp) / "historial.json"
            bad = Path(tmp) / "ocupada"
            bad.mkdir()
            (bad / "algo.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(ValueError):
                build.build(bad, FIXTURE, now=T0, history_path=hp)
            self.assertFalse(hp.exists())

    def test_project_page_shows_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            hp = Path(tmp) / "historial.json"
            hist = h.empty()
            h.merge(hist, tracker_at(self.raw, T0 - timedelta(hours=30), alpha_fps=10))
            h.save(hist, hp)
            build.build(Path(tmp) / "s", FIXTURE, now=T0 + timedelta(hours=1), history_path=hp)
            ficha = (Path(tmp) / "s" / "ports" / "alpha" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Últimos cambios", ficha)
            self.assertIn('class="ln ln-step"', ficha)
            ranking = (Path(tmp) / "s" / "ports" / "index.html").read_text(encoding="utf-8")
            self.assertIn('class="delta up"', ranking)


if __name__ == "__main__":
    unittest.main()
