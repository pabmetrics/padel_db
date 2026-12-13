import { test } from 'node:test';
import assert from 'node:assert/strict';
import { limpiarAlias, compactar, descompactar, fusionar, clasificar } from '../worker/porra.js';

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
