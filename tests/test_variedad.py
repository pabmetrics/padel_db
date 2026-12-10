"""Variedad de la cola (10/12/2026): filtro de interés, formatos y límites."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest

from content.chart_factory import formatos
from content.copy_factory import variedad
from content.copy_factory.interes import es_interesante, jugadores_en

TOP = frozenset({"agustin tapia", "arturo coello", "delfina brea senesi", "juan lebron chincoa"})


def test_pareja_desconocida_no_interesa():
    v = {"jugador_1": "Mohamed El Garhy", "jugador_2": "Mohamed Aboulkassem", "duracion_dias": 299}
    assert not es_interesante("#ParejasEnDatos", v, TOP)[0]


def test_basta_un_jugador_del_top_y_tolera_apellidos():
    assert es_interesante("Forma reciente", {"pareja": "Agustin Tapia / Arturo Coello"}, TOP)[0]
    assert es_interesante("Cara a cara", {"pareja_1": "X Y / Z W", "pareja_2": "Juan Lebron / Leo Augsburger"}, TOP)[0]


def test_sin_jugadores_o_noticia_pasan():
    assert es_interesante("#MapaDelPádel", {"pais": "Reino Unido", "variacion_pct": 80.8}, TOP)[0]
    assert es_interesante("La noticia en datos", {"jugador_1": "Nadie Conocido"}, TOP)[0]


def test_el_pais_no_cuenta_como_jugador():
    assert jugadores_en({"pais": "Reino Unido"}) == set()
    assert jugadores_en({"campeones_1": "A B / C D"}) == {"a b", "c d"}


EJEMPLOS = {
    "#ParejasEnDatos": {"jugador_1": "A B", "jugador_2": "C D", "duracion_dias": 285, "circuito": "masculino"},
    "Forma reciente": {"pareja": "A / B", "pct_victorias": 100.0, "victorias": 23, "partidos": 23, "circuito": "masculino"},
    "Tercer set": {"pareja": "A / B", "pct_tercer_set": 83.3, "terceros_sets_ganados": 10, "terceros_sets": 12,
                   "temporada": 2026, "circuito": "masculino"},
    "Remontadas": {"pareja": "A / B", "pct_remontada": 41.2, "pct_remontada_circuito": 10.4, "circuito": "femenino"},
    "Cara a cara": {"pareja_1": "A / B", "pareja_2": "C / D", "victorias_pareja_1": 8, "victorias_pareja_2": 1,
                    "total_enfrentamientos": 9, "circuito": "masculino"},
    "Cierre de torneo": {"pareja": "A / B", "ganancias_eur": 194450, "n_torneos": 17, "circuito": "femenino"},
}


@pytest.mark.parametrize("serie", EJEMPLOS)
def test_dato_principal_sale_de_values(serie):
    dato = formatos.dato_principal(serie, EJEMPLOS[serie])
    assert dato and dato["pregunta"].endswith("?") and dato["cifra"]


def test_formato_en_espanol_y_series_sin_formato():
    assert formatos.dato_principal("Remontadas", EJEMPLOS["Remontadas"])["cifra"] == "41,2 %"
    assert formatos.dato_principal("Cierre de torneo", EJEMPLOS["Cierre de torneo"])["cifra"] == "194.450 €"
    assert formatos.dato_principal("Campeones de la semana", {"n_torneos": 1}) is None
    assert formatos.dato_principal("Tercer set", {"pareja": "A / B"}) is None  # faltan datos: sin formato


def test_texto_pregunta_no_destapa_la_respuesta():
    t = formatos.texto_pregunta("Remontadas", EJEMPLOS["Remontadas"], "padelapi.org")
    assert "41,2" not in t["x"] and "A / B" not in t["x"]


def _cola(tmp: Path, dia: str, candidatos: list[dict]) -> None:
    (tmp / dia).mkdir(parents=True, exist_ok=True)
    (tmp / dia / "candidates.json").write_text(json.dumps(candidatos), encoding="utf-8")


def test_una_serie_por_semana_y_cupo(tmp_path):
    _cola(tmp_path, "2026-12-08", [{"serie": "Remontadas"}])
    _cola(tmp_path, "2026-12-10", [{"serie": "Cara a cara", "pedido": {}}])
    assert variedad.serie_reciente("Remontadas", date(2026, 12, 14), tmp_path)
    assert not variedad.serie_reciente("Remontadas", date(2026, 12, 15), tmp_path)
    assert not variedad.serie_reciente("Cara a cara", date(2026, 12, 10), tmp_path)  # a medida no cuenta
    _cola(tmp_path, "2026-12-11", [{"serie": "El torneo en datos"}] * 3)
    assert variedad.cupo_lleno(date(2026, 12, 11), tmp_path)
    assert not variedad.serie_reciente("El torneo en datos", date(2026, 12, 12), tmp_path)  # diaria


def test_formatos_distintos_el_mismo_dia(tmp_path):
    hoy = date(2026, 12, 10)
    primero = variedad.elegir_formato("Remontadas", EJEMPLOS["Remontadas"], hoy, tmp_path)
    _cola(tmp_path, hoy.isoformat(), [{"serie": "Remontadas", "formato": primero}])
    segundo = variedad.elegir_formato("Tercer set", EJEMPLOS["Tercer set"], hoy, tmp_path)
    assert segundo != primero
    assert variedad.elegir_formato("Campeones de la semana", {}, hoy, tmp_path) == "grafico"


def test_todas_las_series_de_generadores_tienen_nombre():
    from content.copy_factory.candidatos import GENERADORES_CON_PARAMETRO, GENERADORES_SIN_PARAMETRO
    assert set(GENERADORES_CON_PARAMETRO) | set(GENERADORES_SIN_PARAMETRO) <= set(variedad.SERIE_DE)


def test_nadie_repite_el_mismo_dia(tmp_path):
    _cola(tmp_path, "2026-12-14", [{"registro": "#0368", "values": {"pareja": "Delfina Brea Senesi / Gemma Triay Pons"}}])
    v = {"pareja": "Gemma Triay Pons / Delfina Brea Senesi"}
    assert variedad.protagonista_de_hoy(v, date(2026, 12, 14), tmp_path) == "#0368"
    assert variedad.protagonista_de_hoy(v, date(2026, 12, 15), tmp_path) is None


def test_cifras_que_cuadran_con_el_lider_del_grafico():
    # saque_resto elige por % de puntos totales; ranking_top10 da la ventaja sobre el siguiente del ranking individual
    v = {"pareja": "A / B", "pct_puntos_totales": 55.8, "pct_puntos_saque": 70.6, "temporada": 2026, "circuito": "masculino"}
    assert formatos.dato_principal("Saque y resto", v)["cifra"] == "55,8 %"
    r = {"pareja": "A / B", "ventaja_puntos": 1980, "segundo_puesto": 3, "circuito": "femenino"}
    assert "n.º 3" in formatos.dato_principal("#RankingLunes", r)["etiqueta"]


def test_pregunta_propia_para_filas_que_no_son_lider(tmp_path):
    v = {"pareja": "Martin Di Nenno / Francisco Navarro", "pct_remontada": 10.0, "pct_remontada_circuito": 10.4, "circuito": "masculino"}
    salidas = formatos.dibujar("pregunta", "Remontadas", v, "padelapi.org", "#PREVIA", tmp_path,
                               pregunta="¿Qué porcentaje remontan Di Nenno/Navarro tras perder el primer set?")
    assert {"16x9", "4x5", "respuesta_16x9", "respuesta_4x5"} <= set(salidas)


def test_la_tarjeta_no_corta_texto(tmp_path):
    v = {"pareja": "A / B", "pct_remontada": 10.0, "pct_remontada_circuito": 10.4, "circuito": "masculino"}
    larga = ("Di Nenno/Navarro han perdido el primer set 10 veces este año. "
             "¿Qué porcentaje de esos partidos han remontado?")
    formatos.dibujar("pregunta", "Remontadas", v, "f", "#PREVIA", tmp_path, pregunta=larga)  # cabe reduciendo la letra
    with pytest.raises(ValueError, match="demasiado largo"):
        formatos.dibujar("pregunta", "Remontadas", v, "f", "#PREVIA", tmp_path, pregunta=larga * 4)


def test_paquete_apellidos_y_encuesta():
    from content.chart_factory.paquete import apellido, etiqueta_pareja, opciones_encuesta
    assert apellido("Delfina Brea Senesi") == "Brea"
    assert apellido("Martin Di Nenno") == "Di Nenno"
    assert etiqueta_pareja("Gonzalo Alfonso / Tino Libaak") == "Alfonso/Libaak"
    ranking = [("Gonzalo Alfonso / Tino Libaak", 9), ("Edu Alonso / Aimar Goñi", 8), ("Jairo Bautista / Lucas Bergamini", 6),
               ("Manuel Aragon Herrera / Albert Roglan Pons", 6), ("David Gala / Enzo Jensen", 5)]
    opciones, avisos = opciones_encuesta(ranking)
    assert opciones == sorted(opciones) and "Alfonso/Libaak" in opciones and len(opciones) == 4 and not avisos
    empate = [("A B / C D", 9), ("E F / G H", 9), ("I J / K L", 5)]
    assert opciones_encuesta(empate)[0] == []  # sin respuesta única no hay pregunta
