// NEXORIDA VI · API de comunidad en Cloudflare Workers (plan gratuito) con D1.
// Tablón «Busco grupo», aportes de la comunidad moderados desde Discord, pregunta del día, predicción del radar
// y datos del servidor.
// La web es estática: si esta API cae, la web sigue funcionando y solo se ocultan las partes interactivas.
import {
  JUEGOS, REGIONES, ACTIVIDADES, TIPOS_APORTE, LIMITES, HOUR, DAY,
  HttpError, json, corsHeaders, exigirOrigen, leerJson, leerCookie, cookie, hmac, tokenAleatorio,
  limpiarTexto, motivoRechazo, hoyMadrid, rutaSegura, PREDICCION, lunesMadrid, sumarDias,
  CABECERAS_SEGURIDAD, redVotante, leerTexto, preguntasValidas,
} from "./lib.js";
import * as discord from "./discord.js";

const SESSION_COOKIE = "__Host-nx_s";
const STATE_COOKIE = "__Host-nx_state";
const LOCAL = new Set(["localhost", "127.0.0.1"]);

// Rutas conocidas y sus métodos: un método no admitido en una ruta que existe da 405 (no 404).
const METODOS = {
  "/": "GET", "/auth/login": "GET", "/auth/callback": "GET", "/auth/logout": "POST", "/me": "GET, DELETE",
  "/grupos": "GET, POST", "/aportes": "GET, POST", "/pregunta": "GET, POST", "/prediccion": "GET, POST",
  "/discord": "GET", "/catalogo": "GET", "/discord/interacciones": "POST",
};

export default {
  async fetch(req, env, ctx) {
    return handle(req, env, ctx);
  },
  async scheduled(event, env, ctx) {
    ctx.waitUntil(tareasPeriodicas(env));
  },
};

export async function handle(req, env, ctx, deps = {}) {
  const fetcher = deps.fetch || ((...a) => fetch(...a));  // fetch suelto (sin «this») falla en Workers
  const now = deps.now ? deps.now() : Date.now();
  const url = new URL(req.url);
  if (url.protocol === "http:" && !LOCAL.has(url.hostname)) {   // nunca en claro: a HTTPS con la misma ruta
    url.protocol = "https:";
    return new Response(null, { status: 308, headers: { location: url.toString(), ...CABECERAS_SEGURIDAD } });
  }
  const cors = { ...CABECERAS_SEGURIDAD, ...corsHeaders(env, req) };
  const conCabeceras = (r) => {
    const out = new Response(r.body, r);  // las respuestas de fetch/caché son inmutables
    for (const [k, v] of Object.entries(cors)) out.headers.set(k, v);
    return out;
  };
  try {
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors });
    return conCabeceras(await route(req, env, ctx, url, { fetcher, now, ctx }));
  } catch (e) {
    const status = e instanceof HttpError ? e.status : 500;
    if (status === 500) console.error("error_interno", { ruta: url.pathname.slice(0, 40), tipo: e?.name || "Error" });
    return json({ error: status === 500 ? "Error interno. Inténtalo más tarde." : e.message }, status, cors);
  }
}

async function route(req, env, ctx, url, d) {
  const p = url.pathname.replace(/\/+$/, "") || "/";
  const m = req.method;
  if (p === "/" && m === "GET") return json({ ok: true, servicio: "NEXORIDA VI · comunidad" });
  const conCuenta = p.startsWith("/auth/") || p === "/me" || p === "/grupos" || p.startsWith("/grupos/") || p === "/aportes";
  if (conCuenta && env.LOGIN_ACTIVO !== "1") throw new HttpError(503, "Esta parte de la comunidad todavía no está abierta.");
  await limitarFrecuencia(req, env, p, m);
  if (p === "/auth/login" && m === "GET") return login(env, url);
  if (p === "/auth/callback" && m === "GET") return callback(req, env, url, d);
  if (p === "/auth/logout" && m === "POST") return logout(req, env);
  if (p === "/me" && m === "GET") return me(req, env, d);
  if (p === "/me" && m === "DELETE") return borrarCuenta(req, env, d);
  if (p === "/grupos" && m === "GET") return listarGrupos(env, d);
  if (p === "/grupos" && m === "POST") return crearGrupo(req, env, d);
  if (p.startsWith("/grupos/") && m === "DELETE") return retirarGrupo(req, env, d, p.slice(8));
  if (p === "/aportes" && m === "GET") return listarAportes(env);
  if (p === "/aportes" && m === "POST") return crearAporte(req, env, d);
  if (p === "/pregunta" && m === "GET") return verPregunta(req, env, d);
  if (p === "/pregunta" && m === "POST") return votar(req, env, d);
  if (p === "/prediccion" && m === "GET") return verPrediccion(req, env, d);
  if (p === "/prediccion" && m === "POST") return votarPrediccion(req, env, d);
  if (p === "/discord" && m === "GET") return servidor(env, d);
  if (p === "/catalogo" && m === "GET") return json({ juegos: JUEGOS, regiones: REGIONES, actividades: ACTIVIDADES, tipos: TIPOS_APORTE, limites: LIMITES }, 200, { "cache-control": "public, max-age=3600" });
  if (p === "/discord/interacciones" && m === "POST") return interacciones(req, env, d);
  const permitidos = METODOS[p] || (p.startsWith("/grupos/") ? "DELETE" : null);
  if (permitidos) return json({ error: "Método no permitido." }, 405, { allow: permitidos + ", OPTIONS" });
  throw new HttpError(404, "No encontrado.");
}

// Límite por red de lecturas y votos (bindings gratuitos de Cloudflare; si no existen, no se aplica).
// La clave única de D1 sigue siendo la garantía de un voto por red: esto solo frena abusos y protege las cuotas.
async function limitarFrecuencia(req, env, p, m) {
  const lectura = m === "GET" && (p === "/pregunta" || p === "/prediccion" || p === "/discord");
  const voto = m === "POST" && (p === "/pregunta" || p === "/prediccion");
  const limitador = lectura ? env.LECTURAS_LIMIT : voto ? env.VOTOS_LIMIT : null;
  if (!limitador?.limit) return;
  const { success } = await limitador.limit({ key: `${p}:${redVotante(req.headers.get("cf-connecting-ip"))}` });
  if (!success) throw new HttpError(429, "Demasiadas peticiones seguidas. Espera un minuto.");
}

// ================================================================ sesión
async function sesion(req, env, d) {
  const tok = leerCookie(req, SESSION_COOKIE);
  if (!tok || !/^[0-9a-f]{64}$/.test(tok)) return null;
  const h = await hmac(env.SESSION_SECRET, "s:" + tok);
  const u = await env.DB.prepare(
    `SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ? AND s.expires_at > ?`,
  ).bind(h, d.now).first();
  return u || null;
}

async function exigirSesion(req, env, d) {
  const u = await sesion(req, env, d);
  if (!u) throw new HttpError(401, "Inicia sesión con Discord para participar.");
  if (u.banned) throw new HttpError(403, "Tu cuenta no puede publicar en la comunidad.");
  return u;
}

function login(env, url) {
  const state = tokenAleatorio(16);
  const next = rutaSegura(url.searchParams.get("next"));
  return new Response(null, {
    status: 302,
    headers: {
      location: discord.authorizeUrl(env, state),
      "set-cookie": cookie(STATE_COOKIE, `${state}|${next}`, 600),
      "cache-control": "no-store",
    },
  });
}

async function callback(req, env, url, d) {
  const saved = leerCookie(req, STATE_COOKIE) || "";
  const [state, next] = saved.split("|");
  const volver = (q) => new Response(null, {
    status: 302,
    headers: { location: `${env.SITE_ORIGIN}${rutaSegura(next)}${q}`, "set-cookie": cookie(STATE_COOKIE, "", 0), "cache-control": "no-store" },
  });
  if (url.searchParams.get("error")) return volver("?login=cancelado#participa");
  const code = url.searchParams.get("code");
  if (!state || state !== url.searchParams.get("state") || !code) return volver("?login=error#participa");
  const u = await discord.usuarioDesdeCodigo(env, code, d.fetcher);
  await env.DB.prepare(
    `INSERT INTO users (id, username, display_name, avatar, created_at, seen_at) VALUES (?, ?, ?, ?, ?, ?)
     ON CONFLICT(id) DO UPDATE SET username = excluded.username, display_name = excluded.display_name,
       avatar = excluded.avatar, seen_at = excluded.seen_at`,
  ).bind(u.id, u.username, u.display_name, u.avatar, d.now, d.now).run();
  const tok = tokenAleatorio(32);
  const h = await hmac(env.SESSION_SECRET, "s:" + tok);
  const maxAge = LIMITES.sesionDias * 86400;
  await env.DB.prepare(`INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)`)
    .bind(h, u.id, d.now, d.now + maxAge * 1000).run();
  const headers = new Headers({ location: `${env.SITE_ORIGIN}${rutaSegura(next)}?login=ok#participa`, "cache-control": "no-store" });
  headers.append("set-cookie", cookie(STATE_COOKIE, "", 0));
  headers.append("set-cookie", cookie(SESSION_COOKIE, tok, maxAge));
  return new Response(null, { status: 302, headers });
}

async function logout(req, env) {
  exigirOrigen(env, req);
  const tok = leerCookie(req, SESSION_COOKIE);
  if (tok && /^[0-9a-f]{64}$/.test(tok)) {
    await env.DB.prepare(`DELETE FROM sessions WHERE token_hash = ?`).bind(await hmac(env.SESSION_SECRET, "s:" + tok)).run();
  }
  return json({ ok: true }, 200, { "set-cookie": cookie(SESSION_COOKIE, "", 0) });
}

function usuarioPublico(u) {
  return {
    nombre: u.display_name || u.username,
    usuario: u.username,
    avatar: u.avatar ? `https://cdn.discordapp.com/avatars/${u.id}/${u.avatar}.png?size=64` : null,
  };
}

async function me(req, env, d) {
  const u = await sesion(req, env, d);
  if (!u) return json({ usuario: null });
  const grupos = await env.DB.prepare(
    `SELECT * FROM grupos WHERE user_id = ? AND estado IN ('pendiente', 'aprobado') AND expires_at > ? ORDER BY created_at DESC`,
  ).bind(u.id, d.now).all();
  const aportes = await env.DB.prepare(
    `SELECT id, tipo, texto, estado, created_at FROM aportes WHERE user_id = ? ORDER BY created_at DESC LIMIT 10`,
  ).bind(u.id).all();
  return json({
    usuario: { ...usuarioPublico(u), bloqueado: !!u.banned },
    grupos: grupos.results.map((g) => grupoPublico(g, u)),
    aportes: aportes.results,
  });
}

/** Derecho de supresión: borra la cuenta, sus anuncios, aportes, votos identificados y sesiones. */
async function borrarCuenta(req, env, d) {
  exigirOrigen(env, req);
  const u = await sesion(req, env, d);
  if (!u) throw new HttpError(401, "No has iniciado sesión.");
  await env.DB.batch([
    env.DB.prepare(`DELETE FROM sessions WHERE user_id = ?`).bind(u.id),
    env.DB.prepare(`DELETE FROM grupos WHERE user_id = ?`).bind(u.id),
    env.DB.prepare(`DELETE FROM aportes WHERE user_id = ?`).bind(u.id),
    env.DB.prepare(`DELETE FROM votos WHERE clave = ?`).bind("u:" + u.id),
    env.DB.prepare(`DELETE FROM users WHERE id = ?`).bind(u.id),
  ]);
  return json({ ok: true }, 200, { "set-cookie": cookie(SESSION_COOKIE, "", 0) });
}

// ================================================================ busco grupo
function grupoPublico(g, autor) {
  return {
    id: g.id,
    juego: g.juego, juego_es: JUEGOS[g.juego] || g.juego,
    region: g.region, region_es: REGIONES[g.region] || g.region,
    actividad: g.actividad, actividad_es: ACTIVIDADES[g.actividad] || g.actividad,
    cuando: g.cuando, plazas: g.plazas, nota: g.nota, estado: g.estado,
    creado: g.created_at, caduca: g.expires_at,
    autor: autor ? usuarioPublico(autor) : null,
  };
}

async function listarGrupos(env, d) {
  const rows = await env.DB.prepare(
    `SELECT g.*, u.username, u.display_name, u.avatar, u.id AS uid FROM grupos g JOIN users u ON u.id = g.user_id
     WHERE g.estado = 'aprobado' AND g.expires_at > ? AND u.banned = 0
     ORDER BY COALESCE(g.cuando, g.created_at) ASC LIMIT 60`,
  ).bind(d.now).all();
  const grupos = rows.results.map((r) => grupoPublico(r, { id: r.uid, username: r.username, display_name: r.display_name, avatar: r.avatar }));
  return json({ grupos, actualizado: d.now }, 200, { "cache-control": "public, max-age=30" });
}

export function validarGrupo(body, now) {
  const juego = String(body.juego || "");
  const region = String(body.region || "");
  const actividad = String(body.actividad || "");
  if (!Object.hasOwn(JUEGOS, juego)) throw new HttpError(400, "Elige un juego de la lista.");
  if (!Object.hasOwn(REGIONES, region)) throw new HttpError(400, "Elige tu país o región.");
  if (!Object.hasOwn(ACTIVIDADES, actividad)) throw new HttpError(400, "Elige qué quieres hacer.");
  const plazas = Number(body.plazas);
  if (!Number.isInteger(plazas) || plazas < 1 || plazas > LIMITES.plazasMax) throw new HttpError(400, `Las plazas van de 1 a ${LIMITES.plazasMax}.`);
  let cuando = null;
  let expires;
  if (body.cuando === "ahora" || body.cuando == null || body.cuando === "") {
    expires = now + LIMITES.horasAhora * HOUR;
  } else {
    cuando = Date.parse(String(body.cuando));
    if (!Number.isFinite(cuando)) throw new HttpError(400, "La fecha y hora no son válidas.");
    if (cuando < now - 15 * 60_000) throw new HttpError(400, "La fecha ya ha pasado.");
    if (cuando > now + LIMITES.diasAntelacion * DAY) throw new HttpError(400, `Como mucho con ${LIMITES.diasAntelacion} días de antelación.`);
    expires = cuando + LIMITES.horasTrasInicio * HOUR;
  }
  const nota = limpiarTexto(body.nota).slice(0, LIMITES.notaMax + 1);
  if (nota.length > LIMITES.notaMax) throw new HttpError(400, `La nota admite ${LIMITES.notaMax} caracteres.`);
  if (nota) {
    const motivo = motivoRechazo(nota);
    if (motivo) throw new HttpError(400, motivo);
  }
  if (body.acepto !== true) throw new HttpError(400, "Tienes que aceptar que se muestre tu nombre de Discord en el anuncio.");
  return { juego, region, actividad, plazas, cuando, expires, nota };
}

async function crearGrupo(req, env, d) {
  exigirOrigen(env, req);
  const u = await exigirSesion(req, env, d);
  const g = validarGrupo(await leerJson(req), d.now);
  const cuenta = await env.DB.prepare(
    `SELECT
       SUM(CASE WHEN estado IN ('pendiente','aprobado') AND expires_at > ? THEN 1 ELSE 0 END) AS activos,
       SUM(CASE WHEN created_at > ? THEN 1 ELSE 0 END) AS hoy
     FROM grupos WHERE user_id = ?`,
  ).bind(d.now, d.now - DAY, u.id).first();
  if ((cuenta?.activos || 0) >= LIMITES.gruposActivosPorUsuario) throw new HttpError(429, `Ya tienes ${LIMITES.gruposActivosPorUsuario} anuncios activos. Retira uno antes de publicar otro.`);
  if ((cuenta?.hoy || 0) >= LIMITES.gruposPorDia) throw new HttpError(429, "Has publicado muchos anuncios hoy. Vuelve mañana.");
  const res = await env.DB.prepare(
    `INSERT INTO grupos (user_id, juego, region, actividad, cuando, plazas, nota, estado, created_at, expires_at)
     VALUES (?, ?, ?, ?, ?, ?, ?, 'pendiente', ?, ?) RETURNING *`,
  ).bind(u.id, g.juego, g.region, g.actividad, g.cuando, g.plazas, g.nota, d.now, g.expires).first();
  await avisarModeracion(env, d, "grupo", res, u);
  return json({ ok: true, grupo: grupoPublico(res, u), mensaje: "Recibido. Lo revisamos y aparecerá en el tablón en cuanto se apruebe." }, 201);
}

async function retirarGrupo(req, env, d, idTxt) {
  exigirOrigen(env, req);
  const u = await exigirSesion(req, env, d);
  const id = Number(idTxt);
  if (!Number.isInteger(id)) throw new HttpError(400, "Anuncio no válido.");
  const r = await env.DB.prepare(`UPDATE grupos SET estado = 'retirado' WHERE id = ? AND user_id = ? AND estado IN ('pendiente','aprobado')`)
    .bind(id, u.id).run();
  if (!r.meta.changes) throw new HttpError(404, "No encontramos ese anuncio.");
  return json({ ok: true });
}

// ================================================================ aportes
async function listarAportes(env) {
  const rows = await env.DB.prepare(
    `SELECT a.id, a.tipo, a.texto, a.moderado_at, u.id AS uid, u.username, u.display_name, u.avatar
     FROM aportes a JOIN users u ON u.id = a.user_id
     WHERE a.estado = 'aprobado' AND u.banned = 0 ORDER BY a.moderado_at DESC LIMIT 30`,
  ).all();
  const aportes = rows.results.map((r) => ({
    id: r.id, tipo: r.tipo, tipo_es: TIPOS_APORTE[r.tipo] || r.tipo, texto: r.texto, fecha: r.moderado_at,
    autor: usuarioPublico({ id: r.uid, username: r.username, display_name: r.display_name, avatar: r.avatar }),
  }));
  return json({ aportes }, 200, { "cache-control": "public, max-age=60" });
}

export function validarAporte(body) {
  const tipo = String(body.tipo || "");
  if (!Object.hasOwn(TIPOS_APORTE, tipo)) throw new HttpError(400, "Elige si es una pregunta, un aviso o una idea.");
  const texto = limpiarTexto(body.texto).slice(0, LIMITES.aporteMax + 1);
  if (texto.length < LIMITES.aporteMin) throw new HttpError(400, `Escribe al menos ${LIMITES.aporteMin} caracteres.`);
  if (texto.length > LIMITES.aporteMax) throw new HttpError(400, `Máximo ${LIMITES.aporteMax} caracteres.`);
  const motivo = motivoRechazo(texto);
  if (motivo) throw new HttpError(400, motivo);
  return { tipo, texto };
}

async function crearAporte(req, env, d) {
  exigirOrigen(env, req);
  const u = await exigirSesion(req, env, d);
  const a = validarAporte(await leerJson(req));
  const c = await env.DB.prepare(`SELECT COUNT(*) AS n FROM aportes WHERE user_id = ? AND created_at > ?`).bind(u.id, d.now - DAY).first();
  if ((c?.n || 0) >= LIMITES.aportesPorDia) throw new HttpError(429, "Has enviado muchos aportes hoy. Vuelve mañana.");
  const res = await env.DB.prepare(
    `INSERT INTO aportes (user_id, tipo, texto, estado, created_at) VALUES (?, ?, ?, 'pendiente', ?) RETURNING *`,
  ).bind(u.id, a.tipo, a.texto, d.now).first();
  await avisarModeracion(env, d, "aporte", res, u);
  return json({ ok: true, mensaje: "¡Gracias! Lo revisamos y, si se aprueba, saldrá en la web." }, 201);
}

// ================================================================ moderación en Discord
const fmtFecha = (ms) => (ms ? `<t:${Math.floor(ms / 1000)}:F>` : "Ahora");

function embedModeracion(tipo, item, u) {
  const autor = `${u.display_name || u.username} (@${u.username}) · <@${u.id}>`;
  if (tipo === "grupo") {
    return {
      title: "🎮 Nuevo anuncio en «Busco grupo»",
      color: 0xf5a524,
      fields: [
        { name: "Autor", value: autor },
        { name: "Juego", value: JUEGOS[item.juego] || item.juego, inline: true },
        { name: "Región", value: REGIONES[item.region] || item.region, inline: true },
        { name: "Actividad", value: ACTIVIDADES[item.actividad] || item.actividad, inline: true },
        { name: "Cuándo", value: fmtFecha(item.cuando), inline: true },
        { name: "Plazas", value: String(item.plazas), inline: true },
        { name: "Nota", value: item.nota || "—" },
      ],
      footer: { text: `grupo #${item.id}` },
    };
  }
  return {
    title: `💬 Nuevo aporte: ${TIPOS_APORTE[item.tipo] || item.tipo}`,
    color: 0x8b5cf6,
    description: item.texto,
    fields: [{ name: "Autor", value: autor }],
    footer: { text: `aporte #${item.id}` },
  };
}

async function avisarModeracion(env, d, tipo, item, u) {
  if (!env.DISCORD_MOD_CHANNEL_ID) return;
  const msg = await discord.bot(env, "POST", `/channels/${env.DISCORD_MOD_CHANNEL_ID}/messages`, {
    embeds: [embedModeracion(tipo, item, u)],
    components: discord.botonesModeracion(tipo, item.id, u.id),
    allowed_mentions: { parse: [] },
  }, d.fetcher);
  if (msg?.id) {
    const tabla = tipo === "grupo" ? "grupos" : "aportes";
    await env.DB.prepare(`UPDATE ${tabla} SET mod_message_id = ? WHERE id = ?`).bind(msg.id, item.id).run();
  }
}

async function publicarGrupoEnDiscord(env, d, g, u) {
  if (!env.DISCORD_GROUPS_CHANNEL_ID) return;
  const cuando = g.cuando ? `<t:${Math.floor(g.cuando / 1000)}:F>` : "ahora mismo";
  const linea = `🎮 **${u.display_name || u.username}** busca gente para **${ACTIVIDADES[g.actividad]}** en ${JUEGOS[g.juego]}` +
    ` · ${REGIONES[g.region]} · ${cuando} · ${g.plazas} ${g.plazas === 1 ? "plaza" : "plazas"}` +
    (g.nota ? `\n> ${g.nota}` : "") + `\nEscríbele a <@${u.id}> · Todos los grupos: ${env.SITE_ORIGIN}/comunidad/#grupos`;
  await discord.bot(env, "POST", `/channels/${env.DISCORD_GROUPS_CHANNEL_ID}/messages`, {
    content: linea, allowed_mentions: { parse: [] },
  }, d.fetcher);
}

function mensajeActualizado(interaction, color, pie) {
  const embeds = (interaction.message?.embeds || []).map((e, i) => (i === 0 ? { ...e, color, footer: { text: `${e.footer?.text || ""} · ${pie}` } } : e));
  return json({ type: 7, data: { embeds, components: [], allowed_mentions: { parse: [] } } });
}

const efimero = (texto) => json({ type: 4, data: { content: texto, flags: 64 } });

async function interacciones(req, env, d) {
  const body = await leerTexto(req, 65536);
  const ts = req.headers.get("x-signature-timestamp");
  const ok = await discord.firmaValida(env.DISCORD_PUBLIC_KEY, req.headers.get("x-signature-ed25519"), ts, body);
  if (!ok) return new Response("firma no válida", { status: 401 });
  // Una interacción firmada solo vale unos minutos: si alguien la captura, no puede repetirla después.
  if (!/^\d{1,12}$/.test(ts) || Math.abs(d.now / 1000 - Number(ts)) > 300) return new Response("firma caducada", { status: 401 });
  let it;
  try { it = JSON.parse(body); } catch { throw new HttpError(400, "JSON no válido."); }
  if (!it || typeof it !== "object" || Array.isArray(it)) throw new HttpError(400, "JSON no válido.");
  const mensaje = String(it.message?.id || "");
  if (it.type === 1) return json({ type: 1 });
  if (it.type !== 3) return efimero("Acción no admitida.");
  // Los botones solo valen en nuestro servidor y en el canal de moderación.
  if (env.DISCORD_GUILD_ID && it.guild_id !== env.DISCORD_GUILD_ID) return efimero("Acción no admitida en este servidor.");
  if (env.DISCORD_MOD_CHANNEL_ID && (it.channel_id || it.channel?.id) !== env.DISCORD_MOD_CHANNEL_ID) return efimero("Estos botones solo funcionan en el canal de moderación.");
  if (!discord.puedeModerar(it)) return efimero("Solo los moderadores pueden usar estos botones.");
  const moderador = it.member?.user?.username || "moderador";
  const partes = String(it.data?.custom_id || "").split(":");
  if (partes[0] !== "mod") return efimero("Botón desconocido.");

  if (partes[1] === "usuario" && partes[2] === "bloquear") {
    const uid = partes[3];
    if (!/^\d{5,25}$/.test(uid)) return efimero("Usuario no válido.");
    const tablaB = { grupo: "grupos", aporte: "aportes" }[partes[4]];
    const idB = Number(partes[5]);
    if (!tablaB || !Number.isSafeInteger(idB) || idB <= 0) return efimero("Botón no válido.");
    const item = await env.DB.prepare(`SELECT user_id FROM ${tablaB} WHERE id = ? AND mod_message_id = ?`).bind(idB, mensaje).first();
    if (!item || String(item.user_id) !== uid) return efimero("Este botón no corresponde a este aviso.");
    await env.DB.batch([
      env.DB.prepare(`UPDATE users SET banned = 1 WHERE id = ?`).bind(uid),
      env.DB.prepare(`UPDATE grupos SET estado = 'rechazado', moderado_por = ? WHERE user_id = ? AND estado IN ('pendiente','aprobado')`).bind(moderador, uid),
      env.DB.prepare(`UPDATE aportes SET estado = 'rechazado', moderado_por = ?, moderado_at = ? WHERE user_id = ? AND estado IN ('pendiente','aprobado')`).bind(moderador, d.now, uid),
      env.DB.prepare(`DELETE FROM sessions WHERE user_id = ?`).bind(uid),
    ]);
    return mensajeActualizado(it, 0x6b7280, `⛔ Usuario bloqueado por ${moderador}`);
  }

  const [, tipo, accion, idTxt] = partes;
  const id = Number(idTxt);
  if (!["grupo", "aporte"].includes(tipo) || !["aprobar", "rechazar"].includes(accion) || !Number.isSafeInteger(id) || id <= 0) return efimero("Botón no válido.");
  const tabla = tipo === "grupo" ? "grupos" : "aportes";
  const estado = accion === "aprobar" ? "aprobado" : "rechazado";
  const extra = tipo === "aporte" ? ", moderado_at = ?" : "";
  // Solo se modera desde el mensaje de moderación de ese mismo contenido.
  const binds = tipo === "aporte" ? [estado, moderador, d.now, id, mensaje] : [estado, moderador, id, mensaje];
  const r = await env.DB.prepare(`UPDATE ${tabla} SET estado = ?, moderado_por = ?${extra} WHERE id = ? AND mod_message_id = ? AND estado = 'pendiente'`).bind(...binds).run();
  if (!r.meta.changes) return mensajeActualizado(it, 0x6b7280, "Ya estaba moderado o se retiró");
  if (tipo === "grupo" && estado === "aprobado") {
    const g = await env.DB.prepare(`SELECT g.*, u.username, u.display_name FROM grupos g JOIN users u ON u.id = g.user_id WHERE g.id = ?`).bind(id).first();
    if (g && g.expires_at > d.now) await publicarGrupoEnDiscord(env, d, g, { id: g.user_id, username: g.username, display_name: g.display_name });
  }
  return mensajeActualizado(it, estado === "aprobado" ? 0x22c55e : 0xef4444, `${estado === "aprobado" ? "✅ Aprobado" : "❌ Rechazado"} por ${moderador}`);
}

// ================================================================ pregunta del día
async function preguntas(env, d) {
  if (env.PREGUNTAS) return env.PREGUNTAS;  // pruebas
  const fuera = new HttpError(503, "La pregunta del día no está disponible ahora.");
  let r;
  try {
    r = await d.fetcher(env.PREGUNTAS_URL, {
      cf: { cacheTtl: 300, cacheEverything: true }, redirect: "manual",   // una redirección cuenta como fallo (no es 200)
      signal: typeof AbortSignal !== "undefined" && AbortSignal.timeout ? AbortSignal.timeout(5000) : undefined,
    });
  } catch { throw fuera; }
  if (!r.ok) throw fuera;
  let data;
  try { data = JSON.parse(await leerTexto(r, 65536)); } catch { throw fuera; }
  return preguntasValidas(data?.preguntas);
}

async function totalesDe(env, id) {
  const rows = await env.DB.prepare(`SELECT opcion, n FROM totales WHERE pregunta_id = ?`).bind(id).all();
  return rows.results;
}

function conTotales(p, filas) {
  const t = p.opciones.map(() => 0);
  for (const f of filas) if (f.opcion >= 0 && f.opcion < t.length) t[f.opcion] = f.n;
  return { id: p.fecha, fecha: p.fecha, texto: p.texto, opciones: p.opciones, totales: t, votos: t.reduce((a, b) => a + b, 0) };
}

async function claveVoto(req, env, d, id) {
  const u = env.LOGIN_ACTIVO === "1" ? await sesion(req, env, d) : null;
  if (u && !u.banned) return "u:" + u.id;
  return "ip:" + (await hmac(env.SESSION_SECRET, `v:${id}:${redVotante(req.headers.get("cf-connecting-ip"))}`));
}

async function verPregunta(req, env, d) {
  const lista = await preguntas(env, d);
  const hoy = hoyMadrid(d.now);
  const pasadas = lista.filter((p) => p.fecha <= hoy).sort((a, b) => (a.fecha < b.fecha ? 1 : -1));
  const actual = pasadas[0]?.fecha === hoy ? pasadas[0] : null;
  const anterior = actual ? pasadas[1] : pasadas[0];
  let votada = null;
  if (actual) {
    const clave = await claveVoto(req, env, d, actual.fecha);
    const v = await env.DB.prepare(`SELECT opcion FROM votos WHERE pregunta_id = ? AND clave = ?`).bind(actual.fecha, clave).first();
    votada = v ? (clave.startsWith("u:") ? v.opcion : true) : null;
  }
  return json({
    hoy: actual ? { ...conTotales(actual, await totalesDe(env, actual.fecha)), votada } : null,
    anterior: anterior ? conTotales(anterior, await totalesDe(env, anterior.fecha)) : null,
  });
}

async function votar(req, env, d) {
  exigirOrigen(env, req);
  const body = await leerJson(req, 512);
  const lista = await preguntas(env, d);
  const hoy = hoyMadrid(d.now);
  const p = lista.find((x) => x.fecha === hoy);
  if (!p || body.id !== hoy) throw new HttpError(409, "Esta pregunta ya se ha cerrado. Recarga para ver la de hoy.");
  const opcion = body.opcion;
  if (!Number.isInteger(opcion) || opcion < 0 || opcion >= p.opciones.length) throw new HttpError(400, "Opción no válida.");
  const clave = await claveVoto(req, env, d, hoy);
  const [ins] = await env.DB.batch([
    env.DB.prepare(`INSERT INTO votos (pregunta_id, clave, opcion, created_at) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING`).bind(hoy, clave, opcion, d.now),
    env.DB.prepare(`INSERT INTO totales (pregunta_id, opcion, n) SELECT ?, ?, 1 WHERE changes() = 1
                    ON CONFLICT(pregunta_id, opcion) DO UPDATE SET n = n + 1`).bind(hoy, opcion),
  ]);
  const nuevo = !!ins.meta.changes;
  const v = await env.DB.prepare(`SELECT opcion FROM votos WHERE pregunta_id = ? AND clave = ?`).bind(hoy, clave).first();
  const votada = nuevo ? opcion : clave.startsWith("u:") && v ? v.opcion : true;
  return json({ ok: true, nuevo, pregunta: { ...conTotales(p, await totalesDe(env, hoy)), votada } });
}

// ================================================================ predicción del radar del PC
// Misma privacidad que la pregunta del día: sin cuenta ni cookies, huella HMAC de la IP propia de cada ronda
// (se borra a los 8 días con la limpieza periódica) y solo se guardan los totales por ronda.
const PRED = "pred:";

// Siempre por IP (nunca por cuenta de Discord, aunque haya sesión): el voto no se asocia a ninguna persona.
async function clavePrediccion(req, env, id) {
  return "ip:" + (await hmac(env.SESSION_SECRET, `v:${id}:${redVotante(req.headers.get("cf-connecting-ip"))}`));
}

function totalesArray(filas) {
  const t = PREDICCION.opciones.map(() => 0);
  for (const f of filas) if (f.opcion >= 0 && f.opcion < t.length) t[f.opcion] = f.n;
  return t;
}

async function historialPrediccion(env, actual) {
  const { results } = await env.DB.prepare(
    `SELECT pregunta_id, opcion, n FROM totales WHERE pregunta_id LIKE 'pred:%' AND pregunta_id < ? ORDER BY pregunta_id DESC LIMIT 96`,
  ).bind(PRED + actual).all();
  const rondas = new Map();
  for (const r of results) {
    const id = r.pregunta_id.slice(PRED.length);
    if (!rondas.has(id)) rondas.set(id, []);
    rondas.get(id).push(r);
  }
  return [...rondas.entries()].slice(0, 8).map(([ronda, filas]) => {
    const totales = totalesArray(filas);
    return { ronda, totales, votos: totales.reduce((a, b) => a + b, 0) };
  });
}

async function verPrediccion(req, env, d) {
  const hoy = hoyMadrid(d.now);
  const ronda = lunesMadrid(d.now);
  const activa = env.PREDICCION_ACTIVA !== "0";
  const totales = totalesArray(await totalesDe(env, PRED + ronda));
  let votada = null;
  if (activa) {
    const v = await env.DB.prepare(`SELECT opcion FROM votos WHERE pregunta_id = ? AND clave = ?`)
      .bind(PRED + ronda, await clavePrediccion(req, env, PRED + ronda)).first();
    votada = v ? true : null;   // voto por red: no se dice qué se eligió
  }
  return json({
    activa, texto: PREDICCION.texto, ronda, hasta: sumarDias(ronda, 6),
    opciones: PREDICCION.opciones.map((o, i) => ({ i, texto: o.texto, abierta: !o.hasta || hoy <= o.hasta })),
    totales, votos: totales.reduce((a, b) => a + b, 0), votada,
    historial: await historialPrediccion(env, ronda),
  });
}

async function votarPrediccion(req, env, d) {
  exigirOrigen(env, req);
  const body = await leerJson(req, 256);
  if (env.PREDICCION_ACTIVA === "0") throw new HttpError(409, "La votación está cerrada.");
  const hoy = hoyMadrid(d.now);
  const ronda = lunesMadrid(d.now);
  if (body.ronda !== ronda) throw new HttpError(409, "Ha empezado una ronda nueva. Recarga la página para votar.");
  const opcion = body.opcion;
  const o = Number.isInteger(opcion) ? PREDICCION.opciones[opcion] : undefined;
  if (!o || (o.hasta && hoy > o.hasta)) throw new HttpError(400, "Opción no válida.");
  const id = PRED + ronda;
  const clave = await clavePrediccion(req, env, id);
  const [ins] = await env.DB.batch([
    env.DB.prepare(`INSERT INTO votos (pregunta_id, clave, opcion, created_at) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING`).bind(id, clave, opcion, d.now),
    env.DB.prepare(`INSERT INTO totales (pregunta_id, opcion, n) SELECT ?, ?, 1 WHERE changes() = 1
                    ON CONFLICT(pregunta_id, opcion) DO UPDATE SET n = n + 1`).bind(id, opcion),
  ]);
  return json({ ok: true, nuevo: !!ins.meta.changes });
}

// ================================================================ servidor de Discord
// Se guarda 5 minutos en la caché de Cloudflare: así las visitas no llaman a Discord con el bot cada vez
// (Discord limita las peticiones y podría bloquear el bot).
async function servidor(env, d) {
  const cache = typeof caches !== "undefined" ? caches.default : null;
  const clave = new Request(`${env.API_ORIGIN || "https://api.nexorida.es"}/discord`);
  if (cache) {
    const hit = await cache.match(clave);
    if (hit) return hit;
  }
  const s = await discord.estadisticas(env, d.fetcher);
  const r = json({ discord: s }, 200, { "cache-control": "public, max-age=300" });
  if (cache && s) d.ctx?.waitUntil?.(cache.put(clave, r.clone()));
  return r;
}

// ================================================================ tareas cada 10 minutos
export async function tareasPeriodicas(env, now = Date.now(), fetcher = fetch) {
  await env.DB.batch([
    env.DB.prepare(`DELETE FROM sessions WHERE expires_at < ?`).bind(now),
    env.DB.prepare(`DELETE FROM grupos WHERE expires_at < ?`).bind(now - 7 * DAY),
    env.DB.prepare(`DELETE FROM aportes WHERE estado = 'rechazado' AND created_at < ?`).bind(now - 30 * DAY),
    env.DB.prepare(`DELETE FROM votos WHERE created_at < ?`).bind(now - 8 * DAY),
  ]);
  // Fuerza la actualización de la web: el cron de GitHub se retrasa hasta 60-90 min.
  if (env.GITHUB_TOKEN && env.GITHUB_REPO) {
    const r = await fetcher(`https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/${env.GITHUB_WORKFLOW || "deploy.yml"}/dispatches`, {
      method: "POST",
      headers: {
        authorization: `Bearer ${env.GITHUB_TOKEN}`,
        accept: "application/vnd.github+json",
        "user-agent": "nexorida-api",
        "content-type": "application/json",
      },
      body: JSON.stringify({ ref: "main" }),
    });
    if (!r.ok) console.warn("github_dispatch_failed", { status: r.status });
  }
}
