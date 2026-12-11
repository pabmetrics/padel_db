"""Orquesta `chart_factory` + `copy_factory` + la cola (doc 03 §6):
genera el gráfico, el texto, y escribe el candidato en
`queue/<fecha>/candidates.json`.

`png_16x9`/`png_4x5` guardan aquí la ruta relativa al repo (p.ej.
`queue/2026-09-21/ranking_movimientos_m_16x9.png`), no la URL pública
`https://padeldb.es/cola/...` que describe doc 03 §6 — esa URL solo existe
cuando haya web definitiva y despliegue (Fase 4, migración a Astro). Hasta
entonces, la vía de lectura de la cola es el propio repo de GitHub (doc 03
§4, "vía la URL de la web" es la alternativa que falta).
"""

from __future__ import annotations

import argparse
import shutil
from datetime import date
from pathlib import Path
from typing import Callable

from content.chart_factory import (
    carrera_finals,
    forma_reciente,
    infravalorados,
    momentum,
    ganadores,
    ganancias,
    h2h,
    licencias,
    matagigantes,
    mercado,
    parejas,
    perfil,
    pistas,
    ranking_moves,
    ranking_puntos,
    ranking_top10,
    remontadas,
    saque_resto,
    sorpresas,
    stats_resto,
    tercer_set,
    torneo_previa,
    trends,
)
from content.chart_factory import formatos
from content.chart_factory.marca import devolver_registro
from content.copy_factory.calendario import cargar_torneos, series_del_dia
from content.copy_factory.cola import QUEUE_ROOT, anadir_candidato
from content.copy_factory.copy_factory import _cliente, generar_texto
from content.copy_factory.historial import DIAS_SIN_REPETIR, candidato_repetido
from content.copy_factory.interes import es_interesante
from content.copy_factory.nombres import normalizar_nombres, verificar_nombres
from content.copy_factory.variedad import (
    SERIE_DE,
    cupo_lleno,
    elegir_formato,
    orden_sexos,
    protagonista_de_hoy,
    serie_reciente,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

# Generadores que producen un candidato por cada valor de un parámetro
# (sexo "M"/"F", o categoría "men"/"women" — cada `build()` usa el nombre
# que ya tenía antes de integrarse aquí, no se ha unificado la convención
# de chart_factory solo para esto).
GENERADORES_CON_PARAMETRO: dict[str, tuple[Callable[[str], dict], tuple[str, str]]] = {
    "ranking_top10": (ranking_top10.build, ("M", "F")),
    "ranking_puntos": (ranking_puntos.build, ("M", "F")),
    "ranking_moves": (ranking_moves.build, ("M", "F")),  # fuera del calendario desde el 29/09/2026; a mano con --serie
    "ganancias": (ganancias.build, ("M", "F")),
    "perfil": (perfil.build, ("M", "F")),
    "forma_reciente": (forma_reciente.build, ("M", "F")),  # fuera del calendario desde el 11/12/2026
    "momentum": (momentum.build, ("M", "F")),
    "infravalorados": (infravalorados.build, ("M", "F")),
    "parejas": (parejas.build, ("men", "women")),
    "h2h": (h2h.build, ("men", "women")),
    "sorpresas": (sorpresas.build, ("men", "women")),
    "stats_resto": (stats_resto.build, ("M", "F")),
    "torneo_previa": (torneo_previa.build, ("men", "women")),
    "saque_resto": (saque_resto.build, ("M", "F")),
    "remontadas": (remontadas.build, ("men", "women")),
    "matagigantes": (matagigantes.build, ("men", "women")),
    "tercer_set": (tercer_set.build, ("men", "women")),
    "carrera_finals": (carrera_finals.build, ("men", "women")),
}

# Huecos del calendario con varios ángulos (14/11/2026). Cada serie elige el
# extremo de una métrica que cambia despacio, así que muchas semanas el
# candidato repite al anterior y `historial.py` lo descarta: entonces se
# prueba el siguiente ángulo del hueco, en vez de dejar el día vacío. El
# orden rota cada semana para que los ángulos nuevos no salgan solo de
# relleno. El primer valor del parámetro es masculino y el segundo femenino
# en todos los generadores, así que se recorren a la par.
ANGULOS: dict[str, tuple[str, ...]] = {
    "stats_resto": ("stats_resto", "saque_resto"),
    "parejas": ("parejas", "remontadas"),
    "h2h": ("h2h", "matagigantes"),
    # Forma reciente (% de victorias en 8 semanas) fuera desde el 11/12/2026: premia a quien juega
    # más torneos y no mide cómo se gana (Pablo). El hueco del viernes lo cubren estos ángulos
    # y el Momentum (PadelDB Score de la pareja en sus últimos 10 partidos juntos).
    # Lunes: las subidas de puntos se alternan con Infravalorados (PadelDB Score
    # frente al ranking oficial, 11/12/2026).
    "ranking_puntos": ("ranking_puntos", "infravalorados"),
    "forma_reciente": ("momentum", "tercer_set", "remontadas", "matagigantes"),
}


def orden_angulos(hueco: str, hoy: date) -> list[str]:
    angulos = list(ANGULOS.get(hueco, (hueco,)))
    giro = hoy.isocalendar().week % len(angulos)
    return angulos[giro:] + angulos[:giro]

# Generadores de una sola serie, sin distinción de sexo/categoría.
GENERADORES_SIN_PARAMETRO: dict[str, Callable[[], dict]] = {
    "ganadores": ganadores.build,
    "pistas": pistas.build,
    "licencias": licencias.build,
    "mercado": mercado.build,
    "trends": trends.build,
}


def _ruta_relativa(p: Path) -> str:
    return str(p.relative_to(REPO_ROOT)).replace("\\", "/")


def _copiar_png(png: Path, registro: str, fecha_cola: str) -> Path:
    """Copia el PNG a `queue/<fecha_cola>/<NNNN>_<nombre>.png` (doc 03 §6).
    chart_factory dibuja siempre con el mismo nombre en
    `queue/<fecha_dato>/`, así que el siguiente gráfico de la serie pisaría
    la imagen de un candidato ya revisado o publicado; la copia con el
    registro delante es la que queda fija."""
    destino = QUEUE_ROOT / fecha_cola / f"{registro.lstrip('#')}_{png.name}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(png, destino)
    return destino


def _escribir_candidato(metadatos: dict, fecha_cola: str, filtrar_repetidos: bool = True) -> Path:
    """`metadatos` puede traer `publicable` (False si el propio gráfico sabe
    que el dato no da para un post) y `avisos`. Un candidato no publicable
    se guarda igualmente, con sus gráficos y el motivo, pero sin borrador:
    un texto pulido invita a publicarlo ("si dudas del dato, no sale")."""
    values = normalizar_nombres(metadatos["values"])
    # Un gráfico a medida o una serie pedida a mano los pide una persona: salen aunque repitan.
    if filtrar_repetidos and "pedido" not in metadatos:
        anterior = candidato_repetido(metadatos["serie"], values, date.fromisoformat(fecha_cola), queue_root=QUEUE_ROOT)
        if anterior:
            devolver_registro(metadatos["registro"])
            raise ValueError(f"repite {anterior['registro']} ({anterior['serie']}) de hace menos de "
                             f"{DIAS_SIN_REPETIR} días; no se encola")
        if mismo := protagonista_de_hoy(values, date.fromisoformat(fecha_cola), QUEUE_ROOT):
            devolver_registro(metadatos["registro"])
            raise ValueError(f"mismo protagonista que {mismo}, de hoy; no se encola")
        interesa, motivo = es_interesante(metadatos["serie"], values)
        if not interesa:
            devolver_registro(metadatos["registro"])
            raise ValueError(f"poco interés: {motivo}; no se encola")
    automatico = filtrar_repetidos and "pedido" not in metadatos and "noticia" not in metadatos
    formato = elegir_formato(metadatos["serie"], values, date.fromisoformat(fecha_cola), QUEUE_ROOT) if automatico else "grafico"
    avisos = list(metadatos.get("avisos", []))
    publicable = metadatos.get("publicable", True)

    avisos_nombres, bloquea = verificar_nombres(values)
    avisos += avisos_nombres
    publicable = publicable and not bloquea

    pngs = {"png_16x9": _ruta_relativa(_copiar_png(metadatos["png_16x9"], metadatos["registro"], fecha_cola)),
            "png_4x5": _ruta_relativa(_copiar_png(metadatos["png_4x5"], metadatos["registro"], fecha_cola))}
    if formato != "grafico":
        # Otro formato con los mismos datos (formatos.py). El gráfico de la serie
        # se queda en la carpeta por si Pablo lo prefiere, pero no es el candidato.
        tarjetas = formatos.dibujar(formato, metadatos["serie"], values, metadatos["fuente_txt"],
                                    metadatos["registro"], QUEUE_ROOT / fecha_cola)
        pngs = {f"png_{clave}": _ruta_relativa(ruta) for clave, ruta in tarjetas.items()}
        pngs["png_grafico_16x9"] = _ruta_relativa(QUEUE_ROOT / fecha_cola / f"{metadatos['registro'].lstrip('#')}_{metadatos['png_16x9'].name}")

    try:
        if not publicable:
            textos = None
        elif formato == "pregunta":  # sin LLM: el texto no puede destapar la respuesta
            textos = formatos.texto_pregunta(metadatos["serie"], values, metadatos["fuente_txt"])
        else:
            textos = generar_texto(metadatos["serie"], values, metadatos["fuente_txt"])
    except ValueError:
        devolver_registro(metadatos["registro"])  # no va a la cola: que su número no quede como hueco
        raise

    candidato = {
        "registro": metadatos["registro"],
        "serie": metadatos["serie"],
        "tabla_gold": metadatos["tabla_gold"],
        "fecha_dato": metadatos["fecha_dato"],
        "values": values,
        "fuente_txt": metadatos["fuente_txt"],
        **pngs,
        "formato": formato,
        "borrador_x": textos["x"] if textos else None,
        "borrador_ig": textos["instagram"] if textos else None,
        "publicable": publicable,
        "avisos": avisos,
        "estado": "candidato",
    }
    if "pedido" in metadatos:  # gráfico a medida (chart_factory/adhoc.py): queda el pedido original
        candidato["pedido"] = metadatos["pedido"]
    if "noticia" in metadatos:  # "La noticia en datos": titular y enlace, para la revisión humana
        candidato["noticia"] = metadatos["noticia"]

    out_file = anadir_candidato(candidato, fecha_cola)
    print(f"{metadatos['registro']} {metadatos['serie']} [{formato}] -> {out_file.relative_to(REPO_ROOT)}")
    for aviso in avisos:
        print(f"  aviso: {aviso}")
    print(f"  X: {textos['x']}" if textos else "  no publicable: sin borrador")
    return out_file


def generar_candidato(generador: Callable[[str], dict], parametro: str, fecha_cola: str,
                      filtrar_repetidos: bool = True) -> Path:
    return _escribir_candidato(generador(parametro), fecha_cola, filtrar_repetidos)


def generar_candidato_simple(generador: Callable[[], dict], fecha_cola: str, filtrar_repetidos: bool = True) -> Path:
    return _escribir_candidato(generador(), fecha_cola, filtrar_repetidos)


def generar_noticia_del_dia(fecha_cola: date) -> int:
    """"La noticia en datos" (`noticias.py`): de la historia más fuerte del
    día a la más débil, hasta que `MAX_POR_DIA` salgan bien. Devuelve
    cuántas han ido a la cola."""
    import tempfile

    from content.chart_factory import adhoc
    from content.chart_factory.marca import siguiente_registro
    from content.copy_factory import noticias
    from transform.build_fact_noticia import cargar_top

    hechas = 0
    for pedidos, noticia in noticias.pedidos_del_dia(fecha_cola, cargar_top()):
        if hechas >= noticias.MAX_POR_DIA:
            break
        print(f"noticia: {noticia['titulo']!r}")
        for pedido in pedidos:  # cara a cara si se puede; si no, la forma de los protagonistas
            with tempfile.TemporaryDirectory() as tmp:
                try:
                    adhoc.build(pedido, Path(tmp) / "validacion", "#PREVIA")  # valida antes de gastar un registro
                except adhoc.PedidoInvalido as e:
                    print(f"  sin gráfico {pedido['tipo']}: {e}")
                    continue
                try:
                    meta = adhoc.build(pedido, Path(tmp), siguiente_registro())
                    meta["noticia"] = noticia
                    _escribir_candidato(meta, fecha_cola.isoformat())
                    hechas += 1
                except ValueError as e:
                    print(f"  descartada: {e}")
                break  # con gráfico válido, no se prueba el de respaldo aunque falle el texto
    return hechas


SERIES_DISPONIBLES = sorted({*GENERADORES_CON_PARAMETRO, *GENERADORES_SIN_PARAMETRO})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--fecha", type=date.fromisoformat, default=date.today(),
                        help="día de la cola: decide qué series tocan y en qué carpeta de queue/ "
                             "se escriben los candidatos (por defecto, hoy)")
    parser.add_argument("--todas", action="store_true",
                        help="ignora el calendario y genera todas las series (solo para pruebas)")
    parser.add_argument("--serie", action="append", choices=SERIES_DISPONIBLES, metavar="SERIE",
                        help=f"genera solo esta serie (repetible), ignorando el calendario del día. "
                             f"Opciones: {', '.join(SERIES_DISPONIBLES)}. Sigue pasando por copy_factory "
                             f"y la cola igual que una generación normal (registro real, texto validado)")
    args = parser.parse_args(argv)

    if args.serie:
        series = set(args.serie)
        print(f"series pedidas a mano (fuera de calendario): {sorted(series)}")
    else:
        series = None if args.todas else series_del_dia(args.fecha, cargar_torneos())
        if series is not None:
            print(f"{args.fecha} ({args.fecha:%A}): series que tocan -> {sorted(series) or 'ninguna'}")

    filtrar = not args.serie  # pedido a mano: sin filtro de repetidos (historial.py)

    # Falla antes de dibujar nada: cada gráfico consume un número de registro.
    _cliente()

    errores = 0
    # Con calendario: cupo diario, una serie por semana y formatos variados (variedad.py).
    limitar = filtrar and series is not None

    if not args.serie:  # la noticia del día primero: es lo más actual
        try:
            generar_noticia_del_dia(args.fecha)
        except Exception as e:  # noqa: BLE001 - sin noticia no se cae el resto de la cola
            errores += 1
            print(f"  ERROR (noticia del día): {type(e).__name__}: {e}")

    def sin_hueco(nombre: str) -> str | None:
        if not limitar:
            return None
        if cupo_lleno(args.fecha):
            return "cupo del día lleno"
        if serie_reciente(SERIE_DE.get(nombre, nombre), args.fecha):
            return "la serie ya salió esta semana"
        return None

    for hueco in GENERADORES_CON_PARAMETRO:
        if series is not None and hueco not in series:
            continue
        # Con el calendario, varios ángulos por hueco; a mano o con --todas, la serie tal cual.
        angulos = orden_angulos(hueco, args.fecha) if (filtrar and series is not None) else [hueco]
        for i in (orden_sexos(args.fecha) if limitar else (0, 1)):
            for nombre in angulos:
                generador, valores = GENERADORES_CON_PARAMETRO[nombre]
                if motivo := sin_hueco(nombre):
                    print(f"  saltado ({nombre}, {valores[i]}): {motivo}")
                    continue
                try:
                    generar_candidato(generador, valores[i], args.fecha.isoformat(), filtrar)
                    break
                except (ValueError, SystemExit) as e:  # chart_factory corta con SystemExit si no hay filas publicables
                    print(f"  descartado ({nombre}, {valores[i]}): {e}")
                except Exception as e:  # noqa: BLE001 - un fallo (API, red) no debe tumbar el resto
                    errores += 1
                    print(f"  ERROR ({nombre}, {valores[i]}): {type(e).__name__}: {e}")
                    break

    for nombre, generador in GENERADORES_SIN_PARAMETRO.items():
        if series is not None and nombre not in series:
            continue
        if motivo := sin_hueco(nombre):
            print(f"  saltado ({nombre}): {motivo}")
            continue
        try:
            generar_candidato_simple(generador, args.fecha.isoformat(), filtrar)
        except (ValueError, SystemExit) as e:
            print(f"  descartado ({nombre}): {e}")
        except Exception as e:  # noqa: BLE001
            errores += 1
            print(f"  ERROR ({nombre}): {type(e).__name__}: {e}")

    return 1 if errores else 0


if __name__ == "__main__":
    raise SystemExit(main())
