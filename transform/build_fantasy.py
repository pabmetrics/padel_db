"""Fantasy PadelDB: precios, mercado del día y puntos de cada torneo (docs/fantasy.md).

Escribe en `site/public/fantasy/`:
- `precios.json`: precio de cada jugador (sale del PadelDB Score, tabla PRECIO_POR_SCORE) y el de ayer.
- `mercado.json`: los jugadores a la venta hoy (MERCADO_POR_CIRCUITO por circuito, sorteo fijo por fecha).
- `jornadas.json`: un torneo por jornada con su cierre (primer partido del cuadro final), los inscritos
  y los puntos de cada jugador. Los partidos y la probabilidad del modelo (congelada antes de cada
  partido) salen de `site/public/porra/<slug>.json` (transform/build_porra.py), así que este script
  corre después de build_porra.

Puntos (por jugador; todos son de la pareja):
- Partidos ganados por ronda (PUNTOS_VICTORIA) × nivel del torneo (NIVEL).
- Sorpresa: 10 × (0,5 − prob. del modelo) en cada partido ganado siendo menos favorito.
- Remontada: +3 por partido ganado tras perder el primer set.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

GOLD_SCORE = REPO_ROOT / "gold" / "padeldb_score"
PORRA = REPO_ROOT / "site" / "public" / "porra"
FANTASY = REPO_ROOT / "site" / "public" / "fantasy"
NO_DISPONIBLES = REPO_ROOT / "data" / "manual" / "no_disponibles.csv"

SALDO_INICIAL = 40.0
SALDO_MINIMO = -10.0
PLANTILLA_MAX = 6  # por circuito
TITULARES = 4
CAPITAN = 1.5
MERCADO_POR_CIRCUITO = 8
ACTIVO_DIAS = 120  # en el mercado solo jugadores con algún partido en estos días

# Precio en M según el Score, calibrado con 2026 para que cada millón rinda parecido en todos los
# precios (datos-locales/score/fantasy/simular2.py). Entre puntos, interpolación lineal.
PRECIO_POR_SCORE = [(1700, 2.0), (1800, 4.0), (1900, 6.5), (2000, 12.5), (2100, 20.0)]
PRECIO_MIN, PRECIO_MAX = 2.0, 22.0

# Puntos por partido GANADO en cada ronda (acumulado: llegar a octavos desde 1/32 = 1 + 2 = 3; campeón = 35).
# Un bye no suma y perder el primer partido del cuadro da 0, empiece donde empiece (en las Finals, en cuartos).
PUNTOS_VICTORIA = {"1/32": 1, "1/16": 2, "Octavos": 4, "Cuartos": 6, "Semifinal": 9, "Final": 13}
ORDEN_RONDAS = ["1/32", "1/16", "Octavos", "Cuartos", "Semifinal", "Final"]
NIVEL = {"major": 1.5, "finals": 1.5, "p1": 1.25, "p2": 1.0}
SORPRESA = 10.0
REMONTADA = 3.0


def precio(score: float) -> float:
    pts = PRECIO_POR_SCORE
    if score <= pts[0][0]:
        p = pts[0][1]
    elif score >= pts[-1][0]:
        (x1, y1), (x0, y0) = pts[-1], pts[-2]
        p = y1 + (score - x1) * (y1 - y0) / (x1 - x0)
    else:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= score <= x1:
                p = y0 + (score - x0) * (y1 - y0) / (x1 - x0)
                break
    return round(min(max(p, PRECIO_MIN), PRECIO_MAX) * 2) / 2


def _ultimos(root: Path, n: int = 2) -> list[Path]:
    return sorted(root.glob("fecha_dato=*/data.json"))[-n:] if root.exists() else []


def _no_disponibles() -> set[str]:
    if not NO_DISPONIBLES.exists():
        return set()
    lineas = NO_DISPONIBLES.read_text(encoding="utf-8").strip().splitlines()[1:]
    return {l.split(",")[0] for l in lineas if l}


def precios() -> dict[str, Any]:
    from content.chart_factory.lideres import apellido

    rutas = _ultimos(GOLD_SCORE)
    hoy = json.loads(rutas[-1].read_text(encoding="utf-8"))
    ayer = {r["jugador_id"]: r["score"] for r in json.loads(rutas[0].read_text(encoding="utf-8"))} if len(rutas) > 1 else {}
    fecha = rutas[-1].parent.name.split("=", 1)[1]
    jug = {}
    for r in hoy:
        if not r.get("publicable", True):
            continue
        jug[r["jugador_id"]] = {
            "n": r["jugador_nombre"], "a": apellido(r["jugador_nombre"]), "x": r["sexo"],
            "s": r["score"], "p": precio(r["score"]), "pa": precio(ayer.get(r["jugador_id"], r["score"])),
            "m": round(r.get("momentum") or 0), "u": r.get("ultimo_partido"),
        }
    return {"fecha": fecha, "jugadores": jug}


def mercado(pr: dict[str, Any], dia: date) -> dict[str, Any]:
    """Sorteo fijo por fecha: de cada circuito, 2 caros (≥ 10 M), 3 medios y 3 baratos (< 4 M), activos y disponibles."""
    fuera = _no_disponibles()
    limite = date.fromordinal(dia.toordinal() - ACTIVO_DIAS).isoformat()
    semilla = int(hashlib.sha256(f"fantasy-{dia.isoformat()}".encode()).hexdigest()[:12], 16)
    rnd = random.Random(semilla)
    out = {"fecha": dia.isoformat()}
    for sexo in ("M", "F"):
        activos = sorted(j for j, v in pr["jugadores"].items() if v["x"] == sexo and (v["u"] or "") >= limite and j not in fuera)
        tramos = [[j for j in activos if pr["jugadores"][j]["p"] >= 10],
                  [j for j in activos if 4 <= pr["jugadores"][j]["p"] < 10],
                  [j for j in activos if pr["jugadores"][j]["p"] < 4]]
        elegidos: list[str] = []
        for tramo, n in zip(tramos, (2, 3, 3)):
            elegidos += rnd.sample(tramo, min(n, len(tramo)))
        resto = [j for j in activos if j not in elegidos]
        elegidos += rnd.sample(resto, min(MERCADO_POR_CIRCUITO - len(elegidos), len(resto)))
        out[sexo] = sorted(elegidos, key=lambda j: -pr["jugadores"][j]["p"])
    return out


def _nivel(slug: str, nombre: str) -> str:
    t = f"{slug} {nombre}".lower()
    for k in ("finals", "major", "p1", "p2"):
        if k in t:
            return k
    return "p2"


def puntos_torneo(porra: dict[str, Any], ids_por_pareja: dict[tuple[str, str], list[str]]) -> dict[str, float]:
    """Puntos por jugador con los partidos del torneo (formato de build_porra): victorias por ronda × nivel,
    más sorpresa y remontada. El partido por el 3.er puesto no suma."""
    nivel = NIVEL[_nivel(porra["torneo"], porra.get("nombre", ""))]
    total: dict[tuple[str, str], float] = {}
    for p in porra["partidos"]:
        for n in (1, 2):
            total.setdefault((p["categoria"], p[f"pareja_{n}"]), 0.0)
        g = p.get("ganador")
        if not g or p.get("anulado") or p["ronda"] not in PUNTOS_VICTORIA:
            continue
        clave = (p["categoria"], p[f"pareja_{g}"])
        total[clave] += PUNTOS_VICTORIA[p["ronda"]] * nivel
        prob = p.get("prob_modelo")
        if prob is not None:
            pg = prob if g == 1 else 1 - prob
            if pg < 0.5:
                total[clave] += SORPRESA * (0.5 - pg)
        if p.get("remontada") == g:
            total[clave] += REMONTADA
    pts: dict[str, float] = {}
    for clave, t in total.items():
        for j in ids_por_pareja.get(clave, []):
            if j:
                pts[j] = round(t, 1)
    return pts


def jornada(porra: dict[str, Any]) -> dict[str, Any]:
    ids = {(p["categoria"], p[f"pareja_{n}"]): (p.get("ids") or [None] * 4)[2 * (n - 1): 2 * n]
           for p in porra["partidos"] for n in (1, 2)}
    cierres = [p["cierre"] for p in porra["partidos"] if p.get("cierre")]
    inscritos = {"M": sorted({j for (c, _), v in ids.items() if c == "masculino" for j in v if j}),
                 "F": sorted({j for (c, _), v in ids.items() if c == "femenino" for j in v if j})}
    return {
        "torneo": porra["torneo"], "nombre": porra.get("nombre"), "nivel": _nivel(porra["torneo"], porra.get("nombre", "")),
        "cierre": min(cierres) if cierres else None, "estado": porra.get("estado"),
        "inscritos": inscritos, "puntos": puntos_torneo(porra, ids),
    }


def esperados(porra: dict[str, Any], pr: dict[str, Any], sims: int = 3000) -> dict[str, float]:
    """Puntos esperados por jugador: el cuadro de la primera ronda publicada y, después, cruces al azar
    entre los que siguen vivos (el orden del cuadro no lo da la API). Probabilidad de cada partido con el
    Score de la pareja (media), escala 400 como el PadelDB Score."""
    nivel = NIVEL[_nivel(porra["torneo"], porra.get("nombre", ""))]
    jug = pr["jugadores"]
    rnd = random.Random(7)
    out: dict[str, float] = {}
    for cat in ("masculino", "femenino"):
        ps = [p for p in porra["partidos"] if p["categoria"] == cat and p["ronda"] in ORDEN_RONDAS and all(p.get("ids") or [None])]
        if not ps:
            continue
        primera = min(ORDEN_RONDAS.index(p["ronda"]) for p in ps)
        cruces = [p for p in ps if ORDEN_RONDAS.index(p["ronda"]) == primera]
        parejas = [tuple(p["ids"][:2]) for p in cruces] + [tuple(p["ids"][2:]) for p in cruces]
        fuerza = {q: sum(jug.get(j, {}).get("s", 1500) for j in q) / 2 for q in parejas}
        total = {q: 0.0 for q in parejas}
        for _ in range(sims):
            vivos = [(a, b) for a, b in ((tuple(p["ids"][:2]), tuple(p["ids"][2:])) for p in cruces)]
            ronda = primera
            while True:
                ganadores = []
                for a, b in vivos:
                    pa = 1 / (1 + 10 ** ((fuerza[b] - fuerza[a]) / 400))
                    g = a if rnd.random() < pa else b
                    total[g] += PUNTOS_VICTORIA[ORDEN_RONDAS[ronda]]
                    ganadores.append(g)
                if len(ganadores) == 1:
                    break
                ronda = len(ORDEN_RONDAS) - 1 if len(ganadores) == 2 else min(ronda + 1, len(ORDEN_RONDAS) - 2)
                rnd.shuffle(ganadores)
                vivos = list(zip(ganadores[::2], ganadores[1::2]))
        for q, t in total.items():
            for j in q:
                out[j] = round(nivel * t / sims, 2)
    return out


def _mejor_por_presupuesto(cands: list[tuple[str, float, float]], n: int) -> dict[int, tuple[float, tuple[str, ...]]]:
    """{coste en medios millones: (valor, equipo)} con exactamente n jugadores (id, precio, esperado);
    valor = suma de esperados + 0,5 × el mayor (capitán, que va primero)."""
    dp: list[dict[int, tuple[float, tuple[str, ...]]]] = [dict() for _ in range(n + 1)]
    dp[0][0] = (0.0, ())
    for j, pr, e in sorted(cands, key=lambda x: -x[2]):  # por esperado descendente: el primero de cada equipo es el capitán
        c = int(round(pr * 2))
        for k in range(n, 0, -1):
            for u, (v, eq) in list(dp[k - 1].items()):
                nv = v + e + ((CAPITAN - 1) * e if k == 1 else 0)
                if nv > dp[k].get(u + c, (-1, ()))[0]:
                    dp[k][u + c] = (nv, eq + (j,))
    return dp[n]


def equipo_modelo(inscritos: dict[str, list[str]], pr: dict[str, Any], esp: dict[str, float]) -> dict[str, Any] | None:
    """El modelo ficha a precio de hoy, sin mercado: máximo de puntos esperados (`esperados`) con SALDO_INICIAL."""
    jug = pr["jugadores"]
    mejores = {}
    for x in ("M", "F"):
        cands = [(j, jug[j]["p"], esp.get(j, 0.0)) for j in inscritos.get(x, []) if j in jug]
        if len(cands) < TITULARES:
            return None
        mejores[x] = _mejor_por_presupuesto(cands, TITULARES)
    tope = int(SALDO_INICIAL * 2)
    mejor = max(((vm + vf, em, ef) for um, (vm, em) in mejores["M"].items() for uf, (vf, ef) in mejores["F"].items() if um + uf <= tope),
                default=None)
    if not mejor:
        return None
    _, em, ef = mejor
    return {"M": list(em), "capM": em[0], "F": list(ef), "capF": ef[0]}


def build(hoy: date | None = None) -> None:
    hoy = hoy or datetime.now(timezone.utc).date()
    FANTASY.mkdir(parents=True, exist_ok=True)
    pr = precios()
    _escribir("precios.json", pr)
    _escribir("mercado.json", mercado(pr, hoy))
    ruta = FANTASY / "jornadas.json"
    jornadas = {j["torneo"]: j for j in json.loads(ruta.read_text(encoding="utf-8"))} if ruta.exists() else {}
    for f in sorted(PORRA.glob("*.json")):
        if f.name == "actual.json":
            continue
        porra = json.loads(f.read_text(encoding="utf-8"))
        if str(porra.get("partidos", [{}])[0].get("fecha") or "") < "2027":  # el fantasy empieza en 2027
            continue
        nueva = jornada(porra)
        previa = jornadas.get(porra["torneo"], {})
        ahora = datetime.now(timezone.utc).isoformat()
        if previa.get("modelo"):  # se fija una vez, antes de empezar, y no se toca
            nueva["modelo"] = previa["modelo"]
        elif nueva["cierre"] and nueva["cierre"] > ahora.replace("+00:00", "Z"):
            nueva["modelo"] = equipo_modelo(nueva["inscritos"], pr, esperados(porra, pr))
        jornadas[porra["torneo"]] = nueva
    _escribir("jornadas.json", sorted(jornadas.values(), key=lambda j: j["cierre"] or ""))
    print(f"fantasy: {len(pr['jugadores'])} precios, {len(jornadas)} jornadas")


def _escribir(nombre: str, datos: Any) -> None:
    ruta = FANTASY / nombre
    texto = json.dumps(datos, ensure_ascii=False, separators=(",", ":"))
    if ruta.exists() and ruta.read_text(encoding="utf-8") == texto:
        return
    ruta.write_text(texto, encoding="utf-8")


if __name__ == "__main__":
    build()
