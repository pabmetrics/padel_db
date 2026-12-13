import { test } from 'node:test';
import assert from 'node:assert/strict';
import { limpiarAlias, compactar, descompactar, fusionar, clasificar } from '../worker/porra.js';
import { atenderPorra } from '../worker/porra.js';

const partidos = [
  { id: 'a', prob_modelo: 0.8, cierre: '2027-01-01T10:00:00Z', ganador: 1, anulado: false },
  { id: 'b', prob_modelo: 0.6, cierre: '2027-01-01T10:00:00Z', ganador: 2, anulado: false },
  { id: 'c', prob_modelo: 0.3, cierre: '2027-01-02T10:00:00Z', ganador: null, anulado: false },
  { id: 'd', prob_modelo: null, cierre: '2027-01-01T08:00:00Z', ganador: 1, anulado: false },
];

test('alias: longitud y caracteres', () => {
  assert.equal(limpiarAlias('  Bandeja  Mágica '), 'Bandeja Mágica');
  assert.equal(limpiarAlias('ab'), null);
  assert.equal(limpiarAlias('<script>'), null);
});

test('votos compactos ida y vuelta', () => {
  assert.deepEqual(descompactar(compactar({ a: 1, b: 2 })), { a: 1, b: 2 });
  assert.deepEqual(descompactar('a:3,b:2,:1'), { b: 2 });
});

test('solo se puede votar antes del cierre y en partidos con modelo', () => {
  const ahora = Date.parse('2027-01-01T12:00:00Z');
  const v = fusionar({ a: 2 }, { a: 1, c: 1, d: 1, x: 1 }, partidos, ahora);
  assert.deepEqual(v, { a: 2, c: 1 });
  assert.deepEqual(fusionar(v, { c: 0 }, partidos, ahora), { a: 2 });
});

test('clasificación contra el modelo en los mismos partidos', () => {
  const r = clasificar([
    { alias: 'Uno', votos: { a: 1, b: 2, c: 1 } },
    { alias: 'Dos', votos: { a: 1, b: 1 } },
    { alias: 'Nada', votos: { c: 2 } },
  ], partidos);
  assert.equal(r.participantes, 2);
  assert.deepEqual(r.modelo, { partidos: 2, aciertos: 1 });
  assert.equal(r.ranking[0].alias, 'Uno');
  assert.equal(r.ranking[0].diferencia, 1);
  assert.equal(r.le_ganan, 1);
  assert.deepEqual(r.por_partido.c, [1, 1]);
});

test('alias reservados: nadie se hace pasar por PadelDB ni por el modelo', () => {
  assert.equal(limpiarAlias('PadelDB'), null);
  assert.equal(limpiarAlias('El  Modelo'), null);
  assert.equal(limpiarAlias('padel_db'), null);
  assert.equal(limpiarAlias('Modelo Killer'), 'Modelo Killer');
});

test('votos con forma rara no rompen ni se cuelan', () => {
  const ahora = Date.parse('2027-01-01T12:00:00Z');
  assert.deepEqual(fusionar({ a: 2 }, 'c1', partidos, ahora), { a: 2 });
  assert.deepEqual(fusionar({ a: 2 }, [1, 2], partidos, ahora), { a: 2 });
  assert.deepEqual(fusionar({}, { c: '1' }, partidos, ahora), {});
});

const futuro = new Date(Date.now() + 864e5).toISOString();
const actual = { torneo: 't1', actualizado: 'x', partidos: [{ id: 'p1', prob_modelo: 0.6, cierre: futuro }] };
function entorno(limites = {}) {
  const kv = new Map(); let puts = 0;
  return { puts: () => puts, kv,
    env: { ...limites, ASSETS: { fetch: async () => new Response(JSON.stringify(actual)) },
      ADHOC_KV: { get: async (k) => (kv.has(k) ? JSON.parse(kv.get(k)) : null), put: async (k, v) => { puts++; kv.set(k, v); } } } };
}
const uid = '12345678-1234-4123-8123-123456789abc';
const post = (cuerpo, h = {}) => new Request('https://x/api/porra', { method: 'POST', headers: { 'cf-connecting-ip': '1.2.3.4', ...h }, body: JSON.stringify(cuerpo) });
test('sin votos no crea clave; repetir lo mismo no escribe', async () => {
  const e = entorno();
  assert.equal((await atenderPorra(post({ uid, alias: 'Pepe', votos: {} }), e.env)).status, 400);
  assert.equal(e.puts(), 0);
  assert.equal((await atenderPorra(post({ uid, alias: 'Pepe', votos: { p1: 1 } }), e.env)).status, 200);
  assert.equal((await atenderPorra(post({ uid, alias: 'Pepe', votos: { p1: 1 } }), e.env)).status, 200);
  assert.equal(e.puts(), 1);
});
test('límite por IP devuelve 429', async () => {
  const no = { limit: async () => ({ success: false }) };
  const e = entorno({ PORRA_LIMITE: no });
  assert.equal((await atenderPorra(post({ uid, alias: 'Pepe', votos: { p1: 1 } }), e.env)).status, 429);
  const e2 = entorno({ PORRA_ALTAS: no });
  assert.equal((await atenderPorra(post({ uid, alias: 'Pepe', votos: { p1: 1 } }), e2.env)).status, 429);
  assert.equal(e2.puts(), 0);
});
test('cuerpo grande: 413', async () => {
  const e = entorno();
  const r = await atenderPorra(post({ uid, alias: 'Pepe', votos: { p1: 1 }, relleno: 'ñ'.repeat(5000) }), e.env);
  assert.equal(r.status, 413);
});
