"""Infravalorados (11/12/2026) — jugadores a los que el PadelDB Score pone
muy por encima de su puesto en el ranking oficial.

El ranking oficial suma puntos por ronda alcanzada en 12 meses (premia jugar
mucho y defender puntos); el PadelDB Score mide el nivel por la calidad de
cada partido frente a cada rival (`docs/padeldb-score.md`). Donde más se
separan hay debate: quién está jugando mejor de lo que dice su ranking.

Solo el lado positivo (criterio editorial: las menciones, solo si el dato
deja bien al jugador). Ambos rankings son individuales: va por jugador.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt

from content.chart_factory.lideres import Lider, apellido, values_con_lider
from content.chart_factory.marca import (
    CRISTAL,
    GRIS_PARED,
    MARGEN_DERECHO,
    TAMANO_IG,
    TAMANO_X,
    Fuentes,
    Tema,
    colores_tema,
    guardar_figura,
    limpiar_ejes,
    margen_etiquetas_y,
    nueva_figura,
    pie_de_grafico,
    pildora_serie,
    siguiente_registro,
    titulo_y_subtitulo,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
GOLD_ROOT = REPO_ROOT / "gold" / "padeldb_score"
RANKING_ROOT = REPO_ROOT / "gold" / "ranking_semana"
OUT_ROOT = REPO_ROOT / "queue"
SERIE = "Infravalorados"
TOP_SCORE = 30  # solo jugadores del top 30 del Score
MIN_DIFERENCIA = 5  # puestos de diferencia para considerarlo «infravalorado»
N_JUGADORES = 8


def _latest_dir(root: Path) -> Path:
    dirs = sorted((p for p in root.glob("fecha_dato=*") if p.is_dir()), key=lambda p: p.name)
    if not dirs:
        raise SystemExit(f"No hay datos en {root}")
    return dirs[-1]


def seleccionar(score: list[dict], ranking: list[dict], sexo: str) -> list[dict]:
    """Jugadores del top 30 del Score con al menos MIN_DIFERENCIA puestos mejor que en el ranking oficial."""
    oficial = {r["jugador_id"]: r["posicion"] for r in ranking if r["sexo"] == sexo}
    filas = []
    for r in score:
        if r["sexo"] != sexo or not r.get("puesto_score") or r["puesto_score"] > TOP_SCORE:
            continue
        if r["jugador_id"] not in oficial:
            continue
        dif = oficial[r["jugador_id"]] - r["puesto_score"]
        if dif >= MIN_DIFERENCIA:
            filas.append({**r, "puesto_oficial": oficial[r["jugador_id"]], "diferencia": dif})
    filas.sort(key=lambda r: (-r["diferencia"], r["puesto_score"]))
    return filas[:N_JUGADORES]


def _dibujar(top: list[dict], titulo: str, sexo: str, fecha: str, tamano: tuple[float, float], tema: Tema, registro: str) -> plt.Figure:
    colores = colores_tema(tema)
    fig, ax = nueva_figura(tamano, tema)
    nombres = [r["jugador_nombre"] for r in top]
    y = list(range(len(top)))
    for i, r in enumerate(top):
        ax.plot([r["puesto_oficial"], r["puesto_score"]], [i, i], color=colores["grid"], linewidth=3, zorder=2)
        ax.scatter([r["puesto_oficial"]], [i], s=110, color=GRIS_PARED, zorder=3)
        ax.scatter([r["puesto_score"]], [i], s=150, color=CRISTAL, zorder=4)
        # Eje invertido (n.º 1 a la derecha): «- 1.5» cae a la derecha del punto en pantalla.
        ax.text(r["puesto_score"] - 1.5, i, f"n.º {r['puesto_score']}", va="center", ha="left",
                fontproperties=Fuentes.cifra(), fontsize=11, color=colores["texto_principal"])
        ax.text(r["puesto_oficial"] + 1.5, i, f"n.º {r['puesto_oficial']}", va="center", ha="right",
                fontproperties=Fuentes.cifra(), fontsize=10, color=colores["texto_secundario"])
    ax.set_yticks(y)
    ax.set_yticklabels(nombres, fontsize=12)
    ax.invert_yaxis()
    margen_izq = margen_etiquetas_y(fig, nombres, fontsize_pt=12)
    maximo = max(r["puesto_oficial"] for r in top)
    minimo = min(r["puesto_score"] for r in top)
    ax.set_xlim(maximo + 10, minimo - 10)  # el n.º 1 a la derecha: mejor puesto, más a la derecha
    ax.set_xticks([])
    limpiar_ejes(ax, tema)
    ax.scatter([], [], s=110, color=GRIS_PARED, label="Ranking oficial")
    ax.scatter([], [], s=150, color=CRISTAL, label="PadelDB Score")
    leyenda = ax.legend(loc="lower left", frameon=False, prop=Fuentes.texto(), fontsize=10, ncol=2,
                        bbox_to_anchor=(0, -0.08))
    for t in leyenda.get_texts():
        t.set_color(colores["texto_secundario"])

    sexo_txt = "masculino" if sexo == "M" else "femenino"
    pildora_serie(fig, SERIE, tema)
    top_grafico = titulo_y_subtitulo(
        fig, titulo,
        f"Puesto en el ranking oficial y en el PadelDB Score (nivel según la calidad de cada partido) · {sexo_txt}",
        tema,
    )
    pie_de_grafico(fig, f"FIP / Premier Padel · padelapi.org · PadelDB Score — {fecha}", tema, registro)
    fig.subplots_adjust(left=margen_izq, right=1 - MARGEN_DERECHO, top=top_grafico,
                        bottom=0.13 if tamano == TAMANO_X else 0.11)
    return fig


def build(sexo: str = "M", *, registro: str | None = None, out_dir: Path | None = None) -> dict:
    dt_dir = _latest_dir(GOLD_ROOT)
    fecha = dt_dir.name.removeprefix("fecha_dato=")
    score = json.loads((dt_dir / "data.json").read_text(encoding="utf-8"))
    ranking = json.loads((_latest_dir(RANKING_ROOT) / "data.json").read_text(encoding="utf-8"))
    top = seleccionar(score, ranking, sexo)
    if not top:
        raise SystemExit(f"Nadie del top {TOP_SCORE} del Score está {MIN_DIFERENCIA}+ puestos por encima de su ranking (sexo={sexo})")

    primero = top[0]
    cabeza = Lider([primero], es_pareja=False)
    titulo = f"{apellido(primero['jugador_nombre'])}: n.º {primero['puesto_oficial']} del ranking, n.º {primero['puesto_score']} por nivel"
    registro = registro or siguiente_registro()
    out_dir = out_dir or (OUT_ROOT / fecha)
    out_dir.mkdir(parents=True, exist_ok=True)
    salidas: dict[str, Path] = {}
    for tamano, sufijo in ((TAMANO_X, "16x9"), (TAMANO_IG, "4x5")):
        fig = _dibujar(top, titulo, sexo, fecha, tamano, "claro", registro)
        out_file = out_dir / f"infravalorados_{sexo.lower()}_{sufijo}.png"
        guardar_figura(fig, out_file, "claro")
        plt.close(fig)
        salidas[sufijo] = out_file

    return {
        "avisos": [],
        "registro": registro,
        "serie": SERIE,
        "tabla_gold": "padeldb_score",
        "fecha_dato": fecha,
        "values": values_con_lider(cabeza, {
            "puesto_ranking_oficial": primero["puesto_oficial"],
            "puesto_padeldb_score": primero["puesto_score"],
            "score": primero["score"],
            "circuito": "masculino" if sexo == "M" else "femenino",
        }),
        "ranking": [(r["jugador_nombre"], r["diferencia"]) for r in top],
        "fuente_txt": f"FIP / Premier Padel · padelapi.org · PadelDB Score — {fecha}",
        "png_16x9": salidas["16x9"],
        "png_4x5": salidas["4x5"],
    }


if __name__ == "__main__":
    build("M")
    build("F")
