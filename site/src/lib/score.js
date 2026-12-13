// PadelDB Score, parejas, predicciones y validación (los escribe transform/export_web.py).
import fs from 'node:fs';
import path from 'node:path';
import { leer, fechaDe } from './datos.js';

const DIR = path.join(process.cwd(), 'public', 'datos');

export const SEXOS = [['M', 'men', 'Masculino'], ['F', 'women', 'Femenino']];

export function jugadores() {
  const filas = leer('padeldb_score');
  // Puesto en el ranking oficial (top 100 de la última semana), por jugador_id
  const oficial = new Map(leer('ranking_semana').map((r) => [r.jugador_id, r.posicion]));
  return filas.map((r) => ({ ...r, puesto_oficial: oficial.get(r.jugador_id) ?? null }));
}

export function topJugadores(sexo, n = 10) {
  return jugadores()
    .filter((r) => r.sexo === sexo)
    .sort((a, b) => a.puesto_score - b.puesto_score)
    .slice(0, n);
}

// Parejas que siguen jugando juntas: último partido en los 90 días anteriores al dato.
export function parejasActivas(sexo) {
  const filas = leer('padeldb_score_parejas');
  const fecha = fechaDe('padeldb_score_parejas');
  const limite = new Date(fecha);
  limite.setDate(limite.getDate() - 90);
  const recientes = filas.filter((r) => r.sexo === sexo && new Date(r.ultimo_partido) >= limite);
  // Si un jugador ha cambiado de pareja, solo cuenta la última con la que ha jugado.
  const ultima = new Map();
  for (const r of recientes) for (const j of [r.jugador_1_id, r.jugador_2_id]) {
    if (!ultima.has(j) || r.ultimo_partido > ultima.get(j)) ultima.set(j, r.ultimo_partido);
  }
  return recientes
    .filter((r) => r.ultimo_partido >= ultima.get(r.jugador_1_id) && r.ultimo_partido >= ultima.get(r.jugador_2_id))
    .sort((a, b) => b.score_pareja - a.score_pareja);
}

export function predicciones() {
  return leer('padeldb_prediccion');
}

// Matriz «si se cruzaran hoy»: parejas ordenadas por Score y prob[i][j] = P(fila gana a columna).
export function matriz(categoria) {
  const filas = predicciones().filter((r) => r.tipo === 'si_se_cruzaran_hoy' && r.categoria === categoria);
  const score = new Map(leer('padeldb_score_parejas').map((r) => [r.pareja, r.score_pareja]));
  const corta = new Map();
  const nombres = [];
  for (const r of filas) {
    for (const [n, c] of [[r.pareja_1, r.pareja_1_corta], [r.pareja_2, r.pareja_2_corta]]) {
      if (!corta.has(n)) { corta.set(n, c); nombres.push(n); }
    }
  }
  nombres.sort((a, b) => (score.get(b) ?? 0) - (score.get(a) ?? 0));
  const p = new Map();
  for (const r of filas) {
    p.set(`${r.pareja_1}|${r.pareja_2}`, r);
    p.set(`${r.pareja_2}|${r.pareja_1}`, { ...r, prob_equipo_1: 1 - r.prob_equipo_1, prob_score: 1 - r.prob_score, ajuste_f2f: -r.ajuste_f2f });
  }
  return {
    parejas: nombres.map((n) => ({ nombre: n, corta: corta.get(n), score: score.get(n) ?? null })),
    celda: (a, b) => p.get(`${a}|${b}`) ?? null,
  };
}

// El duelo entre las dos mejores parejas actuales de un circuito.
export function duelo(categoria) {
  const m = matriz(categoria);
  if (m.parejas.length < 2) return null;
  const [a, b] = m.parejas;
  return { a, b, ...m.celda(a.nombre, b.nombre) };
}

export function cuadro() {
  return predicciones().filter((r) => r.tipo === 'cuadro');
}

export function validacion() {
  const f = path.join(DIR, 'padeldb_validacion.json');
  return fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : null;
}

// Porcentaje redondeado de forma que las dos partes sumen 100.
export function pcts(p) {
  const a = Math.round(100 * p);
  return [a, 100 - a];
}

// Fichas de jugador e insignias (transform/build_gold_padeldb_fichas.py).
export const ICONOS = {
  numero_uno: '👑', en_llamas: '🔥', rey_saque: '🎯', ladron: '🥷', remontador: '🔄',
  hielo: '🧊', racha: '⚡', maratoniano: '🏃', expres: '⏱️',
};
export const MEDALLA = { 1: 'oro', 2: 'plata', 3: 'bronce' };

export function slug(nombre) {
  return nombre.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
}

export function fichas() {
  const oficial = new Map(leer('ranking_semana').map((r) => [r.jugador_id, r.posicion]));
  return leer('padeldb_fichas').map((r) => ({ ...r, slug: slug(r.jugador_nombre), puesto_oficial: oficial.get(r.jugador_id) ?? null }));
}

export function catalogoInsignias() {
  const f = path.join(DIR, 'padeldb_insignias.json');
  return fs.existsSync(f) ? JSON.parse(fs.readFileSync(f, 'utf8')) : [];
}

// Podio de una insignia en un circuito: [{ puesto, valor_txt, ficha }]
export function podio(todas, clave, sexo) {
  const out = [];
  for (const f of todas) {
    if (f.sexo !== sexo) continue;
    for (const i of f.insignias) if (i.clave === clave) out.push({ ...i, ficha: f });
  }
  return out.sort((a, b) => a.puesto - b.puesto || a.ficha.puesto_score - b.ficha.puesto_score);
}

export function bandera(iso) {
  if (!iso || iso.length !== 2) return '';
  return String.fromCodePoint(...[...iso.toUpperCase()].map((c) => 0x1f1a5 + c.charCodeAt(0)));
}

export function iniciales(nombre) {
  const p = nombre.split(' ').filter(Boolean);
  return ((p[0]?.[0] ?? '') + (p[1]?.[0] ?? '')).toUpperCase();
}
