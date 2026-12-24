// Fantasy contra una base de verdad: SQLite de Node imitando D1 (prepare/bind/first/all/run/batch).
// El batch espera un poco antes de ejecutarse, así dos peticiones simultáneas leen el mismo
// estado antes de escribir: es la carrera que antes duplicaba saldo al vender dos veces.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import { atenderFantasy } from '../worker/fantasy.js';

function d1() {
  const db = new DatabaseSync(':memory:');
  db.exec(readFileSync(new URL('../migrations/0001_fantasy.sql', import.meta.url), 'utf8'));
  const stmt = (sql, args = []) => ({
    bind: (...a) => stmt(sql, a),
    first: async () => db.prepare(sql).get(...args) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    run: async () => ({ meta: { changes: Number(db.prepare(sql).run(...args).changes) } }),
    ejecutar: () => ({ meta: { changes: Number(db.prepare(sql).run(...args).changes) } }),
  });
  return {
    sqlite: db,
    prepare: (sql) => stmt(sql),
    batch: async (lista) => {
      await new Promise((r) => setTimeout(r, 20));
      db.exec('BEGIN');
      try {
        const r = lista.map((s) => s.ejecutar());
        db.exec('COMMIT');
        return r;
      } catch (e) {
        db.exec('ROLLBACK');
        throw e;
      }
    },
  };
}

const ficheros = {
  'precios.json': { jugadores: { a: { x: 'M', p: 30 }, b: { x: 'M', p: 15 }, c: { x: 'M', p: 10 } } },
  'mercado.json': { M: ['a', 'b', 'c'], F: [] },
  'jornadas.json': [],
};

function entorno() {
  const db = d1();
  return {
    FANTASY_DB: db,
    ASSETS: { fetch: async (req) => new Response(JSON.stringify(ficheros[new URL(req.url).pathname.split('/').pop()])) },
  };
}

const pedir = (env, ruta, cuerpo, codigo) =>
  atenderFantasy(
    new Request(`https://padeldb.es/api/fantasy/${ruta}`, {
      method: cuerpo ? 'POST' : 'GET',
      headers: { 'cf-connecting-ip': '1.2.3.4', ...(codigo ? { 'x-codigo': codigo } : {}) },
      body: cuerpo ? JSON.stringify(cuerpo) : undefined,
    }),
    env,
  );

async function alta(env) {
  const r = await (await pedir(env, 'registro', { alias: 'Probador' })).json();
  return r.codigo;
}

test('dos ventas a la vez del mismo jugador abonan una sola vez', async () => {
  const env = entorno();
  const codigo = await alta(env);
  assert.equal((await pedir(env, 'comprar', { jugador: 'a' }, codigo)).status, 200);
  const [r1, r2] = await Promise.all([pedir(env, 'vender', { jugador: 'a' }, codigo), pedir(env, 'vender', { jugador: 'a' }, codigo)]);
  assert.deepEqual([r1.status, r2.status].sort(), [200, 409]);
  const yo = await (await pedir(env, 'yo', null, codigo)).json();
  assert.equal(yo.saldo, 40);
  const ventas = env.FANTASY_DB.sqlite.prepare("SELECT COUNT(*) AS n FROM movimientos WHERE tipo = 'venta'").get().n;
  assert.equal(ventas, 1);
});

test('compras a la vez no se saltan el saldo mínimo', async () => {
  const env = entorno();
  const codigo = await alta(env);
  // Cada compra sola cabe (40 − 30 = 10), pero las tres juntas dejarían −15: una tiene que fallar
  const rs = await Promise.all(['a', 'b', 'c'].map((j) => pedir(env, 'comprar', { jugador: j }, codigo)));
  assert.ok(rs.every((r) => [200, 409].includes(r.status)));
  const yo = await (await pedir(env, 'yo', null, codigo)).json();
  assert.ok(yo.saldo >= -10, `saldo ${yo.saldo}`);
  const gastado = yo.plantilla.reduce((t, p) => t + p.precio_compra, 0);
  assert.equal(yo.saldo, 40 - gastado);
});

test('vender lo que no tienes da 400 y no toca el saldo', async () => {
  const env = entorno();
  const codigo = await alta(env);
  assert.equal((await pedir(env, 'vender', { jugador: 'a' }, codigo)).status, 400);
  assert.equal((await (await pedir(env, 'yo', null, codigo)).json()).saldo, 40);
});
