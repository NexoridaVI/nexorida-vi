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

export function corsHeaders(env, req) {
  const origin = req.headers.get("origin");
  if (origin !== env.SITE_ORIGIN) return {};
  return {
    "access-control-allow-origin": env.SITE_ORIGIN,
    "access-control-allow-credentials": "true",
    "access-control-allow-methods": "GET, POST, DELETE, OPTIONS",
    "access-control-allow-headers": "content-type",
    "access-control-max-age": "600",
    vary: "origin",
  };
}

/** Las escrituras solo se aceptan desde la propia web y en JSON (fuerza la comprobación previa CORS). */
export function exigirOrigen(env, req) {
  if (req.headers.get("origin") !== env.SITE_ORIGIN) throw new HttpError(403, "Origen no permitido.");
  if (!(req.headers.get("content-type") || "").toLowerCase().startsWith("application/json")) {
    throw new HttpError(415, "Se esperaba JSON.");
  }
}

export async function leerJson(req, max = 4096) {
  const raw = await req.text();
  if (raw.length > max) throw new HttpError(413, "Petición demasiado grande.");
  try { return JSON.parse(raw || "{}"); } catch { throw new HttpError(400, "JSON no válido."); }
}

// ---------------------------------------------------------------- cookies
export function leerCookie(req, nombre) {
  const c = req.headers.get("cookie") || "";
  for (const part of c.split(/;\s*/)) {
    const i = part.indexOf("=");
    if (i > 0 && part.slice(0, i) === nombre) return decodeURIComponent(part.slice(i + 1));
  }
  return null;
}

export function cookie(nombre, valor, maxAgeSeg) {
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

export function rutaSegura(next) {
  const n = String(next || "/comunidad/");
  return n.startsWith("/") && !n.startsWith("//") && !n.includes("\\") && n.length < 200 ? n : "/comunidad/";
}
