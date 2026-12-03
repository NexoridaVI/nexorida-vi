"""Historial por port: una «foto» de cada proyecto cada vez que cambian sus cifras.

Formato (JSON, compacto porque crece con el tiempo):

    {"version": 1, "proyectos": {"belobug": {"n": "Belobug", "p": [
        {"t": "2026-11-27T10:21:49+00:00", "s": 91.3, "f": 22.0, "e": "playable", "v": 1, "r": 1}, ...]}}}

t = hora de los datos de PortWatch, s = % de PortWatch, f = fps (null si no hay), e = fase,
v = verificado por PortWatch (0/1), r = puesto en la clasificación pública (null si no clasifica).
Solo se añade un punto cuando cambia algo de eso: el archivo no crece si nada se mueve.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .data import Tracker, parse_dt

VERSION = 1
MAX_POINTS = 3000          # por proyecto; de sobra para años de cambios
FIELDS = ("s", "f", "e", "v", "r")


def empty() -> dict:
    return {"version": VERSION, "proyectos": {}}


def load(path: Path | None) -> dict:
    if not path or not Path(path).is_file():
        return empty()
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate(raw)


def validate(raw) -> dict:
    """Descarta lo que no tenga la forma esperada en vez de fallar: el historial nunca debe tumbar la web."""
    out = empty()
    if not isinstance(raw, dict) or not isinstance(raw.get("proyectos"), dict):
        return out
    for pid, entry in raw["proyectos"].items():
        if not isinstance(pid, str) or not isinstance(entry, dict) or not isinstance(entry.get("p"), list):
            continue
        pts = []
        for p in entry["p"]:
            pt = _clean_point(p)
            if pt:
                pts.append(pt)
        pts.sort(key=lambda p: p["t"])
        if pts:
            out["proyectos"][pid[:80]] = {"n": str(entry.get("n") or pid)[:80], "p": pts[-MAX_POINTS:]}
    return out


def _clean_point(p) -> dict | None:
    if not isinstance(p, dict):
        return None
    t = parse_dt(p.get("t"))
    s = p.get("s")
    if t is None or not isinstance(s, (int, float)) or isinstance(s, bool) or not math.isfinite(s) or not 0 <= s <= 100:
        return None
    f = p.get("f")
    f = float(f) if isinstance(f, (int, float)) and not isinstance(f, bool) and math.isfinite(f) and f > 0 else None
    r = p.get("r")
    r = int(r) if isinstance(r, int) and not isinstance(r, bool) and r > 0 else None
    out = {"t": t.isoformat(), "s": round(float(s), 1), "f": f, "e": str(p.get("e") or "")[:20],
           "v": 1 if p.get("v") else 0, "r": r}
    tp = p.get("p")
    if isinstance(tp, int) and not isinstance(tp, bool) and tp >= 0:
        out["p"] = tp
    if p.get("m") in ("on", "off"):
        out["m"] = p["m"]
    return out


def point_for(project, at: datetime) -> dict:
    return {"t": at.astimezone(timezone.utc).isoformat(), "s": round(project.score, 1),
            "f": float(project.fps) if project.fps else None, "e": project.reached,
            "v": 1 if project.verified else 0, "r": project.rank}


def merge(hist: dict, tracker: Tracker, at: datetime | None = None) -> int:
    """Añade una foto de cada proyecto si sus cifras han cambiado. Devuelve cuántos puntos se añadieron."""
    at = at or tracker.updated
    if at is None:
        return 0
    added = 0
    for p in tracker.projects:
        entry = hist["proyectos"].setdefault(p.id, {"n": p.name, "p": []})
        entry["n"] = p.name
        new = point_for(p, at)
        pts = entry["p"]
        if pts:
            last = pts[-1]
            if parse_dt(last["t"]) >= at:
                continue  # datos más viejos o repetidos: no se reescribe la historia
            if all(last.get(k) == new[k] for k in FIELDS):
                continue
        pts.append(new)
        del pts[:-MAX_POINTS]
        added += 1
    return added


LAB_PREFIX = "lab:"
LAB_FIELDS = ("s", "f", "e", "r")


def lab_point(b, at: datetime) -> dict:
    """Foto de una versión de PortWatch Lab. 'p' (probadores) se guarda pero no cuenta como cambio."""
    return {"t": at.astimezone(timezone.utc).isoformat(), "s": round(b.score, 1), "f": round(b.fps, 1) if b.fps else None,
            "e": b.reached or "", "v": 0, "r": b.rank, "p": b.testers, "m": b.rt or ""}


def merge_lab(hist: dict, lab, at: datetime | None = None) -> int:
    """Añade una foto de cada versión de la carrera (y de las que esperan, sin puesto) si sus cifras cambian.
    Una versión que estaba en la carrera y ya no aparece recibe un punto sin puesto (r = None)."""
    at = at or lab.updated
    if at is None:
        return 0
    added = 0
    present = set()

    def put(key, name, new):
        nonlocal added
        entry = hist["proyectos"].setdefault(key, {"n": name, "p": []})
        entry["n"] = name
        pts = entry["p"]
        if pts:
            last = pts[-1]
            if parse_dt(last["t"]) >= at or all(last.get(k) == new.get(k) for k in LAB_FIELDS):
                return
        pts.append(new)
        del pts[:-MAX_POINTS]
        added += 1

    for b in lab.ranked:
        key = LAB_PREFIX + b.id
        present.add(key)
        put(key, b.name, lab_point(b, at))
    for w in lab.waiting:
        key = LAB_PREFIX + w.id
        present.add(key)
        if key in hist["proyectos"] and hist["proyectos"][key]["p"]:
            last = hist["proyectos"][key]["p"][-1]
            if last.get("r") is not None:  # estaba en la carrera y ha bajado a «esperando»
                put(key, w.name, {**last, "t": at.isoformat(), "r": None})
    for key, entry in hist["proyectos"].items():
        if key.startswith(LAB_PREFIX) and key not in present and entry["p"] and entry["p"][-1].get("r") is not None:
            last = entry["p"][-1]
            if parse_dt(last["t"]) < at:
                entry["p"].append({**last, "t": at.isoformat(), "r": None})
                added += 1
    return added


def lab_events(hist: dict, since: datetime, names: dict[str, str] | None = None) -> list[dict]:
    """Cambios reales de la carrera desde `since`: nuevo líder, entradas y salidas, y saltos de 2 puntos o más."""
    out = []
    for key, entry in hist.get("proyectos", {}).items():
        if not key.startswith(LAB_PREFIX):
            continue
        pts = entry["p"]
        name = (names or {}).get(key, entry.get("n") or key[len(LAB_PREFIX):])
        for prev, cur in zip(pts, pts[1:]):
            t = parse_dt(cur["t"])
            if t < since:
                continue
            base = {"t": t, "id": key[len(LAB_PREFIX):], "name": name}
            if cur.get("r") == 1 and prev.get("r") != 1:
                out.append({**base, "kind": "lider", "score": cur["s"]})
            elif cur.get("r") and prev.get("r") is None:
                out.append({**base, "kind": "entra", "rank": cur["r"], "score": cur["s"]})
            elif cur.get("r") is None and prev.get("r") is not None:
                out.append({**base, "kind": "sale"})
            # Un salto solo cuenta en el mismo modo de RT (si cambia de modo, cambia la puntuación sin que mejore nada)
            if cur.get("r") and prev.get("r") and cur.get("m") == prev.get("m") and abs(cur["s"] - prev["s"]) >= 2:
                out.append({**base, "kind": "salto", "from": prev["s"], "to": cur["s"]})
    return out


def last_change(hist: dict) -> datetime | None:
    ts = [parse_dt(e["p"][-1]["t"]) for e in hist.get("proyectos", {}).values() if e.get("p")]
    return max(ts) if ts else None


def save(hist: dict, path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(hist, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    tmp.replace(path)


def points(hist: dict, pid: str) -> list[dict]:
    entry = hist.get("proyectos", {}).get(pid)
    return list(entry["p"]) if entry else []


def delta(hist: dict, pid: str, now: datetime, hours: int = 24) -> float | None:
    """Cambio de % respecto a hace `hours` horas (el último punto anterior a ese momento)."""
    pts = points(hist, pid)
    if len(pts) < 2:
        return None
    cutoff = now - timedelta(hours=hours)
    before = [p for p in pts if parse_dt(p["t"]) <= cutoff]
    if not before:
        return None
    return round(pts[-1]["s"] - before[-1]["s"], 1)


STAGE_ORDER = ["groundwork", "loads", "boots", "menu", "world", "playable", "complete"]


def events(hist: dict, pid: str, limit: int = 8) -> list[dict]:
    """Cambios destacados para la ficha: fase, verificación, puesto y saltos de % (de más nuevo a más viejo)."""
    pts = points(hist, pid)
    out = []
    for prev, cur in zip(pts, pts[1:]):
        t = parse_dt(cur["t"])
        if cur["e"] != prev["e"]:
            up = STAGE_ORDER.index(cur["e"]) > STAGE_ORDER.index(prev["e"]) if cur["e"] in STAGE_ORDER and prev["e"] in STAGE_ORDER else True
            out.append({"t": t, "kind": "fase", "from": prev["e"], "to": cur["e"], "up": up})
        if cur["v"] and not prev["v"]:
            out.append({"t": t, "kind": "verificado"})
        if cur["r"] and prev["r"] and cur["r"] != prev["r"]:
            out.append({"t": t, "kind": "puesto", "from": prev["r"], "to": cur["r"], "up": cur["r"] < prev["r"]})
        if abs(cur["s"] - prev["s"]) >= 2:
            out.append({"t": t, "kind": "pct", "from": prev["s"], "to": cur["s"], "up": cur["s"] > prev["s"]})
    out.sort(key=lambda e: e["t"], reverse=True)
    return out[:limit]
