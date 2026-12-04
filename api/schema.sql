-- NEXORIDA VI · API de comunidad (Cloudflare D1 / SQLite)
-- Datos mínimos: solo lo necesario para el tablón, los aportes y la pregunta del día.

CREATE TABLE IF NOT EXISTS users (
  id           TEXT PRIMARY KEY,          -- ID de Discord
  username     TEXT NOT NULL,             -- nombre de usuario de Discord (se muestra como contacto en los anuncios)
  display_name TEXT,                      -- nombre visible de Discord
  avatar       TEXT,                      -- hash del avatar (para la imagen de cdn.discordapp.com)
  banned       INTEGER NOT NULL DEFAULT 0,
  created_at   INTEGER NOT NULL,
  seen_at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY,            -- HMAC del token de la cookie (el token en claro no se guarda)
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE INDEX IF NOT EXISTS sessions_exp ON sessions(expires_at);

CREATE TABLE IF NOT EXISTS grupos (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id        TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  juego          TEXT NOT NULL,
  region         TEXT NOT NULL,
  actividad      TEXT NOT NULL,
  cuando         INTEGER,                 -- epoch ms; NULL = «ahora»
  plazas         INTEGER NOT NULL,
  nota           TEXT NOT NULL DEFAULT '',
  estado         TEXT NOT NULL DEFAULT 'pendiente',  -- pendiente | aprobado | rechazado | retirado
  created_at     INTEGER NOT NULL,
  expires_at     INTEGER NOT NULL,
  moderado_por   TEXT,
  mod_message_id TEXT
);
CREATE INDEX IF NOT EXISTS grupos_estado ON grupos(estado, expires_at);
CREATE INDEX IF NOT EXISTS grupos_user ON grupos(user_id, created_at);

CREATE TABLE IF NOT EXISTS aportes (
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id        TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  tipo           TEXT NOT NULL,           -- pregunta | aviso | idea
  texto          TEXT NOT NULL,
  estado         TEXT NOT NULL DEFAULT 'pendiente',  -- pendiente | aprobado | rechazado
  created_at     INTEGER NOT NULL,
  moderado_at    INTEGER,
  moderado_por   TEXT,
  mod_message_id TEXT
);
CREATE INDEX IF NOT EXISTS aportes_estado ON aportes(estado, created_at);
CREATE INDEX IF NOT EXISTS aportes_user ON aportes(user_id, created_at);

-- Pregunta del día: un voto por persona y pregunta. La clave es seudónima (ID de usuario o HMAC de la IP)
-- y se borra a los 8 días; los totales agregados se conservan.
CREATE TABLE IF NOT EXISTS votos (
  pregunta_id TEXT NOT NULL,
  clave       TEXT NOT NULL,
  opcion      INTEGER NOT NULL,
  created_at  INTEGER NOT NULL,
  PRIMARY KEY (pregunta_id, clave)
);
CREATE INDEX IF NOT EXISTS votos_created ON votos(created_at);

CREATE TABLE IF NOT EXISTS totales (
  pregunta_id TEXT NOT NULL,
  opcion      INTEGER NOT NULL,
  n           INTEGER NOT NULL,
  PRIMARY KEY (pregunta_id, opcion)
);
