"""Doble comprobación de datos del editor (10/12/2026)."""

from __future__ import annotations

from content.chart_factory import verificar as v
from transform.build_gold_remontadas import calcular as calcular_remontadas
from transform.build_gold_tercer_set import sets_jugados


IDS = {"Ana Uno": "a", "Bea Dos": "b", "Cris Tres": "c", "Dani Cuatro": "d"}


def _p(fecha, e1, e2, marcador, ganador, sin_id=(), nivel="p1"):
    j = lambda n: {"nombre_padelapi": n, "jugador_id": None if n in sin_id else IDS[n]}
    return {"fecha": fecha, "categoria": "men", "torneo_nombre": "T", "torneo_nivel_padelapi": nivel, "ronda": "Quarter",
            "equipo_1_jugador_1": j(e1[0]), "equipo_1_jugador_2": j(e1[1]),
            "equipo_2_jugador_1": j(e2[0]), "equipo_2_jugador_2": j(e2[1]),
            "marcador_txt": marcador, "ganador": ganador, "semilla_equipo_1": None, "semilla_equipo_2": None}


A, B = ("Ana Uno", "Bea Dos"), ("Cris Tres", "Dani Cuatro")
PARTIDOS = [
    _p("2026-01-01", A, B, "6(5)-7, 6-3, 7-5", "team_1"),   # A pierde el 1.º en tie-break y remonta
    _p("2026-02-01", B, A, "6-3, 6-4", "team_1"),            # A (equipo 2) pierde
    _p("2026-03-01", B, A, "7-6(5), 3-6, 4-6", "team_2"),    # A remonta desde el equipo 2
]


def test_tie_break_a_la_izquierda_cuenta():
    assert sets_jugados("6(5)-7, 7-5, 3-6") == 3
    filas = calcular_remontadas(PARTIDOS, 2026)
    a = next(f for f in filas if f["pareja"] == "Ana Uno / Bea Dos")
    assert (a["remontadas"], a["primer_set_perdido"]) == (2, 3)


def test_marcador_girado_desde_la_pareja():
    assert v.marcador_desde("7-6(5), 3-6, 4-6", 2) == "6(5)-7, 6-3, 6-4"
    assert v.marcador_desde("6(5)-7, 6-3", 1) == "6(5)-7, 6-3"


def test_cuadra_y_lista_partidos():
    filas = calcular_remontadas(PARTIDOS, 2026)
    r = v.verificar("Remontadas", "Ana Uno / Bea Dos", partidos=PARTIDOS, gold=(filas, "x"))
    assert r["ok"] and r["cifra"] == "2 de 3"
    assert [x["cuenta"] for x in r["partidos"]] == [True, False, True]


def test_no_cuadra_si_gold_dice_otra_cosa():
    filas = calcular_remontadas(PARTIDOS, 2026)
    filas = [{**f, "remontadas": 1} if f["pareja"] == "Ana Uno / Bea Dos" else f for f in filas]
    r = v.verificar("Remontadas", "Ana Uno / Bea Dos", partidos=PARTIDOS, gold=(filas, "x"))
    assert not r["ok"] and "no cuadra" in r["errores"][0]


def test_lider_falla_si_no_es_la_primera():
    filas = [
        {"categoria": "men", "temporada": 2026, "pareja": "Ana Uno / Bea Dos", "remontadas": 2, "primer_set_perdido": 3,
         "pct_remontada": 66.7, "publicable": True},
        {"categoria": "men", "temporada": 2026, "pareja": "Cris Tres / Dani Cuatro", "remontadas": 0, "primer_set_perdido": 0,
         "pct_remontada": 90.0, "publicable": True},
    ]
    r = v.verificar("Remontadas", "Ana Uno / Bea Dos", lider=True, partidos=PARTIDOS, gold=(filas, "x"))
    assert not r["ok"] and any("no es la primera" in e for e in r["errores"])


def test_partido_sin_id_es_aviso_y_no_fallo():
    sin_id = _p("2026-04-01", A, B, "3-6, 6-3, 6-2", "team_1", sin_id=("Bea Dos",))
    partidos = PARTIDOS + [sin_id]
    filas = calcular_remontadas(partidos, 2026)
    r = v.verificar("Remontadas", "Ana Uno / Bea Dos", partidos=partidos, gold=(filas, "x"))
    assert r["ok"] and r["avisos"] and "3 de 4" in r["avisos"][0]


def test_categoria_corregida_por_sexo_de_los_jugadores():
    import sys
    sys.path.insert(0, "transform")
    from build_fact_partido import categoria_corregida
    sexo = {"a": "F", "b": "F", "c": "F", "d": "M"}
    j = lambda *ids: [{"jugador_id": i} for i in ids]
    assert categoria_corregida("men", j("a", "b", "c", None), sexo) == "women"
    assert categoria_corregida("men", j("a", "b", "c", "d"), sexo) == "men"   # mixto: no se toca
    assert categoria_corregida("women", j(None, None), sexo) == "women"
