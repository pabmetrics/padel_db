"""Gold: padeldb_score — nivel (PadelDB Score) y Momentum de cada jugador (11/12/2026).

Por qué (Pablo, 11/12/2026): «Forma reciente» (% de victorias en 8 semanas)
premia a quien juega más torneos, no distingue contra quién se gana y
castiga a los buenos que se saltan rondas. Este modelo mide la calidad de
cada partido, ajustada por el rival.

**PadelDB Score** — rating tipo Elo por jugador:
- Todos empiezan en 1500. La fuerza de una pareja es la media de sus dos
  jugadores; antes de cada partido se calcula la probabilidad esperada de
  victoria con la fórmula logística de Elo (`ESCALA`).
- El resultado del partido no es solo 1/0: mitad resultado, mitad margen.
  El margen sale del % de puntos ganados (Premier Padel, `fact_partido_stats`)
  y, si no hay estadística, del % de juegos (todas las categorías de padelapi).
  Ganar 6-0 6-0 a la pareja n.º 1 sube más que ganar 7-6 7-6 a la n.º 200.
- Los dos jugadores de un equipo suben o bajan lo mismo (`K` por partido),
  pero el Score es de cada jugador: un cambio de pareja se nota.
- Jugar más no da Score por sí mismo: un partido «esperado» apenas mueve
  nada, y una ronda que te saltas (bye) no es un partido.

**Momentum** — puntos de Score ganados o perdidos en los últimos
`N_MOMENTUM` partidos: rendimiento por encima o por debajo de lo esperado
contra esos rivales, con el mismo número de partidos para todos. Va con su
contexto: % de victorias, de juegos y de puntos en esos partidos. Se da por
jugador y, en `gold/padeldb_score_parejas`, por pareja (sus últimos partidos
juntos: en pádel la unidad es la pareja).

**Validación** — antes de cada partido se predice el ganador con el Score
del momento (sin mirar el futuro) y se compara con la semilla oficial en los
mismos partidos. Va a `gold/padeldb_score_validacion`. No se publica el
Score como «mejor que el ranking» si la validación no lo respalda.

Histórico: si existe `silver/fact_partido_historico/data.json` (temporadas
anteriores, aparte para no tocar las tablas de la temporada), se recorre
antes para que nadie empiece de cero.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
FACT_PARTIDO = REPO_ROOT / "silver" / "fact_partido" / "data.json"
FACT_HISTORICO = REPO_ROOT / "silver" / "fact_partido_historico" / "data.json"
FACT_STATS = REPO_ROOT / "silver" / "fact_partido_stats" / "data.json"
DIM_JUGADOR_ROOT = REPO_ROOT / "silver" / "dim_jugador"
GOLD_ROOT = REPO_ROOT / "gold" / "padeldb_score"
GOLD_VALIDACION = REPO_ROOT / "gold" / "padeldb_score_validacion"
GOLD_PAREJAS = REPO_ROOT / "gold" / "padeldb_score_parejas"

INICIAL = 1500.0
K = 48  # elegido con el backtest de 2026 (16-64): mejor acierto y Brier
ESCALA = 400.0
PESO_MARGEN = 0.5  # mitad margen, mitad resultado
PENDIENTE_PUNTOS = 12.0  # 55% de puntos ≈ 0,65 de «resultado»
PENDIENTE_JUEGOS = 6.0  # el % de juegos se separa más del 50% que el de puntos
# Peso del partido según el nivel del torneo: los circuitos FIP menores son casi
# un mundo aparte (pocos cruces con el top), y ganar allí inflaba el Score.
PESO_NIVEL = {"major": 1.0, "fip_finals": 1.0, "p1": 1.0, "p2": 0.9,
              "fip_platinum": 0.7, "fip_gold": 0.5, "fip_silver": 0.35, "fip_other": 0.35}
# Jugadores «provisionales» (como en la FIDE): con pocos partidos el Score se
# mueve más deprisa para llegar antes a su nivel real; a partir de
# PARTIDOS_PROVISIONAL, peso normal.
FACTOR_PROVISIONAL = 2.5
PARTIDOS_PROVISIONAL = 20
N_MOMENTUM = 10
MIN_PARTIDOS_PREDICCION = 5  # para validar: los cuatro jugadores con historia
MIN_PARTIDOS_PUBLICABLE = 15
MIN_PARTIDOS_PAREJA = 6  # Momentum de pareja: al menos 6 partidos juntos
DIAS_ACTIVO = 90
FUENTE_TXT = "padelapi.org + Premier Padel · PadelDB Score, elaboración propia"


def _latest_dir(root: Path) -> Path:
    dirs = sorted((p for p in root.glob("dt=*") if p.is_dir()), key=lambda p: p.name)
    if not dirs:
        raise SystemExit(f"No hay snapshots en {root}")
    return dirs[-1]


def _sexo_por_jugador() -> dict[str, str]:
    rows = json.loads((_latest_dir(DIM_JUGADOR_ROOT) / "data.json").read_text(encoding="utf-8"))
    return {r["jugador_id"]: r["sexo"] for r in rows}


def _puntos_por_equipo(stats: list[dict]) -> dict[tuple[str, frozenset[str]], tuple[int, int]]:
    """(fecha, jugadores del equipo) -> (puntos ganados, jugados) del partido entero."""
    out = {}
    for r in stats:
        if r.get("bloque") != "partido" or r.get("stats_vacias") or not r.get("puntos_totales_jugados"):
            continue
        out[(r["fecha"], frozenset((r["jugador_1_id"], r["jugador_2_id"])))] = (
            r["puntos_totales_ganados"], r["puntos_totales_jugados"])
    return out


def _equipo(m: dict, i: int) -> list[tuple[str, str]]:
    out = []
    for j in (1, 2):
        slot = m.get(f"equipo_{i}_jugador_{j}") or {}
        if slot.get("jugador_id"):
            out.append((slot["jugador_id"], slot.get("nombre_padelapi") or slot["jugador_id"]))
    return out


def esperado(r_a: float, r_b: float) -> float:
    return 1 / (1 + 10 ** ((r_b - r_a) / ESCALA))


def resultado(gana: bool, cuota: float | None, pendiente: float) -> float:
    """Mitad resultado (1/0), mitad margen: la cuota de puntos o juegos pasada por una logística."""
    if cuota is None:
        return 1.0 if gana else 0.0
    margen = 1 / (1 + math.exp(-pendiente * (cuota - 0.5)))
    return PESO_MARGEN * margen + (1 - PESO_MARGEN) * (1.0 if gana else 0.0)


def calcular(partidos: list[dict], puntos: dict, desde_validacion: str | None = None) -> tuple[dict, list[dict]]:
    """Recorre los partidos en orden. Devuelve (estado por jugador, predicciones para validar)."""
    rating: dict[str, float] = defaultdict(lambda: INICIAL)
    hist: dict[str, list[dict]] = defaultdict(list)
    hist_pareja: dict[frozenset[str], list[dict]] = defaultdict(list)
    nombres: dict[str, str] = {}
    predicciones: list[dict] = []

    for m in sorted(partidos, key=lambda m: (m["fecha"], m.get("partido_id", ""))):
        a, b = _equipo(m, 1), _equipo(m, 2)
        if len(a) != 2 or len(b) != 2 or m.get("ganador") not in ("team_1", "team_2"):
            continue
        j1, j2 = m.get("juegos_equipo_1") or 0, m.get("juegos_equipo_2") or 0
        if j1 + j2 == 0:
            continue
        ids_a, ids_b = [x for x, _ in a], [x for x, _ in b]
        for x, n in a + b:
            nombres[x] = n
        ra = sum(rating[x] for x in ids_a) / 2
        rb = sum(rating[x] for x in ids_b) / 2
        ea = esperado(ra, rb)
        gana_a = m["ganador"] == "team_1"

        if (desde_validacion is None or m["fecha"] >= desde_validacion) and min(
                len(hist[x]) for x in ids_a + ids_b) >= MIN_PARTIDOS_PREDICCION:
            s1, s2 = m.get("semilla_equipo_1"), m.get("semilla_equipo_2")
            predicciones.append({
                "fecha": m["fecha"], "prob_equipo_1": ea, "gana_equipo_1": gana_a,
                "semilla_acierta": (s1 < s2) == gana_a if (s1 and s2) else None,
            })

        pts = puntos.get((m["fecha"], frozenset(ids_a)))
        if pts and pts[1]:
            cuota, pendiente, cuota_puntos = pts[0] / pts[1], PENDIENTE_PUNTOS, pts
        else:
            cuota, pendiente, cuota_puntos = j1 / (j1 + j2), PENDIENTE_JUEGOS, None
        delta = K * PESO_NIVEL.get(m.get("torneo_nivel_padelapi"), 0.5) * (resultado(gana_a, cuota, pendiente) - ea)
        # Factor provisional por equipo: el del jugador con menos partidos del equipo.
        def factor(ids: list[str]) -> float:
            n = min(len(hist[x]) for x in ids)
            return 1 + (FACTOR_PROVISIONAL - 1) * max(0.0, 1 - n / PARTIDOS_PROVISIONAL)

        for ids, signo, gana, jg, jp, pt in (
            (ids_a, 1, gana_a, j1, j2, cuota_puntos),
            (ids_b, -1, not gana_a, j2, j1, (pts[1] - pts[0], pts[1]) if cuota_puntos else None),
        ):
            f = factor(ids)
            hist_pareja[frozenset(ids)].append({
                "fecha": m["fecha"], "delta": signo * delta * f, "gana": gana,
                "juegos": (jg, jg + jp), "puntos": (pt[0], pt[1]) if pt else None,
            })
            for x in ids:
                rating[x] += signo * delta * f
                hist[x].append({
                    "fecha": m["fecha"], "delta": signo * delta * f, "gana": gana,
                    "juegos": (jg, jg + jp), "puntos": (pt[0], pt[1]) if pt else None,
                })
    estado = {x: {"score": rating[x], "historial": hist[x], "nombre": nombres[x]} for x in hist}
    estado["__parejas__"] = dict(hist_pareja)  # type: ignore[assignment]
    return estado, predicciones


def validacion(predicciones: list[dict], hoy: date) -> dict[str, Any]:
    def resumen(ps: list[dict]) -> dict[str, Any]:
        if not ps:
            return {"partidos": 0}
        con_semilla = [p for p in ps if p["semilla_acierta"] is not None]
        acierta = lambda p: (p["prob_equipo_1"] > 0.5) == p["gana_equipo_1"]  # noqa: E731
        return {
            "partidos": len(ps),
            "acierto_score_pct": round(100 * sum(map(acierta, ps)) / len(ps), 1),
            "brier": round(sum((p["prob_equipo_1"] - p["gana_equipo_1"]) ** 2 for p in ps) / len(ps), 4),
            "partidos_con_semilla": len(con_semilla),
            "acierto_score_con_semilla_pct": round(100 * sum(map(acierta, con_semilla)) / len(con_semilla), 1) if con_semilla else None,
            "acierto_semilla_pct": round(100 * sum(p["semilla_acierta"] for p in con_semilla) / len(con_semilla), 1) if con_semilla else None,
        }
    limite = (hoy - timedelta(days=56)).isoformat()
    return {
        "fecha_dato": hoy.isoformat(),
        "temporada": resumen(predicciones),
        "ultimas_8_semanas": resumen([p for p in predicciones if p["fecha"] >= limite]),
        "parametros": {"K": K, "escala": ESCALA, "peso_margen": PESO_MARGEN, "n_momentum": N_MOMENTUM},
    }


def ultimos(h: list[dict]) -> dict[str, Any]:
    """Momentum y contexto de los últimos N_MOMENTUM partidos de un historial."""
    ult = h[-N_MOMENTUM:]
    con_puntos = [p["puntos"] for p in ult if p["puntos"]]
    juegos_g = sum(p["juegos"][0] for p in ult)
    juegos_t = sum(p["juegos"][1] for p in ult)
    return {
        "momentum": round(sum(p["delta"] for p in ult), 1),
        "momentum_partidos": len(ult),
        "momentum_desde": ult[0]["fecha"],
        "victorias_ult": sum(p["gana"] for p in ult),
        "pct_victorias_ult": round(100 * sum(p["gana"] for p in ult) / len(ult), 1),
        "pct_juegos_ult": round(100 * juegos_g / juegos_t, 1) if juegos_t else None,
        "pct_puntos_ult": round(100 * sum(g for g, _ in con_puntos) / sum(t for _, t in con_puntos), 1)
        if len(con_puntos) >= (len(ult) + 1) // 2 else None,
        "partidos_con_puntos_ult": len(con_puntos),
    }


def filas_parejas(estado: dict, sexo_por_jugador: dict[str, str], hoy: date) -> list[dict]:
    """Una fila por pareja con partidos juntos: Momentum de sus últimos partidos juntos."""
    limite_activo = (hoy - timedelta(days=DIAS_ACTIVO)).isoformat()
    rows = []
    for par, h in estado["__parejas__"].items():
        a, b = sorted(par, key=lambda x: -estado[x]["score"])
        rows.append({
            "fecha_dato": hoy.isoformat(),
            "jugador_1_id": a, "jugador_2_id": b,
            "pareja": f"{estado[a]['nombre']} / {estado[b]['nombre']}",
            "sexo": sexo_por_jugador.get(a),
            "score_pareja": round((estado[a]["score"] + estado[b]["score"]) / 2),
            "partidos_juntos": len(h),
            "ultimo_partido": h[-1]["fecha"],
            **ultimos(h),
            "fuente_txt": FUENTE_TXT,
            "publicable": len(h) >= MIN_PARTIDOS_PAREJA and h[-1]["fecha"] >= limite_activo,
        })
    rows.sort(key=lambda r: (r["sexo"] or "", -r["momentum"]))
    return rows


def filas_jugadores(estado: dict, sexo_por_jugador: dict[str, str], hoy: date) -> list[dict]:
    rows = []
    limite_activo = (hoy - timedelta(days=DIAS_ACTIVO)).isoformat()
    for x, e in estado.items():
        if x == "__parejas__":
            continue
        h = e["historial"]
        rows.append({
            "fecha_dato": hoy.isoformat(),
            "jugador_id": x,
            "jugador_nombre": e["nombre"],
            "sexo": sexo_por_jugador.get(x),
            "score": round(e["score"]),
            "partidos": len(h),
            "ultimo_partido": h[-1]["fecha"],
            **ultimos(h),
            "fuente_txt": FUENTE_TXT,
            "publicable": len(h) >= MIN_PARTIDOS_PUBLICABLE and h[-1]["fecha"] >= limite_activo,
        })
    for sexo in ("M", "F"):
        pub = sorted((r for r in rows if r["sexo"] == sexo and r["publicable"]), key=lambda r: -r["score"])
        for i, r in enumerate(pub, 1):
            r["puesto_score"] = i
    rows.sort(key=lambda r: (r["sexo"] or "", -r["score"]))
    return rows


def build(hoy: date | None = None) -> Path:
    hoy = hoy or date.today()
    partidos = json.loads(FACT_PARTIDO.read_text(encoding="utf-8"))
    desde_temporada = min(m["fecha"] for m in partidos)
    if FACT_HISTORICO.exists():
        partidos = json.loads(FACT_HISTORICO.read_text(encoding="utf-8")) + partidos
    puntos = _puntos_por_equipo(json.loads(FACT_STATS.read_text(encoding="utf-8"))) if FACT_STATS.exists() else {}

    estado, predicciones = calcular(partidos, puntos, desde_validacion=desde_temporada)
    sexos = _sexo_por_jugador()
    rows = filas_jugadores(estado, sexos, hoy)
    parejas = filas_parejas(estado, sexos, hoy)

    out_dir = GOLD_ROOT / f"fecha_dato={hoy.isoformat()}"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "data.json"
    out_file.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")

    par_dir = GOLD_PAREJAS / f"fecha_dato={hoy.isoformat()}"
    par_dir.mkdir(parents=True, exist_ok=True)
    (par_dir / "data.json").write_text(json.dumps(parejas, indent=2, ensure_ascii=False), encoding="utf-8")

    val = validacion(predicciones, hoy)
    val_dir = GOLD_VALIDACION / f"fecha_dato={hoy.isoformat()}"
    val_dir.mkdir(parents=True, exist_ok=True)
    (val_dir / "data.json").write_text(json.dumps(val, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"padeldb_score: {len(rows)} jugadores ({sum(r['publicable'] for r in rows)} publicables)")
    for sexo in ("M", "F"):
        top = [r for r in rows if r["sexo"] == sexo and r.get("puesto_score", 99) <= 3]
        print(f"  {sexo}: " + ", ".join(f"{r['jugador_nombre']} {r['score']}" for r in top))
    t = val["temporada"]
    print(f"  validación: acierta {t.get('acierto_score_pct')}% ({t['partidos']} partidos); con semilla: "
          f"Score {t.get('acierto_score_con_semilla_pct')}% vs semilla {t.get('acierto_semilla_pct')}%")
    print(f"-> {out_file.relative_to(REPO_ROOT)}")
    return out_file


if __name__ == "__main__":
    build()
