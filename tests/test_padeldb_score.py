"""PadelDB Score y Momentum (11/12/2026)."""
from datetime import date

from content.chart_factory import momentum
from transform import build_gold_padeldb_score as s


def partido(n, eq1, eq2, gana1=True, juegos=(12, 6), nivel="p1", semillas=(None, None)):
    jug = lambda i: {"jugador_id": i, "nombre_padelapi": f"Nombre {i.upper()}"}  # noqa: E731
    return {
        "partido_id": f"M{n:04d}", "fecha": f"2026-03-{1 + n % 28:02d}" if n < 28 else f"2026-04-{1 + n % 28:02d}",
        "torneo_nivel_padelapi": nivel,
        "equipo_1_jugador_1": jug(eq1[0]), "equipo_1_jugador_2": jug(eq1[1]),
        "equipo_2_jugador_1": jug(eq2[0]), "equipo_2_jugador_2": jug(eq2[1]),
        "ganador": "team_1" if gana1 else "team_2",
        "juegos_equipo_1": juegos[0], "juegos_equipo_2": juegos[1],
        "semilla_equipo_1": semillas[0], "semilla_equipo_2": semillas[1],
    }


def test_ganar_sube_y_los_dos_de_la_pareja_suben_igual():
    estado, _ = s.calcular([partido(1, ("a", "b"), ("c", "d"))], {})
    assert estado["a"]["score"] == estado["b"]["score"] > s.INICIAL > estado["c"]["score"]
    assert round(estado["a"]["score"] + estado["c"]["score"]) == 2 * s.INICIAL  # suma cero


def test_paliza_sube_mas_que_partido_apretado():
    paliza, _ = s.calcular([partido(1, ("a", "b"), ("c", "d"), juegos=(12, 0))], {})
    apretado, _ = s.calcular([partido(1, ("a", "b"), ("c", "d"), juegos=(13, 11))], {})
    assert paliza["a"]["score"] > apretado["a"]["score"] > s.INICIAL


def test_los_puntos_mandan_sobre_los_juegos_si_hay_estadistica():
    m = partido(1, ("a", "b"), ("c", "d"), juegos=(13, 11))
    sin, _ = s.calcular([m], {})
    con, _ = s.calcular([m], {(m["fecha"], frozenset(("a", "b"))): (90, 150)})  # 60% de puntos
    assert con["a"]["score"] > sin["a"]["score"]


def test_torneo_menor_pesa_menos():
    p1, _ = s.calcular([partido(1, ("a", "b"), ("c", "d"), nivel="p1")], {})
    silver, _ = s.calcular([partido(1, ("a", "b"), ("c", "d"), nivel="fip_silver")], {})
    assert p1["a"]["score"] > silver["a"]["score"] > s.INICIAL


def test_partidos_sin_cuatro_jugadores_o_sin_ganador_no_cuentan():
    raro = partido(1, ("a", "b"), ("c", "d"))
    raro["ganador"] = None
    estado, _ = s.calcular([raro], {})
    assert estado == {"__parejas__": {}, "__registro__": []}


def test_validacion_predice_antes_de_ver_el_resultado():
    # a/b gana 6 veces; en el 7.º partido el Score predice a/b (sin mirar ese resultado)
    ps = [partido(n, ("a", "b"), ("c", "d")) for n in range(1, 7)]
    ps.append(partido(7, ("a", "b"), ("c", "d"), gana1=False, semillas=(1, 2)))
    _, pred = s.calcular(ps, {})
    ultima = pred[-1]
    assert ultima["prob_equipo_1"] > 0.5 and ultima["gana_equipo_1"] is False
    assert ultima["semilla_acierta"] is False
    v = s.validacion(pred, date(2026, 4, 30))
    assert v["temporada"]["partidos_con_semilla"] == 1


def test_momentum_de_pareja_y_contexto():
    ps = [partido(n, ("a", "b"), ("c", "d"), gana1=n % 3 != 0) for n in range(1, 13)]
    estado, _ = s.calcular(ps, {})
    parejas = s.filas_parejas(estado, {x: "M" for x in "abcd"}, date(2026, 4, 30))
    ab = next(r for r in parejas if {r["jugador_1_id"], r["jugador_2_id"]} == {"a", "b"})
    assert ab["momentum_partidos"] == s.N_MOMENTUM
    assert ab["partidos_juntos"] == 12 and ab["publicable"]
    assert ab["victorias_ult"] == sum(1 for n in range(3, 13) if n % 3 != 0)


def test_momentum_elige_la_pareja_actual_de_cada_jugador_del_top30():
    parejas = [
        {"jugador_1_id": "a", "jugador_2_id": "x", "pareja": "Ana Uno / Xia Vieja", "ultimo_partido": "2026-05-01", "momentum": 90, "publicable": True},
        {"jugador_1_id": "a", "jugador_2_id": "b", "pareja": "Ana Uno / Bea Dos", "ultimo_partido": "2026-11-01", "momentum": 10, "publicable": True},
        {"jugador_1_id": "c", "jugador_2_id": "d", "pareja": "Cris Tres / Dani Cuatro", "ultimo_partido": "2026-11-01", "momentum": 40, "publicable": True},
        {"jugador_1_id": "e", "jugador_2_id": "f", "pareja": "Eva Fuera / Flor Fuera", "ultimo_partido": "2026-11-01", "momentum": 99, "publicable": True},
    ]
    ranking = [{"jugador_id": j, "sexo": "F", "posicion": i} for i, j in enumerate("abcd", 1)]
    top = momentum.seleccionar(parejas, ranking, "F")
    assert [momentum.etiqueta(r) for r in top] == ["Tres / Cuatro", "Uno / Dos"]


def test_f2f_corrige_al_score_cuando_un_cruce_se_le_da_mejor_a_una_pareja():
    # a/b y c/d empatan contra terceros, pero a/b gana siempre a c/d: el F2F le da más opciones
    ps, n = [], 0
    for _ in range(4):
        for rival in (("e", "f"), ("g", "h")):
            n += 1; ps.append(partido(n, ("a", "b"), rival, gana1=n % 2 == 0, juegos=(12, 10)))
            n += 1; ps.append(partido(n, ("c", "d"), rival, gana1=n % 2 == 0, juegos=(12, 10)))
        n += 1; ps.append(partido(n, ("a", "b"), ("c", "d"), gana1=True, juegos=(12, 10)))
    estado, _ = s.calcular(ps, {})
    _, cruces = s.recorrer_f2f(estado["__registro__"])
    p = s.predecir(estado, cruces, ["a", "b"], ["c", "d"], date(2026, 5, 1))
    assert p["ajuste_f2f"] > 0 and p["prob_equipo_1"] > p["prob_score"]
    assert p["cruces_previos_jugadores"] == 4 * 4


def test_f2f_no_mira_el_partido_que_predice():
    ps = [partido(1, ("a", "b"), ("c", "d")), partido(2, ("a", "b"), ("c", "d"))]
    estado, _ = s.calcular(ps, {})
    previos, _ = s.recorrer_f2f(estado["__registro__"])
    assert previos[0] == (0.0, 0)  # el primer cruce no tiene historia
    assert previos[1][1] == 4 and previos[1][0] > 0


def test_el_f2f_pesa_menos_si_es_antiguo():
    estado, _ = s.calcular([partido(1, ("a", "b"), ("c", "d"))], {})
    _, cruces = s.recorrer_f2f(estado["__registro__"])
    cerca = s._f2f(cruces, ["a", "b"], ["c", "d"], date(2026, 3, 10))[0]
    lejos = s._f2f(cruces, ["a", "b"], ["c", "d"], date(2026, 12, 10))[0]
    assert cerca > lejos > 0


def test_infravalorados_solo_los_que_el_score_pone_muy_por_encima():
    from content.chart_factory import infravalorados as inf
    score = [
        {"jugador_id": "a", "jugador_nombre": "Ana Uno", "sexo": "F", "puesto_score": 3},
        {"jugador_id": "b", "jugador_nombre": "Bea Dos", "sexo": "F", "puesto_score": 10},
        {"jugador_id": "c", "jugador_nombre": "Cris Tres", "sexo": "F", "puesto_score": 12},
        {"jugador_id": "d", "jugador_nombre": "Dani Fuera", "sexo": "F", "puesto_score": 40},
    ]
    ranking = [{"jugador_id": j, "sexo": "F", "posicion": p} for j, p in (("a", 4), ("b", 25), ("c", 20), ("d", 90))]
    top = inf.seleccionar(score, ranking, "F")
    assert [(r["jugador_id"], r["diferencia"]) for r in top] == [("b", 15), ("c", 8)]


def test_prediccion_marca_parejas_nuevas_y_calibra():
    ps = [partido(n, ("a", "b"), ("c", "d")) for n in range(1, 8)] + [partido(8, ("a", "e"), ("c", "d"))]
    estado, _ = s.calcular(ps, {})
    _, cruces = s.recorrer_f2f(estado["__registro__"])
    nueva = s.predecir(estado, cruces, ["a", "e"], ["c", "d"], date(2026, 5, 1))
    vieja = s.predecir(estado, cruces, ["a", "b"], ["c", "d"], date(2026, 5, 1))
    assert nueva["pareja_nueva"] and nueva["partidos_juntos_1"] == 1
    assert not vieja["pareja_nueva"] and vieja["partidos_juntos_1"] == 7
    assert s.con_f2f(0.6, 0.0) > 0.6  # la calibración aleja de 0,5 (el Elo era prudente de más)


def _fila_stats(pid, fecha, equipo, j1, j2, gana, sets, slug="premier-padel-finals-3"):
    return {"partido_id": pid, "fecha": fecha, "equipo": equipo, "bloque": "partido", "torneo_slug": slug,
            "jugador_1_id": j1, "jugador_2_id": j2, "gana": gana, "juegos_por_set": sets}


def test_retirada_a_medias_no_es_resultado():
    assert s._completo([6, 6], [2, 4])
    assert s._completo([6, 3, 7], [4, 6, 5])
    assert not s._completo([3], [2])          # retirada en el primer set
    assert not s._completo([6, 2], [3, 1])    # retirada en el segundo


def test_torneo_en_curso_entra_si_padelapi_no_lo_trae():
    padelapi = [partido(1, ("a", "b"), ("c", "d"))]  # 2026-03-02
    stats = [
        # mismo partido que padelapi, con la fecha un día desfasada: no se duplica
        _fila_stats("PP-1", "2026-03-03", 1, "a", "b", True, [6, 6]), _fila_stats("PP-1", "2026-03-03", 2, "c", "d", False, [2, 3]),
        # torneo en curso: entra, con el peso de unas Finals
        _fila_stats("PP-2", "2026-03-10", 1, "a", "c", True, [6, 6]), _fila_stats("PP-2", "2026-03-10", 2, "b", "d", False, [1, 2]),
        # retirada: fuera
        _fila_stats("PP-3", "2026-03-10", 1, "e", "f", False, [2]), _fila_stats("PP-3", "2026-03-10", 2, "g", "h", True, [3]),
        # anterior al último día de padelapi (p. ej. una qualy): fuera
        _fila_stats("PP-4", "2026-03-01", 1, "e", "f", True, [6, 6]), _fila_stats("PP-4", "2026-03-01", 2, "g", "h", False, [0, 0]),
    ]
    nuevos = s.faltan_en_padelapi(stats, padelapi)
    assert [m["partido_id"] for m in nuevos] == ["PP-2"]
    assert nuevos[0]["torneo_nivel_padelapi"] == "finals"
