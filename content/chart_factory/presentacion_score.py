"""Presentación del PadelDB Score (11/12/2026): carrusel de lanzamiento.

Pieza única (no entra en el calendario): la lanza el editor cuando Pablo la
aprueba. Todas las cifras salen de gold (`padeldb_score`,
`padeldb_score_validacion`, `ranking_semana`); la diapositiva de acierto
solo dice lo que la validación respalda (`frase_validacion`).

    python -m content.chart_factory.presentacion_score --out DIR [--registro "#PREVIA"]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt

from content.chart_factory.formatos import _tarjeta, formato_es
from content.chart_factory.lideres import apellido
from content.chart_factory.marca import (
    CRISTAL,
    MARGEN_DERECHO,
    TAMANO_IG,
    TAMANO_X,
    Fuentes,
    colores_tema,
    guardar_figura,
    limpiar_ejes,
    margen_etiquetas_y,
    nueva_figura,
    pie_de_grafico,
    pildora_serie,
    titulo_y_subtitulo,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
GOLD_SCORE = REPO_ROOT / "gold" / "padeldb_score"
GOLD_VALIDACION = REPO_ROOT / "gold" / "padeldb_score_validacion"
RANKING_ROOT = REPO_ROOT / "gold" / "ranking_semana"
SERIE = "PadelDB Score"
TEMA = "claro"
FUENTE = "padelapi.org + Premier Padel · PadelDB Score"


def _latest(root: Path) -> tuple[str, Any]:
    dirs = sorted(p for p in root.glob("fecha_dato=*") if p.is_dir())
    if not dirs:
        raise SystemExit(f"No hay datos en {root}")
    return dirs[-1].name.removeprefix("fecha_dato="), json.loads((dirs[-1] / "data.json").read_text(encoding="utf-8"))


def _pct(v: float) -> str:
    return f"{v:.0f}%".replace(".", ",")


APRETADO = 150  # puntos entre la 1.ª y la 7.ª por debajo de los cuales se avisa de que el top está muy junto


def subtitulo_top(top: list[dict]) -> str:
    """Si las 7 primeras están muy juntas, se dice (evita leer el orden como algo firme)."""
    base = "Top 10 por nivel y su puesto en el ranking oficial"
    if len(top) >= 7 and top[0]["score"] - top[6]["score"] < APRETADO:
        return f"{base}. De la 1.ª a la 7.ª, solo {top[0]['score'] - top[6]['score']} puntos de diferencia"
    return base


def frase_validacion(val: dict) -> tuple[str, str]:
    """(cifra, texto) de la diapositiva de acierto: solo lo que la validación respalda."""
    t, u = val["temporada"], val["ultimas_8_semanas"]
    pred = val.get("prediccion_con_f2f", {}).get("todos", {})
    acierto = pred.get("acierto_prediccion_pct") or t["acierto_score_pct"]
    n = pred.get("partidos") or t["partidos"]
    if t.get("acierto_score_con_semilla_pct") and t["acierto_score_con_semilla_pct"] > t["acierto_semilla_pct"]:
        extra = (f"Apostar siempre por la pareja con mejor ranking acierta el {_pct(t['acierto_semilla_pct'])}; "
                 f"el Score, el {_pct(t['acierto_score_con_semilla_pct'])}.")
    elif u.get("acierto_score_con_semilla_pct") and u["acierto_score_con_semilla_pct"] > u["acierto_semilla_pct"]:
        extra = (f"En las últimas 8 semanas, apostar siempre por la pareja con mejor ranking acertó el "
                 f"{_pct(u['acierto_semilla_pct'])}; el Score, el {_pct(u['acierto_score_con_semilla_pct'])}.")
    else:
        extra = "Lo medimos cada semana y publicamos aciertos y fallos."
    return _pct(acierto), f"de acierto al predecir el ganador en {formato_es(n)} partidos de 2026, sin mirar el resultado. {extra}"


def _top10(score: list[dict], ranking: list[dict], sexo: str, fecha: str, tamano, registro: str, out: Path) -> Path:
    oficial = {r["jugador_id"]: r["posicion"] for r in ranking if r["sexo"] == sexo}
    top = sorted((r for r in score if r["sexo"] == sexo and r.get("puesto_score", 99) <= 10), key=lambda r: r["puesto_score"])
    colores = colores_tema(TEMA)
    fig, ax = nueva_figura(tamano, TEMA)
    nombres = [f"{r['puesto_score']:>2}  {r['jugador_nombre']}" for r in top]
    valores = [r["score"] for r in top]
    base = min(valores) - 120  # las barras empiezan cerca del mínimo: lo que importa son las distancias
    y = list(range(len(top)))
    ax.barh(y, [v - base for v in valores], left=base, color=[CRISTAL if i == 0 else colores["grid"] for i in y], height=0.62, zorder=3)
    ax.invert_yaxis()
    ax.set_yticks(y)
    ax.set_yticklabels(nombres, fontsize=12)
    margen = margen_etiquetas_y(fig, nombres, fontsize_pt=12)
    ax.set_xticks([])
    limpiar_ejes(ax, TEMA)
    ax.set_xlim(base, max(valores) + (max(valores) - base) * 0.45)
    for i, r in enumerate(top):
        ax.text(r["score"] + 6, i, f"{r['score']:,}".replace(",", "."), va="center", ha="left",
                fontproperties=Fuentes.cifra(), fontsize=11, color=colores["texto_principal"])
        pos = oficial.get(r["jugador_id"])
        ax.text(r["score"] + (max(valores) - base) * 0.16, i, f"ranking n.º {pos}" if pos else "fuera del ranking",
                va="center", ha="left", fontproperties=Fuentes.texto(), fontsize=9.5, color=colores["texto_secundario"])
    pildora_serie(fig, SERIE, TEMA)
    circuito = "masculino" if sexo == "M" else "femenino"
    lider = top[0]
    top_g = titulo_y_subtitulo(fig, f"{apellido(lider['jugador_nombre'])}, n.º 1 del PadelDB Score {circuito}",
                               subtitulo_top(top), TEMA)
    pie_de_grafico(fig, f"{FUENTE} — {fecha}", TEMA, registro)
    fig.subplots_adjust(left=margen, right=1 - MARGEN_DERECHO, top=top_g, bottom=0.1 if tamano == TAMANO_X else 0.09)
    sufijo = "16x9" if tamano == TAMANO_X else "4x5"
    archivo = out / f"score_top10_{sexo.lower()}_{sufijo}.png"
    guardar_figura(fig, archivo, TEMA)
    plt.close(fig)
    return archivo


def build(out: Path, registro: str) -> dict[str, list[Path]]:
    fecha, score = _latest(GOLD_SCORE)
    _, val = _latest(GOLD_VALIDACION)
    _, ranking = _latest(RANKING_ROOT)
    cifra, texto_val = frase_validacion(val)
    fuente = f"{FUENTE} — {fecha}"
    salidas: dict[str, list[Path]] = {"instagram": [], "x": []}
    for tamano, red, suf in ((TAMANO_IG, "instagram", "4x5"), (TAMANO_X, "x", "16x9")):
        t = lambda nombre, bloques: _tarjeta(tamano, TEMA, SERIE, fuente, registro, bloques, out / f"{nombre}_{suf}.png")  # noqa: E731
        diapos = [
            t("score_1_portada", [("Presentamos el PadelDB Score", "titulo", 54, "texto_principal"),
                                  ("El nivel de cada jugador, partido a partido. Sin premiar a quien juega más torneos.",
                                   "texto", 22, "texto_secundario")]),
            t("score_2_que_mide", [("Qué mide", "medio", 34, "enfasis"),
                                   ("1. Cada partido cuenta según el nivel del rival.", "texto", 24, "texto_principal"),
                                   ("2. Cuenta cómo ganas: puntos y juegos, no solo la victoria.", "texto", 24, "texto_principal"),
                                   ("3. Jugar más no suma por sí solo, y saltarse rondas no resta.", "texto", 24, "texto_principal")]),
            _top10(score, ranking, "M", fecha, tamano, registro, out),
            _top10(score, ranking, "F", fecha, tamano, registro, out),
            t("score_5_acierto", [(cifra, "titulo", 120, "enfasis"), (texto_val, "texto", 22, "texto_principal")]),
            t("score_6_que_viene", [("Lo que viene", "medio", 34, "enfasis"),
                                    ("Cada lunes, Infravalorados: quién juega por encima de su ranking.", "texto", 22, "texto_principal"),
                                    ("Cada viernes, Momentum: qué pareja llega mejor.", "texto", 22, "texto_principal"),
                                    ("Y en cada torneo, la probabilidad de cada partido.", "texto", 22, "texto_principal")]),
        ]
        salidas[red] = diapos
    return salidas


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--registro", default="#PREVIA")
    args = ap.parse_args()
    for red, archivos in build(args.out, args.registro).items():
        print(red, *[str(a) for a in archivos], sep="\n  ")
