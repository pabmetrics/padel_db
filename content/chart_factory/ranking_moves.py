"""#RankingLunes — gráfico de movimientos de la semana.

Primera serie migrada a la plantilla de marca completa de Fase 4
(`content/chart_factory/marca.py`): tipografía real (Space Grotesk / IBM
Plex), píldora de serie, número de registro correlativo, pie con fuente y
@padeldb_, y las dos variantes claras/oscuras en los dos tamaños de
exportación (doc 02 §1.2).
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt

from content.chart_factory.marca import (
    CORAL,
    CRISTAL,
    TAMANO_IG,
    TAMANO_X,
    Fuentes,
    Tema,
    colores_tema,
    guardar_figura,
    MARGEN_DERECHO,
    limpiar_ejes,
    margen_etiquetas_y,
    nueva_figura,
    pie_de_grafico,
    pildora_serie,
    siguiente_registro,
    titulo_y_subtitulo,
)
from content.chart_factory.lideres import agrupar_parejas, etiqueta, lider, values_con_lider

REPO_ROOT = Path(__file__).resolve().parents[2]
GOLD_ROOT = REPO_ROOT / "gold" / "ranking_movimientos_semana"
OUT_ROOT = REPO_ROOT / "queue"

FUENTE_TXT = "FIP / Premier Padel · padelapi.org · elaboración propia"
N_JUGADORES = 8
# Criterio editorial, no técnico: con una subida máxima menor que esto el
# titular ("mayor subida de la semana") no tiene gancho (el ejemplo del doc
# 02 §4 es +14). El gráfico sale igual; el candidato queda sin borrador.
UMBRAL_SUBIDA_PUBLICABLE = 10


def _latest_dir(root: Path) -> Path:
    dirs = sorted((p for p in root.glob("fecha_dato=*") if p.is_dir()), key=lambda p: p.name)
    if not dirs:
        raise SystemExit(f"No hay datos en {root}")
    return dirs[-1]


def _dibujar(top: list[dict], sexo: str, fecha: str, tamano: tuple[float, float], tema: Tema, registro: str) -> plt.Figure:
    colores = colores_tema(tema)
    fig, ax = nueva_figura(tamano, tema)

    nombres = [etiqueta(r) for r in top]
    valores = [r["posicion_diff_semana"] for r in top]
    colores_barra = [CRISTAL if v > 0 else CORAL for v in valores]

    y_pos = range(len(top))
    ax.barh(y_pos, valores, color=colores_barra, height=0.6, zorder=3)
    ax.set_yticks(list(y_pos))
    ax.set_yticklabels(nombres, fontsize=12)
    margen_izq = margen_etiquetas_y(fig, nombres, fontsize_pt=12)
    ax.axvline(0, color=colores["grid"], linewidth=1)
    ax.xaxis.grid(True, color=colores["grid"], linewidth=0.6, alpha=0.6, zorder=0)
    ax.set_axisbelow(True)
    ax.set_xticks([])
    limpiar_ejes(ax, tema)

    max_abs = max(abs(v) for v in valores)
    ax.set_xlim(-max_abs * 1.35, max_abs * 1.35)

    for i, r in enumerate(top):
        signo = "+" if r["posicion_diff_semana"] > 0 else ""
        etiqueta = f"{signo}{int(r['posicion_diff_semana'])} (#{r['posicion']})"
        offset = max_abs * 0.02
        if r["posicion_diff_semana"] > 0:
            x, align = r["posicion_diff_semana"] + offset, "left"
        else:
            x, align = r["posicion_diff_semana"] - offset, "right"
        ax.text(x, i, etiqueta, va="center", ha=align, fontproperties=Fuentes.cifra(), fontsize=11, color=colores["texto_principal"])

    sexo_txt = "masculino" if sexo == "M" else "femenino"
    top_subida = max(top, key=lambda r: r["posicion_diff_semana"])
    pildora_serie(fig, "#RankingLunes", tema)
    top_grafico = titulo_y_subtitulo(
        fig,
        f"Δ +{int(top_subida['posicion_diff_semana'])}: la mayor subida de la semana",
        f"Movimientos del ranking {sexo_txt} · puestos ganados o perdidos, semana del {fecha}",
        tema,
    )
    pie_de_grafico(fig, f"{FUENTE_TXT} — {fecha}", tema, registro)

    if tamano == TAMANO_X:
        fig.subplots_adjust(left=margen_izq, right=1 - MARGEN_DERECHO, top=top_grafico, bottom=0.1)
    else:
        fig.subplots_adjust(left=margen_izq, right=1 - MARGEN_DERECHO, top=top_grafico, bottom=0.09)

    return fig


def build(sexo: str = "M") -> dict:
    """Genera las 3 variantes del gráfico y devuelve los metadatos del
    candidato (doc 03 §6: registro, serie, values, fuente_txt, rutas a los
    PNG) para que `copy_factory` pueda escribir el texto sin tener que
    recalcular qué dato es el titular — `values` es exactamente el dato
    que ya destaca el título del propio gráfico."""
    dt_dir = _latest_dir(GOLD_ROOT)
    fecha = dt_dir.name.removeprefix("fecha_dato=")
    rows = json.loads((dt_dir / "data.json").read_text(encoding="utf-8"))

    candidatos = [r for r in rows if r["publicable"] and r["sexo"] == sexo]
    candidatos.sort(key=lambda r: -abs(r["posicion_diff_semana"]))
    top = agrupar_parejas(candidatos, "posicion_diff_semana", "posicion")[:N_JUGADORES]
    top.sort(key=lambda r: r["posicion_diff_semana"])  # mayor caída arriba, mayor subida abajo

    if not top:
        raise SystemExit(f"Sin movimientos publicables para sexo={sexo} en {fecha}")

    out_dir = OUT_ROOT / fecha
    out_dir.mkdir(parents=True, exist_ok=True)
    registro = siguiente_registro()

    salidas: dict[str, Path] = {}
    for tema, tamano, sufijo in (("claro", TAMANO_X, "16x9"), ("claro", TAMANO_IG, "4x5"), ("oscuro", TAMANO_X, "16x9_oscuro")):
        fig = _dibujar(top, sexo, fecha, tamano, tema, registro)
        out_file = out_dir / f"ranking_movimientos_{sexo.lower()}_{sufijo}.png"
        guardar_figura(fig, out_file, tema)
        plt.close(fig)
        salidas[sufijo] = out_file
        print(f"{registro} {out_file.relative_to(REPO_ROOT)}")

    cabeza = lider(top, "posicion_diff_semana", "posicion")
    top_subida = cabeza.fila
    sexo_txt = "masculino" if sexo == "M" else "femenino"
    subida = int(top_subida["posicion_diff_semana"])
    avisos = list(cabeza.avisos)
    if subida < UMBRAL_SUBIDA_PUBLICABLE:
        avisos.append(f"mayor subida de la semana: {subida:+d} puestos, por debajo del umbral de {UMBRAL_SUBIDA_PUBLICABLE}")
    return {
        "publicable": subida >= UMBRAL_SUBIDA_PUBLICABLE,
        "avisos": avisos,
        "registro": registro,
        "serie": "#RankingLunes",
        "tabla_gold": "ranking_movimientos_semana",
        "fecha_dato": fecha,
        "values": values_con_lider(cabeza, {
            "delta_puestos": subida,
            "posicion": top_subida["posicion"],
            "circuito": sexo_txt,
        }),
        "fuente_txt": f"{FUENTE_TXT} — {fecha}",
        "png_16x9": salidas["16x9"],
        "png_4x5": salidas["4x5"],
    }


if __name__ == "__main__":
    # Una semana sin movimientos en un circuito no es un fallo: no debe
    # tumbar el job (y con él el commit de silver/gold) ni saltarse el otro.
    for sexo in ("M", "F"):
        try:
            build(sexo)
        except SystemExit as e:
            print(e)
