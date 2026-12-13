// node --test tests/  — IP real a través del puente de Hostinger y dominio api.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { ipCliente } from '../worker/ip.js';
import worker from '../worker/index.js';

const pedir = (cab) => new Request('https://api.padeldb.es/api/porra', { headers: cab });

test('ipCliente: directo usa cf-connecting-ip', async () => {
  assert.equal(await ipCliente(pedir({ 'cf-connecting-ip': '1.1.1.1' }), { PUENTE_SECRETO: 's3creto' }), '1.1.1.1');
});

test('ipCliente: el puente con la firma buena pasa la IP del visitante', async () => {
  const r = pedir({ 'cf-connecting-ip': '9.9.9.9', 'x-padeldb-ip': '2.2.2.2', 'x-padeldb-puente': 's3creto' });
  assert.equal(await ipCliente(r, { PUENTE_SECRETO: 's3creto' }), '2.2.2.2');
});

test('ipCliente: firma falsa o sin secreto configurado → se ignora', async () => {
  const r = pedir({ 'cf-connecting-ip': '9.9.9.9', 'x-padeldb-ip': '2.2.2.2', 'x-padeldb-puente': 'otra' });
  assert.equal(await ipCliente(r, { PUENTE_SECRETO: 's3creto' }), '9.9.9.9');
  const r2 = pedir({ 'cf-connecting-ip': '9.9.9.9', 'x-padeldb-ip': '2.2.2.2', 'x-padeldb-puente': '' });
  assert.equal(await ipCliente(r2, {}), '9.9.9.9');
});

test('api.padeldb.es fuera de /api/ redirige a padeldb.es', async () => {
  const r = await worker.fetch(new Request('https://api.padeldb.es/score/?x=1'), { ASSETS: { fetch: () => new Response('web') } });
  assert.equal(r.status, 301);
  assert.equal(r.headers.get('location'), 'https://padeldb.es/score/?x=1');
  const web = await worker.fetch(new Request('https://padeldb.es/score/'), { ASSETS: { fetch: () => new Response('web') } });
  assert.equal(await web.text(), 'web');
});
