import json
from pathlib import Path

from gdt.asignador import Asignador
from gdt.mapa import armar_datos, color_para, renderizar
from gdt.zonas import grilla_dominio, poligonos_por_vendedor

RAIZ = Path(__file__).resolve().parents[1]


def test_color_para_estable_y_distinto():
    assert color_para(0) == color_para(0) and color_para(0) != color_para(1)
    assert color_para(3).startswith("#") and len(color_para(3)) == 7


def _sin_literales(constante):
    """json.loads acepta NaN/Infinity por defecto; esto los convierte en error."""
    raise ValueError(f"literal no-JSON en los datos embebidos: {constante}")


def test_armar_y_renderizar(clientes_sinteticos, config, rubros):
    df = clientes_sinteticos.copy()
    df.loc[df.index[0], "tipo_cliente"] = None            # nulo -> debe salir como ""
    df.loc[df.index[1], "nombre"] = "BAR </script> S.A."  # no debe cortar el bloque de datos
    asg = Asignador(df, config, rubros)
    polis = poligonos_por_vendedor(df, config["eps_agrupamiento_m"])
    grilla = grilla_dominio(df, asg, 300)
    datos = armar_datos(df, polis, grilla, config)
    assert datos["sucursales"] == ["Rosario"]
    assert set(datos["vendedores"]) == {"0001", "0002", "0009"}
    assert len(datos["clientes"]["Rosario"]) == 25
    assert datos["clientes"]["Rosario"][0][2] in datos["vendedores"]
    assert datos["clientes"]["Rosario"][0][4] == ""       # tipo_cliente nulo, nunca NaN
    html = renderizar(datos, RAIZ / "static" / "plantilla.html", RAIZ / "static" / "asignador.js")
    assert "__DATOS__" not in html and "__ASIGNADOR_JS__" not in html
    assert "crearAsignador" in html and "L.map" in html and "PLAZA UNO" in html
    linea = html.split("const DATOS = ", 1)[1].split(";\n", 1)[0]
    assert "</script>" not in linea and "<\\/script>" in linea   # el </ va escapado
    assert html.count("</script>") == 4                          # los 4 cierres de la plantilla
    embebido = json.loads(linea, parse_constant=_sin_literales)  # estricto: sin NaN/Infinity
    assert embebido["clientes"]["Rosario"][1][5] == "BAR </script> S.A."
