// Fantasy PadelDB (docs/fantasy.md). Base D1 en el binding FANTASY_DB (migrations/0001_fantasy.sql).
// Precios, mercado del día y jornadas: /fantasy/*.json (transform/build_fantasy.py).
//
// Cuenta sin correo: alias público + código de acceso (se enseña una vez; se guarda su hash).
// El navegador manda el código en la cabecera X-Codigo.
//
//   POST /api/fantasy/registro {alias}            → {uid, alias, codigo, saldo}
//   POST /api/fantasy/entrar   {codigo}           → {alias}
//   GET  /api/fantasy/yo                          → {alias, saldo, plantilla, alineaciones}
//   POST /api/fantasy/comprar  {jugador}
//   POST /api/fantasy/vender   {jugador}
//   POST /api/fantasy/alinear  {torneo, circuito, jugadores, capitan}
//   GET  /api/fantasy/clasificacion               → {general, jornadas}

import { ipCliente } from './ip.js';

export const REGLAS = { saldoInicial: 40, saldoMinimo: -10, plantillaMax: 6, titulares: 4, capitan: 1.5 };
const ALFABETO = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; // sin 0/O ni 1/I
const CACHE_S = 300;
// Se compra o vende solo si en ese momento se cumple la condición (en la misma transacción
// de D1): dos peticiones a la vez no pueden vender dos veces el mismo jugador ni saltarse
// el saldo mínimo o el máximo de plantilla.
const TIENE = 'EXISTS (SELECT 1 FROM plantilla WHERE uid = ? AND jugador = ?)';

function respuesta(estado, cuerpo) {
  return new Response(JSON.stringify(cuerpo), {
    status: estado,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'x-robots-tag': 'noindex' },
  });
}
const error = (estado, texto) => respuesta(estado, { error: texto });

export function limpiarAlias(alias) {
  const a = String(alias ?? '').normalize('NFC').replace(/\s+/g, ' ').trim();
  return /^[\p{L}\p{N} ._-]{3,20}$/u.test(a) ? a : null;
}
export const normalizarAlias = (a) => a.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '');

export function nuevoCodigo() {
  const b = crypto.getRandomValues(new Uint8Array(12));
  const c = [...b].map((x) => ALFABETO[x % ALFABETO.length]).join('');
  return `${c.slice(0, 4)}-${c.slice(4, 8)}-${c.slice(8)}`;
}
export async function hashCodigo(codigo) {
  const limpio = String(codigo || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(`padeldb-fantasy:${limpio}`));
  return [...new Uint8Array(d)].map((x) => x.toString(16).padStart(2, '0')).join('');
}

// ---- Reglas puras (con tests en tests/fantasy.test.mjs) ----

export function puedeComprar({ saldo, plantilla, jugador, precios, mercado }) {
  const j = precios.jugadores[jugador];
  if (!j) return 'Ese jugador no existe';
  if (!(mercado[j.x] || []).includes(jugador)) return 'Ese jugador no está hoy en el mercado';
  if (plantilla.some((p) => p.jugador === jugador)) return 'Ya lo tienes';
  if (plantilla.filter((p) => p.circuito === j.x).length >= REGLAS.plantillaMax) return `Máximo ${REGLAS.plantillaMax} jugadores por circuito`;
  if (saldo - j.p < REGLAS.saldoMinimo) return `No puedes bajar de ${REGLAS.saldoMinimo} M`;
  return null;
}

export function validarAlineacion({ jornada, circuito, jugadores, capitan, plantilla, ahora }) {
  if (!jornada) return 'Ese torneo no está en el calendario';
  if (!jornada.cierre || Date.parse(jornada.cierre) <= ahora) return 'La alineación de ese torneo ya está cerrada';
  if (!['M', 'F'].includes(circuito)) return 'Circuito no válido';
  if (!Array.isArray(jugadores) || jugadores.length > REGLAS.titulares || new Set(jugadores).size !== jugadores.length) return `Hasta ${REGLAS.titulares} jugadores distintos`;
  const mios = new Set(plantilla.filter((p) => p.circuito === circuito).map((p) => p.jugador));
  if (!jugadores.every((j) => mios.has(j))) return 'Solo puedes alinear jugadores de tu plantilla';
  if (capitan && !jugadores.includes(capitan)) return 'El capitán tiene que estar alineado';
  return null;
}

// Puntos de una alineación en una jornada; 0 si empezó el torneo con saldo negativo.
export function puntosJornada(alins, puntos, saldoAlCierre) {
  if (saldoAlCierre < 0) return { puntos: 0, valida: false };
  let total = 0;
  for (const a of alins) {
    for (const j of a.jugadores) total += puntos[j] || 0;
    if (a.capitan) total += (REGLAS.capitan - 1) * (puntos[a.capitan] || 0);
  }
  return { puntos: Math.round(total * 10) / 10, valida: true };
}

export function clasificar(jornadas, alineaciones, saldos, usuarios, ahora) {
  // alineaciones: [{uid, torneo, circuito, jugadores, capitan}]; saldos: {torneo: {uid: saldo al cierre}}
  const cerradas = jornadas.filter((j) => j.cierre && Date.parse(j.cierre) <= ahora);
  const general = new Map();
  const porJornada = [];
  for (const j of cerradas) {
    const deJornada = alineaciones.filter((a) => a.torneo === j.torneo);
    const uids = [...new Set(deJornada.map((a) => a.uid))];
    const filas = uids.map((uid) => {
      const r = puntosJornada(deJornada.filter((a) => a.uid === uid), j.puntos || {}, saldos[j.torneo]?.[uid] ?? REGLAS.saldoInicial);
      const g = general.get(uid) || { alias: usuarios[uid], puntos: 0, jornadas: 0 };
      g.puntos = Math.round((g.puntos + r.puntos) * 10) / 10; g.jornadas += r.valida ? 1 : 0;
      general.set(uid, g);
      return { alias: usuarios[uid], ...r };
    });
    if (j.modelo) {
      const m = puntosJornada([{ jugadores: j.modelo.M, capitan: j.modelo.capM }, { jugadores: j.modelo.F, capitan: j.modelo.capF }], j.puntos || {}, 0);
      filas.push({ alias: 'Modelo PadelDB', modelo: true, ...m });
      const g = general.get('__modelo__') || { alias: 'Modelo PadelDB', modelo: true, puntos: 0, jornadas: 0 };
      g.puntos = Math.round((g.puntos + m.puntos) * 10) / 10; g.jornadas += 1;
      general.set('__modelo__', g);
    }
    porJornada.push({ torneo: j.torneo, nombre: j.nombre, ranking: ordenar(filas).slice(0, 100) });
  }
  return { general: ordenar([...general.values()]).slice(0, 200), jornadas: porJornada.reverse() };
}

function ordenar(filas) {
  filas.sort((a, b) => b.puntos - a.puntos || String(a.alias).localeCompare(String(b.alias)));
  let puesto = 0, prev = null;
  filas.forEach((f, i) => { if (f.puntos !== prev) { puesto = i + 1; prev = f.puntos; } f.puesto = puesto; });
  return filas;
}

// ---- Acceso a datos ----

async function estatico(request, env, nombre) {
  const r = await env.ASSETS.fetch(new Request(new URL(`/fantasy/${nombre}`, request.url)));
  return r.ok ? r.json() : null;
}

async function usuarioDe(request, env) {
  const codigo = request.headers.get('x-codigo');
  if (!codigo) return null;
  return env.FANTASY_DB.prepare('SELECT uid, alias, saldo FROM usuarios WHERE codigo_hash = ?').bind(await hashCodigo(codigo)).first();
}

async function plantillaDe(env, uid) {
  const r = await env.FANTASY_DB.prepare('SELECT jugador, circuito, precio_compra, desde FROM plantilla WHERE uid = ?').bind(uid).all();
  return r.results;
}

// Límites por IP (bindings de Rate Limiting en wrangler.jsonc). Sin binding no limita.
async function dentroDelLimite(limite, request, env) {
  const ip = await ipCliente(request, env);
  if (!limite?.limit || !ip) return true;
  try { return (await limite.limit({ key: ip })).success; } catch { return true; }
}
const demasiados = () => respuesta(429, { error: 'Demasiados intentos, espera un minuto' });

async function leerCuerpo(request) {
  const t = await request.text();
  if (t.length > 4096) return null;
  try { return JSON.parse(t); } catch { return null; }
}

export async function atenderFantasy(request, env, ctx) {
  if (!env.FANTASY_DB) return error(503, 'El fantasy todavía no está activado');
  const url = new URL(request.url);
  const ruta = url.pathname.replace(/^\/api\/fantasy\/?/, '').replace(/\/$/, '');
  const ahora = Date.now();
  const iso = new Date(ahora).toISOString();

  if (ruta === 'clasificacion' && request.method === 'GET') {
    const cache = caches.default;
    const clave = new Request(`${url.origin}/api/fantasy/clasificacion?m=${Math.floor(ahora / (CACHE_S * 1000))}`);
    const guardada = await cache.match(clave);
    if (guardada) return guardada;
    const jornadas = (await estatico(request, env, 'jornadas.json')) || [];
    const cerradas = jornadas.filter((j) => j.cierre && Date.parse(j.cierre) <= ahora);
    const db = env.FANTASY_DB;
    const alins = cerradas.length
      ? (await db.prepare(`SELECT uid, torneo, circuito, jugadores, capitan FROM alineaciones WHERE torneo IN (${cerradas.map(() => '?').join(',')})`)
        .bind(...cerradas.map((j) => j.torneo)).all()).results.map((a) => ({ ...a, jugadores: JSON.parse(a.jugadores) }))
      : [];
    const saldos = {};
    for (const j of cerradas) {
      const r = await db.prepare(`SELECT uid, ? + SUM(CASE WHEN tipo = 'venta' THEN precio ELSE -precio END) AS saldo
        FROM movimientos WHERE ts <= ? GROUP BY uid`).bind(REGLAS.saldoInicial, j.cierre).all();
      saldos[j.torneo] = Object.fromEntries(r.results.map((x) => [x.uid, x.saldo]));
    }
    const usuarios = Object.fromEntries((await db.prepare('SELECT uid, alias FROM usuarios').all()).results.map((u) => [u.uid, u.alias]));
    const cuerpo = clasificar(jornadas, alins, saldos, usuarios, ahora);
    const r = new Response(JSON.stringify(cuerpo), { headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': `public, max-age=${CACHE_S}`, 'x-robots-tag': 'noindex' } });
    ctx?.waitUntil?.(cache.put(clave, r.clone()));
    return r;
  }

  if (ruta === 'registro' && request.method === 'POST') {
    if (!(await dentroDelLimite(env.FANTASY_ALTAS, request, env))) return demasiados();
    const c = await leerCuerpo(request);
    const alias = limpiarAlias(c?.alias);
    if (!alias) return error(400, 'El alias debe tener de 3 a 20 letras o números');
    const codigo = nuevoCodigo();
    const uid = crypto.randomUUID();
    try {
      await env.FANTASY_DB.prepare('INSERT INTO usuarios (uid, alias, alias_norm, codigo_hash, saldo, creado) VALUES (?, ?, ?, ?, ?, ?)')
        .bind(uid, alias, normalizarAlias(alias), await hashCodigo(codigo), REGLAS.saldoInicial, iso).run();
    } catch (e) {
      if (String(e).includes('UNIQUE')) return error(409, 'Ese alias ya está cogido');
      throw e;
    }
    return respuesta(200, { alias, codigo, saldo: REGLAS.saldoInicial });
  }

  if (ruta === 'entrar' && request.method === 'POST') {
    if (!(await dentroDelLimite(env.FANTASY_LIMITE, request, env))) return demasiados();
    const c = await leerCuerpo(request);
    const u = await env.FANTASY_DB.prepare('SELECT alias FROM usuarios WHERE codigo_hash = ?').bind(await hashCodigo(c?.codigo)).first();
    return u ? respuesta(200, { alias: u.alias }) : error(404, 'Código no válido');
  }

  if (!(await dentroDelLimite(env.FANTASY_LIMITE, request, env))) return demasiados();
  const u = await usuarioDe(request, env);
  if (!u) return error(401, 'Entra con tu código');
  const db = env.FANTASY_DB;

  if (ruta === 'yo' && request.method === 'GET') {
    const jornadas = (await estatico(request, env, 'jornadas.json')) || [];
    const abiertas = jornadas.filter((j) => j.cierre && Date.parse(j.cierre) > ahora).map((j) => j.torneo);
    const alins = abiertas.length
      ? (await db.prepare(`SELECT torneo, circuito, jugadores, capitan FROM alineaciones WHERE uid = ? AND torneo IN (${abiertas.map(() => '?').join(',')})`)
        .bind(u.uid, ...abiertas).all()).results.map((a) => ({ ...a, jugadores: JSON.parse(a.jugadores) }))
      : [];
    return respuesta(200, { alias: u.alias, saldo: u.saldo, plantilla: await plantillaDe(env, u.uid), alineaciones: alins });
  }

  if (ruta === 'comprar' && request.method === 'POST') {
    const c = await leerCuerpo(request);
    const [precios, mercado] = await Promise.all([estatico(request, env, 'precios.json'), estatico(request, env, 'mercado.json')]);
    if (!precios || !mercado) return error(503, 'El mercado no está disponible');
    const plantilla = await plantillaDe(env, u.uid);
    const motivo = puedeComprar({ saldo: u.saldo, plantilla, jugador: c?.jugador, precios, mercado });
    if (motivo) return error(400, motivo);
    const j = precios.jugadores[c.jugador];
    let r;
    try {
      r = await db.batch([
        db.prepare(`INSERT INTO plantilla (uid, jugador, circuito, precio_compra, desde)
          SELECT ?, ?, ?, ?, ? WHERE (SELECT saldo FROM usuarios WHERE uid = ?) - ? >= ?
            AND (SELECT COUNT(*) FROM plantilla WHERE uid = ? AND circuito = ?) < ?`)
          .bind(u.uid, c.jugador, j.x, j.p, iso, u.uid, j.p, REGLAS.saldoMinimo, u.uid, j.x, REGLAS.plantillaMax),
        db.prepare(`UPDATE usuarios SET saldo = saldo - ? WHERE uid = ? AND ${TIENE}`).bind(j.p, u.uid, u.uid, c.jugador),
        db.prepare(`INSERT INTO movimientos (uid, tipo, jugador, precio, ts) SELECT ?, 'compra', ?, ?, ? WHERE ${TIENE}`)
          .bind(u.uid, c.jugador, j.p, iso, u.uid, c.jugador),
      ]);
    } catch (e) {
      if (String(e).includes('UNIQUE') || String(e).includes('PRIMARY')) return error(409, 'Ya lo tienes');
      throw e;
    }
    if (!r[0].meta?.changes) return error(409, 'Tu saldo o tu plantilla han cambiado; recarga y vuelve a probar');
    const yo = await db.prepare('SELECT saldo FROM usuarios WHERE uid = ?').bind(u.uid).first();
    return respuesta(200, { saldo: Math.round(yo.saldo * 10) / 10, plantilla: await plantillaDe(env, u.uid) });
  }

  if (ruta === 'vender' && request.method === 'POST') {
    const c = await leerCuerpo(request);
    const precios = await estatico(request, env, 'precios.json');
    const plantilla = await plantillaDe(env, u.uid);
    if (!plantilla.some((p) => p.jugador === c?.jugador)) return error(400, 'No lo tienes');
    const valor = precios?.jugadores?.[c.jugador]?.p ?? plantilla.find((p) => p.jugador === c.jugador).precio_compra;
    // Sale de las alineaciones de torneos que aún no han empezado
    const jornadas = (await estatico(request, env, 'jornadas.json')) || [];
    const abiertas = jornadas.filter((j) => j.cierre && Date.parse(j.cierre) > ahora).map((j) => j.torneo);
    const cambios = [];
    if (abiertas.length) {
      const alins = (await db.prepare(`SELECT torneo, circuito, jugadores, capitan FROM alineaciones WHERE uid = ? AND torneo IN (${abiertas.map(() => '?').join(',')})`)
        .bind(u.uid, ...abiertas).all()).results;
      for (const a of alins) {
        const js = JSON.parse(a.jugadores);
        if (!js.includes(c.jugador)) continue;
        cambios.push(db.prepare('UPDATE alineaciones SET jugadores = ?, capitan = ?, actualizado = ? WHERE uid = ? AND torneo = ? AND circuito = ?')
          .bind(JSON.stringify(js.filter((x) => x !== c.jugador)), a.capitan === c.jugador ? null : a.capitan, iso, u.uid, a.torneo, a.circuito));
      }
    }
    // El borrado va el último: el abono y el movimiento solo cuentan si el jugador seguía en la plantilla.
    const r = await db.batch([
      db.prepare(`UPDATE usuarios SET saldo = saldo + ? WHERE uid = ? AND ${TIENE}`).bind(valor, u.uid, u.uid, c.jugador),
      db.prepare(`INSERT INTO movimientos (uid, tipo, jugador, precio, ts) SELECT ?, 'venta', ?, ?, ? WHERE ${TIENE}`)
        .bind(u.uid, c.jugador, valor, iso, u.uid, c.jugador),
      ...cambios,
      db.prepare('DELETE FROM plantilla WHERE uid = ? AND jugador = ?').bind(u.uid, c.jugador),
    ]);
    if (!r[0].meta?.changes) return error(409, 'No lo tienes');
    const yo = await db.prepare('SELECT saldo FROM usuarios WHERE uid = ?').bind(u.uid).first();
    return respuesta(200, { saldo: Math.round(yo.saldo * 10) / 10, plantilla: await plantillaDe(env, u.uid) });
  }

  if (ruta === 'alinear' && request.method === 'POST') {
    const c = await leerCuerpo(request);
    const jornadas = (await estatico(request, env, 'jornadas.json')) || [];
    const jornada = jornadas.find((j) => j.torneo === c?.torneo);
    const plantilla = await plantillaDe(env, u.uid);
    const motivo = validarAlineacion({ jornada, circuito: c?.circuito, jugadores: c?.jugadores, capitan: c?.capitan, plantilla, ahora });
    if (motivo) return error(400, motivo);
    await db.prepare(`INSERT INTO alineaciones (uid, torneo, circuito, jugadores, capitan, actualizado) VALUES (?, ?, ?, ?, ?, ?)
      ON CONFLICT (uid, torneo, circuito) DO UPDATE SET jugadores = excluded.jugadores, capitan = excluded.capitan, actualizado = excluded.actualizado`)
      .bind(u.uid, c.torneo, c.circuito, JSON.stringify(c.jugadores), c.capitan || null, iso).run();
    return respuesta(200, { ok: true });
  }

  return error(404, 'No existe');
}
