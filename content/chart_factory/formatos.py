"""Formatos alternativos al gráfico de cada serie (10/12/2026).

Pablo veía la cola repetitiva: cada serie sale siempre con el mismo tipo de
gráfico. Con los mismos `values` del candidato, estos formatos cuentan el
dato de otra manera, con la misma marca:

- **cifra**: una cifra grande, qué significa y de quién es.
- **pregunta**: una tarjeta con la pregunta y otra con la respuesta (X e
  Instagram: dos imágenes; en vídeo, la respuesta al final).

`dato_principal()` decide, por serie, cuál es la cifra y cuál la pregunta.
Si una serie no está aquí, solo tiene su gráfico.

**Las preguntas por defecto son de líder** («¿qué pareja remonta más…?»):
solo son ciertas con los `values` que eligen los gráficos de la cola (la
fila de cabeza). Con cualquier otra fila hay que pasar `pregunta=` propia;
el 10/12 salió «¿quién remonta más?» con una pareja de las que menos.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt

from content.chart_factory.marca import (
    DPI,
    TAMANO_IG,
    TAMANO_X,
    Fuentes,
    _envolver_texto,
    colores_tema,
    formato_es,
    guardar_figura,
    pie_de_grafico,
    pildora_serie,
)

FORMATOS = ("grafico", "pregunta", "cifra")


def _circ(values: dict[str, Any]) -> str:
    return {"masculino": "masculino", "femenino": "femenino"}.get(values.get("circuito", ""), "")


def _pct(v: float) -> str:
    return f"{formato_es(v, 1 if v % 1 else 0)} %"


def dato_principal(serie: str, v: dict[str, Any]) -> dict[str, str] | None:
    """{cifra, etiqueta, quien, pregunta} del candidato, o None si la serie
    no tiene formato alternativo. Todo sale de `values`: nada se inventa."""
    c = _circ(v)
    en_c = f" del circuito {c}" if c else ""
    try:
        if serie == "#ParejasEnDatos":
            return {"cifra": formato_es(v["duracion_dias"]), "etiqueta": "días jugando juntos",
                    "quien": f"{v['jugador_1']} / {v['jugador_2']}",
                    "pregunta": f"¿Qué pareja{en_c} lleva más tiempo junta?"}
        if serie == "Forma reciente":
            return {"cifra": _pct(v["pct_victorias"]),
                    "etiqueta": f"de victorias ({v['victorias']} de {v['partidos']}) en las últimas 8 semanas",
                    "quien": v["pareja"], "pregunta": f"¿Quién llega en mejor forma{en_c}?"}
        if serie == "Infravalorados":
            return {"cifra": f"n.º {v['puesto_padeldb_score']}",
                    "etiqueta": f"por nivel en el PadelDB Score; n.º {v['puesto_ranking_oficial']} en el ranking oficial",
                    "quien": v["jugador"], "pregunta": f"¿Quién{en_c} juega muy por encima de su ranking?"}
        if serie == "Momentum":
            return {"cifra": f"+{formato_es(round(v['momentum']))}" if v["momentum"] > 0 else formato_es(round(v["momentum"])),
                    "etiqueta": f"puntos de PadelDB Score en sus últimos {v['partidos']} partidos juntos ({v['victorias']} victorias)",
                    "quien": v["pareja"], "pregunta": f"¿Qué pareja{en_c} llega mejor, según el nivel de sus rivales?"}
        if serie == "Tercer set":
            return {"cifra": _pct(v["pct_tercer_set"]),
                    "etiqueta": f"de terceros sets ganados ({v['terceros_sets_ganados']} de {v['terceros_sets']})",
                    "quien": v["pareja"], "pregunta": f"Si el partido se va al tercer set, ¿qué pareja{en_c} es la más fiable?"}
        if serie == "Remontadas":
            return {"cifra": _pct(v["pct_remontada"]),
                    "etiqueta": f"de partidos remontados tras perder el primer set (media del circuito: {_pct(v['pct_remontada_circuito'])})",
                    "quien": v["pareja"], "pregunta": f"¿Qué pareja{en_c} remonta más tras perder el primer set?"}
        if serie == "Matagigantes":
            return {"cifra": formato_es(v["victorias"]),
                    "etiqueta": f"victorias ante parejas con mejor ranking en {v['temporada']}",
                    "quien": v["pareja"], "pregunta": f"¿Qué pareja{en_c} gana más a parejas con mejor ranking?"}
        if serie == "#StatsDePista":
            return {"cifra": _pct(v["pct_puntos_resto"]), "etiqueta": f"de puntos ganados al resto en {v['temporada']}",
                    "quien": v["pareja"], "pregunta": f"¿Qué pareja{en_c} hace más daño al resto?"}
        if serie == "Saque y resto":
            # El gráfico elige a la pareja por % de puntos totales, no por saque ni resto.
            return {"cifra": _pct(v["pct_puntos_totales"]),
                    "etiqueta": f"de todos los puntos que juegan en {v['temporada']} (con su saque: {_pct(v['pct_puntos_saque'])})",
                    "quien": v["pareja"], "pregunta": f"¿Qué pareja{en_c} gana más puntos de todos los que juega?"}
        if serie == "Cierre de torneo":
            return {"cifra": f"{formato_es(v['ganancias_eur'])} €",
                    "etiqueta": f"en premios esta temporada, en {v['n_torneos']} torneos",
                    "quien": v["pareja"], "pregunta": f"¿Qué pareja{en_c} ha ganado más dinero en premios este año?"}
        if serie == "Cara a cara":
            return {"cifra": f"{v['victorias_pareja_1']}-{v['victorias_pareja_2']}",
                    "etiqueta": f"en sus {v['total_enfrentamientos']} enfrentamientos",
                    "quien": f"{v['pareja_1']} contra {v['pareja_2']}",
                    "pregunta": f"{v['pareja_1']} contra {v['pareja_2']}: ¿cómo va el cara a cara?"}
        if serie == "#RankingLunes" and "ventaja_puntos" in v:
            # La ventaja es sobre el siguiente jugador del ranking individual (los líderes suelen empatar en el n.º 1).
            n = v["segundo_puesto"]
            return {"cifra": formato_es(v["ventaja_puntos"]), "etiqueta": f"puntos de ventaja sobre el n.º {n} del ranking",
                    "quien": v["pareja"], "pregunta": f"¿Cuántos puntos sacan los números 1{en_c} al n.º {n} del ranking?"}
        if serie == "Carrera a las Finals":
            return {"cifra": formato_es(v["puntos_que_le_faltan"]),
                    "etiqueta": f"puntos separan a {v['jugador_primero_fuera']} de las Finals ({v['plazas']} plazas)",
                    "quien": f"Última dentro: {v['jugador_ultimo_dentro']}" if c == "femenino" else f"Último dentro: {v['jugador_ultimo_dentro']}",
                    "pregunta": f"¿Por cuántos puntos se queda fuera de las Finals {v['jugador_primero_fuera']}?"}
        if serie == "Perfil del top 100":
            return {"cifra": formato_es(v["n_jugadores"]), "etiqueta": f"de los 100 mejores del circuito {c} son de {v['pais']}",
                    "quien": "Top 100 del ranking", "pregunta": f"¿Cuántos jugadores de {v['pais']} hay en el top 100{en_c}?"}
        if serie == "Pádel Mercado" and "licencias_ultimo" in v:
            return {"cifra": formato_es(v["licencias_ultimo"]),
                    "etiqueta": f"licencias federadas en {v['anio_ultimo']} (en {v['anio_primero']} eran {formato_es(v['licencias_primero'])})",
                    "quien": "Pádel federado en España",
                    "pregunta": f"¿Cuántas licencias de pádel había en España en {v['anio_ultimo']}?"}
    except (KeyError, TypeError):
        return None
    return None


def _tarjeta(tamano: tuple[float, float], tema: str, serie: str, fuente_txt: str, registro: str,
             bloques: list[tuple[str, str, float, str]], out_file: Path) -> Path:
    """Tarjeta de marca con bloques de texto apilados y centrados en vertical.
    Cada bloque: (texto, fuente, tamaño en pt, color: clave de `colores_tema`)."""
    colores = colores_tema(tema)
    fig = plt.figure(figsize=tamano, dpi=DPI)
    fig.patch.set_facecolor(colores["fondo"])
    pildora_serie(fig, serie, tema)
    alto_in = tamano[1]
    fuentes = {"titulo": Fuentes.titulo(), "medio": Fuentes.titulo_medio(), "texto": Fuentes.texto()}
    lineas: list[tuple[str, str, float, str, float]] = []  # texto, fuente, pt, color, alto (fracción)
    for texto, fuente, pt, color in bloques:
        # Nunca se corta texto: se reduce la letra hasta que quepa en 4 líneas (10/12: se
        # cortaba la pregunta y quedaba sin el final); si ni así cabe, error.
        minimo = pt * 0.6
        envuelto = _envolver_texto(fig, texto, fuentes[fuente], pt, 0.86)
        while len(envuelto) > 4 and pt * 0.9 >= minimo:
            pt *= 0.9
            envuelto = _envolver_texto(fig, texto, fuentes[fuente], pt, 0.86)
        if len(envuelto) > 4:
            plt.close(fig)
            raise ValueError(f"texto demasiado largo para la tarjeta: {texto[:60]!r}…")
        for linea in envuelto:
            interlineado = 1.15 if pt >= 60 else 1.3
            lineas.append((linea, fuente, pt, color, pt * interlineado / 72 / alto_in))
        lineas.append(("", fuente, pt, color, 0.35 / alto_in))  # aire entre bloques
    lineas.pop()
    total = sum(l[4] for l in lineas)
    y = 0.52 + total / 2
    for linea, fuente, pt, color, h in lineas:
        y -= h
        if linea:
            fig.text(0.06, y + h * 0.15, linea, transform=fig.transFigure, fontproperties=fuentes[fuente],
                     fontsize=pt, color=colores[color], ha="left", va="baseline")
    pie_de_grafico(fig, fuente_txt, tema, registro)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    guardar_figura(fig, out_file, tema)
    plt.close(fig)
    return out_file


def dibujar(formato: str, serie: str, values: dict[str, Any], fuente_txt: str, registro: str,
            out_dir: Path, tema: str = "oscuro", pregunta: str | None = None,
            pista: str = "La respuesta, en la siguiente imagen →") -> dict[str, Path]:
    """PNG del formato en los dos tamaños. «pregunta» devuelve también la
    tarjeta de respuesta (`respuesta_16x9`/`respuesta_4x5`)."""
    if formato not in ("cifra", "pregunta"):
        raise ValueError(f"formato desconocido: {formato!r}")
    dato = dato_principal(serie, values)
    if dato is None:
        raise ValueError(f"la serie {serie!r} no tiene formato {formato!r}")
    if pregunta:
        dato = {**dato, "pregunta": pregunta}
    base = registro.lstrip("#")
    salidas: dict[str, Path] = {}
    for clave, tamano in (("16x9", TAMANO_X), ("4x5", TAMANO_IG)):
        vertical = tamano == TAMANO_IG
        respuesta = [(dato["cifra"], "titulo", 120 if vertical else 110, "enfasis"),
                     (dato["quien"], "medio", 30 if vertical else 28, "texto_principal"),
                     (dato["etiqueta"], "texto", 22, "texto_secundario")]
        if formato == "cifra":
            salidas[clave] = _tarjeta(tamano, tema, serie, fuente_txt, registro, respuesta,
                                      out_dir / f"{base}_cifra_{clave}.png")
        else:
            pregunta = [("PREGUNTA", "medio", 18, "enfasis"),
                        (dato["pregunta"], "titulo", 48 if vertical else 44, "texto_principal"),
                        (pista, "texto", 22, "texto_secundario")]
            salidas[clave] = _tarjeta(tamano, tema, serie, fuente_txt, registro, pregunta,
                                      out_dir / f"{base}_pregunta_{clave}.png")
            salidas[f"respuesta_{clave}"] = _tarjeta(tamano, tema, serie, fuente_txt, registro,
                                                     [("RESPUESTA", "medio", 18, "enfasis"), *respuesta],
                                                     out_dir / f"{base}_respuesta_{clave}.png")
    return salidas


def texto_pregunta(serie: str, values: dict[str, Any], fuente_txt: str) -> dict[str, str]:
    """Borradores del formato pregunta. Sin LLM: la pregunta es fija por
    serie y la respuesta va en la imagen (no en el texto, que la destaparía)."""
    dato = dato_principal(serie, values)
    if dato is None:
        raise ValueError(f"la serie {serie!r} no tiene formato pregunta")
    x = f"{dato['pregunta']}\n\nLa respuesta, en la segunda imagen 👇\n\nFuente: {fuente_txt}"
    ig = f"{dato['pregunta']}\n\nPiénsalo antes de deslizar 👉\n\nFuente: {fuente_txt}"
    return {"x": x, "instagram": ig}
