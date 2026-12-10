"""Doble comprobación de un dato antes de proponerlo (10/12/2026).

El editor copia cifras de gold. Este módulo las recalcula **por otro camino**
(desde `silver/fact_partido`, buscando la pareja por nombre y no por id) y
devuelve los partidos que sostienen la cifra, con el marcador visto desde la
pareja, para que Pablo pueda revisarlos.

Comprueba tres cosas:
1. que la cifra recalculada coincide con la de la fila gold;
2. si la pregunta es de líder («¿quién … más?»), que la pareja es la primera
   de las publicables de su circuito;
3. qué niveles de torneo entran (Premier, FIP…), para decirlo siempre.

Series: Remontadas, Tercer set, Matagigantes.

Uso:
    python -m content.chart_factory.verificar SERIE 'Nombre A / Nombre B' [--lider]
Sale con código 1 si algo no cuadra (y entonces la propuesta no sale).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
FACT_PARTIDO = REPO_ROOT / "silver" / "fact_partido" / "data.json"
GOLD = REPO_ROOT / "gold"

NIVELES = {"major": "Premier Major", "p1": "Premier P1", "p2": "Premier P2", "fip_platinum": "FIP Platinum",
           "fip_gold": "FIP Gold", "fip_silver": "FIP Silver", "fip_finals": "FIP Finals", "fip_other": "FIP otros"}

SERIES = {
    # serie: (tabla gold, numerador, denominador, porcentaje o None si se ordena por victorias)
    "Remontadas": ("remontadas", "remontadas", "primer_set_perdido", "pct_remontada"),
    "Tercer set": ("tercer_set", "terceros_sets_ganados", "terceros_sets", "pct_tercer_set"),
    "Matagigantes": ("matagigantes", "victorias_ante_mejor_semilla", "partidos_ante_mejor_semilla", None),
}


def _norm(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", txt).strip().lower()


def _pareja(p: dict[str, Any], t: int) -> frozenset[str]:
    return frozenset(_norm((p.get(f"equipo_{t}_jugador_{i}") or {}).get("nombre_padelapi", "")) for i in (1, 2))


SET_RE = re.compile(r"(\d+)(\(\d+\))?-(\d+)(\(\d+\))?")


def _sets(marcador: str | None) -> list[tuple[int, int, str, str]]:
    """[(juegos eq.1, juegos eq.2, tie-break eq.1, tie-break eq.2)]. padelapi escribe
    el tie-break junto a quien lo pierde: «6(5)-7» o «7-6(5)»."""
    return [(int(a), int(b), ta or "", tb or "") for a, ta, b, tb in SET_RE.findall(marcador or "")]


def marcador_desde(marcador: str | None, t: int) -> str:
    """Marcador girado para que el primer número sea siempre del equipo `t`."""
    sets = []
    for a, b, ta, tb in _sets(marcador):
        sets.append(f"{a}{ta}-{b}{tb}" if t == 1 else f"{b}{tb}-{a}{ta}")
    return ", ".join(sets)


def _ids(p: dict[str, Any], t: int) -> frozenset[str]:
    return frozenset(filter(None, ((p.get(f"equipo_{t}_jugador_{i}") or {}).get("jugador_id") for i in (1, 2))))


def partidos_de(serie: str, nombres: frozenset[str], partidos: list[dict[str, Any]], temporada: int,
                ids: frozenset[str] = frozenset()) -> list[dict[str, Any]]:
    """Partidos que cuentan para la serie, con `cuenta` (numerador) y el marcador desde la pareja.
    La pareja se busca por nombre o, si se dan, por sus dos ids (padelapi a veces
    escribe el nombre de otra forma: «Julieta Bidahorria» / «Julieta Evangelina Bidahorria»)."""
    salida = []
    for p in sorted(partidos, key=lambda p: str(p.get("fecha"))):
        if not str(p.get("fecha", "")).startswith(str(temporada)):
            continue
        if p.get("marcador_incoherente") or p.get("ganador") not in ("team_1", "team_2"):
            continue
        es = lambda k: _pareja(p, k) == nombres or (len(ids) == 2 and _ids(p, k) == ids)
        t = 1 if es(1) else 2 if es(2) else None
        if t is None:
            continue
        o = 3 - t
        sets = _sets(p.get("marcador_txt"))
        gana = p["ganador"] == f"team_{t}"
        if serie == "Remontadas":
            if not sets or sets[0][0] == sets[0][1]:
                continue
            primero_suyo = (sets[0][0] > sets[0][1]) == (t == 1)
            if primero_suyo:
                continue
        elif serie == "Tercer set":
            if len(sets) != 3:
                continue
        elif serie == "Matagigantes":
            propia, rival = p.get(f"semilla_equipo_{t}"), p.get(f"semilla_equipo_{o}")
            if rival is None or (propia is not None and propia <= rival):
                continue
        else:
            raise ValueError(f"serie sin verificación: {serie!r}")
        rivales = " / ".join(sorted((p.get(f"equipo_{o}_jugador_{i}") or {}).get("nombre_padelapi", "?") for i in (1, 2)))
        salida.append({
            "fecha": p["fecha"][:10], "torneo": p.get("torneo_nombre"), "nivel": p.get("torneo_nivel_padelapi"),
            "ronda": p.get("ronda"), "rivales": rivales, "marcador": marcador_desde(p.get("marcador_txt"), t),
            "cuenta": gana, "semilla_rival": p.get(f"semilla_equipo_{o}"),
            # gold va por id: si falta el id de alguno, ese partido no lo cuenta
            "sin_id": not all((p.get(f"equipo_{t}_jugador_{i}") or {}).get("jugador_id") for i in (1, 2)),
        })
    return salida


def _gold(tabla: str) -> tuple[list[dict[str, Any]], str]:
    fichero = sorted((GOLD / tabla).glob("fecha_dato=*/data.json"))[-1]
    return json.loads(fichero.read_text(encoding="utf-8")), str(fichero.relative_to(REPO_ROOT))


def verificar(serie: str, pareja: str, lider: bool = False,
              partidos: list[dict[str, Any]] | None = None,
              gold: tuple[list[dict[str, Any]], str] | None = None) -> dict[str, Any]:
    if serie not in SERIES:
        raise ValueError(f"serie sin verificación: {serie!r} (hay: {', '.join(SERIES)})")
    tabla, num, den, pct = SERIES[serie]
    filas, fichero = gold or _gold(tabla)
    nombres = frozenset(_norm(n) for n in pareja.split("/"))
    mismas = [f for f in filas if frozenset(_norm(n) for n in f["pareja"].split("/")) == nombres]
    errores: list[str] = []
    if not mismas:
        return {"ok": False, "errores": [f"{pareja} no está en {fichero}"], "partidos": [], "fichero": fichero}
    fila = max(mismas, key=lambda f: f[den])
    otras_cat = [f for f in mismas if f["categoria"] != fila["categoria"]]
    if otras_cat:
        errores.append(f"la pareja sale también en {otras_cat[0]['categoria']}: categoría mal puesta en algún partido")
    if len(mismas) - len(otras_cat) > 1:
        errores.append(f"la pareja sale partida en {len(mismas) - len(otras_cat)} filas de gold (algún jugador con dos ids)")

    if partidos is None:
        partidos = json.loads(FACT_PARTIDO.read_text(encoding="utf-8"))
    lista = partidos_de(serie, nombres, [p for p in partidos if p.get("categoria") == fila["categoria"]], fila["temporada"],
                        ids=frozenset(filter(None, (fila.get("jugador_1_id"), fila.get("jugador_2_id")))))
    avisos: list[str] = []
    con_id = [x for x in lista if not x["sin_id"]]
    n_num, n_den = sum(x["cuenta"] for x in con_id), len(con_id)
    if (n_num, n_den) != (fila[num], fila[den]):
        errores.append(f"no cuadra: gold dice {fila[num]} de {fila[den]}, los partidos dan {n_num} de {n_den}")
    if len(con_id) < len(lista):
        avisos.append(f"{len(lista) - len(con_id)} partido(s) sin id de jugador que gold no cuenta (marcados 🔸); "
                      f"con ellos sería {sum(x['cuenta'] for x in lista)} de {len(lista)}")

    if lider:
        rivales = [f for f in filas if f["publicable"] and f["categoria"] == fila["categoria"]
                   and f["temporada"] == fila["temporada"]]
        clave = (lambda f: (f[pct], f[den])) if pct else (lambda f: (f[num], -f[den]))
        primera = max(rivales, key=clave) if rivales else None
        if not fila["publicable"]:
            errores.append("la fila no es publicable (muestra corta)")
        elif primera is not None and clave(primera) > clave(fila):
            errores.append(f"no es la primera: la primera es {primera['pareja']} ({clave(primera)[0]})")
        empatadas = [f["pareja"] for f in rivales if f is not fila and clave(f)[0] == clave(fila)[0]]
        if empatadas:
            errores.append(f"empatada con {', '.join(empatadas)}")
        # el orden de gold solo vale si las de arriba también cuadran
        for otra in sorted(rivales, key=clave, reverse=True)[:5]:
            if otra is fila:
                continue
            r = verificar(serie, otra["pareja"], partidos=partidos, gold=(filas, fichero))
            if any(e.startswith(("no cuadra", "la pareja sale")) for e in r["errores"]):
                errores.append(f"ranking dudoso: {otra['pareja']} no cuadra ({r['cifra']} según los partidos)")

    niveles: dict[str, int] = {}
    for x in lista:
        niveles[NIVELES.get(x["nivel"], x["nivel"] or "?")] = niveles.get(NIVELES.get(x["nivel"], x["nivel"] or "?"), 0) + 1
    return {"ok": not errores, "errores": errores, "avisos": avisos, "partidos": lista, "fichero": fichero,
            "cifra": f"{n_num} de {n_den}", "niveles": niveles, "fila": fila}


def texto(serie: str, pareja: str, r: dict[str, Any]) -> str:
    """Lista para mandar por Telegram."""
    marca = {"Remontadas": "remonta", "Tercer set": "gana", "Matagigantes": "gana"}[serie]
    lineas = [f"📋 {serie} · {pareja}: {r.get('cifra', '?')} ({r['fichero']})"]
    for x in r["partidos"]:
        semilla = f" (n.º {x['semilla_rival']} del ranking del torneo)" if serie == "Matagigantes" and x["semilla_rival"] else ""
        lineas.append(f"{'🔸' if x['sin_id'] else ''}{'✅' if x['cuenta'] else '❌'} {x['fecha'][8:10]}/{x['fecha'][5:7]} {x['torneo']}, "
                      f"{x['ronda']} vs {x['rivales']}{semilla}: {x['marcador']}")
    if r.get("niveles"):
        lineas.append("Torneos: " + ", ".join(f"{k} {v}" for k, v in sorted(r["niveles"].items(), key=lambda kv: -kv[1])))
    lineas += [f"⚠️ {a}" for a in r.get("avisos", [])]
    lineas.append("✔️ Cuadra" if r["ok"] else "⛔ " + "; ".join(r["errores"]))
    lineas.append(f"(✅ = {marca}; marcador desde {pareja.split('/')[0].strip().split()[-1]} y compañero)")
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("serie")
    ap.add_argument("pareja")
    ap.add_argument("--lider", action="store_true", help="la pregunta es «¿quién … más?»: tiene que ser la primera")
    a = ap.parse_args(argv)
    r = verificar(a.serie, a.pareja, a.lider)
    print(texto(a.serie, a.pareja, r))
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
