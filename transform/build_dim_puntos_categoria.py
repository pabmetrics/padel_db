"""dim_puntos_categoria: carga data/manual/puntos_prize_AAAA.csv (todas las
temporadas) a silver.

Fuente 2027 (Major, P1 y P2): comunicado de Premier Padel y la FIP del
10/06/2026. El resto de categorías de 2027 no se ha publicado.
Fuente 2026: tabla oficial de puntos FIP 2026 (imagen aportada por el usuario,
17/09/2026, "FIP Ranking Point Table Breakdown"). Los puntos son iguales
para M y F en todas las categorías de esta edición, así que no hay columna
de sexo. `prize_money_pareja` queda vacío: esta tabla solo trae puntos, el
reparto de prize money necesita otra fuente (pendiente).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
CSV_DIR = REPO_ROOT / "data" / "manual"
OUT_PATH = REPO_ROOT / "silver" / "dim_puntos_categoria" / "data.json"


def build() -> Path:
    rows: list[dict[str, Any]] = []
    for csv_path in sorted(CSV_DIR.glob("puntos_prize_[0-9][0-9][0-9][0-9].csv")):
        with csv_path.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                rows.append(
                    {
                        "circuito": row["circuito"],
                        "categoria": row["categoria"],
                        "temporada": int(row["temporada"]),
                        "ronda": row["ronda"],
                        "puntos": int(row["puntos"]),
                        "prize_money_pareja": float(row["prize_money_pareja"]) if row["prize_money_pareja"] else None,
                        "nota": row["nota"] or None,
                    }
                )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"dim_puntos_categoria: {len(rows)} filas -> {OUT_PATH.relative_to(REPO_ROOT)}")
    return OUT_PATH


if __name__ == "__main__":
    build()
