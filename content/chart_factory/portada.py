"""Portada de carrusel para Instagram (13/12/2026, petición de Pablo).

Los carruseles quedan mejor si la primera imagen engancha: fondo pista, titular
grande, el protagonista resaltado en bola, hasta tres cifras gancho y «Desliza».
Sin fotos de jugadores (reglas de PadelDB): iniciales en círculo, como en la web.

    from content.chart_factory.portada import portada
    portada(Path("…/portada_4x5.png"), kicker="Así ganaron las Finals",
            titulo="Campeones de las Finals", destacado="Lebrón / Augsburger",
            cifras=[("404", "minutos en pista"), ("68,3 %", "puntos al saque"), ("+62", "de PadelDB Score")],
            iniciales=["JL", "LA"], fuente="Premier Padel · PadelDB Score, elaboración propia")
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, FancyBboxPatch

from content.chart_factory.marca import (ARENA, BOLA, CRISTAL, PISTA, TAMANO_IG, TAMANO_X, Fuentes, _envolver_texto,
                                         guardar_figura, nueva_figura, pie_de_grafico, pildora_serie)

LINEA = "#1C4374"  # líneas de pista sobre el fondo oscuro


def _pista(fig, v: bool) -> None:
    """Motivo de fondo: líneas de una pista vista desde arriba, a la derecha y recortadas."""
    kw = dict(transform=fig.transFigure, facecolor="none", edgecolor=LINEA, linewidth=2.2, zorder=0)
    x, y, w, h = (0.58, 0.30, 0.62, 0.80) if v else (0.66, 0.10, 0.50, 1.0)
    fig.patches.append(plt.Rectangle((x, y), w, h, **kw))
    fig.lines.append(plt.Line2D([x, x + w], [y + h / 2, y + h / 2], transform=fig.transFigure, color=LINEA, linewidth=2.2, zorder=0))
    for f in (0.23, 0.77):  # líneas de saque
        fig.lines.append(plt.Line2D([x, x + w], [y + h * f, y + h * f], transform=fig.transFigure, color=LINEA, linewidth=1.6, zorder=0))
    fig.lines.append(plt.Line2D([x + w / 2, x + w / 2], [y + h * 0.23, y + h * 0.77], transform=fig.transFigure, color=LINEA, linewidth=1.6, zorder=0))


def portada(out_file: Path, kicker: str, titulo: str, destacado: str, cifras: list[tuple[str, str]],
            fuente: str, iniciales: list[str] | None = None, tamano=TAMANO_IG) -> Path:
    tema = "oscuro"
    v = tamano[1] > tamano[0]
    fig, ax = nueva_figura(tamano, tema); ax.set_axis_off()
    alto_in = fig.get_size_inches()[1]
    tx = lambda x, y, t, **k: fig.text(x, y, t, transform=fig.transFigure, **k)
    _pista(fig, v)
    pildora_serie(fig, kicker, tema)
    x0 = 0.06

    # iniciales en círculo (como el avatar de la web), solapadas
    y = 0.76 if v else 0.74
    if iniciales:
        r = 0.065 if v else 0.055
        aspecto = tamano[0] / tamano[1]
        for i, ini in enumerate(iniciales[:2]):
            cx = x0 + r / aspecto + i * r * 1.45 / aspecto
            # en coordenadas de figura un círculo necesita ancho corregido por el aspecto
            fig.patches.append(Ellipse((cx, y), 2 * r / aspecto, 2 * r, transform=fig.transFigure,
                                       facecolor=CRISTAL if i == 0 else ARENA, edgecolor=PISTA, linewidth=5, zorder=3 + i))
            tx(cx, y, ini, ha="center", va="center", fontproperties=Fuentes.titulo(), fontsize=30 if v else 26,
               color=PISTA, zorder=6)
        y -= r + (0.08 if v else 0.09)

    # titular grande y protagonista en bola
    fs = 60 if v else 48
    lineas = _envolver_texto(fig, titulo, Fuentes.titulo(), fs, 0.66 if v else 0.58)
    paso = fs * 1.12 / 72 / alto_in
    for i, l in enumerate(lineas[:3]):
        tx(x0, y - i * paso, l, ha="left", va="top", fontproperties=Fuentes.titulo(), fontsize=fs, color=ARENA, zorder=5)
    y -= paso * min(len(lineas), 3) + (0.02 if v else 0.03)
    fs2 = 38 if v else 32
    for i, l in enumerate(_envolver_texto(fig, destacado, Fuentes.titulo(), fs2, 0.86 if v else 0.62)[:2]):
        tx(x0, y - i * fs2 * 1.15 / 72 / alto_in, l, ha="left", va="top", fontproperties=Fuentes.titulo(), fontsize=fs2, color=BOLA, zorder=5)

    # cifras gancho
    yc = 0.24 if v else 0.27
    ancho = (0.88 if v else 0.56) / max(len(cifras), 1)
    for i, (valor, etiqueta) in enumerate(cifras[:3]):
        xc = x0 + i * ancho
        fig.lines.append(plt.Line2D([xc, xc], [yc - 0.045, yc + 0.045], transform=fig.transFigure, color=CRISTAL, linewidth=3, zorder=5))
        tx(xc + 0.015, yc + 0.012, valor, ha="left", va="center", fontproperties=Fuentes.cifra(), fontsize=30 if v else 28, color=BOLA, zorder=5)
        tx(xc + 0.015, yc - 0.03, etiqueta, ha="left", va="center", fontproperties=Fuentes.texto(), fontsize=13, color=ARENA, zorder=5)

    # llamada a deslizar
    if v:
        fig.patches.append(FancyBboxPatch((0.70, 0.095), 0.24, 0.05, boxstyle="round,pad=0,rounding_size=0.025",
                                          transform=fig.transFigure, facecolor=BOLA, edgecolor="none", zorder=5))
        tx(0.82, 0.12, "Desliza  →", ha="center", va="center", fontproperties=Fuentes.titulo_medio(), fontsize=17, color=PISTA, zorder=6)
    pie_de_grafico(fig, fuente, tema)
    guardar_figura(fig, out_file, tema); plt.close(fig)
    return out_file
