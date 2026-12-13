"""Gold `padeldb_fichas`: la ficha de temporada de cada jugador y sus insignias.

Una fila por jugador del PadelDB Score con:
- Score, puesto, Momentum (de gold/padeldb_score).
- Nacionalidad y lado de pista (de silver/dim_jugador).
- Estadísticas de la temporada en curso (silver/fact_partido_stats, Premier Padel):
  partidos, victorias, % de puntos al saque y al resto, minutos por partido,
  remontadas (ganar tras perder el primer set), terceros sets y racha máxima de puntos.
- `insignias`: los rankings gamificados en los que está entre los 3 primeros de su circuito.

Las estadísticas de pista son de la PAREJA (la fuente no da nada por jugador): a cada
jugador se le suma el dato de su pareja en cada partido. Así, en la temporada, quien
cambió de compañero acumula lo de todas sus parejas (criterio editorial, 13/12/2026).
Para entrar en un ranking hace falta un mínimo de partidos (MIN_*).
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
FACT_STATS = REPO_ROOT / "silver" / "fact_partido_stats" / "data.json"
DIM_JUGADOR_ROOT = REPO_ROOT / "silver" / "dim_jugador"
GOLD_SCORE = REPO_ROOT / "gold" / "padeldb_score"
GOLD_ROOT = REPO_ROOT / "gold" / "padeldb_fichas"
FUENTE = "Premier Padel + padelapi.org · PadelDB Score e insignias, elaboración propia"

MIN_PARTIDOS = 20  # para los rankings de porcentajes y duración
MIN_TERCEROS = 6  # para «Corazón de hielo»
PODIO = 3

# clave, título, descripción, campo, orden (True = mayor es mejor), mínimo (campo, valor), formato
INSIGNIAS: list[dict[str, Any]] = [
    {"clave": "numero_uno", "titulo": "Número 1 PadelDB", "desc": "Mejor PadelDB Score de su circuito",
     "campo": "score", "mayor": True, "min": None, "fmt": "{:.0f} de Score"},
    {"clave": "en_llamas", "titulo": "En llamas", "desc": "Más Momentum: lo que más rinde por encima de lo esperado en sus últimos 10 partidos",
     "campo": "momentum", "mayor": True, "min": None, "fmt": "{:+.0f} de Momentum"},
    {"clave": "rey_saque", "titulo": "Rey del saque", "desc": "Más puntos ganados con su saque",
     "campo": "pct_saque", "mayor": True, "min": ("partidos_stats", MIN_PARTIDOS), "fmt": "{:.1f} % al saque"},
    {"clave": "ladron", "titulo": "Ladrón de saques", "desc": "Más puntos ganados al resto",
     "campo": "pct_resto", "mayor": True, "min": ("partidos_stats", MIN_PARTIDOS), "fmt": "{:.1f} % al resto"},
    {"clave": "remontador", "titulo": "Rey de la remontada", "desc": "Más partidos ganados tras perder el primer set",
     "campo": "remontadas", "mayor": True, "min": ("partidos_stats", MIN_PARTIDOS), "fmt": "{:.0f} remontadas"},
    {"clave": "hielo", "titulo": "Corazón de hielo", "desc": "Mejor porcentaje de terceros sets ganados",
     "campo": "pct_terceros", "mayor": True, "min": ("terceros", MIN_TERCEROS), "fmt": "{:.0f} % de terceros sets"},
    {"clave": "racha", "titulo": "Racha infinita", "desc": "Más puntos seguidos ganados en un partido",
     "campo": "racha_max", "mayor": True, "min": ("partidos_stats", MIN_PARTIDOS), "fmt": "{:.0f} puntos seguidos"},
    {"clave": "maratoniano", "titulo": "Maratoniano", "desc": "Partidos más largos de media",
     "campo": "minutos_medios", "mayor": True, "min": ("partidos_duracion", MIN_PARTIDOS), "fmt": "{:.0f} min por partido"},
    {"clave": "expres", "titulo": "Exprés", "desc": "Partidos más cortos de media",
     "campo": "minutos_medios", "mayor": False, "min": ("partidos_duracion", MIN_PARTIDOS), "fmt": "{:.0f} min por partido"},
]


def _ultimo(root: Path) -> Path | None:
    dirs = sorted(d for d in root.glob("*=*") if (d / "data.json").exists()) if root.exists() else []
    return dirs[-1] / "data.json" if dirs else None


def _leer(ruta: Path | None) -> list[dict]:
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta else []


def stats_por_jugador(filas: list[dict], anio: str) -> dict[str, dict[str, Any]]:
    """Suma, por jugador, las estadísticas de su pareja en cada partido de la temporada."""
    partidos = [r for r in filas if r.get("bloque") == "partido" and str(r.get("fecha", "")).startswith(anio)]
    rival: dict[tuple[str, int], dict] = {(r["partido_id"], r["equipo"]): r for r in partidos}
    acc: dict[str, dict[str, Any]] = defaultdict(lambda: defaultdict(float))
    for r in partidos:
        otro = rival.get((r["partido_id"], 3 - r["equipo"]))
        sets = r.get("juegos_por_set") or []
        sets_r = (otro or {}).get("juegos_por_set") or []
        for j in (r.get("jugador_1_id"), r.get("jugador_2_id")):
            if not j:
                continue
            a = acc[j]
            a["partidos"] += 1
            a["victorias"] += 1 if r.get("gana") else 0
            if not r.get("stats_vacias"):
                a["partidos_stats"] += 1
                a["saque_g"] += r.get("puntos_saque_ganados") or 0
                a["saque_j"] += r.get("puntos_saque_jugados") or 0
                a["resto_g"] += r.get("puntos_resto_ganados") or 0
                a["resto_j"] += r.get("puntos_resto_jugados") or 0
                a["racha_max"] = max(a["racha_max"], r.get("racha_max") or 0)
            if r.get("duracion_min"):
                a["partidos_duracion"] += 1
                a["minutos"] += r["duracion_min"]
            if len(sets) >= 2 and len(sets_r) == len(sets):
                if r.get("gana") and sets[0] < sets_r[0]:
                    a["remontadas"] += 1
                if len(sets) == 3:
                    a["terceros"] += 1
                    a["terceros_g"] += 1 if r.get("gana") else 0
    out = {}
    for j, a in acc.items():
        out[j] = {
            "partidos_temporada": int(a["partidos"]),
            "victorias_temporada": int(a["victorias"]),
            "partidos_stats": int(a["partidos_stats"]),
            "pct_saque": round(100 * a["saque_g"] / a["saque_j"], 1) if a["saque_j"] else None,
            "pct_resto": round(100 * a["resto_g"] / a["resto_j"], 1) if a["resto_j"] else None,
            "racha_max": int(a["racha_max"]) if a["partidos_stats"] else None,
            "partidos_duracion": int(a["partidos_duracion"]),
            "minutos_medios": round(a["minutos"] / a["partidos_duracion"], 1) if a["partidos_duracion"] else None,
            "remontadas": int(a["remontadas"]),
            "terceros": int(a["terceros"]),
            "pct_terceros": round(100 * a["terceros_g"] / a["terceros"], 1) if a["terceros"] else None,
        }
    return out


def repartir_insignias(fichas: list[dict]) -> None:
    """Podio (1-3) de cada insignia por circuito. Empates: comparten puesto."""
    for f in fichas:
        f["insignias"] = []
    for ins in INSIGNIAS:
        for sexo in ("M", "F"):
            cands = [f for f in fichas if f["sexo"] == sexo and f.get(ins["campo"]) is not None]
            if ins["min"]:
                campo, minimo = ins["min"]
                cands = [f for f in cands if (f.get(campo) or 0) >= minimo]
            cands.sort(key=lambda f: f[ins["campo"]], reverse=ins["mayor"])
            valores = []
            for f in cands:
                v = f[ins["campo"]]
                if v not in valores:
                    valores.append(v)
                if len(valores) > PODIO:
                    break
                f["insignias"].append({
                    "clave": ins["clave"], "titulo": ins["titulo"], "puesto": len(valores),
                    "valor": v, "valor_txt": _es(ins["fmt"].format(v)),
                })


def _es(txt: str) -> str:
    """Formato español: coma decimal y punto de miles (también en 4 cifras, como la web)."""
    import re
    txt = txt.replace(".", ",")
    return re.sub(r"(\d)(\d{3})(?!\d)", r"\1.\2", txt)


def catalogo_insignias() -> list[dict[str, str]]:
    return [{"clave": i["clave"], "titulo": i["titulo"], "desc": i["desc"]} for i in INSIGNIAS]


def build() -> Path | None:
    ruta_score = _ultimo(GOLD_SCORE)
    if ruta_score is None:
        print("Sin gold/padeldb_score: nada que hacer")
        return None
    fecha = ruta_score.parent.name.split("=", 1)[1]
    score = [r for r in _leer(ruta_score) if r.get("publicable", True)]
    dims = sorted(DIM_JUGADOR_ROOT.glob("dt=*/data.json"))
    dim = {r["jugador_id"]: r for r in _leer(dims[-1] if dims else None)}
    stats = stats_por_jugador(_leer(FACT_STATS) if FACT_STATS.exists() else [], fecha[:4])

    puestos: dict[str, int] = {}
    for sexo in ("M", "F"):
        for i, r in enumerate(sorted((r for r in score if r["sexo"] == sexo), key=lambda r: -r["score"]), 1):
            puestos[r["jugador_id"]] = i

    fichas = []
    for r in score:
        d = dim.get(r["jugador_id"], {})
        fichas.append({
            "fecha_dato": fecha,
            "jugador_id": r["jugador_id"],
            "jugador_nombre": r["jugador_nombre"],
            "sexo": r["sexo"],
            "nacionalidad": d.get("nacionalidad"),
            "lado_pista": d.get("lado_pista"),
            "score": r["score"],
            "puesto_score": puestos[r["jugador_id"]],
            "momentum": r.get("momentum"),
            "partidos_score": r.get("partidos"),
            **stats.get(r["jugador_id"], {"partidos_temporada": 0}),
            "fuente_txt": FUENTE,
            "publicable": True,
        })
    repartir_insignias(fichas)

    destino = GOLD_ROOT / f"fecha_dato={fecha}"
    destino.mkdir(parents=True, exist_ok=True)
    (destino / "data.json").write_text(json.dumps(fichas, ensure_ascii=False, indent=1), encoding="utf-8")
    (GOLD_ROOT / "insignias.json").write_text(json.dumps(catalogo_insignias(), ensure_ascii=False, indent=1), encoding="utf-8")
    con = sum(1 for f in fichas if f["insignias"])
    print(f"padeldb_fichas {fecha}: {len(fichas)} jugadores, {con} con insignia")
    return destino


if __name__ == "__main__":
    build()
