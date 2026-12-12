"""Quién encabeza un gráfico de jugadores individuales.

Los dos miembros de una pareja juegan los mismos partidos y cobran los
mismos premios, así que en forma reciente o ganancias suelen empatar
arriba (Triay/Brea, Tapia/Coello). Nombrar solo a uno en el título y en el
texto es un titular falso: la otra mitad tiene exactamente la misma cifra.

`lider()` devuelve el titular del gráfico:

- un solo jugador arriba -> ese jugador, como siempre;
- dos empatados que forman pareja activa en `dim_pareja` y comparten
  también el resto de cifras que salen en `values` -> los dos, y `values`
  lleva `pareja: "A / B"` en vez de `jugador` (el copy_factory sabe
  entonces que la cifra es de cada uno, no la suma de los dos);
- cualquier otro empate (no son pareja, o más de dos) -> el primero, como
  hasta ahora, con un aviso para la revisión humana: no se inventa una
  relación entre jugadores que los datos no dan.

`agrupar_parejas()` (11/12/2026, Pablo: «los gráficos por persona a veces no
tienen sentido cuando le dan el mismo valor a los dos miembros de la
pareja») junta en una sola barra «Brea / Triay» a los dos miembros de una
pareja activa que tienen las mismas cifras. Solo van por separado si las
cifras difieren (p. ej., uno cambió de pareja a mitad de temporada).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DIM_PAREJA = REPO_ROOT / "silver" / "dim_pareja" / "data.json"


PARTICULAS = {"de", "di", "del", "dal", "della", "la", "van", "von", "da", "dos", "du"}


# Nombres de pila compuestos: «Juan Ignacio De Pascual» → «De Pascual», no «Ignacio».
SEGUNDOS_NOMBRES = {"ignacio", "martin", "manuel", "jose", "antonio", "carlos", "pablo", "maria", "cruz",
                    "luis", "andres", "pedro", "jesus", "francisco", "javier", "ramon", "angel"}
COMPUESTOS = {"juan", "jose", "maria", "luis", "jesus", "pedro", "francisco", "miguel"}
# Segundos nombres que nunca son apellido, sea cual sea el primero («Leandro Roman Augsburger»).
SIEMPRE_NOMBRE = {"roman"}


def apellido(nombre: str) -> str:
    """Primer apellido: «Delfina Brea Senesi» → «Brea», «Martin Di Nenno» → «Di Nenno»,
    «Juan Ignacio De Pascual» → «De Pascual»."""
    partes = nombre.split()
    if len(partes) >= 3 and partes[1].lower() in SIEMPRE_NOMBRE:
        partes = [f"{partes[0]} {partes[1]}"] + partes[2:]
    if len(partes) >= 3 and partes[0].lower() in COMPUESTOS and partes[1].lower() in SEGUNDOS_NOMBRES:
        partes = [f"{partes[0]} {partes[1]}"] + partes[2:]
    if len(partes) < 2:
        return nombre
    if partes[1].lower() in PARTICULAS and len(partes) > 2:
        return f"{partes[1]} {partes[2]}"
    return partes[1]


def etiqueta(fila: dict) -> str:
    """Texto de la barra: «Brea / Triay» si la fila es una pareja agrupada; si no, el nombre."""
    return fila.get("etiqueta") or fila["jugador_nombre"]


@dataclass
class Lider:
    filas: list[dict]
    es_pareja: bool
    avisos: list[str] = field(default_factory=list)

    @property
    def fila(self) -> dict:
        """Fila de referencia para las cifras (idénticas en un empate)."""
        return self.filas[0]

    @property
    def titular(self) -> str:
        """Nombre(s) para el título del gráfico."""
        return " y ".join(r["jugador_nombre"] for r in self.filas)

    @property
    def verbo_plural(self) -> bool:
        return len(self.filas) > 1

    def values_nombre(self) -> dict[str, str]:
        """Clave de nombre para `values` del candidato."""
        if self.es_pareja:
            return {"pareja": " / ".join(r["jugador_nombre"] for r in self.filas)}
        return {"jugador": self.fila["jugador_nombre"]}


def parejas_activas(ruta: Path = DIM_PAREJA) -> set[frozenset[str]]:
    if not ruta.exists():
        return set()
    filas = json.loads(ruta.read_text(encoding="utf-8"))
    return {frozenset((r["jugador_1_id"], r["jugador_2_id"])) for r in filas if r.get("activa")}


def parejas_principales(ruta: Path = DIM_PAREJA) -> set[frozenset[str]]:
    """Pareja principal de la temporada de cada jugador (con quien suma más partidos),
    esté o no «activa»: al acabar la temporada casi ninguna lo está, y el ranking o
    las ganancias siguen siendo de esa pareja."""
    if not ruta.exists():
        return set()
    partidos: dict[frozenset[str], int] = {}
    for r in json.loads(ruta.read_text(encoding="utf-8")):
        par = frozenset((r["jugador_1_id"], r["jugador_2_id"]))
        partidos[par] = partidos.get(par, 0) + int(r.get("n_partidos") or 0)
    mejor: dict[str, tuple[int, frozenset[str]]] = {}
    for par, n in partidos.items():
        for j in par:
            if n > mejor.get(j, (-1, None))[0]:
                mejor[j] = (n, par)
    return {par for _, par in mejor.values()}


def agrupar_parejas(filas: list[dict], *claves: str, parejas: set[frozenset[str]] | None = None) -> list[dict]:
    """Junta en una fila a los dos miembros de una pareja activa si coinciden
    en todas las `claves` (la cifra del gráfico y las que acompañan). Respeta
    el orden de `filas`: la fila agrupada ocupa el sitio del primero. La fila
    nueva lleva `etiqueta` («Brea / Triay») y `pareja_de` (las dos originales),
    y `jugador_nombre` = «A / B» con los nombres completos."""
    if parejas is None:
        parejas = parejas_principales()
    por_id = {r["jugador_id"]: r for r in filas}
    usados: set[str] = set()
    salida: list[dict] = []
    for r in filas:
        if r["jugador_id"] in usados:
            continue
        companero = next(
            (por_id[o] for par in parejas if r["jugador_id"] in par
             for o in par if o != r["jugador_id"] and o in por_id and o not in usados),
            None,
        )
        if companero is not None and all(r[c] == companero[c] for c in claves):
            dos = [r, companero]
            salida.append({
                **r,
                "jugador_nombre": " / ".join(x["jugador_nombre"] for x in dos),
                "etiqueta": " / ".join(apellido(x["jugador_nombre"]) for x in dos),
                "pareja_de": dos,
            })
            usados |= {r["jugador_id"], companero["jugador_id"]}
        else:
            salida.append(r)
            usados.add(r["jugador_id"])
    return salida


def lider(top: list[dict], clave: str, *tambien_iguales: str, parejas: set[frozenset[str]] | None = None) -> Lider:
    """`top` en el orden del gráfico; `clave` es la cifra del titular y
    `tambien_iguales` las demás columnas que van a `values`: si difieren
    entre los dos, una sola fila no describe a ambos y no se juntan.
    Acepta filas ya agrupadas por `agrupar_parejas`."""
    maximo = max(r[clave] for r in top)
    empatados = [r for r in top if r[clave] == maximo]
    if len(empatados) == 1:
        if "pareja_de" in empatados[0]:
            return Lider(empatados[0]["pareja_de"], es_pareja=True)
        return Lider(empatados, es_pareja=False)

    if parejas is None:
        parejas = parejas_activas()
    a, b = empatados[0], empatados[-1]
    if (
        len(empatados) == 2
        and frozenset((a["jugador_id"], b["jugador_id"])) in parejas
        and all(a[c] == b[c] for c in tambien_iguales)
    ):
        return Lider(empatados, es_pareja=True)

    otros = ", ".join(r["jugador_nombre"] for r in empatados[1:])
    return Lider(
        empatados[:1],
        es_pareja=False,
        avisos=[
            f"empate en cabeza ({clave}={maximo}) con {otros}, sin ser pareja activa con las mismas cifras: "
            f"el titular nombra solo a {empatados[0]['jugador_nombre']}"
        ],
    )


def values_con_lider(l: Lider, cifras: dict[str, Any]) -> dict[str, Any]:
    return {**l.values_nombre(), **cifras}
