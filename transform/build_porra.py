"""«Gánale al modelo»: partidos del torneo en curso con la probabilidad del modelo.

Escribe `site/public/porra/<slug>.json` y `site/public/porra/actual.json` (el mismo
contenido, el del torneo en juego o el último). El Worker (site/worker/porra.js) lee
estos ficheros para aceptar votos hasta el `cierre` de cada partido y para puntuar.

Reglas:
- Solo cuadro final (sin previas), partidos con los cuatro jugadores conocidos.
- La probabilidad del modelo se calcula la primera vez que se ve el partido, ANTES de
  que empiece, y no se toca nunca más (se lee del fichero anterior). Un partido que
  aparece ya jugado no tiene probabilidad y no cuenta en el juego.
- `cierre` = hora oficial de inicio (UTC). Es la más temprana posible: con «Not before»
  el partido suele empezar después, nunca antes.
- `ganador` (1 o 2) cuando la API lo da por terminado. Una retirada no cuenta (`anulado`).
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from content.chart_factory.lideres import apellido  # noqa: E402
from ingest.premierpadel.match_stats import PremierPadelApi  # noqa: E402
from transform import build_gold_padeldb_score as score  # noqa: E402
from transform.build_fact_partido_stats import DRAW, CruceJugadores  # noqa: E402

PORRA = REPO_ROOT / "site" / "public" / "porra"
DIM_JUGADOR_ROOT = REPO_ROOT / "silver" / "dim_jugador"
DIAS_ANTES = 3  # un torneo por jugar entra en el juego estos días antes de empezar
RONDAS = {"R1": "1/32", "R2": "1/16", "R3": "Octavos", "R16": "Octavos", "QF": "Cuartos", "SF": "Semifinal", "F": "Final"}


def torneo_activo(torneos: list[dict], hoy: date) -> dict | None:
    """El torneo en juego; si no hay, el próximo que empieza en DIAS_ANTES días."""
    en_juego = [t for t in torneos if t.get("status") == "P"]
    if en_juego:
        return sorted(en_juego, key=lambda t: t.get("start_date_utc") or "")[-1]
    pronto = [t for t in torneos if t.get("status") == "N"
              and hoy.isoformat() <= (t.get("start_date_utc") or "")[:10] <= (hoy + timedelta(days=DIAS_ANTES)).isoformat()]
    return sorted(pronto, key=lambda t: t.get("start_date_utc") or "")[0] if pronto else None


def _cierre(m: dict) -> str | None:
    txt = m.get("start_date_time")
    if not txt:
        return None
    return datetime.strptime(txt, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")


def _ganador(m: dict) -> tuple[int | None, bool, int | None]:
    """(ganador, anulado, remontada). Anulado si terminó sin dos sets completos (retirada).
    `remontada` = el equipo que ganó tras perder el primer set (o None)."""
    if m.get("status") != "F" or str(m.get("winner_id")) not in ("1", "2"):
        return None, False, None
    eq = {t.get("team_no"): t for t in m.get("teams") or []}
    sets = [[(eq.get(n, {}).get("score") or {}).get(f"set{i}") for i in (1, 2, 3)] for n in (1, 2)]
    s1 = [x for x in sets[0] if isinstance(x, int)]
    s2 = [x for x in sets[1] if isinstance(x, int)]
    g = int(m["winner_id"])
    perdio_primero = len(s1) == 3 and len(s2) == 3 and ((s1[0] < s2[0]) if g == 1 else (s2[0] < s1[0]))
    return g, not score._completo(s1, s2), (g if perdio_primero else None)


def partido(m: dict, cruce: CruceJugadores) -> dict[str, Any] | None:
    sexo, fase = DRAW.get(m.get("draw_type"), (None, None))
    if fase != "main":
        return None
    eq = {t.get("team_no"): t for t in m.get("teams") or []}
    ids, nombres = [], []
    for n in (1, 2):
        jug = ((eq.get(n) or {}).get("players") or [])[:2]
        if len(jug) != 2:
            return None
        for j in jug:
            ids.append(cruce.buscar(j.get("first_name", ""), j.get("last_name", ""), sexo))
            nombres.append(f"{j.get('first_name', '')} {j.get('last_name', '')}".strip())
    ganador, anulado, remontada = _ganador(m)
    return {
        "id": str(m["match_id"]),
        "categoria": "masculino" if sexo == "M" else "femenino",
        "ronda": RONDAS.get(m.get("round_name"), m.get("round_name")),
        "fecha": m.get("date"),
        "cierre": _cierre(m),
        "pareja_1": " / ".join(apellido(x) for x in nombres[:2]),
        "pareja_2": " / ".join(apellido(x) for x in nombres[2:]),
        "ids": ids,
        "estado": "terminado" if m.get("status") == "F" else ("en_juego" if m.get("status") not in ("N", None, "") else "por_jugar"),
        "ganador": ganador,
        "anulado": anulado,
        "remontada": remontada,
    }


def con_probabilidades(nuevos: list[dict], anterior: dict[str, dict], ahora: datetime) -> list[dict]:
    """Conserva la probabilidad ya publicada; calcula la de los partidos nuevos que aún no han empezado."""
    pendientes = [p for p in nuevos if p["id"] not in anterior and p["estado"] == "por_jugar" and all(p["ids"])
                  and p["cierre"] and p["cierre"] > ahora.isoformat().replace("+00:00", "Z")]
    estado = cruces = None
    if pendientes:
        estado, *_ = score.estado_actual()
        _, cruces = score.recorrer_f2f(estado["__registro__"])
    out = []
    for p in nuevos:
        prev = anterior.get(p["id"], {})
        prob = prev.get("prob_modelo")
        if prob is None and p in pendientes:
            prob = score.predecir(estado, cruces, p["ids"][:2], p["ids"][2:], ahora.date())["prob_equipo_1"]
        q = dict(p)
        q["prob_modelo"] = prob
        q["cierre"] = prev.get("cierre", p["cierre"]) if prob is not None else p["cierre"]
        out.append(q)
    return sorted(out, key=lambda p: (p["cierre"] or "", p["categoria"], p["id"]))


def marcar_tercer_puesto(partidos: list[dict]) -> list[dict]:
    """La API llama «F» también al partido entre los que perdieron en semis."""
    perdedores = {(p["categoria"], p[f"pareja_{3 - p['ganador']}"]) for p in partidos if p["ronda"] == "Semifinal" and p["ganador"]}
    for p in partidos:
        if p["ronda"] == "Final" and {(p["categoria"], p["pareja_1"]), (p["categoria"], p["pareja_2"])} <= perdedores:
            p["ronda"] = "3.er puesto"
    return partidos


def resumen_modelo(partidos: list[dict]) -> dict[str, int]:
    jugados = [p for p in partidos if p["prob_modelo"] is not None and p["ganador"] and not p["anulado"]]
    aciertos = sum(1 for p in jugados if (p["prob_modelo"] >= 0.5) == (p["ganador"] == 1))
    return {"partidos": len(jugados), "aciertos": aciertos}


def build(slug: str | None = None, ahora: datetime | None = None) -> Path | None:
    ahora = ahora or datetime.now(timezone.utc)
    with PremierPadelApi() as api:
        torneos = api.torneos_jugados(ahora.year)
        t = next((x for x in torneos if x["slug"] == slug), None) if slug else torneo_activo(torneos, ahora.date())
        if t is None:
            print("porra: ningún torneo en juego ni a punto de empezar")
            return None
        crudos = [m for f in api.fechas(t["slug"]) for m in api.partidos_del_dia(t["slug"], f)]
    dims = sorted(DIM_JUGADOR_ROOT.glob("dt=*/data.json"))
    cruce = CruceJugadores(json.loads(dims[-1].read_text(encoding="utf-8")))
    nuevos = marcar_tercer_puesto([p for p in (partido(m, cruce) for m in crudos) if p])

    destino = PORRA / f"{t['slug']}.json"
    anterior = {p["id"]: p for p in json.loads(destino.read_text(encoding="utf-8"))["partidos"]} if destino.exists() else {}
    partidos = con_probabilidades(nuevos, anterior, ahora)
    datos = {
        "torneo": t["slug"],
        "nombre": (t.get("name") or t["slug"]).title(),
        "estado": {"P": "en_juego", "F": "terminado"}.get(t.get("status"), "por_jugar"),
        "actualizado": ahora.isoformat(timespec="minutes").replace("+00:00", "Z"),
        "modelo": resumen_modelo(partidos),
        "partidos": partidos,
    }
    PORRA.mkdir(parents=True, exist_ok=True)
    if destino.exists():  # sin cambios reales (solo la hora): no se reescribe, para no desplegar en balde
        viejo = json.loads(destino.read_text(encoding="utf-8"))
        if {k: v for k, v in viejo.items() if k != "actualizado"} == {k: v for k, v in datos.items() if k != "actualizado"}:
            print(f"porra {t['slug']}: sin cambios")
            return destino
    texto = json.dumps(datos, ensure_ascii=False, indent=1)
    destino.write_text(texto, encoding="utf-8")
    (PORRA / "actual.json").write_text(texto, encoding="utf-8")
    con = sum(1 for p in partidos if p["prob_modelo"] is not None)
    print(f"porra {t['slug']}: {len(partidos)} partidos, {con} con probabilidad del modelo; modelo {datos['modelo']}")
    return destino


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else None)
