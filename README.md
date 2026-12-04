# NEXORIDA VI · web

Web estática en español sobre GTA VI en PC: el radar de la versión oficial y la clasificación de los ports de la comunidad.
Es la fase 1 del plan: radar del PC + escena de ports + noticias + seguridad.

## Cómo funciona

- `build.py` genera la web en `_site/`. Solo usa la biblioteca estándar de Python 3.12.
- Los datos de los ports se descargan de `https://portwatch-vi.xyz/data/tracker.json` en cada generación. Los % se calculan con la misma fórmula que PortWatch (`web/scoring.py`).
- El contenido propio está en `content/`:
  - `site.json`: nombre, URL pública, enlaces de X y Discord (si `discord` está vacío, el botón no aparece).
  - `radar.json`: estado del PC oficial, lo confirmado, rumores, falsos, precedentes y preguntas frecuentes.
  - `noticias.json`: noticias en español, cada una con sus fuentes.
- GitHub Actions (`.github/workflows/deploy.yml`) pasa las pruebas, genera la web y la publica en GitHub Pages en cada cambio y cada 10 minutos (GitHub retrasa las tareas programadas, así que en la práctica va con 10-30 min de retraso). Si PortWatch no responde, no se publica nada y sigue online la versión anterior.

## Qué genera además de las páginas

- `sitemap.xml` (con la fecha real de cada noticia), `feed.xml` (RSS con enlace Atom), `robots.txt`.
- `manifest.webmanifest` e iconos `static/icon-192.png` / `icon-512.png`: la web se puede instalar en el móvil.
- `data/estado.json`: resumen público (líder, top 10, contadores) para el bot u otras webs.
- Al terminar, `build.py` comprueba que ningún enlace interno ni `#ancla` esté roto; si lo hay, falla y no se publica.
- `build.py` solo borra una carpeta de salida vacía o creada por él mismo (lleva el archivo `.nexorida-build`).

## La carrera (PortWatch Lab)

- Desde el 30 nov 2026 la clasificación principal de PortWatch sale de PortWatch Lab: `data/community.json`, con informes
  de la comunidad. `web/lab.py` reproduce sus reglas (25 probadores por modo de RT y fps, fidelidad y memoria medidos;
  cuenta el mejor modo; las versiones de `nukedBuilds` salen de la carrera).
- La evaluación manual antigua de `tracker.json` sigue en la página de ports como «En observación».
- «Actualizado hace X» y el pie muestran el **último cambio real** de las cifras (el último punto del historial), no la hora
  de generación ni el campo `updated` de PortWatch, que cambia aunque no cambie nada visible.
- «Últimos cambios» sale solo de datos reales: eventos del historial de la carrera (nuevo líder, entradas, salidas y saltos de
  2 puntos en el mismo modo de RT), las retiradas de `nukedBuilds` y nuestras noticias.
- En local: `python -I build.py --tracker <tracker.json> --community <community.json>`; si junto al tracker hay un
  `community.json`, se usa solo. Relleno del historial de la carrera: `python -I tools/seed_history.py --lab --since <fecha>`.

## Historial por port

- Cada generación añade una «foto» de cada proyecto a `historial.json` solo si sus cifras han cambiado (`web/history.py`).
- En GitHub el historial vive en la rama `datos`: el workflow la lee, añade la foto, publica la web y la vuelve a guardar.
- Con él salen la gráfica de evolución y la lista de cambios en cada ficha, y los ▲▼ de las últimas 24 h en la clasificación.
- También se publica en `data/historial.json`.
- Relleno inicial (desde el 24 nov 2026, cuando PortWatch estrenó su escala actual): `python -I tools/seed_history.py`.
- En local: `python -I build.py --historial <ruta a historial.json>`; sin `--historial` la web sale sin historial.

## Reglas de contenido

- Nunca se enlazan repositorios de ports, vídeos, pruebas, descargas ni material filtrado. `web/data.py` solo deja pasar enlaces a portwatch-vi.xyz y fuentes escritas a mano, y bloquea GitHub, Mega, Rumble y similares.
- Todo dato externo se escapa al generar el HTML.

## Uso en local

```powershell
python -I build.py
python -I -m unittest discover -s tests
python -I -m http.server 8790 --bind 127.0.0.1 --directory _site
```

Sin red: `python -I build.py --tracker tests/fixtures/tracker.json --out <carpeta temporal>`.

## Añadir una noticia

Añade un objeto al principio de `content/noticias.json` con `slug`, `fecha` (ISO), `etiqueta`, `titulo`, `entradilla`, `cuerpo` (lista de párrafos) y `fuentes`. Sube el cambio y en un par de minutos está online.

## Imagen para redes

`static/og.png` (1200×630) se genera desde `assets-src/og.html` con Edge en modo headless.
