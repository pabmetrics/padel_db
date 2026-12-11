"""fact_partido a partir de los snapshots de partidos por torneo de F2.

Alcance de esta primera versión (17/09/2026): todavía no existe `dim_pareja`
(SCD2, previsto para Fase 2 — doc 01 §8), así que cada partido guarda los
`jugador_id` de los 2+2 jugadores en vez de un `pareja_id`. Cuando se derive
`dim_pareja` desde este mismo `fact_partido`, se añade esa columna sin tener
que volver a tocar el conector.

`torneo_id` usa un espacio de ids propio de padelapi (distinto del de
`dim_torneo`, que sale del calendario de F1): unificarlos vía `event_code`
(ver docs/campos-f1-premierpadel.md) es trabajo de Fase 2, cuando además
haga falta cruzar con `dim_puntos_categoria` y prize money (F4).

Partidos sin cruce de algún jugador en `map_jugador_fuente` (jugador fuera
del alcance de nuestros snapshots de /players) se guardan igualmente, con
`jugador_id` a NULL y el nombre e id de padelapi en claro — mejor eso que
perder el partido entero.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from _padelapi_common import jugador_ref as _jugador_ref
from _padelapi_common import load_map_padelapi as _load_map_padelapi
from _padelapi_common import torneo_id_for_padelapi

REPO_ROOT = Path(__file__).resolve().parents[1]
BRONZE_MATCHES_ROOT = REPO_ROOT / "bronze" / "padelapi" / "matches"
SILVER_ROOT = REPO_ROOT / "silver"
ESTADOS_INCOMPLETOS = {"walkover": "walkover", "retired": "abandono"}
CATEGORIA_POR_SEXO = {"M": "men", "F": "women"}


def _sexo_por_jugador() -> dict[str, str]:
    """jugador_id -> sexo, del último dim_jugador (se construye antes en el workflow)."""
    dirs = sorted((SILVER_ROOT / "dim_jugador").glob("dt=*/data.json"))
    if not dirs:
        return {}
    return {d["jugador_id"]: d["sexo"] for d in json.loads(dirs[-1].read_text(encoding="utf-8")) if d.get("sexo")}


def categoria_corregida(categoria: str | None, jugadores: list[dict[str, Any] | None], sexo: dict[str, str]) -> str | None:
    """padelapi etiqueta a veces como "men" partidos femeninos (10/12/2026: 33 partidos
    de FIP Silver Westerbork y Houten). Si todos los jugadores cruzados son del mismo
    sexo y no cuadra con la categoría, manda el sexo de los jugadores."""
    sexos = {sexo.get((j or {}).get("jugador_id")) for j in jugadores} - {None}
    if len(sexos) == 1:
        return CATEGORIA_POR_SEXO.get(sexos.pop(), categoria)
    return categoria


def _resumen_marcador(score: Any) -> tuple[int | None, int | None, int | None, int | None, str | None]:
    if not isinstance(score, list):
        # Confirmado en vivo (17/09/2026): un 2,5% de los partidos "finished"
        # trae el marcador oculto tras "hidden_free_plan" incluso siendo el
        # mismo plan gratuito que en otros partidos sí lo muestra — no es un
        # error del conector.
        return None, None, None, None, None

    sets_a = sets_b = juegos_a = juegos_b = 0
    partes = []
    for set_score in score:
        a_txt, b_txt = set_score["team_1"], set_score["team_2"]
        a_juegos = int("".join(c for c in a_txt if c.isdigit())[:1] or 0)
        b_juegos = int("".join(c for c in b_txt if c.isdigit())[:1] or 0)
        # el primer dígito es suficiente salvo en marcadores tipo "6(1)"; para
        # el recuento de juegos ganados basta el número de juegos del set
        a_juegos = int(a_txt.split("(")[0])
        b_juegos = int(b_txt.split("(")[0])
        juegos_a += a_juegos
        juegos_b += b_juegos
        if a_juegos > b_juegos:
            sets_a += 1
        elif b_juegos > a_juegos:
            sets_b += 1
        partes.append(f"{a_txt}-{b_txt}")
    return sets_a, sets_b, juegos_a, juegos_b, ", ".join(partes)


def build(historico: bool = False) -> Path:
    """`historico=True` (11/12/2026): temporadas anteriores, de
    `bronze/padelapi/matches_historico` a `silver/fact_partido_historico`.
    Va aparte para no mezclar temporadas en las tablas de la temporada
    (h2h, sorpresas, dim_pareja…); de momento solo lo usa el PadelDB Score."""
    jugador_por_id_fuente = _load_map_padelapi()
    sexo = _sexo_por_jugador()
    corregidas = 0

    rows: list[dict[str, Any]] = []
    # Walkovers y abandonos (bronze los guarda desde el 29/09/2026) van a
    # una tabla aparte y no a fact_partido: forma_reciente, h2h, sorpresas…
    # se construyeron sobre partidos terminados y no se tocan. Solo los usan
    # quienes necesitan saber quién pasó de ronda (fact_resultado_torneo,
    # gold.ganadores_semana).
    incompletos: list[dict[str, Any]] = []
    raiz = BRONZE_MATCHES_ROOT.parent / "matches_historico" if historico else BRONZE_MATCHES_ROOT
    tournament_dirs = sorted(raiz.glob("tournament_id=*"))
    for tournament_dir in tournament_dirs:
        dt_dirs = sorted((p for p in tournament_dir.glob("dt=*") if p.is_dir()), key=lambda p: p.name)
        if not dt_dirs:
            continue
        payload = json.loads((dt_dirs[-1] / "data.json").read_text(encoding="utf-8"))
        torneo_id = torneo_id_for_padelapi(payload["tournament"]["id"])

        for match in payload["items"]:
            estado = match.get("status", "finished")
            if estado not in ("finished", *ESTADOS_INCOMPLETOS):
                continue
            sets_a, sets_b, juegos_a, juegos_b, marcador_txt = _resumen_marcador(match["score"])
            team_1 = [_jugador_ref(p, jugador_por_id_fuente) for p in match["players"]["team_1"]]
            team_2 = [_jugador_ref(p, jugador_por_id_fuente) for p in match["players"]["team_2"]]
            ganador = match.get("winner")
            seeds = match.get("seeds") or {}
            semilla_1 = int(seeds["team_1"]) if seeds.get("team_1") and str(seeds["team_1"]).isdigit() else None
            semilla_2 = int(seeds["team_2"]) if seeds.get("team_2") and str(seeds["team_2"]).isdigit() else None

            # Ruido confirmado en la fuente (17/09/2026, 1 de 3.291 partidos):
            # el "winner" declarado por padelapi a veces no coincide con quién
            # ganó más sets según su propio marcador. Se guarda el partido
            # igualmente (participantes y fecha son válidos) pero marcado, para
            # que forma_reciente y futuras tablas de dominio de sets lo excluyan.
            marcador_incoherente = False
            if sets_a is not None and ganador in ("team_1", "team_2"):
                sets_ganador = sets_a if ganador == "team_1" else sets_b
                sets_perdedor = sets_b if ganador == "team_1" else sets_a
                marcador_incoherente = sets_ganador <= sets_perdedor

            categoria = categoria_corregida(match.get("category"), team_1 + team_2, sexo)
            corregidas += categoria != match.get("category")

            destino = incompletos if estado in ESTADOS_INCOMPLETOS else rows
            fila = (
                {
                    "partido_id": f"M2{match['id']}",
                    "torneo_id": torneo_id,
                    "torneo_nombre": payload["tournament"]["name"],
                    "torneo_nivel_padelapi": payload["tournament"].get("level"),
                    "categoria": categoria,
                    "fase": match.get("draw"),
                    "ronda": match.get("round_name"),
                    "fecha": match.get("played_at"),
                    "equipo_1_jugador_1": team_1[0] if len(team_1) > 0 else None,
                    "equipo_1_jugador_2": team_1[1] if len(team_1) > 1 else None,
                    "equipo_2_jugador_1": team_2[0] if len(team_2) > 0 else None,
                    "equipo_2_jugador_2": team_2[1] if len(team_2) > 1 else None,
                    "semilla_equipo_1": semilla_1,
                    "semilla_equipo_2": semilla_2,
                    "ganador": ganador,
                    "sets_equipo_1": sets_a,
                    "sets_equipo_2": sets_b,
                    "juegos_equipo_1": juegos_a,
                    "juegos_equipo_2": juegos_b,
                    "marcador_txt": marcador_txt,
                    "marcador_incoherente": marcador_incoherente,
                    "fuente_txt": "padelapi.org · elaboración propia",
                }
            )
            if destino is incompletos:
                fila["estado"] = ESTADOS_INCOMPLETOS[estado]
            destino.append(fila)

    if corregidas:
        print(f"fact_partido: {corregidas} partidos con la categoría corregida por el sexo de los jugadores")
    out_dir = SILVER_ROOT / ("fact_partido_historico" if historico else "fact_partido")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "data.json"
    out_file.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    if historico:
        print(f"fact_partido_historico: {len(rows)} partidos de {len(tournament_dirs)} torneos -> {out_file.relative_to(REPO_ROOT)}")
        return out_file
    out_incompletos = SILVER_ROOT / "fact_partido_incompleto" / "data.json"
    out_incompletos.parent.mkdir(parents=True, exist_ok=True)
    out_incompletos.write_text(json.dumps(incompletos, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"fact_partido_incompleto: {len(incompletos)} walkovers/abandonos -> {out_incompletos.relative_to(REPO_ROOT)}")

    con_ambos_jugadores_cruzados = sum(
        1
        for r in rows
        if all(
            r[k] is not None and r[k]["jugador_id"] is not None
            for k in ("equipo_1_jugador_1", "equipo_1_jugador_2", "equipo_2_jugador_1", "equipo_2_jugador_2")
            if r[k] is not None
        )
    )
    print(
        f"fact_partido: {len(rows)} partidos de {len(tournament_dirs)} torneos "
        f"({con_ambos_jugadores_cruzados} con los 4 jugadores cruzados a jugador_id) "
        f"-> {out_file.relative_to(REPO_ROOT)}"
    )
    return out_file


if __name__ == "__main__":
    import sys

    build(historico="--historico" in sys.argv)
