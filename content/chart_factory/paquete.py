"""Paquete de publicación para X e Instagram (10/12/2026).

Para una serie de líder (Matagigantes, Remontadas, Tercer set) deja en
`out_dir` todo lo que hace falta para publicar el mismo dato en las dos
redes, cada una con su formato, sin gastar número de registro ni tocar la
cola:

- **X**: encuesta nativa con la pregunta en el texto (3-4 opciones reales:
  las primeras de la tabla, en orden alfabético) y, en el hilo, la
  respuesta y el gráfico en 16:9. X no deja poner imagen y encuesta en el
  mismo post, y dos imágenes juntas destaparían la respuesta en el timeline.
- **Instagram**: carrusel 4:5 con la pregunta, la respuesta y el gráfico de
  contexto (el top de la serie).
- **Cifra**: la alternativa sin pregunta (16:9 para X; cifra + gráfico en
  carrusel para Instagram).

Todo sale de la fila líder de gold, así que la pregunta por defecto («¿qué
pareja … más?») es cierta. Si hay empate en cabeza no hay pregunta ni
encuesta: no tendrían una única respuesta.

Uso: python -m content.chart_factory.paquete SERIE men|women OUT_DIR
Escribe OUT_DIR/paquete.json con las rutas y las opciones de la encuesta.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from content.chart_factory import formatos, matagigantes, remontadas, tercer_set

MODULOS = {"Matagigantes": matagigantes, "Remontadas": remontadas, "Tercer set": tercer_set}
PARTICULAS = {"de", "di", "del", "la", "van", "von", "da", "dos", "du"}
MAX_OPCION = 25  # límite de X para cada opción de encuesta
TEMA = "claro"  # el mismo que los gráficos 4:5 de la serie, para que el carrusel no mezcle fondos


def apellido(nombre: str) -> str:
    """Primer apellido: «Delfina Brea Senesi» → «Brea», «Martin Di Nenno» → «Di Nenno»."""
    partes = nombre.split()
    if len(partes) < 2:
        return nombre
    if partes[1].lower() in PARTICULAS and len(partes) > 2:
        return f"{partes[1]} {partes[2]}"
    return partes[1]


def etiqueta_pareja(pareja: str) -> str:
    return "/".join(apellido(j.strip()) for j in pareja.split(" / "))


def opciones_encuesta(ranking: list[tuple[str, float]], n: int = 4) -> tuple[list[str], list[str]]:
    """(opciones, avisos). Vacío si hay empate en cabeza o menos de 3 opciones."""
    if len(ranking) < 3:
        return [], ["menos de 3 parejas en la tabla: sin encuesta"]
    if ranking[1][1] == ranking[0][1]:
        return [], ["empate en cabeza: sin pregunta ni encuesta, solo cifra o gráfico"]
    opciones = sorted(etiqueta_pareja(p) for p, _ in ranking[:n])
    avisos = [f"opción de más de {MAX_OPCION} caracteres, acórtala a mano: {o!r}" for o in opciones if len(o) > MAX_OPCION]
    return opciones, avisos


def construir(serie: str, categoria: str, out_dir: Path) -> dict[str, Any]:
    if serie not in MODULOS:
        raise ValueError(f"serie sin paquete: {serie!r} (hay: {', '.join(MODULOS)})")
    out_dir = out_dir.resolve()  # rutas absolutas en paquete.json: las usa avisar-foto.sh
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = MODULOS[serie].build(categoria, registro="#PREVIA", out_dir=out_dir)
    values, fuente = meta["values"], meta["fuente_txt"]
    dato = formatos.dato_principal(serie, values)
    opciones, avisos = opciones_encuesta(meta["ranking"])
    avisos = list(meta.get("avisos", [])) + avisos
    cifra = formatos.dibujar("cifra", serie, values, fuente, "#PREVIA", out_dir, tema=TEMA)
    grafico = {"16x9": str(meta["png_16x9"]), "4x5": str(meta["png_4x5"])}
    paquete: dict[str, Any] = {
        "serie": serie,
        "categoria": categoria,
        "fecha_dato": meta["fecha_dato"],
        "fuente_txt": fuente,
        "values": values,
        "ranking": meta["ranking"],
        "avisos": avisos,
        "cifra": {"x": [str(cifra["16x9"])], "instagram": [str(cifra["4x5"]), grafico["4x5"]]},
    }
    if opciones:
        tarjetas = formatos.dibujar("pregunta", serie, values, fuente, "#PREVIA", out_dir, tema=TEMA,
                                    pista="Desliza para ver la respuesta →")
        paquete["pregunta"] = {
            "texto": dato["pregunta"],
            "respuesta": f"{etiqueta_pareja(values['pareja'])}: {dato['cifra']} {dato['etiqueta']}",
            "x": {"post": [], "encuesta": opciones,  # X: imagen y encuesta no pueden ir en el mismo post
                  "hilo": [str(tarjetas["respuesta_16x9"]), grafico["16x9"]]},
            "instagram": [str(tarjetas["4x5"]), str(tarjetas["respuesta_4x5"]), grafico["4x5"]],
        }
    (out_dir / "paquete.json").write_text(json.dumps(paquete, ensure_ascii=False, indent=2), encoding="utf-8")
    return paquete


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("serie", choices=sorted(MODULOS))
    parser.add_argument("categoria", choices=("men", "women"))
    parser.add_argument("out_dir", type=Path)
    args = parser.parse_args(argv)
    print(json.dumps(construir(args.serie, args.categoria, args.out_dir), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
