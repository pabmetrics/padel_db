-- Fantasy PadelDB (docs/fantasy.md). Base D1 «padeldb-fantasy», binding FANTASY_DB.
CREATE TABLE usuarios (
  uid TEXT PRIMARY KEY,
  alias TEXT NOT NULL,
  alias_norm TEXT NOT NULL UNIQUE,      -- minúsculas y sin tildes: no se repiten alias parecidos
  codigo_hash TEXT NOT NULL UNIQUE,     -- SHA-256 del código de acceso (el código no se guarda)
  saldo REAL NOT NULL,
  creado TEXT NOT NULL
);

CREATE TABLE plantilla (
  uid TEXT NOT NULL,
  jugador TEXT NOT NULL,
  circuito TEXT NOT NULL CHECK (circuito IN ('M', 'F')),
  precio_compra REAL NOT NULL,
  desde TEXT NOT NULL,
  PRIMARY KEY (uid, jugador)
);

-- Cada compra y venta, para calcular el saldo al cierre de cada torneo.
CREATE TABLE movimientos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  uid TEXT NOT NULL,
  tipo TEXT NOT NULL CHECK (tipo IN ('compra', 'venta')),
  jugador TEXT NOT NULL,
  precio REAL NOT NULL,
  ts TEXT NOT NULL
);
CREATE INDEX movimientos_uid_ts ON movimientos (uid, ts);

CREATE TABLE alineaciones (
  uid TEXT NOT NULL,
  torneo TEXT NOT NULL,
  circuito TEXT NOT NULL CHECK (circuito IN ('M', 'F')),
  jugadores TEXT NOT NULL,              -- JSON: lista de ids (hasta 4)
  capitan TEXT,
  actualizado TEXT NOT NULL,
  PRIMARY KEY (uid, torneo, circuito)
);
CREATE INDEX alineaciones_torneo ON alineaciones (torneo);
