// Discord: inicio de sesión (OAuth2, solo «identify»), mensajes de moderación con botones e interacciones firmadas.
import { fromHex, HttpError } from "./lib.js";

const API = "https://discord.com/api/v10";
export const PERM_ADMIN = 1n << 3n;
export const PERM_MANAGE_MESSAGES = 1n << 13n;

export function authorizeUrl(env, state) {
  const p = new URLSearchParams({
    client_id: env.DISCORD_CLIENT_ID,
    response_type: "code",
    redirect_uri: `${env.API_ORIGIN}/auth/callback`,
    scope: "identify",
    state,
    prompt: "none",
  });
  return `https://discord.com/oauth2/authorize?${p}`;
}

/** Cambia el código por un token, lee el usuario y descarta el token (no se guarda). */
export async function usuarioDesdeCodigo(env, code, fetcher = fetch) {
  const tr = await fetcher(`${API}/oauth2/token`, {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      client_id: env.DISCORD_CLIENT_ID,
      client_secret: env.DISCORD_CLIENT_SECRET,
      grant_type: "authorization_code",
      code,
      redirect_uri: `${env.API_ORIGIN}/auth/callback`,
    }),
  });
  if (!tr.ok) throw new HttpError(502, "Discord no aceptó el inicio de sesión.");
  const { access_token: token } = await tr.json();
  const ur = await fetcher(`${API}/users/@me`, { headers: { authorization: `Bearer ${token}` } });
  if (!ur.ok) throw new HttpError(502, "No se pudo leer tu usuario de Discord.");
  const u = await ur.json();
  if (!/^\d{5,25}$/.test(String(u.id))) throw new HttpError(502, "Usuario de Discord no válido.");
  return {
    id: String(u.id),
    username: String(u.username || "").slice(0, 40),
    display_name: u.global_name ? String(u.global_name).slice(0, 40) : null,
    avatar: u.avatar && /^(a_)?[0-9a-f]{32}$/.test(u.avatar) ? u.avatar : null,
  };
}

export async function bot(env, method, path, body, fetcher = fetch) {
  if (!env.DISCORD_BOT_TOKEN) return null;
  const r = await fetcher(`${API}${path}`, {
    method,
    headers: { authorization: `Bot ${env.DISCORD_BOT_TOKEN}`, "content-type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) {
    console.warn("discord_api_failed", { method, status: r.status });  // sin cuerpos ni cabeceras en los registros
    return null;
  }
  return r.status === 204 ? {} : r.json();
}

/** Miembros y conectados del servidor, con el propio bot (no hace falta activar el widget). */
export async function estadisticas(env, fetcher = fetch) {
  if (!env.DISCORD_GUILD_ID) return null;
  const g = await bot(env, "GET", `/guilds/${env.DISCORD_GUILD_ID}?with_counts=true`, null, fetcher);
  if (!g) return null;
  return { miembros: g.approximate_member_count ?? null, conectados: g.approximate_presence_count ?? null };
}

export function botonesModeracion(tipo, id, autorId) {
  return [{
    type: 1,
    components: [
      { type: 2, style: 3, label: "Aprobar", custom_id: `mod:${tipo}:aprobar:${id}` },
      { type: 2, style: 4, label: "Rechazar", custom_id: `mod:${tipo}:rechazar:${id}` },
      { type: 2, style: 2, label: "Bloquear usuario", custom_id: `mod:usuario:bloquear:${autorId}:${tipo}:${id}` },
    ],
  }];
}

// ---------------------------------------------------------------- interacciones (botones)
export async function firmaValida(publicKeyHex, signatureHex, timestamp, body) {
  if (!publicKeyHex || !/^[0-9a-f]{128}$/i.test(signatureHex || "") || !timestamp) return false;
  try {
    const key = await crypto.subtle.importKey("raw", fromHex(publicKeyHex), { name: "Ed25519" }, false, ["verify"]);
    return await crypto.subtle.verify("Ed25519", key, fromHex(signatureHex), new TextEncoder().encode(timestamp + body));
  } catch {
    return false;
  }
}

export function puedeModerar(interaction) {
  const perms = interaction?.member?.permissions;
  if (typeof perms !== "string" || !/^\d{1,30}$/.test(perms)) return false;
  const p = BigInt(perms);
  return (p & PERM_ADMIN) !== 0n || (p & PERM_MANAGE_MESSAGES) !== 0n;
}
