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

**Predicción (Score + F2F)** — la probabilidad de victoria del Score,
corregida con el cara a cara: en los cruces anteriores entre sus jugadores
(jugador contra jugador, así vale aunque cambien de pareja), ¿quién ganó más
o menos de lo que decía el Score? Ese residuo se pondera por recencia (vida
media `F2F_VIDA_DIAS`) y se suma en escala logit con peso `F2F_BETA`. Se
ajustó con la primera mitad de 2026 y se probó en la segunda sin verla
(11/12/2026: Brier 0,1906 frente a 0,1963 del Score solo; en cruces
repetidos, 73,2% de acierto frente a 71,6%). Después se calibra la confianza
(`FACTOR_CONFIANZA`) y cada predicción marca si juega una pareja nueva. Va a `gold/padeldb_prediccion`:
primera ronda del próximo cuadro (si lo hay) y «si se cruzaran hoy» entre
las mejores parejas de cada circuito.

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
# Temporadas pasadas desde Premier Padel (marcador y puntos). padelapi, en el plan
# gratuito, oculta ganador y marcador de los partidos antiguos («hidden_free_plan»).
FACT_STATS_HISTORICO = REPO_ROOT / "silver" / "fact_partido_stats_historico" / "data.json"
DIM_JUGADOR_ROOT = REPO_ROOT / "silver" / "dim_jugador"
GOLD_ROOT = REPO_ROOT / "gold" / "padeldb_score"
GOLD_VALIDACION = REPO_ROOT / "gold" / "padeldb_score_validacion"
GOLD_PAREJAS = REPO_ROOT / "gold" / "padeldb_score_parejas"

INICIAL = 1500.0
K = 64  # backtest 2025-2026 con histórico Premier Padel (32-128): mejor acierto con semilla sin pasarse
ESCALA = 400.0
PESO_MARGEN = 0.5  # mitad margen, mitad resultado
PENDIENTE_PUNTOS = 12.0  # 55% de puntos ≈ 0,65 de «resultado»
PENDIENTE_JUEGOS = 6.0  # el % de juegos se separa más del 50% que el de puntos
# Peso del partido según el nivel del torneo: los circuitos FIP menores son casi
# un mundo aparte (pocos cruces con el top), y ganar allí inflaba el Score.
PESO_NIVEL = {"major": 1.0, "finals": 1.0, "fip_finals": 1.0, "p1": 1.0, "p2": 0.9,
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
GOLD_PREDICCION = REPO_ROOT / "gold" / "padeldb_prediccion"
FACT_CUADRO = REPO_ROOT / "silver" / "fact_cuadro_previo" / "data.json"
# Jugadores que ahora no compiten (sin motivo): fuera de «si se cruzaran hoy». Lo mantiene el editor.
NO_DISPONIBLES = REPO_ROOT / "data" / "manual" / "no_disponibles.csv"


def no_disponibles() -> set[str]:
    if not NO_DISPONIBLES.exists():
        return set()
    import csv
    with NO_DISPONIBLES.open(encoding="utf-8") as f:
        return {r["jugador_id"] for r in csv.DictReader(f) if r.get("jugador_id")}
F2F_VIDA_DIAS = 60  # vida media del peso de un cruce anterior
F2F_PRIOR = 0.5  # encoge el F2F cuando hay pocos cruces
F2F_BETA = 1.0  # peso del F2F en escala logit
N_PAREJAS_MATRIZ = 8
# Calibración (11/12/2026): el Elo salía prudente de más (decía 60% y pasaba el 66%).
# Multiplicar la confianza en escala logit, ajustado en la 1.ª mitad de 2026, bajó el
# Brier de la 2.ª mitad de 0,1906 a 0,1796 con el mismo acierto.
FACTOR_CONFIANZA = 1.6
# Parejas nuevas (Pablo, 11/12/2026): rinden algo por debajo de lo esperado en sus
# primeros partidos (−3/−4 puntos de probabilidad en 2026), pero penalizarlo no mejoró
# la predicción fuera de muestra. De momento solo se marca; revisar con el histórico.
PAREJA_NUEVA = 6  # menos partidos juntos que esto = «pareja nueva»  # «si se cruzaran hoy»: las 8 mejores parejas de cada circuito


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


def _nivel_por_slug(slug: str) -> str:
    if "major" in slug:
        return "major"
    if "finals" in slug:
        return "finals"
    if slug.endswith("-p1") or "-p1-" in slug:
        return "p1"
    return "p2"


def _completo(s1: list[int] | None, s2: list[int] | None) -> bool:
    """El ganador cerró dos sets (a 6 o más). Una retirada a medias no es un resultado."""
    s1, s2 = s1 or [], s2 or []
    sets = lambda a, b: sum(1 for x, y in zip(a, b) if x is not None and y is not None and x >= 6 and x > y)  # noqa: E731
    return max(sets(s1, s2), sets(s2, s1)) >= 2


def faltan_en_padelapi(stats: list[dict], partidos: list[dict]) -> list[dict]:
    """Partidos de Premier Padel posteriores al último día de padelapi: el torneo en curso.

    Mismos cuatro jugadores con un día de margen (las fechas de las dos fuentes
    pueden ir desfasadas por la zona horaria)."""
    def clave(m: dict) -> frozenset:
        return frozenset(x for i in (1, 2) for x, _ in _equipo(m, i))
    vistos = {(m["fecha"], clave(m)) for m in partidos}
    ultimo = max((m["fecha"] for m in partidos), default="")
    out = []
    for m in partidos_desde_stats(stats):
        if m["fecha"] <= ultimo:  # lo anterior (qualys, torneos que padelapi no trae) queda fuera: sin validar
            continue
        d, k = date.fromisoformat(m["fecha"]), clave(m)
        if not any(((d + timedelta(days=dd)).isoformat(), k) in vistos for dd in (-1, 0, 1)):
            out.append(m)
    return out


def con_ranking_del_momento(partidos: list[dict], stats: list[dict]) -> int:
    """Pone a cada partido de padelapi el ranking oficial de sus parejas en ese momento
    (media del doubles_rank de Premier Padel), buscando el mismo partido en las stats:
    mismas dos parejas con un día de margen. Solo para validar contra el ranking en
    todos los partidos de Premier Padel, no solo en los que tienen semilla (14/12/2026)."""
    indice: dict[tuple[frozenset, frozenset], list[tuple[date, float, float]]] = defaultdict(list)
    for m in partidos_desde_stats(stats):
        r1, r2 = m.get("ranking_equipo_1"), m.get("ranking_equipo_2")
        if r1 and r2:
            a, b = frozenset(x for x, _ in _equipo(m, 1)), frozenset(x for x, _ in _equipo(m, 2))
            indice[(a, b)].append((date.fromisoformat(m["fecha"]), r1, r2))
            indice[(b, a)].append((date.fromisoformat(m["fecha"]), r2, r1))
    n = 0
    for m in partidos:
        if m.get("ranking_equipo_1"):
            continue
        a, b = frozenset(x for x, _ in _equipo(m, 1)), frozenset(x for x, _ in _equipo(m, 2))
        d = date.fromisoformat(m["fecha"])
        cands = [c for c in indice.get((a, b), []) if abs((c[0] - d).days) <= 1]
        if cands:
            _, m["ranking_equipo_1"], m["ranking_equipo_2"] = min(cands, key=lambda c: abs((c[0] - d).days))
            n += 1
    return n


def partidos_desde_stats(filas: list[dict]) -> list[dict]:
    """Partidos en el formato de fact_partido a partir de fact_partido_stats (una fila por equipo)."""
    por_partido: dict[str, dict[int, dict]] = defaultdict(dict)
    for r in filas:
        if r.get("bloque") == "partido":
            por_partido[r["partido_id"]][r["equipo"]] = r
    out = []
    for pid, eq in por_partido.items():
        if set(eq) != {1, 2} or not all(eq[n].get("jugador_1_id") and eq[n].get("jugador_2_id") for n in (1, 2)):
            continue
        j1, j2 = sum(eq[1].get("juegos_por_set") or []), sum(eq[2].get("juegos_por_set") or [])
        if eq[1]["gana"] == eq[2]["gana"] or j1 + j2 == 0 or not _completo(eq[1].get("juegos_por_set"), eq[2].get("juegos_por_set")):
            continue
        jug = lambda r, k: {"jugador_id": r[f"jugador_{k}_id"], "nombre_padelapi": r.get(f"jugador_{k}_nombre_fuente")}  # noqa: E731
        out.append({
            "partido_id": pid, "fecha": eq[1]["fecha"], "torneo_nivel_padelapi": _nivel_por_slug(eq[1].get("torneo_slug", "")),
            "equipo_1_jugador_1": jug(eq[1], 1), "equipo_1_jugador_2": jug(eq[1], 2),
            "equipo_2_jugador_1": jug(eq[2], 1), "equipo_2_jugador_2": jug(eq[2], 2),
            "ganador": "team_1" if eq[1]["gana"] else "team_2",
            "juegos_equipo_1": j1, "juegos_equipo_2": j2,
            "semilla_equipo_1": eq[1].get("semilla"), "semilla_equipo_2": eq[2].get("semilla"),
            "ranking_equipo_1": eq[1].get("ranking_pareja"), "ranking_equipo_2": eq[2].get("ranking_pareja"),
        })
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
    registro: list[dict] = []  # todos los partidos con la previsión previa (para el F2F)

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
            r1, r2 = m.get("ranking_equipo_1"), m.get("ranking_equipo_2")
            predicciones.append({
                "fecha": m["fecha"], "prob_equipo_1": ea, "gana_equipo_1": gana_a,
                "semilla_acierta": (s1 < s2) == gana_a if (s1 and s2) else None,
                # ranking oficial del momento (media de la pareja); con empate no hay favorito
                "ranking_acierta": (r1 < r2) == gana_a if (r1 and r2 and r1 != r2) else None,
            })

        registro.append({"fecha": m["fecha"], "a": frozenset(ids_a), "b": frozenset(ids_b), "ea": ea,
                         "gana_a": gana_a, "semillas": (m.get("semilla_equipo_1"), m.get("semilla_equipo_2")),
                         "rankings": (m.get("ranking_equipo_1"), m.get("ranking_equipo_2")),
                         "validable": min(len(hist[x]) for x in ids_a + ids_b) >= MIN_PARTIDOS_PREDICCION})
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
    estado["__registro__"] = registro  # type: ignore[assignment]
    return estado, predicciones


def _logit(p: float) -> float:
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


def _clave_cruce(x: str, y: str) -> tuple[tuple[str, str], int]:
    """Clave jugador contra jugador y signo (+1 si x es el primero de la clave)."""
    return ((x, y), 1) if x < y else ((y, x), -1)


def _f2f(cruces: dict, ids_a, ids_b, dia: date) -> tuple[float, int]:
    """Residuo medio de los cruces previos de los jugadores de A contra los de B, ponderado por recencia."""
    num = den = 0.0
    n = 0
    for x in ids_a:
        for y in ids_b:
            clave, signo = _clave_cruce(x, y)
            for f, res in cruces.get(clave, ()):
                w = 0.5 ** ((dia - f).days / F2F_VIDA_DIAS)
                num += w * res * signo
                den += w
                n += 1
    return num / (den + F2F_PRIOR), n


def con_f2f(prob_score: float, ajuste: float) -> float:
    return 1 / (1 + math.exp(-FACTOR_CONFIANZA * (_logit(prob_score) + F2F_BETA * ajuste)))


def recorrer_f2f(registro: list[dict]) -> tuple[list[tuple[float, int]], dict]:
    """F2F previo de cada partido (sin mirar el suyo) y el historial final de cruces."""
    cruces: dict[tuple[str, str], list[tuple[date, float]]] = defaultdict(list)
    previos = []
    for r in registro:
        dia = date.fromisoformat(r["fecha"])
        previos.append(_f2f(cruces, r["a"], r["b"], dia))
        residuo = (1.0 if r["gana_a"] else 0.0) - r["ea"]
        for x in r["a"]:
            for y in r["b"]:
                clave, signo = _clave_cruce(x, y)
                cruces[clave].append((dia, residuo * signo))
    return previos, cruces


def validacion_prediccion(registro: list[dict], desde: str, hoy: date | None = None) -> dict[str, Any]:
    previos, _ = recorrer_f2f(registro)
    filas = [(r, f) for r, f in zip(registro, previos) if r["validable"] and r["fecha"] >= desde]
    if not filas:
        return {"partidos": 0}

    def medir(sub):
        n = len(sub)
        y = [r["gana_a"] for r, _ in sub]
        p0 = [r["ea"] for r, _ in sub]
        p1 = [con_f2f(r["ea"], f[0]) for r, f in sub]
        return {
            "partidos": n,
            "acierto_prediccion_pct": round(100 * sum((p > 0.5) == g for p, g in zip(p1, y)) / n, 1),
            "acierto_score_pct": round(100 * sum((p > 0.5) == g for p, g in zip(p0, y)) / n, 1),
            "brier_prediccion": round(sum((p - g) ** 2 for p, g in zip(p1, y)) / n, 4),
            "brier_score": round(sum((p - g) ** 2 for p, g in zip(p0, y)) / n, 4),
        }
    def contra_ranking(sub):
        # partidos con ranking oficial del momento y favorita clara (sin empate de ranking medio)
        sub = [(r, f) for r, f in sub if r.get("rankings") and all(r["rankings"]) and r["rankings"][0] != r["rankings"][1]]
        if not sub:
            return {"partidos": 0}
        out = medir(sub)
        out["acierto_ranking_pct"] = round(100 * sum((r["rankings"][0] < r["rankings"][1]) == r["gana_a"] for r, _ in sub) / len(sub), 1)
        return out

    limite = (hoy - timedelta(days=56)).isoformat() if hoy else None
    return {"todos": medir(filas), "cruces_repetidos": medir([(r, f) for r, f in filas if f[1] > 0]),
            "con_ranking": contra_ranking(filas),
            "con_ranking_ultimas_8_semanas": contra_ranking([(r, f) for r, f in filas if limite and r["fecha"] >= limite]),
            "parametros": {"vida_dias": F2F_VIDA_DIAS, "prior": F2F_PRIOR, "beta": F2F_BETA,
                           "factor_confianza": FACTOR_CONFIANZA}}


def predecir(estado: dict, cruces: dict, ids_a, ids_b, dia: date) -> dict[str, Any]:
    juntos = {frozenset(k): len(v) for k, v in estado.get("__parejas__", {}).items()}
    na, nb = juntos.get(frozenset(ids_a), 0), juntos.get(frozenset(ids_b), 0)
    ra = sum(estado[x]["score"] if x in estado else INICIAL for x in ids_a) / 2
    rb = sum(estado[x]["score"] if x in estado else INICIAL for x in ids_b) / 2
    p0 = esperado(ra, rb)
    ajuste, n = _f2f(cruces, ids_a, ids_b, dia)
    return {"prob_equipo_1": round(con_f2f(p0, ajuste), 3), "prob_score": round(p0, 3),
            "ajuste_f2f": round(ajuste, 3), "cruces_previos_jugadores": n,
            "partidos_juntos_1": na, "partidos_juntos_2": nb,
            "pareja_nueva": min(na, nb) < PAREJA_NUEVA}


def filas_prediccion(estado: dict, parejas: list[dict], hoy: date) -> list[dict]:
    _, cruces = recorrer_f2f(estado["__registro__"])
    nombre = lambda x: estado[x]["nombre"] if x in estado else x  # noqa: E731
    rows = []
    # 1) Primera ronda de los cuadros próximos (si los hay)
    cuadro = json.loads(FACT_CUADRO.read_text(encoding="utf-8")) if FACT_CUADRO.exists() else []
    proximos = [c for c in cuadro if c.get("fase") == "main" and (c.get("fecha_inicio_torneo") or "") >= hoy.isoformat()]
    for c in proximos:
        ids = [(c.get(f"equipo_{i}_jugador_{j}") or {}).get("jugador_id") for i in (1, 2) for j in (1, 2)]
        if not all(ids):
            continue
        a, b = ids[:2], ids[2:]
        rows.append({"tipo": "cuadro", "torneo": c["torneo_nombre"], "ronda": c.get("ronda_nombre"),
                     "categoria": c["categoria"], "pareja_1": " / ".join(map(nombre, a)),
                     "pareja_2": " / ".join(map(nombre, b)), **predecir(estado, cruces, a, b, hoy)})
    # 2) «Si se cruzaran hoy»: las mejores parejas actuales de cada circuito
    for sexo, categoria in (("M", "men"), ("F", "women")):
        actuales: dict[str, dict] = {}
        fuera = no_disponibles()
        for r in parejas:
            if r["sexo"] != sexo or not r["publicable"] or {r["jugador_1_id"], r["jugador_2_id"]} & fuera:
                continue
            for j in (r["jugador_1_id"], r["jugador_2_id"]):
                if j not in actuales or r["ultimo_partido"] > actuales[j]["ultimo_partido"]:
                    actuales[j] = r
        vigentes = {id(r): r for j, r in actuales.items() if actuales.get(r["jugador_1_id"]) is r
                    and actuales.get(r["jugador_2_id"]) is r}.values()
        mejores = sorted(vigentes, key=lambda r: -r["score_pareja"])[:N_PAREJAS_MATRIZ]
        for i, p1 in enumerate(mejores):
            for p2 in mejores[i + 1:]:
                a, b = [p1["jugador_1_id"], p1["jugador_2_id"]], [p2["jugador_1_id"], p2["jugador_2_id"]]
                rows.append({"tipo": "si_se_cruzaran_hoy", "categoria": categoria,
                             "pareja_1": p1["pareja"], "pareja_2": p2["pareja"],
                             **predecir(estado, cruces, a, b, hoy)})
    for r in rows:
        r.update({"fecha_dato": hoy.isoformat(), "fuente_txt": FUENTE_TXT})
    return rows


def validacion(predicciones: list[dict], hoy: date) -> dict[str, Any]:
    def resumen(ps: list[dict]) -> dict[str, Any]:
        if not ps:
            return {"partidos": 0}
        con_semilla = [p for p in ps if p["semilla_acierta"] is not None]
        con_ranking = [p for p in ps if p.get("ranking_acierta") is not None]
        acierta = lambda p: (p["prob_equipo_1"] > 0.5) == p["gana_equipo_1"]  # noqa: E731
        return {
            "partidos": len(ps),
            "acierto_score_pct": round(100 * sum(map(acierta, ps)) / len(ps), 1),
            "brier": round(sum((p["prob_equipo_1"] - p["gana_equipo_1"]) ** 2 for p in ps) / len(ps), 4),
            "partidos_con_semilla": len(con_semilla),
            "acierto_score_con_semilla_pct": round(100 * sum(map(acierta, con_semilla)) / len(con_semilla), 1) if con_semilla else None,
            "acierto_semilla_pct": round(100 * sum(p["semilla_acierta"] for p in con_semilla) / len(con_semilla), 1) if con_semilla else None,
            "partidos_con_ranking": len(con_ranking),
            "acierto_score_con_ranking_pct": round(100 * sum(map(acierta, con_ranking)) / len(con_ranking), 1) if con_ranking else None,
            "acierto_ranking_pct": round(100 * sum(p["ranking_acierta"] for p in con_ranking) / len(con_ranking), 1) if con_ranking else None,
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
        if x.startswith("__"):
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


def estado_actual() -> tuple[dict, list[dict], str, list[dict]]:
    """Recorre todo el historial. Devuelve (estado, predicciones, inicio de temporada, partidos del torneo en curso)."""
    partidos = json.loads(FACT_PARTIDO.read_text(encoding="utf-8"))
    desde_temporada = min(m["fecha"] for m in partidos)
    stats = json.loads(FACT_STATS.read_text(encoding="utf-8")) if FACT_STATS.exists() else []
    puntos = _puntos_por_equipo(stats)
    en_curso = faltan_en_padelapi(stats, partidos)  # torneo en curso: Premier Padel va un día por detrás, padelapi varios
    con_ranking_del_momento(partidos, stats)
    partidos = partidos + en_curso
    if FACT_HISTORICO.exists():  # padelapi: solo sirve si trae ganador (plan de pago)
        partidos = json.loads(FACT_HISTORICO.read_text(encoding="utf-8")) + partidos
    if FACT_STATS_HISTORICO.exists():
        stats_hist = json.loads(FACT_STATS_HISTORICO.read_text(encoding="utf-8"))
        partidos = partidos_desde_stats(stats_hist) + partidos
        puntos.update(_puntos_por_equipo(stats_hist))

    estado, predicciones = calcular(partidos, puntos, desde_validacion=desde_temporada)
    return estado, predicciones, desde_temporada, en_curso


def build(hoy: date | None = None) -> Path:
    hoy = hoy or date.today()
    estado, predicciones, desde_temporada, en_curso = estado_actual()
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

    pred = filas_prediccion(estado, parejas, hoy)
    pred_dir = GOLD_PREDICCION / f"fecha_dato={hoy.isoformat()}"
    pred_dir.mkdir(parents=True, exist_ok=True)
    (pred_dir / "data.json").write_text(json.dumps(pred, indent=2, ensure_ascii=False), encoding="utf-8")

    val = validacion(predicciones, hoy)
    val["prediccion_con_f2f"] = validacion_prediccion(estado["__registro__"], desde_temporada, hoy)
    val_dir = GOLD_VALIDACION / f"fecha_dato={hoy.isoformat()}"
    val_dir.mkdir(parents=True, exist_ok=True)
    (val_dir / "data.json").write_text(json.dumps(val, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"padeldb_score: {len(rows)} jugadores ({sum(r['publicable'] for r in rows)} publicables)")
    if en_curso:
        print(f"  + {len(en_curso)} partidos de Premier Padel que padelapi aún no trae (hasta {max(m['fecha'] for m in en_curso)})")
    for sexo in ("M", "F"):
        top = [r for r in rows if r["sexo"] == sexo and r.get("puesto_score", 99) <= 3]
        print(f"  {sexo}: " + ", ".join(f"{r['jugador_nombre']} {r['score']}" for r in top))
    t = val["temporada"]
    print(f"  validación: acierta {t.get('acierto_score_pct')}% ({t['partidos']} partidos); con semilla: "
          f"Score {t.get('acierto_score_con_semilla_pct')}% vs semilla {t.get('acierto_semilla_pct')}%; "
          f"con ranking del momento ({t.get('partidos_con_ranking')}): Score {t.get('acierto_score_con_ranking_pct')}% vs ranking {t.get('acierto_ranking_pct')}%")
    vp = val["prediccion_con_f2f"]
    if vp.get("todos"):
        print(f"  predicción con F2F: {vp['todos']['acierto_prediccion_pct']}% (Score solo {vp['todos']['acierto_score_pct']}%); "
              f"cruces repetidos {vp['cruces_repetidos'].get('acierto_prediccion_pct')}% vs {vp['cruces_repetidos'].get('acierto_score_pct')}%")
        for clave in ("con_ranking", "con_ranking_ultimas_8_semanas"):
            c = vp.get(clave) or {}
            print(f"  {clave} ({c.get('partidos')}): predicción {c.get('acierto_prediccion_pct')}% · Score {c.get('acierto_score_pct')}% · ranking {c.get('acierto_ranking_pct')}%")
    print(f"-> {out_file.relative_to(REPO_ROOT)}")
    return out_file


if __name__ == "__main__":
    build()
