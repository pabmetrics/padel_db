"""Una barra por pareja cuando los dos tienen las mismas cifras (11/12/2026)."""
from content.chart_factory.lideres import agrupar_parejas, etiqueta, lider

PAREJAS = {frozenset(("a", "b")), frozenset(("c", "d"))}


def fila(i, nombre, v, t=1):
    return {"jugador_id": i, "jugador_nombre": nombre, "v": v, "t": t}


def test_pareja_con_mismas_cifras_va_en_una_barra():
    filas = [fila("a", "Delfina Brea Senesi", 10), fila("b", "Gemma Triay Pons", 10), fila("e", "Sofia Araujo", 8)]
    out = agrupar_parejas(filas, "v", "t", parejas=PAREJAS)
    assert [etiqueta(r) for r in out] == ["Brea / Triay", "Sofia Araujo"]
    l = lider(out, "v", parejas=PAREJAS)
    assert l.es_pareja and l.values_nombre() == {"pareja": "Delfina Brea Senesi / Gemma Triay Pons"}


def test_cifras_distintas_o_no_pareja_van_por_separado():
    filas = [fila("c", "Juan Lebron", 10, t=5), fila("d", "Leo Augsburger", 10, t=4), fila("e", "Sofia Araujo", 10)]
    out = agrupar_parejas(filas, "v", "t", parejas=PAREJAS)
    assert [etiqueta(r) for r in out] == ["Juan Lebron", "Leo Augsburger", "Sofia Araujo"]


def test_la_pareja_ocupa_el_sitio_del_primero():
    filas = [fila("a", "Delfina Brea Senesi", 10), fila("e", "Sofia Araujo", 9), fila("b", "Gemma Triay Pons", 10)]
    out = agrupar_parejas(filas, "v", parejas=PAREJAS)
    assert [etiqueta(r) for r in out] == ["Brea / Triay", "Sofia Araujo"]


def test_segundo_nombre_que_no_es_apellido():
    from content.chart_factory.lideres import apellido
    assert apellido("Leandro Roman Augsburger") == "Augsburger"
    assert apellido("Beatriz Gonzalez Fernandez") == "Gonzalez"
