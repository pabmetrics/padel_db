"""Filtro de interés (10/12/2026): que el dato hable de alguien conocido.

Cada serie elige la fila extrema de una métrica, y el extremo a menudo es
una pareja que casi nadie sigue (el 09/12: «299 días juntos» de una pareja
egipcia fuera del top 100). El dato es correcto pero no interesa. Un
candidato con jugadores solo pasa si al menos uno está en el top
`TOP_INTERES` del último ranking (de su circuito o del otro: los nombres
no se repiten entre circuitos). Los candidatos sin jugadores (mapas,
mercado, licencias) pasan siempre: su interés lo decide el calendario.

No se aplica a los gráficos a medida (los pide una persona) ni a «La
noticia en datos» (ya es noticia por definición).
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from content.copy_factory.historial import CLAVES_PROTAGONISTA, _normalizar

REPO_ROOT = Path(__file__).resolve().parents[2]
RANKING_ROOT = REPO_ROOT / "gold" / "ranking_semana"

TOP_INTERES = 30
SERIES_SIN_FILTRO_INTERES = {"La noticia en datos"}
# Las de `historial` menos el país, y las de la carrera a las Finals.
CLAVES_JUGADOR = tuple(c for c in CLAVES_PROTAGONISTA if c != "pais") + ("jugador_ultimo_dentro", "jugador_primero_fuera")
CLAVE_NUMERADA = re.compile(r"(jugador|campeones)_\d+")


@lru_cache(maxsize=1)
def jugadores_destacados(ranking_root: Path = RANKING_ROOT, top: int = TOP_INTERES) -> frozenset[str]:
    """Nombres normalizados del top `top` de cada sexo en el último ranking."""
    ficheros = sorted(ranking_root.glob("fecha_dato=*/data.json"))
    if not ficheros:
        return frozenset()
    filas = json.loads(ficheros[-1].read_text(encoding="utf-8"))
    return frozenset(_normalizar(f["jugador_nombre"]) for f in filas if (f.get("posicion") or 999) <= top)


def _mismo_jugador(a: str, b: str) -> bool:
    """«Juan Lebron» y «Juan Lebron Chincoa» son el mismo: las fuentes
    escriben a veces uno o dos apellidos. Basta con que las palabras del
    nombre corto estén todas en el largo (y al menos dos)."""
    pa, pb = a.split(), b.split()
    corto, largo = (pa, pb) if len(pa) <= len(pb) else (pb, pa)
    return len(corto) >= 2 and set(corto) <= set(largo)


def jugadores_en(values: dict[str, Any]) -> set[str]:
    nombres: set[str] = set()
    for clave in CLAVES_JUGADOR:
        valor = values.get(clave)
        if isinstance(valor, str) and valor.strip():
            nombres |= {_normalizar(parte) for parte in valor.split(" / ") if parte.strip()}
    for clave, valor in values.items():  # campeones_1, jugador_3… (campeones y gráficos a medida)
        if CLAVE_NUMERADA.fullmatch(clave) and isinstance(valor, str) and valor.strip():
            nombres |= {_normalizar(parte) for parte in valor.split(" / ") if parte.strip()}
    return nombres


def es_interesante(serie: str, values: dict[str, Any], destacados: frozenset[str] | None = None) -> tuple[bool, str]:
    """(pasa, motivo). Sin ranking cargado no se filtra nada."""
    if serie in SERIES_SIN_FILTRO_INTERES:
        return True, "serie sin filtro"
    destacados = jugadores_destacados() if destacados is None else destacados
    if not destacados:
        return True, "sin ranking para comparar"
    jugadores = jugadores_en(values)
    if not jugadores:
        return True, "sin jugadores"
    if any(_mismo_jugador(j, d) for j in jugadores for d in destacados):
        return True, "hay un jugador del top"
    return False, f"ningún jugador en el top {TOP_INTERES} ({', '.join(sorted(jugadores))})"
