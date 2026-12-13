// «Gánale al modelo»: la afición elige ganadores y compite contra el PadelDB Score.
//
// Partidos: /porra/actual.json (transform/build_porra.py), con la probabilidad del
// modelo congelada antes de cada partido y el `cierre` (hora oficial de inicio, UTC).
//
// Sin cuentas ni datos personales: el navegador genera un identificador aleatorio
// (uid) y la persona elige un alias público. Votos en KV (binding ADHOC_KV, prefijo
// «porra:»), una clave por persona y torneo. Los votos van también en los metadatos
// de la clave, así la clasificación sale de list() sin leer clave a clave.
//
//   GET  /api/porra?uid=…            → { torneo, alias, votos }
//   POST /api/porra  { uid, alias, votos: { id: 1|2 } }
//   GET  /api/porra/clasificacion    → { participantes, modelo, aficion, ranking, por_partido }

import { ipCliente } from './ip.js';

const PREFIJO = 'porra:v:';
const UID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const MAX_BYTES = 8192;
const CACHE_S = 300; // la clasificación se recalcula como mucho cada 5 minutos
const TOP = 100;
const RESERVADOS = ['padeldb', 'padel db', 'modelo', 'el modelo', 'admin', 'administrador', 'moderador'];

// Límites por IP (bindings de Rate Limiting de Workers, en wrangler.jsonc). Si un binding
// no está configurado, no limita: así un despliegue sin él no rompe la porra.
async function dentroDelLimite(limite, clave) {
  if (!limite?.limit || !clave) return true;
  try { return (await limite.limit({ key: clave })).success; } catch { return true; }
}

function respuesta(estado, cuerpo, extra = {}) {
  return new Response(JSON.stringify(cuerpo), {
    status: estado,
    headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', 'x-robots-tag': 'noindex', ...extra },
  });
}

// Alias público: 3-20 caracteres, letras (con tildes), números, espacio, punto, guion y guion bajo.
export function limpiarAlias(alias) {
  const a = String(alias ?? '').normalize('NFC').replace(/\s+/g, ' ').trim();
  if (!/^[\p{L}\p{N} ._-]{3,20}$/u.test(a)) return null;
  // nadie puede hacerse pasar por la marca o por el modelo
  return RESERVADOS.includes(a.toLowerCase().replace(/[._-]+/g, ' ').replace(/\s+/g, ' ').trim()) ? null : a;
}

// Votos en texto compacto para los metadatos: «19249:1,19250:2».
export function compactar(votos) {
  return Object.entries(votos).map(([id, p]) => `${id}:${p}`).join(',');
}
export function descompactar(txt) {
  const out = {};
  for (const par of (txt || '').split(',')) {
    const [id, p] = par.split(':');
    if (id && (p === '1' || p === '2')) out[id] = Number(p);
  }
  return out;
}

// Une los votos guardados con los nuevos: solo cambian los partidos aún abiertos.
export function fusionar(guardados, nuevos, partidos, ahora) {
  const abiertos = new Map(partidos.filter((p) => p.prob_modelo != null && p.cierre && Date.parse(p.cierre) > ahora).map((p) => [p.id, p]));
  const out = { ...guardados };
  if (!nuevos || typeof nuevos !== 'object' || Array.isArray(nuevos)) return out;
  for (const [id, eleccion] of Object.entries(nuevos)) {
    if (!abiertos.has(id)) continue;
    if (eleccion === 1 || eleccion === 2) out[id] = eleccion;
    else if (eleccion === 0 || eleccion === null) delete out[id];
  }
  return out;
}

// Clasificación: aciertos de cada persona y del modelo en los mismos partidos.
export function clasificar(personas, partidos) {
  const cuentan = new Map(partidos.filter((p) => p.prob_modelo != null && p.ganador && !p.anulado).map((p) => [p.id, p]));
  const porPartido = {};
  for (const p of partidos) if (p.prob_modelo != null) porPartido[p.id] = [0, 0];
  const filas = [];
  for (const { alias, votos } of personas) {
    let votados = 0, aciertos = 0, modelo = 0;
    for (const [id, eleccion] of Object.entries(votos)) {
      if (porPartido[id]) porPartido[id][eleccion - 1] += 1;
      const p = cuentan.get(id);
      if (!p) continue;
      votados += 1;
      if (eleccion === p.ganador) aciertos += 1;
      if ((p.prob_modelo >= 0.5 ? 1 : 2) === p.ganador) modelo += 1;
    }
    if (votados) filas.push({ alias, votados, aciertos, modelo, diferencia: aciertos - modelo });
  }
  filas.sort((a, b) => b.aciertos - a.aciertos || b.diferencia - a.diferencia || a.votados - b.votados || a.alias.localeCompare(b.alias));
  let puesto = 0, previo = null;
  filas.forEach((f, i) => {
    const clave = `${f.aciertos}|${f.diferencia}|${f.votados}`;
    if (clave !== previo) { puesto = i + 1; previo = clave; }
    f.puesto = puesto;
  });
  const jugados = [...cuentan.values()];
  const modeloTotal = jugados.filter((p) => (p.prob_modelo >= 0.5 ? 1 : 2) === p.ganador).length;
  const votadosTotal = filas.reduce((s, f) => s + f.votados, 0);
  const aciertosTotal = filas.reduce((s, f) => s + f.aciertos, 0);
  return {
    participantes: filas.length,
    modelo: { partidos: jugados.length, aciertos: modeloTotal },
    aficion: { votos: votadosTotal, aciertos: aciertosTotal },
    le_ganan: filas.filter((f) => f.diferencia > 0).length,
    ranking: filas.slice(0, TOP),
    por_partido: porPartido,
  };
}

async function partidosActuales(request, env) {
  const r = await env.ASSETS.fetch(new Request(new URL('/porra/actual.json', request.url)));
  return r.ok ? r.json() : null;
}

async function leerPersonas(env, torneo) {
  const personas = [];
  let cursor;
  do {
    const pagina = await env.ADHOC_KV.list({ prefix: `${PREFIJO}${torneo}:`, cursor });
    for (const k of pagina.keys) if (k.metadata) personas.push({ alias: k.metadata.a, votos: descompactar(k.metadata.v) });
    cursor = pagina.list_complete ? null : pagina.cursor;
  } while (cursor);
  return personas;
}

export async function atenderPorra(request, env, ctx) {
  const url = new URL(request.url);
  const datos = await partidosActuales(request, env);
  if (!datos) return respuesta(404, { error: 'No hay ningún torneo en juego' });
  const torneo = datos.torneo;

  if (url.pathname.replace(/\/$/, '') === '/api/porra/clasificacion') {
    if (request.method !== 'GET') return respuesta(405, { error: 'Método no permitido' });
    const cache = caches.default;
    const clave = new Request(`${url.origin}/api/porra/clasificacion?t=${torneo}&v=${encodeURIComponent(datos.actualizado || '')}`);
    const guardada = await cache.match(clave);
    if (guardada) return guardada;
    const cuerpo = { torneo, ...clasificar(await leerPersonas(env, torneo), datos.partidos) };
    const r = new Response(JSON.stringify(cuerpo), {
      headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': `public, max-age=${CACHE_S}`, 'x-robots-tag': 'noindex' },
    });
    ctx?.waitUntil?.(cache.put(clave, r.clone()));
    return r;
  }

  if (request.method === 'GET') {
    const uid = url.searchParams.get('uid') || '';
    if (!UID.test(uid)) return respuesta(400, { error: 'uid no válido' });
    const guardado = await env.ADHOC_KV.get(`${PREFIJO}${torneo}:${uid}`, 'json');
    return respuesta(200, { torneo, alias: guardado?.alias ?? null, votos: guardado?.votos ?? {} });
  }

  if (request.method === 'POST') {
    const ip = await ipCliente(request, env);
    if (!(await dentroDelLimite(env.PORRA_LIMITE, ip))) return respuesta(429, { error: 'Demasiados intentos, espera un minuto' }, { 'retry-after': '60' });
    if (Number(request.headers.get('content-length') || 0) > MAX_BYTES) return respuesta(413, { error: 'Demasiado grande' });
    const texto = await request.text();
    if (new TextEncoder().encode(texto).length > MAX_BYTES) return respuesta(413, { error: 'Demasiado grande' });
    let cuerpo;
    try { cuerpo = JSON.parse(texto); } catch { return respuesta(400, { error: 'JSON no válido' }); }
    if (!UID.test(cuerpo?.uid || '')) return respuesta(400, { error: 'uid no válido' });
    const alias = limpiarAlias(cuerpo.alias);
    if (!alias) return respuesta(400, { error: 'El alias debe tener de 3 a 20 letras o números' });
    const clave = `${PREFIJO}${torneo}:${cuerpo.uid}`;
    const previo = await env.ADHOC_KV.get(clave, 'json');
    const guardado = previo || { votos: {} };
    const votos = fusionar(guardado.votos, cuerpo.votos, datos.partidos, Date.now());
    // sin votos no se guarda nada; y si no cambia nada, tampoco (KV tiene escrituras limitadas)
    if (!previo && !Object.keys(votos).length) return respuesta(400, { error: 'Elige al menos un partido abierto' });
    if (previo && previo.alias === alias && compactar(previo.votos) === compactar(votos)) return respuesta(200, { torneo, alias, votos });
    if (!previo && !(await dentroDelLimite(env.PORRA_ALTAS, ip))) return respuesta(429, { error: 'Demasiadas participaciones nuevas desde esta conexión' }, { 'retry-after': '60' });
    const valor = { alias, votos, actualizado: new Date().toISOString() };
    await env.ADHOC_KV.put(clave, JSON.stringify(valor), { metadata: { a: alias, v: compactar(votos) } });
    return respuesta(200, { torneo, alias, votos });
  }

  return respuesta(405, { error: 'Método no permitido' }, { allow: 'GET, POST' });
}
