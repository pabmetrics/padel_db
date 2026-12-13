import { test } from 'node:test';
import assert from 'node:assert/strict';
import { limpiarAlias, normalizarAlias, nuevoCodigo, hashCodigo, puedeComprar, validarAlineacion, puntosJornada, clasificar } from '../worker/fantasy.js';

const precios = { jugadores: { a: { x: 'M', p: 20 }, b: { x: 'M', p: 6.5 }, c: { x: 'F', p: 2 } } };
const mercado = { M: ['a', 'b'], F: ['c'] };

test('alias y código', async () => {
  assert.equal(normalizarAlias('Bandeja Mágica'), 'bandejamagica');
  assert.equal(limpiarAlias('x'), null);
  const c = nuevoCodigo();
  assert.match(c, /^[A-Z2-9]{4}-[A-Z2-9]{4}-[A-Z2-9]{4}$/);
  assert.equal(await hashCodigo(c.toLowerCase().replaceAll('-', ' ')), await hashCodigo(c));
});

test('compras: mercado, repetidos, saldo mínimo', () => {
  assert.equal(puedeComprar({ saldo: 40, plantilla: [], jugador: 'a', precios, mercado }), null);
  assert.match(puedeComprar({ saldo: 40, plantilla: [], jugador: 'z', precios, mercado }), /no existe/);
  assert.match(puedeComprar({ saldo: 40, plantilla: [{ jugador: 'a', circuito: 'M' }], jugador: 'a', precios, mercado }), /Ya lo tienes/);
  assert.equal(puedeComprar({ saldo: 5, plantilla: [], jugador: 'b', precios, mercado }), null); // queda en −1,5: se puede
  assert.match(puedeComprar({ saldo: 5, plantilla: [], jugador: 'a', precios, mercado }), /No puedes bajar/);
  assert.match(puedeComprar({ saldo: 40, plantilla: [], jugador: 'a', precios, mercado: { M: [] } }), /mercado/);
});

test('alineación: solo antes del cierre y con jugadores propios', () => {
  const jornada = { torneo: 't', cierre: '2027-02-10T10:00:00Z' };
  const plantilla = [{ jugador: 'a', circuito: 'M' }, { jugador: 'b', circuito: 'M' }];
  const antes = Date.parse('2027-02-09T10:00:00Z');
  assert.equal(validarAlineacion({ jornada, circuito: 'M', jugadores: ['a', 'b'], capitan: 'a', plantilla, ahora: antes }), null);
  assert.match(validarAlineacion({ jornada, circuito: 'M', jugadores: ['a', 'c'], plantilla, ahora: antes }), /plantilla/);
  assert.match(validarAlineacion({ jornada, circuito: 'M', jugadores: ['a'], plantilla, ahora: Date.parse('2027-02-11T00:00:00Z') }), /cerrada/);
  assert.match(validarAlineacion({ jornada, circuito: 'M', jugadores: ['a'], capitan: 'b', plantilla, ahora: antes }), /capitán/);
});

test('puntos con capitán x1,5 y saldo negativo = 0', () => {
  assert.deepEqual(puntosJornada([{ jugadores: ['a', 'b'], capitan: 'a' }], { a: 10, b: 4 }, 5), { puntos: 19, valida: true });
  assert.deepEqual(puntosJornada([{ jugadores: ['a'], capitan: 'a' }], { a: 10 }, -0.5), { puntos: 0, valida: false });
});

test('clasificación general con el modelo', () => {
  const jornadas = [{ torneo: 't', cierre: '2027-02-10T10:00:00Z', puntos: { a: 10, b: 4, c: 2 }, modelo: { M: ['a'], capM: 'a', F: ['c'], capF: null } }];
  const alins = [{ uid: 'u1', torneo: 't', circuito: 'M', jugadores: ['a', 'b'], capitan: 'b' }, { uid: 'u2', torneo: 't', circuito: 'M', jugadores: ['a'], capitan: 'a' }];
  const r = clasificar(jornadas, alins, { t: { u1: 3, u2: -1 } }, { u1: 'Uno', u2: 'Dos' }, Date.parse('2027-02-12T00:00:00Z'));
  assert.deepEqual(r.general.map((f) => [f.alias, f.puntos]), [['Modelo PadelDB', 17], ['Uno', 16], ['Dos', 0]]);
});
