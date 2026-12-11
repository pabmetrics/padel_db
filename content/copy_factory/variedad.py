"""Variedad de la cola (10/12/2026): menos candidatos, más distintos.

Pablo veía la cola repetitiva y acababa publicando menos: en noviembre y
diciembre salieron 112 candidatos, el 56 % de solo tres series, y cada
serie siempre con el mismo gráfico. Reglas:

- Como mucho `MAX_CANDIDATOS_DIA` candidatos al día.
- Cada serie, como mucho una vez cada `DIAS_POR_SERIE` días (incluye hoy:
  tampoco salen el masculino y el femenino de la misma serie el mismo día).
  «El torneo en datos» es diaria mientras hay torneo: una al día.
- Formatos distintos en el mismo día: gráfico, pregunta con respuesta o
  cifra grande (`chart_factory/formatos.py`). El primero que se prueba
  rota cada día, para que el gráfico no sea siempre el primero.
- Nadie protagoniza dos candidatos el mismo día, tampoco en las series
  que `historial.py` no filtra (el lunes salían Brea/Triay en el ranking y
  en el cierre de torneo).
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from content.chart_factory.formatos import FORMATOS, dato_principal
from content.copy_factory.historial import protagonistas

REPO_ROOT = Path(__file__).resolve().parents[2]
QUEUE_ROOT = REPO_ROOT / "queue"

MAX_CANDIDATOS_DIA = 3
DIAS_POR_SERIE = 7
SERIES_DIARIAS = {"El torneo en datos", "La noticia en datos"}

# Serie de cada generador de `candidatos.py`, para saber antes de dibujar
# (cada gráfico gasta un número de registro) si la serie ya salió.
SERIE_DE: dict[str, str] = {
    "ranking_top10": "#RankingLunes",
    "ranking_puntos": "#RankingLunes",
    "ranking_moves": "#RankingLunes",
    "ganancias": "Cierre de torneo",
    "perfil": "Perfil del top 100",
    "forma_reciente": "Forma reciente",
    "momentum": "Momentum",
    "infravalorados": "Infravalorados",
    "parejas": "#ParejasEnDatos",
    "h2h": "Cara a cara",
    "sorpresas": "El torneo en datos",
    "stats_resto": "#StatsDePista",
    "torneo_previa": "Previa en datos",
    "saque_resto": "Saque y resto",
    "remontadas": "Remontadas",
    "matagigantes": "Matagigantes",
    "tercer_set": "Tercer set",
    "carrera_finals": "Carrera a las Finals",
    "ganadores": "Campeones de la semana",
    "pistas": "#MapaDelPádel",
    "trends": "#MapaDelPádel",
    "licencias": "Pádel Mercado",
    "mercado": "Pádel Mercado",
}


def candidatos_de(dia: date, queue_root: Path = QUEUE_ROOT) -> list[dict[str, Any]]:
    f = queue_root / dia.isoformat() / "candidates.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def cupo_lleno(hoy: date, queue_root: Path = QUEUE_ROOT) -> bool:
    return len(candidatos_de(hoy, queue_root)) >= MAX_CANDIDATOS_DIA


def serie_reciente(serie: str, hoy: date, queue_root: Path = QUEUE_ROOT) -> bool:
    """La serie ya tiene candidato en su ventana (hoy incluido). Los pedidos
    a mano (gráficos a medida) no cuentan."""
    dias = 1 if serie in SERIES_DIARIAS else DIAS_POR_SERIE
    for i in range(dias):
        if any(c.get("serie") == serie and "pedido" not in c for c in candidatos_de(hoy - timedelta(days=i), queue_root)):
            return True
    return False


def protagonista_de_hoy(values: dict[str, Any], hoy: date, queue_root: Path = QUEUE_ROOT) -> str | None:
    """Registro del candidato de hoy con algún protagonista en común, o None."""
    mios = protagonistas(values)
    for c in candidatos_de(hoy, queue_root):
        if mios & protagonistas(c.get("values") or {}):
            return c.get("registro", "?")
    return None


def elegir_formato(serie: str, values: dict[str, Any], hoy: date, queue_root: Path = QUEUE_ROOT) -> str:
    """Primer formato del orden del día que no se haya usado hoy y que la
    serie admita. Si ya se usaron todos los que admite, gráfico."""
    usados = {c.get("formato", "grafico") for c in candidatos_de(hoy, queue_root)}
    giro = hoy.toordinal() % len(FORMATOS)
    orden = FORMATOS[giro:] + FORMATOS[:giro]
    admite = {"grafico"} | ({"pregunta", "cifra"} if dato_principal(serie, values) else set())
    for formato in orden:
        if formato in admite and formato not in usados:
            return formato
    return "grafico"


def orden_sexos(hoy: date) -> tuple[int, int]:
    """Qué circuito se prueba primero (0 = masculino, 1 = femenino). Con una
    serie por semana solo sale uno: se alterna cada semana."""
    return (0, 1) if hoy.isocalendar().week % 2 == 0 else (1, 0)
