"""PortWatch Lab: la carrera puntuada por la comunidad (data/community.json de PortWatch VI).

Desde el 30 nov 2026 es la clasificación principal de PortWatch. Aquí se reproducen sus reglas (assets/js/app.js y
lab-engine.js de PortWatch, leídos el 3 dic 2026):

- Cada versión se puntúa por separado con trazado de rayos activado ('on') y desactivado ('off').
- Un modo cuenta cuando tiene LAB_MIN_TESTERS probadores y medidas sus tres partes (fps, fidelidad y memoria).
- Una versión entra en la carrera con su mejor modo que cuente; si no tiene ninguno, espera debajo.
- Las versiones retiradas de GitHub (tracker.json → nukedBuilds) salen de la carrera al momento.
- Etiquetas «funciona en»: marca o sistema con LAB_GPU_MIN_REPORTS informes en un modo (primero RT desactivado) y
  al menos el LAB_GPU_SHARE de la tasa de fotogramas del mejor de ese modo.

Los nombres vienen de nominaciones de la comunidad: no son fiables, se escapan al pintar y nunca se enlazan sus repos.
"""
from __future__ import annotations

import json
import math
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .data import MAX_BYTES, PORTWATCH, USER_AGENT, parse_dt, slugify

COMMUNITY_URL = PORTWATCH + "data/community.json"
LAB_MIN_TESTERS = 25
LADDER_SHARE = 30            # «Jugable» vale el 30 % en la escala del Lab
LAB_GPU_MIN_REPORTS = 5
LAB_GPU_SHARE = 0.5
LAB_GPU_BRANDS = ["AMD", "NVIDIA", "Intel"]
LAB_SYSTEM_NAMES = ["Windows", "Linux"]
LAB_PLATFORMS = {"victory-xmem": "Linux", "vktory": "Linux"}   # versiones de un solo sistema (PortWatch)
LAB_PARTS = ["perf", "render", "memory"]
PART_FIELDS = {"perf": ["fps"], "render": ["render"], "memory": ["vramGb", "ramGb"]}
STEPS = ["loads", "boots", "menu", "world", "playable"]


# ---------------------------------------------------------------- carga


def fetch_community(timeout: float = 25) -> dict:
    req = urllib.request.Request(COMMUNITY_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL fija)
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("community.json demasiado grande")
    return validate(json.loads(raw.decode("utf-8")))


def load_community_file(path: Path) -> dict:
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))


def validate(data) -> dict:
    if not isinstance(data, dict) or not isinstance(data.get("builds"), dict):
        raise ValueError("community.json con formato inesperado (faltan 'builds')")
    return data


# ---------------------------------------------------------------- reglas de PortWatch


def _num(v) -> float | None:
    if isinstance(v, bool) or v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _d(v) -> dict:
    return v if isinstance(v, dict) else {}


def mode_testers(entry: dict, mode: str) -> int:
    m = _d(_d(entry.get("modes")).get(mode))
    if entry.get("rt") == mode:
        t = m.get("testers", entry.get("testers"))
    else:
        t = m.get("testers")
    return int(_num(t) or 0)


def mode_entry(entry: dict, mode: str) -> dict | None:
    m = _d(entry.get("modes")).get(mode)
    if isinstance(m, dict) and isinstance(m.get("lab"), dict):
        return m
    if entry.get("rt") == mode and isinstance(entry.get("lab"), dict):
        return entry
    if isinstance(m, dict):
        return {"lab": {"playable": (_num(m.get("score")) or 0) >= LADDER_SHARE},
                "gta": {"fps": m.get("fps"), "render": m.get("render")}}
    return None


def mode_missing(entry: dict, mode: str) -> list[dict]:
    m = mode_entry(entry, mode)
    if not m or not _d(m.get("lab")).get("playable"):
        return []
    gta, need = _d(m.get("gta")), _d(m.get("need"))
    out = []
    for part in LAB_PARTS:
        has = any(_num(gta.get(f)) is not None for f in PART_FIELDS[part])
        if not has and _num(need.get(part)) != 0:
            out.append({"part": part, "need": int(_num(need.get(part)) or 0) or None})
    return out


def mode_counts(entry: dict, mode: str) -> bool:
    return mode_testers(entry, mode) >= LAB_MIN_TESTERS and not mode_missing(entry, mode)


def mode_to_go(entry: dict, mode: str) -> int:
    missing = [x["need"] or 1 for x in mode_missing(entry, mode)]
    return max(0, LAB_MIN_TESTERS - mode_testers(entry, mode), *missing)


def mode_view(b: dict, mode: str) -> dict | None:
    """La versión vista en un modo de RT, como modeView de PortWatch."""
    m = _d(b.get("modes")).get(mode)
    if b.get("rt") == mode:
        return {**b, "testers": _d(m).get("testers", b.get("testers"))}
    if not isinstance(m, dict) or not (_num(m.get("testers")) or 0) > 0:
        return None
    if isinstance(m.get("lab"), dict):
        return {**b, **m, "rt": mode}
    score = _num(m.get("score")) or 0
    playable = score >= LADDER_SHARE
    return {**b, "rt": mode, "short": True, "testers": m.get("testers"), "withEvidence": None, "byVendor": {},
            "byOs": {}, "burst": False, "gta": {"fps": m.get("fps"), "render": m.get("render")},
            "lab": {"score": score, "reached": "playable" if playable else None, "playable": playable}}


def runs_on(entry: dict, key: str, names: list[str]) -> list[dict]:
    best, rows = {}, {}
    for m in ("off", "on"):
        src = entry if entry.get("rt") == m else _d(_d(entry.get("modes")).get(m))
        rows[m] = {n: x for n, x in _d(src.get(key)).items()
                   if n in names and isinstance(x, dict) and (_num(x.get("reports")) or 0) >= LAB_GPU_MIN_REPORTS
                   and _num(x.get("fps")) is not None}
        for n, x in rows[m].items():
            if m not in best or _num(x["fps"]) > best[m]:
                best[m] = _num(x["fps"])
    cards = []
    for n in names:
        mode = next((m for m in ("off", "on") if n in rows[m]), None)
        if not mode:
            continue
        fps = _num(rows[mode][n]["fps"])
        cards.append({"name": n, "works": fps >= best[mode] * LAB_GPU_SHARE})
    return cards


def gpu_tags(entry: dict) -> list[str]:
    return [c["name"] for c in runs_on(entry, "byVendor", LAB_GPU_BRANDS) if c["works"]]


def system_tags(entry: dict, bid: str) -> list[str]:
    if bid in LAB_PLATFORMS:
        return [LAB_PLATFORMS[bid]]
    cards = runs_on(entry, "byOs", LAB_SYSTEM_NAMES)
    if not any(c["name"] == "Windows" for c in cards):
        cards.insert(0, {"name": "Windows", "works": True})
    return [c["name"] for c in cards if c["works"]]


# ---------------------------------------------------------------- modelo


@dataclass
class LabBuild:
    id: str
    slug: str
    name: str
    score: float
    rt: str | None              # modo con el que compite: 'on' / 'off'
    playable: bool
    reached: str | None         # paso más avanzado que confirman los probadores
    testers: int                # probadores en ese modo
    testers_total: int
    reports: int
    with_evidence: int | None
    fps: float | None
    fps_range: tuple[float, float] | None
    fidelity: float | None      # 0–1
    vram: float | None
    ram: float | None
    vram_more: bool = False     # «más de X GB»
    ram_more: bool = False
    crashes_h: float | None = None
    works_share: float | None = None
    review: bool = False        # «Muchas cuentas nuevas: en revisión»
    gpus: list[str] = field(default_factory=list)
    systems: list[str] = field(default_factory=list)
    rank: int | None = None
    other_mode: dict | None = None   # {'rt', 'score', 'testers'} del otro modo, si tiene datos

    @property
    def rt_es(self) -> str:
        return {"on": "RT activado", "off": "RT desactivado"}.get(self.rt or "", "")


@dataclass
class Waiting:
    id: str
    name: str
    testers: int
    to_go: int
    top_score: float | None


@dataclass
class Lab:
    updated: datetime | None
    testers_total: int
    reports_total: int
    reference: str
    ranked: list[LabBuild]
    waiting: list[Waiting]

    @property
    def leader(self) -> LabBuild | None:
        return self.ranked[0] if self.ranked else None

    @property
    def top3_avg(self) -> float | None:
        top = self.ranked[:3]
        return round(sum(b.score for b in top) / len(top), 1) if top else None


def _str(v, n: int = 80) -> str:
    return v.strip()[:n] if isinstance(v, str) else ""


def _step(gta: dict) -> str | None:
    return next((k for k in reversed(STEPS) if (_num(gta.get(k)) or 0) >= 1), None)


def _build(bid: str, view: dict, b: dict) -> LabBuild:
    gta, lab = _d(view.get("gta")), _d(view.get("lab"))
    fr = view.get("fpsRange")
    fr = (float(fr[0]), float(fr[1])) if isinstance(fr, list) and len(fr) == 2 and all(_num(x) is not None for x in fr) else None
    mem = _d(view.get("memoryAtLeast"))
    other = None
    for m in ("on", "off"):
        if m != view.get("rt"):
            mm = _d(_d(b.get("modes")).get(m))
            if _num(mm.get("testers")):
                other = {"rt": m, "score": _num(mm.get("score")), "testers": int(_num(mm.get("testers")) or 0)}
    return LabBuild(
        id=bid, slug=slugify(bid), name=_str(b.get("name")) or bid, score=round(_num(lab.get("score")) or 0, 1),
        rt=view.get("rt") if view.get("rt") in ("on", "off") else None, playable=bool(lab.get("playable")),
        reached=_step(gta), testers=int(_num(view.get("testers")) or 0), testers_total=int(_num(b.get("testers")) or 0),
        reports=int(_num(view.get("reports")) or 0), with_evidence=int(_num(view.get("withEvidence")) or 0) or None,
        fps=_num(gta.get("fps")), fps_range=fr, fidelity=_num(gta.get("render")),
        vram=_num(gta.get("vramGb")), ram=_num(gta.get("ramGb")),
        vram_more=bool(mem.get("vram")), ram_more=bool(mem.get("ram")),
        crashes_h=_num(view.get("crashesPerHour")), works_share=_num(view.get("worksShare")),
        review=bool(view.get("burst")), gpus=gpu_tags(view), systems=system_tags(view, bid), other_mode=other,
    )


def build_lab(community: dict, nuked_lab_ids: set[str] | None = None) -> Lab:
    nuked = nuked_lab_ids or set()
    ranked, waiting = [], []
    for bid, b in community.get("builds", {}).items():
        if not isinstance(b, dict) or not isinstance(bid, str):
            continue
        if (b.get("status") or "testing") != "testing" or bid in nuked:
            continue
        views = [v for v in (mode_view(b, m) for m in ("on", "off")) if v and _num(_d(v.get("lab")).get("score")) is not None]
        counting = [v for v in views if mode_counts(b, v["rt"])]
        counting.sort(key=lambda v: (-_num(v["lab"]["score"]), -(_num(v.get("testers")) or 0)))
        if counting:
            ranked.append(_build(bid, counting[0], b))
        else:
            tops = [_num(v["lab"]["score"]) for v in views]
            waiting.append(Waiting(
                id=bid, name=_str(b.get("name")) or bid,
                testers=max([int(_num(v.get("testers")) or 0) for v in views] or [0]),
                to_go=min(mode_to_go(b, "on"), mode_to_go(b, "off")), top_score=max(tops) if tops else None))
    ranked.sort(key=lambda x: (-x.score, -x.testers))
    for i, x in enumerate(ranked, 1):
        x.rank = i
    waiting.sort(key=lambda w: (w.to_go, -(w.top_score if w.top_score is not None else -1), -w.testers, w.name.lower()))
    totals = _d(community.get("totals"))
    return Lab(updated=parse_dt(community.get("updated")), testers_total=int(_num(totals.get("testers")) or 0),
               reports_total=int(_num(totals.get("reports")) or 0), reference=_str(community.get("reference"), 160),
               ranked=ranked, waiting=waiting)


@dataclass
class Removed:
    """Una versión o proyecto retirado: de tracker.json → nukedBuilds y de los efforts con 'nuked'."""
    name: str
    at: datetime | None
    cause: str                    # 'dmca', 'tos', 'otro'
    last_score: float | None = None
    last_testers: int | None = None
    effort_slug: str | None = None

    @property
    def cause_es(self) -> str:
        return {"dmca": "aviso DMCA de Take-Two", "tos": "retirada por GitHub (términos de servicio)"}.get(
            self.cause, "cerrado o borrado")


def removed_list(tracker_raw: dict, effort_slugs: dict[str, str]) -> list[Removed]:
    out, seen = [], set()
    for x in tracker_raw.get("nukedBuilds") or []:
        if not isinstance(x, dict):
            continue
        name = _str(x.get("name")) or _str(x.get("lab")) or "?"
        last = _d(x.get("last"))
        cause = x.get("cause") if x.get("cause") in ("dmca", "tos") else "otro"
        eid = _str(x.get("effort"))
        out.append(Removed(name=name, at=parse_dt(x.get("at")), cause=cause, last_score=_num(last.get("score")),
                           last_testers=int(_num(last.get("testers")) or 0) or None,
                           effort_slug=effort_slugs.get(eid)))
        seen.add(name.lower())
        if eid:
            seen.add(eid.lower())
    for e in tracker_raw.get("efforts") or []:
        if not isinstance(e, dict) or not e.get("nuked"):
            continue
        name, eid = _str(e.get("name")), _str(e.get("id"))
        if name.lower() in seen or eid.lower() in seen:
            continue
        nk = _d(e.get("nuked"))
        note = _str(nk.get("note"), 300).lower()
        cause = "dmca" if "dmca" in note and "no dmca" not in note else ("tos" if "terms of service" in note else "otro")
        out.append(Removed(name=name or eid, at=parse_dt(nk.get("at")), cause=cause, effort_slug=effort_slugs.get(eid)))
    out.sort(key=lambda r: (r.at.timestamp() if r.at else 0), reverse=True)
    return out
