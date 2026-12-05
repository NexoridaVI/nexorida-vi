"""Vigilancia automática de los documentos oficiales de Take-Two ante la SEC (EDGAR).

EDGAR publica gratis y sin clave los envíos de cada empresa en data.sec.gov. La SEC pide identificarse en el
User-Agent con un contacto: usamos el correo público de la web. Solo nos interesan los documentos donde Take-Two
anuncia resultados o novedades: 8-K (comunicados), 10-Q (trimestrales) y 10-K (anual).

Esto nunca cambia el estado del radar por sí solo: si aparece un documento posterior a la última revisión manual,
la página avisa de que está pendiente de revisar. Si EDGAR falla, la web se publica igual sin este bloque.
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import date
from pathlib import Path

SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik}.json"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"
CIK_RE = re.compile(r"\d{10}")
ACC_RE = re.compile(r"\d{10}-\d{2}-\d{6}")
DOC_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,120}")
MAX_BYTES = 5 * 1024 * 1024   # tope de lectura, como el resto de fuentes externas
FORMS = {"8-K": "Comunicado", "10-Q": "Informe trimestral", "10-K": "Informe anual"}
ITEMS_8K = {"2.02": "resultados", "7.01": "información al mercado", "8.01": "otros hechos"}


def fetch(cik: str, contacto: str, timeout: float = 20) -> dict:
    if not CIK_RE.fullmatch(cik):
        raise ValueError(f"CIK no válido: {cik!r}")
    ua = f"NEXORIDA VI web {contacto}".strip()
    req = urllib.request.Request(SUBMISSIONS.format(cik=cik), headers={"User-Agent": ua, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (URL fija de la SEC)
        raw = r.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Respuesta de la SEC demasiado grande")
    return json.loads(raw.decode("utf-8"))


def load_file(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def recientes(raw, cik: str, limit: int = 3) -> list[dict] | None:
    """Últimos 8-K/10-Q/10-K, del más nuevo al más viejo.

    Devuelve None si la respuesta no tiene la forma esperada: así la web dice «no disponible» en vez de
    «sin documentos», que parecería una comprobación correcta."""
    if not CIK_RE.fullmatch(str(cik)) or not isinstance(raw, dict):
        return None
    r = (raw.get("filings") or {}).get("recent") if isinstance(raw.get("filings"), dict) else None
    if not isinstance(r, dict):
        return None
    cols = [r.get(k) for k in ("form", "filingDate", "accessionNumber", "primaryDocument")]
    if not all(isinstance(c, list) for c in cols) or len({len(c) for c in cols}) != 1 or not cols[0]:
        return None
    items = r.get("items")
    if not isinstance(items, list) or len(items) != len(cols[0]):
        items = [""] * len(cols[0])
    out = []
    for form, fecha, acc, doc, it in zip(*cols, items):
        if not all(isinstance(x, str) for x in (form, fecha, acc, doc)):
            continue
        if form not in FORMS or not ACC_RE.fullmatch(acc) or not DOC_RE.fullmatch(doc) or ".." in doc:
            continue
        try:
            dia = date.fromisoformat(fecha)
        except ValueError:
            continue
        etiqueta = FORMS[form]
        if form == "8-K" and isinstance(it, str):
            temas = [ITEMS_8K[x] for x in it.split(",") if x in ITEMS_8K]
            if temas:
                etiqueta += " sobre " + " y ".join(temas)
        out.append({"form": form, "etiqueta": etiqueta, "fecha": dia, "acc": acc,
                    "url": ARCHIVE.format(cik=int(cik), acc=acc.replace("-", ""), doc=doc)})
    out.sort(key=lambda x: x["fecha"], reverse=True)
    return out[:limit]
