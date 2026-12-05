// Servidor local de la API para probar la web sin Cloudflare ni Discord reales.
// Uso: node api/test/dev-server.mjs  (API en http://localhost:8787, web en http://localhost:8790)
// Discord se simula: el login entra con un usuario de prueba y /dev/aprobar aprueba lo pendiente.
import http from "node:http";
import { fileURLToPath } from "node:url";
import { crearD1 } from "./d1.js";
import { handle } from "../src/index.js";
import { hoyMadrid } from "../src/lib.js";

const PORT = Number(process.env.PORT || 8787);
const SITE = process.env.SITE || "http://localhost:8790";
const db = crearD1(fileURLToPath(new URL("../schema.sql", import.meta.url)));
const hoy = hoyMadrid();
const env = {
  DB: db, SITE_ORIGIN: SITE, API_ORIGIN: `http://localhost:${PORT}`, SESSION_SECRET: "solo-desarrollo",
  DISCORD_CLIENT_ID: "dev", DISCORD_CLIENT_SECRET: "dev", DISCORD_BOT_TOKEN: "dev", DISCORD_PUBLIC_KEY: "",
  DISCORD_GUILD_ID: "1", DISCORD_MOD_CHANNEL_ID: "2", DISCORD_GROUPS_CHANNEL_ID: "", LOGIN_ACTIVO: "1",
  PREGUNTAS: [
    { fecha: "2000-01-01", texto: "¿Pregunta de prueba anterior?", opciones: ["Sí", "No"] },
    { fecha: hoy, texto: "¿Comprarías GTA VI en PC el primer día?", opciones: ["Sí, de salida", "Esperaré a ver cómo rinde", "Esperaré a rebajas", "Ya lo tengo en consola"] },
  ],
};

const fakeDiscord = async (url, init = {}) => {
  const u = String(url);
  const ok = (d) => new Response(JSON.stringify(d), { status: 200, headers: { "content-type": "application/json" } });
  if (u.endsWith("/oauth2/token")) return ok({ access_token: "dev" });
  if (u.endsWith("/users/@me")) return ok({ id: "100000000000000001", username: "jugador_prueba", global_name: "Jugador de Prueba", avatar: null });
  if (u.includes("/channels/")) { console.log("[discord] mensaje de moderación:", JSON.parse(init.body).embeds?.[0]?.title); return ok({ id: "1" }); }
  if (u.includes("/guilds/")) return ok({ approximate_member_count: 0, approximate_presence_count: 0 });
  return new Response("{}", { status: 404 });
};

http.createServer(async (req, res) => {
  const chunks = [];
  for await (const c of req) chunks.push(c);
  const body = Buffer.concat(chunks);
  const url = `http://localhost:${PORT}${req.url}`;
  if (req.url === "/dev/aprobar") {
    db.raw.exec("UPDATE grupos SET estado='aprobado' WHERE estado='pendiente'; UPDATE aportes SET estado='aprobado', moderado_at=strftime('%s','now')*1000 WHERE estado='pendiente'");
    res.writeHead(200, { "content-type": "text/plain; charset=utf-8" }).end("Aprobado todo lo pendiente.");
    return;
  }
  const r = new Request(url, { method: req.method, headers: req.headers, body: ["GET", "HEAD"].includes(req.method) ? undefined : body });
  let out = await handle(r, env, {}, { fetch: fakeDiscord });
  if (req.url.startsWith("/auth/login") && out.status === 302) {
    // Sin Discord real: vuelve directamente al callback con un código de prueba.
    const state = decodeURIComponent(out.headers.get("set-cookie").split(";")[0].split("=")[1]).split("|")[0];
    out = new Response(null, { status: 302, headers: { location: `/auth/callback?code=dev&state=${state}`, "set-cookie": out.headers.get("set-cookie") } });
  }
  const headers = {};
  out.headers.forEach((v, k) => { if (k !== "set-cookie") headers[k] = v; });
  const cookies = out.headers.getSetCookie();
  if (cookies.length) headers["set-cookie"] = cookies;
  res.writeHead(out.status, headers).end(Buffer.from(await out.arrayBuffer()));
}).listen(PORT, () => console.log(`API de prueba en http://localhost:${PORT} (web: ${SITE})`));
