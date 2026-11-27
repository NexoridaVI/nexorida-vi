"""Puntuación de PortWatch VI.

Copia fiel de https://portwatch-vi.xyz/assets/js/scoring.js (la misma que usa nexorida-bot),
para que los porcentajes de la web coincidan con los de PortWatch. Solo funciones puras:
sin red y sin dependencias.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

MILESTONES = [
    ("groundwork", 0), ("loads", 10), ("boots", 20), ("menu", 30),
    ("world", 40), ("playable", 50), ("complete", 100),
]
TICK = dict(MILESTONES)
LADDER = ["loads", "boots", "menu", "world", "playable"]
TRACKS = {"story": 0.35, "render": 0.25, "perf": 0.2, "stability": 0.2}
GROUNDWORK = {"loader": 0.2, "shaders": 0.28, "graphics": 0.32, "proven": 0.2}
STABILITY = {
    "unknown": 0, "constant": 0, "often": 0.25, "sometimes": 0.55, "rarely": 0.8, "stable": 1,
}

MILESTONE_ES = {
    "groundwork": "Trabajo previo", "loads": "El ejecutable arranca", "boots": "Primeros fotogramas",
    "menu": "Menú principal", "world": "Dentro del mundo", "playable": "Jugable", "complete": "Completo",
}
STABILITY_ES = {
    "unknown": "Desconocida", "constant": "Se cuelga constantemente", "often": "Se cuelga a menudo",
    "sometimes": "Se cuelga a veces", "rarely": "Rara vez se cuelga", "stable": "Estable",
}
STORY_ES = [
    (0, "Atascado al inicio"), (0.1, "Prólogo superado"), (0.25, "Primeras misiones"),
    (0.4, "Primer acto"), (0.6, "Mitad de la historia"), (0.85, "Historia principal hasta los créditos"),
    (1, "100 % completado"),
]
RENDER_ES = [
    (0, "Negro o roto"), (0.25, "Formas dibujadas, casi sin luz"), (0.5, "Con luz, faltan efectos importantes"),
    (0.75, "Casi como en consola, fallos menores"), (1, "Igual que en consola"),
]


def _num(v) -> float | None:
    if isinstance(v, bool):
        return float(v)
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def clamp01(v) -> float:
    f = _num(v)
    return 0.0 if f is None else min(1.0, max(0.0, f))


def ladder_value(v) -> float:
    if v is True:
        return 1.0
    if v is False or v is None:
        return 0.0
    return clamp01(v)


def groundwork_fraction(gw) -> float:
    gw = gw if isinstance(gw, dict) else {}
    return sum(w * clamp01(gw.get(k)) for k, w in GROUNDWORK.items())


def track_values(gta: dict) -> dict[str, float]:
    stab = gta.get("stability")
    if isinstance(stab, (int, float)) and not isinstance(stab, bool):
        stab_v = clamp01(stab)
    else:
        stab_v = STABILITY.get(stab, 0) if isinstance(stab, str) else 0
    return {
        "story": clamp01(gta.get("story")),
        "render": clamp01(gta.get("render")),
        "perf": clamp01((_num(gta.get("fps")) or 0) / 30),
        "stability": stab_v,
    }


def stability_key(v) -> str:
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return v if isinstance(v, str) and v in STABILITY else "unknown"
    best = "constant"
    for key, value in STABILITY.items():
        if key == "unknown":
            continue
        if abs(value - v) <= abs(STABILITY[best] - v) + 1e-9:
            best = key
    return best


def step_label(steps: list[tuple[float, str]], v) -> str:
    v = clamp01(v)
    for at, label in reversed(steps):
        if v >= at:
            return label
    return steps[0][1]


def js_round1(x: float) -> float:
    """Math.round(x * 10) / 10 de JavaScript (redondea .5 hacia arriba)."""
    return math.floor(x * 10 + 0.5) / 10


@dataclass
class Score:
    score: float
    reached: str
    tracks: dict[str, float]

    @property
    def playable(self) -> bool:
        return self.reached in ("playable", "complete")

    @property
    def reached_es(self) -> str:
        return MILESTONE_ES.get(self.reached, self.reached)


def score_effort(effort: dict) -> Score:
    gw = groundwork_fraction(effort.get("groundwork"))
    gta = effort.get("gta") if isinstance(effort.get("gta"), dict) else {}
    score = TICK["loads"] * gw
    reached = "groundwork"
    prev_tick = score
    for key in LADDER:
        v = ladder_value(gta.get(key))
        if v >= 1:
            score = TICK[key]
            prev_tick = score
            reached = key
            continue
        if v > 0:
            score = max(score, prev_tick + v * (TICK[key] - prev_tick))
        break
    tracks = track_values(gta)
    quality = sum(w * tracks[k] for k, w in TRACKS.items())
    if reached == "playable":
        score = TICK["playable"] + quality * (TICK["complete"] - TICK["playable"])
        if quality >= 1:
            reached = "complete"
    manual = _num(effort.get("manualScore"))
    if manual is not None:
        score = min(100, max(0, manual))
    return Score(js_round1(score), reached, tracks)


def is_private_build(effort: dict) -> bool:
    repo = effort.get("repo")
    return not (isinstance(repo, str) and "/" in repo)


def stars(effort: dict) -> int:
    stats = effort.get("stats") if isinstance(effort.get("stats"), dict) else {}
    return stats.get("stars") or 0


def ranking(data: dict) -> list[tuple[dict, Score]]:
    """Clasificación pública de PortWatch: seguidos, no retirados y con código público."""
    rows = [
        (e, score_effort(e)) for e in data.get("efforts", [])
        if e.get("tier") == "tracked" and not e.get("nuked") and not is_private_build(e)
    ]
    rows.sort(key=lambda r: (-r[1].score, -stars(r[0])))
    return rows


def all_scored(data: dict) -> list[tuple[dict, Score]]:
    rows = [(e, score_effort(e)) for e in data.get("efforts", [])]
    rows.sort(key=lambda r: (bool(r[0].get("nuked")), -r[1].score, -stars(r[0])))
    return rows
