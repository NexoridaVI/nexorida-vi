"""Portadas propias para cada noticia, generadas como SVG.

No usamos fotos de prensa ni capturas de otros medios (tienen derechos). Cada portada se dibuja a partir del tema y
del slug de la noticia: un atardecer con skyline y suelo en perspectiva, los colores del tema, su icono y, si el
titular trae una cifra destacada, esa cifra en grande. El mismo slug da siempre la misma portada.
"""
from __future__ import annotations

import hashlib
import html
import random
import re

PALETAS = {
    "Seguridad": ("#fb7185", "#fbbf24"),
    "DMCA": ("#ff4fa3", "#8b5cf6"),
    "Ports": ("#22d3ee", "#8b5cf6"),
    "Radar PC": ("#8b5cf6", "#22d3ee"),
    "Explicado": ("#fbbf24", "#ff4fa3"),
    "Online": ("#34d399", "#22d3ee"),
}
DEFECTO = ("#ff4fa3", "#8b5cf6")

ICONOS = {
    "Seguridad": "M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z M9 12l2 2 4-4",
    "DMCA": "M7 3h7l4 4v14H7z M14 3v4h4 M9.5 12.5l5 5 M14.5 12.5l-5 5",
    "Ports": "M8 8l-4 4 4 4 M16 8l4 4-4 4 M13.5 6l-3 12",
    "Radar PC": "M3 5h18v11H3z M8 20h8 M12 16v4",
    "Explicado": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.6V14 M12 17.5h.01",
    "Online": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M3 12h18 M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z",
}
ICONO_DEFECTO = "M4 5h16v14H4z M8 9h8 M8 13h5"

# Cifras con separador de miles («13.900», «3.790») o porcentajes («91 %»).
CIFRA_RE = re.compile(r"(?<![\d.,])(?:\d{1,3}(?:\.\d{3})+|\d{1,3}(?:,\d+)?\s?%)")

W, H = 640, 280
HORIZONTE = 186


def cifra(titulo: str) -> str:
    m = CIFRA_RE.search(titulo)
    return m.group(0).replace(" ", " ") if m else ""


def _rng(slug: str) -> random.Random:
    return random.Random(int(hashlib.sha256(slug.encode("utf-8")).hexdigest()[:16], 16))


def _skyline(r: random.Random) -> str:
    x, partes = -10, []
    while x < W + 10:
        ancho = r.randint(18, 46)
        alto = r.choice([r.randint(14, 40), r.randint(30, 70), r.randint(55, 105)])
        partes.append(f"M{x} {HORIZONTE}V{HORIZONTE - alto}h{ancho}V{HORIZONTE}z")
        if alto > 75 and r.random() < .5:  # antena
            n = r.randint(8, 18)
            partes.append(f"M{x + ancho // 2 - 1} {HORIZONTE - alto}v-{n}h2v{n}z")
        x += ancho + r.randint(0, 6)
    return " ".join(partes)


def _palmeras(r: random.Random) -> str:
    out = []
    for _ in range(r.randint(1, 3)):
        x = r.choice([r.randint(20, 150), r.randint(470, 620)])
        alto = r.randint(70, 110)
        curva, punta = r.randint(-8, 8), r.randint(-6, 10)
        tx, ty = x + punta, HORIZONTE + 6 - alto
        out.append(f'<path d="M{x} {HORIZONTE + 6}q{curva} -{alto // 2} {punta} -{alto}" '
                   f'stroke="#07060d" stroke-width="4" fill="none" stroke-linecap="round"/>')
        for dx, dy in ((-34, 10), (34, 10), (-26, 22), (26, 22), (r.choice([-8, 10]), -14)):
            out.append(f'<path d="M{tx} {ty}q{dx // 2} -{abs(dx) // 4 + 6} {dx} {dy}" stroke="#07060d" '
                       f'stroke-width="5" fill="none" stroke-linecap="round"/>')
    return "".join(out)


def _suelo(c1: str) -> str:
    lineas = []
    for i in range(1, 7):  # horizontales cada vez más separadas
        y = HORIZONTE + (H - HORIZONTE) * (i / 6) ** 1.8
        lineas.append(f"M0 {y:.1f}H{W}")
    for i in range(-8, 9):  # radiales hacia el punto de fuga
        lineas.append(f"M{W / 2 + i * 14:.1f} {HORIZONTE}L{W / 2 + i * 120:.1f} {H}")
    return f'<path d="{" ".join(lineas)}" stroke="{c1}" stroke-opacity=".35" stroke-width="1.2" fill="none"/>'


def portada(slug: str, tag: str, titulo: str, clase: str = "news-cover") -> str:
    """SVG decorativo (aria-hidden): el texto de la noticia ya está en la tarjeta."""
    c1, c2 = PALETAS.get(tag, DEFECTO)
    r = _rng(slug)
    uid = "c" + hashlib.sha256(f"{clase}:{slug}".encode("utf-8")).hexdigest()[:8]
    sol_x = r.randint(150, 490)
    sol_r = r.randint(62, 84)
    franjas = "".join(
        f'<rect x="0" y="{HORIZONTE - sol_r * k / 6:.1f}" width="{W}" height="{2 + k * .9:.1f}" fill="#000"/>'
        for k in range(1, 5)
    )
    estrellas = "".join(
        f'<circle cx="{r.randint(0, W)}" cy="{r.randint(6, HORIZONTE - 60)}" r="{r.choice([.8, 1, 1.4])}" '
        f'fill="#fff" opacity="{r.uniform(.25, .7):.2f}"/>'
        for _ in range(18)
    )
    num = cifra(titulo)
    num_svg = (f'<text x="28" y="{HORIZONTE - 22}" class="cv-num" fill="#fff" '
               f'font-size="{68 if len(num) <= 6 else 56}" font-weight="800" letter-spacing="-2">{html.escape(num)}</text>'
               ) if num else ""
    icono = ICONOS.get(tag, ICONO_DEFECTO)
    return f"""<svg class="{clase}" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" aria-hidden="true" focusable="false" role="presentation">
<defs>
<linearGradient id="{uid}b" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0d0b18"/><stop offset=".55" stop-color="{c2}" stop-opacity=".55"/><stop offset=".66" stop-color="{c1}" stop-opacity=".9"/><stop offset=".665" stop-color="#07060d"/><stop offset="1" stop-color="#07060d"/></linearGradient>
<linearGradient id="{uid}s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff3c4"/><stop offset=".45" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>
<mask id="{uid}m"><rect width="{W}" height="{H}" fill="#fff"/>{franjas}</mask>
<clipPath id="{uid}c"><rect width="{W}" height="{HORIZONTE}"/></clipPath>
</defs>
<rect width="{W}" height="{H}" fill="url(#{uid}b)"/>
{estrellas}
<circle cx="{sol_x}" cy="{HORIZONTE}" r="{sol_r}" fill="url(#{uid}s)" mask="url(#{uid}m)" clip-path="url(#{uid}c)"/>
<path d="{_skyline(r)}" fill="#07060d" opacity=".92"/>
{_palmeras(r)}
{_suelo(c1)}
{num_svg}
<g transform="translate({W - 84} 22)"><rect width="62" height="62" rx="18" fill="#07060d" fill-opacity=".45" stroke="#fff" stroke-opacity=".22"/>
<path transform="translate(13 13) scale(1.5)" d="{icono}" fill="none" stroke="#fff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></g>
</svg>"""
