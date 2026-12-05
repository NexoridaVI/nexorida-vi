import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { crearD1 } from "./d1.js";
import { handle, tareasPeriodicas } from "../src/index.js";
import { hex, hoyMadrid, motivoRechazo } from "../src/lib.js";

const SCHEMA = fileURLToPath(new URL("../schema.sql", import.meta.url));
const SITE = "https://nexorida.es";
const API = "https://api.nexorida.es";
const NOW = Date.parse("2026-12-05T18:00:00Z");
const HOY = hoyMadrid(NOW);

let env, llamadas, keys;

function fakeFetch(url, init = {}) {
  llamadas.push({ url: String(url), init });
  const u = String(url);
  const ok = (data, status = 200) => Promise.resolve(new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json" } }));
  if (u.endsWith("/oauth2/token")) return ok({ access_token: "tok" });
  if (u.endsWith("/users/@me")) return ok({ id: "111111111111111111", username: "jugador", global_name: "Jugador Uno", avatar: "a".repeat(32) });
  if (u.includes("/channels/") && u.endsWith("/messages")) return ok({ id: "999" });
  if (u.includes("/guilds/")) return ok({ approximate_member_count: 120, approximate_presence_count: 34 });
  if (u.includes("api.github.com")) return Promise.resolve(new Response(null, { status: 204 }));
  return ok({}, 404);
}

const deps = () => ({ fetch: fakeFetch, now: () => NOW });

function req(method, path, { body, cookie, origin = SITE, ip = "1.2.3.4", headers = {} } = {}) {
  const h = new Headers({ "cf-connecting-ip": ip, ...headers });
  if (origin) h.set("origin", origin);
  if (cookie) h.set("cookie", cookie);
  if (body !== undefined && typeof body !== "string") h.set("content-type", "application/json");
  return new Request(API + path, { method, headers: h, body: body === undefined ? undefined : typeof body === "string" ? body : JSON.stringify(body) });
}

const call = (r) => handle(r, env, {}, deps());

async function iniciarSesion() {
  const l = await call(req("GET", "/auth/login?next=/comunidad/", { origin: null }));
  assert.equal(l.status, 302);
  const stateCookie = l.headers.get("set-cookie").split(";")[0];
  const state = decodeURIComponent(stateCookie.split("=")[1]).split("|")[0];
  assert.match(l.headers.get("location"), /discord\.com\/oauth2\/authorize.*scope=identify/);
  const c = await call(req("GET", `/auth/callback?code=abc&state=${state}`, { origin: null, cookie: stateCookie }));
  assert.equal(c.status, 302);
  assert.equal(c.headers.get("location"), `${SITE}/comunidad/?login=ok#participa`);
  const sesion = c.headers.getSetCookie().find((x) => x.startsWith("__Host-nx_s="));
  assert.match(sesion, /HttpOnly; Secure; SameSite=Lax/);
  return sesion.split(";")[0];
}

async function firmar(body) {
  const ts = String(Math.floor(NOW / 1000));
  const sig = await crypto.subtle.sign("Ed25519", keys.privateKey, new TextEncoder().encode(ts + body));
  return { "x-signature-ed25519": hex(sig), "x-signature-timestamp": ts, "content-type": "application/json" };
}

async function boton(customId, permisos = String(1n << 13n)) {
  const body = JSON.stringify({
    type: 3, guild_id: "555", channel_id: "777", data: { custom_id: customId },
    member: { permissions: permisos, user: { username: "moder" } },
    message: { id: "999", embeds: [{ title: "x", footer: { text: "grupo #1" } }] },
  });
  return call(req("POST", "/discord/interacciones", { body, origin: null, headers: await firmar(body) }));
}

const grupoValido = { juego: "gtao-pc", region: "es", actividad: "golpes", plazas: 3, cuando: "ahora", nota: "Busco gente para el golpe del Cayo", acepto: true };

beforeEach(async () => {
  llamadas = [];
  keys = await crypto.subtle.generateKey({ name: "Ed25519" }, true, ["sign", "verify"]);
  const pub = hex(await crypto.subtle.exportKey("raw", keys.publicKey));
  env = {
    DB: crearD1(SCHEMA), SITE_ORIGIN: SITE, API_ORIGIN: API, SESSION_SECRET: "secreto-de-pruebas",
    DISCORD_CLIENT_ID: "123", DISCORD_CLIENT_SECRET: "s", DISCORD_BOT_TOKEN: "b", DISCORD_PUBLIC_KEY: pub,
    DISCORD_GUILD_ID: "555", DISCORD_MOD_CHANNEL_ID: "777", DISCORD_GROUPS_CHANNEL_ID: "888",
    GITHUB_TOKEN: "gh", GITHUB_REPO: "NexoridaVI/nexorida-vi", LOGIN_ACTIVO: "1",
    PREGUNTAS: [
      { fecha: "2026-12-04", texto: "¿Ayer?", opciones: ["Sí", "No"] },
      { fecha: HOY, texto: "¿Comprarías GTA VI en PC el primer día?", opciones: ["Sí", "No", "Esperaré rebajas"] },
      { fecha: "2099-01-01", texto: "Futura", opciones: ["a", "b"] },
    ],
  };
});

test("login con Discord crea usuario y sesión; /me lo devuelve", async () => {
  const ck = await iniciarSesion();
  const r = await call(req("GET", "/me", { cookie: ck }));
  const d = await r.json();
  assert.equal(d.usuario.nombre, "Jugador Uno");
  assert.equal(d.usuario.usuario, "jugador");
  assert.equal(r.headers.get("access-control-allow-origin"), SITE);
  assert.equal(r.headers.get("access-control-allow-credentials"), "true");
});

test("callback rechaza un state que no coincide", async () => {
  const r = await call(req("GET", "/auth/callback?code=abc&state=otro", { origin: null, cookie: "__Host-nx_state=bueno%7C%2Fcomunidad%2F" }));
  assert.match(r.headers.get("location"), /login=error/);
});

test("publicar anuncio exige origen, sesión y aceptar mostrar el nombre", async () => {
  assert.equal((await call(req("POST", "/grupos", { body: grupoValido, origin: "https://malo.example" }))).status, 403);
  assert.equal((await call(req("POST", "/grupos", { body: grupoValido }))).status, 401);
  const ck = await iniciarSesion();
  assert.equal((await call(req("POST", "/grupos", { body: { ...grupoValido, acepto: false }, cookie: ck }))).status, 400);
  const r = await call(req("POST", "/grupos", { body: grupoValido, cookie: ck }));
  assert.equal(r.status, 201);
  const mod = llamadas.find((c) => c.url.endsWith("/channels/777/messages"));
  assert.ok(mod, "manda el anuncio al canal de moderación");
  const payload = JSON.parse(mod.init.body);
  assert.equal(payload.components[0].components[0].custom_id, "mod:grupo:aprobar:1");
  assert.deepEqual(payload.allowed_mentions, { parse: [] });
  // pendiente: no sale en el tablón público
  assert.equal((await (await call(req("GET", "/grupos"))).json()).grupos.length, 0);
});

test("el filtro bloquea enlaces, contactos y palabras prohibidas", async () => {
  assert.ok(motivoRechazo("mira discord.gg/abc"));
  assert.ok(motivoRechazo("escríbeme al 600 123 456"));
  assert.ok(motivoRechazo("pasadme la build del port"));
  assert.ok(motivoRechazo("tengo mod menu"));
  assert.equal(motivoRechazo("Busco gente tranquila para golpes por la noche"), null);
  const ck = await iniciarSesion();
  const r = await call(req("POST", "/grupos", { body: { ...grupoValido, nota: "entra en www.ejemplo.com" }, cookie: ck }));
  assert.equal(r.status, 400);
});

test("límite de anuncios activos por persona", async () => {
  const ck = await iniciarSesion();
  assert.equal((await call(req("POST", "/grupos", { body: grupoValido, cookie: ck }))).status, 201);
  assert.equal((await call(req("POST", "/grupos", { body: grupoValido, cookie: ck }))).status, 201);
  assert.equal((await call(req("POST", "/grupos", { body: grupoValido, cookie: ck }))).status, 429);
});

test("fechas fuera de rango se rechazan", async () => {
  const ck = await iniciarSesion();
  const lejos = new Date(NOW + 9 * 86400_000).toISOString();
  assert.equal((await call(req("POST", "/grupos", { body: { ...grupoValido, cuando: lejos }, cookie: ck }))).status, 400);
  const pasado = new Date(NOW - 3600_000).toISOString();
  assert.equal((await call(req("POST", "/grupos", { body: { ...grupoValido, cuando: pasado }, cookie: ck }))).status, 400);
});

test("moderar desde Discord: firma, permisos, aprobar y publicar", async () => {
  const ck = await iniciarSesion();
  await call(req("POST", "/grupos", { body: grupoValido, cookie: ck }));
  // firma incorrecta
  const malo = await call(req("POST", "/discord/interacciones", { body: '{"type":1}', origin: null, headers: { "x-signature-ed25519": "00".repeat(64), "x-signature-timestamp": "1", "content-type": "application/json" } }));
  assert.equal(malo.status, 401);
  // ping
  const pingBody = '{"type":1}';
  assert.deepEqual(await (await call(req("POST", "/discord/interacciones", { body: pingBody, origin: null, headers: await firmar(pingBody) }))).json(), { type: 1 });
  // sin permisos
  const sin = await (await boton("mod:grupo:aprobar:1", "0")).json();
  assert.equal(sin.type, 4);
  assert.equal(sin.data.flags, 64);
  // aprobar
  const ap = await (await boton("mod:grupo:aprobar:1")).json();
  assert.equal(ap.type, 7);
  assert.match(ap.data.embeds[0].footer.text, /Aprobado por moder/);
  assert.ok(llamadas.some((c) => c.url.endsWith("/channels/888/messages")), "se anuncia en el canal público");
  const lista = await (await call(req("GET", "/grupos"))).json();
  assert.equal(lista.grupos.length, 1);
  assert.equal(lista.grupos[0].autor.usuario, "jugador");
  assert.equal(lista.grupos[0].actividad_es, "Golpes");
  // segundo clic: ya moderado
  const otra = await (await boton("mod:grupo:aprobar:1")).json();
  assert.match(otra.data.embeds[0].footer.text, /Ya estaba moderado/);
});

test("bloquear usuario oculta su contenido y cierra su sesión", async () => {
  const ck = await iniciarSesion();
  await call(req("POST", "/grupos", { body: grupoValido, cookie: ck }));
  await boton("mod:grupo:aprobar:1");
  await boton("mod:usuario:bloquear:111111111111111111:grupo:1");
  assert.equal((await (await call(req("GET", "/grupos"))).json()).grupos.length, 0);
  assert.equal((await (await call(req("GET", "/me", { cookie: ck }))).json()).usuario, null);
});

test("aportes: validación, moderación y listado público", async () => {
  const ck = await iniciarSesion();
  assert.equal((await call(req("POST", "/aportes", { body: { tipo: "idea", texto: "corto" }, cookie: ck }))).status, 400);
  const r = await call(req("POST", "/aportes", { body: { tipo: "idea", texto: "Estaría bien hacer una quedada los viernes por la noche" }, cookie: ck }));
  assert.equal(r.status, 201);
  assert.equal((await (await call(req("GET", "/aportes"))).json()).aportes.length, 0);
  await boton("mod:aporte:aprobar:1");
  const a = (await (await call(req("GET", "/aportes"))).json()).aportes;
  assert.equal(a.length, 1);
  assert.equal(a[0].tipo_es, "Idea");
});

test("pregunta del día: un voto por IP o por cuenta, y resultado de la anterior", async () => {
  let d = await (await call(req("GET", "/pregunta"))).json();
  assert.equal(d.hoy.id, HOY);
  assert.equal(d.hoy.votada, null);
  assert.equal(d.anterior.fecha, "2026-12-04");
  const v1 = await (await call(req("POST", "/pregunta", { body: { id: HOY, opcion: 2 } }))).json();
  assert.equal(v1.nuevo, true);
  const v2 = await (await call(req("POST", "/pregunta", { body: { id: HOY, opcion: 0 } }))).json();
  assert.equal(v2.nuevo, false, "misma IP no vuelve a votar");
  await call(req("POST", "/pregunta", { body: { id: HOY, opcion: 0 }, ip: "5.6.7.8" }));
  d = await (await call(req("GET", "/pregunta"))).json();
  assert.deepEqual(d.hoy.totales, [1, 0, 1]);
  assert.equal(d.hoy.votada, true);   // voto por red: no se dice qué opción fue
  assert.equal((await call(req("POST", "/pregunta", { body: { id: "2026-12-04", opcion: 0 } }))).status, 409);
  assert.equal((await call(req("POST", "/pregunta", { body: { id: HOY, opcion: 9 }, ip: "9.9.9.9" }))).status, 400);
});

test("predicción del radar: rondas semanales, un voto por IP y tramos vencidos", async () => {
  let d = await (await call(req("GET", "/prediccion"))).json();
  assert.equal(d.activa, true);
  assert.equal(d.ronda, "2026-11-30");   // 5 dic 2026 es sábado: la ronda empezó el lunes 30 nov
  assert.equal(d.hasta, "2026-12-06");
  assert.equal(d.votada, null);
  assert.equal(d.opciones.length, 6);
  assert.ok(d.opciones.every((o) => o.abierta));
  assert.equal((await call(req("POST", "/prediccion", { body: { ronda: d.ronda, opcion: 1 } }))).status, 200);
  const otra = await (await call(req("POST", "/prediccion", { body: { ronda: d.ronda, opcion: 4 } }))).json();
  assert.equal(otra.nuevo, false);      // misma IP, misma ronda: no cuenta dos veces
  await call(req("POST", "/prediccion", { body: { ronda: d.ronda, opcion: 4 }, ip: "5.6.7.8" }));
  d = await (await call(req("GET", "/prediccion"))).json();
  assert.equal(d.votada, true);
  assert.equal(d.votos, 2);
  assert.deepEqual(d.totales, [0, 1, 0, 0, 1, 0]);
  assert.equal((await call(req("POST", "/prediccion", { body: { ronda: "2026-11-23", opcion: 1 }, ip: "7.7.7.7" }))).status, 409);
  assert.equal((await call(req("POST", "/prediccion", { body: { ronda: d.ronda, opcion: 6 }, ip: "7.7.7.7" }))).status, 400);
  assert.equal((await call(req("POST", "/prediccion", { body: { ronda: d.ronda, opcion: null }, ip: "7.7.7.7" }))).status, 400);
  assert.equal((await call(req("POST", "/prediccion", { body: { ronda: d.ronda, opcion: "1" }, ip: "7.7.7.7" }))).status, 400);
  // Con sesión de Discord el voto sigue yendo por IP: no se guarda el ID de la cuenta.
  const ck = await iniciarSesion();
  const conCuenta = await (await call(req("GET", "/prediccion", { cookie: ck }))).json();
  assert.equal(conCuenta.votada, true);
  const claves = env.DB.raw.prepare("SELECT clave FROM votos WHERE pregunta_id LIKE 'pred:%'").all().map((r) => r.clave);
  assert.ok(claves.length && claves.every((c) => c.startsWith("ip:")));
  assert.equal((await call(req("POST", "/prediccion", { body: { ronda: d.ronda, opcion: 1 }, origin: "https://otra.web" }))).status, 403);
  // La semana siguiente es otra ronda y la anterior pasa al historial.
  const semana = (r) => handle(r, env, {}, { fetch: fakeFetch, now: () => NOW + 7 * 86400000 });
  const n = await (await semana(req("GET", "/prediccion"))).json();
  assert.equal(n.ronda, "2026-12-07");
  assert.equal(n.votada, null);
  assert.deepEqual(n.historial, [{ ronda: "2026-11-30", totales: [0, 1, 0, 0, 1, 0], votos: 2 }]);
  // En 2027 el tramo «antes de que acabe 2026» ya no se puede votar.
  const en2027 = (r) => handle(r, env, {}, { fetch: fakeFetch, now: () => Date.parse("2027-01-05T12:00:00Z") });
  const e = await (await en2027(req("GET", "/prediccion"))).json();
  assert.equal(e.opciones[0].abierta, false);
  assert.equal((await en2027(req("POST", "/prediccion", { body: { ronda: e.ronda, opcion: 0 } }))).status, 400);
  // Cerrada tras el anuncio: se puede leer, no votar.
  env.PREDICCION_ACTIVA = "0";
  assert.equal((await call(req("POST", "/prediccion", { body: { ronda: d.ronda, opcion: 2 }, ip: "8.8.8.8" }))).status, 409);
  assert.equal((await (await call(req("GET", "/prediccion"))).json()).activa, false);
});

test("borrar mi cuenta elimina todo lo personal", async () => {
  const ck = await iniciarSesion();
  await call(req("POST", "/grupos", { body: grupoValido, cookie: ck }));
  await call(req("POST", "/pregunta", { body: { id: HOY, opcion: 1 }, cookie: ck }));
  const r = await call(req("DELETE", "/me", { cookie: ck, body: {} }));
  assert.equal(r.status, 200);
  const db = env.DB.raw;
  assert.equal(db.prepare("SELECT COUNT(*) n FROM users").get().n, 0);
  assert.equal(db.prepare("SELECT COUNT(*) n FROM grupos").get().n, 0);
  assert.equal(db.prepare("SELECT COUNT(*) n FROM votos").get().n, 0);
  assert.equal(db.prepare("SELECT n FROM totales").get().n, 1, "el total agregado se conserva");
});

test("datos del servidor de Discord", async () => {
  const d = await (await call(req("GET", "/discord"))).json();
  assert.deepEqual(d.discord, { miembros: 120, conectados: 34 });
});

test("tareas periódicas: limpieza y aviso a GitHub para actualizar la web", async () => {
  llamadas = [];
  await tareasPeriodicas(env, NOW, fakeFetch);
  const gh = llamadas.find((c) => c.url.includes("/actions/workflows/deploy.yml/dispatches"));
  assert.ok(gh);
  assert.equal(JSON.parse(gh.init.body).ref, "main");
});

test("con el login apagado solo funcionan la pregunta y las lecturas", async () => {
  env.LOGIN_ACTIVO = "0";
  assert.equal((await call(req("GET", "/auth/login", { origin: null }))).status, 503);
  assert.equal((await call(req("POST", "/grupos", { body: grupoValido }))).status, 503);
  assert.equal((await call(req("POST", "/aportes", { body: { tipo: "idea", texto: "x".repeat(30) } }))).status, 503);
  assert.equal((await call(req("GET", "/me"))).status, 503);
  assert.equal((await call(req("GET", "/grupos"))).status, 503);
  assert.equal((await call(req("GET", "/aportes"))).status, 503);
  assert.equal((await call(req("POST", "/pregunta", { body: { id: HOY, opcion: 0 } }))).status, 200);
});

test("rutas desconocidas y preflight", async () => {
  assert.equal((await call(req("GET", "/nada"))).status, 404);
  const o = await call(req("OPTIONS", "/grupos"));
  assert.equal(o.status, 204);
  assert.equal(o.headers.get("access-control-allow-origin"), SITE);
  const otro = await call(req("OPTIONS", "/grupos", { origin: "https://malo.example" }));
  assert.equal(otro.headers.get("access-control-allow-origin"), null);
});

test("seguridad: entradas raras dan 4xx, nunca 500", async () => {
  for (const body of ["null", "[]", "7", '"x"']) {
    assert.equal((await call(req("POST", "/prediccion", { body, headers: { "content-type": "application/json" } }))).status, 400, body);
    assert.equal((await call(req("POST", "/pregunta", { body, headers: { "content-type": "application/json" } }))).status, 400, body);
  }
  assert.equal((await call(req("GET", "/pregunta", { cookie: "__Host-nx_s=%E0%A4%A" }))).status, 200);   // cookie mal codificada
  const grande = await call(req("POST", "/pregunta", { body: "{}", headers: { "content-type": "application/json", "content-length": "999999" } }));
  assert.equal(grande.status, 413);
});

test("seguridad: cabeceras en todas las respuestas", async () => {
  for (const r of [await call(req("GET", "/pregunta")), await call(req("GET", "/nada")), await call(req("OPTIONS", "/grupos"))]) {
    assert.equal(r.headers.get("x-content-type-options"), "nosniff");
    assert.equal(r.headers.get("x-frame-options"), "DENY");
    assert.match(r.headers.get("content-security-policy"), /default-src 'none'/);
    assert.match(r.headers.get("strict-transport-security"), /max-age=31536000/);
  }
});

test("seguridad: en IPv6 cuenta el prefijo /64 (cambiar de dirección no da más votos)", async () => {
  const ronda = (await (await call(req("GET", "/prediccion"))).json()).ronda;
  const a = await (await call(req("POST", "/prediccion", { body: { ronda, opcion: 1 }, ip: "2001:db8:1:2:aaaa::1" }))).json();
  const b = await (await call(req("POST", "/prediccion", { body: { ronda, opcion: 1 }, ip: "2001:db8:1:2:bbbb:cccc:dddd:eeee" }))).json();
  const c = await (await call(req("POST", "/prediccion", { body: { ronda, opcion: 1 }, ip: "2001:db8:1:3::1" }))).json();
  assert.deepEqual([a.nuevo, b.nuevo, c.nuevo], [true, false, true]);
});

test("seguridad: botones de Discord solo de nuestro servidor, canal y con firma reciente", async () => {
  const ck = await iniciarSesion();
  await call(req("POST", "/grupos", { body: grupoValido, cookie: ck }));
  const enviar = async (extra, ts) => {
    const body = JSON.stringify({ type: 3, guild_id: "555", channel_id: "777", message: { id: "999" }, data: { custom_id: "mod:grupo:aprobar:1" },
      member: { permissions: String(1n << 3n), user: { username: "x" } }, ...extra });
    const h = await firmar(body);
    if (ts) {
      h["x-signature-timestamp"] = ts;
      h["x-signature-ed25519"] = hex(await crypto.subtle.sign("Ed25519", keys.privateKey, new TextEncoder().encode(ts + body)));
    }
    return call(req("POST", "/discord/interacciones", { body, origin: null, headers: h }));
  };
  assert.match((await (await enviar({ guild_id: "999" })).json()).data.content, /este servidor/);
  assert.match((await (await enviar({ channel_id: "123" })).json()).data.content, /canal de moderación/);
  assert.equal((await enviar({}, String(Math.floor(NOW / 1000) - 3600))).status, 401);   // repetición de una vieja
  assert.equal((await (await enviar({})).json()).type, 7);
});

test("seguridad: HTTP pasa a HTTPS, 405 en rutas conocidas y límite de frecuencia", async () => {
  const http = await handle(new Request("http://api.nexorida.es/pregunta?x=1"), env, {}, deps());
  assert.equal(http.status, 308);
  assert.equal(http.headers.get("location"), "https://api.nexorida.es/pregunta?x=1");
  const put = await call(req("PUT", "/pregunta"));
  assert.equal(put.status, 405);
  assert.match(put.headers.get("allow"), /GET, POST/);
  assert.equal((await call(req("GET", "/nada"))).status, 404);
  let n = 0;
  env.LECTURAS_LIMIT = { limit: async ({ key }) => ({ success: key.startsWith("/pregunta:1.2.3.4") && ++n <= 2 }) };
  assert.equal((await call(req("GET", "/pregunta"))).status, 200);
  assert.equal((await call(req("GET", "/pregunta"))).status, 200);
  const r = await call(req("GET", "/pregunta"));
  assert.equal(r.status, 429);
  assert.equal(r.headers.get("x-content-type-options"), "nosniff");
});

test("seguridad: bloquear solo desde el aviso de ese contenido y con su autor", async () => {
  const ck = await iniciarSesion();
  await call(req("POST", "/grupos", { body: grupoValido, cookie: ck }));
  const otro = await (await boton("mod:usuario:bloquear:222222222222222222:grupo:1")).json();
  assert.match(otro.data.content, /no corresponde/);
  const bien = await (await boton("mod:usuario:bloquear:111111111111111111:grupo:1")).json();
  assert.equal(bien.type, 7);
});

test("seguridad: el calendario de preguntas descarta entradas mal formadas", async () => {
  env.PREGUNTAS = undefined;
  env.PREGUNTAS_URL = "https://nexorida.es/data/preguntas.json";
  const feed = { preguntas: [{ fecha: HOY, texto: "<b>x</b>?", opciones: ["a"] }, { fecha: HOY, texto: "¿Pregunta buena?", opciones: ["Sí", "No"] }] };
  const f = (url) => String(url).includes("preguntas.json")
    ? Promise.resolve(new Response(JSON.stringify(feed), { status: 200 })) : fakeFetch(url);
  const d = await (await handle(req("GET", "/pregunta"), env, {}, { fetch: f, now: () => NOW })).json();
  assert.equal(d.hoy.texto, "¿Pregunta buena?");
});
