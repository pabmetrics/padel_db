from datetime import date, datetime, timezone

from transform import build_porra as porra
from transform.build_gold_padeldb_fichas import repartir_insignias, stats_por_jugador


def test_torneo_activo_prefiere_el_que_esta_en_juego():
    ts = [{"slug": "a", "status": "F", "start_date_utc": "2027-01-01"},
          {"slug": "b", "status": "P", "start_date_utc": "2027-02-01"},
          {"slug": "c", "status": "N", "start_date_utc": "2027-02-10"}]
    assert porra.torneo_activo(ts, date(2027, 2, 9))["slug"] == "b"
    assert porra.torneo_activo(ts[2:], date(2027, 2, 8))["slug"] == "c"
    assert porra.torneo_activo(ts[2:], date(2027, 2, 1)) is None


def test_tercer_puesto():
    ps = [{"categoria": "m", "ronda": "Semifinal", "pareja_1": "A", "pareja_2": "B", "ganador": 1},
          {"categoria": "m", "ronda": "Semifinal", "pareja_1": "C", "pareja_2": "D", "ganador": 2},
          {"categoria": "m", "ronda": "Final", "pareja_1": "A", "pareja_2": "D", "ganador": None},
          {"categoria": "m", "ronda": "Final", "pareja_1": "B", "pareja_2": "C", "ganador": None}]
    porra.marcar_tercer_puesto(ps)
    assert [p["ronda"] for p in ps[2:]] == ["Final", "3.er puesto"]


def test_la_probabilidad_publicada_no_se_toca():
    ahora = datetime(2027, 2, 9, 12, tzinfo=timezone.utc)
    nuevo = {"id": "1", "estado": "terminado", "cierre": "2027-02-09T10:00:00Z", "_ids": ["a", "b", "c", "d"],
             "ganador": 1, "anulado": False, "categoria": "m"}
    out = porra.con_probabilidades([nuevo], {"1": {"prob_modelo": 0.7, "cierre": "2027-02-09T10:00:00Z"}}, ahora)
    assert out[0]["prob_modelo"] == 0.7
    # visto por primera vez ya jugado: sin probabilidad, no cuenta en el juego
    out = porra.con_probabilidades([dict(nuevo, id="2")], {}, ahora)
    assert out[0]["prob_modelo"] is None
    assert porra.resumen_modelo([dict(out[0], prob_modelo=0.7)]) == {"partidos": 1, "aciertos": 1}


def _fila(pid, eq, gana, sets, j1, j2, **kw):
    base = {"partido_id": pid, "equipo": eq, "bloque": "partido", "fecha": "2026-05-01", "gana": gana,
            "juegos_por_set": sets, "jugador_1_id": j1, "jugador_2_id": j2, "stats_vacias": False,
            "puntos_saque_ganados": 30, "puntos_saque_jugados": 50, "puntos_resto_ganados": 20,
            "puntos_resto_jugados": 50, "racha_max": 6, "duracion_min": 90}
    return {**base, **kw}


def test_stats_de_pareja_para_cada_jugador_y_remontada():
    filas = [_fila("p1", 1, True, [4, 6, 6], "a", "b"), _fila("p1", 2, False, [6, 3, 2], "c", "d")]
    s = stats_por_jugador(filas, "2026")
    assert s["a"] == s["b"]
    assert s["a"]["remontadas"] == 1 and s["a"]["terceros"] == 1 and s["a"]["pct_terceros"] == 100.0
    assert s["c"]["remontadas"] == 0 and s["c"]["pct_saque"] == 60.0


def test_insignias_podio_con_empates_y_minimo():
    fichas = [{"sexo": "M", "score": v, "momentum": 0} for v in (2000, 2000, 1900, 1800, 1700)]
    repartir_insignias(fichas)
    puestos = [next(i["puesto"] for i in f["insignias"] if i["clave"] == "numero_uno") if any(i["clave"] == "numero_uno" for i in f["insignias"]) else None for f in fichas]
    assert puestos == [1, 1, 2, 3, None]
    assert all(i["clave"] != "rey_saque" for f in fichas for i in f["insignias"])  # sin partidos mínimos
