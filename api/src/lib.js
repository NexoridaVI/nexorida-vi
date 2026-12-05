// Utilidades comunes de la API: catálogos cerrados, validación, filtro de contenido, criptografía y respuestas.

export const JUEGOS = {
  "gtao-pc": "GTA Online (GTA V) · PC",
  // "gta6o-pc": "GTA 6 Online · PC",  // se activa cuando GTA 6 Online exista y se pueda jugar en PC
};

export const REGIONES = {
  es: "España", mx: "México", ar: "Argentina", co: "Colombia", cl: "Chile", pe: "Perú",
  ve: "Venezuela", ec: "Ecuador", uy: "Uruguay", us: "EE. UU. (en español)", latam: "Otro país de Latinoamérica",
};

export const ACTIVIDADES = {
  golpes: "Golpes", contactos: "Misiones y contactos", carreras: "Carreras", negocios: "Negocios",
  libre: "Modo libre", eventos: "Eventos semanales", novatos: "Ayudar a novatos",
};

export const TIPOS_APORTE = { pregunta: "Pregunta", aviso: "Aviso", idea: "Idea" };

export const LIMITES = {
  gruposActivosPorUsuario: 2,
  gruposPorDia: 6,
  aportesPorDia: 3,
  notaMax: 200,
  aporteMin: 20,
  aporteMax: 500,
  plazasMax: 7,
  diasAntelacion: 7,
  horasAhora: 4,            // un anuncio «ahora» dura 4 h
  horasTrasInicio: 3,       // uno programado sigue visible 3 h después de empezar
  sesionDias: 30,
};

const HOUR = 3600_000;
const DAY = 24 * HOUR;
export { HOUR, DAY };

// ---------------------------------------------------------------- filtro de contenido
// Nada de enlaces ni de nada que ayude a localizar copias del juego, trampas o menús para el online.
const BLOQUEADAS = [
  "descarga", "descargar", "download", "mega.nz", "mediafire", "torrent", "magnet", "crack", "repack",
  "build", "builds", "leak", "filtrad", "filtración", "filtracion", "ejecutable", ".exe", "instalador",
  "mod menu", "modmenu", "menú de mods", "menu de mods", "cheat", "trampa", "hack", "dinero gratis",
  "recovery", "recuperación de cuenta", "boost", "vendo", "compro", "paypal", "bizum", "telegram", "whatsapp",
  "port de gta", "victory", "nvictory", "github", "gofile", "pixeldrain",
];
const URL_RE = /(https?:\/\/|www\.|discord\.gg|discord(app)?\.com\/invite|\b[a-z0-9-]+\.(com|net|org|io|gg|xyz|es|me|ly|to|ru|cc)\b)/i;
const MENCION_RE = /@(everyone|here)|<@[!&]?\d+>/i;
const CONTACTO_RE = /(\+?\d[\d\s.-]{7,}\d)|([^\s@]+@[^\s@]+\.[a-z]{2,})/i;   // teléfonos y correos

export function limpiarTexto(s) {
  return String(s ?? "")
    .normalize("NFC")
    .replace(/[\u0000-\u0008\u000B-\u001F\u007F​-‏‪-‮⁦-⁩]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** Devuelve null si el texto es aceptable o un motivo legible si no. */
export function motivoRechazo(texto) {
  const t = texto.toLowerCase();
  if (URL_RE.test(t)) return "No se permiten enlaces.";
  if (MENCION_RE.test(t)) return "No se permiten menciones.";
  if (CONTACTO_RE.test(t)) return "No pongas teléfonos ni correos: el contacto es tu Discord.";
  for (const w of BLOQUEADAS) if (t.includes(w)) return "El texto contiene palabras no permitidas en la comunidad.";
  return null;
}

// ---------------------------------------------------------------- respuestas
export class HttpError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export function json(data, status = 200, headers = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", ...headers },
  });
}

/** Cabeceras de seguridad para todas las respuestas: la API solo sirve JSON, nunca páginas. */
export const CABECERAS_SEGURIDAD = {
  "x-content-type-options": "nosniff",
  "x-frame-options": "DENY",
  "referrer-policy": "no-referrer",
  "content-security-policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
  "strict-transport-security": "max-age=31536000",
  "cross-origin-opener-policy": "same-origin",
  "permissions-policy": "interest-cohort=(), browsing-topics=()",
};

/** Huella de red para «un voto por persona»: la IP en IPv4 y el prefijo /64 en IPv6 (cada casa recibe
 *  millones de direcciones IPv6 y cambiar de una a otra no debe dar votos extra). */
export function redVotante(ip) {
  let s = String(ip || "").trim().toLowerCase();
  const mapeada = s.match(/^::ffff:(\d{1,3}(?:\.\d{1,3}){3})$/);  // IPv4 escrita como IPv6
  if (mapeada) s = mapeada[1];
  if (!s.includes(":")) return /^\d{1,3}(\.\d{1,3}){3}$/.test(s) ? s : "0.0.0.0";
  const [cabeza, cola = ""] = s.split("::");
  const a = cabeza ? cabeza.split(":") : [];
  const b = s.includes("::") ? (cola ? cola.split(":") : []) : [];
  const grupos = s.includes("::") ? [...a, ...Array(Math.max(0, 8 - a.length - b.length)).fill("0"), ...b] : a;
  if (grupos.length !== 8 || !grupos.every((g) => /^[0-9a-f]{1,4}$/.test(g))) return "0.0.0.0";
  return grupos.slice(0, 4).map((g) => parseInt(g, 16).toString(16)).join(":") + "::/64";
}

export function corsHeaders(env, req) {
  const origin = req.headers.get("origin");
  if (origin !== env.SITE_ORIGIN) return { vary: "Origin" };   // Vary siempre: las cachés no mezclan variantes
  const h = {
    "access-control-allow-origin": env.SITE_ORIGIN,
    "access-control-allow-methods": "GET, POST, DELETE, OPTIONS",
    "access-control-allow-headers": "content-type",
    "access-control-max-age": "600",
    vary: "Origin",
  };
  if (env.LOGIN_ACTIVO === "1") h["access-control-allow-credentials"] = "true";  // sin cuentas no hacen falta cookies
  return h;
}

/** Las escrituras solo se aceptan desde la propia web y en JSON (fuerza la comprobación previa CORS). */
export function exigirOrigen(env, req) {
  if (req.headers.get("origin") !== env.SITE_ORIGIN) throw new HttpError(403, "Origen no permitido.");
  if ((req.headers.get("content-type") || "").split(";", 1)[0].trim().toLowerCase() !== "application/json") {
    throw new HttpError(415, "Se esperaba JSON.");
  }
}

/** Lee un objeto JSON pequeño. Rechaza antes de leer si la longitud declarada ya supera el máximo, y cualquier
 *  cosa que no sea un objeto (null, números, listas) para que nunca llegue a la lógica. */
export async function leerBytes(req, max) {
  if (Number(req.headers.get("content-length") || 0) > max) throw new HttpError(413, "Petición demasiado grande.");
  if (!req.body) return new Uint8Array();
  const reader = req.body.getReader();
  const buf = new Uint8Array(max);
  let total = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return buf.subarray(0, total);
      if (total + value.byteLength > max) {
        await reader.cancel().catch(() => {});
        throw new HttpError(413, "Petición demasiado grande.");
      }
      buf.set(value, total);
      total += value.byteLength;
    }
  } finally {
    try { reader.releaseLock(); } catch { /* ya liberado */ }
  }
}

export async function leerTexto(req, max) {
  try { return new TextDecoder("utf-8", { fatal: true }).decode(await leerBytes(req, max)); }
  catch (e) { if (e instanceof HttpError) throw e; throw new HttpError(400, "Texto no válido."); }
}

export async function leerJson(req, max = 4096) {
  const raw = await leerTexto(req, max);
  let data;
  try { data = JSON.parse(raw || "{}"); } catch { throw new HttpError(400, "JSON no válido."); }
  if (!data || typeof data !== "object" || Array.isArray(data)) throw new HttpError(400, "JSON no válido.");
  return data;
}

// ---------------------------------------------------------------- cookies
export function leerCookie(req, nombre) {
  const c = req.headers.get("cookie") || "";
  for (const part of c.split(/;\s*/)) {
    const i = part.indexOf("=");
    if (i > 0 && part.slice(0, i) === nombre) {
      try { return decodeURIComponent(part.slice(i + 1)); } catch { return null; }  // cookie mal codificada
    }
  }
  return null;
}

export function cookie(nombre, valor, maxAgeSeg) {  // nombre con prefijo __Host-: sin Domain, Secure y Path=/
  return `${nombre}=${encodeURIComponent(valor)}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${maxAgeSeg}`;
}

// ---------------------------------------------------------------- criptografía
const enc = new TextEncoder();

export function hex(buf) {
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export function fromHex(h) {
  const out = new Uint8Array(h.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(h.substr(i * 2, 2), 16);
  return out;
}

export async function hmac(secret, data) {
  const key = await crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, enc.encode(data)));
}

export function tokenAleatorio(bytes = 32) {
  const b = new Uint8Array(bytes);
  crypto.getRandomValues(b);
  return hex(b);
}

// ---------------------------------------------------------------- fechas
/** Fecha AAAA-MM-DD en hora de España (la pregunta del día cambia a medianoche peninsular). */
export function hoyMadrid(ms = Date.now()) {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid", year: "numeric", month: "2-digit", day: "2-digit" })
    .format(new Date(ms));
}

// Predicción del radar: rondas semanales (de lunes a domingo, hora de Madrid) con tramos fijos para poder comparar
// cómo cambia la opinión. Un tramo deja de votarse cuando pasa su fecha («hasta»); el índice nunca cambia.
export const PREDICCION = {
  texto: "¿Cuándo anunciará Rockstar GTA VI para PC?",
  opciones: [
    { texto: "Antes de que acabe 2026", hasta: "2026-12-31" },
    { texto: "Entre enero y marzo de 2027", hasta: "2027-03-31" },
    { texto: "Entre abril y junio de 2027", hasta: "2027-06-30" },
    { texto: "En la segunda mitad de 2027", hasta: "2027-12-31" },
    { texto: "En 2028 o más tarde" },
    { texto: "No lo sé" },
  ],
};

/** Lunes (AAAA-MM-DD) de la semana en curso en Madrid: identifica la ronda de la predicción. */
export function lunesMadrid(ms = Date.now()) {
  const [y, m, d] = hoyMadrid(ms).split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  dt.setUTCDate(dt.getUTCDate() - ((dt.getUTCDay() + 6) % 7));
  return dt.toISOString().slice(0, 10);
}

export function sumarDias(iso, n) {
  const dt = new Date(iso + "T00:00:00Z");
  dt.setUTCDate(dt.getUTCDate() + n);
  return dt.toISOString().slice(0, 10);
}

/** Calendario de preguntas: solo entradas bien formadas (fecha ISO, texto corto, 2-5 opciones cortas). */
export function preguntasValidas(lista) {
  if (!Array.isArray(lista)) return [];
  const vistas = new Set();
  return lista.filter((p) => {
    const ok = p && typeof p === "object" && /^\d{4}-\d{2}-\d{2}$/.test(p.fecha) && !vistas.has(p.fecha) &&
      typeof p.texto === "string" && p.texto.length >= 5 && p.texto.length <= 200 &&
      Array.isArray(p.opciones) && p.opciones.length >= 2 && p.opciones.length <= 6 &&
      p.opciones.every((o) => typeof o === "string" && o.length >= 1 && o.length <= 60);
    if (ok) vistas.add(p.fecha);
    return ok;
  });
}

export function rutaSegura(next) {
  const n = String(next || "/comunidad/");
  return n.startsWith("/") && !n.startsWith("//") && !n.includes("\\") && n.length < 200 ? n : "/comunidad/";
}
