"""Carga de datos: tracker.json de PortWatch VI (en vivo o desde archivo) y contenido propio.

Todo lo que viene de PortWatch es dato externo: se valida aquí y se escapa al renderizar.
Política de enlaces: la web NUNCA enlaza repositorios de ports, pruebas, vídeos ni descargas.
Solo se enlaza a portwatch-vi.xyz y a las fuentes que escribimos a mano en content/.
"""
from __future__ import annotations

import json
import re
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import scoring as sc

PORTWATCH = "https://portwatch-vi.xyz/"
TRACKER_URL = PORTWATCH + "data/tracker.json"
USER_AGENT = "NexoridaWeb/1.0 (+static site generator)"
MAX_BYTES = 5 * 1024 * 1024

MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
MONTHS_LONG = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
               "septiembre", "octubre", "noviembre", "diciembre"]

APPROACH_ES = {
    "compatibility layer": "capa de compatibilidad",
    "compatibility runtime": "entorno de compatibilidad",
    "static recompilation": "recompilación estática",
    "static recompilation (dx12)": "recompilación estática (DX12)",
    "emulator": "emulador",
    "hle emulator": "emulador de alto nivel (HLE)",
    "relinker": "reenlazador",
    "relinker (ps5 route)": "reenlazador (vía PS5)",
    "relinker + shader recompiler": "reenlazador y recompilador de shaders",
    "api bridge": "puente de API",
    "research probes": "pruebas de investigación",
}

VERIFICATION_ES = {
    "portwatch": "Verificado",
    "self-reported": "Datos del propio proyecto",
    None: "Sin verificar",
}

# Avisos de estafa de PortWatch («flagged»), reescritos en español. Si aparece uno nuevo
# que no está aquí, se muestra un texto genérico en vez del original en inglés.
FLAGGED_ES = {
    "switch-emulator-network": (
        "Repositorios «GTA 6 Switch Version PC Emulator 2026»",
        "Decenas de copias idénticas creadas en minutos el 19 de noviembre, que se dan estrellas "
        "entre sí y prometen un «instalador para PC». Trátalos como malware.",
    ),
    "fake-exe": (
        "«Instaladores» de GTA VI para PC y ejecutables sueltos",
        "Aprovechan la noticia de la filtración. Ningún proyecto aloja el juego ni un .exe: "
        "una descarga que promete GTA VI en PC es casi seguro malware.",
    ),
    "pc-version-pages": (
        "Páginas de «GTA 6 PC Version» listas para jugar",
        "Repos con solo una web que prometen una versión de PC terminada. No contienen código que funcione.",
    ),
    "ai-fakes": (
        "Vídeos virales de «GTA VI funcionando en PC»",
        "Muchos están hechos con IA o montados. Desconfía de cualquier clip sin una fuente que lo verifique.",
    ),
    "auto-clone-networks": (
        "Redes de repos clonados",
        "Señuelos de instaladores y resubidas que comparten nombre o descripción entre varias cuentas.",
    ),
    "copies": (
        "Resubidas de proyectos conocidos en otras cuentas",
        "Las copias pueden modificarse a escondidas para meter malware.",
    ),
}


# ---------------------------------------------------------------- utilidades


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:60] or "item"


def parse_dt(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    v = value.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        try:
            dt = datetime.strptime(v[:10], "%Y-%m-%d")
        except ValueError:
            return None
    return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def fecha_corta(dt: datetime | None) -> str:
    return f"{dt.day} {MONTHS[dt.month - 1]} {dt.year}" if dt else "—"


def fecha_larga(dt: datetime | None) -> str:
    return f"{dt.day} de {MONTHS_LONG[dt.month - 1]} de {dt.year}" if dt else "—"


def pct(x: float) -> str:
    return f"{x:.1f}".replace(".", ",") + " %"


def num(v) -> float | None:
    return sc._num(v)


def safe_portwatch_url(url) -> str | None:
    """Solo deja pasar enlaces https a portwatch-vi.xyz."""
    if isinstance(url, str) and re.fullmatch(r"https://portwatch-vi\.xyz/[A-Za-z0-9._~/#?=&%-]*", url):
        return url
    return None


def safe_source_url(url) -> str | None:
    """Fuentes escritas a mano: https, host analizado de verdad, sin credenciales ni puertos raros,
    y nada de GitHub, descargas, vídeos o acortadores."""
    if not isinstance(url, str) or any(ord(c) < 33 for c in url):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    host = (parts.hostname or "").lower().rstrip(".")
    if parts.scheme != "https" or not host or "." not in host or parts.username or parts.password or port not in (None, 443):
        return None
    blocked = ("github.com", "githubusercontent.com", "github.io", "gitlab.com", "codeberg.org", "mega.nz", "mega.io",
               "mediafire.com", "drive.google.com", "dropbox.com", "t.me", "telegram.me", "rumble.com", "kick.com",
               "pixeldrain.com", "gofile.io", "anonfiles.com", "1fichier.com", "bit.ly", "tinyurl.com", "cutt.ly")
    if any(host == b or host.endswith("." + b) for b in blocked):
        return None
    if parts.path.lower().endswith((".exe", ".zip", ".rar", ".7z", ".msi", ".iso", ".torrent")):
        return None
    return url


SOCIAL_HOSTS = {"x": ("x.com", "twitter.com"), "discord": ("discord.gg", "discord.com")}


def safe_social_url(kind: str, url) -> str | None:
    """Enlaces de X y Discord de site.json: solo esos dominios exactos."""
    if not isinstance(url, str):
        return None
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or host.removeprefix("www.") not in SOCIAL_HOSTS.get(kind, ()) or parts.username or parts.port:
        return None
    return url


# ---------------------------------------------------------------- modelos


@dataclass
class Project:
    id: str
    slug: str
    name: str
    score: float
    reached: str
    reached_es: str
    playable: bool
    fps: float | None
    gpu: list[str]
    verification: str | None
    verified: bool
    private: bool
    nuked: bool
    nuked_at: datetime | None
    tier: str
    approach_es: str | None
    target: str | None
    based_on: list[str]
    assessed_at: datetime | None
    story_es: str | None = None
    render_es: str | None = None
    stability_es: str | None = None
    tracks: dict[str, float] = field(default_factory=dict)
    rank: int | None = None

    @property
    def verification_es(self) -> str:
        return VERIFICATION_ES.get(self.verification, VERIFICATION_ES[None])


@dataclass
class PWNews:
    id: str
    date: datetime | None
    title: str
    dek: str
    category: str
    url: str


@dataclass
class Tracker:
    updated: datetime | None
    projects: list[Project]          # todos, ordenados como PortWatch
    ranking: list[Project]           # clasificación pública
    private: list[Project]           # builds privadas activas
    nuked: list[Project]             # retirados
    leader: Project | None           # líder de la clasificación pública
    overall: Project | None          # el más avanzado contando builds privadas
    history: list[dict]              # [{date, leader, leader_name, top3, tracked}]
    news: list[PWNews]
    flagged: list[tuple[str, str, str | None]]  # (titulo, texto, etiqueta)
    dmca_notices: int
    exe_released: datetime | None
    counts: dict[str, int]


# ---------------------------------------------------------------- PortWatch


def fetch_tracker(timeout: float = 25) -> dict:
    req = urllib.request.Request(TRACKER_URL, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL fija)
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("tracker.json demasiado grande")
    return validate(json.loads(raw.decode("utf-8")))


def load_tracker_file(path: Path) -> dict:
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))


def validate(data) -> dict:
    if not isinstance(data, dict) or not isinstance(data.get("efforts"), list) or not data["efforts"]:
        raise ValueError("tracker.json con formato inesperado (faltan 'efforts')")
    return data


def _str(v, limit: int = 300) -> str:
    return v.strip()[:limit] if isinstance(v, str) else ""


def _project(e: dict, s: sc.Score) -> Project:
    gta = e.get("gta") if isinstance(e.get("gta"), dict) else {}
    nuked = e.get("nuked")
    nuked_at = parse_dt(nuked.get("at")) if isinstance(nuked, dict) else None
    approach = _str(e.get("approach"), 80)
    p = Project(
        id=_str(e.get("id"), 80) or slugify(e.get("name", "")),
        slug=slugify(e.get("id") or e.get("name") or ""),
        name=_str(e.get("name"), 80) or "?",
        score=s.score,
        reached=s.reached,
        reached_es=s.reached_es,
        playable=s.playable,
        fps=num(gta.get("fps")) or None,
        gpu=[_str(g, 20) for g in (e.get("gpu") or []) if isinstance(g, str)][:4],
        verification=e.get("verification") if e.get("verification") in ("portwatch", "self-reported") else None,
        verified=e.get("verification") == "portwatch",
        private=sc.is_private_build(e),
        nuked=bool(nuked),
        nuked_at=nuked_at,
        tier=_str(e.get("tier"), 20),
        approach_es=APPROACH_ES.get(approach.lower(), approach or None) if approach else None,
        target=_str(e.get("target"), 60) or None,
        based_on=[_str(b, 40) for b in (e.get("basedOn") or []) if isinstance(b, str)][:6],
        assessed_at=parse_dt(e.get("assessedAt")),
        tracks=s.tracks,
    )
    if s.playable:
        p.story_es = sc.step_label(sc.STORY_ES, gta.get("story"))
        p.render_es = sc.step_label(sc.RENDER_ES, gta.get("render"))
        p.stability_es = sc.STABILITY_ES[sc.stability_key(gta.get("stability"))]
    return p


def build_tracker(data: dict) -> Tracker:
    seen: set[str] = set()
    efforts = []
    for e in data.get("efforts", []):
        if not isinstance(e, dict):
            continue
        eid = _str(e.get("id"), 80) or slugify(e.get("name", ""))
        if eid in seen:
            continue
        seen.add(eid)
        efforts.append(e)
    data = {**data, "efforts": efforts}
    scored = sc.all_scored(data)
    projects = [_project(e, s) for e, s in scored]
    by_id = {p.id: p for p in projects}

    ranking = []
    for i, (e, _s) in enumerate(sc.ranking(data), 1):
        p = by_id.get(_str(e.get("id"), 80))
        if p:
            p.rank = i
            ranking.append(p)

    tracked = [p for p in projects if p.tier == "tracked"]
    private = [p for p in tracked if p.private and not p.nuked]
    nuked = sorted([p for p in projects if p.nuked], key=lambda p: p.nuked_at or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
    alive = [p for p in tracked if not p.nuked]
    overall = max(alive, key=lambda p: p.score) if alive else None

    history = []
    for h in data.get("history") or []:
        if not isinstance(h, dict):
            continue
        dt = parse_dt(h.get("date"))
        lead = num(h.get("leader"))
        if dt is None or lead is None:
            continue
        lid = _str(h.get("leaderId"), 80)
        history.append({
            "date": dt,
            "leader": lead,
            "leader_name": by_id[lid].name if lid in by_id else lid,
            "top3": num(h.get("top3")),
            "tracked": int(num(h.get("tracked")) or 0),
        })
    history.sort(key=lambda h: h["date"])

    news = []
    for n in data.get("news") or []:
        if not isinstance(n, dict) or not n.get("id"):
            continue
        nid = _str(n.get("id"), 120)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", nid):
            continue
        url = safe_portwatch_url(f"{PORTWATCH}news/{nid}.html")
        if not url:
            continue
        news.append(PWNews(
            id=nid, date=parse_dt(n.get("publishedAt") or n.get("date")),
            title=_str(n.get("title"), 200), dek=_str(n.get("dek"), 400),
            category=_str(n.get("category"), 30), url=url,
        ))
    news.sort(key=lambda n: n.date or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    flagged = []
    for f in data.get("flagged") or []:
        if not isinstance(f, dict):
            continue
        fid = _str(f.get("id"), 60)
        count = num(f.get("count"))
        label = f"{int(count)} detectados" if count else None
        if fid in FLAGGED_ES:
            t, txt = FLAGGED_ES[fid]
        else:
            t, txt = "Otro patrón sospechoso", "Se ha detectado otro tipo de repos o webs sospechosos. Desconfía de cualquier descarga."
        flagged.append((t, txt, label))

    dmca = [d for d in data.get("dmca") or [] if isinstance(d, dict)]

    exe = data.get("exe") if isinstance(data.get("exe"), dict) else {}
    exe_released = parse_dt(exe.get("releasedAt")) if exe.get("status") == "released" else None

    counts = {
        "tracked": len(alive),
        "public": len(ranking),
        "private": len(private),
        "nuked": len(nuked),
        "playable": sum(1 for p in alive if p.playable),
        "verified": sum(1 for p in alive if p.verified),
        "total": len(projects),
    }

    return Tracker(
        updated=parse_dt(data.get("updated")), projects=projects, ranking=ranking, private=private,
        nuked=nuked, leader=ranking[0] if ranking else None, overall=overall, history=history,
        news=news, flagged=flagged, dmca_notices=len(dmca),
        exe_released=exe_released, counts=counts,
    )


# ---------------------------------------------------------------- contenido propio


@dataclass
class Article:
    slug: str
    date: datetime
    title: str
    lead: str
    body: list[str]
    tag: str
    sources: list[tuple[str, str]]
    image: dict | None = None   # {"id", "alt", "credito"}: captura oficial guardada en static/noticias/<id>-640|1280.jpg


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _safe_slug(slug: str) -> str:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug or ""):
        raise ValueError(f"Slug no válido en noticias.json: {slug!r} (solo a-z, 0-9 y guiones)")
    return slug


def load_articles(path: Path) -> list[Article]:
    out = []
    for a in load_json(path):
        dt = parse_dt(a["fecha"])
        if dt is None:
            raise ValueError(f"Fecha no válida en noticia: {a.get('titulo')}")
        sources = []
        for s in a.get("fuentes", []):
            url = safe_source_url(s.get("url"))
            if url:
                sources.append((s["nombre"], url))
        img = a.get("imagen")
        if img is not None:
            if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", img.get("id") or "") or not (img.get("alt") or "").strip():
                raise ValueError(f"Imagen no válida en noticia: {a.get('titulo')}")
            carpeta = Path(path).resolve().parent.parent / "static" / "noticias"
            for w in (640, 1280):
                if not (carpeta / f"{img['id']}-{w}.jpg").is_file():
                    raise ValueError(f"Falta static/noticias/{img['id']}-{w}.jpg")
            img = {"id": img["id"], "alt": img["alt"].strip(), "credito": (img.get("credito") or "").strip()}
        out.append(Article(
            slug=_safe_slug(a.get("slug") or slugify(a["titulo"])), date=dt, title=a["titulo"],
            lead=a["entradilla"], body=list(a["cuerpo"]), tag=a.get("etiqueta", "Noticia"),
            sources=sources, image=img,
        ))
    slugs = [a.slug for a in out]
    if len(slugs) != len(set(slugs)):
        raise ValueError("Hay dos noticias con el mismo slug")
    out.sort(key=lambda a: a.date, reverse=True)
    return out
