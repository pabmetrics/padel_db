"""Puntos por temporada: cada resultado usa la tabla de su año."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from transform.build_fact_resultado_torneo import puntos_de

MANUAL = Path(__file__).resolve().parents[1] / "data" / "manual"


def _tabla() -> dict:
    tabla: dict = {}
    for path in MANUAL.glob("puntos_prize_[0-9][0-9][0-9][0-9].csv"):
        with path.open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                tabla.setdefault((r["circuito"], r["categoria"], r["ronda"]), {})[int(r["temporada"])] = int(r["puntos"])
    return tabla


@pytest.mark.parametrize(
    ("circuito", "categoria", "ronda", "temporada", "esperado"),
    [
        ("Premier Padel", "Major", "R16", 2026, (180, 2026)),
        ("Premier Padel", "Major", "R16", 2027, (200, 2027)),
        ("Premier Padel", "P1", "SF", 2027, (380, 2027)),
        ("Premier Padel", "P2", "F", 2026, (360, 2026)),
        ("Premier Padel", "P2", "F", 2027, (380, 2027)),
        # Sin tabla de 2027 publicada: vale la de 2026.
        ("FIP Tour", "FIP Gold", "W", 2027, (150, 2026)),
        # Antes de la primera tabla: la más antigua.
        ("Premier Padel", "Major", "R16", 2025, (180, 2026)),
        # Fila que solo está en 2027: no se aplica a 2026.
        ("Premier Padel", "P1", "R64", 2026, (None, None)),
        ("Premier Padel", "P1", "R64", 2027, (35, 2027)),
        ("Premier Padel", "P1", "NOEXISTE", 2027, (None, None)),
    ],
)
def test_puntos_de(circuito, categoria, ronda, temporada, esperado) -> None:
    assert puntos_de(_tabla(), circuito, categoria, ronda, temporada) == esperado
