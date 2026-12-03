"""Rellena el historial por port con versiones pasadas del tracker.json de PortWatch VI.

PortWatch publica su web en un repositorio público y cada cambio de data/tracker.json queda como commit.
Este script lee esas versiones (como datos, sin enlazarlas en la web), se queda con la última de cada hora y
las pasa por la misma fórmula y el mismo merge que la web. Se usa una vez, a mano:

    python -I tools/seed_history.py --since 2026-11-24T12:00:00Z --out historial.json

Desde el 24 nov PortWatch usa su escala nueva (jugable = 50 %); antes de eso no tiene sentido rellenar.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from web import data as d  # noqa: E402
from web import history as h  # noqa: E402

REPO = "4lwayz/portwatch-vi"
PATH = "data/tracker.json"
UA = {"User-Agent": "nexorida-web-seed/1.0"}


def get_json(url: str, limit: int = 8 * 1024 * 1024):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 (URLs fijas de GitHub)
        raw = r.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"respuesta demasiado grande: {url}")
    return json.loads(raw.decode("utf-8"))


def list_commits(since: datetime) -> list[tuple[str, datetime]]:
    out = []
    for page in range(1, 11):
        url = (f"https://api.github.com/repos/{REPO}/commits?path={PATH}&per_page=100&page={page}"
               f"&since={since.strftime('%Y-%m-%dT%H:%M:%SZ')}")
        batch = get_json(url)
        if not isinstance(batch, list) or not batch:
            break
        for c in batch:
            out.append((c["sha"], d.parse_dt(c["commit"]["committer"]["date"])))
        if len(batch) < 100:
            break
    out.sort(key=lambda x: x[1])
    return out


def nuked_times(tracker_raw: dict) -> dict[str, datetime]:
    """Desde cuándo cuenta cada versión del Lab como retirada (tracker.json → nukedBuilds).
    Para la oleada DMCA del 1 dic se usa la hora que publicó PortWatch (GitHub actuó de 18:43 a 19:00 UTC);
    para el resto, el principio del día indicado."""
    out = {}
    for x in tracker_raw.get("nukedBuilds") or []:
        if not isinstance(x, dict) or not x.get("lab"):
            continue
        at = d.parse_dt(x.get("at"))
        if at is None:
            continue
        if x.get("at") == "2026-12-01" and x.get("cause") == "dmca":
            at = at.replace(hour=18, minute=43)
        out[x["lab"]] = at
    return out


def seed_lab(since: datetime, out: Path, every_hours: int) -> None:
    from web import lab as lab_mod
    global PATH
    PATH = "data/community.json"
    commits = list_commits(since)
    buckets: dict[tuple, tuple[str, datetime]] = {}
    for sha, dt in commits:
        buckets[(dt.date(), dt.hour // every_hours)] = (sha, dt)
    chosen = sorted(buckets.values(), key=lambda x: x[1])
    print(f"Lab: {len(commits)} commits de community.json desde {since:%d %b %H:%M}; se leen {len(chosen)}")
    nuked = nuked_times(get_json("https://portwatch-vi.xyz/data/tracker.json"))
    hist = h.load(out)
    for i, (sha, dt) in enumerate(chosen, 1):
        try:
            raw = lab_mod.validate(get_json(f"https://raw.githubusercontent.com/{REPO}/{sha}/{PATH}"))
            gone = {bid for bid, t in nuked.items() if dt >= t}
            lab = lab_mod.build_lab(raw, gone)
        except Exception as exc:
            print(f"  {sha[:8]} {dt:%d %H:%M}: descartada ({exc})")
            continue
        at = lab.updated if lab.updated and lab.updated <= dt else dt
        added = h.merge_lab(hist, lab, at=at)
        lead = lab.leader
        print(f"  [{i}/{len(chosen)}] {dt:%d %b %H:%M} +{added:3d}  en carrera: {len(lab.ranked):2d}  líder: "
              f"{lead.name if lead else '-'} {lead.score if lead else ''}")
        time.sleep(0.2)
    h.save(hist, out)
    n = sum(len(e["p"]) for k, e in hist["proyectos"].items() if k.startswith(h.LAB_PREFIX))
    print(f"Guardado {out}: {n} puntos del Lab")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--every-hours", type=int, default=1)
    ap.add_argument("--lab", action="store_true", help="rellenar la carrera de PortWatch Lab (community.json)")
    args = ap.parse_args()
    since = d.parse_dt(args.since)
    if args.lab:
        seed_lab(since, Path(args.out), args.every_hours)
        return 0
    commits = list_commits(since)
    # La última versión de cada franja de N horas.
    buckets: dict[tuple, tuple[str, datetime]] = {}
    for sha, dt in commits:
        key = (dt.date(), dt.hour // args.every_hours)
        buckets[key] = (sha, dt)
    chosen = sorted(buckets.values(), key=lambda x: x[1])
    print(f"{len(commits)} commits desde {since:%d %b %H:%M}; se leen {len(chosen)}")

    hist = h.load(Path(args.out))
    for i, (sha, dt) in enumerate(chosen, 1):
        try:
            raw = d.validate(get_json(f"https://raw.githubusercontent.com/{REPO}/{sha}/{PATH}"))
            tracker = d.build_tracker(raw)
        except Exception as exc:  # una versión rota no para el relleno
            print(f"  {sha[:8]} {dt:%d %H:%M}: descartada ({exc})")
            continue
        at = tracker.updated if tracker.updated and tracker.updated <= dt else dt
        added = h.merge(hist, tracker, at=at)
        lead = tracker.leader
        print(f"  [{i}/{len(chosen)}] {dt:%d %b %H:%M} +{added:3d}  líder: {lead.name if lead else '-'} {lead.score if lead else ''}")
        time.sleep(0.2)
    h.save(hist, Path(args.out))
    total = sum(len(e["p"]) for e in hist["proyectos"].values())
    print(f"Guardado {args.out}: {len(hist['proyectos'])} proyectos, {total} puntos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
