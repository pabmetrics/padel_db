"""Momentum (11/12/2026) — quién llega mejor, según el PadelDB Score.

Sustituye a «Forma reciente» (% de victorias en 8 semanas), que premiaba
jugar más torneos (Pablo). El Momentum son los puntos de PadelDB Score
ganados o perdidos en los últimos 10 partidos de cada jugador: rendimiento
por encima o por debajo de lo esperado contra esos rivales, con el mismo
número de partidos para todos (ver `transform/build_gold_padeldb_score.py`).

Por pareja (en pádel la unidad es la pareja): sus últimos 10 partidos
juntos (`gold/padeldb_score_parejas`). Entran las parejas actuales de los
jugadores del top 30 del ranking oficial (criterio editorial de Pablo): la
pareja con la que cada uno jugó su último partido.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt

from content.chart_factory.lideres import Lider, apellido, values_con_lider
from content.chart_factory.marca import (
    CORAL,
    CRISTAL,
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
GOLD_ROOT = REPO_ROOT / "gold" / "padeldb_score_parejas"
RANKING_ROOT = REPO_ROOT / "gold" / "ranking_semana"
OUT_ROOT = REPO_ROOT / "queue"
SERIE = "Momentum"
TOP_RANKING = 30
N_BARRAS = 10


def _latest_dir(root: Path) -> Path:
    dirs = sorted((p for p in root.glob("fecha_dato=*") if p.is_dir()), key=lambda p: p.name)
    if not dirs:
        raise SystemExit(f"No hay datos en {root}")
    return dirs[-1]


def seleccionar(parejas: list[dict], ranking: list[dict], sexo: str) -> list[dict]:
    """Pareja actual (la de su último partido) de cada jugador del top 30, de más a menos Momentum."""
    top30 = {r["jugador_id"] for r in ranking if r["sexo"] == sexo and r["posicion"] <= TOP_RANKING}
    actual: dict[str, dict] = {}
    for r in parejas:
        for j in (r["jugador_1_id"], r["jugador_2_id"]):
            if j in top30 and (j not in actual or r["ultimo_partido"] > actual[j]["ultimo_partido"]):
                actual[j] = r
    elegidas = {id(r): r for r in actual.values() if r["publicable"]}.values()
    return sorted(elegidas, key=lambda r: (-r["momentum"], r["pareja"]))[:N_BARRAS]


def etiqueta(r: dict) -> str:
    return " / ".join(apellido(n) for n in r["pareja"].split(" / "))


def _cifra(v: float) -> str:
    return f"{v:+.0f}".replace("-", "−")


def _dibujar(top: list[dict], titulo: str, sexo: str, fecha: str, tamano: tuple[float, float], tema: Tema, registro: str) -> plt.Figure:
    colores = colores_tema(tema)
    fig, ax = nueva_figura(tamano, tema)
    nombres = [etiqueta(r) for r in top]
    valores = [r["momentum"] for r in top]
    y = list(range(len(top)))
    ax.barh(y, valores, color=[CRISTAL if v >= 0 else CORAL for v in valores], height=0.62, zorder=3)
    ax.invert_yaxis()
    ax.set_yticks(y)
    ax.set_yticklabels(nombres, fontsize=12)
    margen_izq = margen_etiquetas_y(fig, nombres, fontsize_pt=12)
    ax.set_xticks([])
    ax.axvline(0, color=colores["texto_secundario"], linewidth=0.8, zorder=4)
    limpiar_ejes(ax, tema)
    maximo = max(abs(v) for v in valores) or 1
    ax.set_xlim(min(0, min(valores)) - maximo * 0.05, max(valores) + maximo * 0.75)
    for i, r in enumerate(top):
        detalle = f"{r['victorias_ult']}/{r['momentum_partidos']} victorias"
        if r.get("pct_puntos_ult") is not None:
            detalle += f" · {r['pct_puntos_ult']:.0f}% puntos".replace(".", ",")
        elif r.get("pct_juegos_ult") is not None:
            detalle += f" · {r['pct_juegos_ult']:.0f}% juegos".replace(".", ",")
        x = max(r["momentum"], 0) + maximo * 0.03
        ax.text(x, i, _cifra(r["momentum"]), va="center", ha="left", fontproperties=Fuentes.cifra(),
                fontsize=11, color=colores["texto_principal"])
        ax.text(x + maximo * 0.17, i, detalle, va="center", ha="left", fontproperties=Fuentes.texto(),
                fontsize=9.5, color=colores["texto_secundario"])

    sexo_txt = "masculino" if sexo == "M" else "femenino"
    pildora_serie(fig, SERIE, tema)
    top_grafico = titulo_y_subtitulo(
        fig,
        titulo,
        f"Puntos de PadelDB Score ganados en sus últimos 10 partidos juntos, según el nivel del rival · {sexo_txt}",
        tema,
    )
    pie_de_grafico(fig, f"padelapi.org + Premier Padel · PadelDB Score — {fecha}", tema, registro)
    fig.subplots_adjust(left=margen_izq, right=1 - MARGEN_DERECHO, top=top_grafico,
                        bottom=0.1 if tamano == TAMANO_X else 0.09)
    return fig


def build(sexo: str = "M", *, registro: str | None = None, out_dir: Path | None = None) -> dict:
    """`registro` y `out_dir` para vistas previas (no gastan número ni tocan la cola)."""
    dt_dir = _latest_dir(GOLD_ROOT)
    fecha = dt_dir.name.removeprefix("fecha_dato=")
    parejas = json.loads((dt_dir / "data.json").read_text(encoding="utf-8"))
    ranking = json.loads((_latest_dir(RANKING_ROOT) / "data.json").read_text(encoding="utf-8"))
    top = seleccionar(parejas, ranking, sexo)
    if not top:
        raise SystemExit(f"Sin Momentum publicable del top 30 (sexo={sexo}) en {fecha}")

    primera = top[0]
    avisos = ([f"empate en cabeza de Momentum con {top[1]['pareja']}: el titular nombra solo a {primera['pareja']}"]
              if len(top) > 1 and top[1]["momentum"] == primera["momentum"] else [])
    cabeza = Lider([{"jugador_nombre": n} for n in primera["pareja"].split(" / ")], es_pareja=True, avisos=avisos)
    titulo = f"{etiqueta(primera)}, la pareja que mejor llega"
    registro = registro or siguiente_registro()
    out_dir = out_dir or (OUT_ROOT / fecha)
    out_dir.mkdir(parents=True, exist_ok=True)

    salidas: dict[str, Path] = {}
    for tamano, sufijo in ((TAMANO_X, "16x9"), (TAMANO_IG, "4x5")):
        fig = _dibujar(top, titulo, sexo, fecha, tamano, "claro", registro)
        out_file = out_dir / f"momentum_{sexo.lower()}_{sufijo}.png"
        guardar_figura(fig, out_file, "claro")
        plt.close(fig)
        salidas[sufijo] = out_file

    fila = primera
    return {
        "avisos": cabeza.avisos,
        "registro": registro,
        "serie": SERIE,
        "tabla_gold": "padeldb_score_parejas",
        "fecha_dato": fecha,
        "values": values_con_lider(cabeza, {
            "momentum": fila["momentum"],
            "partidos": fila["momentum_partidos"],
            "victorias": fila["victorias_ult"],
            "pct_puntos": fila.get("pct_puntos_ult"),
            "pct_juegos": fila.get("pct_juegos_ult"),
            "score_pareja": fila["score_pareja"],
            "circuito": "masculino" if sexo == "M" else "femenino",
        }),
        "ranking": [(etiqueta(r), r["momentum"]) for r in top],
        "fuente_txt": f"padelapi.org + Premier Padel · PadelDB Score — {fecha}",
        "png_16x9": salidas["16x9"],
        "png_4x5": salidas["4x5"],
    }


if __name__ == "__main__":
    build("M")
    build("F")
