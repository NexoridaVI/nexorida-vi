"""Cada noticia lleva una captura oficial servida desde la propia web (sin enlazar imágenes de terceros)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class TestImagenesNoticias(unittest.TestCase):
    def test_todas_las_noticias_tienen_imagen_local(self):
        arts = json.loads((ROOT / "content" / "noticias.json").read_text(encoding="utf-8"))
        for a in arts:
            img = a.get("imagen")
            self.assertTrue(img and img.get("id") and img.get("alt", "").strip(), a["slug"])
            for w in (640, 1280):
                f = ROOT / "static" / "noticias" / f"{img['id']}-{w}.jpg"
                self.assertTrue(f.is_file(), f)
                self.assertEqual(f.read_bytes()[:3], b"\xff\xd8\xff", f)  # JPEG de verdad
                self.assertLess(f.stat().st_size, 400_000, f)


if __name__ == "__main__":
    unittest.main()
